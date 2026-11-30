import functools
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

from generators.bsdd import (
    ANCHORS,
    CHAR_LIMIT,
    DEFAULT_SCHEMA,
    ITALIC_WORD,
    REPO_ROOT,
    annotation_codes,
    annotation_pattern,
    attach_entity_attributes,
    attach_pset_classes,
    class_property_code,
    data_type_for,
    dictionary,
    descendants,
    documentation_url,
    entity_classes,
    entity_tree,
    expand_predefined_types,
    in_anchor_cones,
    mark_divergent_values_per_class,
    property_entry,
    release_date,
    render_allowed_values,
    render_class_properties,
    render_dictionary,
    render_property_once,
    schema_items,
    supertypes,
    value_entries,
    wrap_wikilinks,
)
from generators.util.xmi_document import xmi_document
from generators.util.version import version_tuple

SUPERTYPE = {
    "IfcObjectDefinition": "IfcRoot",
    "IfcRelationship": "IfcRoot",
    "IfcObject": "IfcObjectDefinition",
    "IfcTypeObject": "IfcObjectDefinition",
    "IfcProduct": "IfcObject",
    "IfcWall": "IfcProduct",
    "IfcWallType": "IfcTypeObject",
    "IfcRelAggregates": "IfcRelationship",
    "IfcGeometricRepresentationItem": "IfcRepresentationItem",
    "IfcMaterial": "IfcMaterialDefinition",
    "IfcMaterialLayerSet": "IfcMaterialDefinition",
    "IfcCartesianPoint": "IfcGeometricRepresentationItem",
}
CHILDREN = {}
for child, parent in SUPERTYPE.items():
    CHILDREN.setdefault(parent, set()).add(child)
NAMES = set(SUPERTYPE) | set(SUPERTYPE.values())

FAKE_ANCHORS = ("IfcObject", "IfcMaterial")


def test_scope_is_anchor_cones_plus_supertypes():
    scope = in_anchor_cones(FAKE_ANCHORS, NAMES, SUPERTYPE, CHILDREN)
    for name in ("IfcObject", "IfcProduct", "IfcWall", "IfcObjectDefinition", "IfcRoot", "IfcMaterial",
                 "IfcMaterialDefinition"):
        assert name in scope, name
    for name in ("IfcTypeObject", "IfcWallType", "IfcRelationship", "IfcRelAggregates",
                 "IfcRepresentationItem", "IfcGeometricRepresentationItem", "IfcCartesianPoint",
                 "IfcMaterialLayerSet"):
        assert name not in scope, name


def test_anchor_missing_from_schema_is_skipped():
    assert in_anchor_cones(("IfcBogus",), NAMES, SUPERTYPE, CHILDREN) == set()


def test_class_property_code():
    assert class_property_code("FireRating", "Pset_WallCommon") == "FireRating_from_WallCommon"
    long = class_property_code("IsCurrentTolerancePositiveOnly",
                               "Pset_ProtectiveDeviceTrippingUnitTimeAdjustment")
    assert long == "IsCurrentTolerancePositiveOnly_from_...PPDTUTA"
    squeezed = class_property_code("SomeRatherLongPropertyName", "Pset_SomeRatherLongPropertySetName")
    assert "..." in squeezed and len(squeezed) <= 50


def test_data_type_for():
    assert data_type_for("string") == "String"
    assert data_type_for("REAL") == "Real"
    assert data_type_for("PEnum_Status") == "String"
    assert data_type_for("IfcWindowStyleOperationEnum") == "String"
    assert data_type_for("logical") is None


def test_wrap_wikilinks():
    pattern = annotation_pattern({"IfcWall", "IfcAlignmentSegment"})
    assert wrap_wikilinks("An _IfcWall_ is", pattern) == "An [[IfcWall]] is"
    assert wrap_wikilinks("IfcAlignmentSegment", pattern) == "[[IfcAlignmentSegment]]"
    assert wrap_wikilinks("IfcWall and _IfcWall_", pattern) == "[[IfcWall]] and [[IfcWall]]"
    assert wrap_wikilinks("An _IfcCartesianPoint_ is", pattern) == "An IfcCartesianPoint is"
    assert wrap_wikilinks("IfcCartesianPoint here", pattern) == "IfcCartesianPoint here"


def test_plain_single_words_are_not_wrapped_and_any_italic_is_stripped():
    pattern = annotation_pattern(annotation_codes({"IfcWall": {"Psets": {"Name": {}, "Length": {}}}}))
    assert wrap_wikilinks("Length of the _Name_ of _IfcWall_", pattern) == "Length of the Name of [[IfcWall]]"
    assert wrap_wikilinks("see _Pset_WallCommon_", pattern) == "see Pset_WallCommon"


def test_value_entries_description_is_the_sentence_around_the_value():
    entries = value_entries(["SOLIDWALL", "OTHER"], "A wall. Use SOLIDWALL for solid ones; rest.", "P")
    assert [e["Description"] for e in entries] == ["Use SOLIDWALL for solid ones", "Other"]


def test_allowed_value_labels_stay_plain_but_lose_italic_markup():
    values = [
        {"Value": "OPERATINGTEMPERATURE", "Description": "Operating Temperature", "Package": "P"},
        {"Value": "1000", "Description": "1000", "Package": "P"},
        {"Value": "WALLMOUNTED", "Description": "Mounted on an _IfcWall_", "Package": "P"},
    ]
    rendered = render_allowed_values(values, "Prop", [])
    assert [v["Description"] for v in rendered] == ["Operating Temperature", "1000", "Mounted on an IfcWall"]


def test_logical_properties_emit_no_allowed_values():
    entry = property_entry("AboveGround", "above ground (TRUE) or below (FALSE)", "logical", "Single", "P")
    assert "Values" not in entry


def test_documentation_url_points_predefined_types_at_their_entity_page():
    entity, child = {"Parent": "IfcProduct"}, {"Parent": "IfcBeam", "PredefinedPin": "BEAM"}
    assert documentation_url("IfcBeam", entity, "4.3") == (
        "https://standards.buildingsmart.org/IFC/RELEASE/IFC4_3/HTML/lexical/IfcBeam.htm")
    assert documentation_url("IfcBeamBEAM", child, "4.3") == documentation_url("IfcBeam", entity, "4.3")


def _prop(name, **extra):
    return {"Type": "string", "Name": name, "Definition": "", "Kind": "Single", "Package": "P", **extra}


CLASSES = {
    "IfcElement": {
        "Parent": "",
        "Package": "P",
        "Psets": {
            "Attributes": {
                "PredefinedType": _prop(
                    "Predefined Type",
                    Values=[{"Value": "SOLIDWALL", "Description": "Solid Wall", "Package": "P"},
                            {"Value": "POLYGONAL", "Description": "Polygonal", "Package": "P"}],
                    ValuesPerClass=True,
                ),
            },
        },
    },
    "IfcWall": {
        "Parent": "IfcElement",
        "Package": "P",
        "Psets": {"Pset_WallCommon": {"FireRating": _prop("Fire Rating")}},
    },
    "IfcWallSOLIDWALL": {
        "Parent": "IfcWall",
        "Package": "P",
        "Psets": {},
        "PredefinedPin": "SOLIDWALL",
    },
}
NO_ANNOTATION = annotation_pattern({"zzz-never-matches"})


def _render(code):
    return render_class_properties(code, CLASSES, NO_ANNOTATION, {}, [])


def test_class_properties_inherit_down_the_spine_deduped_and_deprecated_inactive():
    codes = [cp["Code"] for cp in _render("IfcWall")]
    assert sorted(codes) == ["FireRating_from_WallCommon", "PredefinedType_from_Attributes"]
    properties = {}
    render_class_properties("IfcWallSOLIDWALL", CLASSES, NO_ANNOTATION, properties, [])
    assert "AllowedValues" not in properties["PredefinedType"]
    render_property_once("Reference", _prop("Reference", Deprecated=True), NO_ANNOTATION, properties, [])
    assert properties["Reference"]["Status"] == "Inactive"
    assert "Status" not in properties["FireRating"]


def test_parent_carries_full_enum_and_child_pins_one_value():
    parent_pt = next(cp for cp in _render("IfcElement") if cp["PropertyCode"] == "PredefinedType")
    assert [v["Value"] for v in parent_pt["AllowedValues"]] == ["SOLIDWALL", "POLYGONAL"]
    child_pt = next(cp for cp in _render("IfcWallSOLIDWALL") if cp["PropertyCode"] == "PredefinedType")
    assert [v["Value"] for v in child_pt["AllowedValues"]] == ["SOLIDWALL"]


@functools.cache
def _real_schema():
    return schema_items(xmi_document(str(DEFAULT_SCHEMA)))


def _real_schema_scope():
    schema = _real_schema()
    supertype_of, children_of = entity_tree(schema.entities)
    return in_anchor_cones(ANCHORS, {e.name for e in schema.entities}, supertype_of, children_of)


@pytest.mark.integration
def test_real_schema_scope_holds_every_present_anchor_with_its_supertypes():
    schema = _real_schema()
    supertype_of, children_of = entity_tree(schema.entities)
    scope = _real_schema_scope()
    present = [anchor for anchor in ANCHORS if anchor in {e.name for e in schema.entities}]
    assert present
    for anchor in present:
        assert {anchor, *supertypes(anchor, supertype_of)} <= scope, anchor
    for root in ("IfcRelationship", "IfcTypeObject", "IfcRepresentationItem", "IfcPropertyDefinition"):
        if root in {e.name for e in schema.entities}:
            assert not descendants(root, children_of) & scope, root


@pytest.mark.integration
def test_every_documentation_url_resolves_to_a_documented_entity():
    pages = {path.stem for path in (REPO_ROOT / "docs" / "schemas").glob("*/*/Entities/*.md")}
    assert sorted(_real_schema_scope() - pages) == []


@pytest.mark.integration
def test_every_document_reference_is_a_published_lexical_page():
    version = "%s.%s" % tuple(version_tuple[:2])
    names = _real_schema_scope() | {pset.name for pset in _real_schema().psets}
    references = {documentation_url(name, {}, version) for name in names}
    lexical_dir = urlparse(next(iter(references))).path.rsplit("/", 1)[0].lstrip("/")
    request = urllib.request.Request(
        "https://api.github.com/repos/buildingSMART/IFC-output/git/trees/main:" + lexical_dir)
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        with urllib.request.urlopen(request) as response:
            published = {entry["path"] for entry in json.load(response)["tree"]}
    except urllib.error.HTTPError as error:
        if error.code == 404:
            pytest.skip("no published lexical folder for IFC %s" % version)
        raise
    assert sorted({r.rsplit("/", 1)[1] for r in references} - published) == []


def _fake_entity(name, children=()):
    return SimpleNamespace(name=name, meta={}, markdown_content="", markdown_definition="",
                           markdown="", package="P", id=name, children=list(children))


def test_predefined_type_children_do_not_inherit_material_classtype():
    predefined_attr = SimpleNamespace(name="PredefinedType", node=SimpleNamespace(resolve=lambda key: "enum_id"))
    entity = _fake_entity("IfcConstructionMaterialResource", children=[predefined_attr])
    literal = SimpleNamespace(name="CONCRETE", markdown="", id="lit_concrete")
    enum = SimpleNamespace(children=[literal])
    schema = SimpleNamespace(entities=[entity], enumerations={"IfcConstructionMaterialResourceTypeEnum": enum})
    xmi = SimpleNamespace(by_id={"enum_id": SimpleNamespace(name="IfcConstructionMaterialResourceTypeEnum")})

    classes, class_by_entity_id = entity_classes([entity], {entity.name})
    expand_predefined_types(schema, classes, class_by_entity_id, xmi)

    assert classes["IfcConstructionMaterialResource"]["ClassType"] == "Material"
    assert classes["IfcConstructionMaterialResourceCONCRETE"]["ClassType"] == "Class"


def test_predefined_type_names_carry_the_entity_name_unless_they_already_do():
    def children_of(entity_name, literal_name):
        predefined_attr = SimpleNamespace(name="PredefinedType", node=SimpleNamespace(resolve=lambda key: "enum_id"))
        entity = _fake_entity(entity_name, children=[predefined_attr])
        enum = SimpleNamespace(children=[SimpleNamespace(name=literal_name, markdown="", id="lit")])
        schema = SimpleNamespace(entities=[entity], enumerations={"E": enum})
        xmi = SimpleNamespace(by_id={"enum_id": SimpleNamespace(name="E")})
        classes, by_id = entity_classes([entity], {entity_name})
        expand_predefined_types(schema, classes, by_id, xmi)
        return classes[entity_name + literal_name]["Name"]

    assert children_of("IfcWall", "SOLIDWALL") == "Solid Wall"
    assert children_of("IfcBeam", "HOLLOWCORE") == "Hollow Core Beam"
    assert children_of("IfcCableCarrierFitting", "JUNCTION") == "Junction Cable Carrier Fitting"


def test_type_entity_attributes_merge_onto_occurrence_class():
    literal = SimpleNamespace(name="A", markdown="", id="l")
    enum = SimpleNamespace(type="ENUM", name="IfcFooEnum", children=[literal])
    attr = SimpleNamespace(name="Shape", markdown="", node=SimpleNamespace(resolve=lambda key: "enum_id"))
    type_entity = _fake_entity("IfcWallType", children=[attr])
    schema = SimpleNamespace(entities=[type_entity], item_by_id={"enum_id": enum})
    classes = {"IfcWall": {"Psets": {}}}
    attach_entity_attributes(schema, classes, None)
    assert "Shape" in classes["IfcWall"]["Psets"]["Attributes"]


def _fake_pset(name, refs):
    attr = SimpleNamespace(name="NetSideArea", markdown="Area of the side.")
    return SimpleNamespace(name=name, meta={"refs": refs}, markdown_content="A _Pset_ for walls.", markdown="",
                           package="P", children=[attr], definition=[(None, (None, {}))])


def test_property_sets_become_group_of_properties_classes_related_to_their_targets():
    wall = {"Parent": "", "Definition": "", "Name": "Wall", "Package": "P", "ClassType": "Class",
            "Deprecated": False, "Psets": {}}
    classes = {"IfcWall": wall}
    schema = SimpleNamespace(psets=[_fake_pset("Qto_WallBaseQuantities", ["wall_id"]),
                                    _fake_pset("Qto_Orphan", ["gone"])])
    attach_pset_classes(schema, classes, {"wall_id": wall}, {}, None)

    rendered, _, to_translate = render_dictionary(classes, NO_ANNOTATION, "4.3")
    by_code = {c["Code"]: c for c in rendered}
    gop = by_code["Qto_WallBaseQuantities"]
    assert gop["ClassType"] == "GroupOfProperties"
    assert gop["Name"] == "Wall Base Quantities"
    assert gop["Definition"] == "A Pset for walls."
    assert "ParentClassCode" not in gop
    assert gop["ClassProperties"] == [{"PropertyCode": "NetSideArea", "Code": "NetSideArea_from_WallBaseQuantities",
                                       "PropertySet": "Qto_WallBaseQuantities"}]
    assert gop["ClassRelations"] == [{"RelationType": "HasReference", "RelatedClassUri":
                                      "https://identifier.buildingsmart.org/uri/buildingsmart/ifc/4.3/class/IfcWall"}]
    assert "ClassRelations" not in by_code["Qto_Orphan"]
    assert by_code["Qto_Orphan"]["ClassProperties"]
    assert [cp["Code"] for cp in by_code["IfcWall"]["ClassProperties"]] == ["NetSideArea_from_WallBaseQuantities"]
    assert "Qto_WallBaseQuantities_DEFINITION" in {e["msgid"] for e in to_translate}


def test_property_code_with_different_value_lists_carries_them_per_class():
    def values(*names):
        return [{"Value": n, "Description": n, "Package": "P"} for n in names]

    def cls(**props):
        return {"Parent": "", "Package": "P", "Name": "", "Definition": "", "ClassType": "Class",
                "Deprecated": False, "Psets": {"Pset_X": props}}

    classes = {"IfcDoor": cls(OperationType=_prop("Operation", Values=values("SWING"))),
               "IfcGrill": cls(OperationType=_prop("Operation", Values=values("FIXED", "TILT"))),
               "IfcSlab": cls(Reference=_prop("Reference", Values=values("A")))}
    assert mark_divergent_values_per_class(classes) == {"OperationType"}

    rendered, properties, _ = render_dictionary(classes, NO_ANNOTATION, "4.3")
    shared = next(p for p in properties if p["Code"] == "OperationType")
    assert "AllowedValues" not in shared
    allowed = {c["Code"]: [v["Value"] for v in cp["AllowedValues"]]
               for c in rendered for cp in c["ClassProperties"] if cp["PropertyCode"] == "OperationType"}
    assert allowed == {"IfcDoor": ["SWING"], "IfcGrill": ["FIXED", "TILT"]}
    assert next(p for p in properties if p["Code"] == "Reference")["AllowedValues"]


EXPECTED_COUNTS = {
    "4.3": {"classes": 2267, "properties": 2624, "group_of_properties": 760, "relations": 902, "pot_msgids": 16909},
}


@pytest.fixture(scope="module")
def real_export(tmp_path_factory):
    output_dir = tmp_path_factory.mktemp("export")
    for step in ("bsdd", "pot"):
        subprocess.run([sys.executable, "-m", "generators." + step, str(DEFAULT_SCHEMA), "--output", str(output_dir)],
                       cwd=Path(__file__).resolve().parents[1], check=True)
    text = (output_dir / "IFC.json").read_text(encoding="utf-8")
    msgids = [m.group(1) for pot in sorted((output_dir / "pot").glob("*.pot"))
              for m in re.finditer(r'^msgid "(.+)"$', pot.read_text(encoding="utf-8"), re.M)]
    msgstrs = [m.group(1) for pot in sorted((output_dir / "pot").glob("*.pot"))
               for m in re.finditer(r'^msgstr "(.+)"$', pot.read_text(encoding="utf-8"), re.M)]
    return SimpleNamespace(text=text, doc=json.loads(text), msgids=msgids, msgstrs=msgstrs)


def _group_of_properties(doc):
    return [c for c in doc["Classes"] if c["ClassType"] == "GroupOfProperties"]


@pytest.mark.integration
def test_export_leaves_no_italic_markup_or_wikilinks_to_unpublished_entities(real_export):
    assert not ITALIC_WORD.findall(real_export.text)
    assert real_export.msgstrs
    assert not [m for m in real_export.msgstrs if ITALIC_WORD.search(m)]
    schema = _real_schema()
    unpublished = {e.name for e in schema.entities} - _real_schema_scope()
    assert not [name for name in unpublished if "[[%s]]" % name in real_export.text]


@pytest.mark.integration
def test_export_allowed_values_are_plain_and_never_on_booleans_or_duplicated(real_export):
    doc = real_export.doc
    shared = {p["Code"]: p for p in doc["Properties"]}
    labels = [v.get("Description", "") for p in doc["Properties"] for v in p.get("AllowedValues", [])]
    labels += [v.get("Description", "") for c in doc["Classes"] for cp in c["ClassProperties"]
               for v in cp.get("AllowedValues", [])]
    assert labels and not any("[[" in label for label in labels)
    boolean = {p["Code"] for p in doc["Properties"] if p.get("DataType") == "Boolean"}
    assert not [p["Code"] for p in doc["Properties"] if p["Code"] in boolean and "AllowedValues" in p]
    assert not [cp["Code"] for c in doc["Classes"] for cp in c["ClassProperties"]
                if cp["PropertyCode"] in boolean and "AllowedValues" in cp]
    logical = [p for p in doc["Properties"] if p.get("DataType") is None and "AllowedValues" in p
               and {v["Value"] for v in p["AllowedValues"]} <= {"TRUE", "FALSE", "UNKNOWN"}]
    assert not logical
    doubled = [cp["Code"] for c in doc["Classes"] for cp in c["ClassProperties"]
               if "AllowedValues" in cp and "AllowedValues" in shared[cp["PropertyCode"]]]
    assert not doubled


@pytest.mark.integration
def test_export_classes_are_consistent(real_export):
    classes = real_export.doc["Classes"]
    codes = {c["Code"] for c in classes}
    assert all(len(code) <= CHAR_LIMIT for code in codes)
    assert [c["Code"] for c in classes if c.get("ParentClassCode") not in codes | {None}] == []
    gops = _group_of_properties(real_export.doc)
    assert gops and all(c["Definition"] and c["ClassProperties"] for c in gops)
    uris = [r["RelatedClassUri"] for c in gops for r in c.get("ClassRelations", ())]
    assert uris and all(uri.rsplit("/", 1)[1] in codes for uri in uris)


@pytest.mark.integration
def test_export_pot_msgids_are_unique_and_non_empty(real_export):
    assert real_export.msgids
    assert len(set(real_export.msgids)) == len(real_export.msgids)


@pytest.mark.integration
def test_export_counts_match_the_pinned_schema_version(real_export):
    version = "%s.%s" % tuple(version_tuple[:2])
    if version not in EXPECTED_COUNTS:
        pytest.skip("no pinned counts for IFC %s; add an EXPECTED_COUNTS entry" % version)
    doc = real_export.doc
    assert EXPECTED_COUNTS[version] == {
        "classes": len(doc["Classes"]),
        "properties": len(doc["Properties"]),
        "group_of_properties": len(_group_of_properties(doc)),
        "relations": sum(len(c.get("ClassRelations", ())) for c in doc["Classes"]),
        "pot_msgids": len(real_export.msgids),
    }


def test_release_date_falls_back_to_today_without_git_history():
    assert release_date("20240131") == "2024-01-31"
    assert release_date("UNDATED") == datetime.today().strftime(r"%Y-%m-%d")


@pytest.mark.integration
def test_pot_msgids_with_conflicting_msgstr_are_the_known_assembly_place_values():
    if "%s.%s" % tuple(version_tuple[:2]) not in EXPECTED_COUNTS:
        pytest.skip("conflicts are pinned for the versions in EXPECTED_COUNTS")
    texts = defaultdict(set)
    for entry in dictionary(xmi_document(str(DEFAULT_SCHEMA)))[1]:
        if entry["msgid"] and entry["msgstr"]:
            texts[entry["msgid"]].add(entry["msgstr"])
    assert {msgid for msgid, msgstrs in texts.items() if len(msgstrs) > 1} == {
        "AssemblyPlace_FACTORY", "AssemblyPlace_SITE"}

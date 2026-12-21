import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import express_to_xmi


def test_ifcdoc_folder_resolver_maps_every_declaration_kind(tmp_path):
    for kind, name in (("Entities", "IfcWall"), ("Types", "IfcLabel"), ("PropertySets", "Pset_WallCommon")):
        (tmp_path / "Sections" / "Shared" / "Schemas" / "IfcSharedBldgElements" / kind / name).mkdir(parents=True)
    resolver = express_to_xmi.ifcdoc_folder_package_resolver(tmp_path)
    model = types.SimpleNamespace(name="ifc4_add2_tc1")
    assert resolver.resolve("IfcWall", model) == ("IFC4_ADD2_TC1", "IfcSharedBldgElements")
    assert resolver.resolve("Pset_WallCommon", model) == ("IFC4_ADD2_TC1", "IfcSharedBldgElements")


def test_ifcdoc_folder_resolver_raises_on_unknown_name(tmp_path):
    (tmp_path / "Sections").mkdir()
    with pytest.raises(KeyError, match="IfcNope"):
        express_to_xmi.ifcdoc_folder_package_resolver(tmp_path).resolve("IfcNope", types.SimpleNamespace(name="x"))


@pytest.fixture(scope="module")
def converted_integer_schema(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ifcdoc")
    (folder / "Sections" / "S" / "Schemas" / "P" / "Entities" / "A").mkdir(parents=True)
    schema = folder / "t.exp"
    schema.write_text("SCHEMA T;\nENTITY A;\n X : INTEGER;\nDERIVE\n Dim : INTEGER := 3;\nEND_ENTITY;\nEND_SCHEMA;\n")
    cv = express_to_xmi.converter(express_to_xmi.ifcdoc_folder_package_resolver(folder), "t")
    cv.convert_express_to_xmi(str(schema), express_to_xmi.nothing_deprecated_entity_provider())
    return cv


def test_derived_simple_type_resolves_like_explicit_attribute(converted_integer_schema):
    attributes = {a.name: a for a in converted_integer_schema.M.by_name("A").attributes}
    assert attributes["Dim"].type is not None
    assert attributes["Dim"].type is attributes["X"].type


def test_save_writes_into_given_output_directory(converted_integer_schema, tmp_path):
    converted_integer_schema.save(tmp_path / "out")
    assert (tmp_path / "out" / "t.uml").exists()


def test_ifcdoc_folder_deprecation_reads_status_of_each_declaration(tmp_path):
    schema = tmp_path / "Sections" / "Shared" / "Schemas" / "IfcKernel"
    for kind, name, document, status in (
        ("Entities", "IfcProxy", "DocEntity", ' Status="Deprecated"'),
        ("Entities", "IfcWall", "DocEntity", ""),
        ("Types", "IfcWallTypeEnum", "DocEnumeration", ' Status="Deprecated"'),
    ):
        (schema / kind / name).mkdir(parents=True)
        (schema / kind / name / f"{document}.xml").write_text(f'<{document} Name="{name}"{status}/>')
    provider = express_to_xmi.ifcdoc_folder_deprecated_entity_provider(tmp_path)
    assert provider.is_deprecated("IfcProxy")
    assert not provider.is_deprecated("IfcWall")
    assert provider.is_deprecated("IfcWallTypeEnum")


def test_ifcdoc_folder_deprecation_ignores_html_entities_in_the_body(tmp_path):
    entity = tmp_path / "Sections" / "Shared" / "Schemas" / "IfcKernel" / "Entities" / "IfcProxy"
    entity.mkdir(parents=True)
    (entity / "DocEntity.xml").write_text('<DocEntity Name="IfcProxy" Status="Deprecated">\n<Documentation>NOTE&nbsp;</Documentation>\n</DocEntity>')
    assert express_to_xmi.ifcdoc_folder_deprecated_entity_provider(tmp_path).is_deprecated("IfcProxy")

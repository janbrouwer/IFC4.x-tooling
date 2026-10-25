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

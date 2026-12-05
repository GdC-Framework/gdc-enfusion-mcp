import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fake_workbench import FakeWorkbench
from gdc_enfusion_mcp.tools import wb_read
from gdc_enfusion_mcp.workbench.client import _clean

ENTITIES = [{"name": "world", "className": "GenericWorldEntity", "position": "0 0 0"},
            {"name": "Lighting", "className": "GenericWorldLightEntity", "position": "0 0 0"}]


def modify(p):
    if p["action"] == "getProperty":
        return {"status": "ok", "message": "15"} if p["propertyKey"] == "DirectLightLV" else \
            {"status": "error", "message": f"Property not found: {p['propertyKey']}"}
    return {"status": "ok", "message": "components, Flags, DirectLightLV"}


@pytest.fixture
def fake(monkeypatch):
    srv = FakeWorkbench({
        # Enforce's JSON writer puts "" between the objects of an array.
        "GDC_EMCP_WB_ListEntities": lambda p: {"status": "ok", "totalCount": 2,
                                           "entities": ["", ENTITIES[0], "", ENTITIES[1]]},
        "GDC_EMCP_WB_GetState": lambda p: {"status": "ok", "mode": "edit", "entityCount": 2, "selectedCount": 1,
                                       "currentSubScene": 0, "isPrefabEditMode": 0, "selectedNames": ["Lighting"]},
        "GDC_EMCP_WB_Clipboard": lambda p: {"status": "ok", "result": 0},
        "GDC_EMCP_WB_GetEntity": lambda p: {"status": "ok", "name": "Lighting", "className": "GenericWorldLightEntity",
                                        "position": "0 0 0", "rotation": "-30 -90 0", "layerID": 0, "subScene": 0,
                                        "componentCount": 0, "varCount": 3,
                                        "properties": ["", {"name": "Flags", "value": "0x3 0"}]},
        "GDC_EMCP_WB_ModifyEntity": modify,
        "GDC_EMCP_WB_Prefabs": lambda p: {"status": "ok", "ancestorPath": "{5B2B348D9520F7C7}Prefabs/World/Lighting.et"},
        "GDC_EMCP_WB_ShapePoints": lambda p: {"status": "ok", "className": "SplineShapeEntity", "isClosed": True,
                                          "anchors": ["", {"x": 1.0, "y": 2.0, "z": 3.0}],
                                          "points": ["", {"x": 1.0, "y": 2.0, "z": 3.0}, "", {"x": 1.5, "y": 2.0, "z": 3.25}]}
        if p["entityName"] == "S" else {"status": "error", "message": f"Entity not found: {p['entityName']}"},
        "GDC_EMCP_WB_Terrain": lambda p: {"status": "error", "message": "GetTerrainBounds returned false"}
        if p["action"] == "getBounds" else {"status": "ok", "height": 12.5},
    })
    monkeypatch.setenv("ENFUSION_WORKBENCH_PORT", str(srv.port))
    yield srv
    srv.close()


def test_clean_drops_enforce_separators():
    assert _clean({"a": ["", {"x": 1}, "", {"x": 2}], "b": ["", "y"]}) == {"a": [{"x": 1}, {"x": 2}], "b": ["", "y"]}


def test_state_and_list(fake):
    assert "Selected: 1 (Lighting)" in wb_read.state()
    out = wb_read.entities_list(0, 50)
    assert "of 2:" in out and "[1] Lighting  GenericWorldLightEntity" in out and "unnamed" not in out


def test_entity_parts(fake):
    out = wb_read.entity_get("Lighting")
    assert "Flags = 0x3 0" in out and "EOnFrame" not in out
    assert wb_read.entity_get("Lighting", part="property", prop="DirectLightLV") == "Lighting.DirectLightLV = 15"
    assert "Prefabs/World/Lighting.et" in wb_read.entity_get("Lighting", part="prefab")
    req = fake.requests[-1][2]
    assert (req["action"], req["entityName"]) == ("getAncestor", "Lighting")
    with pytest.raises(ToolError, match="Property not found"):
        wb_read.entity_get("Lighting", part="property", prop="Nope")
    with pytest.raises(ToolError, match="needs the entity name"):
        wb_read.entity_get(index=1, part="layer")


def test_handler_error_becomes_tool_error(fake):
    assert "12.5 m" in wb_read.terrain_get("height", 1, 2)
    assert fake.requests[-1][2]["x"] == "1"  # the script expects strings
    with pytest.raises(ToolError, match="GetTerrainBounds"):
        wb_read.terrain_get("bounds")


def test_missing_handlers(fake):
    with pytest.raises(ToolError, match="handler scripts are not loaded"):
        wb_read.layers_list()


def test_shape_points(fake):
    out = wb_read.shape_points("S")
    assert "S (SplineShapeEntity, closed)" in out and "Anchors (1):\n  1.000 2.000 3.000" in out
    assert "Engine outline (2 points):" in out and "1.500 2.000 3.250" in out
    with pytest.raises(ToolError, match="Entity not found"):
        wb_read.shape_points("Nope")

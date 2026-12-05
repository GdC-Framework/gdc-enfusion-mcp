import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fake_workbench import FakeWorkbench
from gdc_enfusion_mcp.tools import wb_read, wb_write
from gdc_enfusion_mcp.workbench import local


@pytest.fixture
def world(tmp_path, monkeypatch):
    proj = tmp_path / "Sand Box"
    (proj / "worlds" / "W_Layers").mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "SandBox"\n}\n')
    (proj / "worlds" / "W.ent").write_text("old world")
    (proj / "worlds" / "W_Layers" / "default.layer").write_text("old layer")
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    return proj


@pytest.fixture
def fake(monkeypatch, world):
    state = {"status": "ok", "mode": "edit", "worldPath": "$SandBox:worlds/W.ent", "selectedNames": ["", "A", "", "B"]}

    def save(p):
        (world / "worlds" / "W.ent").write_text("new world")
        return {"status": "ok", "message": "World saved"}

    srv = FakeWorkbench({
        "GDC_EMCP_WB_GetState": lambda p: state,
        "GetLoadedProjects": lambda p: {"Loaded Projects": ["ArmaReforger", "SandBox"]},
        "GDC_EMCP_WB_EditorControl": save,
        "GDC_EMCP_WB_ModifyEntity": lambda p: {"status": "ok", "message": f"{p['action']} {p['value']}"},
        "GDC_EMCP_WB_Layers": lambda p: {"status": "ok", "message": f"{p['action']} done", "activeLayer": "default"},
        "GDC_EMCP_WB_Clipboard": lambda p: {"status": "ok", "result": 0},
    })
    srv.state = state
    monkeypatch.setenv("ENFUSION_WORKBENCH_PORT", str(srv.port))
    yield srv
    srv.close()


def test_world_save_backs_up_first(fake, world, tmp_path):
    out = wb_write.world_save()
    assert "World saved" in out and str(world / "worlds" / "W.ent") in out
    saved = list((tmp_path / "backups").rglob("W.ent"))
    assert len(saved) == 1 and saved[0].read_text() == "old world"
    assert list((tmp_path / "backups").rglob("default.layer"))[0].read_text() == "old layer"
    assert (world / "worlds" / "W.ent").read_text() == "new world"


def test_world_save_refuses_without_path(fake):
    fake.state["worldPath"] = ""
    with pytest.raises(ToolError, match="cannot be backed up"):
        wb_write.world_save()
    assert not any(r[2]["APIFunc"] == "GDC_EMCP_WB_EditorControl" for r in fake.requests)


def test_entity_set_checks(fake):
    assert wb_write.entity_set("A", "rotate", "0, 90, 0") == "rotate 0 90 0"
    with pytest.raises(ToolError, match="needs prop"):
        wb_write.entity_set("A", "set_property", "1.5")
    with pytest.raises(ToolError, match="needs a value"):
        wb_write.entity_set("A", "rename")


def test_layers_set_and_old_scripts(fake):
    assert "create done" in wb_write.layers_set("create", name="L")
    fake.handlers["GDC_EMCP_WB_Layers"] = lambda p: {"status": "ok", "message": "Found 1 layers"}
    with pytest.raises(ToolError, match="old version"):
        wb_write.layers_set("create", name="L")


def test_selected_names_without_separators(fake):
    assert "(A, B)" in wb_read.state().replace("Selected: None ", "Selected: ")

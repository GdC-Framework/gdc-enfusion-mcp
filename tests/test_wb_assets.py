import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fake_workbench import FakeWorkbench
from gdc_enfusion_mcp.tools import wb_assets
from gdc_enfusion_mcp.workbench import local


@pytest.fixture
def project(tmp_path, monkeypatch):
    proj = tmp_path / "Sand Box"
    (proj / "Prefabs").mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "SandBox"\n}\n')
    (proj / "Prefabs" / "Old.et").write_text("old prefab")
    (proj / "Language").mkdir()
    (proj / "Language" / "T.st").write_text("old table")
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    return proj


@pytest.fixture
def fake(monkeypatch, project):
    def prefabs(p):
        if p["action"] == "getAncestor":
            return {"status": "ok", "ancestorPath": "{1111111111111111}Prefabs/Old.et"}
        return {"status": "ok", "message": f"{p['action']} done"}

    def resources(p):
        meta = p["path"] + ".meta"
        open(meta, "w").write('MetaFileClass {\n Name "{EEB700FB0D99E068}Language/T.st"\n}')
        return {"status": "ok", "message": "Resource registered: " + p["path"]}

    srv = FakeWorkbench({
        "GetLoadedProjects": lambda p: {"Loaded Projects": ["ArmaReforger", "SandBox"]},
        "GDC_EMCP_WB_GetState": lambda p: {"status": "ok", "mode": "edit"},
        "GDC_EMCP_WB_Prefabs": prefabs,
        "GDC_EMCP_WB_Resources": resources,
        "GDC_EMCP_WB_Reload": lambda p: {"status": "ok", "message": f"reload {p['scripts']}"},
        "GDC_EMCP_WB_Localization": lambda p: {"status": "ok", "message": f"{p['action']} ok", "tableItemCount": 1,
                                           "items": ["", {"id": "A", "values": "Target_en_us=Hello"}]},
    })
    monkeypatch.setenv("ENFUSION_WORKBENCH_PORT", str(srv.port))
    yield srv
    srv.close()


def test_resolve(fake, project):
    assert wb_assets.resolve("$SandBox:Prefabs/Old.et", True) == ("SandBox", (project / "Prefabs" / "Old.et").resolve())
    assert wb_assets.resolve("{1111111111111111}Prefabs/Old.et", True)[0] == "SandBox"
    assert wb_assets.resolve("Prefabs/New.et", False)[1] == (project / "Prefabs" / "New.et").resolve()
    for bad in ("$ArmaReforger:Prefabs/X.et", "Prefabs/Missing.et", "$SandBox:../../outside.et"):
        with pytest.raises(ToolError):
            wb_assets.resolve(bad, True)


def test_prefab_create_sends_absolute_path_and_backs_up(fake, project, tmp_path):
    out = wb_assets.prefab_create("E", "Prefabs/Old.et")
    req = fake.requests[-1][2]
    assert req["action"] == "createTemplate" and req["templatePath"] == str((project / "Prefabs" / "Old.et").resolve())
    assert "Previous files saved" in out
    assert list((tmp_path / "backups").rglob("Old.et"))[0].read_text() == "old prefab"


def test_resource_register_reports_guid(fake, project):
    out = wb_assets.resource_register("Language/T.st")
    assert "{EEB700FB0D99E068}Language/T.st" in out
    assert fake.requests[-1][2]["path"] == str((project / "Language" / "T.st").resolve())


def test_localization(fake, tmp_path):
    assert "A: Target_en_us=Hello" in wb_assets.localization_get()
    out = wb_assets.localization_save("Language/T.st")
    assert fake.requests[-1][2]["action"] == "save"
    assert not any(r[2].get("action") == "open" for r in fake.requests)  # no re-open: it would raise a dialog
    assert list((tmp_path / "backups").rglob("T.st"))[0].read_text() == "old table" and "Previous version" in out
    with pytest.raises(ToolError, match="modify needs prop"):
        wb_assets.localization_set("modify", "A")


def test_reload_sends_scripts(fake):
    assert wb_assets.reload() == "reload game"
    assert wb_assets.reload("workbench") == "reload workbench"
    assert fake.requests[-1][2]["scripts"] == "workbench"


def test_resource_rebuild_sends_configuration(fake, project):
    wb_assets.resource_rebuild("Prefabs/Old.et")
    req = fake.requests[-1][2]
    assert req["action"] == "rebuild" and req["configuration"] == "PC"
    assert req["path"] == str((project / "Prefabs" / "Old.et").resolve())
    wb_assets.resource_rebuild("Prefabs/Old.et", "HEADLESS")
    assert fake.requests[-1][2]["configuration"] == "HEADLESS"

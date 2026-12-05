import json

import pytest

from gdc_enfusion_mcp.formats import enfusion_text as et
from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.tools import mod
from gdc_enfusion_mcp.workbench import local

LAYER = r'''GenericWorldEntity world {
 BSP 255 0 0 1
 PlanetPreset {
  "{7037BF6589EEFD5D}Sun_01.emat"
  "{63C716F4064F5D43}Moon_01.emat"
 }
}
GenericTerrainEntity Terrain : "{221ABC927C672E4E}Prefabs/World/GenericTerrain_Default.et" {
 Layers 0x80 0
}
TimeAndWeatherManagerEntity TimeAndWeatherManager : "{A3BAF78F6F03315B}TimeAndWeatherManager.et" {
 "Internal variant transition" 0
 components {
  RplComponent "{523075B49AB5FFA5}" {
   Streamable Disabled
  }
 }
}
$grp GenericEntity : "{44AF0871DDDD5119}BarrelMetal_01.et" {
 {
  coords 10 0 10
 }
 {
  coords 12 0.5 11
  angles 0 90 0
 }
}
'''


def test_layer_structure():
    root = et.parse(LAYER)
    world, terrain, weather, grp = root.children
    assert world.type == "GenericWorldEntity" and world.header == ["GenericWorldEntity", "world"]
    assert world.properties[0] == ("BSP", ["255", "0", "0", "1"])
    assert world.child("PlanetPreset").values == ["{7037BF6589EEFD5D}Sun_01.emat", "{63C716F4064F5D43}Moon_01.emat"]
    assert terrain.parent.startswith("{221ABC927C672E4E}") and terrain.properties == [("Layers", ["0x80", "0"])]
    assert weather.get("Internal variant transition") == "0"
    rpl = weather.child("components").child("RplComponent")
    assert rpl.header == ["RplComponent", "{523075B49AB5FFA5}"] and rpl.quoted == [False, True]
    assert grp.is_group and grp.type == "GenericEntity" and len(grp.children) == 2
    assert grp.children[1].properties == [("coords", ["12", "0.5", "11"]), ("angles", ["0", "90", "0"])]


def test_strings_escape_only_quotes_and_line_continuation():
    root = et.parse('A {\n K "a\\"b"\n B ",^\\*[\\\\-]\\"<>"\n T "first"\\\n "second"\n}')
    a = root.children[0]
    assert a.get("K") == 'a"b'
    assert a.get("B") == ',^\\*[\\\\-]"<>'
    assert a.properties[2] == ("T", ["first", "second"])


def test_errors_and_tolerant_mode():
    with pytest.raises(et.EnfusionSyntaxError, match="missing"):
        et.parse("Mat {\n Color 1 1 1 1\n")
    assert et.parse("Mat {\n Color 1 1 1 1\n", strict=False).children[0].get("Color") == "1"
    with pytest.raises(et.EnfusionSyntaxError, match="unexpected"):
        et.parse("A {\n}\n}")
    with pytest.raises(et.EnfusionSyntaxError, match="unterminated"):
        et.parse('A {\n K "open\n}')


def test_workshop_info_resolves_dependencies(tmp_path, monkeypatch):
    proj = tmp_path / "MyMod"
    proj.mkdir()
    (proj / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n GUID "1111111111111111"\n TITLE "My Mod"\n'
                                      ' Dependencies {\n  "58D0FB3206B6F859" "2222222222222222" "3333333333333333"\n }\n}\n')
    dl = tmp_path / "profile" / "Other_2222222222222222"
    dl.mkdir(parents=True)
    (dl / "dev.gproj").write_text('GameProject {\n ID "Other"\n GUID "2222222222222222"\n}\n')
    (dl / "ServerData.json").write_text(json.dumps({"name": "Other Mod", "revision": {"version": "1.2.3"}}),
                                        encoding="utf-8-sig")
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    monkeypatch.setattr(addons, "PROFILES", [tmp_path / "profile"])
    out = mod.info("MyMod")
    assert "GUID (Workshop mod id): 1111111111111111" in out
    assert "2222222222222222  Other Mod 1.2.3 (downloaded)" in out
    assert "3333333333333333  unknown on this machine" in out


def test_server_config(tmp_path, monkeypatch):
    proj = tmp_path / "mods" / "MyMod"
    proj.mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n GUID "1111111111111111"\n TITLE "My Mod"\n'
                                      ' Dependencies {\n  "58D0FB3206B6F859" "2222222222222222"\n }\n}\n')
    dl = tmp_path / "profile" / "Other_2222222222222222"
    dl.mkdir(parents=True)
    (dl / "dev.gproj").write_text('GameProject {\n ID "Other"\n GUID "2222222222222222"\n}\n')
    (dl / "ServerData.json").write_text(json.dumps({"name": "Other Mod", "revision": {"version": "1.2.3"}}),
                                        encoding="utf-8-sig")
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    monkeypatch.setattr(addons, "PROFILES", [tmp_path / "profile"])
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    out = tmp_path / "servers" / "test.json"
    text = mod.write_server_config("MyMod", str(out), "Test", "{ECC61978EDCC2B5A}Missions/23_Campaign.conf")
    cfg = json.loads(out.read_text(encoding="utf-8"))
    assert {"bindAddress", "bindPort", "publicAddress", "publicPort", "a2s", "game"} == set(cfg)
    assert "gameHostBindPort" not in out.read_text(encoding="utf-8")
    assert [(m["modId"], m["version"]) for m in cfg["game"]["mods"]] == [("1111111111111111", ""), ("2222222222222222", "1.2.3")]
    assert f'-addonsDir "{proj.parent}"' in text
    mod.write_server_config("MyMod", str(out), "Test 2", "{ECC61978EDCC2B5A}Missions/23_Campaign.conf")
    assert list((tmp_path / "backups").rglob("test.json"))
    with pytest.raises(Exception, match="inside the mod folder"):
        mod.write_server_config("MyMod", str(proj / "server.json"), "x", "{ECC61978EDCC2B5A}Missions/23_Campaign.conf")
    with pytest.raises(Exception, match="mission header reference"):
        mod.write_server_config("MyMod", str(out), "x", "Missions/23_Campaign.conf")


def test_mod_build_command_and_guards(tmp_path, monkeypatch):
    from pathlib import Path
    proj = tmp_path / "mods" / "MyMod"
    proj.mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n GUID "1111111111111111"\n}\n')
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    cmd = mod.build_command(Path("wb.exe"), proj / "addon.gproj", "MyMod", "PC", tmp_path / "out", "Prefabs")
    assert cmd[1:] == ["-gproj", str(proj / "addon.gproj"), "-wbModule=ResourceManager", "-builddata", "PC",
                       str(tmp_path / "out"), "MyMod", "-loadBuiltData", "-filterPath", "Prefabs"]
    with pytest.raises(Exception, match="mod folder"):
        mod.build("MyMod", str(proj / "out"))
    full = tmp_path / "full"
    full.mkdir()
    (full / "x").write_text("x")
    with pytest.raises(Exception, match="not empty"):
        mod.build("MyMod", str(full))
    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 5)])
    with pytest.raises(Exception, match="close Workbench first"):
        mod.build("MyMod", str(tmp_path / "new"))


def test_mod_build_refuses_installed_handlers(tmp_path, monkeypatch):
    proj = tmp_path / "mods" / "MyMod"
    local.handlers_dir(proj).mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n GUID "1111111111111111"\n}\n')
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    with pytest.raises(Exception, match="wb_handlers_remove"):
        mod.build("MyMod", str(tmp_path / "out"))
    assert not (tmp_path / "out").exists()


def test_build_log_skips_resource_leaks():
    log = """19:10:19.312  RESOURCES (E): Resource build failed. Resource file is not registered ($MyMod:a.json)
19:10:15.870     RESOURCES (W): resource not registered: @"$MyMod:a.json". Setting null GUID
19:10:15.900     RESOURCES (W): unrelated warning
19:10:21.432 ENGINE       : Game destroyed.
19:10:21.474 RESOURCES (E): ==== Resource leaks ====
19:10:21.474 RESOURCES (E): UI/Fonts/RobotoCondensed/RobotoCondensed_Regular.edds   1
19:10:21.474 RESOURCES (E): ui/fonts/robotomono_msdf_28.edds   1
19:10:21.500 SCRIPT    (E): a real error after the block"""
    errors, warnings, leaks = mod.scan_build_log(log, "MyMod")
    assert leaks == 2
    assert [e.split(": ", 1)[1] for e in errors] == [
        "Resource build failed. Resource file is not registered ($MyMod:a.json)", "a real error after the block"]
    assert len(warnings) == 1

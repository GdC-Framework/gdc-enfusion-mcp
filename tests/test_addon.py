"""Downloaded mods tools, on synthetic Workbench and game profiles."""

import json

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from builders import build_pak, build_rdb, write_addon
from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import addon

GAME = 'GameProject {\n ID "ArmaReforger"\n GUID "58D0FB3206B6F859"\n}\n'
URAL = "Prefabs/Vehicles/Wheeled/Ural4320/Ural4320.et"


def write_mod(profile, folder, guid, gid, name, version, files, guids=None):
    d = profile / folder
    d.mkdir(parents=True)
    (d / "addon.gproj").write_text(f'GameProject {{\n ID "{gid}"\n GUID "{guid}"\n}}\n', encoding="utf-8")
    (d / "ServerData.json").write_text(json.dumps({"id": guid, "name": name, "revision": {"version": version}}),
                                       encoding="utf-8")
    (d / "data.pak").write_bytes(build_pak(files))
    if guids:
        (d / "resourceDatabase.rdb").write_bytes(build_rdb([(p, 0x04, g) for p, g in guids.items()]))


@pytest.fixture
def profiles(tmp_path, monkeypatch):
    game = tmp_path / "game"
    write_addon(game, "data", GAME, {URAL: b"Vehicle {\n}\n"})
    monkeypatch.setenv("ENFUSION_GAME_PATH", str(game))
    wb, gm = tmp_path / "wb", tmp_path / "gm"
    write_mod(wb, "WCS_Armaments_629B2BA37EFFD577", "629B2BA37EFFD577", "WCS_Armaments", "WCS_Armaments", "9.0.1",
              {URAL: b"Vehicle : wcs {\n}\n", "Prefabs/WCS/Box.et": b"Box {\n}\n", "Assets/M.xob": b"XOB\x00bin"},
              guids={"Prefabs/WCS/Box.et": "1111111111111111"})
    write_mod(gm, "WCS_Armaments_629B2BA37EFFD577", "629B2BA37EFFD577", "WCS_Armaments", "WCS_Armaments", "9.0.0",
              {URAL: b"Vehicle : old {\n}\n"})
    write_mod(gm, "RHS-StatusQuo_595F2BF2F44836FB", "595F2BF2F44836FB", "RHS_Core", "RHS - Status Quo", "0.17",
              {URAL: b"Vehicle : rhs {\n}\n", "Worlds/Test_Layers/default.layer": b"Vehicle Ural1 {\n}\n"})
    monkeypatch.setattr(addons, "PROFILES", [wb, gm])
    return wb, gm


def test_select_newest_or_profile(profiles):
    mods = addon.all_mods()
    assert [(m.name, m.version) for m in addon.select(mods)] == [("RHS - Status Quo", "0.17"), ("WCS_Armaments", "9.0.1")]
    assert [m.version for m in addon.select(mods, "game") if m.id == "WCS_Armaments"] == ["9.0.0"]
    assert addon.find_mod(mods, "{629B2BA37EFFD577}")[0].version == "9.0.1"
    assert addon.find_mod(mods, "rhs_core")[0].name == "RHS - Status Quo"
    with pytest.raises(ToolError, match="Did you mean: RHS - Status Quo"):
        addon.find_mod(mods, "RHS")
    with pytest.raises(ToolError, match="not downloaded in the workbench profile"):
        addon.find_mod(mods, "RHS_Core", "workbench")


def test_browse_and_read(profiles):
    out = addon.browse("WCS_Armaments", "prefabs")
    assert "WCS_Armaments 9.0.1 [workbench]" in out and "Vehicles/" in out and "WCS/" in out
    assert "Box.et" in addon.browse("WCS_Armaments", "Prefabs/WCS", "*.et")

    out = addon.read("WCS_Armaments", URAL.lower())
    assert "Vehicle : wcs" in out
    assert "Other copy: WCS_Armaments 9.0.0 [game] (different content)" in out
    assert "overrides it" in out
    assert "Vehicle : old" in addon.read("WCS_Armaments", URAL, "game")
    assert "// Resource: {1111111111111111}Prefabs/WCS/Box.et" in addon.read("629B2BA37EFFD577", "{1111111111111111}Prefabs/WCS/Box.et")

    for args, msg in [(("WCS_Armaments", "Assets/M.xob"), "Binary"), (("WCS_Armaments", "Prefabs"), "directory"),
                      (("WCS_Armaments", "Nope.et"), "not found")]:
        with pytest.raises(ToolError, match=msg):
            addon.read(*args)


def test_search_overrides(profiles):
    out = addon.search(URAL)
    assert "2 file(s)" in out  # newest copy of each mod only
    assert "RHS - Status Quo 0.17 [game]: Prefabs/Vehicles/Wheeled/Ural4320/Ural4320.et" in out
    assert "WCS_Armaments 9.0.1 [workbench]" in out and "9.0.0" not in out
    assert "base game also has this path" in out
    assert "{1111111111111111}Prefabs/WCS/Box.et" in addon.search("box", type="prefab")
    assert "default.layer" in addon.search("test_layers", mod_ref="RHS_Core")
    assert "No file matching" in addon.search("zzz")


@pytest.mark.anyio
async def test_tools_over_mcp(profiles):
    async with Client(create_server()) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        assert {"addon_browse", "addon_read", "addon_search"} <= names
        r = await client.call_tool("addon_read", {"mod": "RHS_Core", "path": "Worlds/Test_Layers/default.layer"})
        assert not r.is_error and "Vehicle Ural1" in r.content[0].text
        r = await client.call_tool("addon_read", {"mod": "Unknown", "path": "x"})
        assert r.is_error

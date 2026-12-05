"""Game data model and block 1 tools, on a synthetic install (core <- data, rally as DLC)."""

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from builders import write_addon
from gdc_enfusion_mcp.game import data
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import game as tools

CORE = 'GameProject {\n ID "core"\n GUID "5614BBCCBB55ED1C"\n}\n'
DATA = ('GameProject {\n ID "ArmaReforger"\n GUID "58D0FB3206B6F859"\n'
        ' Dependencies {\n  "5614BBCCBB55ED1C"\n }\n AdditionalContent {\n  "6566A2D70498DA6B"\n }\n}\n')
RALLY = 'GameProject {\n ID "RallyDLC"\n GUID "6566A2D70498DA6B"\n Dependencies {\n  "58D0FB3206B6F859"\n }\n}\n'


@pytest.fixture
def game_root(tmp_path):
    write_addon(tmp_path, "core", CORE, {"ui/styles/default.styles": b"core"})
    write_addon(tmp_path, "data", DATA, {
        "UI/Styles/default.styles": b"data",
        "Prefabs/AI/SCR_AIWorld.et": b"SCR_AIWorld {\n}\n",
        "Prefabs/World/Game/TimeAndWeatherManager.et": b"\xef\xbb\xbfTimeAndWeatherManagerEntity {\n}\n",
        "Assets/Model.xob": b"XOB\x00\x01binary",
    }, guids={"Prefabs/World/Game/TimeAndWeatherManager.et": "A3BAF78F6F03315B",
              "Prefabs/AI/SCR_AIWorld.et": "E0A05C76552E7F58"})
    write_addon(tmp_path, "rally", RALLY, {
        "Prefabs/AI/SCR_AIWorld.et": b"SCR_AIWorld : rally {\n}\n",
        "Prefabs/Rally/Car.et": b"Car {\n}\n",
    })
    return tmp_path


@pytest.fixture
def game(game_root):
    return data.load(game_root)


def test_addon_priority(game):
    assert [(a.folder, a.is_additional) for a in game.addons] == [("data", False), ("core", False), ("rally", True)]
    assert [v.addon for v in game.versions("ui/styles/default.styles")] == ["data", "core"]
    assert [v.addon for v in game.versions("Prefabs/AI/SCR_AIWorld.et")] == ["data", "rally"]
    assert game.version("prefabs/rally/car.et").addon == "rally"


def test_normalize():
    assert data.normalize("{A3BAF78F6F03315B}\\Prefabs//World/") == "prefabs/world"


def test_browse(game):
    out = tools.browse(game, "prefabs/ai")
    assert "Path: Prefabs/AI" in out
    assert "(also in: rally)" in out
    root = tools.browse(game, "")
    assert "UI/" in root and "ui/" not in root
    with pytest.raises(ToolError):
        tools.browse(game, "Nope")
    assert "Car.et" not in tools.browse(game, "Prefabs/Rally", "*.conf")


def test_read(game):
    out = tools.read(game, "{A3BAF78F6F03315B}prefabs/world/game/TimeAndWeatherManager.et")
    assert "// Resource: {A3BAF78F6F03315B}Prefabs/World/Game/TimeAndWeatherManager.et" in out
    assert out.endswith("\nTimeAndWeatherManagerEntity {\n}\n")  # BOM stripped
    assert "rally {" in tools.read(game, "Prefabs/AI/SCR_AIWorld.et", addon="rally")
    assert "Also in: rally" in tools.read(game, "Prefabs/AI/SCR_AIWorld.et")
    for path, addon in [("Assets/Model.xob", None), ("Prefabs", None), ("Missing.et", None),
                        ("Prefabs/Rally/Car.et", "core")]:
        with pytest.raises(ToolError):
            tools.read(game, path, addon)


def test_search_and_resolve(game):
    out = tools.search(game, "timeandweather")
    assert "{A3BAF78F6F03315B}Prefabs/World/Game/TimeAndWeatherManager.et" in out
    assert "No prefab assets" in tools.search(game, "zzz", "prefab")
    assert tools.resolve(game, "{a3baf78f6f03315b}").startswith("{A3BAF78F6F03315B}Prefabs/World")
    assert "In addon(s): data, rally" in tools.resolve(game, "prefabs/ai/scr_aiworld.et")
    assert "WARNING" in tools.resolve(game, "{0000000000000001}Prefabs/AI/SCR_AIWorld.et")
    with pytest.raises(ToolError):
        tools.resolve(game, "Prefabs/Rally/Car.et")  # no GUID


@pytest.mark.anyio
async def test_tools_over_mcp(game_root, monkeypatch):
    monkeypatch.setenv("ENFUSION_GAME_PATH", str(game_root))
    async with Client(create_server()) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        assert {"game_browse", "game_read", "asset_search", "game_resource"} <= names
        r = await client.call_tool("game_resource", {"ref": "A3BAF78F6F03315B"})
        assert not r.is_error and "TimeAndWeatherManager.et" in r.content[0].text
        r = await client.call_tool("game_read", {"path": "Missing.et"})
        assert r.is_error

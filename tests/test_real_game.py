"""Checks against the installed game (skipped when it is not installed)."""

import pytest

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.game import data
from gdc_enfusion_mcp.tools import game as tools

ROOT = config.game_path()
pytestmark = pytest.mark.skipif(not (ROOT / "addons").is_dir(), reason="Arma Reforger not installed")


@pytest.fixture(scope="module")
def game():
    return data.get(str(ROOT))


def test_reference_guid(game):
    # Control reference from docs/formats.md.
    assert game.resource_name("Prefabs/World/Game/TimeAndWeatherManager.et") == \
        "{A3BAF78F6F03315B}Prefabs/World/Game/TimeAndWeatherManager.et"


def test_addons_and_overrides(game):
    assert [a.id for a in game.addons][:2] == ["ArmaReforger", "core"]
    assert game.version("UI/Imagesets/default.imageset").addon == "data"
    assert game.version("Prefabs/AI/SCR_AIWorld.et").addon == "data"


def test_read_prefab(game):
    out = tools.read(game, "Prefabs/World/Game/TimeAndWeatherManager.et")
    assert "TimeAndWeatherManagerEntity {" in out

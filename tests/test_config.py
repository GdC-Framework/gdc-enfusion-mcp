import os
from pathlib import Path

import pytest

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.workbench import local


@pytest.mark.skipif(os.name != "nt", reason="Windows known folder")
def test_documents_dir_is_the_windows_known_folder():
    # Follows a Documents folder moved by OneDrive: it need not be ~/Documents, but it exists.
    assert config.documents_dir().is_absolute()
    assert config.documents_dir().is_dir()


def test_profiles_follow_documents(monkeypatch, tmp_path):
    monkeypatch.delenv("ENFUSION_WORKBENCH_PROFILE", raising=False)
    monkeypatch.delenv("ENFUSION_GAME_PROFILE", raising=False)
    monkeypatch.setattr(config, "documents_dir", lambda: tmp_path / "OneDrive" / "Documents")
    games = tmp_path / "OneDrive" / "Documents" / "My Games"
    assert config.workbench_profile() == games / "ArmaReforgerWorkbench"
    assert config.game_profile() == games / "ArmaReforger"
    assert local.profile_dir() == games / "ArmaReforgerWorkbench" / "profile"
    assert addons.profiles() == [games / "ArmaReforgerWorkbench" / "addons", games / "ArmaReforger" / "addons"]


def test_profile_variables_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ENFUSION_WORKBENCH_PROFILE", str(tmp_path / "wb"))
    monkeypatch.setenv("ENFUSION_GAME_PROFILE", str(tmp_path / "game"))
    assert local.profile_dir() == Path(tmp_path / "wb" / "profile")
    assert addons.profiles() == [tmp_path / "wb" / "addons", tmp_path / "game" / "addons"]

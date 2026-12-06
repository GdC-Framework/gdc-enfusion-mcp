"""addon_snapshot, addon_diff and addon_exposure, on synthetic profiles, snapshots and project."""

import json
import shutil

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from builders import build_pak, build_rdb, write_addon
from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import addon_compare
from gdc_enfusion_mcp.workbench import local

GAME = 'GameProject {\n ID "ArmaReforger"\n GUID "58D0FB3206B6F859"\n}\n'
CSI = "A1B2C3D4E5F60718"
FOLDER = f"CSI_{CSI}"
TAG, GONE, MOVED, NEW_TAG = "AAAA000000000001", "BBBB000000000002", "CCCC000000000003", "EEEE000000000005"

OLD = {
    "Scripts/Game/NameTag.c": b"modded class SCR_NameTagData\n{\n\tvoid A();\n}\n",
    "Scripts/Game/Base.c": b"class CSI_Base\n{\n}\n",
    "Prefabs/Tag.et": b"Tag {\n color 1\n}\n",
    "Prefabs/Gone.et": b"Gone {\n}\n",
    "Prefabs/Moved.et": b"Moved {\n}\n",
    "Textures/T.edds": b"DDS\x00",
    "Assets/M.xob": b"XOB\x00bin",
    "../evil.c": b"class Evil {}\n",
}
NEW = {
    "Scripts/Game/NameTag.c": b"modded class SCR_NameTagData\n{\n\tvoid A();\n\tvoid B();\n}\nclass CSI_New : SCR_X\n{\n}\n",
    "Scripts/Game/Base.c": b"class CSI_Base\n{\n}\n",
    "Prefabs/Tag.et": b"Tag {\n color 2\n}\n",
    "Prefabs/Sub/Moved.et": b"Moved {\n}\n",
    "Textures/T.edds": b"DDS\x00\x00\x00",
    "Assets/M.xob": b"XOB\x00bon",
    "Configs/New.conf": b"New {\n}\n",
}


def write_csi(profile, version, files, guids, deps):
    d = profile / FOLDER
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    dep_block = "".join(f' "{g}"' for g in deps)
    (d / "addon.gproj").write_text(f'GameProject {{\n ID "CSI"\n GUID "{CSI}"\n Dependencies {{{dep_block} }}\n}}\n',
                                   encoding="utf-8")
    (d / "ServerData.json").write_text(json.dumps({"name": "COALITION Squad Interface", "revision": {"version": version}}),
                                       encoding="utf-8")
    (d / "data.pak").write_bytes(build_pak(files, compress={"Scripts/Game/NameTag.c"}))
    (d / "resourceDatabase.rdb").write_bytes(build_rdb([(p, 0x04, g) for p, g in guids.items()]))


@pytest.fixture
def env(tmp_path, monkeypatch):
    game = tmp_path / "game"
    write_addon(game, "data", GAME, {"Prefabs/Base.et": b"Base {\n}\n"})
    monkeypatch.setenv("ENFUSION_GAME_PATH", str(game))
    monkeypatch.setenv("ENFUSION_SNAPSHOT_DIR", str(tmp_path / "snapshots"))
    wb, gm = tmp_path / "wb", tmp_path / "gm"
    write_csi(wb, "1.8.0", OLD, {"Prefabs/Tag.et": TAG, "Prefabs/Gone.et": GONE, "Prefabs/Moved.et": MOVED},
              ["58D0FB3206B6F859"])
    write_csi(gm, "1.9.0", NEW, {"Prefabs/Tag.et": NEW_TAG, "Prefabs/Sub/Moved.et": MOVED},
              ["58D0FB3206B6F859", "1111222233334444"])
    monkeypatch.setattr(addons, "PROFILES", [wb, gm])

    proj = tmp_path / "MyProj"
    (proj / "Scripts/Game").mkdir(parents=True)
    (proj / "Prefabs").mkdir()
    (proj / "addon.gproj").write_text(f'GameProject {{\n ID "MyProj"\n GUID "9999000000000009"\n'
                                      f' Dependencies {{ "58D0FB3206B6F859" "{CSI}" }}\n}}\n', encoding="utf-8")
    (proj / "Scripts/Game/MyTag.c").write_text(
        "modded class SCR_NameTagData\n{\n}\n// class Commented : CSI_Base\nclass My : CSI_Base\n{\n}\n", encoding="utf-8")
    (proj / "Prefabs/My.et").write_text(
        f'My {{\n a "{{{TAG}}}Prefabs/Tag.et"\n b "{{{GONE}}}Prefabs/Gone.et"\n c "{{{MOVED}}}Prefabs/Moved.et"\n}}\n',
        encoding="utf-8")
    (proj / "Prefabs/Tag.et").write_text("Tag {\n}\n", encoding="utf-8")
    (proj / "Prefabs/Tag.et.meta").write_text(f'MetaFileClass {{\n Name "{{{TAG}}}Prefabs/Tag.et"\n}}\n', encoding="utf-8")
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    return tmp_path, wb, gm


def test_snapshot_keeps_text_files_once(env):
    tmp, _, _ = env
    out = addon_compare.snapshot("CSI")
    assert out.count("  kept ") == 2 and "1.8.0 [workbench]" in out and "1.9.0 [game]" in out
    snap = tmp / "snapshots" / CSI / "1.8.0"
    m = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    assert m["version"] == "1.8.0" and m["guids"]["Prefabs/Gone.et"] == GONE
    assert m["dependencies"] == ["58D0FB3206B6F859"]
    assert m["files"]["Textures/T.edds"][2] is False and m["files"]["Prefabs/Tag.et"][2] is True
    assert (snap / "files/Scripts/Game/NameTag.c").read_bytes() == OLD["Scripts/Game/NameTag.c"]
    assert m["files"]["../evil.c"][2] is False and not (tmp / "snapshots" / CSI / "evil.c").exists()
    assert not (snap / "files" / "Textures").exists()

    again = addon_compare.snapshot("CSI", profile="workbench")
    assert "already" in again and "  kept " not in again and "Other snapshots of these mods:\n  COALITION Squad Interface: 1.9.0" in again


def test_snapshot_of_project_dependencies(env):
    out = addon_compare.snapshot(project="MyProj", profile="game")
    assert "kept     COALITION Squad Interface 1.9.0 [game]" in out
    with pytest.raises(ToolError, match="either mod or project"):
        addon_compare.snapshot()


def test_diff_between_profiles(env):
    out = addon_compare.diff("CSI")
    assert "Old: 1.8.0 [workbench]" in out and "New: 1.9.0 [game]" in out
    assert "Text files changed: 2" in out and "  Prefabs/Tag.et" in out and "  Scripts/Game/NameTag.c" in out
    assert "Text files added: 2" in out and "  Configs/New.conf" in out
    assert "Text files removed: 3" in out and "  Prefabs/Gone.et" in out
    assert "Binary files resized: 1" in out and "  Textures/T.edds" in out
    assert "Binary files of the same size: 1" in out
    assert "SCR_NameTagData (modded) changed — Scripts/Game/NameTag.c" in out
    assert "CSI_New (declares : SCR_X) added" in out and "CSI_Base" not in out
    assert f"{{{MOVED}}} Prefabs/Moved.et -> Prefabs/Sub/Moved.et" in out
    assert f"Prefabs/Tag.et: {{{TAG}}} -> {{{NEW_TAG}}}" in out
    assert "  + ? (1111222233334444)" in out


def test_diff_with_snapshot_after_update(env):
    _, wb, _ = env
    addon_compare.snapshot("CSI", profile="workbench")
    write_csi(wb, "1.9.0", NEW, {}, [])  # the sync replaced the Workbench copy
    out = addon_compare.diff("CSI")
    assert "Old: 1.8.0 [snapshot of" in out and "New: 1.9.0 [workbench]" in out
    assert "  Prefabs/Gone.et" in out and "SCR_NameTagData (modded) changed" in out
    assert "Text files changed: 2" in out
    one = addon_compare.diff("CSI", path="scripts/game/nametag.c")
    assert "-\tvoid A();" not in one and "+\tvoid B();" in one and "+class CSI_New : SCR_X" in one
    assert "Content not compared" in addon_compare.diff("CSI", path="Textures/T.edds")
    assert "Identical." in addon_compare.diff("CSI", old="1.9.0", new="game", path="Prefabs/Tag.et")


def test_diff_version_choice_errors(env):
    with pytest.raises(ToolError, match=r"No version \"2.0\" of COALITION Squad Interface. Available: 1.9.0 \[game\], 1.8.0"):
        addon_compare.diff("CSI", old="2.0")
    _, wb, _ = env
    shutil.rmtree(wb / FOLDER)
    with pytest.raises(ToolError, match="Nothing to compare"):
        addon_compare.diff("CSI")


def test_diff_marks_what_touches_a_project(env):
    out = addon_compare.diff("CSI", project="MyProj")
    section = out.split("Project MyProj:")[1]
    assert "Classes it modifies or inherits, changed by this update: 1" in section
    assert "SCR_NameTagData: project modded in Scripts/Game/MyTag.c" in section
    assert "Resources it references that the new version no longer has: 2" in section
    assert "Prefabs/Gone.et — Prefabs/My.et" in section and f"old GUID {{{TAG}}}" in section
    assert "Moved.et" not in section  # moved with its GUID: still found
    assert "Files it replaces that the update changed or removed: 1" in section and "    Prefabs/Tag.et" in section


def test_old_version_fetched_into_a_folder(env):
    tmp, wb, gm = env
    fetched = tmp / "download" / "addons"
    write_csi(fetched, "1.7.0", {"Prefabs/Gone.et": b"Gone {\n}\n"}, {"Prefabs/Gone.et": GONE}, [])
    out = addon_compare.snapshot(str(fetched / FOLDER))
    assert "kept     COALITION Squad Interface 1.7.0 [folder]" in out and f"{CSI}/1.7.0" in out
    diff = addon_compare.diff("CSI", old="1.7.0")
    assert "Old: 1.7.0 [snapshot of" in diff and "New: 1.9.0 [game]" in diff
    assert "COALITION Squad Interface 1.7.0 [folder]" in addon_compare.exposure("MyProj", str(fetched / FOLDER))
    with pytest.raises(ToolError, match="not a downloaded mod folder"):
        addon_compare.snapshot(str(tmp))


def test_exposure(env):
    out = addon_compare.exposure("MyProj", "CSI", profile="workbench")
    assert "Mod: COALITION Squad Interface 1.8.0 [workbench]" in out and "direct dependency of the project" in out
    assert "that the mod declares or modifies: 2" in out
    assert "  CSI_Base\n    project: inherits in Scripts/Game/MyTag.c\n    mod:     declares in Scripts/Game/Base.c" in out
    assert "  SCR_NameTagData\n    project: modded in Scripts/Game/MyTag.c" in out
    assert "the mod loaded last wins): 1\n  Prefabs/Tag.et\n" in out
    assert "Resources of the mod referenced by the project: 3, in 1 file(s)" in out
    assert f"{{{GONE}}}Prefabs/Gone.et — 1 file(s): Prefabs/My.et" in out

    newer = addon_compare.exposure("MyProj", "CSI")  # 1.9.0: Tag.et has a new GUID, Gone.et is gone
    assert "referenced by the project: 1, in 1 file(s)" in newer and f"{{{MOVED}}}Prefabs/Sub/Moved.et" in newer
    assert f"Prefabs/Tag.et: the mod's GUID is {{{NEW_TAG}}}" in newer


@pytest.mark.anyio
async def test_tools_over_mcp(env):
    async with Client(create_server()) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        assert {"addon_snapshot", "addon_diff", "addon_exposure"} <= names
        r = await client.call_tool("addon_diff", {"mod": "CSI", "limit": 1})
        assert not r.is_error and "... and 1 more" in r.content[0].text
        r = await client.call_tool("addon_exposure", {"project": "MyProj", "mod": "Unknown"})
        assert r.is_error

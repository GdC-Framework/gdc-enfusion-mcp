"""mod_conflicts on synthetic downloaded mods and a local project."""

import json
import os

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from builders import build_pak, write_addon
from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import mod_conflicts
from gdc_enfusion_mcp.workbench import local

BASE = "58D0FB3206B6F859"
GAME = f'GameProject {{\n ID "ArmaReforger"\n GUID "{BASE}"\n}}\n'
MED, LOBBY, PATCH, ACE1, ACE2 = "AAAA000000000001", "BBBB000000000002", "CCCC000000000003", "DDDD000000000004", "EEEE000000000005"


def shared_et(value):
    return f'Shared {{\n ID "1111"\n components {{\n  SCR_HealthComponent "{{5A1B000000000000}}" {{\n   m_fValue {value}\n  }}\n }}\n}}\n'.encode()


def write_mod(profile, guid, name, files, deps=(BASE,)):
    d = profile / f"{name.replace(' ', '')}_{guid}"
    d.mkdir(parents=True)
    dep_block = "".join(f' "{g}"' for g in deps)
    (d / "addon.gproj").write_text(f'GameProject {{\n ID "{name}"\n GUID "{guid}"\n Dependencies {{{dep_block} }}\n}}\n',
                                   encoding="utf-8")
    (d / "ServerData.json").write_text(json.dumps({"name": name, "revision": {"version": "1.0"}}), encoding="utf-8")
    (d / "data.pak").write_bytes(build_pak(files))


@pytest.fixture
def env(tmp_path, monkeypatch):
    game = tmp_path / "game"
    write_addon(game, "data", GAME, {"Prefabs/Base.et": b"Base {\n}\n"})
    monkeypatch.setenv("ENFUSION_GAME_PATH", str(game))
    wb = tmp_path / "wb"
    write_mod(wb, MED, "Medical", {
        "Scripts/Game/Char.c": b"modded class SCR_Char\n{\n\toverride void Update(float t)\n\t{\n\t\tif (t > 0) { DoA(); }\n\t}\n"
                               b"\toverride void Ok()\n\t{\n\t\tsuper.Ok();\n\t}\n"
                               b"\toverride void Heal()\n\t{\n\t\tsuper.Heal();\n\t}\n}\n",
        "Prefabs/Shared.et": shared_et(1),
        "Materials/M.emat": b"MatA",
        "Prefabs/Same.et": b"Same {\n}\n",
    })
    write_mod(wb, LOBBY, "Lobby", {
        "Scripts/Game/LobbyChar.c": b"modded class SCR_Char\n{\n\toverride void Update(float t)\n\t{\n\t\tsuper.Update(t);\n\t\tDoB();\n\t}\n"
                               b"\toverride void Ok()\n\t{\n\t\tsuper.Ok();\n\t}\n}\n",
        "Prefabs/Shared.et": shared_et(2),
        "Materials/M.emat": b"MatB",
        "Prefabs/Same.et": b"Same {\n}\n",
        "Sounds/a.acp": b"A", "Sounds/b.acp": b"B", "Sounds/c.acp": b"C",
    })
    write_mod(wb, PATCH, "Patch", {
        "Scripts/Game/Heal.c": b"modded class SCR_Char\n{\n\toverride void Heal()\n\t{\n\t\t// super.Heal();\n\t\tFix();\n\t}\n}\n",
    }, deps=(BASE, MED))
    for guid, name in ((ACE1, "ACE One"), (ACE2, "ACE Two")):
        write_mod(wb, guid, name, {"Scripts/Game/Foo.c": b"modded class Foo\n{\n\toverride void Bar()\n\t{\n\t}\n}\n"})
    monkeypatch.setattr(addons, "PROFILES", [wb])

    proj = tmp_path / "MyProj"
    (proj / "Sounds").mkdir(parents=True)
    (proj / "addon.gproj").write_text(f'GameProject {{\n ID "MyProj"\n TITLE "My Project"\n GUID "9999000000000009"\n'
                                      f' Dependencies {{ "{BASE}" "{LOBBY}" }}\n}}\n', encoding="utf-8")
    for n in "abc":
        (proj / "Sounds" / f"{n}.acp").write_bytes(b"mine " + n.encode())
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    return tmp_path


def test_override_without_super_loaded_last_kills_the_others(env):
    out = mod_conflicts.conflicts(["Lobby", "Medical"])
    assert "Load order: 2 mods" in out and "   1. Lobby 1.0 [workbench]" in out and "   2. Medical 1.0" in out
    assert "Method conflicts (an override without super): 1" in out
    assert "SCR_Char.Update: Medical [no super] -> Lobby" in out
    assert "never run: Lobby" in out
    assert "load Medical before Lobby — NOT the case" in out
    assert "Ok" not in out.split("File conflicts")[0].replace("Lobby", "")  # every Ok() calls super


def test_good_order_and_file_conflicts(env):
    out = mod_conflicts.conflicts(["Medical", "Lobby"])
    assert "SCR_Char.Update: Lobby -> Medical [no super]" in out and "never run: none" in out
    assert "already the case" in out
    files = out.split("File conflicts:")[1]
    assert files.startswith(" 2 ")
    assert "Prefabs/Shared.et — same property set differently (1): Medical < Lobby" in files
    assert "m_fValue: Medical = 1; Lobby = 2" in files
    assert "Materials/M.emat — replaced whole: Medical < Lobby" in files
    assert "Same.et" not in files  # identical copies


def test_local_project_and_dependencies(env):
    out = mod_conflicts.conflicts(["My Project", "Patch"])
    assert "   1. Lobby 1.0 [workbench]  (brought by My Project)" in out
    assert "   2. My Project [local project]" in out and "   3. Medical 1.0 [workbench]  (brought by Patch)" in out
    assert "Sounds/ — 3 files replaced whole: Lobby < My Project: a.acp, b.acp, c.acp" in out
    # Patch replaces Heal of its own dependency (its super call is commented out)
    assert "SCR_Char.Heal: Patch [no super] -> Medical" in out
    assert "Patch depends on Medical and replaces it on purpose" in out


def test_families_and_two_skippers(env):
    out = mod_conflicts.conflicts(["ACE One", "ACE Two"])
    assert "Foo.Bar: ACE Two [no super] -> ACE One [no super]" in out and "no load order keeps them all" in out
    quiet = mod_conflicts.conflicts(["ACE One", "ACE Two"], families={"ACE": ["ACE "]})
    assert "Method conflicts (an override without super): 0" in quiet and "Families" in quiet


def test_server_config(env, tmp_path):
    cfg = tmp_path / "server.json"
    cfg.write_text(json.dumps({"game": {"mods": [{"modId": MED, "name": "Medical"}, {"modId": LOBBY},
                                                 {"modId": "DEAD000000000000", "name": "Ghost"}]}}), encoding="utf-8")
    out = mod_conflicts.conflicts(server_config=str(cfg))
    assert f"from server config {cfg}" in out and "Not found on this machine (left out): DEAD000000000000 (Ghost)" in out
    assert "already the case" in out
    with pytest.raises(ToolError, match="Give mods"):
        mod_conflicts.conflicts()
    with pytest.raises(ToolError, match='No mod named "Nope"'):
        mod_conflicts.conflicts(["Nope"])


def test_candidate_folder_appended_to_server_config(env, tmp_path):
    cfg = tmp_path / "server.json"
    cfg.write_text(json.dumps({"mods": [{"modId": LOBBY}]}), encoding="utf-8")
    # A candidate downloaded outside the profiles, with a dependency next to it
    dl = tmp_path / "download" / "addons"
    write_mod(dl, "FFFF000000000006", "Candidate",
              {"Scripts/Game/Cand.c": b"modded class SCR_Char\n{\n\toverride void Update(float t)\n\t{\n\t}\n}\n"},
              deps=(BASE, "1234000000000007"))
    write_mod(dl, "1234000000000007", "CandDep", {"Materials/M.emat": b"MatDep"})
    cand = next(dl.glob("Candidate_*"))
    out = mod_conflicts.conflicts([str(cand)], server_config=str(cfg))
    assert "+ the given mods (at the end, or in their place when listed)" in out
    assert "   2. CandDep 1.0 [folder]  (brought by Candidate)" in out and "   3. Candidate 1.0 [folder]" in out
    assert "SCR_Char.Update: Candidate [no super] -> Lobby" in out and "never run: Lobby" in out
    assert "Materials/M.emat — replaced whole: Lobby < CandDep" in out


def write_project(parent, guid, name, files, deps=(BASE,)):
    d = parent / name
    d.mkdir(parents=True)
    dep_block = "".join(f' "{g}"' for g in deps)
    (d / "addon.gproj").write_text(f'GameProject {{\n ID "{name}"\n GUID "{guid}"\n Dependencies {{{dep_block} }}\n}}\n',
                                   encoding="utf-8")
    for rel, data in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(data)
    return d


FIX = "ABCD000000000008"
FIX_FILES = {"Scripts/Game/Fix.c": b"modded class SCR_Char\n{\n\toverride void Update(float t)\n\t{\n\t}\n}\n"}


def test_local_project_folder_keeps_its_place_in_the_server_list(env, tmp_path):
    # A local project the Workbench has not opened lately: listed by the server, unknown until given by path
    fix = write_project(tmp_path / "repo", FIX, "Fix", FIX_FILES, deps=(BASE, LOBBY))
    cfg = tmp_path / "server.json"
    cfg.write_text(json.dumps({"mods": [{"modId": LOBBY}, {"modId": FIX, "name": "Fix"}, {"modId": MED}]}),
                   encoding="utf-8")
    out = mod_conflicts.conflicts(server_config=str(cfg))
    assert f"Not found on this machine (left out): {FIX} (Fix)" in out
    out = mod_conflicts.conflicts([str(fix)], server_config=str(cfg))
    assert "Not found" not in out and "in their place when listed" in out
    assert "   2. Fix [local project]" in out and "   3. Medical 1.0 [workbench]" in out
    assert "SCR_Char.Update: Medical [no super] -> Fix [no super] -> Lobby" in out


def test_local_project_folder_not_a_project(env, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ToolError, match="not a downloaded mod folder"):
        mod_conflicts.conflicts([str(empty)])


def test_project_dirs_env(env, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    write_project(repo, FIX, "Fix", FIX_FILES)
    (repo / "NotAProject").mkdir()
    monkeypatch.setenv("ENFUSION_PROJECT_DIRS", os.pathsep.join([str(tmp_path / "missing"), str(repo)]))
    assert addons.known_addons()[FIX].kind == "local project"
    assert local.project_dirs()["Fix"] == repo / "Fix"
    assert local.project_dirs()["MyProj"] == tmp_path / "MyProj"  # the recent projects still come first
    out = mod_conflicts.conflicts(["Fix", "Lobby"])
    assert "   1. Fix [local project]" in out


@pytest.mark.anyio
async def test_over_mcp(env):
    async with Client(create_server()) as client:
        r = await client.call_tool("mod_conflicts", {"mods": ["Lobby", "Medical"], "families": {"X": ["Nothing"]}})
        assert not r.is_error and "never run: Lobby" in r.content[0].text

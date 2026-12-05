"""log_summary on a synthetic client console.log."""

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import logs

LOG = """---------------------------------------------
Log C:\\logs\\console.log started at 2026-11-07 16:43:01 (2026-11-07 15:43:01 UTC)

16:43:01.042 ENGINE       : Initializing engine, version 193322
16:43:13.023 INIT         : Creating game instance(ArmaReforgerScripted), version 1.9.0.37 built 2026-10-27 15:39:59 UTC.
16:43:14.620 DEFAULT      : [SaveGameManager] Starting new playthrough nr.0 '' for mission '{9675DD190A21D0D4}Missions/X.conf'.
16:43:20.000  RESOURCES (E): Failed to load ''
16:43:20.001  RESOURCES (E): Failed to load ''
16:43:21.000   WORLD     (E): Unknown keyword/data 'SlotMappers' at offset 1371(0x55b)
16:43:21.001   WORLD     (E): Unknown keyword/data 'SlotMappers' at offset 99(0x63)
16:43:22.000  SCRIPT    (W): something odd
16:44:04.798 BACKEND      : Authenticated player: rplIdentity=0x00000000 identityId=abc name=Warzen Kamor
16:44:38.531   SCRIPT    (E): Virtual Machine Exception

Reason: NULL pointer to instance. Variable 'entityResource'

Class:      'SCR_ContentBrowserEditorComponent'
Function: 'ExtractEditableUIInfoFromPrefab'
Stack trace:
scripts/Game/Editor/SCR_EditableEntityUIInfo.c:232 Function ExtractEditableUIInfoFromPrefab
scripts/Game/Editor/SCR_ContentBrowserEditorComponent.c:1486 Function EOnEditorActivateAsync
16:44:38.573   RPL       (E): RplCreationError: Number of items mismatch. expected=37, created=24, nodeId=0x80000C5A, node='Ural.xob'
16:44:38.622 RPL          : Client L2 connection destroyed
16:44:38.656 NETWORK      : Player disconnected: connectionID=0
"""


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "logs_2026-11-07_16-43-01"
    d.mkdir()
    (d / "console.log").write_text(LOG, encoding="utf-8")
    (d / "crash.log").write_text("x", encoding="utf-8")
    return d


def test_summary(folder):
    out = logs.summary(str(folder))
    assert "Other files in the folder: crash.log" in out
    assert "version 1.9.0.37" in out and "started at 2026-11-07 16:43:01" in out
    timeline = out.split("Timeline")[1].split("Errors:")[0]
    assert timeline.index("[mission] {9675DD190A21D0D4}Missions/X.conf") < timeline.index("Authenticated player: Warzen Kamor")
    assert ("[script] Virtual Machine Exception — Reason: NULL pointer to instance. Variable 'entityResource'; "
            "Class: 'SCR_ContentBrowserEditorComponent'; Function: 'ExtractEditableUIInfoFromPrefab'; "
            "at scripts/Game/Editor/SCR_EditableEntityUIInfo.c:232") in timeline
    assert "EOnEditorActivateAsync" not in timeline  # first stack line only
    assert timeline.index("RplCreationError") < timeline.index("Client L2 connection destroyed")
    # Errors grouped with numbers ignored; most frequent first.
    assert "Errors: 6 in 4 kinds; warnings: 1." in out
    assert "2 × RESOURCES  (first 16:43:20.000)  Failed to load ''" in out
    assert "2 × WORLD  (first 16:43:21.000)  Unknown keyword/data 'SlotMappers' at offset 1371(0x55b)" in out


def test_summary_file_and_errors(folder, tmp_path):
    assert "File: " in logs.summary(str(folder / "console.log"), top=1)
    assert "... and 3 more kinds" in logs.summary(str(folder / "console.log"), top=1)
    with pytest.raises(ToolError):
        logs.summary(str(tmp_path / "missing.log"))
    with pytest.raises(ToolError, match="No console.log"):
        logs.summary(str(tmp_path))


@pytest.mark.anyio
async def test_tool_over_mcp(folder):
    async with Client(create_server()) as client:
        r = await client.call_tool("log_summary", {"path": str(folder)})
        assert not r.is_error and "RplCreationError" in r.content[0].text


def test_resource_leaks_report_not_counted():
    lines = """19:10:19.312  RESOURCES (E): Resource build failed ($MyMod:a.json)
19:10:21.474 RESOURCES (E): ==== Resource leaks ====
19:10:21.474 RESOURCES (E): UI/Fonts/RobotoCondensed/RobotoCondensed_Regular.edds   1
19:10:21.474 RESOURCES (E): ui/fonts/robotomono_msdf_28.edds   3
19:10:21.500 SCRIPT    (E): a real error after the block""".splitlines()
    s = logs.summarize_text(lines)
    assert s.leaks == 2
    assert sorted(g.example for g in s.errors.values()) == ["Resource build failed ($MyMod:a.json)",
                                                            "a real error after the block"]

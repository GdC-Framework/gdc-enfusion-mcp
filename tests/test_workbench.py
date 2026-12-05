import socket
import struct

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fake_workbench import FakeWorkbench
from gdc_enfusion_mcp.tools import wb_admin
from gdc_enfusion_mcp.workbench import client as wb, local


@pytest.fixture
def fake(monkeypatch):
    srv = FakeWorkbench({
        "GetLoadedProjects": lambda p: {"Loaded Projects": ["ArmaReforger", "MyMod"]},
        "GDC_EMCP_WB_Ping": lambda p: {"status": "ok", "mode": "edit"},
        "Fails": lambda p: "Error: something broke",
    })
    monkeypatch.setenv("ENFUSION_WORKBENCH_PORT", str(srv.port))
    yield srv
    srv.close()


def test_encode_matches_wire_format():
    buf = wb.encode_request("GDC_EMCP_WB_Ping", {"x": 1}, client_id="C")
    assert buf[:4] == struct.pack("<i", 1)
    assert buf[4:13] == struct.pack("<i", 1) + b"C" + struct.pack("<i", 7)[:4]
    assert buf.endswith(b'{"x": 1, "APIFunc": "GDC_EMCP_WB_Ping"}')


def test_decode_errors():
    with pytest.raises(wb.WorkbenchApiError) as e:
        wb.decode_response(struct.pack("<i", 5) + b"Error")
    assert not e.value.missing_function
    assert wb.decode_response(struct.pack("<i", 2) + b"Ok") == {}
    with pytest.raises(wb.ProtocolError):
        wb.decode_response(struct.pack("<i", 50) + b"Ok")


def test_call_round_trip(fake):
    api = wb.NetApi(port=fake.port)
    assert api.call("GetLoadedProjects") == {"Loaded Projects": ["ArmaReforger", "MyMod"]}
    client, ctype, params = fake.requests[-1]
    assert (client, ctype, params["APIFunc"]) == ("EnfusionPy", "JsonRPC", "GetLoadedProjects")
    with pytest.raises(wb.WorkbenchApiError) as e:
        api.call("GDC_EMCP_WB_Nope")
    assert e.value.missing_function
    with pytest.raises(wb.WorkbenchApiError, match="something broke"):
        api.call("Fails")


def test_unavailable():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens on this port any more
    with pytest.raises(wb.WorkbenchUnavailable):
        wb.NetApi(port=port).call("GDC_EMCP_WB_Ping", timeout=2)


def test_probe_with_and_without_handlers(fake):
    p = wb_admin.probe(wb.NetApi(port=fake.port))
    assert p["net_api"] and p["handlers"] and p["mode"] == "edit" and p["projects"] == ["ArmaReforger", "MyMod"]
    del fake.handlers["GDC_EMCP_WB_Ping"]
    p = wb_admin.probe(wb.NetApi(port=fake.port))
    assert p["net_api"] and not p["handlers"] and not p["error"]


def test_status_text(fake, monkeypatch):
    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 42)])
    out = wb_admin.status()
    assert "pid 42" in out and "answering" in out and "loaded (mode: edit)" in out


@pytest.fixture
def mod(tmp_path, monkeypatch):
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr(local, "running_processes", lambda: [])
    d = tmp_path / "MyMod"
    d.mkdir()
    (d / "addon.gproj").write_text("GameProject {\n}\n")
    return d


def test_handlers_install_and_remove(mod, tmp_path):
    gproj = str(mod / "addon.gproj")
    assert local.handlers_state(mod) == "absent"
    out = wb_admin.handlers_install(gproj)
    assert "Installed 19 handler scripts" in out and "wb_handlers_remove" in out
    assert not (local.handlers_dir(mod) / "GDC_EMCP_WB_ExecuteAction.c").exists()  # debug tool, never installed
    assert local.handlers_state(mod) == "current"
    # A modified copy is backed up before being replaced.
    (local.handlers_dir(mod) / "GDC_EMCP_WB_Ping.c").write_text("// edited")
    assert local.handlers_state(mod) == "different"
    out = wb_admin.handlers_install(gproj)
    assert "Previous content saved to" in out
    assert list((tmp_path / "backups").rglob("GDC_EMCP_WB_Ping.c"))[0].read_text() == "// edited"
    out = wb_admin.handlers_remove(gproj)
    assert "Removed" in out and not (mod / "Scripts" / "WorkbenchGame").exists()
    assert "nothing to remove" in wb_admin.handlers_remove(gproj)


def test_former_handler_folder(mod, tmp_path):
    gproj = str(mod / "addon.gproj")
    legacy = mod / "Scripts" / "WorkbenchGame" / "EnfusionMCP"
    legacy.mkdir(parents=True)
    (legacy / "EMCP_WB_Ping.c").write_text("// old")
    assert local.handlers_dir(mod).name == "GDC_EnfusionMCP"
    assert local.handlers_state(mod) == "different"
    # Installing replaces the former folder (backed up), so that only one set of handlers is loaded.
    wb_admin.handlers_install(gproj)
    assert not legacy.exists() and local.handlers_state(mod) == "current"
    assert list((tmp_path / "backups").rglob("EMCP_WB_Ping.c"))[0].read_text() == "// old"
    # Removing deletes a former folder too.
    legacy.mkdir()
    wb_admin.handlers_remove(gproj)
    assert not (mod / "Scripts" / "WorkbenchGame").exists()


def test_launch_refuses_when_running(mod, monkeypatch):
    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 7)])
    monkeypatch.setattr(local, "launch", lambda *a: pytest.fail("must not launch"))
    with pytest.raises(ToolError, match="already running"):
        wb_admin.launch(str(mod / "addon.gproj"))


def test_bad_gproj(tmp_path):
    with pytest.raises(ToolError):
        wb_admin.handlers_install(str(tmp_path / "nope.gproj"))


def test_launch_record(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 5)])
    local.record_launch(5, tmp_path / "a.gproj")
    local.record_launch(9, tmp_path / "b.gproj")  # pid 5 still running: kept
    assert set(local.launched()) == {5, 9}
    monkeypatch.setattr(local, "running_processes", lambda: [])
    local.record_launch(11, tmp_path / "c.gproj")  # closed instances dropped
    assert set(local.launched()) == {11}
    local.forget_launch(11)
    assert local.launched() == {}


def test_main_window():
    assert wb_admin.main_window([(1, "anything")]) == (1, "anything")
    assert wb_admin.main_window([(1, "World Editor"), (2, "Arma Reforger Workbench")]) == (2, "Arma Reforger Workbench")
    assert wb_admin.main_window([(1, "World Editor"), (2, "Script Editor")]) is None
    assert wb_admin.main_window([]) is None


def test_close(tmp_path, monkeypatch, fake):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(wb_admin.time, "sleep", lambda s: None)
    monkeypatch.setattr(local, "running_processes", lambda: [])
    assert "not running" in wb_admin.close()
    # A Workbench not started by wb_launch is never touched.
    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 7)])
    monkeypatch.setattr(local, "request_close", lambda h: pytest.fail("must not close"))
    with pytest.raises(ToolError, match="not started by wb_launch"):
        wb_admin.close()
    # Ours, but the main window is ambiguous: nothing is sent.
    local.record_launch(7, tmp_path / "a.gproj")
    monkeypatch.setattr(local, "top_windows", lambda pid: [(1, "World Editor"), (2, "Script Editor")])
    with pytest.raises(ToolError, match="main window"):
        wb_admin.close()
    # Ours, still running at the deadline (a save dialog): reported, never killed, pid kept.
    sent = []
    monkeypatch.setattr(local, "top_windows", lambda pid: [(3, "Arma Reforger Workbench"), (1, "World Editor")])
    monkeypatch.setattr(local, "request_close", lambda h: sent.append(h) or True)
    out = wb_admin.close(wait_seconds=5)
    assert sent == [3] and "Still running" in out and "mode: edit" in out and 7 in local.launched()
    # Ours, exits: record cleared.
    calls = iter([[("ArmaReforgerWorkbenchSteamDiag.exe", 7)], []])
    monkeypatch.setattr(local, "running_processes", lambda: next(calls, []))
    assert "has closed" in wb_admin.close(wait_seconds=5)
    assert local.launched() == {}

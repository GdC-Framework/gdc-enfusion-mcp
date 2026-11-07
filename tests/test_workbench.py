import socket
import struct

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from fake_workbench import FakeWorkbench
from enfusion_mcp.tools import wb_admin
from enfusion_mcp.workbench import client as wb, local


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
    assert "Installed 18 handler scripts" in out and "wb_handlers_remove" in out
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

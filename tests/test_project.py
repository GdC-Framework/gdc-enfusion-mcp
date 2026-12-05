import pytest
from mcp.server.mcpserver.exceptions import ToolError

from gdc_enfusion_mcp.tools import project
from gdc_enfusion_mcp.workbench import local


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / "My Mod"
    (root / "Prefabs" / "New").mkdir(parents=True)
    (root / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n}\n')
    (root / "Prefabs" / "New" / "A.et").write_bytes(b"GenericEntity {\r\n}\r\n")
    # Registered at "Prefabs/Old/A.et", then moved: the .meta keeps the former path.
    (root / "Prefabs" / "New" / "A.et.meta").write_text('MetaFileClass {\n Name "{0123456789ABCDEF}Prefabs/Old/A.et"\n}\n')
    (root / "data.bin").write_bytes(b"\x00\x01\x02")
    (root / ".git").mkdir()
    monkeypatch.setattr(local, "recent_projects", lambda: [root / "addon.gproj"])
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    return root


def test_project_designation(proj):
    for designation in ("MyMod", str(proj / "addon.gproj"), str(proj)):
        assert project.project_dir(designation) == proj
    with pytest.raises(ToolError, match="Unknown project"):
        project.project_dir("Nope")


def test_paths_stay_inside(proj):
    for bad in ("../x", "Prefabs/../../x"):
        with pytest.raises(ToolError):
            project.read("MyMod", bad)


def test_browse_hides_meta_and_dotfiles_and_shows_real_path(proj):
    out = project.browse("MyMod", "Prefabs/New")
    assert "A.et" in out and "A.et.meta" not in out
    assert "{0123456789ABCDEF}Prefabs/New/A.et" in out
    assert ".git" not in project.browse("MyMod")


def test_read(proj):
    out = project.read("MyMod", "Prefabs/New/A.et")
    assert "// Resource: {0123456789ABCDEF}Prefabs/New/A.et (its .meta still records the former path Prefabs/Old/A.et)" in out
    assert "CRLF line endings" in out and out.endswith("GenericEntity {\r\n}\r\n")
    with pytest.raises(ToolError, match="Binary"):
        project.read("MyMod", "data.bin")


def test_write_backs_up_and_reports_line_endings(proj, tmp_path):
    out = project.write("MyMod", "Prefabs/New/A.et", "GenericEntity {\n}\n")
    assert "Previous version saved" in out and "CRLF -> LF" in out
    assert list((tmp_path / "backups").rglob("A.et"))[0].read_bytes() == b"GenericEntity {\r\n}\r\n"
    assert "Unchanged" in project.write("MyMod", "Prefabs/New/A.et", "GenericEntity {\n}\n")
    out = project.write("MyMod", "Scripts/Game/X.c", "class X {}\n")
    assert "New file" in out and (proj / "Scripts" / "Game" / "X.c").read_text() == "class X {}\n"
    with pytest.raises(ToolError, match="Folder does not exist"):
        project.write("MyMod", "Other/Y.c", "x", create_directories=False)


def test_resource(proj):
    assert project.resource("MyMod", "Prefabs/New/A.et").startswith("{0123456789ABCDEF}Prefabs/New/A.et")
    assert project.resource("MyMod", "0123456789abcdef").endswith(str(proj / "Prefabs" / "New" / "A.et"))
    assert "does not match" in project.resource("MyMod", "{FFFFFFFFFFFFFFFF}Prefabs/New/A.et")
    with pytest.raises(ToolError, match="not registered"):
        project.resource("MyMod", "addon.gproj")

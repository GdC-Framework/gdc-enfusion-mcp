import pytest

from gdc_enfusion_mcp.game import addons
from gdc_enfusion_mcp.tools import validate
from gdc_enfusion_mcp.workbench import local


@pytest.fixture
def mod(tmp_path, monkeypatch):
    root = tmp_path / "MyMod"
    (root / "Scripts" / "Game").mkdir(parents=True)
    (root / "Prefabs").mkdir()
    (root / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n GUID "1111111111111111"\n'
                                      ' Dependencies {\n  "58D0FB3206B6F859" "9999999999999999"\n }\n}\n')
    (root / "Scripts" / "Game" / "MM_Thing.c").write_text(
        "// class Commented : Nope {}\nclass MM_Thing : ScriptComponent {}\nclass MM_Other : MM_Thing {}\n"
        "class MM_Bad : NoSuchParentClass {}\nmodded class SCR_BaseGameMode {}\n")
    (root / "Scripts" / "Lost.c").write_text("class MM_Lost {}\n")
    (root / "Prefabs" / "A.et").write_text(
        'GenericEntity : "{44AF0871DDDD5119}PrefabLibrary/DefaultLibrary/Props/Civilian/BarrelMetal_01/BarrelMetal_01.et" {\n'
        ' components {\n  RplComponent "{523075B49AB5FFA5}" {\n  }\n }\n'
        ' Ref1 "{2222222222222222}Prefabs/B.et"\n Ref2 "{3333333333333333}Prefabs/Missing.et"\n}\n')
    (root / "Prefabs" / "A.et.meta").write_text('MetaFileClass {\n Name "{AAAAAAAAAAAAAAAA}Prefabs/A.et"\n}\n')
    (root / "Prefabs" / "B.et").write_text("GenericEntity {\n}\n")
    (root / "Prefabs" / "B.et.meta").write_text('MetaFileClass {\n Name "{4444444444444444}Prefabs/B.et"\n}\n')
    (root / "Prefabs" / "Broken.conf").write_text("Cfg {\n x 1\n")
    (root / "Prefabs" / "Broken.conf.meta").write_text('MetaFileClass {\n Name "{AAAAAAAAAAAAAAAA}Prefabs/Broken.conf"\n}\n')
    (root / "Prefabs" / "pÃ©tanque.emat").write_text("Mat {\n}\n")
    monkeypatch.setattr(local, "recent_projects", lambda: [root / "addon.gproj"])
    monkeypatch.setattr(addons, "PROFILES", [])
    return root


@pytest.fixture
def report(mod):
    return validate.validate("MyMod")


def test_gproj_unknown_dependency(report):
    assert "dependency 9999999999999999 is unknown on this machine" in report


def test_scripts(report):
    assert "Scripts/Lost.c: not in a script module folder" in report
    assert "class MM_Thing extends" not in report  # parent in the API data
    assert "class MM_Other extends" not in report  # parent defined by the mod itself
    assert "class MM_Bad extends NoSuchParentClass" in report
    assert "Commented" not in report and "SCR_BaseGameMode" not in report


def test_syntax_and_references(report):
    assert "Prefabs/Broken.conf: line 2: missing '}'" in report
    assert "{2222222222222222}Prefabs/B.et: a file exists at that path but its GUID is {4444444444444444}" in report
    assert "{3333333333333333}Prefabs/Missing.et: no such resource" in report
    assert "523075B49AB5FFA5" not in report  # a component id is not a resource reference
    assert "BarrelMetal_01.et" not in report  # base game resource


def test_resources(report):
    assert "GUID AAAAAAAAAAAAAAAA is used by several files" in report
    assert "pÃ©tanque.emat: file name with broken encoding" in report
    assert "pÃ©tanque.emat has no" not in report and "1 resources have no .meta" in report


def test_only_selected_checks(mod):
    out = validate.validate("MyMod", ["naming"])
    assert "[naming]" in out and "[scripts]" not in out


def test_installed_handlers_are_an_error(mod):
    assert "GDC_EnfusionMCP handler scripts are installed" not in validate.validate("MyMod")
    local.handlers_dir(mod).mkdir(parents=True)
    out = validate.validate("MyMod", ["scripts"])
    assert "ERROR   Scripts/WorkbenchGame/GDC_EnfusionMCP/: GDC_EnfusionMCP handler scripts are installed" in out
    assert "wb_handlers_remove" in out


def test_former_handler_folder_is_an_error(mod):
    (mod / "Scripts" / "WorkbenchGame" / "EnfusionMCP").mkdir(parents=True)
    assert "ERROR   Scripts/WorkbenchGame/EnfusionMCP/: GDC_EnfusionMCP handler scripts are installed" in         validate.validate("MyMod", ["scripts"])

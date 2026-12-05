import json

from gdc_enfusion_mcp import wiki_convert as wc


def test_headings_are_not_numbered_lists():
    out = wc.convert("== Setup ==\n=== World ===\ntext\n# first\n# second\n## sub\n# third")
    assert out.splitlines()[:2] == ["## Setup", ""]
    assert "### World" in out
    assert "1. first\n2. second\n  1. sub\n3. third" in out


def test_templates():
    out = wc.convert("Save ({{Controls|Ctrl|S}}). {{hl|File > Save}} {{Link|Arma Reforger:World Editor}} "
                     "{{Link|Arma Reforger:Prefabs Basics|prefabs}} {{GVI|armaR|1.6.0}} {{Icon|checked}} "
                     "{{Link/Enfusion|armaR|SCR_BaseGameMode}} {{armaR}}{{GameCategory|armaR|Modding}}")
    assert out == ("Save (Ctrl+S). `File > Save` World Editor prefabs (since 1.6.0) ✔ SCR_BaseGameMode "
                   "Arma Reforger")


def test_code_is_protected():
    out = wc.convert("Use <enforce inline>array<string> names;</enforce> or\n<enforce>\nmap<int, IEntity> m;\n'''x'''\n</enforce>")
    assert "`array<string> names;`" in out
    assert "```enforce\nmap<int, IEntity> m;\n'''x'''\n```" in out


def test_table_with_header_and_attributes():
    src = '{| class="wikitable"\n! Name !! Value\n|-\n| style="width:5em" | a || {{Link|Arma Reforger:B|b}}\n|-\n| c\n| d\n|}'
    assert wc.convert(src) == "| Name | Value |\n|---|---|\n| a | b |\n| c | d |"


def test_table_inside_a_template():
    src = ("{{Feature|important|Set geoposition!\n{{{!}} class=\"wikitable\"\n! !! Latitude\n{{!}}-\n"
           "{{!}} + {{!}}{{!}} North\n{{!}}}\n}}")
    out = wc.convert(src)
    assert out.startswith("**Important:** Set geoposition!")
    assert "|  | Latitude |\n|---|---|\n| + | North |" in out


def test_table_nested_in_a_cell_is_flattened():
    src = ("{|\n! Name !! Details\n|-\n| Soldier\n| <spoiler>{{{!}}\n{{!}}\n* Equipment:\n** Helmet\n{{!}}}\n</spoiler>\n"
           "|-\n| Medic\n| none\n|}")
    out = " ".join(wc.convert(src).split(" "))
    out = "\n".join(" ".join(line.split()) for line in out.split("\n"))
    assert "| Soldier | * Equipment: ** Helmet |" in out
    assert "| Medic | none |" in out and "|}" not in out


def test_unclosed_template_ends_with_its_paragraph():
    out = wc.convert("{{Feature|important|Never closed\n\n=== Next ===\n{{hl|ok}}")
    assert "Never closed" in out and "### Next" in out and "`ok`" in out and "{{" not in out


def test_links_and_bold():
    out = wc.convert("'''Bold''' ''it'' [[Arma Reforger:Script Editor|editor]] [[File:x.png|thumb]] "
                     "[https://example.org site] [[Category:X]]")
    assert out == "**Bold** *it* editor  site (https://example.org)"


def test_parse_export(tmp_path):
    xml = """<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">
<page><title>Arma Reforger:Test Page</title><ns>5050</ns><revision><timestamp>2026-11-06T00:00:00Z</timestamp>
<text>== Title ==
Some long enough text to pass the minimum length filter of the converter.</text></revision></page>
<page><title>Template:Link</title><ns>10</ns><revision><text>template body long enough to be kept if not filtered out</text></revision></page>
</mediawiki>"""
    path = tmp_path / "export.xml"
    path.write_text(xml, encoding="utf-8")
    pages = wc.parse_export(path)
    assert [p["title"] for p in pages] == ["Test Page"]
    assert pages[0]["url"] == "https://community.bistudio.com/wiki/Arma_Reforger:Test_Page"


def test_main_keeps_other_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    xml = tmp_path / "export.xml"
    xml.write_text('<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/"><page><title>Arma Reforger:P</title>'
                   "<ns>5050</ns><revision><text>A page body that is long enough to be kept by the converter.</text>"
                   "</revision></page></mediawiki>", encoding="utf-8")
    out = tmp_path / "pages.json"
    out.write_text(json.dumps([{"title": "Engine", "source": "enfusion", "content": "x"},
                               {"title": "Old", "source": "bistudio-wiki", "content": "y"}]), encoding="utf-8")
    assert wc.main([str(xml), str(out)]) == 0
    assert [(p["title"], p["source"]) for p in json.loads(out.read_text(encoding="utf-8"))] == \
        [("Engine", "enfusion"), ("P", "bistudio-wiki")]
    assert list((tmp_path / "backups").rglob("pages.json"))


def test_cli_help_and_missing_export(tmp_path, capsys):
    import pytest
    for argv in (["--help"], [], [str(tmp_path / "missing.xml")]):
        with pytest.raises(SystemExit) as exc:
            wc.main(argv)
        assert exc.value.code == (0 if argv == ["--help"] else 2)
    assert "no such file" in capsys.readouterr().err

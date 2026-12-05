from gdc_enfusion_mcp import api_scrape as s

CLASS_PAGE = """<html><body>
<div class="headertitle"><div class="title">SCR_Thing Interface Reference<div class="ingroups"><a class="el">Gameplay</a></div></div></div>
<div class="contents"><p>Brief text.</p>
<div class="textblock">ExamplesD:/jenkins/cpu/workspace/x/scripts/Game/A.c. Real description.</div>
<table class="memberdecls">
<tr class="heading"><td colspan="2"><h2><a id="pub-methods"></a>Public Member Functions</h2></td></tr>
<tr class="memitem:aaa"><td class="memItemLeft">void&#160;</td><td class="memItemRight"><a class="el" href="#aaa">OnGameModeEnd</a> (<a class="el" href="x.html">SCR_GameModeEndData</a> data)</td></tr>
<tr class="memdesc:aaa"><td class="mdescLeft"></td><td class="mdescRight">Called at the end.</td></tr>
<tr class="memitem:bbb"><td class="memItemLeft">bool&#160;</td><td class="memItemRight"><a class="el" href="#bbb">Find</a> (map&lt; string, int &gt; m, int n = 3)</td></tr>
<tr class="inherit_header pub_methods_interfaceBase"><td colspan="2">Public Member Functions inherited from Base</td></tr>
<tr class="memitem:ccc inherit pub_methods_interfaceBase"><td class="memItemLeft">void&#160;</td><td class="memItemRight"><a class="el" href="base.html#ccc">BaseMethod</a> ()</td></tr>
<tr class="heading"><td colspan="2"><h2><a id="pro-attribs"></a>Protected Attributes</h2></td></tr>
<tr class="memitem:ddd"><td class="memItemLeft">int&#160;</td><td class="memItemRight"><a class="el" href="#ddd">m_iCount</a></td></tr>
</table>
<a id="aaa"></a><h2 class="memtitle">OnGameModeEnd()</h2>
<div class="memitem"><div class="memdoc"><p>Called when game mode ends.</p><dl><dt>Parameters</dt><dd>data End game data</dd></dl></div></div>
</div></body></html>"""

HIERARCHY = """<html><body><table class="directory">
<tr id="row_0_"><td><a class="el">Managed</a></td></tr>
<tr id="row_0_0_"><td><a class="el">ScriptComponent</a></td></tr>
<tr id="row_0_0_0_"><td><a class="el">SCR_Thing</a></td></tr>
<tr id="row_0_1_"><td><a class="el">Other</a></td></tr>
</table></body></html>"""


def test_class_page(tmp_path):
    f = tmp_path / "interfaceSCR__Thing.html"
    f.write_text(CLASS_PAGE, encoding="utf-8")
    c = s.parse_class(f, "arma", "ArmaReforgerScriptAPIPublic")
    assert c["name"] == "SCR_Thing" and c["group"] == "Gameplay" and c["brief"] == "Brief text."
    assert "jenkins" not in c["description"] and "Real description." in c["description"]
    names = [m["name"] for m in c["methods"]]
    assert names == ["OnGameModeEnd", "Find"]  # first link only; inherited BaseMethod excluded
    end = c["methods"][0]
    assert end["description"] == "Called when game mode ends. Parameters data End game data"  # detail, block-spaced
    assert c["methods"][1]["params"] == [{"name": "m", "type": "map< string, int >", "defaultValue": ""},
                                         {"name": "n", "type": "int", "defaultValue": "3"}]
    assert [p["name"] for p in c["protectedProperties"]] == ["m_iCount"]
    assert c["docsUrl"].endswith("/ArmaReforgerScriptAPIPublic/interfaceSCR__Thing.html")


def test_hierarchy(tmp_path):
    f = tmp_path / "hierarchy.html"
    f.write_text(HIERARCHY, encoding="utf-8")
    nodes = {n["name"]: n["children"] for n in s.parse_hierarchy(f)}
    assert nodes == {"Managed": ["ScriptComponent", "Other"], "ScriptComponent": ["SCR_Thing"], "SCR_Thing": [], "Other": []}


def test_enums_from_scripts():
    src = """//! Kinds of resource
enum EResourceType
{
	INVALID = -1,
	SUPPLIES = 0,	//!< Supplies
	ELECTRICITY,
	/* commented */ FUEL
};
class X { int a; }
enum EFlags : int { A = 1 << 0, B = 1 << 1 }
"""
    enums = {e["name"]: e for e in s.parse_enums(src)}
    r = enums["EResourceType"]
    assert r["description"] == "Kinds of resource"
    assert [(v["name"], v["value"], v["description"]) for v in r["values"]] == [
        ("INVALID", "-1", ""), ("SUPPLIES", "0", "Supplies"), ("ELECTRICITY", "", ""), ("FUEL", "", "")]
    assert [v["value"] for v in enums["EFlags"]["values"]] == ["1 << 0", "1 << 1"]


def test_split_params_keeps_generics():
    assert [p["type"] for p in s.split_params("array<ref Tuple2<int, float>> a, out vector b")] == [
        "array<ref Tuple2<int, float>>", "out vector"]


def _no_scrape():
    raise AssertionError("the scrape must not start")


def test_cli_help_and_unknown_options_do_not_scrape(monkeypatch, capsys):
    import pytest
    monkeypatch.setattr(s, "scrape", _no_scrape)
    for argv, code in ((["--help"], 0), (["--bogus"], 2), (["--dry-run"], 2)):
        with pytest.raises(SystemExit) as exc:
            s.main(argv)
        assert exc.value.code == code
    assert "--dry-run FILE" in capsys.readouterr().out

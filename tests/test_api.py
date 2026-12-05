import json

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import api


def cls(name, source="arma", parents=(), children=(), group="", brief="", methods=(), props=(), **kw):
    return {
        "name": name, "source": source, "brief": brief, "description": kw.get("description", ""),
        "parents": list(parents), "children": list(children), "group": group, "sourceFile": "",
        "methods": [{"name": m, "returnType": "void", "signature": f"void {m} ()", "params": [], "description": ""}
                    for m in methods],
        "protectedMethods": [], "staticMethods": [], "enums": [],
        "properties": [{"name": p, "type": "int", "description": ""} for p in props],
        "protectedProperties": [], "docsUrl": f"https://docs/{name}",
    }


CLASSES = [
    cls("IEntity", "enfusion", children=["GenericEntity"], methods=["GetOrigin", "GetName"]),
    cls("GenericEntity", "enfusion", parents=["IEntity"], children=["ScriptComponent"], methods=["GetWorld"]),
    cls("ScriptComponent", "enfusion", parents=["GenericEntity"], children=["SCR_DamageComponent"],
        methods=["EOnFrame", "EOnInit"], group="Components"),
    cls("RplComponent", "enfusion", parents=["ScriptComponent"]),
    cls("SCR_DamageComponent", parents=["ScriptComponent"], methods=["OnDamage", "GetHealth"],
        brief="Handles damage.  \n More...", group="Components"),
    cls("RplComponent", methods=["IsOwner"], description="Base class for replication."),
    cls("EDamageType", props=["TRUE", "COLLISION", "MELEE", "FIRE"]),
]
GROUPS = [{"name": "Components", "description": "", "classes": ["ScriptComponent", "SCR_DamageComponent"]}]


@pytest.fixture
def idx():
    return api.build(CLASSES, GROUPS)


def test_search_scores_and_order(idx):
    assert [c["name"] for c in api.search_classes(idx, "rplcomponent")] == ["RplComponent", "RplComponent"]
    assert [c["name"] for c in api.search_classes(idx, "damage")][:2] == ["SCR_DamageComponent", "EDamageType"]
    assert [m.cls["name"] for m in api.search_methods(idx, "get")] == ["IEntity", "IEntity", "GenericEntity",
                                                                        "SCR_DamageComponent"]
    kinds = [k for k, _ in api.search_any(idx, "GetOrigin")]
    assert kinds == ["method"]


def test_enum_like_detection(idx):
    hits = api.search_enums(idx, "melee")
    assert [(m.kind, m.info["name"]) for m in hits] == [("enum-like", "EDamageType")]
    assert "enum-like EDamageType { TRUE, COLLISION, MELEE, FIRE }" in api.format_search(idx, "EDamageType", "enum")


def test_brief_on_one_line(idx):
    out = api.format_search(idx, "SCR_Damage", "class")
    assert "SCR_DamageComponent (arma, Components) — Handles damage." in out and "More..." not in out


def test_class_page(idx):
    out = api.format_class(idx, "scr_damagecomponent", inherited_levels=1)
    assert "Inheritance: IEntity > GenericEntity > ScriptComponent > SCR_DamageComponent" in out
    assert "### Inherited from ScriptComponent (enfusion): 2 methods" in out
    assert "(2 more ancestors not shown" in out
    assert "### Other classes in group Components (1)\nScriptComponent" in out


def test_class_defined_twice(idx):
    out = api.format_class(idx, "RplComponent")
    assert out.count("## RplComponent") == 2 and "defined by both sources" in out
    assert "IsOwner" in out and "Inheritance: IEntity > GenericEntity > ScriptComponent > RplComponent" in out
    single = api.format_class(idx, "RplComponent", source="arma")
    assert single.count("## RplComponent") == 1
    with pytest.raises(ToolError, match="Closest: RplComponent"):
        api.format_class(idx, "RplComp")


def test_components(idx):
    names = [c["name"] for c, _, _ in api.search_components(idx)]
    # Descendants of the component bases, plus any class named *Component (so ScriptComponent itself).
    assert names == ["RplComponent", "SCR_DamageComponent", "ScriptComponent"]
    (c, cats, handlers), = api.search_components(idx, event="ondamage")
    assert c["name"] == "SCR_DamageComponent" and cats == ["damage"] and [h["name"] for h in handlers] == ["OnDamage"]
    assert api.search_components(idx, category="vehicle") == []


@pytest.mark.anyio
async def test_api_over_mcp(tmp_path, monkeypatch):
    d = tmp_path / "api"
    d.mkdir()
    (d / "enfusion-classes.json").write_text(json.dumps([c for c in CLASSES if c["source"] == "enfusion"]))
    (d / "arma-classes.json").write_text(json.dumps([c for c in CLASSES if c["source"] == "arma"]))
    (d / "groups.json").write_text(json.dumps(GROUPS))
    monkeypatch.setenv("ENFUSION_DATA_DIR", str(tmp_path))
    async with Client(create_server()) as client:
        r = await client.call_tool("api_class", {"name": "IEntity"})
        assert not r.is_error and "GetOrigin" in r.content[0].text
        r = await client.call_tool("component_search", {"category": "damage"})
        assert "SCR_DamageComponent" in r.content[0].text


@pytest.mark.skipif(not (config.data_dir() / "api" / "arma-classes.json").is_file(), reason="no API data")
def test_real_api():
    idx = api.load(str(config.data_dir()))
    assert len(idx.classes) > 9000
    assert "Inheritance: BaseGameMode > SCR_BaseGameMode" in api.format_class(idx, "SCR_BaseGameMode", inherited_levels=0)


def test_missing_api_data_says_how_to_generate(tmp_path):
    with pytest.raises(ToolError, match="gdc-enfusion-mcp-api-scrape"):
        api.load(str(tmp_path / "nothing"))


def test_default_data_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("ENFUSION_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert config.data_dir() == tmp_path / "gdc-enfusion-mcp" / "data"
    monkeypatch.setenv("ENFUSION_DATA_DIR", str(tmp_path / "elsewhere"))
    assert config.data_dir() == tmp_path / "elsewhere"

import json

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.server import create_server
from gdc_enfusion_mcp.tools import wiki

PAGES = [
    {"title": "Replication", "source": "bistudio-wiki", "content": "Rpl basics. replication " * 10,
     "url": "https://community.bistudio.com/wiki/Arma_Reforger:Replication"},
    {"title": "Script Profiling", "source": "bistudio-wiki", "content": "wiki version", "url": "u"},
    {"title": "World Systems", "source": "enfusion", "content": "systems and replication"},
    {"title": "Script Profiling", "source": "enfusion", "content": "engine version"},
    {"title": "Big", "source": "enfusion", "content": "x" * 250_000},
]


@pytest.fixture
def pages(tmp_path):
    (tmp_path / "wiki").mkdir()
    path = tmp_path / "wiki" / "pages.json"
    path.write_text(json.dumps(PAGES), encoding="utf-8")
    return wiki.load(str(path))


def test_search_scoring(pages):
    # "replication": title match (10 + 1) beats content-only match (1).
    assert [p.title for p in wiki.search(pages, "replication")] == ["Replication", "World Systems"]
    assert wiki.search(pages, "  ") == []
    assert "No wiki page" in wiki.format_search(pages, "zzz")


def test_search_preview_lengths(pages):
    assert "preview, 250000 chars total" in wiki.format_search(pages, "big")
    assert "Source: BI Community Wiki (bistudio-wiki) — https://" in wiki.format_search(pages, "replication")


def test_read_duplicate_titles(pages):
    out = wiki.read(pages, "script profiling")
    assert "wiki version" in out and "Other page with this title in: enfusion" in out
    out = wiki.read(pages, "Script Profiling", source="enfusion")
    assert "engine version" in out and "Other page with this title in: bistudio-wiki" in out


def test_read_offset(pages):
    first = wiki.read(pages, "Big")
    assert "Characters 0-100000 of 250000" in first and "offset=100000" in first
    last = wiki.read(pages, "Big", offset=200_000)
    assert "Characters 200000-250000 of 250000" in last and "continues" not in last
    with pytest.raises(ToolError):
        wiki.read(pages, "Big", offset=250_000)


def test_read_missing_suggests(pages):
    with pytest.raises(ToolError, match='Did you mean: "Replication"'):
        wiki.read(pages, "replication guide")
    with pytest.raises(ToolError):
        wiki.read(pages, "Replication", source="enfusion")


@pytest.mark.anyio
async def test_wiki_over_mcp(tmp_path, monkeypatch):
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "pages.json").write_text(json.dumps(PAGES), encoding="utf-8")
    monkeypatch.setenv("ENFUSION_DATA_DIR", str(tmp_path))
    async with Client(create_server()) as client:
        r = await client.call_tool("wiki_read", {"title": "World Systems"})
        assert not r.is_error and "systems and replication" in r.content[0].text


@pytest.mark.skipif(not (config.data_dir() / "wiki" / "pages.json").is_file(), reason="no wiki data")
def test_real_wiki():
    pages = wiki.load(str(config.data_dir() / "wiki" / "pages.json"))
    assert len(pages) > 200
    assert wiki.search(pages, "replication", 1)
    out = wiki.read(pages, "Diag Menu")
    assert "offset=100000" in out


def test_search_exact_title_first():
    pages = (
        wiki.WikiPage("Script Editor: Autocomplete Plugin", "bistudio-wiki", "script editor plugin " * 5, None),
        wiki.WikiPage("Script Editor Plugin", "bistudio-wiki", "how to write one", None),
    )
    assert [p.title for p in wiki.search(pages, "script  editor PLUGIN")][0] == "Script Editor Plugin"
    # Without an exact title, the score decides as before.
    assert wiki.search(pages, "script editor")[0].title == "Script Editor: Autocomplete Plugin"


def test_missing_wiki_data_says_how_to_generate(tmp_path):
    with pytest.raises(ToolError, match="gdc-enfusion-mcp-wiki-convert"):
        wiki.load(str(tmp_path / "wiki" / "pages.json"))

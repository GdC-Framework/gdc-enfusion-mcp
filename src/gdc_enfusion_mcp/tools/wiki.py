"""Block 2: offline wiki (BI Community Wiki and Enfusion engine docs).

Pages come from <data>/wiki/pages.json, a list of
{"title", "source" ("bistudio-wiki" | "enfusion" | "arma"), "content", "url"?},
produced by the TS server's scraper (scripts/parse-wiki-export.ts from export.xml).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
PREVIEW_CHARS = 2000
SINGLE_RESULT_CHARS = 8000
READ_CHARS = 100_000

SOURCE_LABELS = {
    "bistudio-wiki": "BI Community Wiki",
    "enfusion": "Enfusion Engine docs",
    "arma": "Arma Reforger docs",
}

Source = Literal["bistudio-wiki", "enfusion", "arma"]


@dataclass(frozen=True, slots=True)
class WikiPage:
    title: str
    source: str
    content: str
    url: str | None


@lru_cache(maxsize=2)
def load(path: str) -> tuple[WikiPage, ...]:
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ToolError(f"No wiki data at {p}: {config.WIKI_HINT}. "
                        "ENFUSION_DATA_DIR sets another data folder.") from e
    except (OSError, ValueError) as e:
        raise ToolError(f"Wiki data not readable at {p} ({e}).") from e
    return tuple(WikiPage(r["title"], r["source"], r["content"], r.get("url")) for r in raw)


def _pages() -> tuple[WikiPage, ...]:
    return load(str(config.data_dir() / "wiki" / "pages.json"))


def _header(page: WikiPage) -> str:
    label = SOURCE_LABELS.get(page.source, page.source)
    return f"## {page.title}\nSource: {label} ({page.source}){f' — {page.url}' if page.url else ''}\n"


def search(pages: tuple[WikiPage, ...], query: str, limit: int = 5) -> list[WikiPage]:
    """Per token, +10 if in the title, +1 if in the content (the TS server's scoring).
    A page whose title is the whole query comes first: the TS server could rank
    "Script Editor: Autocomplete Plugin" above "Script Editor Plugin" for that query."""
    tokens = query.lower().split()
    wanted = " ".join(tokens)
    scored = []
    for page in pages:
        title, content = page.title.lower(), page.content.lower()
        score = sum((10 if t in title else 0) + (1 if t in content else 0) for t in tokens)
        if score > 0:
            scored.append((" ".join(title.split()) == wanted, score, page))
    scored.sort(key=lambda s: (not s[0], -s[1]))  # stable: ties keep file order
    return [p for _, _, p in scored[:limit]]


def format_search(pages: tuple[WikiPage, ...], query: str, limit: int = 5) -> str:
    results = search(pages, query, limit)
    if not results:
        return f'No wiki page found matching "{query}". Try broader terms.'
    max_chars = SINGLE_RESULT_CHARS if len(results) == 1 else PREVIEW_CHARS
    parts = []
    for page in results:
        body = page.content
        if len(body) > max_chars:
            body = body[:max_chars] + f"\n\n... (preview, {len(page.content)} chars total — use wiki_read for the full page)"
        parts.append(_header(page) + "\n" + body)
    return "\n\n---\n\n".join(parts)


def read(pages: tuple[WikiPage, ...], title: str, source: str | None = None, offset: int = 0) -> str:
    same = [p for p in pages if p.title.lower() == title.strip().lower()]
    chosen = [p for p in same if p.source == source] if source else same
    if not chosen:
        hint = search(pages, title, 3)
        msg = f'No wiki page titled "{title}"' + (f" in source {source}" if source else "") + "."
        if hint:
            msg += " Did you mean: " + ", ".join(f'"{p.title}"' for p in hint) + "?"
        raise ToolError(msg)
    page = chosen[0]
    total = len(page.content)
    if offset >= total and total:
        raise ToolError(f"offset {offset} is past the end of the page ({total} chars).")
    chunk = page.content[offset : offset + READ_CHARS]
    lines = [_header(page)]
    others = [p.source for p in same if p is not page]
    if others:
        lines.append(f"Other page with this title in: {', '.join(others)} (use the source parameter)\n")
    if offset or offset + READ_CHARS < total:
        lines.append(f"Characters {offset}-{offset + len(chunk)} of {total}\n")
    lines.append(chunk)
    if offset + READ_CHARS < total:
        lines.append(f"\n... (continues: call wiki_read again with offset={offset + READ_CHARS})")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def wiki_search(
        query: Annotated[str, Field(description="Words to look for, e.g. 'replication', 'world systems'.")],
        limit: Annotated[int, Field(ge=1, le=10, description="Maximum pages returned.")] = 5,
    ) -> str:
        """Search the offline copy of the BI Community Wiki (Arma Reforger pages) and Enfusion engine docs.

        Each word scores 10 when in the title and 1 when in the text; a page whose
        title is the whole query comes first. Returns
        previews (2000 chars, 8000 when one page matches); use wiki_read with the
        exact title for the full page. Use this instead of fetching the wiki online.
        """
        return format_search(_pages(), query, limit)

    @server.tool(annotations=READ_ONLY)
    def wiki_read(
        title: Annotated[str, Field(description="Exact page title, as given by wiki_search (case-insensitive).")],
        source: Annotated[Source | None, Field(description="Pick the page of this source when two pages share the title.")] = None,
        offset: Annotated[int, Field(ge=0, description="Start at this character, to read past the first 100000.")] = 0,
    ) -> str:
        """Read one page of the offline wiki by its title: full text with code examples, 100000 chars per call.

        For longer pages the result says which offset to pass to read the rest.
        When two sources have a page with the same title, the first one is returned
        and the other is named.
        """
        return read(_pages(), title, source, offset)

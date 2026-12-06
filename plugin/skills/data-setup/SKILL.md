---
name: data-setup
description: Generate or refresh the offline Enforce API and BI wiki data that the api_search, api_class, component_search, wiki_search and wiki_read tools of gdc-enfusion-mcp need. Use when those tools answer that their data is missing, after a game or Tools update, or when the user wants a fresher wiki.
---

# Generating the API and wiki data

The API documentation and the BI wiki belong to Bohemia Interactive, so gdc-enfusion-mcp does not ship them: each user generates them on their machine, in `%LOCALAPPDATA%\gdc-enfusion-mcp\data` (or `ENFUSION_DATA_DIR`). Replaced files are backed up first.

The commands come with the server. With the Claude Code plugin they are not on the PATH; run them through `uvx`, with the same version as the plugin's server:

```
uvx --from git+https://github.com/GdC-Framework/gdc-enfusion-mcp@v0.3.0 gdc-enfusion-mcp-api-scrape
uvx --from git+https://github.com/GdC-Framework/gdc-enfusion-mcp@v0.3.0 gdc-enfusion-mcp-wiki-convert <export.xml>
```

(With a `uv tool install`, the commands `gdc-enfusion-mcp-api-scrape` and `gdc-enfusion-mcp-wiki-convert` are on the PATH.) Both accept `--help`.

## Enforce API: after installing, and after each game or Tools update

Run `gdc-enfusion-mcp-api-scrape`. It reads the Doxygen documentation installed with Arma Reforger Tools and the game's scripts (for the enums), in a few minutes. It needs Arma Reforger and Arma Reforger Tools installed (paths: `ENFUSION_GAME_PATH`, `ENFUSION_WORKBENCH_PATH`). `--dry-run <file>` writes the result elsewhere, to compare with the current data.

## BI wiki: manual export, from time to time

The wiki site blocks automated access (Cloudflare challenge); do not try to bypass it. The user exports the pages by hand:

1. Open `https://community.bistudio.com/wiki?title=Special:AllPages&namespace=5050&hideredirects=1` and save the page as HTML (and the following ones, if there is a "Next page").
2. You extract the full page titles from the saved HTML, one per line, into `titles.txt`.
3. On `https://community.bistudio.com/wiki/Special:Export`, the user pastes `titles.txt`, ticks *current revision only* and *Save as file*, and **unticks** *Include templates*.
4. Run `gdc-enfusion-mcp-wiki-convert <export.xml>`. It replaces the BI wiki pages and keeps the engine documentation pages.

The wiki does not always follow the engine: check a figure from the wiki against real data (game files, API) before relying on it.

# MCP servers for Arma Reforger / Enfusion: a survey

*Survey from November 2026. Figures (stars, commits, tools) are as of that date.*

This document places gdc-enfusion-mcp among the other MCP servers published for Arma Reforger, and says what it owes them or borrows from them as ideas.

## The enfusion-mcp family (TypeScript / Node.js)

Lineage: `Articulated7/enfusion-mcp` → `steffenbk/enfusion-mcp-BK` → forks. gdc-enfusion-mcp started as a Python port of enfusion-mcp, before going its own way (see [design.md](design.md) and [LICENSING.md](../LICENSING.md)).

| Repository | Role | Notes (November 2026) |
|---|---|---|
| [Articulated7/enfusion-mcp](https://github.com/Articulated7/enfusion-mcp) | Original project | npm package `enfusion-mcp`, last version 0.6.1 |
| [steffenbk/enfusion-mcp-BK](https://github.com/steffenbk/enfusion-mcp-BK) | The community's reference fork | 42 stars, 26 forks; pre-1.8 API index |
| [SyykoNT/enfusion-mcp-SyykoNT](https://github.com/SyykoNT/enfusion-mcp-SyykoNT) | Fork maintained for 1.8 | Inherited calls retested and limits documented; write safeguards; mission making tools for COALITION (`mission_inspect`, `mission_validate`…), disabled by default |
| [MyckaelAutier/enfusion-mcp-ma](https://github.com/MyckaelAutier/enfusion-mcp-ma) | Extended 1.8 fork | Distributed as a Claude Code plugin (server and *skill*); API index rebuilt from the 1.8 documentation; mod build and compilation |
| [Goldwep/enfusion-workbench-mcp](https://github.com/Goldwep/enfusion-workbench-mcp) | Standalone derivative | The largest number of tools (project indexing, refactoring, Enforce Script analysis); notes on compliance with the Bohemia tools license agreement |
| [Dopemodz420/Forge-X-Reforger-MCP](https://github.com/Dopemodz420/Forge-X-Reforger-MCP) | Fork | 67 tools; pre-1.8 API index |

## Independent projects

| Repository | Notes (November 2026) |
|---|---|
| [maxionice/arma-reforger-mcp](https://github.com/maxionice/arma-reforger-mcp) | Security-oriented: writes and Workbench launch disabled by default; Claude Code and Codex plugin; API search from the Doxygen documentation installed on the user's machine |
| s0wingseason/enfusion-mcp | 15 tools; redistributes neither the SDK nor assets |

None was written in Python.

## What gdc-enfusion-mcp takes from them

- **API and wiki data are not redistributed.** The enfusion-mcp family ships its data in the repository (`data/`: API index, wiki). Like maxionice and s0wingseason, gdc-enfusion-mcp has each user generate it, from the documentation installed with the Arma Reforger Tools (`gdc-enfusion-mcp-api-scrape`) and from a wiki export (`gdc-enfusion-mcp-wiki-convert`).
- **Basic services only**, rather than tools that create a complete mod: each tool does one verifiable operation.
- **The write safeguards** of SyykoNT and maxionice: backup before writing, refusal to write into installation folders, Workbench never killed.
- **Distribution as a Claude Code plugin**, after MyckaelAutier and maxionice: preconfigured server, and *skills* explaining how to chain the tools.
- **SyykoNT's mission making tools** are a model for possible mission checks.

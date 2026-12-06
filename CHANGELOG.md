# Changelog

What changes in each released version. Planned work is in the [BACKLOG](BACKLOG.md).

## Unreleased

- `CONTRIBUTING.md` and GitHub issue forms (bug report, tool idea or limitation).
- LICENSING: an *Interoperability* section (how the formats were established, the EULA clauses and EU law), and a reminder that files obtained through the server remain Bohemia Interactive content.
- README: how to get updates (plugin auto-update, manual update, GitHub release notifications).

## 0.2.0 (2026-12-06)

- **Claude Code plugin**: the repository is a marketplace (`/plugin marketplace add GdC-Framework/gdc-enfusion-mcp`). The plugin starts the server with `uvx` and adds four skills: `workbench-setup`, `terrain-painting`, `data-setup`, `mod-release`.
- README: installation through the plugin (with `uv` as a prerequisite, `winget install --id=astral-sh.uv -e`), and declaring the server in Codex (CLI and VS Code extension).
- Maintenance: a test keeps the version and the `uvx` pins consistent (package, plugin, skills, READMEs); the release steps in `docs/maintenance.md` list every place to update.
- The server's instructions now carry the rules every client should follow: never start Workbench unprompted, `wb_close` limits, blocking dialogs, removing the handler scripts before publishing, backups, `world_link` with coordinates, issues for missing tools.

## 0.1.0 (2026-12-06)

First public version. Verified with Arma Reforger and Arma Reforger Tools **1.9.0.42**.

- 61 tools: base game, downloaded mods, local projects, mods (checks, build, server config), textures, terrain (including painting a shape), offline wiki and API, logs, and 32 tools driving the Workbench.
- API and wiki data generated on the user's machine (`gdc-enfusion-mcp-api-scrape`, `gdc-enfusion-mcp-wiki-convert`), in `%LOCALAPPDATA%\gdc-enfusion-mcp\data`. Both commands accept `--help`, and stop on an unknown option before doing anything.
- Started as a Python port of [enfusion-mcp](https://github.com/Articulated7/enfusion-mcp), with its defects fixed, then greatly extended following its own rules: see [docs/design.md](docs/design.md).
- Documentation in English; the README also exists in French.

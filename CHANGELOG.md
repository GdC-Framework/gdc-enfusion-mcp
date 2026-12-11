# Changelog

What changes in each released version. Planned work is in the [BACKLOG](BACKLOG.md).

## Unreleased

## 0.3.2 (2026-12-11)

- **Profiles in a moved Documents folder** ([#1](https://github.com/GdC-Framework/gdc-enfusion-mcp/issues/1)): the Workbench and game profiles (recent projects, downloaded mods, logs) are looked for in the Documents folder Windows knows, which OneDrive can move to `%USERPROFILE%\OneDrive\Documents`, instead of always `%USERPROFILE%\Documents`. `ENFUSION_WORKBENCH_PROFILE` and `ENFUSION_GAME_PROFILE` set other profile folders. Reported by Migoyan.
- **`wb_entity_set`** reaches inside object arrays: in `container`, `name:index` targets one item (`m_missionEvents:0.m_instructions:1`), for every action, `add_array_item` on nested arrays included. `set_object_class` creates an object property that is still empty (a new TILW event's condition, a spawner's crew config) instead of failing. The description says how to fill a string list (comma-separated values with `set_property`). Update the installed scripts with `wb_handlers_install`.

## 0.3.1 (2026-12-06)

- **Local projects beyond the recent projects**: `ENFUSION_PROJECT_DIRS` lists folders of local projects (each subfolder holding a `.gproj`, like the game's `-addonsDir`). Their projects are found in addition to the Workbench's recent projects, which the Workbench keeps short: by every tool that looks for local projects (`mod_conflicts`, `mod_validate`, `addon_diff` and `addon_exposure` for a project's dependencies, `project_*`). Case: GDC RL Fixes, listed by the GDC server, was left out by `mod_conflicts`.
- **`mod_conflicts`**: `mods` also takes the path of a local project folder (a `.gproj`, no `.pak`), read from its files. A given mod already in the server list keeps its place there instead of being added at the end.

## 0.3.0 (2026-12-06)

- **`mod_conflicts`**: conflicts between the mods of a list (given in order, or a server config's `game.mods`), in the load order the game resolves. Reports methods overridden in modded classes by several mods where one does not call `super` (the versions that never run, and the load order that keeps them all when only one skips `super`), properties set differently in the same prefab, config or layout, and files replaced whole by a later mod. Optional families of mods made to work together. Mods given with a server config are added at the end of its list, and a mod can be given by the path of a folder downloaded outside the profiles, the folders next to it serving as its dependencies (a candidate mod). Taken from the GDC modset supervision (GDC_AR_Mods).
- **Mod updates**: three new tools. `addon_snapshot` keeps a copy of a downloaded mod (text files, list of files with sizes, GUIDs, dependencies) before an update replaces it, outside the mods (`ENFUSION_SNAPSHOT_DIR`, by default `%LOCALAPPDATA%\gdc-enfusion-mcp\snapshots`); it takes one mod, every downloaded dependency of a project, or a mod folder downloaded outside the profiles (an old version fetched from the Workshop). `addon_diff` compares two versions of a mod (Workbench copy, game copy or snapshot): text files changed, added and removed, script classes in them, binary files by size, resources moved or given a new GUID, dependencies, the line diff of one file, and what touches a given project. `addon_exposure` lists what a local project relies on in a mod: classes it modifies or inherits, files it replaces, resources it references. Taken from the GDC modset supervision (GDC_AR_Mods).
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

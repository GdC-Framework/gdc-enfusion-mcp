# gdc-enfusion-mcp

*English · [Français](README.fr.md)*

A Python [MCP](https://modelcontextprotocol.io) server for **Arma Reforger** and its **Enfusion** engine. It gives an AI (Claude or any other MCP client) direct, verifiable access to the game files, mods, terrains, documentation and the Workbench, for modding and mission making.

It grew out of one observation: without it, the AI rediscovers the `.pak` format or the Workbench's pitfalls in every session, or answers from memory. With it, it reads the actual data of **your** installation.

## Principle: basic services only

Each tool does **one well-defined, verifiable operation**: read a game file, give a resource's GUID, list the entities of a layer, add an entity with a backup. The AI combines them, and that combination stays visible in the conversation. There is no "create a complete mod" tool: you keep understanding what is being done.

- **Reading and writing are separate**, one tool per domain.
- **Backup before any write**, outside the mod: `%LOCALAPPDATA%\gdc-enfusion-mcp\backups\<timestamp>_<action>\`.
- **The Workbench is never killed.** It is launched (`wb_launch`) only when you ask, and `wb_close` only closes a Workbench launched that way, like the cross on its window.
- **No Bohemia Interactive content is redistributed**: the API and wiki documentation is generated on your machine (see below).

## Requirements

- Windows, with **Arma Reforger** and **Arma Reforger Tools** installed through Steam.
- [`uv`](https://docs.astral.sh/uv/) (it installs the Python it needs): `winget install --id=astral-sh.uv -e`, then restart VS Code so that it sees `uv` on the PATH.
- An MCP client: [Claude Code](https://claude.com/claude-code) (VS Code extension or terminal), or another one.

## Installation

### Claude Code: the plugin

In Claude Code (the VS Code extension's prompt box, or the terminal):

```
/plugin marketplace add GdC-Framework/gdc-enfusion-mcp
/plugin install gdc-enfusion-mcp@gdc-enfusion-mcp
```

On Claude Code 2.1.275 or later, one step is enough: `/plugin install gdc-enfusion-mcp --marketplace GdC-Framework/gdc-enfusion-mcp`.

The plugin brings:

- **the server**, started with `uvx` at the version of the plugin (the first start downloads it, about 10 s). Its tools are named `mcp__plugin_gdc-enfusion-mcp_enfusion__<tool>`;
- **four skills** telling Claude how to chain the tools: `workbench-setup` (preparing Workbench for the `wb_*` tools), `terrain-painting` (painting a shape, then the brush pass in Workbench), `data-setup` (API and wiki data), `mod-release` (checks, build and test before publishing a mod). Claude loads them when needed; you can also call them, e.g. `/gdc-enfusion-mcp:terrain-painting`.

With the plugin, the data commands of the next section run through `uvx`:

```bash
uvx --from git+https://github.com/GdC-Framework/gdc-enfusion-mcp@v0.3.1 gdc-enfusion-mcp-api-scrape
```

Do not also declare the server by hand (next section): its tools would appear twice.

#### Updates

The plugin pins the server's version: **updating the plugin also updates the server**.

- **Automatic (recommended)**: `/plugin`, *Marketplaces* tab, select `gdc-enfusion-mcp`, turn auto-update on. It is off by default for marketplaces other than Anthropic's. Then, in an interactive session, within ten minutes after your first message, Claude Code refreshes the marketplace and updates the plugin. When `Plugin updated: gdc-enfusion-mcp · Run /reload-plugins to apply` appears, run `/reload-plugins`; otherwise the new version loads at the next launch.
- **Manual**: `/plugin`, *Marketplaces* tab, `gdc-enfusion-mcp`, *Update marketplace* (it also updates the plugin). From a terminal: `claude plugin marketplace update gdc-enfusion-mcp`, then `claude plugin update gdc-enfusion-mcp@gdc-enfusion-mcp`.
- The environment variables `DISABLE_UPDATES`, `DISABLE_AUTOUPDATER` or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` turn automatic updates off (unless `FORCE_AUTOUPDATE_PLUGINS=1` is also set).

To be told about new versions, whatever your client: on GitHub, *Watch* › *Custom* › *Releases* on this repository. What changes is in the [CHANGELOG](CHANGELOG.md).

### Other MCP clients, or without the plugin

With `uv`, the server installs straight from this repository, without cloning it:

```bash
uv tool install git+https://github.com/GdC-Framework/gdc-enfusion-mcp
```

This installs three commands: `gdc-enfusion-mcp` (the server), `gdc-enfusion-mcp-api-scrape` and `gdc-enfusion-mcp-wiki-convert` (data preparation). There is no automatic update this way: to update, `uv tool upgrade gdc-enfusion-mcp`, then restart the client (or reconnect the server). Watching the repository's releases (above) tells you when.

Then declare the server in your client. For Claude Code, once for all your projects:

```bash
claude mcp add --scope user gdc-enfusion-mcp -- gdc-enfusion-mcp
```

For [Codex](https://developers.openai.com/codex/mcp) (CLI and VS Code extension share the same configuration):

```bash
codex mcp add gdc-enfusion-mcp -- gdc-enfusion-mcp
```

or, in `~/.codex/config.toml`:

```toml
[mcp_servers.gdc-enfusion-mcp]
command = "gdc-enfusion-mcp"
```

For another client, the usual configuration is:

```json
{ "mcpServers": { "gdc-enfusion-mcp": { "command": "gdc-enfusion-mcp" } } }
```

The skills of the Claude Code plugin are not available in other clients; the server's own instructions (rules such as never starting Workbench unprompted) are.

### Environment variables (optional)

| Variable | Purpose | Default |
|---|---|---|
| `ENFUSION_GAME_PATH` | Arma Reforger folder | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger` |
| `ENFUSION_WORKBENCH_PATH` | Arma Reforger Tools folder | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger Tools` |
| `ENFUSION_DATA_DIR` | Generated data (API, wiki) | `%LOCALAPPDATA%\gdc-enfusion-mcp\data` |
| `ENFUSION_BACKUP_DIR` | Backups | `%LOCALAPPDATA%\gdc-enfusion-mcp\backups` |
| `ENFUSION_PROJECT_DIRS` | Folders of local projects, separated by `;` (each subfolder holding a `.gproj` is a project, like the game's `-addonsDir`), found in addition to the Workbench's recent projects | none |
| `ENFUSION_WORKBENCH_PROFILE` | Workbench profile (`addons`, `logs`, `profile` folders) | `<Documents>\My Games\ArmaReforgerWorkbench`, with the Documents folder Windows knows (moved by OneDrive, for example) |
| `ENFUSION_GAME_PROFILE` | Game profile (`addons` folder) | `<Documents>\My Games\ArmaReforger` |
| `ENFUSION_SNAPSHOT_DIR` | Copies of mods kept by `addon_snapshot` | `%LOCALAPPDATA%\gdc-enfusion-mcp\snapshots` |
| `ENFUSION_WORKBENCH_HOST`, `ENFUSION_WORKBENCH_PORT` | Workbench Net API | `127.0.0.1`, `5775` |

## Preparing the API and wiki data

The `api_*` and `wiki_*` tools read data generated on your machine. Without it, they answer with the command to run.

- **Enforce API** (classes, methods, enums) and the engine documentation pages, from the documentation installed with the Tools and the game scripts. A few minutes; run it again after each game update:

  ```bash
  gdc-enfusion-mcp-api-scrape
  ```

- **BI community wiki**: from an XML export of the wiki (*Special:Export*), which the site does not allow to automate. The procedure is in [docs/data.md](docs/data.md):

  ```bash
  gdc-enfusion-mcp-wiki-convert path\to\export.xml
  ```

## Preparing the Workbench (`wb_*` tools)

The `wb_*` tools drive the Workbench through its **Net API**, with Enforce scripts that must be installed in the open mod.

1. Enable the Net API: *File > Options > General > Net API* (port 5775).
2. Install the scripts in the mod you are working on: ask the AI for `wb_handlers_install` (they go into `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/`).
3. Open the Workbench **on that mod** (`wb_launch`, or yourself with `-gproj <path to the .gproj>`): the scripts compile when the project opens.
4. **Before publishing the mod, remove the scripts** with `wb_handlers_remove`. `mod_validate` reports leftover scripts, and `mod_build` refuses to build while they are there.

## Tools

| Domain | Tools | What they do |
|---|---|---|
| Base game | `game_browse`, `game_read`, `asset_search`, `game_resource` | Browse and read the game's `.pak` files (merged view of core, data and rally), search for a resource, convert path ↔ GUID. |
| Downloaded mods | `addon_browse`, `addon_read`, `addon_search` | Read the mods of the Workbench and game profiles; "which mods override this file?". |
| Mod updates | `addon_snapshot`, `addon_diff`, `addon_exposure` | Keep a copy of a mod before an update; compare two versions (files, script classes, GUIDs, dependencies, one file's diff); what a local project relies on in a mod. |
| Local projects | `project_browse`, `project_read`, `project_write`, `project_resource` | Read and write the files of a mod in development, with backup; `{GUID}path` references. |
| Mod | `workshop_info`, `mod_validate`, `mod_build`, `server_config`, `mod_conflicts` | Identity and dependencies, checks without building, data build, test dedicated server config, conflicts between the mods of a list in load order. |
| Textures | `texture_info`, `texture_export` | Header of an `.edds`, export of one mip as PNG to look at it. |
| Terrain | `terrain_info`, `terrain_height`, `terrain_surface`, `terrain_surface_map`, `terrain_paint_shape`, `world_link` | Grid and materials, height, painted materials at a point or over an area (PNG), painting a shape, `enfusion://` link that opens the World Editor above a point. |
| Documentation | `wiki_search`, `wiki_read`, `api_search`, `api_class`, `component_search` | Offline wiki and Enforce API. |
| Logs | `log_summary` | Summary of a `console.log` (client, server, Workbench): versions, timeline, grouped errors. |
| Workbench, management | `wb_status`, `wb_recent_projects`, `wb_handlers_install`, `wb_handlers_remove`, `wb_launch`, `wb_close` | Status, scripts, launching and closing. |
| Workbench, reading | `wb_state`, `wb_entities_list`, `wb_entity_get`, `wb_layers_list`, `wb_shape_points`, `wb_terrain_get`, `wb_script_editor_get`, `wb_localization_get` | Read the open world and the editors. |
| Workbench, writing | `wb_entity_create`, `wb_entity_delete`, `wb_entity_set`, `wb_component_set`, `wb_selection_set`, `wb_layers_set`, `wb_clipboard`, `wb_editor`, `wb_open_resource`, `wb_world_save`, `wb_prefab_create`, `wb_resource_register`, `wb_resource_rebuild`, `wb_reload`, `wb_script_editor_open`, `wb_localization_open`, `wb_localization_set`, `wb_localization_save` | Edit the open world (undoable until saved), create prefabs, register resources, reload scripts, edit string tables. |

Each tool's description, which the AI reads, details its parameters and safeguards.

## Known limits

- **Workbench dialogs.** A question asked by the Workbench ("Do you want to save changes?", script permission…) blocks the whole Net API until you answer. No API tells whether a world has unsaved changes.
- **`wb_reload(scripts="workbench")`** also reloads the open world: the Workbench then asks to save.
- **`wb_clipboard duplicate`** goes through the clipboard and overwrites it.
- **`wb_close`** only closes a Workbench launched by `wb_launch`; a Workbench you opened yourself is yours to close.
- **`terrain_paint_shape`**:
  - only writes with the Workbench closed, and only to masks in `R32_UINT` format (terrains saved with Workbench 1.9);
  - **does not regenerate the tiles' `TMAT` section**, which drives footstep sounds: in the blocks the tool reports, make a real brush stroke in the Workbench, then save. Ground vegetation does follow the painting.
- **Game worlds** are compiled to binary (`EBIN`) inside the `.pak` files and cannot be read as text. Project worlds (Workbench 1.9 text format) are read through their layers.
- **`addon_diff`** compares the content of text files only: binary files (textures, models, sounds) are compared by size, and a snapshot does not keep them. Classes are found by reading the scripts as text, not by compiling them.
- **`mod_conflicts`** finds `super` calls by reading the scripts as text: a conditional call counts as a call. It only sees overrides inside `modded class` blocks.
- **Long pages and files**: `wiki_read` reads in chunks (`offset`); `game_read` and `addon_read` can exceed the response limit on very large scripts.

## Documentation

- [docs/formats.md](docs/formats.md): decoded file formats (`.pak`, `.rdb`, `.edds`, terrain, text format, `.layer`…).
- [docs/workbench.md](docs/workbench.md): the Workbench and its Net API, as learned live.
- [docs/data.md](docs/data.md): generating the API and wiki data.
- [docs/design.md](docs/design.md): design decisions, for contributors.
- [docs/maintenance.md](docs/maintenance.md): tests, test project, routine after a game update.
- [docs/mcp-servers-survey.md](docs/mcp-servers-survey.md): the other MCP servers for Arma Reforger.
- [BACKLOG.md](BACKLOG.md): planned work and ideas; [CHANGELOG.md](CHANGELOG.md): released versions.
- [CONTRIBUTING.md](CONTRIBUTING.md): reporting a bug, proposing a tool, contributing code.

## License

GPL v3 or later. Credit: **tanin69 / Grèce de canards**. The project started as a Python port of [enfusion-mcp](https://github.com/Articulated7/enfusion-mcp) (MIT), of which it keeps a few parts. Details in [LICENSING.md](LICENSING.md).

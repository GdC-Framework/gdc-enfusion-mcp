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
- [`uv`](https://docs.astral.sh/uv/) (it installs the Python it needs), or Python 3.12 and `pip`.
- An MCP client: [Claude Code](https://claude.com/claude-code), Claude Desktop, or another one.

## Installation

With `uv`, the server installs straight from this repository, without cloning it:

```bash
uv tool install git+https://github.com/GdC-Framework/gdc-enfusion-mcp
```

This installs three commands: `gdc-enfusion-mcp` (the server), `gdc-enfusion-mcp-api-scrape` and `gdc-enfusion-mcp-wiki-convert` (data preparation). To update: `uv tool upgrade gdc-enfusion-mcp`.

Then declare the server in your client. For Claude Code, once for all your projects:

```bash
claude mcp add --scope user gdc-enfusion-mcp -- gdc-enfusion-mcp
```

For another client, the usual configuration is:

```json
{ "mcpServers": { "gdc-enfusion-mcp": { "command": "gdc-enfusion-mcp" } } }
```

### Environment variables (optional)

| Variable | Purpose | Default |
|---|---|---|
| `ENFUSION_GAME_PATH` | Arma Reforger folder | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger` |
| `ENFUSION_WORKBENCH_PATH` | Arma Reforger Tools folder | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger Tools` |
| `ENFUSION_DATA_DIR` | Generated data (API, wiki) | `%LOCALAPPDATA%\gdc-enfusion-mcp\data` |
| `ENFUSION_BACKUP_DIR` | Backups | `%LOCALAPPDATA%\gdc-enfusion-mcp\backups` |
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
| Local projects | `project_browse`, `project_read`, `project_write`, `project_resource` | Read and write the files of a mod in development, with backup; `{GUID}path` references. |
| Mod | `workshop_info`, `mod_validate`, `mod_build`, `server_config` | Identity and dependencies, checks without building, data build, test dedicated server config. |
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
- **Long pages and files**: `wiki_read` reads in chunks (`offset`); `game_read` and `addon_read` can exceed the response limit on very large scripts.

## Documentation

- [docs/formats.md](docs/formats.md): decoded file formats (`.pak`, `.rdb`, `.edds`, terrain, text format, `.layer`…).
- [docs/workbench.md](docs/workbench.md): the Workbench and its Net API, as learned live.
- [docs/data.md](docs/data.md): generating the API and wiki data.
- [docs/design.md](docs/design.md): design decisions, for contributors.
- [docs/maintenance.md](docs/maintenance.md): tests, test project, routine after a game update.
- [docs/mcp-servers-survey.md](docs/mcp-servers-survey.md): the other MCP servers for Arma Reforger.
- [BACKLOG.md](BACKLOG.md): planned work and ideas; [CHANGELOG.md](CHANGELOG.md): released versions.

## License

GPL v3 or later. Credit: **tanin69 / Grèce de canards**. The project started as a Python port of [enfusion-mcp](https://github.com/Articulated7/enfusion-mcp) (MIT), of which it keeps a few parts. Details in [LICENSING.md](LICENSING.md).

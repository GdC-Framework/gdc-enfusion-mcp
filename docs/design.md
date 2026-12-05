# Design decisions

For contributors: why the server is built the way it is. The working rules for the repository are in [CLAUDE.md](../CLAUDE.md).

## Origin

gdc-enfusion-mcp started as a Python port of the TypeScript server [enfusion-mcp](https://github.com/Articulated7/enfusion-mcp), no longer maintained by its author. The port was done in November 2026, block by block (game files, wiki, API, Workbench, projects), each block being compared with the original server on the real game data before replacing its tools. Python scripts already proven on the Zimnitrita terrain (reading `.pak` files, `.edds` files, paint masks, painting a disc) were integrated afterwards.

The port fixed many errors of the original server (see below). Since then, gdc-enfusion-mcp has been greatly extended (terrain, textures, downloaded mods, logs, build, Workbench control…) and, above all, built on different rules, those of the next section: it is now a separate project, whose code taken from enfusion-mcp is mostly limited to some Workbench scripts.

The original motive: the format of the `.pak` files and of `resourceDatabase.rdb` had been rediscovered three times in a month, in three different projects, because the AI's memory is stored per project. An MCP server registered for the user is available in every project: it is the right place for this shared knowledge.

## Principles

- **Basic services only.** Each tool does one well-defined, verifiable operation. The AI combines them, and the combination stays visible in the conversation: the user keeps understanding what is being done.
- **Accurate descriptions**: the AI picks the tool and its parameters from them.
- **Reading and writing are separate**, one tool per domain (`wb_entity_get` / `wb_entity_set`, `api_search` / `api_class`…).
- **Backup before any write, outside the mod.** A copy inside the mod would be compiled or published with it.
- **Never kill the Workbench.** Launching, installing the scripts and closing are explicit tools.
- **Do not redistribute Bohemia Interactive content**: the API and wiki data are generated on the user's machine.
- **Check against real data**, including what the official wiki states.

## What was dropped, and why

| Tool or feature of the original server | Reason |
|---|---|
| `mod_create`, `prefab_create`, `script_create`, `config_create`, `layout_create`, the templates, *patterns* and the `create-mod` / `modify-mod` *prompts* | Abstract services, against the basic-services principle: they hide decisions. |
| Automatic Workbench launch, and `taskkill /F` when the scripts were not loaded | Unsaved work was lost without warning. |
| `wb_execute_action` (trigger any menu) | No limit to what it can do. Kept only as a debug script, not installed (`workbench/debug/`). |
| `wb_prefab_save` | `SaveEntityTemplate` refuses an entity placed in the world; editing a prefab goes through writing files (`project_write`). |
| `wb_validate` | The `MaterialValidator` and `TextureValidator` functions it called do not exist. |
| Line-by-line writing in the script editor | Duplicate of `project_write`. |
| Remote API source (community site) | Replaced by the Doxygen documentation installed with the Tools. |
| Driving a headless browser to fetch the wiki | It bypassed the site's anti-bot protection. |

## Deliberate differences from the original server

- **Case-insensitive paths**, as in the engine (the original was so only for GUIDs).
- **Overrides between game addons**: the default version of a file is the base game's (`data` wins over `core`, the DLC only provides what nobody else has); the others are reported ("also in") and readable. The original took the first `.pak` found.
- **Binary file** = a null byte in its first 8 KB, rather than a list of extensions (`.emat` files are readable). The UTF-8 BOM is removed.
- **Search and read are separate**: `api_search` returns one line per result, `api_class` (new) reads a whole class; `wiki_search` searches, `wiki_read` reads, in chunks for long pages; a title present in two sources is reported.
- **New tools**: `game_resource` and `project_resource` (path ↔ GUID, checking a reference), `api_class`, the downloaded-mod, texture and terrain tools, `log_summary`, `wb_close`.
- **Projects** are designated by the ID of their `.gproj`, resolved through the Workbench's recent-projects list (the original read the profile's `addons` folder by default, where projects are not necessarily located).
- **`project_write`** backs up before overwriting, reports a line-ending change, writes nothing if the content is identical.
- **`mod_validate`** reads the script folders from the `.gproj` files, checks the parent classes of all declarations (not only the first one), in the API, the mod and its downloaded dependencies, and checks `{GUID}path` references, duplicate GUIDs and badly encoded names.
- **`server_config`** uses the wiki's current keys (`bindAddress`, `publicPort`…) instead of the pre-1.0 ones.
- **`mod_build`** requires an empty output folder outside the mods (the original wrote into the Tools' Steam installation) and reads errors from the Workbench log (the original read the console output, empty, of a GUI program).
- **Fixed Enforce scripts**: `rotate` that rotated nothing, `select` that emptied the selection, `saveAs` that overwrote the world, reading the class's default values instead of the entity's, play-mode detection, reloading through made-up menus. See [workbench.md](workbench.md).

## Technical stack

- Official MCP SDK, `mcp` package 2.x. In v2, `FastMCP` is called `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Stdio transport.
- Python 3.12. Dependencies: `lxml` (Doxygen documentation, wiki), `Pillow` (textures), `numpy` (terrain).
- Code: `src/gdc_enfusion_mcp/formats/` (file formats), `game/` (game and mods), `workbench/` (Net API, Enforce scripts), `tools/` (one module per tool family), `server.py` (`create_server()`).

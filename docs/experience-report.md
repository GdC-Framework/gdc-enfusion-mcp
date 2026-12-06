# gdc-enfusion-mcp, an MCP server for GDC and terrain creation

*Arma Reforger 1.9 · Workbench 1.9.0.42 · December 2026*

A Python MCP server to work on Arma Reforger with Claude, or with any other MCP client. 65 tools.

## Principles

> **Basic services only.** Each tool does one well-defined, verifiable operation: read a game file, give a resource's GUID, list the entities of a layer, add an entity with a backup. Claude combines them, and that combination stays visible in the conversation.

- **No abstract tools** such as "create a complete mod": they hide decisions. The original server's `mod_create`, `prefab_create`, templates and prompts were dropped.
- **Accurate descriptions**: Claude picks the tool from them.
- **Reading and writing are separate**, one tool per domain.
- **Backup before any write**, outside the mod (`%LOCALAPPDATA%/gdc-enfusion-mcp/backups/<timestamp>_<action>/`). A backup inside the mod would be compiled or published with it.
- **Never kill the Workbench.** The original server killed it (`taskkill /F`) when its scripts were not loaded: unsaved work was lost. Here, `wb_launch` only launches it at the user's request, and `wb_close` only closes a Workbench launched by `wb_launch`, like the cross on its window: the Workbench asks to save.
- **Do not redistribute scraped content**: the wiki and API data are generated locally, from the documentation installed with the Tools.
- **Check against real data** before trusting a figure, including those of the official wiki.

## Technical stack

- Official MCP SDK, `mcp` package 2.3. In v2, `FastMCP` is called `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Stdio transport, started with `gdc-enfusion-mcp` (or `python -m gdc_enfusion_mcp`).
- Python 3.12 in a virtual environment, package installed in editable mode (`pip install -e ".[dev]"`). Dependencies added along the way: Pillow (textures), numpy (terrain).
- `pytest` tests with the SDK's in-memory client (`mcp.client.Client(create_server())`) and `anyio`. A fake Net API server is used for the Workbench tools. 122 tests.
- Registered for the user, hence in every project. Claude cannot change its own configuration: the user does it. Installation is described in the [README](../README.md).

```
claude mcp add --scope user gdc-enfusion-mcp -- <venv>/Scripts/python.exe -m gdc_enfusion_mcp
```

## Tool families

| Family | Tools | Notes |
|---|---|---|
| Base game | `game_browse`, `game_read`, `asset_search`, `game_resource` | Merged view of the core, data, rally addons. 251,200 paths, 114,446 GUIDs. Case-insensitive paths, like the engine. |
| Downloaded mods | `addon_browse`, `addon_read`, `addon_search` | Reads the `.pak` files of the Workbench and game profiles (sometimes different versions). Answers "which mods override this path?". 400 mods indexed in under a second. |
| Local projects | `project_browse`, `project_read`, `project_write`, `project_resource` | Project designated by the ID of its `.gproj`. Writing with backup; nothing is written if the content is identical. |
| Textures | `texture_info`, `texture_export` | One mip as PNG, to look at it. |
| Terrain | `terrain_info`, `terrain_height`, `terrain_surface`, `terrain_surface_map`, `terrain_paint_shape`, `world_link` | `world_link` gives an `enfusion://` link that opens the World Editor above a point. |
| Wiki and API | `wiki_search`, `wiki_read`, `api_search`, `api_class`, `component_search` | Search and read are separate. 808 enums extracted from the game scripts. Data generated on the user's machine. |
| Workbench | 32 `wb_*` tools | Management (status, launch, close, script installation), reading, writing. See below. |
| Mod and logs | `mod_validate`, `mod_build`, `workshop_info`, `server_config`, `log_summary` | Mod checks in 6 families. Summary of a `console.log` with timeline and grouped errors. |

## Workbench and Net API

- Enable the Net API in *File > Options > General* (TCP, port 5775). Launch the Workbench with `-gproj <path>`: otherwise it opens on the project selection and nothing answers.
- The server scripts (Enforce Script) are copied into the mod (`Scripts/WorkbenchGame/GDC_EnfusionMCP/`). Installing and removing them are explicit tools. **Remove them before any publication**: `mod_validate` reports them and `mod_build` refuses.
- Prefix your classes and Net API functions (ours: `GDC_EMCP_WB_…`) to avoid collisions with other tools.
- **Dialogs block the whole Net API** until a human answers: "Do you want to save changes?", "Reload world", and the script authorization triggered by `FileIO.FindFiles`. There is no API to know whether a world is modified.
- Some functions that look built into the Workbench are actually the Enfusion Blender Tools handlers. Read their script before calling them.
- The JSON produced by Enforce inserts `""` between the objects of an array: filter them out, otherwise ghost entities are counted.
- `Game.InPlayMode()` distinguishes three states (`game`, `edit`, `no_world`). A write safeguard should use it.
- `CreateEntityTemplate` and `RegisterResourceFile` require an absolute path, whereas the localization editor only accepts the project-relative path.
- The real action names of the menus are in `profile/wbSettingsDump.ini`, not in the wiki: for example *World Editor > Game > Reload Game Scripts*.
- On Windows, a closed port takes about 2 s to refuse the connection: separate the connection timeout from the response timeout.

## Wiki and API data

- **API**: `gdc-enfusion-mcp-api-scrape` reads the Doxygen documentation installed with the Tools (`Workbench/docs`), in a few minutes. Enums are extracted from the game's `.c` scripts, which the public documentation does not define. Run it again after each game update. The data goes into `%LOCALAPPDATA%/gdc-enfusion-mcp/data`.
- **Wiki**: the site blocks automated access (Cloudflare challenge, 403), including the MediaWiki API. Refreshing is done by hand: list of the pages of the `Arma Reforger:` namespace (5050) saved from the browser, then *Special:Export*, then conversion with `gdc-enfusion-mcp-wiki-convert`.
- Converting the wiki markup needs a real parser: nested templates (keyboard shortcuts, versions), protected code (otherwise `array<string>` becomes `array`), tables as Markdown.


*Presentation of gdc-enfusion-mcp, as of 5 December 2026. Details: [README](../README.md) and [docs/](.).*

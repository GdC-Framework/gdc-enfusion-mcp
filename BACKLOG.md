# Backlog

Work to do and ideas, grouped by theme, with no imposed priority order. Each idea says what was missing and in which case: that is what makes it possible to judge whether it is worth doing. A finished item is removed from here; once released, it goes into the [CHANGELOG](CHANGELOG.md).

Many ideas come from work on the mods and missions of the Grèce de canards (GDC) community: the "cases" cited refer to those sessions.

## Publication

- Replace `<organisation>` in the README (both languages) with the publishing GitHub account.
- First public version (0.1.0): CHANGELOG, tag, installation test with `uv tool install git+…` on a clean machine.
- **Claude Code plugin**: preconfigured server (`.mcp.json`) and *skills* saying when and how to chain the tools (preparing the Workbench, painting a terrain then going over it with the brush, removing the scripts before publishing…). It is the only form that also carries usage instructions. Models: the plugins of MyckaelAutier and maxionice (see the [survey](docs/mcp-servers-survey.md)).
- Possibly a Claude Desktop extension (`.mcpb`), double-click install, for mission makers who do not use Claude Code. First check that the format accepts a Python server launched by `uv`.

## Terrain

- **Decode the packed data of `TMAT`**, so that `terrain_paint_shape` regenerates that section (footstep sounds) instead of asking for a brush stroke in each affected block. See [docs/formats.md](docs/formats.md). Study material: a tile before painting, the same after painting by the tool, and the state re-saved by the Workbench with two recomputed blocks (kept by the maintainer); Arland, with simple blocks.
- **Compare saved spline tangents with the engine** (`InTangent`, `OutTangent`), for points edited by hand. Only implicit (Catmull-Rom) tangents have been verified.
- **`world_link` fails on a subscene** whose terrain is in the parent addon (Davay mission world on top of Zimnitrita). It should follow the `.ent`'s `Parent` up to the world that carries the terrain.
- **`terrain_height` asks for the `.terr` path and its source**. It would be simpler to give it the world (`.ent`, even a subscene) and let it resolve the terrain.

## Worlds and entities

- **A `world_locations` tool: the position of a location by its name** ("where is Ugoldar?"), and the list of a world's locations with their coordinates. Case of 22/11/2026 (Purée de poix mission on Kolguyev): impossible to find Ugoldar, although the location prefab exists (`Prefabs/World/Locations/Cain/Urban/Ugoldar_01.et`, `SCR_MapDescriptorComponent` with `#AR-MapLocation_Cain_Ugoldar`). The game's worlds (`worlds/Cain/Cain.ent`, 80 MB, and the MP worlds `Coop_CombatOps_Cain.ent`, `CTI_Campaign_Cain.ent`) are in **binary `EBIN` format**, unreadable as text. Location entities have no name there, and `wb_entities_list` only filters by name. Leads: read the `EBIN` format (at least each entity's parent prefab and `coords`), or a prefab/class filter in `wb_entities_list` (the Workbench has the world loaded), then translate the displayed name (`DisplayName`) with the game's localization table. Also useful to give a route ("from this town to that point"), place items near a location, or check that a briefing cites places that exist.
- **A `world_entities` tool: read a world's entities without the Workbench**, `.ent` and all its layers: class, name, prefab, layer, and the properties written by the mission (not those inherited from the prefab), with a filter by class or by property name. It is the most frequent action in mission making sessions, done today by grep or a small script each time: game mode settings (`m_bDisableVanillaGroupMenu` of the test world, 04/12/2026), TILW events and conditions, playable groups and their slots, flags.
- **Edit an entity property in a layer with the Workbench closed**, with backup, keeping the file's line endings (CRLF). Case of 04/12/2026: add `m_bDisableVanillaGroupMenu 0` to the test world's `PS_GameModeCoop`. Done by text editing, with two pitfalls already met: a Python script that turned the `\return` of an Enforce comment into a carriage return followed by "eturn", and line endings.
- **A `mission_list` tool: the inventory of a project's missions.** For each world: its `.conf` header and `scenarioId`, its lobby (game mode class: `PS_GameModeCoop` from Reforger Lobby or its Community version, base game mode…), its addon, and its server config if there is one. Rebuilt by hand for the 24 missions of the migration to Reforger Lobby (November 2026), then on 05/12/2026 to find missions without a header.
- **Read and edit unnamed entities by index**, or through the World Editor selection. Case of 22/11/2026: the parent world's environment entities (fog `GenericWorldFogEntity`, weather manager) and the unnamed children of a wreck could only be partly read (`wb_entity_get` refuses `part='properties'` without a name); `wb_entity_set` and reparenting also require a name.
- **`wb_entity_set`: reach inside object lists and fill string lists.** Case of 22/11/2026: adding a TILW event (`TILW_MF.m_missionEvents`) worked (`add_array_item`), but none of the added item's settings were reachable (`container` as `m_missionEvents.0` or `m_missionEvents[0]`: "SetVariableValue returned false"), nor its condition (`set_object_class`) nor its instructions. String lists (`m_setEntityNames` of a `TILW_PrefabSpawnerEntity`, `m_flagNames` of an instruction) cannot be filled either (`add_array_item` expects a class). An item added but not filled is dangerous: a TILW event without a condition crashes at runtime, it had to be removed.
- **Warn about the "Relative Y" flag** (`Flags` 0x80000) in `wb_entity_create`: with this flag, the given Y is a height above the terrain, not an altitude. Case of 22/11/2026: dirt piles and decals placed 175 m above the ground. Other pitfalls seen the same day: `wb_entity_create` only keeps the yaw of the rotation (a decal's -90° pitch was lost), and changing `coords` or `angles` on a `DecalEntity` updates the source but not the displayed entity.

## Workbench

- **Check `wb_close` with a modified world**: the Workbench should ask to save, and the tool answer that it is still running at the end of the timeout. Validated only with no world open.
- **See live the out-of-range index message** of `wb_component_set` (`GDC_EMCP_WB_Components.c`, compiled but not exercised yet: it needs an open world).
- **Trigger the `no_world` state** (world closed) and check that the write tools refuse cleanly.
- **Run a Workbench plugin from the command line and read its result**: `-wbModule=WorldEditor -plugin=<class> -run` with the plugin's parameters, `-addonsDir` and `-addons` by ID, then the prefixed log lines (`[GDC_SERVERMODS]`, `[GDC_CHECK]`…) and the exit code (`Workbench.Exit`). Done three times with three different scripts for the GDC Mission Maker Tools plugins: Server Config (05/12/2026, 22 missions), Check Mission, Update MM Libraries. Known pitfalls of the headless Workbench: `-scriptAuthorizeAll` only after explicit user agreement, at each launch (a plugin that reads outside the Workbench file systems needs it); a compilation error blocks the Workbench instead of closing it. To decide: `wb_launch` only launches the Workbench at the user's request; is a windowless Workbench, launched for a plugin and closed by it, a separate case?
- Narrow variant of `wb_close`: a **`wb_reindex`** that opens a project, waits for indexing to finish (`resourceDatabase.rdb`) and closes, without ever opening a world. Case of 15/11/2026: twice in a row, the Workbench was opened only to reindex GDC Core, before dedicated-server tests that refuse to run with the Workbench open.

## Game and mod files

- **`game_read` and `addon_read` exceed the response limit** on large scripts: `SCR_CharacterControllerComponent.c` (77,000 characters), `PS_GameModeCoop.c` (58,000), `PS_PlayableManager.c` (60,000), `PS_PlayableControllerComponent.c` (66,000). The saved JSON had to be extracted with a Python script. Leads: `offset` / `limit` parameters like `wiki_read`, or a `pattern` parameter returning only the useful lines with their numbers.
- **Search for text in mod or game files** (`addon_grep` / `game_grep`). `addon_search` only searches paths. Examples: which mods touch name tags (`NameTag`, `SCR_NTIcon`, `UNCONSCIOUS`); which code calls `OnConsciousnessChanged`. Done by hand with `formats/pak.py` on Reforger Lobby, TILW, COALITION Squad Interface, Coalition VON and ACE. Useful filters: list of mods, extensions, regular expression, number of context lines.
- **Compare binary files in `.pak` archives** (game and mods): hash (md5) and size of several files, then, for two files, share of differing bytes and differing regions. Case of 16/11/2026: choosing the vanilla navmeshes to put on a mission skeleton's AI world. `game_read` refuses binaries; a one-off script with `formats/pak.py` showed that the infantry navmeshes `Coop_CombatOps_*`, `CTI_Campaign_*` and `CTI_Campaign_HQC_*` of the same terrain are identical (and Cain = Eden), while the vehicle navmeshes differ by about 4% despite equal sizes. Leads: `game_hash` / `addon_hash` (path pattern → size, md5, duplicates grouped) and `game_diff` (two paths, possibly from two mods or two versions of a mod).
- **List a mod's whole content**, recursively, with sizes (`addon_browse` only lists one folder). Useful to judge at a glance what a small mod does: for example, No Icon For Uncon boils down to 2 configs of one value each.
- **Show the effective version of a config or prefab** after the overrides of all loaded mods, in load order. Real case: the game's `NametagFriendlies.conf`, overridden by COALITION Squad Interface, with elements inheriting from `NameTagIconElement.conf`, itself overridden by No Icon For Uncon. The merge had to be rebuilt by hand to know which opacity applies.

## Mods: checks and build

- **Report a stale `resourceDatabase.rdb`** (`mod_validate`, and a warning from `project_write` when it writes a `.meta`). Case of 15/11/2026: an override `Prefabs/Editor/EditorManager.et` + `.meta` (game GUID) written outside the Workbench in GDC Core was **not applied** by the dedicated server, which loaded the project's cache; that cache did not list the new file and still listed two deleted configs. Useful check: compare the `.meta` files on disk (GUID and path) with the `.rdb` entries, and list the files missing from the cache and the cache entries without a file.
- **`mod_build`: keep a short default stop timeout**, or watch the log: if the build fails before starting (for example "Build data: Target folder does not exist!"), the Workbench stays open doing nothing until the timeout, 20 minutes by default.
- **`mod_build`: list the built content in the result**, or at least the file types. It is often the question asked ("does this file go into the package?"): raw `.png` files and files without a `.meta` are not packed. Case of 05/12/2026: the `ServerTemplate.json` template of GDC Mission Maker Tools was missing from the package.
- **Mission checks (to discuss).** The GDC mission testing strategy leans towards Workbench tools (GDC Mission Maker Tools plugin). Static checks on layer files could also live here, after SyykoNT's `mission_inspect` / `mission_validate`.

## Dedicated server and test clients

- **A tool to run a mission on a local dedicated server with clients** (like `mission_server` in SyykoNT's server). Pitfalls found while doing it by hand for GDC:
  - server with `-scrDefine ENABLE_DIAG -scrDefine GAME_MODE_DEBUG -rpl-validation-scr-disable`, otherwise clients are refused (different script checksums);
  - clients with `-noBackend`, otherwise two clients of the same Steam account have the same identity and the second is rejected;
  - `-noThrow` everywhere, so that no error window blocks a process;
  - a client takes about 2 minutes to load a large mod terrain, while Arland is fast: prefer it for compilation checks;
  - the Workbench must be closed.

  Other ideas taken from SyykoNT: a watcher that only closes the script exception window, copying logs and crash dumps into a dated folder, separate CPUs for the server and the clients, and a free-memory check before each client.
- **A compilation check tool, without loading a world** (`script_check`). Measured on 15/11/2026, Diag server with the full GDC modset on Arland: compiling the `Game` module (7,478 files, 14,668 classes) finishes **2 s** after launch; loading the world then takes **27 s**. So it is enough to watch the log until `Compiling Game scripts took` (or a compilation error), then stop the server. Input: a project (`.gproj` ID). Output: compilation errors with file and line.
  - **Compute the `-addons` list from the `.gproj` dependencies**, recursively, and the `-addonsDir` folders from the Workbench's recent projects. A hard-coded list of 65 mods had to be fixed by hand when GDC Core lost a dependency.
  - Limit: the game and the server do not compile the `WorkbenchGame` module (Workbench plugins, GDC_EnfusionMCP scripts). For it, the command-line Workbench is needed, which stays blocked on a compilation error.
- **A full start-up tool ("smoke test")** on the same model, with `start` / `status` / `stop` rather than a blocking call: it goes up to "Entered online game state" on a light world (Arland), and catches what compilation does not see (unreadable prefabs and configs, errors when the game mode initialises).
  - **Start a specific mission with its own server config**: take the mods and their order from its config (`game.mods`), at the installed versions, instead of a hard-coded list. Case of 04/12/2026: check that *El Golpe Reforged* (under Reforger Lobby Community) still starts with GDC Core 2.8.0 and GDC AR Lib 1.7.0. A separate script had to be written from the server config.
- **A `mod_fetch(guid, version)` tool: download a specific version of a mod** through the dedicated server (`version` field of the config, `-addonDownloadDir`), into a separate folder. Proven manual procedure: write the config, start the server in the background from its installation folder (otherwise it does not find the base game), wait until `ServerData.json` exists and the `temp` subfolder has disappeared (manifests arrive before the data), stop the server by its PID, clean the folder and the profile. Used to retrieve the old version of a mod to compare it with the new one.

## Logs

- **`log_summary`: group by test line prefix** (for example `[GDC_MissionTest] PASS|FAIL|WARN`) and set aside the known noise of local tests, such as the "Dedicated server is not correctly configured to connect to the BI backend" exceptions.
- **Compare two logs** (before and after a change), to see only the new errors.

## Mod and server usage (MoDiscover)

- **A `modiscover` tool** to know who uses a mod, with what, and on which game version. Case of 15/11/2026: judging whether JMPanzerabwehr (`6AA0BCDF0F8993F6`, built for 1.8, "multiplayer not tested" according to its author) holds up on a dedicated server with a modset close to GDC's. The [modiscover.eu](https://modiscover.eu) site only renders its pages in JavaScript, but it relies on a **public JSON API, without authentication**, found in `static/js/mod.js` and `servers.js`:
  - `GET /api/v1/mods/{workshop_id}`: summary (name, author, version, size, game version, dependencies, `players_using_count`); `/versions` (versions with their game version and date); `/deps`; `/dependents` (mods depending on it); `/servers` (servers using it, players present); `/order` (typical position in the load order, neighbouring mods); `/stats/growth/range` then `/stats/growth?days=N` (hourly readings: servers, players, dependents); `/items` and `/item-versions`;
  - `GET /api/v1/arma-servers/{id}`: server (scenario, game version, slots, password) and **full list of its mods**; heavy response (about 1 MB, as it includes `mod_items`);
  - `GET /api/v1/arma-servers?…` (server search) and `/api/v1/mods/autocomplete?q=…&limit=…` (mod search by name).

  What was obtained by hand: day-by-day adoption curve, the 6 active servers all on 1.9.0.37, and for each one whether ACE Medical and RHS were present. Useful functions: summary of a mod (adoption, versions, active servers); "which servers run these mods together" (for example ACE + RHS + CVON); "are our mods used elsewhere". Precautions: stay sober (no mass scraping, local cache, a generic `User-Agent`), keep only the useful fields of server records, and warn that the figures are MoDiscover readings, not Workshop ones.

## Data

- **Access to the BI wiki**: a read-only access request (Cloudflare rule for an identified client, periodic XML export, or bot account) was prepared for the wiki administrators. Depending on the answer, automate the refresh (manual today, see [docs/data.md](docs/data.md)).

## Dropped

- Detecting duplicate components in a `.layer` (same class and same GUID several times in one entity): judged too rare. This defect does disconnect clients, though; it was seen once, probably caused by saving with Workbench 1.8 on 1.9 mods.

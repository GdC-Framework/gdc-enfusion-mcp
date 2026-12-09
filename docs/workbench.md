# The Workbench and its Net API

What the project learned while driving the Arma Reforger 1.9 Workbench (Arma Reforger Tools). Code: `src/gdc_enfusion_mcp/workbench/` (client, local side, Enforce scripts) and `src/gdc_enfusion_mcp/tools/wb_*.py`.

## Setup

- Enable the Net API: *File > Options > General > Net API*. TCP protocol, port 5775 by default.
- The executable is `ArmaReforgerWorkbenchSteamDiag.exe`, in `<Arma Reforger Tools>\Workbench\`. Launch it **from the game folder** (working directory), so that it finds the base game addons.
- Launch it with `-gproj <path to the .gproj>`. Without a project, it opens on the project selection screen, and nothing answers.
- The recent-projects list is in `profile/.projectList_app1874910_<user>.conf` (1874910 = Steam ID of Arma Reforger Tools), `FilePath "…"` lines, most recent first.

## The GDC_EnfusionMCP scripts

- The Net API only exposes functions defined by loaded Enforce scripts. Ours (`src/gdc_enfusion_mcp/workbench/handlers/*.c`, 19 scripts) are copied into `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/` by `wb_handlers_install`.
- They must be compiled **in the open project**: they compile when the project opens. A first installation therefore requires (re)launching the Workbench; an update can then be loaded with `wb_reload(scripts="workbench")`.
- Classes, files and Net API functions are prefixed `GDC_EMCP_WB_…`, to avoid collisions with other tools. Console messages carry the `[GDC_EnfusionMCP]` tag.
- **To be removed before any publication of the mod** (`wb_handlers_remove`): once published, they would be active in the Workbench of anyone opening the mod. `mod_validate` reports them as an error, and `mod_build` refuses to build. The old `Scripts/WorkbenchGame/EnfusionMCP/` folder (scripts of the TypeScript server) is recognised the same way.
- Our scripts report their errors with `"status": "error"` inside an "Ok" response; the Python client turns them into errors.
- Parameter names are those of the `*Request` classes of the Enforce scripts. For example, for `GDC_EMCP_WB_ModifyEntity`, `propertyPath` is a component's class name and `propertyKey` the variable name.

## Net API quirks

- **The JSON produced by Enforce inserts `""`** between the objects of an array, and in string arrays. They must be filtered out, otherwise ghost entities are counted (16 instead of 8).
- On Windows, a closed port takes about 2 s to refuse the connection: the client separates the connection timeout (5 s) from the response timeout, so that a closed Workbench is not mistaken for a Workbench that does not answer.
- **Functions that look built into the Workbench** (`GetLoadedProjects`, `LocateProject`, `GetPrefabGUID`, `LocatePrefabsFromPath`, `GetResourceInfo`, `TextureValidation`…): these are the Net API handlers of the **Enfusion Blender Tools**, game scripts in `scripts/WorkbenchGameCommon/EnfusionBlenderTools/`. Read their script before calling them.
  - `LocatePrefabsFromPath` calls `FileIO.FindFiles`, which shows a **script authorization window** ("Script Authorization Required") that blocks the whole Net API.
  - `GetLoadedProjects` returns the `"Loaded Projects"` key.
  - `MaterialValidator` and `TextureValidator`, called by the TypeScript server, do not exist.

## Dialogs that block the Net API

Any question asked by the Workbench blocks the Net API until a human answers:

- "Do you want to save changes?": when opening a resource in the World Editor while the world is modified, when reopening a modified localization table;
- "Reload world — Do you want to save changes?": after `wb_reload(scripts="workbench")`, even if the world was just saved;
- "Script Authorization Required": see above.

**There is no API to know whether a world is modified** (`IsModifyingData` only concerns the current action). The tools therefore warn before calls that may trigger a question, and the client's timeout message says that a dialog is probably waiting for an answer.

## Editor mode

`Game.InPlayMode()` distinguishes three states: `game` (game running), `edit` (world open) and `no_world`. The write tools' safeguard relies on it. Only testing for the presence of `WorldEditorAPI` confuses "no world" with "in game".

## Paths

- `CreateEntityTemplate` and `RegisterResourceFile` require an **absolute path**.
- `LocalizationEditor.SetOpenedResource` only accepts the **project-relative path** (`Language/X.st`): neither the absolute path nor `$Project:…`.
- `GetWorldPath` returns `$<project ID>:worlds/X.ent`.
- The tools accept `$Project:…`, `{GUID}…` or a relative path, and resolve them with the loaded projects.

## Reloading scripts

- The real names of menu actions are in `profile/wbSettingsDump.ini` (shortcut configuration), not in the wiki: `World Editor>Reload Game Scripts`, `World Editor>Reload Workbench Scripts`, `Script Editor>Reload Scripts`… The wiki's "Compile and Reload Scripts" label does not exist.
- **World Editor > Game > Reload Game Scripts** recompiles the game scripts.
- **World Editor > Plugins > Settings > Reload WB Scripts** recompiles the `WorkbenchGame` module, hence the plugins and our scripts, **and reloads the open world** ("Reload world" question).
- Each reload started from a Net API handler leaves `Leaked 'GDC_EMCP_WB_…' script instance (1x)` in the log: it is the running instance, with no observed consequence.

## World Editor

- **No "save as"**: the TypeScript server's `saveAs` overwrote the open world. `wb_world_save` saves the world into its own file, after backing up the `.ent`, the `.meta` and the layers folder. The Workbench **normalises** files when saving (see [formats.md](formats.md), canonical form of `.layer` files).
- **`duplicate` goes through the clipboard and overwrites it**; with no selection, it empties it.
- `GetSubsceneLayerId` gives 0 for a layer folder: folders must be told apart from layers.
- A created entity must go into the **active layer** (the original script replaced -1 with 0, hence `default`).
- Rotation: the variable is `angles` (not `angleX`/`angleY`/`angleZ`).
- Entity values: `IsVariableSetDirectly` and `Get` give the values set on the entity; `GetDefaultAsString` gives the class's default value.
- `SaveEntityTemplate` refuses an entity placed in the world: it only works for the prefab open in prefab edit mode.
- `RebuildResourceFile` requires a configuration (`PC`…); with an empty configuration, the build fails ("Cannot find metafile configuration"). The result can only be read in the console.
- The localization editor is called **String Editor** in the interface (`LocalizationEditor` module in the API).
- Object arrays: an item is reached with `new ContainerIdPathEntry(name, index)`; `wb_entity_set` writes it `name:index` in `container` (`m_missionEvents:0.m_instructions:1`). `addObjectArrayVariableMember` with index -1 worked for the first item of a nested array but not for the second: give the index. `ChangeObjectClass` returns false on an object property that is still null (a new event's `m_condition`, a spawner's `m_crewConfig`): `CreateObjectVariableMember(entity, path of the container, key, class)` creates it. A string array is set with `SetVariableValue` and comma-separated values. Checked on 06/12/2026 (TILW events, instructions and crew config).
- Layers: the 1.9 API provides `CreateSubsceneLayer`, `SetActiveSubsceneLayer`, `RenameSubsceneFolder`, `DeleteSubsceneFolder`, `SetEntitySubsceneLayer`, `IsSubsceneLayerVisible`, but nothing to lock a layer.

## Closing the Workbench

- `Workbench.Exit(int)` exists in the API, but nothing says it offers to save.
- `wb_close` sends `WM_CLOSE` to the main window, like its cross: the Workbench then asks to save. The main window is the only visible window (title "Enfusion Workbench - <project title>"), or the only one whose title contains "Workbench" or "Resource Manager".
- `wb_close` only closes a Workbench launched by `wb_launch`: launches are recorded in `%LOCALAPPDATA%\gdc-enfusion-mcp\launched_workbench.json`, to survive a server restart.
- Every normal shutdown ends with a `==== Resource leaks ====` block of `(E)` lines in the log: it is a report, not errors (`log_summary` and `mod_build` do not count them).

## Workbench from the command line

- **Building a mod's data** (`mod_build`): `-gproj <.gproj> -wbModule=ResourceManager -builddata <Platform> <Folder> <Addon> -loadBuiltData`, launched from the game folder. The Workbench closes by itself at the end of the build. **Do not add `-exitAfterInit`**: it stops the Workbench right after "Analyzing files", before any build. `-loadBuiltData` loads each built resource and writes its errors to the log.
- If the build fails before starting (for example "Build data: Target folder does not exist!"), the Workbench stays open doing nothing.
- A file without a `.meta` is not packed ("Resource file is not registered"), nor are raw `.png` files.
- A script compilation error blocks the command-line Workbench instead of closing it.

## Debug script `GDC_EMCP_WB_ExecuteAction`

It triggers any menu action by its path (`Plugins,Settings,Reload WB Scripts`). It is **not installed** by `wb_handlers_install`: see [src/gdc_enfusion_mcp/workbench/debug/README.md](../src/gdc_enfusion_mcp/workbench/debug/README.md) and the confirmation rule in [CLAUDE.md](../CLAUDE.md).

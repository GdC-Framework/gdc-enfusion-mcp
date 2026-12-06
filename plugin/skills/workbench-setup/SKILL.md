---
name: workbench-setup
description: Prepare Arma Reforger Workbench so the wb_* tools of gdc-enfusion-mcp can drive it (Net API, GDC_EnfusionMCP handler scripts, launching on a mod), and diagnose a Workbench that does not answer. Use before the first wb_* call on a mod, or when wb_* calls fail or time out.
---

# Preparing Workbench for the wb_* tools

The `wb_*` tools talk to Workbench through its **Net API**, using Enforce handler scripts (GDC_EnfusionMCP) that must be compiled **inside the mod open in Workbench**.

## Check first

Call `wb_status`. It reports the Workbench processes, whether the Net API answers, the loaded projects, whether the handler scripts are loaded, and the editor mode. Act only on what is missing.

## Steps, in order

1. **Net API enabled**: the user does it once in Workbench, *File > Options > General > Net API* (port 5775). You cannot do it.
2. **Handler scripts in the mod**: `wb_handlers_install` with the mod's `.gproj` (find it with `wb_recent_projects`). They go into `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/`.
3. **Workbench opened on that mod**: the scripts compile when the project opens.
   - If Workbench is closed: `wb_launch` on the same `.gproj`, **only if the user asked you to launch it**. Otherwise ask the user to open it (with `-gproj <path>`).
   - If it is already running on that mod without the scripts: the user restarts it. Never kill Workbench.
4. **Check compilation**: `wb_status` again (handler scripts loaded). On a problem, `log_summary` on the Workbench `console.log` shows compile errors.

After editing scripts in a running Workbench: `wb_reload`. With `scripts="workbench"` and a world open, warn the user first: Workbench will ask whether to save the world, and that dialog blocks the Net API until they answer.

## When wb_* calls time out

Almost always a Workbench dialog waiting for the user ("Do you want to save changes?", "Reload world", "Script Authorization Required"). Ask the user to look at Workbench and answer it. There is no API to tell whether a world has unsaved changes.

## Closing

`wb_close` closes only a Workbench started by `wb_launch`, like its window's close button (Workbench asks to save). Say so when you use it, for example before `mod_build` or a dedicated-server test. A Workbench the user opened is theirs to close.

## Before publishing the mod

`wb_handlers_remove` on the `.gproj`. Published, the scripts would run in the Workbench of anyone opening the mod. `mod_validate` reports leftovers and `mod_build` refuses to build while they are there.

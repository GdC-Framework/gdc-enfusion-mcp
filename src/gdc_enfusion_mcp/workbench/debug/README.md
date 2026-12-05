# Debug scripts (not installed)

> **Warning.** `GDC_EMCP_WB_ExecuteAction` can trigger **any menu** of the Workbench, including deleting or saving. The Workbench asks for no confirmation. Only install it for a one-off debugging session, on a test mod, and remove it afterwards.

The scripts in this folder are **not** copied by `wb_handlers_install`, which only takes those in `../handlers/`. They are occasionally used to debug the server, never in everyday use.

## `GDC_EMCP_WB_ExecuteAction.c`

It triggers a World Editor menu action, designated by its path, for example `Plugins,Settings,Reload WB Scripts`. On 07/11/2026, it was used to find the exact path for reloading the Workbench scripts, which `wb_reload(scripts="workbench")` then adopted.

It can trigger **any** menu (select all, delete, save…). This is why the `wb_execute_action` tool was not ported, and why this script is not installed with the others.

**The protection is on the AI side.** Before each call, Claude must write an explicit warning saying that it is about to use this function, which exact menu it will trigger, why, and what that menu can modify. It must then ask for confirmation, and only call the function after an explicit "yes" from the user, for that menu only. An agreement applies neither to another menu nor to a series. This rule is in this repository's [`CLAUDE.md`](../../../../CLAUDE.md), which only applies when Claude works in this repository. If you install this script to use it from another project, add the same rule to your AI's instructions (for example your global `CLAUDE.md`).

The Workbench itself stops nothing: it only writes each request and its result to its console (`[GDC_EnfusionMCP] ExecuteAction requested…`, then `[GDC_EnfusionMCP] Action executed…`), so that what was triggered can be traced.

### Usage

1. Install the usual scripts in the test mod: `wb_handlers_install`.
2. Copy `GDC_EMCP_WB_ExecuteAction.c` **by hand** into `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/`.
3. Launch the Workbench on that mod. If it was already running with the GDC_EnfusionMCP scripts loaded, `wb_reload(scripts="workbench")` is enough.
4. Warn the user and get their confirmation (see above), then call the function from Python:

   ```python
   from gdc_enfusion_mcp.workbench.client import NetApi
   NetApi().handler("GDC_EMCP_WB_ExecuteAction", {"menuPath": "Plugins,Settings,Reload WB Scripts"})
   ```

5. At the end, remove everything with `wb_handlers_remove`, which deletes the whole `GDC_EnfusionMCP` folder, this script included.

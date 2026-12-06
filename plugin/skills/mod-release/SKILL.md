---
name: mod-release
description: Check, clean and build an Arma Reforger mod before publishing it, and prepare a local dedicated-server test, with the gdc-enfusion-mcp tools (mod_validate, wb_handlers_remove, mod_build, server_config, log_summary). Use when the user is about to publish or update a mod on the Workshop, or wants to test it on a local server.
---

# Before publishing a mod

Keep each step visible: the user decides what to fix and when to publish. Publishing itself is done by the user in Workbench.

## Steps

1. **Identity and dependencies**: `workshop_info` on the project.
2. **Remove the handler scripts**: if `wb_handlers_install` was used on this mod, `wb_handlers_remove`. Published, they would run in the Workbench of anyone opening the mod.
3. **Static checks**: `mod_validate`. It checks the `.gproj`, script parent classes, the syntax of every text resource, `{GUID}path` references, duplicate GUIDs, broken file names, files without `.meta` and class prefixes. Read-only. Go through the errors with the user before building.
4. **Build**: `mod_build`, with Workbench **closed** (it refuses otherwise; `wb_close` only for a Workbench started by `wb_launch`, and say so). The output folder must be empty and outside the mods. It reports the errors of the build log. A file without `.meta`, or a raw `.png`, is not packed.
5. **Local server test (optional)**: `server_config` writes a `server.json` for one mod, its dependencies and one scenario, outside the mod. The user starts the dedicated server; then `log_summary` on its `console.log` (versions, timeline, grouped errors).

A resource added outside Workbench, with its `.meta`, may be ignored by the game and the dedicated server until Workbench has reindexed the project (they load its `resourceDatabase.rdb` cache): open the project in Workbench once before testing.

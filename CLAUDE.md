# gdc-enfusion-mcp

Python MCP server for Arma Reforger / Enfusion. It started as a port of the TypeScript server [`enfusion-mcp`](https://github.com/Articulated7/enfusion-mcp) (no longer maintained by its author) and has become a separate project, greatly extended and built on its own rules. These instructions are for Claude when working on this repository. Installation and usage: [README.md](README.md).

**Before anything else, read** the [README](README.md) (tools, known limits), the [BACKLOG](BACKLOG.md) (planned work) and, depending on the topic, the reference documentation in [docs/](docs/): [formats.md](docs/formats.md), [workbench.md](docs/workbench.md), [data.md](docs/data.md), [design.md](docs/design.md), [maintenance.md](docs/maintenance.md).

## Project rules

- **Basic services only**: each tool does one well-defined, verifiable operation. No abstract tools such as "create a mod". The user must keep understanding what is being done.
- Add one tool at a time, with its tests. Validate it on the real game data, and live in the Workbench for the `wb_*` tools.
- Never reinvent a format already described in `docs/formats.md`, nor a Workbench behaviour described in `docs/workbench.md`: start from what is documented, and add what you discover.
- When a tool's behaviour changes, update the plugin skills that describe it (`plugin/skills/`) and, for a rule that must always apply, the server's `INSTRUCTIONS` (`server.py`). See the plugin section of `docs/maintenance.md`.
- At the end of each step: remove what is done from the BACKLOG, and note it in the "unreleased" section of the CHANGELOG. An idea coming from another project goes into the BACKLOG, under the matching theme, with the case that prompted it.
- **Everything is written in English** (code, comments, documentation, BACKLOG, CHANGELOG), except `README.fr.md`, the French copy of the README: when the README changes, update both. Talk to the user in French.
- **`GDC_EMCP_WB_ExecuteAction`** (`src/gdc_enfusion_mcp/workbench/debug/`) triggers any Workbench menu. Before **each** call: write an explicit warning ("I am about to use GDC_EMCP_WB_ExecuteAction", the exact menu, the reason, what it can modify), ask for confirmation, and only call it after an explicit "yes", for that menu only. Never in series, nor in the same turn as the request.

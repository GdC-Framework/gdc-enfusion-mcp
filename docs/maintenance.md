# Maintenance

For those developing the server.

## Development environment

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest
```

To make the MCP client use the version under development, declare the server with the environment's Python:

```bash
claude mcp add --scope user gdc-enfusion-mcp -- <repository>/.venv/Scripts/python.exe -m gdc_enfusion_mcp
```

A code change only takes effect when the server restarts (in Claude Code: `/mcp`, reconnect).

## Tests

- `pytest`, with the SDK's in-memory MCP client (`mcp.client.Client(create_server())`) and the `anyio` plugin.
- The `wb_*` tools are tested against a fake Net API server (`tests/fake_workbench.py`).
- Some tests read real data (installed game, API and wiki data) and are skipped when it is missing.
- **Validate every new tool on the real game data**, and live in the Workbench for the `wb_*` tools.

## Workbench test project

`workbench-project/` is an empty mod (ID `GDC_EnfusionMCP_Test`, depending only on the base game) used to compile the GDC_EnfusionMCP scripts and to validate the `wb_*` tools live, without touching a real mod:

1. `wb_handlers_install` on `workbench-project/addon.gproj`;
2. `wb_launch` on the same `.gproj`;
3. check the compilation in the log (`log_summary`), then try the tools;
4. `wb_close` at the end.

Only `addon.gproj` is tracked by git (and, later, test worlds and prefabs). The Workbench caches and the installed scripts are excluded by `.gitignore`.

## After a game or Tools update

1. `pytest`.
2. `gdc-enfusion-mcp-api-scrape --dry-run <file>`, to compare with the current data; if there are differences, `gdc-enfusion-mcp-api-scrape`.
3. Try `terrain_info` (Arland), `texture_info` and `game_browse` on the game data.
4. Install the scripts in `workbench-project/`, launch the Workbench, and check that the `WorkbenchGame` module compiles with no error or warning coming from our scripts.
5. Note the verified version in the [CHANGELOG](../CHANGELOG.md) if anything changed.

The game's `.pak` and `.rdb` files are read again at each server start: nothing to regenerate for them.

## Refreshing the wiki

See [data.md](data.md). To do from time to time: the BI wiki changes without following the game's release pace.

## Releasing a version

1. Remove what is done from the [BACKLOG](../BACKLOG.md), and describe it in the [CHANGELOG](../CHANGELOG.md) under the new version number.
2. Update `version` in `pyproject.toml`.
3. Commit, tag (`git tag v<version>`), push with the tag.

## Debug scripts

`src/gdc_enfusion_mcp/workbench/debug/` contains Enforce scripts that `wb_handlers_install` does not install. Read their [README](../src/gdc_enfusion_mcp/workbench/debug/README.md) before any use.

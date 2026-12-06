"""MCP server entry point.

Each tool performs a single, well-defined and verifiable operation.
Tools are registered by the modules of gdc_enfusion_mcp.tools, one per family.
"""

from mcp.server.mcpserver import MCPServer

from gdc_enfusion_mcp import __version__
from gdc_enfusion_mcp.tools import addon, addon_compare, api, game, logs, mod, mod_conflicts, project, terrain, terrain_paint, texture, validate, wb_admin, wb_assets, wb_read, wb_write, wiki

INSTRUCTIONS = """\
Basic services for Arma Reforger / Enfusion. Each tool does one operation; combine them yourself and keep \
the steps visible to the user.

Rules:
- Prefer these tools to answering from memory: read the real game files, API and wiki.
- Never start Workbench on your own: wb_launch only when the user asks. wb_close only closes a Workbench \
started by wb_launch; say so when you close it (before mod_build or a dedicated-server test, for example).
- A Workbench dialog (save changes, script authorization) blocks every wb_* call until the user answers it: \
when a wb_* call times out, ask the user to look at Workbench.
- The GDC_EnfusionMCP handler scripts (wb_handlers_install) must be removed with wb_handlers_remove before a \
mod is published; mod_validate reports leftovers.
- Writing tools back up what they replace; tell the user where the backup is.
- With any world coordinate you give, add the world_link enfusion:// link that opens the World Editor there.
- When a tool is missing or shows a limit, suggest an issue on \
https://github.com/GdC-Framework/gdc-enfusion-mcp/issues saying what was missing and in which case.
"""


def create_server() -> MCPServer:
    """Build the server with every block's tools registered."""
    server = MCPServer(name="gdc-enfusion-mcp", version=__version__, instructions=INSTRUCTIONS)
    game.register(server)
    addon.register(server)
    addon_compare.register(server)
    texture.register(server)
    terrain.register(server)
    terrain_paint.register(server)
    wiki.register(server)
    logs.register(server)
    api.register(server)
    project.register(server)
    mod.register(server)
    mod_conflicts.register(server)
    validate.register(server)
    wb_admin.register(server)
    wb_read.register(server)
    wb_write.register(server)
    wb_assets.register(server)
    return server


def main() -> None:
    create_server().run("stdio")


if __name__ == "__main__":
    main()

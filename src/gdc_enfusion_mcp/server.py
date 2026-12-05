"""MCP server entry point.

Each tool performs a single, well-defined and verifiable operation.
Tools are registered by the modules of gdc_enfusion_mcp.tools, one per family.
"""

from mcp.server.mcpserver import MCPServer

from gdc_enfusion_mcp import __version__
from gdc_enfusion_mcp.tools import addon, api, game, logs, mod, project, terrain, terrain_paint, texture, validate, wb_admin, wb_assets, wb_read, wb_write, wiki

INSTRUCTIONS = (
    "Basic services for Arma Reforger / Enfusion. Each tool does one operation; "
    "combine them yourself and keep the steps visible to the user."
)


def create_server() -> MCPServer:
    """Build the server with every block's tools registered."""
    server = MCPServer(name="gdc-enfusion-mcp", version=__version__, instructions=INSTRUCTIONS)
    game.register(server)
    addon.register(server)
    texture.register(server)
    terrain.register(server)
    terrain_paint.register(server)
    wiki.register(server)
    logs.register(server)
    api.register(server)
    project.register(server)
    mod.register(server)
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

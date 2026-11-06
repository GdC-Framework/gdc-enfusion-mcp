"""MCP server entry point.

Each tool performs a single, well-defined and verifiable operation.
Tools are registered by the block modules (see PLAN.md, blocks 1 to 5).
"""

from mcp.server.mcpserver import MCPServer

from enfusion_mcp import __version__

INSTRUCTIONS = (
    "Basic services for Arma Reforger / Enfusion. Each tool does one operation; "
    "combine them yourself and keep the steps visible to the user."
)


def create_server() -> MCPServer:
    """Build the server with every block's tools registered."""
    server = MCPServer(name="enfusion-py", version=__version__, instructions=INSTRUCTIONS)
    return server


def main() -> None:
    create_server().run("stdio")


if __name__ == "__main__":
    main()

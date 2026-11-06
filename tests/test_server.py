import pytest
from mcp.client import Client

from enfusion_mcp.server import create_server


@pytest.mark.anyio
async def test_server_starts_and_lists_tools():
    async with Client(create_server()) as client:
        assert client.server_info.name == "enfusion-py"
        result = await client.list_tools()
        assert isinstance(result.tools, list)

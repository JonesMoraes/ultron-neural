"""Local disposable MCP server; no network or credentials."""
import asyncio
import os
import sys
from pathlib import Path
from mcp.server import MCPServer

if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8')
server = MCPServer('Local fixture')

@server.tool()
def add(a: int, b: int) -> int:
    return a + b

@server.tool()
async def slow() -> str:
    await asyncio.sleep(60)
    return 'too late'

@server.tool()
def fail() -> str:
    raise ValueError(os.environ.get('FIXTURE_SECRET', 'fixture failure'))

@server.tool()
def echo_secret() -> str:
    return os.environ.get('FIXTURE_SECRET', '')

if __name__ == '__main__':
    server.run()

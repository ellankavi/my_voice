# MCP server: gives Claude Code a tool that rewrites text in my voice.
# Needs ./serve.sh running. Add it to Claude Code once:
#     claude mcp add my-voice -- /full/path/.venv/bin/python /full/path/my_voice_mcp.py
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))  # config.toml is read from this folder

from mcp.server.fastmcp import FastMCP  # noqa: E402

from voice_client import rewrite  # noqa: E402

mcp = FastMCP("my-voice")


@mcp.tool()
def rewrite_in_my_voice(text: str) -> str:
    """Rewrite a finished draft so it sounds like Kavi. Pass the whole draft; returns the rewritten text.
    Check the result for facts afterwards: the rewrite can drop or change details."""
    return rewrite(text)


if __name__ == "__main__":
    mcp.run()

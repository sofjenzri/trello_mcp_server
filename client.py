"""Small command-line client for testing the deployed Trello MCP server."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from fastmcp import Client
from pydantic_settings import BaseSettings, SettingsConfigDict


class ClientSettings(BaseSettings):
    mcp_url: str | None = None
    mcp_bearer_token: str | None = None
    gcloud_bin: str | None = None

    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"),
        extra="ignore",
    )


def get_identity_token(settings: ClientSettings) -> str:
    """Get a short-lived token without storing it in this project."""
    if settings.mcp_bearer_token:
        return settings.mcp_bearer_token

    gcloud = settings.gcloud_bin or shutil.which("gcloud")
    if not gcloud:
        raise RuntimeError(
            "gcloud was not found. Set GCLOUD_BIN or MCP_BEARER_TOKEN."
        )

    completed = subprocess.run(
        [gcloud, "auth", "print-identity-token"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def json_default(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "__dict__"):
        return value.__dict__
    return str(value)


def print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, default=json_default))


async def run(args: argparse.Namespace) -> None:
    settings = ClientSettings()
    url = args.url or settings.mcp_url
    if not url:
        raise RuntimeError("Missing MCP URL. Set MCP_URL in .env or pass --url.")
    token = get_identity_token(settings)

    async with Client(url, auth=token) as client:
        if args.tool is None:
            tools = await client.list_tools()
            print_json([tool.model_dump(mode="json") for tool in tools])
            return

        arguments = json.loads(args.args_json) if args.args_json else {}
        result = await client.call_tool(args.tool, arguments)

        if result.is_error:
            raise RuntimeError(f"MCP tool returned an error: {result}")

        # Prefer the raw MCP structured payload. In some FastMCP 2.x versions,
        # .data contains typed wrapper objects that do not JSON-serialize well.
        structured = getattr(result, "structured_content", None)
        if structured:
            print_json(structured.get("result", structured))
            return

        data = getattr(result, "data", None)
        if data is not None:
            print_json(data)
            return

        print_json(result)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "tool",
        nargs="?",
        help="MCP tool to call. Omit this argument to list available tools.",
    )
    parser.add_argument(
        "--args-json",
        default="{}",
        help='Tool arguments as a JSON object, for example {"board_name":"project_architecture"}.',
    )
    parser.add_argument("--url", help="MCP endpoint; defaults to MCP_URL or the deployed service.")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        asyncio.run(run(parse_args()))
    except (RuntimeError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Error: {exc}") from exc

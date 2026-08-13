"""Read-only Trello MCP server.

The public surface is intentionally expressed in Trello/domain terms rather
than exposing an arbitrary HTTP proxy to the MCP client.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastmcp import FastMCP
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    trello_api_key: str
    trello_token: str
    trello_api_base_url: str = "https://api.trello.com/1"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class TrelloClient:
    """Small async client for the Trello REST API."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(
            base_url=settings.trello_api_base_url,
            timeout=httpx.Timeout(20.0, connect=10.0),
            headers={"Accept": "application/json"},
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def get(self, path: str, **params: Any) -> Any:
        response = await self._client.get(
            path,
            params={
                "key": self._settings.trello_api_key,
                "token": self._settings.trello_token,
                **params,
            },
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = response.text[:500]
            raise RuntimeError(
                f"Trello API request failed ({response.status_code}): {detail}"
            ) from exc
        return response.json()


def _settings() -> Settings:
    """Load credentials only when a tool is called, not during import."""
    try:
        return Settings()
    except Exception as exc:
        raise RuntimeError(
            "Missing Trello credentials. Set TRELLO_API_KEY and TRELLO_TOKEN."
        ) from exc


async def _call(path: str, **params: Any) -> Any:
    client = TrelloClient(_settings())
    try:
        return await client.get(path, **params)
    finally:
        await client.close()


mcp = FastMCP("Trello Project Management")


@mcp.tool
async def list_boards() -> list[dict[str, Any]]:
    """List the Trello boards visible to the authenticated user."""
    return await _call("/members/me/boards", fields="id,name,closed,url")


@mcp.tool
async def find_board(board_name: str) -> dict[str, Any] | None:
    """Find an open Trello board by exact name, case-insensitively."""
    boards = await list_boards()
    wanted = board_name.strip().casefold()
    return next((board for board in boards if board.get("name", "").casefold() == wanted), None)


@mcp.tool
async def list_board_lists(board_id: str) -> list[dict[str, Any]]:
    """List the columns/lists belonging to a Trello board."""
    return await _call("/boards/{}/lists".format(board_id), filter="open", fields="id,name,pos")


@mcp.tool
async def list_board_cards(board_id: str) -> list[dict[str, Any]]:
    """List the open cards on a Trello board."""
    return await _call(
        "/boards/{}/cards".format(board_id),
        filter="open",
        fields="id,name,desc,idBoard,idList,due,dueComplete,closed,url",
    )


@mcp.tool
async def list_list_cards(list_id: str) -> list[dict[str, Any]]:
    """List the open cards in one Trello list."""
    return await _call(
        "/lists/{}/cards".format(list_id),
        filter="open",
        fields="id,name,desc,idBoard,idList,due,dueComplete,closed,url",
    )


@mcp.tool
async def get_card(card_id: str) -> dict[str, Any]:
    """Get a card, including its due date and basic project metadata."""
    return await _call(
        "/cards/{}".format(card_id),
        fields="id,name,desc,idBoard,idList,due,dueComplete,closed,url,dateLastActivity",
    )


@mcp.tool
async def get_card_members(card_id: str) -> list[dict[str, Any]]:
    """Get the members assigned to a Trello card."""
    return await _call("/cards/{}/members".format(card_id), fields="id,fullName,username,initials")


@mcp.tool
async def get_card_checklists(card_id: str) -> list[dict[str, Any]]:
    """Get a card's checklists and their checklist items."""
    return await _call(
        "/cards/{}/checklists".format(card_id),
        checkItems="all",
        fields="id,name,idCard",
        checkItem_fields="id,name,state,due,dueReminder,idMember,pos",
    )


@mcp.tool
async def get_completed_check_items(card_id: str) -> list[dict[str, Any]]:
    """Return completed checklist items on a card, including their due dates."""
    checklists = await get_card_checklists(card_id)
    completed: list[dict[str, Any]] = []
    for checklist in checklists:
        for item in checklist.get("checkItems", []):
            if item.get("state") == "complete":
                completed.append(
                    {
                        "checklist_id": checklist.get("id"),
                        "checklist_name": checklist.get("name"),
                        **item,
                    }
                )
    return completed


@mcp.tool
async def get_board_activity(board_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """Get Trello activity events for a board; this is not the board's tasks."""
    safe_limit = max(1, min(limit, 100))
    return await _call(
        "/boards/{}/actions".format(board_id),
        limit=safe_limit,
        member="true",
        memberCreator="true",
    )


if __name__ == "__main__":
    # Cloud Run provides PORT. FastMCP's HTTP transport is Streamable HTTP.
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        path="/mcp",
    )

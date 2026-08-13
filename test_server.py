from __future__ import annotations

from typing import Any

import pytest

import server


@pytest.mark.asyncio
async def test_find_board_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_call(path: str, **params: Any) -> list[dict[str, Any]]:
        assert path == "/members/me/boards"
        return [
            {"id": "board-1", "name": "project_architecture", "closed": False},
            {"id": "board-2", "name": "Another board", "closed": False},
        ]

    monkeypatch.setattr(server, "_call", fake_call)

    board = await server.find_board("PROJECT_ARCHITECTURE")

    assert board is not None
    assert board["id"] == "board-1"


@pytest.mark.asyncio
async def test_completed_check_items_are_filtered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_call(path: str, **params: Any) -> list[dict[str, Any]]:
        assert path == "/cards/card-1/checklists"
        return [
            {
                "id": "checklist-1",
                "name": "Tasks",
                "checkItems": [
                    {"id": "item-1", "name": "Done", "state": "complete"},
                    {"id": "item-2", "name": "Open", "state": "incomplete"},
                ],
            }
        ]

    monkeypatch.setattr(server, "_call", fake_call)

    completed = await server.get_completed_check_items("card-1")

    assert [item["id"] for item in completed] == ["item-1"]
    assert completed[0]["checklist_name"] == "Tasks"

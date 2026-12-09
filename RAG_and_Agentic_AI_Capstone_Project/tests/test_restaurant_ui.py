"""Interactive menu and offline CLI regression tests."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import config
from src.management.restaurant_manager import load_data, save_data
from src.schemas.restaurant import RestaurantRecord
from src.ui import restaurant_ui as ui


@pytest.fixture
def restaurant():
    return RestaurantRecord(itemId=42, name="Cafe", location="Berkeley", type="French",
                            food_style="Bistro", rating=0, price_range=2,
                            signatures=["Soup", "Bread"], environment="Patio")


@pytest.fixture
def menu(tmp_path, monkeypatch, capsys):
    path, backup = tmp_path / "data.json", tmp_path / "backup.json"
    monkeypatch.setattr(ui, "LLMClient", Mock(side_effect=AssertionError("unexpected LLM")))

    def run(*answers):
        inputs = iter(answers)
        monkeypatch.setattr("builtins.input", lambda prompt: next(inputs))
        ui.manage_restaurants(path, backup)
        assert list(inputs) == []
        return capsys.readouterr().out

    return path, backup, run


def test_card(restaurant, capsys):
    before = restaurant.model_dump()
    ui.show_restaurant_card(restaurant)
    output = capsys.readouterr().out
    for value in ("Item ID: 42", "Cafe", "Berkeley", "French", "Bistro", "Rating: 0/5",
                  "Price range: $$", "Soup, Bread", "Vibe: N/A", "Patio", "Shortcomings: None"):
        assert value in output
    assert restaurant.model_dump() == before


def test_browse_view_and_invalid_input(menu, restaurant):
    path, backup, run = menu
    assert "No restaurants" in run("1", "6")
    save_data([restaurant], path, backup)
    out = run("?", "1", "2", "abc", "2", "0", "2", "2", "2", "1", "6")
    assert "Invalid menu choice" in out and "1. Cafe" in out
    assert out.count("Operation failed") == 3
    assert "Item ID: 42" in out


def test_delete_and_cancel(menu, restaurant):
    path, backup, run = menu
    save_data([restaurant], path, backup)
    run("5", "1", "", "3", "description", "no", "6")
    assert load_data(path) == [restaurant] and not backup.exists()
    run("5", "1", "yes", "6")
    assert load_data(path) == [] and load_data(backup) == [restaurant]


def test_edit(menu, restaurant):
    path, backup, run = menu
    save_data([restaurant], path, backup)
    run("4", "1", "", "", "", "", "4", "3", "Pie, Tea", "", "", "", "6")
    expected = {**restaurant.model_dump(), "rating": 4, "price_range": 3,
                "signatures": ["Pie", "Tea"]}
    assert load_data(path)[0].model_dump() == expected
    assert "Operation failed" in run("4", "1", "", "", "", "", "bad", "6")
    assert load_data(path)[0].model_dump() == expected


def test_add(menu, monkeypatch, restaurant):
    path, _, run = menu
    client = Mock()
    client.chat.return_value = restaurant.model_dump_json(exclude={"itemId"})
    monkeypatch.setattr(ui, "LLMClient", Mock(return_value=client))
    monkeypatch.setattr(ui, "load_and_split_raw_data", lambda: ["first", "example"])
    assert "Item ID: 1000001" in run("3", "description", "y", "6")
    assert load_data(path)[0].name == "Cafe"
    client.chat.side_effect = RuntimeError("Extraction failed")
    assert "Extraction failed" in run("3", "description", "yes", "6")
    assert len(load_data(path)) == 1


def test_missing_key_on_add(menu, monkeypatch):
    from src.llm.client import LLMClient

    path, _, run = menu
    monkeypatch.setattr(config, "GEMINI_API_KEY", None)
    monkeypatch.setattr(ui, "LLMClient", LLMClient)
    assert "API key is missing" in run("3", "description", "yes", "6")
    assert not path.exists()


def test_offline_cli_entry():
    result = subprocess.run(
        [sys.executable, "-m", "src.cli", "manage-restaurants"],
        cwd=Path(__file__).resolve().parents[1], env={**os.environ, "GEMINI_API_KEY": ""},
        input="6\n", text=True, capture_output=True, check=True, timeout=30,
    )
    assert "Restaurant Data Management" in result.stdout

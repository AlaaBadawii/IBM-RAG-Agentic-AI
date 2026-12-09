"""Persistence, extraction and record identity tests using temporary files."""

import json
from unittest.mock import Mock

import pytest

from src.management import restaurant_manager as manager
from src.schemas.restaurant import Restaurant, RestaurantRecord


def record(item_id=1000001):
    return RestaurantRecord(itemId=item_id, name="Olive", location="Oakland",
                            type="Greek", food_style="Grilled", environment="Indoor")


def test_load_and_backup(tmp_path):
    path, backup = tmp_path / "records.json", tmp_path / "backup.json"
    assert manager.load_data(path) == []
    manager.save_data([record()], path, backup)
    original = path.read_bytes()
    assert not backup.exists()
    assert manager.load_data(path) == [record()]
    manager.save_data([], path, backup)
    assert backup.read_bytes() == original
    assert manager.load_data(path) == []


@pytest.mark.parametrize("content,error", [("{", json.JSONDecodeError), ("{}", TypeError),
                                          ("[null]", ValueError), ("[{}]", ValueError)])
def test_reject_bad_data(tmp_path, content, error):
    path = tmp_path / "records.json"
    path.write_text(content)
    with pytest.raises(error):
        manager.load_data(path)


def test_indices():
    records = [record()]
    assert manager.get_restaurant(records, 0) is records[0]
    for index in (-1, 1):
        with pytest.raises(IndexError):
            manager.get_restaurant(records, index)
    for index in (True, 0.0, "0"):
        with pytest.raises(TypeError):
            manager.get_restaurant(records, index)


def test_add_after_delete(tmp_path, monkeypatch):
    path, backup = tmp_path / "records.json", tmp_path / "backup.json"
    extracted = Restaurant.model_validate(record().model_dump())
    extract = Mock(return_value=extracted)
    monkeypatch.setattr(manager, "structure_restaurant", extract)
    client = Mock()

    def add():
        return manager.add_restaurant("description", "example", client, path, backup)

    first, second, third = add(), add(), add()
    assert first.itemId == 1000001
    assert manager.delete_restaurant(1, path, backup) == second
    assert manager.load_data(path) == [first, third]
    fourth = add()
    extract.assert_called_with("description", "example", client)
    assert fourth.itemId == third.itemId + 1
    assert manager.load_data(path) == [first, third, fourth]


def test_update(tmp_path):
    path, backup = tmp_path / "records.json", tmp_path / "backup.json"
    manager.save_data([record()], path, backup)
    edited = manager.update_restaurant(0, {"rating": 0}, path, backup)
    assert edited.model_dump() == {**record().model_dump(), "rating": 0}
    assert manager.load_data(path) == [edited]


@pytest.mark.parametrize("updates", [{"itemId": 2}, {"extra": True}, {"rating": 9}])
def test_rejected_update_preserves_file(tmp_path, updates):
    path, backup = tmp_path / "records.json", tmp_path / "backup.json"
    manager.save_data([record()], path, backup)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        manager.update_restaurant(0, updates, path, backup)
    assert path.read_bytes() == before
    assert not backup.exists()

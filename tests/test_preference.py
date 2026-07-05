"""Tests for fppt.preference."""

import pytest

from fppt.preference import (
    PreferenceError,
    add_preference,
    delete_preference,
    ensure_preference_store,
    list_preferences,
    preference_csv_path,
)
from fppt.project import init_workspace


def test_preference_store_created_by_init(tmp_path):
    init_workspace(tmp_path)
    path = preference_csv_path(tmp_path)
    assert path.exists()
    assert path.read_text(encoding="utf-8") == "id,text,created_at\n"
    assert ensure_preference_store(tmp_path) == path


def test_add_list_and_delete_preference(tmp_path):
    init_workspace(tmp_path)
    first = add_preference(tmp_path, " Prefer fewer words per slide. ")
    second = add_preference(tmp_path, "Use strong section titles.")
    assert first.id == "pref-001"
    assert second.id == "pref-002"
    assert [item.text for item in list_preferences(tmp_path)] == [
        "Prefer fewer words per slide.",
        "Use strong section titles.",
    ]

    deleted = delete_preference(tmp_path, "pref-001")
    assert deleted.text == "Prefer fewer words per slide."
    assert [item.id for item in list_preferences(tmp_path)] == ["pref-002"]

    added_after_delete = add_preference(tmp_path, "Keep charts simple.")
    assert added_after_delete.id == "pref-001"


def test_preference_errors(tmp_path):
    init_workspace(tmp_path)
    with pytest.raises(PreferenceError, match="empty"):
        add_preference(tmp_path, " ")
    with pytest.raises(PreferenceError, match="empty"):
        delete_preference(tmp_path, " ")
    with pytest.raises(PreferenceError, match="not found"):
        delete_preference(tmp_path, "pref-404")


def test_preference_requires_workspace(tmp_path):
    with pytest.raises(Exception, match="fppt init"):
        list_preferences(tmp_path)

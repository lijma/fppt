"""Workspace-level fppt user preferences."""

from __future__ import annotations

import csv
import datetime
from dataclasses import dataclass
from pathlib import Path

from fppt.project import ensure_workspace, workspace_dir

PREFERENCE_CSV = "preference.csv"


class PreferenceError(RuntimeError):
    """Raised for user-actionable preference failures."""


@dataclass(frozen=True)
class Preference:
    """A user presentation preference remembered by fppt."""

    id: str
    text: str
    created_at: str


def preference_csv_path(root: Path) -> Path:
    return workspace_dir(root) / PREFERENCE_CSV


def ensure_preference_store(root: Path) -> Path:
    ensure_workspace(root)
    path = preference_csv_path(root)
    if not path.exists():
        _write_preferences(root, [])
    return path


def list_preferences(root: Path) -> list[Preference]:
    ensure_preference_store(root)
    rows = _read_preferences(root)
    return [Preference(str(row["id"]), str(row["text"]), str(row["created_at"])) for row in rows]


def add_preference(root: Path, text: str) -> Preference:
    value = text.strip()
    if not value:
        raise PreferenceError("Preference text cannot be empty.")
    rows = _read_preferences(root)
    existing_ids = {str(row.get("id", "")) for row in rows}
    next_id = _next_preference_id(existing_ids)
    row = {
        "id": next_id,
        "text": value,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    _write_preferences(root, rows + [row])
    return Preference(row["id"], row["text"], row["created_at"])


def delete_preference(root: Path, preference_id: str) -> Preference:
    clean_id = preference_id.strip()
    if not clean_id:
        raise PreferenceError("Preference id cannot be empty.")
    rows = _read_preferences(root)
    kept: list[dict] = []
    deleted: dict | None = None
    for row in rows:
        if str(row.get("id")) == clean_id:
            deleted = row
        else:
            kept.append(row)
    if deleted is None:
        raise PreferenceError(f"Preference '{clean_id}' not found.")
    _write_preferences(root, kept)
    return Preference(str(deleted["id"]), str(deleted["text"]), str(deleted["created_at"]))


def _next_preference_id(existing_ids: set[str]) -> str:
    index = 1
    while True:
        candidate = f"pref-{index:03d}"
        if candidate not in existing_ids:
            return candidate
        index += 1


def _read_preferences(root: Path) -> list[dict]:
    path = ensure_preference_store(root)
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write_preferences(root: Path, rows: list[dict]) -> None:
    path = preference_csv_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["id", "text", "created_at"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: str(row.get(field) or "") for field in fieldnames})

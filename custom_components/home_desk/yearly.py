"""Start fresh every year: what happens to the ticket data at the turn of the year. Nothing here needs Home Assistant.

When the setting is on, the first moment Home Desk sees a new year (local midnight on 1 January, or the next start if Home
Assistant was off then), the year's tickets are archived next to the ticket file and cleared, and numbering starts again at
#1. Tickets that are still open and High or Urgent priority carry over: they are renumbered from #1 and say where they came
from. Settings, people's notification choices, labels and categories stay as they are.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ACTIVE = ("new", "in_progress")
CARRY_PRIORITIES = ("high", "urgent")
YEAR_KEY = "yearly_reset_year"  # in the ticket data: the year the tickets belong to, set when the setting is first seen on
ACTOR = "Home Desk"


def archive_path(storage_file: Path, year: int) -> Path:
    return storage_file.with_name(f"{storage_file.name}.year-{int(year)}")


def archive(storage_file: Path, year: int) -> Path | None:
    """Copy the ticket file for `year`, unless that year already has a copy (a second copy must never replace the first)."""
    target = archive_path(storage_file, year)
    if not storage_file.is_file() or target.exists():
        return None
    shutil.copyfile(storage_file, target)
    return target


def plan(data: dict[str, Any], year: int) -> int | None:
    """Which year to close now, or None. A first look only records the year, so switching the setting on never clears anything."""
    last = data.get(YEAR_KEY)
    if not isinstance(last, int):
        data[YEAR_KEY] = int(year)
        return None
    return last if year > last else None


def carries(ticket: dict[str, Any]) -> bool:
    return ticket.get("status") in ACTIVE and ticket.get("priority") in CARRY_PRIORITIES


def rollover(data: dict[str, Any], closing_year: int, new_year: int, now: str | None = None) -> dict[str, Any]:
    """Clear the year in place. Returns {"carried": {old: new}, "removed": count, "files": [(folder, name), ...]}.

    `files` are the attachment files of the tickets that went, for the caller to delete (each is in the folder of the ticket
    it was first added to). A carried ticket keeps its files where they are: its attachments remember their folder."""
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    tickets = sorted(data.get("tickets", {}).values(), key=lambda t: int(t["id"]))
    kept = [t for t in tickets if carries(t)]
    gone = [t for t in tickets if not carries(t)]
    renumber = {int(t["id"]): n for n, t in enumerate(kept, start=1)}

    files: list[tuple[int, str]] = []
    keep_files = {(int(a.get("ticket", t["id"])), f"{a['id']}.{a['ext']}") for t in kept for a in t.get("attachments", []) if a.get("id") and a.get("ext")}
    for t in gone:
        for a in t.get("attachments", []):
            if a.get("id") and a.get("ext"):
                f = (int(a.get("ticket", t["id"])), f"{a['id']}.{a['ext']}")
                if f not in keep_files:
                    files.append(f)

    new_tickets: dict[str, Any] = {}
    for t in kept:
        old = int(t["id"])
        t["id"] = renumber[old]
        for a in t.get("attachments", []):
            a.setdefault("ticket", old)  # the file stays in the old ticket's folder
        t["links"] = sorted(renumber[i] for i in t.get("links", []) if i in renumber)
        if t.get("merged_into") is not None:
            t["merged_into"] = renumber.get(t["merged_into"])
        t["carried_from"] = {"year": int(closing_year), "id": old}
        events = t.setdefault("events", [])
        events.append(
            {
                "id": len(events) + 1,
                "actor": ACTOR,
                "kind": "comment",
                "body": f"Carried over from {closing_year} as #{old}: still open, and {t['priority'].capitalize()} priority.",
                "data": {"carried_from": t["carried_from"]},
                "created_at": now,
            }
        )
        t["updated_at"] = now
        new_tickets[str(t["id"])] = t

    data["tickets"] = new_tickets
    data["next_id"] = len(kept) + 1
    data["seen"] = {}  # read marks pointed at the old numbers
    data["deleted_repairs"] = []  # a repair still there in the new year gets a ticket again
    data[YEAR_KEY] = int(new_year)
    return {"carried": renumber, "removed": len(gone), "files": files}


def safe_name(year: Any) -> str:
    return re.sub(r"[^0-9]", "", str(year)) or "unknown"

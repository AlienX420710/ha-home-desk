"""Start fresh every year (custom_components/home_desk/yearly.py). No Home Assistant needed.

Run:  python3 -I tests/test_yearly.py
"""
import importlib.util
import tempfile
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "home_desk"
spec = importlib.util.spec_from_file_location("yearly", PKG / "yearly.py")
yearly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yearly)


def ticket(i, status, priority, links=(), attachments=()):
    return {"id": i, "status": status, "priority": priority, "links": list(links), "merged_into": None,
            "attachments": list(attachments), "events": [{"id": 1, "kind": "created"}]}


data = {
    "tickets": {
        "5": ticket(5, "new", "normal", attachments=[{"id": "a", "ext": "jpg"}]),
        "9": ticket(9, "in_progress", "urgent", links=[5, 12]),
        "12": ticket(12, "new", "high", links=[9], attachments=[{"id": "b", "ext": "png"}]),
        "20": ticket(20, "resolved", "urgent"),
    },
    "next_id": 21, "settings": {"x": 1}, "notify": {"u": {}}, "label_registry": {"bug": {}}, "category_registry": {"c": {}},
    "seen": {"u": {"tickets": {"5": 1}}}, "deleted_repairs": ["k"],
}

# switching on only records the year
assert yearly.plan(data, 2026) is None and data[yearly.YEAR_KEY] == 2026
assert yearly.plan(data, 2026) is None, "same year: nothing to do"
assert yearly.plan(data, 2027) == 2026

out = yearly.rollover(data, 2026, 2027, now="2027-01-01T06:00:05+00:00")
assert out["carried"] == {9: 1, 12: 2} and out["removed"] == 2
assert sorted(data["tickets"]) == ["1", "2"] and data["next_id"] == 3
one, two = data["tickets"]["1"], data["tickets"]["2"]
assert one["links"] == [2] and two["links"] == [1], "links follow the new numbers, links to cleared tickets go"
assert two["attachments"][0]["ticket"] == 12, "a carried file stays in its old folder"
assert out["files"] == [(5, "a.jpg")], "only the cleared tickets' files are deleted"
assert one["carried_from"] == {"year": 2026, "id": 9} and "as #9" in one["events"][-1]["body"]
assert data["seen"] == {} and data["deleted_repairs"] == [] and data[yearly.YEAR_KEY] == 2027
assert data["settings"] == {"x": 1} and data["notify"] == {"u": {}} and data["label_registry"] and data["category_registry"]

with tempfile.TemporaryDirectory() as tmp:
    f = Path(tmp) / "home_desk.tickets"
    f.write_text("year 2026")
    made = yearly.archive(f, 2026)
    assert made.name == "home_desk.tickets.year-2026" and made.read_text() == "year 2026"
    f.write_text("later")
    assert yearly.archive(f, 2026) is None and made.read_text() == "year 2026", "an archive is never replaced"

print("yearly: all passed")

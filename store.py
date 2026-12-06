"""Save gym leads to a CSV and remember finished searches."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

COLUMNS = [
    "name",
    "phone",
    "email",
    "website",
    "facebook",
    "instagram",
    "address",
    "city",
    "category",
    "rating",
    "reviews",
    "maps_url",
    "lead_score",
]


def checkpoint_path(csv_path: Path) -> Path:
    return csv_path.with_suffix(".checkpoint.json")


def load_done(csv_path: Path) -> set[str]:
    path = checkpoint_path(csv_path)
    if not path.exists():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    return set(data.get("completed", []))


def mark_done(csv_path: Path, task: str) -> None:
    done = load_done(csv_path)
    done.add(task)
    checkpoint_path(csv_path).write_text(
        json.dumps({"completed": sorted(done)}, indent=2) + "\n",
        encoding="utf-8",
    )


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def phone_key(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("44") and len(digits) >= 12:
        digits = "0" + digits[2:]
    if digits.startswith("1") and len(digits) == 11:
        digits = digits[1:]
    return digits if len(digits) >= 10 else ""


def name_key(name: str) -> str:
    text = _clean(name).lower()
    text = re.sub(r"\b(limited|ltd|llc|plc|inc|gym)\b", " ", text)
    return "".join(ch for ch in text if ch.isalnum() or ch.isspace()).split("|")[0].strip()


def lead_score(row: dict) -> int:
    score = 0
    if phone_key(row.get("phone") or ""):
        score += 40
    website = (row.get("website") or "").lower()
    if website and "facebook.com" not in website and "instagram.com" not in website:
        score += 25
    if "@" in (row.get("email") or ""):
        score += 25
    if row.get("facebook") or row.get("instagram"):
        score += 10
    try:
        reviews = int(float(row.get("reviews") or 0))
    except ValueError:
        reviews = 0
    score += min(max(reviews, 0), 200) // 10
    return score


def load_rows(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def known_identities(path: Path) -> tuple[set[str], set[str]]:
    names: set[str] = set()
    phones: set[str] = set()
    for row in load_rows(path):
        name = name_key(row.get("name") or "")
        if name:
            names.add(name)
        phone = phone_key(row.get("phone") or "")
        if phone:
            phones.add(phone)
    return names, phones


def _same_gym(old: dict, new: dict) -> bool:
    old_phone = phone_key(old.get("phone") or "")
    new_phone = phone_key(new.get("phone") or "")
    if old_phone and new_phone and old_phone == new_phone:
        return True
    old_name = name_key(old.get("name") or "")
    new_name = name_key(new.get("name") or "")
    same_city = _clean(old.get("city")).lower() == _clean(new.get("city")).lower()
    return bool(old_name and old_name == new_name and same_city)


def _merge_category(old: str, new: str) -> str:
    parts: list[str] = []
    for chunk in (old, new):
        for bit in (chunk or "").split(";"):
            bit = bit.strip()
            if bit and bit not in parts:
                parts.append(bit)
    return "; ".join(parts)


def _merge(old: dict, new: dict) -> None:
    for column in COLUMNS:
        if column in {"category", "lead_score"}:
            continue
        if not _clean(old.get(column)) and _clean(new.get(column)):
            old[column] = _clean(new.get(column))
    old["category"] = _merge_category(old.get("category") or "", new.get("category") or "")
    old["lead_score"] = str(lead_score(old))


def _blank() -> dict:
    return {column: "" for column in COLUMNS}


def add_listing(path: Path, listing: dict) -> bool:
    """Insert or merge one gym. Returns True when a new gym was added."""
    row = _blank()
    for column in COLUMNS:
        if column == "lead_score":
            continue
        row[column] = _clean(listing.get(column))
    row["lead_score"] = str(lead_score(row))
    rows = load_rows(path)
    for existing in rows:
        if _same_gym(existing, row):
            _merge(existing, row)
            _write(path, rows)
            return False
    rows.append(row)
    _write(path, rows)
    return True


def _write(path: Path, rows: list[dict]) -> None:
    rows.sort(key=lambda row: (-int(row.get("lead_score") or 0), (row.get("name") or "").lower()))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: _clean(row.get(column)) for column in COLUMNS})

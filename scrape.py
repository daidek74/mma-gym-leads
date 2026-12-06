#!/usr/bin/env python3
"""Find MMA gyms on Google Maps and save public contact leads."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from maps_search import scrape_maps
from store import add_listing, known_identities, load_done, mark_done

ROOT = Path(__file__).resolve().parent

SEARCHES = [
    "MMA gym",
    "mixed martial arts gym",
    "Brazilian jiu-jitsu",
    "Muay Thai gym",
    "boxing gym",
    "kickboxing gym",
    "martial arts gym",
]


def _cities_from_file(path: Path) -> list[str]:
    cities = []
    for line in path.read_text(encoding="utf-8").splitlines():
        city = line.strip()
        if city and not city.startswith("#"):
            cities.append(city)
    return cities


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search Google Maps for MMA gyms and save leads to leads.csv."
    )
    parser.add_argument("cities", nargs="*", help="City names. Quote names that contain spaces.")
    parser.add_argument("--file", help="Text file with one city per line")
    parser.add_argument("--search", action="append", default=[], help="Extra Maps search phrase")
    parser.add_argument("--visible", action="store_true", help="Show Chrome while searching")
    parser.add_argument("--limit", type=int, default=0, help="Max new gyms per search (0 = all)")
    parser.add_argument("--output", default=str(ROOT / "leads.csv"), help="CSV file to write")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    cities = list(args.cities)
    if args.file:
        cities.extend(_cities_from_file(Path(args.file)))
    cities = [city.strip() for city in cities if city.strip()]
    if not cities:
        print("Name at least one city. Example: python3 scrape.py Manchester Leeds")
        sys.exit(1)

    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    searches = SEARCHES + [item.strip() for item in args.search if item.strip()]
    added = 0

    for city in cities:
        for category in searches:
            task = f"{category} in {city}"
            if task in load_done(output):
                print(f"Already done: {task}")
                continue
            names, phones = known_identities(output)

            def save(listing: dict) -> None:
                nonlocal added
                if add_listing(output, listing):
                    added += 1

            try:
                finished = scrape_maps(
                    city,
                    category,
                    headless=not args.visible,
                    limit=args.limit,
                    known_names=names,
                    known_phones=phones,
                    on_listing=save,
                )
            except KeyboardInterrupt:
                print(f"\nStopped. {added} new gyms saved in {output.name}. Run the same command to continue.")
                sys.exit(130)
            except Exception as error:
                print(f"  Search failed ({task}): {error}")
                print("  This search was not marked done, so the next run will try it again.")
                continue
            if finished:
                mark_done(output, task)
            else:
                print("  Partial search was not marked done. Run again without --limit to finish it.")

    print(f"Done. {added} new gyms saved in {output}")


if __name__ == "__main__":
    main()

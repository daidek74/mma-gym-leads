# MMA gym leads

Search Google Maps for MMA and martial-arts gyms in any city and save a spreadsheet of public contact details.

Each row is one gym: name, phone, email (when Maps shows one), website, Facebook, Instagram, address, rating, review count, and a Maps link. Gyms found under more than one search are merged into a single row.

Nothing is emailed or messaged. The sheet is a list to work from.

## What you need

- Python 3.9 or newer
- Google Chrome

## Setup

```bash
cd mma-gym-leads
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead of `source`.

## Search

```bash
python3 scrape.py Manchester Leeds
python3 scrape.py "New York" Dublin
python3 scrape.py --file cities.txt
python3 scrape.py --visible Belfast
python3 scrape.py --limit 10 Manchester
```

`--visible` opens Chrome so you can watch the search. `--limit` caps how many new gyms are opened per search (useful for a quick test).

Cities can also live in a text file, one city per line. Blank lines and lines starting with `#` are ignored.

```text
Manchester
Leeds
Belfast
```

## Results

Leads are written to `leads.csv` in this folder, best contacts first (phone, website, and email score higher). Run the same cities again and finished searches are skipped. Delete `leads.checkpoint.json` if you want to search a city from scratch.

Extra search phrases:

```bash
python3 scrape.py --search "wrestling club" Glasgow
```

The default searches are: MMA gym, mixed martial arts gym, Brazilian jiu-jitsu, Muay Thai gym, boxing gym, kickboxing gym, and martial arts gym.

These are public business listings. Use them for genuine enquiries, and check the rules where you contact people.

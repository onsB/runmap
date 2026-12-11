# runmap

Put every run you've ever done on one interactive map.

Reads a **Strava bulk export** (GPX / FIT / TCX, gzipped or not) or a folder of **Garmin FIT files**, and writes a single `runs.html` you can open in any browser.

- Dark or light basemap. Each run is a semi-transparent line, so routes you run often show up brighter.
- Year filter (click to show one year, shift-click to toggle years) and an option to colour by year
- Click a route to see its name, date and distance
- Rides, hikes, etc. are skipped unless you pass `--all-sports`
- Duplicates are dropped, so the same run from Strava and Garmin only appears once
- `--trim 200` hides the first and last 200 m of each run, so you can share the map without showing where you live

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Get your data

**Strava (recommended — has everything your Forerunner synced):**
Strava → Settings → My Account → *Download or Delete Your Account* → **Request your archive**.
You'll get an email with a zip. Put it in `data/` (that folder is gitignored).

**Garmin Connect (optional):** Account Settings → *Export Your Data*, or export single activities as original FIT files. Unzip them into a folder.

## Build the map

```bash
runmap build data/export_12345678.zip -o runs.html
open runs.html            # macOS;  xdg-open on Linux
```

Other options:

```bash
runmap build data/export.zip data/garmin_fit/ -o runs.html   # combine sources
runmap build data/export.zip --walks                         # add walks, in their own colour
runmap build data/export.zip --all-sports                    # include rides, hikes…
runmap build data/export.zip --trim 200                      # hide start/finish (privacy)
runmap build data/export.zip --tolerance 10                  # smaller file, coarser lines
```

## Tests

```bash
pytest
```

## Layout

```
src/runmap/parse.py      GPX/FIT/TCX + Strava export reading, run filter, dedupe
src/runmap/simplify.py   Douglas–Peucker simplification, start/finish trimming
src/runmap/render.py     builds the JSON payload and fills in the template
src/runmap/template.html Leaflet map (loads Leaflet from cdnjs)
src/runmap/cli.py        `runmap build`
```

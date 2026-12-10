# Vietnam Air Quality

When is the air in Hanoi and Ho Chi Minh City cleanest, and which sensors can you believe? A daily
pipeline loads PM2.5 readings from 34 public stations, throws out the ones that are wrong, and
builds a page in Vietnamese. Every source is free and open, with no account or API key.

![The page: PM2.5 by hour, newest readings, and the effect of wind](docs/page.png)

## What the data says

Measured from September 2022 to 6 December 2026.

- **Hanoi's air is cleanest around 2 pm, not at dawn.** It is 20% below the day's mean at 14:00 and
  12% above it at 19:00. From 5 to 7 am it is still 7% above.
- **Ho Chi Minh City is different:** the peak is at 7 am, 26% above the mean. Only two stations have
  enough data there, so treat this as a hint.
- **Calm days are the dirty ones.** From November to March in Hanoi, the
  calmest quarter of days has 1.7 times the PM2.5 of the windiest quarter.
- **The free global model is a weak substitute for sensors.** When CAMS says Hanoi is above
  Vietnam's daily limit, stations agree half of the time. In Ho Chi Minh City it catches 14% of the
  days that really are above it.

## What makes the data hard

The readings look clean until you check them.

| Problem | Example | What the pipeline does |
|---|---|---|
| Error codes stored as values | The raw PM2.5 mean at the US consulate in Ho Chi Minh City is **−546 µg/m³**, because most rows are `-999` | Labels `-999`, `-9999` and `985` as errors |
| Impossible spikes | 4,988 µg/m³ at Minh Khai | Rejects hours above 500; the highest real one is 468 |
| Frozen sensors | 49 hours in a row of exactly 36 | Rejects runs of 6 or more equal hours |
| Sensors that fail quietly | In November 2026 one station kept sending ordinary numbers that no longer followed any other station | Compares each station with its neighbours every month and rejects it when the correlation is below 0.3, or the level is 3 times off. 19 station-months fail |
| Stations that disappear | Hanoi had 19 usable stations in November 2024 and has 3 now | Never averages stations into one city trend (see below) |
| Late and changed files | A day is published 72 hours after it ends, sometimes months later | Compares file hashes with the last run and rebuilds only the months that differ |

**Why there is no "is it getting better?" chart.** The plain average of Hanoi's stations rose by a
third between April–October 2024 and the same months of 2026, from 25.7 to 34.2 µg/m³. But the
number of stations behind it fell from about 10 a day to 3, so this mostly shows which stations are
left. The few that can be compared with themselves, month by month from 2025 to 2026, disagree: Nhân
Chính did not change over five months (29.2 and 29.2), while Bách Khoa rose over three (29.2 to 35.7).

Bad readings are labelled, never deleted, and a dbt test checks that every station hour in the
archive is still counted at the end.

## How it works

```mermaid
flowchart LR
    A["OpenAQ archive<br/>(public S3)"] --> L["python -m airq load"]
    B["Open-Meteo<br/>CAMS model, ERA5 weather"] --> L
    L --> P[("Parquet, one file<br/>per station and month")]
    P --> D["dbt on DuckDB<br/>11 models, 24 tests"]
    D --> J["site/data.json"] --> W["Static page"]
```

| Decision | Reason |
|---|---|
| DuckDB in a file, no server | 950,000 readings are 8 MB of Parquet, and the whole build takes 10 seconds |
| Raw files keep the error codes | Cleaning rules can change without downloading again, and what was rejected can be counted |
| A month is the unit of loading | A failed or repeated run overwrites whole files, so it can never duplicate a reading |
| Each hour is compared with the mean of its own station and day | A station closing, or one bad week, cannot tilt the result |
| The loaded data lives on a `data` branch with a single commit | The scheduled job needs a memory, and the repository must not grow every day |
| The page is published only after every dbt test passes | Yesterday's correct page is better than today's wrong one |

## Run it

Python 3.11 or newer. The first run downloads four years of data and takes about 6 minutes; later
runs take about a minute.

```bash
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install --editable . --group dev
python -m airq                                  # load, build, export
python -m http.server --directory site          # http://localhost:8000
pytest                                          # offline, about 20 seconds
```

The tests build the whole warehouse from invented stations, each with one known fault, and check that
every fault is caught. Two GitHub Actions workflows do the rest: `ci` runs the tests, and `daily`
refreshes the data and the page.

## Limits

- The page is three days behind, because that is how the archive publishes.
- Three of the 34 stations are private sensors, and one of them is on a 13th floor.
- The neighbour check needs at least two other stations at the same hour. With few stations left, one
  broken sensor can make a good one look wrong.
- The stations were found once, by scanning all 56,824 stations in the archive for those inside
  Vietnam with at least 30 days of data. New stations have to be added to
  [`stations.csv`](transform/seeds/stations.csv) by hand.
- Weather and model values are one point per city, while some stations are 40 km from the centre.

## Sources

- Station readings: [OpenAQ](https://openaq.org), from its
  [public archive](https://registry.opendata.aws/openaq/).
- PM2.5 model: CAMS global atmospheric composition forecasts. Weather: ERA5. Both through
  [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use.
- Limits: QCVN 05:2023/BTNMT (50 µg/m³ a day until the end of 2025, 45 from 2026) and the WHO 2021
  guideline (15 µg/m³ a day).

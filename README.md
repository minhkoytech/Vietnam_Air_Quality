# Vietnam Air Quality

When is the air in Hanoi and Ho Chi Minh City cleanest, and which sensors can you believe? A daily
pipeline loads PM2.5 readings from 34 public stations, throws out the ones that are wrong, forecasts
the next two days in Hanoi, maps dust and weather for the whole country, and builds
[a page in Vietnamese](https://minhkoytech.github.io/Vietnam_Air_Quality/). Every source is free and
open, with no account or API key.

![The page: PM2.5 by hour, and the map of Vietnam](docs/page.png)

## What the data says

Measured from September 2022 to 7 December 2026.

- **Hanoi's air is cleanest around 2 pm, not at dawn.** It is 20% below the day's mean at 14:00 and
  12% above it at 19:00. From 5 to 7 am it is still 7% above.
- **Ho Chi Minh City is different:** the peak is at 7 am, 26% above the mean. Only two stations have
  enough data there, so treat this as a hint.
- **Calm days are the dirty ones.** From November to March in Hanoi, the
  calmest quarter of days has 1.7 times the PM2.5 of the windiest quarter.
- **The free global model is a weak substitute for sensors.** When CAMS says Hanoi is above
  Vietnam's daily limit, stations agree half of the time. In Ho Chi Minh City it catches 14% of the
  days that really are above it.

## The forecast

`forecast = CAMS model × how the station compared with the model over its last 28 published days`

Tried on every past day, using only station readings that were already published that morning:

| Average error, µg/m³ | Hanoi | Ho Chi Minh City |
|---|---|---|
| CAMS model as it is | 16.7 | 10.2 |
| The station's mean over the last 28 days | 14.3 | **7.1** |
| This forecast | **9.9** | 7.7 |

In Hanoi, 73% of its warnings are right, against 49% for the raw model, and it catches 75% of the
days above the limit. In Ho Chi Minh City it does not beat a plain mean, so the page shows no forecast
there. That rule is a column in `mart_forecast_check`, not a decision made by hand.

A ridge regression on the same inputs was slightly better in a separate trial: 10.1 against 10.5 in
Hanoi. In Ho Chi Minh City it did beat the plain mean, 6.3 against 7.0, but caught only 5% of the days
above the limit. One multiplication stays, because it fits in SQL and can be explained in a sentence.

**The trial was checked against real forecasts.** It uses the last model values issued for each day,
which could have made it look better than it is. Open-Meteo keeps almost every CAMS run since 2 April
2026 in its [archive of single runs](https://open-meteo.com/en/docs/single-runs-api), so `fct_forecast`
holds every forecast as it was really made. `mart_forecast_score` counts each station day once, with the
newest forecast from the day before. On the same days, from 3 April to 7 December 2026:

| Average error, µg/m³ | Hanoi | Ho Chi Minh City |
|---|---|---|
| CAMS model, as issued | 17.2 | 10.3 |
| The station's mean over the last 28 days | 13.5 | **6.2** |
| This forecast, as issued | **8.5** | 7.7 |
| The trial above, on the same days | 8.6 | 7.6 |

The trial did not flatter the forecast. Real warnings in Hanoi were right 73% of the time, and 84% of the
days fell inside the range the page shows for 8 days out of 10. The forecast is weakest in December so
far, at 20 on 19 station days, which is too few to say more.

## The map

Dust, temperature, rain and wind for today and tomorrow, for the 34 provinces and cities Vietnam has had
since July 2025. The data comes in cells of the CAMS model, 0.4 degrees or about 45 km. A province is the
mean of its cells, each counted by the share of the province that lies in it. Those shares are the seed
`province_cells.csv`, computed once from the borders, and a dbt test checks that they add up to 100%.
Small provinces that share a cell look alike, because the data has no more detail than that.

Borders have to be checked too. The first source tried, Natural Earth, draws Lai Châu 35% too small. The
borders here are the 63 old provinces of geoBoundaries, merged into the new 34. Their areas are within 11%
of the official ones, 3% on average.

The 67 named places get weather for their own position and height, because a town can be 6 °C warmer than
the mountains in the same cell. The cells use their mean height: taken at its centre, the cell next to
Hà Giang was 9 °C, the top of a 2,100 m mountain, while the town had 21 °C.

Dust on the map is the raw model. Only Hanoi and Ho Chi Minh City have stations to correct it with, and
the page says so next to the map.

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
Chính barely changed over five months (28.3 to 29.2), while Bách Khoa rose over four (28.1 to 33.8).

Bad readings are labelled, never deleted, and a dbt test checks that every station hour in the
archive is still counted at the end.

## When something fails

GitHub's schedule cannot be relied on. All nine scheduled runs from 11 to 14 December 2026 started
**between 11 and 15.6 hours late**, and GitHub may drop a run when it is busy. So the daily job is built
for runs that are late or missing, and for sources that are down.

| What goes wrong | What happens |
|---|---|
| A run starts late, or not at all | The next run fills in the CAMS runs it missed from Open-Meteo's archive, so no forecast is lost. Every run records how late it was, and the page shows the worst of the last 30 days |
| One source is down | The others are still loaded and saved, and the page is built with the last good files of that source. The job turns red |
| A dbt test fails | What was loaded is saved, but the page stays as it was. The job turns red |
| A source goes quiet without an error | `mart_source` compares its age with [`sources.csv`](transform/seeds/sources.csv). The page marks it as late and the job turns red |
| The saved data cannot be fetched | The job stops at once. Starting from nothing would overwrite the saved forecasts, and the archive may not keep them for ever |
| The whole job stops running | The page compares its own age with the reader's clock and says so after 36 hours |

Every step of every run is one line in `run_log.jsonl`, which dbt turns into `mart_run`.

## How it works

```mermaid
flowchart LR
    A["OpenAQ archive<br/>(public S3)"] --> L["python -m airq load"]
    B["Open-Meteo<br/>CAMS model and forecast, weather"] --> L
    L --> P[("Parquet, one file<br/>per station and month")]
    P --> D["dbt on DuckDB<br/>22 models, 41 tests"]
    D --> J["site/data.json"] --> W["Static page"]
```

| Decision | Reason |
|---|---|
| DuckDB in a file, no server | 950,000 readings are 8 MB of Parquet, and the whole build takes 10 seconds |
| Raw files keep the error codes | Cleaning rules can change without downloading again, and what was rejected can be counted |
| A month is the unit of loading | A failed or repeated run overwrites whole files, so it can never duplicate a reading |
| Each hour is compared with the mean of its own station and day | A station closing, or one bad week, cannot tilt the result |
| Each forecast run is saved once and never rewritten | A forecast can only be scored honestly with what it said at the time. The archive fills the gaps, and the copy here stays if the archive drops old runs |
| The loaded data lives on a `data` branch with a single commit | The scheduled job needs a memory, and the repository must not grow every day |
| The map asks for all 321 points in one request | Two requests a run instead of 642, and the answer is refused if one point is missing |
| The job is scheduled four times a day | Scheduled runs on GitHub can be hours late. Running again is harmless, because loading is repeatable |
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
every fault is caught. Others take one source or the build away and check what the run still does. Two
GitHub Actions workflows do the rest: `ci` runs the tests, and `daily` refreshes the data and the page.

## Limits

- Readings on the page are at least three days old, because that is how the archive publishes.
- Three of the 34 stations are private sensors, and one of them is on a 13th floor.
- The neighbour check needs at least two other stations at the same hour. With few stations left, one
  broken sensor can make a good one look wrong.
- The stations were found once, by scanning all 56,824 stations in the archive for those inside
  Vietnam with at least 30 days of data. New stations have to be added to
  [`stations.csv`](transform/seeds/stations.csv) by hand.
- The station half of a forecast is worked out again on every run, so a reading that arrives months late
  can still move an old forecast a little.
- For the station charts, weather and model values are one point per city, while some stations are 40 km
  from the centre.

## Sources

- Station readings: [OpenAQ](https://openaq.org), from its
  [public archive](https://registry.opendata.aws/openaq/).
- PM2.5 model: CAMS global atmospheric composition forecasts. Weather: ERA5 for the past, and the best
  model Open-Meteo has for each place for the next days. All through
  [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use.
- Province borders: [geoBoundaries](https://www.geoboundaries.org), CC BY 4.0, merged and simplified, with
  Hoàng Sa and Trường Sa drawn as points. Places: [GeoNames](https://www.geonames.org), CC BY 4.0.
- Limits: QCVN 05:2023/BTNMT (50 µg/m³ a day until the end of 2025, 45 from 2026) and the WHO 2021
  guideline (15 µg/m³ a day).

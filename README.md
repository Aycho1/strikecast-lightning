# Strikecast

Live lightning forecasts for the Americas. A small neural network reads NOAA satellite data as it arrives, gives every 28 km square a chance of lightning for the next hour, and then has each forecast scored against what the satellite actually saw.

![The live map: forecast in orange, new flashes in white](docs/screenshot.png)

## What it does

- Follows the GOES-19 lightning feed, which publishes a file every 20 seconds. Files reached the page 9 to 11 seconds after their window ended in local runs.
- Issues a forecast every 5 minutes for 0 to 30 and 30 to 60 minutes ahead.
- Scores each forecast when its window closes, next to a simple rule, and shows the running record on the page.
- "Was it right?" draws hits, misses and false alarms for the latest forecast that can be checked.

## Results on days the model never saw

Tested on 790 forecasts from 18 days, July to December 2026. Training used 45 days from April 2025 to March 2026, and tuning used 10 days from April to June 2026. About 83 million flashes in total.

| | 0 to 30 min | 30 to 60 min |
|---|---|---|
| Error (Brier) against the simple rule | **10.1% lower** (95% interval 9.4 to 10.8) | **12.2% lower** (11.4 to 13.0) |
| Error against the rule plus storm motion | 10.6% lower | 9.3% lower |
| Days it beat both | 18 of 18 | 18 of 18 |
| Struck squares that had a warning | 62% (simple rule 54%) | 53% (55%) |
| Warnings that came true | 69% (simple rule 70%) | 51% (36%) |

The simple rule is a lookup table fitted on the training days: how often does a square flash next, given its own recent flashes and how many neighbours are active? "Storm motion" first shifts the current pattern along its recent movement using optical flow.

Probabilities are close to honest. When the 0 to 30 minute forecast said 39% on average, lightning came 40% of the time; at 89% it came 91% of the time.

## How it works

```mermaid
flowchart LR
  S3[(NOAA public bucket<br/>file every 20 s)] --> W[Worker: list, download, parse]
  W --> G[Rolling flash maps<br/>12 x 5 min, 448 x 448 cells]
  G --> M[U-Net, ONNX Runtime]
  G --> B[Simple rule]
  M --> F[Forecast every 5 min]
  F --> V[Score when the window closes]
  B --> V
  G --> V
  V --> L[(SQLite ledger)]
  W -- flashes --> E[Server-sent events]
  F --> E
  V --> E
  E --> UI[React + shadcn/ui, canvas map]
```

One container, no database server and no API keys. In a container held to 512 MB and a tenth of a CPU, the first forecast was up 50 seconds after start and memory stayed under 300 MB.

Hosts with free plans often wipe the disk when a service sleeps. On start-up the server reloads the last hour first, then replays the two hours before that, so the record is never empty. Replayed forecasts use only data from before their issue time, and the page says how many of them there are.

## Run it

```bash
docker build -t strikecast . && docker run -p 8000:8000 strikecast
```

Or without Docker (Python 3.12, Node 22):

```bash
pip install -r requirements.txt
(cd web && npm ci && npm run build)
uvicorn strikecast.app:create_app --factory
```

Open http://localhost:8000.

| Variable | Default | Meaning |
|---|---|---|
| `STRIKECAST_DB` | in memory | Path of the SQLite score ledger |
| `STRIKECAST_REPLAY_HOURS` | 2 | Hours to replay at start-up |

## Deploy

`render.yaml` describes the service for Render: New, Blueprint, pick this repository. The free plan sleeps after 15 minutes without visitors and takes a minute or two to wake. A paid instance stays awake and builds an unbroken live record.

## Tests

```bash
pip install pytest httpx ruff && pytest -q
cd web && npm test
```

They cover the no-peeking rule, missing and duplicate files, scoring each window once, slow browsers, and the full path from start-up to scored forecasts. CI also starts the container and waits for a forecast from the real feed.

## Retrain

```bash
pip install torch onnx opencv-python-headless
python training/download.py   # about 25 minutes, 1.2 GB kept
python training/train.py      # about 40 minutes on 4 CPU cores
python training/evaluate.py   # scores the test days and writes model/
```

## Limits

- The satellite sees flashes, not ground strikes, and its position error can be several kilometres.
- Most of the skill is about storms that already exist: how they grow, move and die. When lightning struck with none within about 60 km in the past hour, the 0 to 30 minute forecast never gave a warning (0 of 4,888 squares on nine test days). That is about 5% of all struck squares.
- It uses lightning alone. Radar and cloud imagery would help most with new storms.
- One training run with one random seed. The intervals above cover day-to-day variation, not retraining.
- A portfolio project. For safety decisions, use your national weather service.

Data: NOAA GOES-R Series Geostationary Lightning Mapper, public domain, via the NOAA Open Data Dissemination program.

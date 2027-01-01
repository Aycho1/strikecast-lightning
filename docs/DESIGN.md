# Design notes

How Strikecast works, why it is built this way, and what each choice costs. Results are in the [README](../README.md#results-on-days-the-model-never-saw).

## One flash, from satellite to screen

1. The lightning sensor on GOES-19 records a flash. NOAA groups 20 seconds of flashes into one netCDF file and puts it in a public S3 bucket.
2. `Service.follow` in [`app.py`](../strikecast/app.py) lists the bucket every 4 seconds and downloads the files it does not have. `glm.parse` keeps the latitude and longitude of each good-quality flash.
3. `Engine.add` in [`engine.py`](../strikecast/engine.py) turns positions into grid cells and stores them by file start time. A file that arrives twice is ignored.
4. The new points go to every open browser over server-sent events.
5. When data up to a 5 minute mark has arrived, `Engine.issue` builds 12 maps of flash counts, adds solar time, season and latitude, and runs the network. The result is a chance of lightning per cell for 0 to 30 and 30 to 60 minutes ahead.
6. When each window closes, `Engine.score_due` compares the forecast with what the satellite saw, next to the simple rule's forecast, and `Ledger` stores the result.

## Why this problem

The truth arrives on its own within the hour. Every forecast can be graded automatically, in public, next to a baseline. Most models are never checked again after training.

## Evaluation

**Split by date.** Neighbouring 5 minute maps are nearly identical, so a random split would put near-copies of the training data in the test set and inflate the score. Training ends in March 2026, tuning uses April to June 2026, and the test runs from July 2026.

**A baseline that is hard to beat.** Storms mostly stay close to where they are, so "same place as now" is already a decent forecast. The simple rule is a lookup table of how often a square flashes next, given its own recent flashes and how many neighbours are active. A second baseline first moves the pattern along its recent motion.

**Brier score, not accuracy.** More than 99% of squares have no lightning, so a model that always says "no" would be over 99% accurate. The Brier score is the mean squared error of a probability, and it rewards honest probabilities.

**Serving cannot peek.** `issue(t)` reads only data from before `t`, and a test checks it. That is also what makes the start-up replay fair: a replayed forecast is the one the server would have made at the time.

## Choices and their costs

| Decision | Why | Cost |
|---|---|---|
| U-Net | Input and output are both maps. The downsampling path sees whole storm systems, and the skip connections keep exact positions | Convolutions smooth out sharp detail |
| Fold 2 x 2 cells into channels first | Cuts compute to about a quarter, which matters on a small server | Slightly less spatial detail inside the network |
| ONNX Runtime for serving | No PyTorch in the image, and it runs in under 300 MB | An export step after training |
| Server-sent events rather than WebSockets | Data flows one way, and browsers reconnect by themselves | Anything the browser sends needs a normal request |
| One process with state in memory | One container, no database server | Each extra copy would keep its own separate record |
| Replay the archive at start-up | Free hosts lose their disk when they sleep, and the record should never be empty | Extra downloads and forecasts after each start |
| Drop a browser that stops reading | One slow connection cannot grow the server's memory | That browser has to reconnect |
| Refuse to forecast with over 5% of files missing | A gap in the data looks the same as a quiet sky | Some forecasts are skipped |

## Where it would break first

Each instance accepts 200 live viewers. Beyond that, the first change would be to separate the worker that makes forecasts from the servers that send them out, with a small message broker in between.

New storms need different inputs. Lightning alone cannot show a cloud that is about to produce its first flash, so radar or cloud imagery is the most useful next addition.

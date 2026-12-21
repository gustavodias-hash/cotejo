# Performance

Measurements of version 1.1.0 against 1.0.0 plus the vault and the limits, just before the suppliers were queried at the same time. They come from `python -m tools.measure_batch`, on Windows 11 with an Intel Core i5-12400F, 32 GB of memory and Python 3.14, off screen.

The batch has 5,000 different items and two simulated suppliers in another process. Each item takes about three requests per supplier: a search by SKU that finds nothing, a search by description and the product page.

## With the request limits of the demo profiles

The limits, 25 and 20 requests per second, are what a person waits for. 200 items, `--items 200 --limited`:

| | Before | After |
|---|---|---|
| Time | 41.1 s | 29.8 s |
| Estimate for 5,000 items, in proportion | 17 min | 12 min |

One supplier no longer waits for the other, so the batch takes as long as the slowest one.

## Without request limits

This is the cost of the program itself, with 5,000 items.

Headless mode, both versions running at the same moment:

| | Before | After |
|---|---|---|
| Time | 126.8 s | 103.0 s |
| Peak memory | 154 MB | 154 MB |

The gain is smaller here because Python runs one thread at a time, and without the limits almost all the time goes to reading pages.

In the window, `--interface`, one version after the other:

| | Before | After |
|---|---|---|
| Time | 107.2 s | 84.7 s |
| Processor time | 102.6 s | 90.5 s |
| Peak memory | 267 MB | 251 MB |
| Longest pause of the window | 710 ms | 139 ms |
| Pauses over 100 ms | 3 | 3 |
| Change of theme with the 5,000 rows | 1,652 ms | 442 ms |
| Open the "Histórico" tab | 21 ms | 18 ms |

One item in the demo mode, whose portals wait 30 ms before each answer, takes 0.3 s instead of 0.5 s, and the first sign of the search appears in less than 20 ms.

The computer was in use during the measurements, so the clock varied between runs: the same version took up to twice as long when another program was busy. Compare the versions only within the same table.

## What changed in the window

- The table was a `QTableWidget` and is now a `QTableView` whose model keeps the cells inside Qt. The first attempt answered from Python and was worse, with 23 pauses over 100 ms: each cell being painted waited for the threads of the suppliers.
- New rows and log lines are shown in groups, up to ten times per second.
- The log is rewritten as a single edit when the theme or the filter changes.
- The progress counts items. In a batch of 5,000, 1% would take 50 items to appear.

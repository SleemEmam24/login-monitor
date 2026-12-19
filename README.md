# Login Monitor

A defensive analytics project that turns authentication logs into a review queue.
It runs entirely on local CSV data. The default dataset is fictional and uses
documentation IP addresses.

## Run in VS Code on Mac

Open this folder in VS Code. Choose **Terminal → New Terminal**, then run:

```bash
python3 monitor.py
open output/report.html
```

Python 3.9+; no packages to install. The generated folder contains demo events,
an HTML report and a CSV of alerts with evidence.

To use a local CSV that you are allowed to process:

```bash
python3 monitor.py --input path/to/events.csv --output review
```

CSV columns: `timestamp,user,ip,outcome`. Timestamps must include a time-zone
offset, e.g. `2026-01-05T09:00:00+00:00`. Outcomes are `success` or `failure`.
Keep real logs and reports out of public repositories.

## How to review a finding

SQLite counts prior failures from the same source in a rolling five-minute window,
including the current event when it's a failure. Three rules look for at least five
failures for one account, failures for at least five distinct accounts, and a
success after at least five failures for the same account. A five-minute cooldown
per rule, source and account reduces duplicate alerts. An alert includes its rule,
source, account where applicable, timestamp and the count that triggered it.

The demo produces three alerts, one per rule. This checks the rules against
known examples; it does not measure accuracy on production traffic. Shared IPs
and ordinary typing errors can trigger alerts. The project generates reports for
human review and never blocks accounts.

You can preview a generated report before running Python by opening
`example/report.html` in your browser.

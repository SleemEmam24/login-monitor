"""Summarize fictional authentication records; no network activity."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import random
import sqlite3


def demo(path):
    rng = random.Random(42)
    start = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
    records = []
    def add(second, user, ip, outcome):
        records.append(((start + timedelta(seconds=second)).isoformat(), user, ip, outcome))
    for i in range(720):
        add(i * 20, f"user{rng.randrange(40):02}", f"192.0.2.{rng.randrange(1, 35)}",
            "success" if rng.random() < .96 else "failure")
    for i in range(7):
        add(400 + i * 30, "demo_alex", "198.51.100.10", "failure")
    add(620, "demo_alex", "198.51.100.10", "success")
    for i in range(6):
        add(900 + i * 30, f"demo_user{i}", "203.0.113.20", "failure")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "user", "ip", "outcome"])
        writer.writerows(sorted(records))


def load(path, db):
    rows = []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        fields = {"timestamp", "user", "ip", "outcome"}
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError("CSV needs timestamp, user, ip, and outcome columns.")
        for row in reader:
            try:
                dt = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                user, ip, outcome = (row[k].strip() for k in ("user", "ip", "outcome"))
                if dt.tzinfo is None or not user or not ip or outcome not in ("success", "failure"):
                    raise ValueError()
            except (AttributeError, ValueError):
                raise ValueError(f"Invalid record on CSV line {reader.line_num}.") from None
            rows.append((dt.timestamp(), user, ip, outcome))
    db.execute("CREATE TABLE events (ts REAL, user TEXT, ip TEXT, outcome TEXT)")
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?)", rows)
    db.execute("CREATE INDEX events_ip_ts ON events(ip, ts)")


def detect(db):
    """Count failures in the trailing five minutes for each event."""
    sql = """
    SELECT e.ts, e.user, e.ip, e.outcome,
           SUM(CASE WHEN p.user = e.user THEN 1 ELSE 0 END) AS user_failures,
           COUNT(DISTINCT p.user) AS distinct_users
    FROM events e JOIN events p
      ON p.ip = e.ip AND p.outcome = 'failure'
     AND p.ts >= e.ts - 300
     AND (p.ts < e.ts OR (p.ts = e.ts AND p.rowid <= e.rowid))
    GROUP BY e.rowid
    ORDER BY e.ts, e.rowid
    """
    alerts = []
    last_alert = {}
    for ts, user, ip, outcome, failures, users in db.execute(sql):
        hits = []
        if outcome == "failure" and failures >= 5:
            hits.append(("Repeated failures", user, failures))
        if outcome == "failure" and users >= 5:
            hits.append(("Failures across accounts", "(multiple)", users))
        if outcome == "success" and failures >= 5:
            hits.append(("Success after failures", user, failures))
        for rule, account, count in hits:
            key = (rule, account, ip)
            if ts - last_alert.get(key, float("-inf")) >= 300:
                last_alert[key] = ts
                alerts.append((datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                               rule, account, ip, count))
    return alerts


def report(output, db, alerts):
    total, failed = db.execute(
        "SELECT COUNT(*), COUNT(CASE WHEN outcome = 'failure' THEN 1 END) FROM events"
    ).fetchone()
    with (output / "alerts.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "rule", "account", "source", "matched_count"])
        # Keep imported text from being interpreted as a spreadsheet formula.
        def csv_value(value):
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + value
            return value
        writer.writerows(tuple(csv_value(value) for value in row) for row in alerts)
    rows = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row)
                   + "</tr>" for row in alerts)
    (output / "report.html").write_text(f"""<!doctype html><html lang="en">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Login Monitor</title><style>
body{{font:16px system-ui;background:#101827;color:#ecf2ff;margin:40px auto;padding:0 18px;max-width:1000px}}
h1{{font-size:42px}} a{{color:#a2d5ff}} table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:12px;border-bottom:1px solid #425374}} .scroll{{overflow:auto}}
</style><h1>Login Monitor</h1>
<p><strong>{total}</strong> events · <strong>{failed}</strong> failures ·
<strong>{len(alerts)}</strong> alerts</p>
<p>Alerts are leads for human review. Shared IPs or forgotten passwords can produce similar patterns.</p>
<p><a href="alerts.csv">Download alert evidence</a></p>
<div class="scroll"><table><thead><tr><th>Time (UTC)</th><th>Rule</th><th>Account</th>
<th>Source</th><th>Evidence count</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>Rules use a five-minute window. Repeated alerts for the same rule, account, and source
are suppressed for five minutes.</p></html>""", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Use a local CSV instead of the fictional demo.")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        source = args.input
        if source is None:
            source = args.output / "demo_events.csv"
            demo(source)
        elif source.resolve() in {
            (args.output / "alerts.csv").resolve(),
            (args.output / "report.html").resolve(),
        }:
            raise ValueError("Choose an output folder that won't overwrite the input.")
        with sqlite3.connect(":memory:") as db:
            load(source, db)
            alerts = detect(db)
            report(args.output, db, alerts)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not process events: {error}\n")
    print(f"{len(alerts)} alerts. Open {args.output / 'report.html'} in your browser.")


if __name__ == "__main__":
    main()

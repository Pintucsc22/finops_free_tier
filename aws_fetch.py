#!/usr/bin/env python3
import argparse, datetime as dt
import sqlite3
from collections import defaultdict
import boto3

def ensure_provider_service(con, provider_name, service_name):
    cur = con.cursor()
    cur.execute("INSERT OR IGNORE INTO providers(name) VALUES (?)", (provider_name,))
    cur.execute("SELECT provider_id FROM providers WHERE name=?", (provider_name,))
    pid = cur.fetchone()[0]
    cur.execute("INSERT OR IGNORE INTO services(provider_id, name) VALUES (?,?)", (pid, service_name))
    cur.execute("SELECT service_id FROM services WHERE provider_id=? AND name=?", (pid, service_name))
    sid = cur.fetchone()[0]
    return pid, sid

def upsert_daily(con, date, provider_id, service_id, usage, cost, currency):
    con.execute("""
    INSERT INTO daily_usage(usage_date, provider_id, service_id, usage, cost, currency)
    VALUES (?,?,?,?,?,?)
    ON CONFLICT(usage_date, provider_id, service_id) DO UPDATE SET
      usage=excluded.usage,
      cost=excluded.cost,
      currency=excluded.currency
    """, (date, provider_id, service_id, usage, cost, currency))

def fetch_aws_costs(start_date, end_date):
    ce = boto3.client("ce", region_name="us-east-1")
    token = None
    results = []
    while True:
        kwargs = {
            "TimePeriod": {"Start": start_date, "End": end_date},
            "Granularity": "DAILY",
            "Metrics": ["UnblendedCost", "UsageQuantity"],
            "GroupBy": [{"Type": "DIMENSION", "Key": "SERVICE"}],
        }
        if token:
            kwargs["NextPageToken"] = token

        resp = ce.get_cost_and_usage(**kwargs)
        results.extend(resp["ResultsByTime"])
        token = resp.get("NextPageToken")
        if not token:
            break
    return results

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="finops.db")
    ap.add_argument("--start", required=False, help="YYYY-MM-DD (inclusive). Default: first day of current month.")
    ap.add_argument("--end", required=False, help="YYYY-MM-DD (exclusive). Default: tomorrow.")
    ap.add_argument("--debug", action="store_true", help="Print fetched data before inserting")
    args = ap.parse_args()

    today = dt.date.today()
    start = dt.date(today.year, today.month, 1) if not args.start else dt.date.fromisoformat(args.start)
    end = today + dt.timedelta(days=1) if not args.end else dt.date.fromisoformat(args.end)

    results = fetch_aws_costs(start.isoformat(), end.isoformat())

    con = sqlite3.connect(args.db)
    try:
        for day in results:
            date = day["TimePeriod"]["Start"]
            for group in day.get("Groups", []):
                svc = group["Keys"][0]
                amount_cost = float(group["Metrics"]["UnblendedCost"]["Amount"] or 0.0)
                currency = group["Metrics"]["UnblendedCost"]["Unit"]
                usage_qty = float(group["Metrics"]["UsageQuantity"]["Amount"] or 0.0)

                if args.debug:
                    print(f"[DEBUG] {date} | {svc:30} | Usage={usage_qty} | Cost={amount_cost} {currency}")

                pid, sid = ensure_provider_service(con, "aws", svc)
                upsert_daily(con, date, pid, sid, usage_qty, amount_cost, currency)
        con.commit()
        print(f"Upserted AWS costs/usage into {args.db} for {start} to {end} (exclusive)")
    finally:
        con.close()

if __name__ == "__main__":
    main()


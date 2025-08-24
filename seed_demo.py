#!/usr/bin/env python3
import sqlite3, argparse, datetime as dt, random

SERVICES = [
    ("aws","Amazon S3"),
    ("aws","AWS Lambda"),
    ("aws","Amazon EC2"),
    ("gcp","Cloud Storage"),
    ("gcp","Cloud Functions"),
]

def ensure(con, provider, service):
    cur = con.cursor()
    cur.execute("INSERT OR IGNORE INTO providers(name) VALUES (?)", (provider,))
    cur.execute("SELECT provider_id FROM providers WHERE name=?", (provider,))
    pid = cur.fetchone()[0]
    cur.execute("INSERT OR IGNORE INTO services(provider_id, name) VALUES (?,?)", (pid, service))
    cur.execute("SELECT service_id FROM services WHERE provider_id=? AND name=?", (pid, service))
    sid = cur.fetchone()[0]
    return pid, sid

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="finops.db")
    ap.add_argument("--days", type=int, default=14)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    try:
        today = dt.date.today()
        for d in range(args.days, -1, -1):
            day = today - dt.timedelta(days=d)
            for prov, svc in SERVICES:
                pid, sid = ensure(con, prov, svc)
                usage = random.uniform(0, 1000)
                cost = round(random.uniform(0, 0.5), 4)
                con.execute("""
                INSERT OR REPLACE INTO daily_usage(usage_date, provider_id, service_id, usage, cost, currency)
                VALUES (?,?,?,?,?,?)
                """, (day.isoformat(), pid, sid, usage, cost, "USD"))
        con.commit()
        print(f"Seeded demo data for {args.days+1} day(s).")
    finally:
        con.close()

if __name__ == "__main__":
    main()

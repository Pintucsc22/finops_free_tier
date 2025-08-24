#!/usr/bin/env python3
import argparse, sqlite3, datetime as dt
from google.cloud import bigquery

# NOTE: You must set GOOGLE_APPLICATION_CREDENTIALS to a service account JSON.
# Edit the table in the SQL below to your billing export table.
SQL_TEMPLATE = """
SELECT
  DATE(usage_start_time) AS usage_date,
  service.description AS service_name,
  SUM(cost) AS cost,
  ANY_VALUE(currency) AS currency
FROM `PROJECT_ID.DATASET_ID.GCP_BILLING_EXPORT`
WHERE usage_start_time >= @start AND usage_start_time < @end
GROUP BY usage_date, service_name
ORDER BY usage_date, service_name
"""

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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="finops.db")
    ap.add_argument("--start", required=False, help="YYYY-MM-DD (inclusive). Default: first day of current month.")
    ap.add_argument("--end", required=False, help="YYYY-MM-DD (exclusive). Default: tomorrow.")
    ap.add_argument("--project", required=True, help="GCP Project for BigQuery client (where export lives or accessible).")
    ap.add_argument("--sql_table", default="PROJECT_ID.DATASET_ID.GCP_BILLING_EXPORT", help="Fully-qualified export table, used to replace in SQL template.")
    args = ap.parse_args()

    today = dt.date.today()
    start = dt.date(today.year, today.month, 1) if not args.start else dt.date.fromisoformat(args.start)
    end = today + dt.timedelta(days=1) if not args.end else dt.date.fromisoformat(args.end)

    sql = SQL_TEMPLATE.replace("PROJECT_ID.DATASET_ID.GCP_BILLING_EXPORT", args.sql_table)

    client = bigquery.Client(project=args.project)
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("start", "TIMESTAMP", dt.datetime.combine(start, dt.time.min)),
            bigquery.ScalarQueryParameter("end", "TIMESTAMP", dt.datetime.combine(end, dt.time.min)),
        ]
    )
    res = client.query(sql, job_config=job_config).result()

    con = sqlite3.connect(args.db)
    try:
        for row in res:
            date = row["usage_date"].isoformat()
            svc = row["service_name"]
            cost = float(row["cost"] or 0.0)
            currency = row["currency"] or "USD"
            pid, sid = ensure_provider_service(con, "gcp", svc)
            # Usage quantity is not universally present; store None for usage; rely on cost for alerts.
            upsert_daily(con, date, pid, sid, None, cost, currency)
        con.commit()
        print(f"Upserted GCP costs into {args.db} for {start} to {end} (exclusive)")
    finally:
        con.close()

if __name__ == "__main__":
    main()

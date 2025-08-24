#!/usr/bin/env python3
import argparse, sqlite3, datetime as dt, math

# Simplified free-tier rules (edit as needed)
FREE_TIER_RULES = {
  ("aws", "AWS Lambda"): {"unit":"requests", "monthly_limit": 1_000_000, "warn_ratio": 0.8},
  ("aws", "Amazon S3"): {"unit":"GB-mo", "monthly_limit": 5, "warn_ratio": 0.8},
  ("aws", "Amazon EC2"): {"unit":"hours", "monthly_limit": 750, "warn_ratio": 0.8},
  ("gcp", "Cloud Functions"): {"unit":"invocations", "monthly_limit": 2_000_000, "warn_ratio": 0.8},
  ("gcp", "Cloud Storage"): {"unit":"GB-mo", "monthly_limit": 5, "warn_ratio": 0.8},
}

def get_month_range(target_date):
    first = target_date.replace(day=1)
    if first.month == 12:
        nxt = first.replace(year=first.year+1, month=1, day=1)
    else:
        nxt = first.replace(month=first.month+1, day=1)
    return first, nxt

def evaluate(con, provider_filter=None):
    today = dt.date.today()
    start, end = get_month_range(today)
    cur = con.cursor()

    # Aggregate month-to-date usage & cost per service
    q = """
    SELECT p.name as provider, s.name as service, 
           SUM(COALESCE(d.usage,0)) as usage_mtd,
           SUM(COALESCE(d.cost,0)) as cost_mtd,
           MAX(d.currency) as currency
    FROM daily_usage d
    JOIN providers p ON p.provider_id=d.provider_id
    JOIN services s ON s.service_id=d.service_id
    WHERE d.usage_date >= ? AND d.usage_date < ?
      AND (? IS NULL OR p.name = ?)
    GROUP BY p.name, s.name
    """
    cur.execute(q, (start.isoformat(), end.isoformat(), provider_filter, provider_filter))
    rows = cur.fetchall()

    alerts = []
    for provider, service, usage_mtd, cost_mtd, currency in rows:
        key = (provider, service)
        rule = FREE_TIER_RULES.get(key)
        # Alert if any cost posted (non-zero) this month
        if cost_mtd and cost_mtd > 0.0:
            alerts.append((provider, service, "COST_NONZERO", "high", f"Cost accrued {cost_mtd:.2f} {currency} MTD."))

        if rule:
            limit = rule["monthly_limit"]
            ratio = (usage_mtd or 0) / limit if limit > 0 else 0
            if ratio >= rule.get("warn_ratio", 0.8):
                alerts.append((provider, service, "FREETIER_NEAR_LIMIT", "medium",
                               f"Usage MTD {usage_mtd:.2f} {rule['unit']} ~{ratio*100:.1f}% of free-tier {limit}."))
        else:
            # Unknown service: if cost is increasing day-over-day, raise informational alert
            dq = """
            SELECT SUM(cost) FROM daily_usage d
            JOIN providers p ON p.provider_id=d.provider_id
            JOIN services s ON s.service_id=d.service_id
            WHERE p.name=? AND s.name=? AND d.usage_date >= ? AND d.usage_date < ?
            GROUP BY d.usage_date ORDER BY d.usage_date DESC LIMIT 2
            """
            cur2 = con.cursor()
            cur2.execute(dq, (provider, service, start.isoformat(), end.isoformat()))
            costs = [r[0] for r in cur2.fetchall()]
            if len(costs) == 2 and costs[0] > costs[1]:
                alerts.append((provider, service, "COST_TREND_UP", "low", "Cost trending up day-over-day."))

    # Insert alerts
    for provider, service, rule_id, severity, message in alerts:
        cur.execute("SELECT provider_id FROM providers WHERE name=?", (provider,))
        pid = cur.fetchone()[0]
        cur.execute("SELECT service_id FROM services WHERE provider_id=? AND name=?", (pid, service))
        sid = cur.fetchone()[0]
        cur.execute("""INSERT INTO alerts(alert_date, provider_id, service_id, rule_id, severity, message)
                       VALUES (?,?,?,?,?,?)""",
                    (dt.date.today().isoformat(), pid, sid, rule_id, severity, message))
    con.commit()
    return alerts

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="finops.db")
    ap.add_argument("--provider", choices=["aws","gcp"], default=None)
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    try:
        alerts = evaluate(con, args.provider)
        for a in alerts:
            print(a)
        print(f"Inserted {len(alerts)} alert(s).")
    finally:
        con.close()

if __name__ == "__main__":
    main()

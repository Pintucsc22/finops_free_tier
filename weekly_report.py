#!/usr/bin/env python3
import argparse, sqlite3, datetime as dt, pandas as pd, matplotlib.pyplot as plt

def get_week_range(today=None):
    today = today or dt.date.today()
    start = today - dt.timedelta(days=6)
    end = today + dt.timedelta(days=1)
    return start, end

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="finops.db")
    ap.add_argument("--out", default="weekly_report.md")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    start, end = get_week_range()

    df = pd.read_sql_query("""
        SELECT usage_date, p.name AS provider, s.name AS service, cost, COALESCE(usage, 0) AS usage, COALESCE(currency,'USD') AS currency
        FROM daily_usage d
        JOIN providers p ON p.provider_id=d.provider_id
        JOIN services s ON s.service_id=d.service_id
        WHERE usage_date >= ? AND usage_date < ?
        ORDER BY usage_date, provider, service
    """, con, params=(start.isoformat(), end.isoformat()))

    alerts = pd.read_sql_query("""
        SELECT alert_date, p.name AS provider, s.name AS service, rule_id, severity, message
        FROM alerts a
        JOIN providers p ON p.provider_id=a.provider_id
        JOIN services s ON s.service_id=a.service_id
        WHERE alert_date >= ? AND alert_date < ?
        ORDER BY alert_date DESC
    """, con, params=(start.isoformat(), end.isoformat()))

    # Save CSVs
    df.to_csv("weekly_usage.csv", index=False)
    alerts.to_csv("weekly_alerts.csv", index=False)

    # Simple cost trend chart (all providers)
    cost_daily = df.groupby("usage_date")["cost"].sum().reset_index()
    plt.figure()
    plt.plot(cost_daily["usage_date"], cost_daily["cost"])
    plt.title("Total Cost – Last 7 Days")
    plt.xlabel("Date")
    plt.ylabel("Cost")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig("weekly_cost_trend.png", dpi=150)

    # Render markdown
    total_cost = df["cost"].sum() if not df.empty else 0.0
    services = df.groupby(["provider","service"])["cost"].sum().sort_values(ascending=False).head(10)
    top_lines = "\n".join([f"- {p} / {s}: {c:.2f}" for (p,s), c in services.items()])

    md = f"""# Weekly Usage Report
**Range:** {start} to {end - dt.timedelta(days=1)}  
**Total Cost:** {total_cost:.2f}

## Top Services by Cost
{top_lines or "- (no data)"}

## Alerts (last 7 days)
{"- (no alerts)" if alerts.empty else ""}
"""
    if not alerts.empty:
        for _,r in alerts.iterrows():
            md += f"- [{r['severity']}] {r['provider']} / {r['service']} — {r['rule_id']}: {r['message']} ({r['alert_date']})\n"

    md += """

## Attachments
- `weekly_usage.csv`
- `weekly_alerts.csv`
- `weekly_cost_trend.png`
"""
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"Wrote weekly report to {args.out}")

if __name__ == "__main__":
    main()

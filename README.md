# FinOps Dashboard – Free Tier Usage Tracker (AWS & GCP)

This starter kit helps you monitor cloud usage and costs to catch potential **free-tier** limit breaches **before billing starts**. It fetches daily usage/costs, stores them in **SQLite**, visualizes trends in **Grafana**, and flags "at-risk" services using simple rules.

---

## What you get
- Python scripts to **fetch & parse** AWS and/or GCP costs into SQLite
- **SQLite schema** and utilities
- **Alert logic** to flag "at-risk" services (free-tier thresholds)
- **Weekly report** generator (Markdown + CSV)
- A **Grafana dashboard JSON** you can import

> Works on Windows/Mac/Linux. Python 3.10+ recommended.

---

## Prereqs

### Common
- Python 3.10+
- `pip install -r requirements.txt`
- SQLite comes with Python (via `sqlite3` module).
- (Optional) Grafana installed locally.

### AWS
- Enable **Cost Explorer** (one-time) in the AWS console.
- Set AWS credentials (via environment, `~/.aws/credentials`, or IAM role).
- Permissions needed: `ce:GetCostAndUsage`.

### GCP
- **Recommended**: Enable **Billing Export to BigQuery** (standard export).
- Set `GOOGLE_APPLICATION_CREDENTIALS` to a service account JSON file with **BigQuery Data Viewer** on the export dataset.
- Alternatively, edit the query in `gcp_fetch.py` to match your export table: `\`PROJECT.DATASET.GCP_BILLING_EXPORT\``.

---

## Quick Start (AWS-only demo)
```bash
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Initialize DB
python init_db.py --db finops.db

# Pull yesterday + today (or set explicit dates)
python aws_fetch.py --db finops.db --start 2025-08-20 --end 2025-08-23

# Evaluate alerts
python rules.py --db finops.db --provider aws

# Generate weekly report
python weekly_report.py --db finops.db --out weekly_report.md
```

Then import **Grafana** dashboard from `grafana_dashboard.json` and point panels to a **SQLite datasource** named **FinOps SQLite** (configure plugin/datasource if necessary).

---

## Database schema (SQLite)
- `providers(provider_id INTEGER PK, name TEXT UNIQUE)`
- `services(service_id INTEGER PK, provider_id INTEGER, name TEXT, UNIQUE(provider_id, name))`
- `daily_usage(id INTEGER PK, usage_date DATE, provider_id INTEGER, service_id INTEGER, usage FLOAT, cost FLOAT, currency TEXT, UNIQUE(usage_date, provider_id, service_id))`
- `alerts(id INTEGER PK, alert_date DATE, provider_id INTEGER, service_id INTEGER, rule_id TEXT, severity TEXT, message TEXT)`

> Units are provider- and service-specific. For costs we store the billed currency (e.g., USD).

---

## Free-tier alerting model
- Rules are defined in `rules.py` for common free-tier items (Lambda, S3, EC2 hours; GCP Cloud Functions, Cloud Storage, etc.).
- We compute **month-to-date** usage by service and flag if either:
  1) **Cost > 0** (means free-tier breached or non-free item used), or
  2) **MTD usage ≥ 80% of free-tier limit** (configurable), or
  3) **Service not in rules** but **cost is rising** day-over-day.

You can extend `FREE_TIER_RULES` and the evaluators as needed.

---

## Cron / Scheduler
- Run `aws_fetch.py` and/or `gcp_fetch.py` daily (or hourly) via cron/Task Scheduler.
- After fetching, run `rules.py` to evaluate and insert alerts.
- Weekly, run `weekly_report.py` to produce a summary.

---

## Notes
- GCP usage units vary; standard Billing Export exposes `cost` and sometimes usage metrics per SKU. This starter groups by **service description** and sums **cost**; adapt the SQL for your export schema to capture usage where available.
- Grafana panels reference a datasource named **FinOps SQLite**. If your datasource has a different name, edit the dashboard JSON or rebind panels after import.

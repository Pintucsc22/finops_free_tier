#!/usr/bin/env python3
import sqlite3, argparse, datetime as dt, os

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS providers (
  provider_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS services (
  service_id INTEGER PRIMARY KEY AUTOINCREMENT,
  provider_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  UNIQUE(provider_id, name),
  FOREIGN KEY(provider_id) REFERENCES providers(provider_id)
);
CREATE TABLE IF NOT EXISTS daily_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  usage_date DATE NOT NULL,
  provider_id INTEGER NOT NULL,
  service_id INTEGER NOT NULL,
  usage REAL,
  cost REAL,
  currency TEXT,
  UNIQUE(usage_date, provider_id, service_id),
  FOREIGN KEY(provider_id) REFERENCES providers(provider_id),
  FOREIGN KEY(service_id) REFERENCES services(service_id)
);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  alert_date DATE NOT NULL,
  provider_id INTEGER NOT NULL,
  service_id INTEGER NOT NULL,
  rule_id TEXT NOT NULL,
  severity TEXT NOT NULL,
  message TEXT NOT NULL,
  FOREIGN KEY(provider_id) REFERENCES providers(provider_id),
  FOREIGN KEY(service_id) REFERENCES services(service_id)
);
"""

def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default="finops.db")
  args = ap.parse_args()

  os.makedirs(os.path.dirname(args.db) or ".", exist_ok=True)
  con = sqlite3.connect(args.db)
  try:
    con.executescript(SCHEMA)
    con.commit()
    print(f"Initialized DB at {args.db}")
  finally:
    con.close()

if __name__ == "__main__":
  main()

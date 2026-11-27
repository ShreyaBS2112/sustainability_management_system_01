"""One-time, repeatable import of the 50,000-row reference dataset into SQLite."""
from pathlib import Path
import sqlite3
import pandas as pd

BASE = Path(__file__).resolve().parent
DB = BASE / "smartwaste.db"
SOURCE = BASE / "data" / "SmartWasteCarbon_50000_dataset.xlsx"

if not SOURCE.exists():
    raise FileNotFoundError(f"Dataset file not found: {SOURCE}")

df = pd.read_excel(SOURCE)
required = ["record_date", "day_of_week", "month", "waste_type", "location", "quantity_kg", "recycled_kg", "recycling_rate_percent", "emission_factor", "carbon_emission_kg", "is_anomaly"]
missing = [column for column in required if column not in df.columns]
if missing:
    raise ValueError(f"Dataset is missing columns: {missing}")

df["record_date"] = pd.to_datetime(df["record_date"], errors="coerce").dt.strftime("%Y-%m-%d")
for column in ["month", "quantity_kg", "recycled_kg", "recycling_rate_percent", "emission_factor", "carbon_emission_kg", "is_anomaly"]:
    df[column] = pd.to_numeric(df[column], errors="coerce")
df = df.dropna(subset=required).copy()

db = sqlite3.connect(DB)
db.execute("""CREATE TABLE IF NOT EXISTS training_dataset (
    source_row INTEGER PRIMARY KEY,
    record_date TEXT NOT NULL,
    day_of_week TEXT,
    month INTEGER,
    waste_type TEXT NOT NULL,
    location TEXT NOT NULL,
    quantity_kg REAL NOT NULL,
    recycled_kg REAL NOT NULL,
    recycling_rate_percent REAL,
    emission_factor REAL NOT NULL,
    carbon_emission_kg REAL NOT NULL,
    is_anomaly INTEGER NOT NULL,
    source_file TEXT NOT NULL
)""")
rows = []
for idx, row in df.iterrows():
    rows.append((int(idx) + 1, row.record_date, str(row.day_of_week), int(row.month), str(row.waste_type), str(row.location), float(row.quantity_kg), float(row.recycled_kg), float(row.recycling_rate_percent), float(row.emission_factor), float(row.carbon_emission_kg), int(row.is_anomaly), SOURCE.name))
db.executemany("""INSERT OR REPLACE INTO training_dataset
(source_row,record_date,day_of_week,month,waste_type,location,quantity_kg,recycled_kg,recycling_rate_percent,emission_factor,carbon_emission_kg,is_anomaly,source_file)
VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
db.commit()
count = db.execute("SELECT COUNT(*) FROM training_dataset").fetchone()[0]
db.close()
print(f"Imported {len(rows):,} dataset rows. Database now contains {count:,} reference records.")
print("This table is separate from live waste_records and is not included in campus totals.")

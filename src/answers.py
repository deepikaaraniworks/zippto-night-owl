"""Run the 12 questions. Usage: python answers.py <raw_dir> <out_dir>"""
import sys, json, re, sqlite3
from pathlib import Path
import pandas as pd

raw, out = Path(sys.argv[1]), Path(sys.argv[2])
cost = json.loads((raw / "cost_sheet.json").read_text())
db = sqlite3.connect(":memory:")

def load(name, frame):
    frame.to_sql(name, db, index=False)

load("raw_orders", pd.read_csv(raw / "orders.csv", usecols=["order_id", "status", "created_at"]))
load("orders", pd.read_csv(out / "orders_clean.csv"))
load("stores", pd.read_csv(raw / "stores.csv"))
load("assignment", pd.read_csv(raw / "experiment_assignment.csv"))
load("rider_cost", pd.read_csv(raw / "cost_rider_by_hour.csv"))
load("costs", pd.DataFrame([{"margin_rate": cost["gross_margin_on_goods"],
                             "packaging": cost["packaging_cost_per_order"],
                             "night_store_cost": cost["night_store_cost_per_store_per_night_inr"]}]))
db.execute("""CREATE VIEW post AS
  SELECT *, CAST(strftime('%H', created_at_ist) AS INT) AS hour,
         CASE WHEN CAST(strftime('%H', created_at_ist) AS INT) < 4 THEN 'night' ELSE 'day' END AS period
  FROM orders WHERE created_at_ist >= '2026-09-28'""")

text = Path(__file__).with_name("queries.sql").read_text()
rows = []
for block in re.split(r"\n(?=-- Q\d+ )", text)[1:]:
    title, query = block.split("\n", 1)
    result = pd.read_sql(query.strip().rstrip(";"), db)
    print(title[3:]); print(result.to_string(index=False)); print()
    number, question = title[3:].split(" ", 1)
    answer = "; ".join(", ".join(f"{k}={v}" for k, v in r.items()) for r in result.to_dict("records"))
    rows.append(dict(number=number, question=question, answer=answer, query=query.strip()))
pd.DataFrame(rows).to_csv(out / "answers.csv", index=False)

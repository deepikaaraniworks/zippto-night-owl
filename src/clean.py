"""Clean raw Zippto orders. Usage: python clean.py <raw_dir> <out_dir>"""
import sys, os
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
o = pd.read_csv(f"{raw}/orders.csv", dtype={"order_id": str, "promo_code": str})
log = []

def step(name, affected, before, after, fix):
    log.append(dict(issue=name, rows_affected=affected, rows_before=before, rows_after=after, fix=fix))

# 1. Timestamps: legacy_pos rows end in 'Z' (UTC), app rows are already IST
utc = o.created_at.str.endswith("Z")
ts = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z"), format="%Y-%m-%d %H:%M:%S")
o["created_at_ist"] = ts + pd.to_timedelta(utc.astype(int) * 330, unit="min")
step("UTC timestamps mixed with IST", int(utc.sum()), len(o), len(o), "Added 5h30m to UTC rows")

# 2. City spellings
cities = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
          "mumbai": "Mumbai", "bombay": "Mumbai", "gurugram": "Gurugram", "gurgaon": "Gurugram",
          "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
fixed = o.city.str.strip().str.lower().map(cities)
assert fixed.notna().all(), "unmapped city"
step("City spelling variants", int((fixed != o.city).sum()), len(o), len(o), "Mapped to 4 standard names")
o["city"] = fixed

# 3. Duplicates: same order_id and status (the two systems can both record one order)
n = len(o); o = o.sort_values(["order_id", "status", "source_system"], kind="stable")
o = o.drop_duplicates(["order_id", "status"])
step("Duplicate order rows", n - len(o), n, len(o), "Kept one row per order_id + status (app row first)")

# 4. Test orders
n = len(o); o = o[~o.is_test]
step("Test orders (customer C_TEST_QA)", n - len(o), n, len(o), "Removed")

# 5. Refunds: separate negative rows, id = original id + '-R'
ref = o[o.status == "REFUNDED"].copy()
ref["order_id"] = ref.order_id.str.removesuffix("-R")
amount = -ref.groupby("order_id").gmv.sum()
n = len(o); d = o[o.status == "DELIVERED"].copy()
d["refund_gmv"] = d.order_id.map(amount).fillna(0)
step("Refunds stored as negative rows", len(ref), n, n - len(ref), "Attached to the original order as refund_gmv")
n -= len(ref)
step("Cancelled orders (not delivered)", n - len(d), n, len(d), "Excluded")

d.to_csv(f"{out}/orders_clean.csv", index=False)
pd.DataFrame(log).to_csv(f"{out}/data_quality_log.csv", index=False)
print(pd.DataFrame(log).to_string(index=False))

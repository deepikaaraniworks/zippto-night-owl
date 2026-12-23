"""Make the small data file the dashboard reads. Usage: python build_dashboard_data.py <raw_dir> <out_dir>"""
import sys, json
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
cost = json.load(open(f"{raw}/cost_sheet.json"))
rider = pd.read_csv(f"{raw}/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
a = pd.read_csv(f"{raw}/experiment_assignment.csv").set_index("customer_id").experiment_group
stores = pd.read_csv(f"{raw}/stores.csv")
d = pd.read_csv(f"{out}/orders_clean.csv", parse_dates=["created_at_ist"])

start = d.created_at_ist.min().normalize()  # Monday 3 Aug 2026
d["week"] = (d.created_at_ist - start).dt.days // 7 + 1
d["hour"] = d.created_at_ist.dt.hour
night = (d.created_at_ist >= "2026-09-28") & (d.hour < 4)

# Store cost per night order: each night store's weekly cost, shared over that week's night orders
size = d[night].groupby(["store_id", "week"]).size()
expected = int(stores.night_enabled.sum()) * 8
assert len(size) == expected, "a store-week has no night orders: its cost would be lost"
d["store_cost"] = 0.0
d.loc[night, "store_cost"] = (7 * cost["night_store_cost_per_store_per_night_inr"]
                              / d[night].groupby(["store_id", "week"]).order_id.transform("size"))
d["margin"] = (cost["gross_margin_on_goods"] * (d.gmv - d.discount) + d.delivery_fee
               - d.hour.map(rider) - cost["packaging_cost_per_order"] - d.store_cost)
d["on_time"] = (d.delivered_minutes <= d.promised_minutes).astype(int)
d["customer"] = d.customer_id.str[1:].astype(int)
d["group"] = d.customer_id.map(a)
cols = ["week", "hour", "city", "store_id", "group", "customer", "gmv", "discount",
        "delivery_fee", "refund_gmv", "on_time", "margin"]
d[cols].round(4).to_csv(f"{out}/dashboard_data.csv.gz", index=False)

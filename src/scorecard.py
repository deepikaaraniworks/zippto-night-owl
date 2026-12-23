"""Keep / Fix / Close for each night store. Usage: python scorecard.py <raw_dir> <out_dir>"""
import sys, json
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
cost = json.load(open(f"{raw}/cost_sheet.json"))
rider = pd.read_csv(f"{raw}/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
stores = pd.read_csv(f"{raw}/stores.csv")
a = pd.read_csv(f"{raw}/experiment_assignment.csv").set_index("customer_id").experiment_group
d = pd.read_csv(f"{out}/orders_clean.csv", parse_dates=["created_at_ist"])
launch = pd.Timestamp("2026-09-28")
nights = (d.created_at_ist.max().normalize() - launch).days + 1
d = d[(d.created_at_ist >= launch) & (d.created_at_ist.dt.hour < 4)].copy()
d["margin"] = (cost["gross_margin_on_goods"] * (d.gmv - d.discount) + d.delivery_fee
               - d.created_at_ist.dt.hour.map(rider) - cost["packaging_cost_per_order"])
d["group"] = d.customer_id.map(a)
NIGHT_COST = cost["night_store_cost_per_store_per_night_inr"]

# Demand if everyone paid the fee: night orders per user in control vs what actually happened
users = a.value_counts()
demand = (d.group.eq("control").sum() / users["control"] * len(a)) / len(d)
print("demand factor with fee restored:", round(demand, 4))

s = stores[stores.night_enabled].set_index("store_id")[["city"]].copy()
g = d.groupby("store_id")
s["orders_per_night"] = g.size() / nights
s["margin_per_order_before_store"] = g.margin.mean()
s["margin_per_night_now"] = s.orders_per_night * s.margin_per_order_before_store - NIGHT_COST
s["breakeven_orders_now"] = NIGHT_COST / s.margin_per_order_before_store
s["margin_per_order_with_fee"] = d[d.group == "control"].groupby("store_id").margin.mean()
s["orders_per_night_with_fee"] = s.orders_per_night * demand
s["margin_per_night_with_fee"] = s.orders_per_night_with_fee * s.margin_per_order_with_fee - NIGHT_COST
s["breakeven_orders_with_fee"] = NIGHT_COST / s.margin_per_order_with_fee
s["verdict"] = "Close"
s.loc[s.margin_per_night_with_fee >= -100, "verdict"] = "Borderline"
s.loc[s.margin_per_night_with_fee >= 0, "verdict"] = "Fix (restore fee)"
s.loc[s.margin_per_night_now >= 0, "verdict"] = "Keep"
s = s.sort_values("margin_per_night_with_fee", ascending=False).round(2)
print(s.to_string())
print(s.verdict.value_counts())
for label, col in [("now", "margin_per_night_now"), ("fee restored, all stores", "margin_per_night_with_fee")]:
    print(label, "56-night total", round(s[col].sum() * nights))
print("fee restored, Close stores shut (no orders move elsewhere)",
      round(s.loc[s.verdict != "Close", "margin_per_night_with_fee"].sum() * nights))
s.to_csv(f"{out}/store_scorecard.csv")

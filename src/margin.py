"""Contribution margin since launch. Usage: python margin.py <raw_dir> <out_dir>"""
import sys, json
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
cost = json.load(open(f"{raw}/cost_sheet.json"))
rider = pd.read_csv(f"{raw}/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
stores = pd.read_csv(f"{raw}/stores.csv")
d = pd.read_csv(f"{out}/orders_clean.csv", parse_dates=["created_at_ist"])

launch = pd.Timestamp("2026-09-28")
d = d[d.created_at_ist >= launch].copy()
hour = d.created_at_ist.dt.hour
d["period"] = (hour < 4).map({True: "night", False: "day"})
d["hour_band"] = pd.cut(hour, [-1, 3, 7, 11, 15, 19, 23],
                        labels=["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"])
d["net_revenue"] = cost["gross_margin_on_goods"] * (d.gmv - d.discount) + d.delivery_fee
d["rider_cost"] = hour.map(rider)
d["packaging"] = cost["packaging_cost_per_order"]

# Night store cost: every night-enabled store, every night since launch, orders or not
nights = (d.created_at_ist.max().normalize() - launch).days + 1
n_stores = stores[stores.night_enabled].groupby("city").size()
store_cost = n_stores * nights * cost["night_store_cost_per_store_per_night_inr"]
print("nights", nights, "night stores", n_stores.sum(), "total night store cost", store_cost.sum())

def table(keys):
    g = d.groupby(keys, observed=True)
    t = g[["gmv", "discount", "net_revenue", "rider_cost", "packaging", "refund_gmv"]].sum()
    t.insert(0, "orders", g.size())
    return t

def finish(t, store):
    t["store_cost"] = store
    t["margin"] = t.net_revenue - t.rider_cost - t.packaging - t.store_cost
    per = t.drop(columns="orders").div(t.orders, axis=0)
    per.insert(0, "orders", t.orders)
    per["total_margin"] = t.margin
    # sensitivity: also give up the 22% margin on refunded goods
    per["margin_after_refunds"] = per.margin - cost["gross_margin_on_goods"] * per.refund_gmv
    return per.round(2)

p = table("period")
period = finish(p, pd.Series({"night": store_cost.sum(), "day": 0}))
c = table(["city", "period"])
city = finish(c, pd.Series({k: (store_cost[k[0]] if k[1] == "night" else 0) for k in c.index}))
b = table(["city", "hour_band"])
band = finish(b, pd.Series({k: (store_cost[k[0]] if k[1] == "00-04" else 0) for k in b.index}))
for name, t in [("period", period), ("city", city), ("hour_band", band)]:
    t.to_csv(f"{out}/margin_by_{name}.csv")
    print(t.to_string())
night = period.loc["night"]
before_store = night.margin + night.store_cost
print("night margin before store cost", round(before_store, 2))
print("orders per store-night now", night.orders / (n_stores.sum() * nights),
      "break-even", cost["night_store_cost_per_store_per_night_inr"] / before_store)

"""Free delivery vs control. Usage: python experiment.py <raw_dir> <out_dir>"""
import sys, json
import numpy as np, pandas as pd
from scipy import stats

raw, out = sys.argv[1], sys.argv[2]
cost = json.load(open(f"{raw}/cost_sheet.json"))
rider = pd.read_csv(f"{raw}/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
a = pd.read_csv(f"{raw}/experiment_assignment.csv").set_index("customer_id")
cust = pd.read_csv(f"{raw}/customers.csv", parse_dates=["signup_date"]).set_index("customer_id")
d = pd.read_csv(f"{out}/orders_clean.csv", parse_dates=["created_at_ist"])
launch = pd.Timestamp("2026-09-28")
d["night"] = d.created_at_ist.dt.hour < 4
d["margin"] = (cost["gross_margin_on_goods"] * (d.gmv - d.discount) + d.delivery_fee
               - d.created_at_ist.dt.hour.map(rider) - cost["packaging_cost_per_order"])  # before store cost
pre, post = d[d.created_at_ist < launch], d[d.created_at_ist >= launch]

u = a[["experiment_group"]].join(cust)
def add(name, s): u[name] = s.reindex(u.index).fillna(0)
night = post[post.night].groupby("customer_id")
add("night_orders", night.size()); add("night_gmv", night.gmv.sum()); add("night_margin", night.margin.sum())
add("night_fee", night.delivery_fee.sum())
add("day_orders", post[~post.night].groupby("customer_id").size())
add("all_margin", post.groupby("customer_id").margin.sum())
add("pre_orders", pre.groupby("customer_id").size()); add("pre_gmv", pre.groupby("customer_id").gmv.sum())
u["converted"] = (u.night_orders > 0).astype(float)
u["total_orders"] = u.night_orders + u.day_orders
free, ctrl = u[u.experiment_group == "free_delivery"], u[u.experiment_group == "control"]

# 1. Randomisation checks (all measured before launch)
checks = [("group split 50/50", len(free), len(ctrl), stats.binomtest(len(free), len(u), 0.5).pvalue)]
checks.append(("city mix", np.nan, np.nan, stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group)).pvalue))
u["tenure_days"] = (launch - u.signup_date).dt.days
free, ctrl = u[u.experiment_group == "free_delivery"], u[u.experiment_group == "control"]
for m in ["tenure_days", "pre_orders", "pre_gmv"]:
    checks.append((m, free[m].mean(), ctrl[m].mean(), stats.ttest_ind(free[m], ctrl[m], equal_var=False).pvalue))
checks = pd.DataFrame(checks, columns=["check", "free", "control", "p_value"])
print(checks.round(4).to_string(index=False))

# 2. Effects, with 95% bootstrap intervals that resample users
rng = np.random.default_rng(42); B = 2000
cols = ["converted", "night_orders", "night_gmv", "night_margin", "night_fee", "day_orders", "total_orders", "all_margin"]
def boot(x):
    arr = x[cols].to_numpy()
    return np.array([arr[rng.integers(0, len(arr), len(arr))].mean(0) for _ in range(B)])
bf, bc = boot(free), boot(ctrl)
i = {c: k for k, c in enumerate(cols)}
metrics = {
    "night conversion (share of users)": lambda m: m[..., i["converted"]],
    "night orders per user": lambda m: m[..., i["night_orders"]],
    "night orders per night customer": lambda m: m[..., i["night_orders"]] / m[..., i["converted"]],
    "night AOV": lambda m: m[..., i["night_gmv"]] / m[..., i["night_orders"]],
    "delivery fee per night order": lambda m: m[..., i["night_fee"]] / m[..., i["night_orders"]],
    "margin per night order (before store cost)": lambda m: m[..., i["night_margin"]] / m[..., i["night_orders"]],
    "night margin per user (before store cost)": lambda m: m[..., i["night_margin"]],
    "day orders per user": lambda m: m[..., i["day_orders"]],
    "all orders per user": lambda m: m[..., i["total_orders"]],
    "all-day margin per user (before store cost)": lambda m: m[..., i["all_margin"]],
}
rows = []
for name, f in metrics.items():
    fv, cv = f(free[cols].mean().to_numpy()), f(ctrl[cols].mean().to_numpy())
    fb, cb = f(bf), f(bc); diff = fb - cb
    lo, hi = np.percentile(diff, [2.5, 97.5]); llo, lhi = np.percentile((fb / cb - 1) * 100, [2.5, 97.5])
    p = 2 * stats.norm.sf(abs(fv - cv) / diff.std())
    rows.append((name, fv, cv, fv - cv, lo, hi, (fv / cv - 1) * 100, llo, lhi, p))
eff = pd.DataFrame(rows, columns=["metric", "free", "control", "diff", "diff_low", "diff_high", "lift_pct", "lift_low", "lift_high", "p_value"])
print(eff.round(4).to_string(index=False))

# 3. Novelty check: lift in night orders per user, week by week
p = post[post.night & post.customer_id.isin(u.index)].copy()
p["week"] = (p.created_at_ist - launch).dt.days // 7 + 1
n = p.groupby(["week", "customer_id"]).size()
weekly = []
for w in range(1, 9):
    s = n.loc[w].reindex(u.index).fillna(0)
    f, c = s[u.experiment_group == "free_delivery"], s[u.experiment_group == "control"]
    diff = f.mean() - c.mean(); se = np.sqrt(f.var() / len(f) + c.var() / len(c))
    weekly.append((w, f.mean(), c.mean(), diff / c.mean() * 100,
                   (diff - 1.96 * se) / c.mean() * 100, (diff + 1.96 * se) / c.mean() * 100))
weekly = pd.DataFrame(weekly, columns=["week", "free", "control", "lift_pct", "lift_low", "lift_high"])
print(weekly.round(4).to_string(index=False))
checks.to_csv(f"{out}/experiment_checks.csv", index=False)
eff.to_csv(f"{out}/experiment_effects.csv", index=False)
weekly.to_csv(f"{out}/experiment_weekly.csv", index=False)

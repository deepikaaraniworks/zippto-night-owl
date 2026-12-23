"""Zippto Night Decision Desk. Run: streamlit run src/app.py"""
from pathlib import Path
import pandas as pd
import streamlit as st

OUT = Path(__file__).resolve().parents[1] / "outputs"
BANDS = ["00-04", "04-08", "08-12", "12-16", "16-20", "20-24"]
USERS = {"free_delivery": 21098, "control": 20902}

st.set_page_config(page_title="Zippto Night Decision Desk", layout="wide")


@st.cache_data
def load():
    d = pd.read_csv(OUT / "dashboard_data.csv.gz")
    d["hour_band"] = d.hour.map(lambda h: BANDS[h // 4])
    return d


def kpis(x):
    if x.empty:
        return dict(orders=0, gmv=0, aov=0, margin=0, repeat=0, on_time=0)
    per_customer = x.groupby("customer").size()
    return dict(orders=len(x), gmv=x.gmv.sum(), aov=x.gmv.mean(), margin=x.margin.mean(),
                repeat=100 * (per_customer >= 2).mean(), on_time=100 * x.on_time.mean())


def breakdown(x, by):
    g = x.groupby(by)
    t = pd.DataFrame({"orders": g.size(), "gmv": g.gmv.sum(), "aov": g.gmv.mean(),
                      "margin_per_order": g.margin.mean(), "on_time_pct": 100 * g.on_time.mean()})
    n = x.groupby([by, "customer"]).size()
    t["repeat_pct"] = 100 * (n >= 2).groupby(level=0).mean()
    return t.round(2)


data = load()
st.title("Zippto Night Decision Desk")
st.caption("Cleaned, delivered orders. Night = 00:00-04:00 IST. Night delivery launched in week 9.")

st.sidebar.header("Filters (Overview tab)")
cities = st.sidebar.multiselect("City", sorted(data.city.unique()), sorted(data.city.unique()))
bands = st.sidebar.multiselect("Hour band", BANDS, BANDS)
weeks = st.sidebar.slider("Week", 1, 16, (9, 16))
groups = st.sidebar.multiselect("Experiment group", list(USERS), list(USERS))
view = data[data.city.isin(cities) & data.hour_band.isin(bands) & data.group.isin(groups)
            & data.week.between(*weeks)]

overview, scorecard, simulator, habit = st.tabs(["Overview", "Store scorecard", "What-if", "Habit check"])

with overview:
    k = kpis(view)
    c = st.columns(6)
    c[0].metric("Orders", f"{k['orders']:,}")
    c[1].metric("GMV", f"Rs {k['gmv'] / 1e7:.2f} cr")
    c[2].metric("AOV", f"Rs {k['aov']:.0f}")
    c[3].metric("Margin per order", f"Rs {k['margin']:.2f}")
    c[4].metric("Repeat rate", f"{k['repeat']:.1f}%")
    c[5].metric("On time", f"{k['on_time']:.1f}%")
    if view.empty:
        st.info("No orders match these filters.")
    else:
        st.subheader("Margin per order by hour band")
        st.bar_chart(view.groupby("hour_band").margin.mean())
        st.subheader("Drill down: city, then store, then week")
        st.dataframe(breakdown(view, "city"))
        city = st.selectbox("City to open", sorted(view.city.unique()))
        in_city = view[view.city == city]
        st.dataframe(breakdown(in_city, "store_id"))
        store = st.selectbox("Store to open", sorted(in_city.store_id.unique()))
        st.dataframe(breakdown(in_city[in_city.store_id == store], "week"))

with scorecard:
    st.write("Keep: profitable now. Fix: profitable if the fee returns. "
             "Borderline: within Rs 100 a night of break-even. Close: loses more than that.")
    st.dataframe(pd.read_csv(OUT / "store_scorecard.csv").set_index("store_id"))

with simulator:
    night = data[(data.week >= 9) & (data.hour < 4)]
    card = pd.read_csv(OUT / "store_scorecard.csv")
    fee = st.radio("Delivery fee", ["As tested (half free)", "Rs 25 for everyone", "Free for everyone"])
    opened = st.multiselect("Night stores open", sorted(card.store_id),
                            sorted(card[card.verdict != "Close"].store_id))
    a, b, c_, d_ = st.columns(4)
    store_cost = a.number_input("Store cost per night (Rs)", 0, 10000, 2300, 100)
    rider = b.number_input("Night rider cost per order (Rs)", 0, 200, 58, 1)
    pack = c_.number_input("Packaging per order (Rs)", 0, 50, 7, 1)
    rate = d_.number_input("Gross margin on goods (%)", 0, 60, 22, 1) / 100

    # Fee scenarios use the matching experiment group, scaled to all users
    group = {"Rs 25 for everyone": "control", "Free for everyone": "free_delivery"}.get(fee)
    base = night if group is None else night[night.group == group]
    demand = 1.0 if group is None else len(base) / USERS[group] * sum(USERS.values()) / len(night)
    picked = base[base.store_id.isin(opened)]
    per_order = rate * (picked.gmv - picked.discount) + picked.delivery_fee - rider - pack
    by_store = per_order.groupby(picked.store_id).mean()
    volume = night[night.store_id.isin(opened)].groupby("store_id").size() * demand
    total = (by_store * volume).sum() - store_cost * 56 * len(opened)
    orders = volume.sum()
    x, y, z = st.columns(3)
    x.metric("Night profit or loss, 56 nights", f"Rs {total:,.0f}")
    y.metric("Per night order", f"Rs {total / orders:.2f}" if orders else "-")
    z.metric("Night orders", f"{orders:,.0f}")
    st.caption("A what-if calculation, not a forecast. Only Rs 0 and Rs 25 fees were tested. "
               "Orders from closed stores are assumed lost.")

with habit:
    weekly = pd.read_csv(OUT / "experiment_weekly.csv").set_index("week")
    st.subheader("Free delivery lift in night orders, by week (%)")
    st.line_chart(weekly[["lift_pct", "lift_low", "lift_high"]])
    st.subheader("Effect per assigned user, with 95% intervals")
    st.dataframe(pd.read_csv(OUT / "experiment_effects.csv").set_index("metric").round(3))

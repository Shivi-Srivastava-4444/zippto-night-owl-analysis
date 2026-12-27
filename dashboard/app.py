"""Zipto Night Owl dashboard.  Run:  streamlit run dashboard/app.py"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Zipto Night Owl", page_icon="🦉", layout="wide")

INK, PURPLE, VIOLET, LILAC = "#2B1640", "#4B1D7A", "#8350B8", "#C9AEE3"
GREEN, RED, GREY = "#3F7D62", "#A8475A", "#9A93A3"
LAUNCH = pd.Timestamp("2026-09-28")
DAYS = {"Day": VIOLET, "Night": INK}
OUTCOMES = {"Delivered": PURPLE, "Refunded": "#C98A99", "Cancelled": GREY}

st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Manrope:wght@400;600;800&display=swap');
.stApp{{background:#F8F5FC;color:{INK};font-family:Manrope,sans-serif}}
.block-container{{padding-top:2.5rem;max-width:1450px}}
h1,h2,h3,p,label{{color:{INK}!important}} h1,h2{{font-family:Fraunces,serif!important}}
h2{{font-size:1.45rem!important;border-top:1px solid {LILAC};padding-top:1.2rem!important}}
.hero{{background:{INK};border-radius:18px 18px 18px 4px;padding:20px 28px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px}}
.hero h1,.hero p{{color:#F4ECFF!important;margin:0;padding:0}}
.kpi{{background:#EFE7F8;border:1px solid #DECDF0;border-radius:12px;padding:12px 14px;margin-bottom:10px;box-shadow:0 3px 10px #4B1D7A12}}
.kpi small{{display:block;font-weight:600}} .kpi b{{font:600 1.55rem Fraunces,serif;color:{PURPLE}}} .kpi span{{display:block;font-size:.72rem;color:#6D6079}}
[data-testid="stPlotlyChart"]{{background:#fff;border:1px solid #E6DAF3;border-radius:14px;overflow:hidden}}
span[data-baseweb="tag"]{{background:{PURPLE}!important}} span[data-baseweb="tag"] span{{color:#fff!important}}
</style>""", unsafe_allow_html=True)


def find(name):
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent, here.parent / "data" / "raw", here / "data" / "raw", Path.cwd()):
        if (folder / name).exists():
            return folder / name
    st.error(f"Missing {name}. Put it in data/raw/ (next to the dashboard folder).")
    st.stop()


@st.cache_data(show_spinner="Cleaning orders…")
def load():
    o = pd.read_csv(find("orders.csv"))
    stores = pd.read_csv(find("stores.csv"))
    assign = pd.read_csv(find("experiment_assignment.csv"))
    rider = pd.read_csv(find("cost_rider_by_hour.csv")).set_index("hour").rider_cost_per_order
    cost = json.loads(find("cost_sheet.json").read_text())
    raw_rows, utc_rows = len(o), int(o.created_at.str.endswith("Z").sum())
    o = o[~o.is_test]
    utc = o.created_at.str.endswith("Z")
    stamp = pd.to_datetime(o.created_at.str.rstrip("Z").str.replace("T", " "))
    o = o.assign(ist=stamp + pd.to_timedelta(np.where(utc, 330, 0), unit="min"))
    before = len(o)
    o = o.sort_values("source_system").drop_duplicates("order_id")
    audit = {"Raw rows": raw_rows, "Test rows removed": raw_rows - before,
             "Duplicate rows removed": before - len(o), "UTC-stamped raw rows": utc_rows}
    refunds = o[o.status == "REFUNDED"]
    refunds = refunds.groupby(refunds.order_id.str.removesuffix("-R")).gmv.sum().abs()
    o = o[o.status != "REFUNDED"].copy()
    o["refund"] = o.order_id.map(refunds).fillna(0)
    o["city"] = o.store_id.map(stores.set_index("store_id").city)
    o["outcome"] = np.select([o.status == "CANCELLED", o.refund > 0], ["Cancelled", "Refunded"], "Delivered")
    o["delivered"] = o.status == "DELIVERED"
    o["daypart"] = np.where(o.ist.dt.hour < 4, "Night", "Day")
    o["date"] = o.ist.dt.normalize()
    o["sales"] = np.where(o.delivered, o.gmv, 0)
    o["revenue"] = np.where(o.delivered, cost["gross_margin_on_goods"] * (o.gmv - o.discount) + o.delivery_fee, 0) - cost["gross_margin_on_goods"] * o.refund
    o["rider"] = np.where(o.delivered, o.ist.dt.hour.map(rider), 0)
    o["packaging"] = np.where(o.delivered, cost["packaging_cost_per_order"], 0)
    o["timed"] = o.delivered & o.delivered_minutes.notna()
    o["on_time"] = o.timed & (o.delivered_minutes <= o.promised_minutes)
    return o, stores, assign, cost, audit


@st.cache_data
def experiment():
    o, _, assign, _, _ = load()
    n = o[o.delivered & (o.daypart == "Night") & (o.date >= LAUNCH)]
    weeks = int((o.date.max() - LAUNCH).days + 1) // 7
    week = (n.date - LAUNCH).dt.days // 7 + 1
    panel = pd.crosstab(n.customer_id, week).reindex(index=assign.customer_id, columns=range(1, weeks + 1), fill_value=0)
    group = assign.experiment_group.to_numpy()

    def compare(values):
        t, c = values[group == "free_delivery"], values[group == "control"]
        diff = t.mean() - c.mean()
        se = math.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c))
        return dict(treatment=t.mean(), control=c.mean(), diff=diff, low=diff - 1.96 * se, high=diff + 1.96 * se,
                    p=math.erfc(abs(diff / se) / math.sqrt(2)), nt=len(t), nc=len(c))

    weekly = pd.DataFrame([dict(week=w, **compare(panel[w].to_numpy())) for w in panel.columns])
    x = panel.columns.to_numpy(float) - panel.columns.to_numpy(float).mean()
    slope = compare(panel.to_numpy() @ x / (x @ x))  # per-customer weekly slope = group x week test
    return compare(panel.sum(axis=1).to_numpy()), weekly, slope


def money(v):
    sign, a = ("−" if v < 0 else ""), abs(v)
    if a >= 1e7: return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5: return f"{sign}₹{a / 1e5:.2f} L"
    return f"{sign}₹{a:,.0f}"


def div(a, b):
    return a / b if b else float("nan")


def cards(items):
    for col, (label, value, note) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="kpi"><small>{label}</small><b>{value}</b><span>{note}</span></div>', unsafe_allow_html=True)


def show(fig, title, where=st, height=330):
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK)), height=height, template="plotly_white",
                      font=dict(family="Manrope", color=INK), margin=dict(l=12, r=16, t=70, b=12),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", title_text=""))
    where.plotly_chart(fig, theme=None, config={"displaylogo": False})


def hbar(series, title, where, fmt=",.0f", color=PURPLE):
    series = series.sort_values()
    fig = go.Figure(go.Bar(x=series.values, y=series.index, orientation="h", marker_color=color,
                           texttemplate="%{x:" + fmt + "}", textposition="auto"))
    fig.update_xaxes(tickformat=fmt)
    show(fig, title, where, 300)


o, stores, assign, cost, audit = load()
first, last = o.date.min().date(), o.date.max().date()

st.markdown(f"""<div class="hero"><div><h1>🌙 Zipto Night Owl</h1>
<p>Night delivery performance, customer behavior and unit economics</p></div>
<div><p><b>Data:</b> {first:%d %b} to {last:%d %b %Y}</p><p><b>Night launch:</b> 28 Sep 2026 · 00:00–04:00 IST</p></div></div>""",
            unsafe_allow_html=True)


def reset():
    for k in ("city", "status", "daypart", "source", "dates"):
        st.session_state.pop(k, None)


f = st.columns([1.4, 1.4, 1, 1.1, 1.4, .6])
cities = f[0].multiselect("City", sorted(o.city.unique()), key="city", placeholder="All cities")
statuses = f[1].multiselect("Order status", list(OUTCOMES), key="status", placeholder="All statuses")
parts = f[2].multiselect("Daypart", list(DAYS), key="daypart", placeholder="Day and night")
sources = f[3].multiselect("Source system", sorted(o.source_system.unique()), key="source", placeholder="All sources")
dates = f[4].date_input("Date range", (first, last), first, last, key="dates")
f[5].button("Reset", on_click=reset)
if len(dates) != 2:
    st.info("Choose an end date to continue.")
    st.stop()
start, end = map(pd.Timestamp, dates)

base = o[o.city.isin(cities or o.city.unique()) & o.date.between(start, end)]  # city + date only
d = base
if statuses: d = d[d.outcome.isin(statuses)]
if parts: d = d[d.daypart.isin(parts)]
if sources: d = d[d.source_system.isin(sources)]
if d.empty:
    st.warning("No orders match these filters. Press Reset.")
    st.stop()

# Night economics: city and date filters only, so costs and revenue stay matched
night = base[(base.daypart == "Night") & (base.date >= LAUNCH)]
day = base[(base.daypart == "Day") & (base.date >= LAUNCH)]
n_nights = max((end - max(start, LAUNCH)).days + 1, 0)
enabled = stores[stores.night_enabled & stores.city.isin(cities or stores.city.unique())]
store_nights = len(enabled) * n_nights
store_cost = store_nights * cost["night_store_cost_per_store_per_night_inr"]
revenue, rider, packaging = night.revenue.sum(), night.rider.sum(), night.packaging.sum()
margin = revenue - rider - packaging - store_cost
n_orders = int(night.delivered.sum())
day_margin = div(day.revenue.sum() - day.rider.sum() - day.packaging.sum(), day.delivered.sum())

cards([("Total orders", f"{len(d):,}", "unique, all outcomes"),
       ("Delivered orders", f"{int(d.delivered.sum()):,}", "includes later refunds"),
       ("Delivered GMV", money(d.sales.sum()), "before refunds"),
       ("Unique customers", f"{d.customer_id.nunique():,}", "any outcome"),
       ("Refunded amount", money(d.refund.sum()), f"{div(d.refund.sum(), d.sales.sum()):.2%} of GMV"),
       ("Night contribution", money(margin) if n_nights else "n/a", "since launch · city and date filters")])

st.header("City performance")
g = d.groupby("city")
a, b = st.columns(2)
hbar(g.delivered.sum(), "Delivered orders by city", a)
x = d.groupby(["city", "daypart"], as_index=False).sales.sum()
show(px.bar(x, x="city", y="sales", color="daypart", barmode="group", color_discrete_map=DAYS,
            labels={"sales": "Delivered GMV (₹)", "city": ""}), "Day and night GMV by city", b, 300)
a, b = st.columns(2)
mix = pd.crosstab(d.city, d.outcome, normalize="index").mul(100).reset_index().melt("city", value_name="share")
show(px.bar(mix, x="share", y="city", color="outcome", orientation="h", color_discrete_map=OUTCOMES,
            labels={"share": "% of orders in city", "city": ""}), "Order outcome mix", a)
x = d[d.delivered & (d.date >= LAUNCH)].groupby(["city", "daypart"], as_index=False).agg(
    aov=("gmv", "mean"), gmv=("gmv", "sum"), orders=("gmv", "size"))
if len(x):
    show(px.scatter(x, x="aov", y="gmv", size="orders", color="daypart", text="city", size_max=38, color_discrete_map=DAYS,
                    labels={"aov": "Average order value (₹)", "gmv": "Delivered GMV (₹)"}).update_traces(textposition="top center"),
         "Order value and GMV since launch", b)

st.header("Order and delivery trends")
trend = d.groupby(["date", "outcome"]).size().reset_index(name="orders")
fig = px.line(trend, x="date", y="orders", color="outcome", color_discrete_map=OUTCOMES, labels={"date": "", "orders": "Orders"})
if start <= LAUNCH <= end:
    fig.add_vline(x=LAUNCH, line_dash="dot", line_color=INK)
    fig.add_annotation(x=LAUNCH, y=1, yref="paper", text="Night launch", showarrow=False, xanchor="left")
show(fig, "Daily order pulse")
a, b, c = st.columns(3)
success = g.delivered.sum() / g.size()
if not statuses:
    hbar(success, "Delivery success: delivered ÷ all orders", a, ".1%")
else:
    a.info("Clear the status filter to see delivery success.")
timed = g.timed.sum()
hbar((g.on_time.sum() / timed.replace(0, np.nan)).dropna(), "On time: within promise ÷ timed deliveries", b, ".1%", VIOLET)
refund_rate = (g.refund.sum() / g.sales.sum().replace(0, np.nan)).dropna()
hbar(refund_rate, "Refunded GMV ÷ delivered GMV", c, ".2%", RED)

st.header("Night delivery economics")
if not n_nights:
    st.info("Select dates on or after 28 September 2026.")
else:
    per = div(margin, n_orders)
    cards([("Contribution margin", money(margin), "loss" if margin < 0 else "profit"),
           ("Night margin per delivered order", f"₹{per:,.2f}", "includes idle store-nights"),
           ("Day margin per delivered order", f"₹{day_margin:,.2f}", "no night store cost"),
           ("Night delivered orders", f"{n_orders:,}", "since launch"),
           ("Enabled store-nights", f"{store_nights:,}", f"{len(enabled)} stores × {n_nights} nights")])
    a, b = st.columns([1.7, 1])
    values = [revenue, -rider, -packaging, -store_cost, margin]
    show(go.Figure(go.Waterfall(x=["Net revenue", "Rider", "Packaging", "Night stores", "Contribution"], y=values,
                                measure=["absolute", "relative", "relative", "relative", "total"],
                                text=[money(v) for v in values], textposition="outside",
                                increasing_marker_color=GREEN, decreasing_marker_color=RED,
                                totals_marker_color=GREEN if margin >= 0 else RED)).update_yaxes(title="₹"),
         "From net revenue to contribution", a, 390)
    b.dataframe(pd.DataFrame({"Metric": ["Net revenue after refunds", "Rider cost", "Packaging cost", "Night store cost",
                                         "Total night operating cost", "Contribution margin"],
                              "Value": [money(v) for v in (revenue, rider, packaging, store_cost,
                                                           rider + packaging + store_cost, margin)]}), hide_index=True)

st.header("Night customer behavior")
nd = night[night.delivered]
freq = nd.groupby("customer_id").size()
repeat = int((freq >= 2).sum())
cards([("Night customers", f"{len(freq):,}", "1+ delivered night order"),
       ("Repeat night customers", f"{repeat:,}", "2+ delivered night orders"),
       ("Night repeat rate", f"{div(repeat, len(freq)):.2%}", "within selected period")])
if len(freq):
    a, b = st.columns(2)
    dist = freq.clip(upper=8).value_counts().sort_index()
    show(go.Figure(go.Bar(x=[str(i) if i < 8 else "8+" for i in dist.index], y=dist.values, marker_color=PURPLE))
         .update_layout(xaxis_title="Night orders per customer", yaxis_title="Customers"), "Order frequency", a)
    w = pd.DataFrame({"id": nd.customer_id, "week": (nd.date - LAUNCH).dt.days // 7 + 1}).drop_duplicates()
    w["type"] = np.where(w.week == w.groupby("id").week.transform("min"), "First week seen", "Returning")
    show(px.bar(w.groupby(["week", "type"]).size().reset_index(name="customers"), x="week", y="customers", color="type",
                color_discrete_map={"First week seen": LILAC, "Returning": PURPLE}), "New and returning night customers", b)

st.header("Free delivery experiment")
st.caption("Full randomized sample since launch, including customers with no night orders. Dashboard filters do not apply.")
res, weekly, slope = experiment()
pfmt = lambda p: "< 0.001" if p < .001 else f"{p:.3f}"
cards([("Free delivery", f"{res['treatment']:.3f}", f"night orders per user · n={res['nt']:,}"),
       ("Control", f"{res['control']:.3f}", f"night orders per user · n={res['nc']:,}"),
       ("Absolute lift", f"{res['diff']:+.3f}", f"95% CI {res['low']:+.3f} to {res['high']:+.3f}"),
       ("Relative lift", f"{div(res['diff'], res['control']):+.1%}", "treatment vs control"),
       ("p-value", pfmt(res["p"]), "Welch test, normal approximation")])
a, b = st.columns([2, 1])
fig = go.Figure(go.Scatter(x=weekly.week, y=weekly["diff"] / weekly.control * 100, mode="lines+markers", line_color=PURPLE,
                           error_y=dict(type="data", array=(weekly.high - weekly["diff"]) / weekly.control * 100, color=LILAC)))
fig.add_hline(y=0, line_dash="dash", line_color=GREY)
show(fig.update_layout(xaxis_title="Week since launch", yaxis_title="Relative lift (%)"),
     "Weekly lift with approximate 95% intervals", a)
show(go.Figure(go.Bar(x=["Control", "Free delivery"], y=[res["control"], res["treatment"]], marker_color=[LILAC, PURPLE],
                      texttemplate="%{y:.3f}")).update_layout(yaxis_title="Night orders per assigned user"), "Group comparison", b)
direction = "no clear linear change" if slope["p"] >= .05 else ("a declining effect" if slope["diff"] < 0 else "a growing effect")
st.markdown(f"**Group × week test:** the lift changes by {slope['diff']:+.4f} orders per user per week "
            f"(95% CI {slope['low']:+.4f} to {slope['high']:+.4f}, p {pfmt(slope['p'])}), indicating {direction}."
            + (" Fading novelty is one possible explanation; this test does not prove it." if direction == "a declining effect" else ""))

st.header("What the data tells us")
gmv_city = g.sales.sum()
notes = [("Largest city by GMV", f"{gmv_city.idxmax()}: {money(gmv_city.max())} delivered GMV.")]
if len(refund_rate):
    notes.append(("Highest refund rate", f"{refund_rate.idxmax()}: {refund_rate.max():.2%} of delivered GMV."))
if n_nights and n_orders:
    notes.append(("Night economics", f"Night {'loses' if margin < 0 else 'earns'} ₹{abs(margin / n_orders):,.2f} per delivered order."))
notes.append(("Free delivery", f"{div(res['diff'], res['control']):+.1%} night orders per user (p {pfmt(res['p'])}). "
              "Order lift alone does not show that the offer is profitable."))
for col, (title, text) in zip(st.columns(len(notes)), notes):
    col.markdown(f'<div class="kpi"><small>{title}</small>{text}</div>', unsafe_allow_html=True)

with st.expander("Data cleaning and downloads"):
    st.write(" · ".join(f"{k}: {v:,}" for k, v in audit.items()))
    st.write("Times are IST. Refunds are linked to the original order and dated by it. Cities come from the store master. Net revenue = margin % × (GMV − discount − refunds) + delivery fee. "
             "Night store cost is charged in full for every enabled store-night, including zero-order nights.")
    summary = pd.DataFrame({"metric": ["orders", "delivered_orders", "delivered_gmv", "refunds", "night_contribution_city_date"],
                            "value": [len(d), int(d.delivered.sum()), d.sales.sum(), d.refund.sum(), margin]})
    a, b = st.columns(2)
    a.download_button("Download summary CSV", summary.to_csv(index=False), "night_owl_summary.csv")
    if b.toggle("Prepare filtered orders CSV"):
        b.download_button("Download filtered orders", d.to_csv(index=False), "night_owl_orders.csv")

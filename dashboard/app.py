"""Zippto Night Owl analytics dashboard. Run with: streamlit run dashboard/app.py"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Zippto | Night Owl", page_icon="🌙", layout="wide")

# Zippto's purple and lilac palette, retained from the supplied sample dashboard.
INK, PURPLE, VIOLET, LILAC = "#3E2B52", "#542782", "#8060A5", "#C9B9DD"
GREEN, RED, GREY, PAPER = "#8060A5", "#8B8193", "#918A99", "#FAF9FC"
LAUNCH = pd.Timestamp("2026-09-28")
NIGHT_COLORS = {"Day": VIOLET, "Night": INK}
STATUS_COLORS = {"Delivered": PURPLE, "Refunded": LILAC, "Cancelled": GREY}

st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Manrope:wght@400;500;600;700;800&display=swap');
.stApp{{background:{PAPER};color:{INK};font-family:Manrope,sans-serif}}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"]{{background-color:{PAPER}!important;color:{INK}!important}}
.block-container{{padding-top:2rem;max-width:1500px}}
h1,h2,h3,p,label,li,summary{{color:{INK}!important}} h1,h2{{font-family:Fraunces,serif!important}}
h2{{font-size:1.45rem!important;border-top:1px solid #E6DAF3;padding-top:1.1rem!important;margin-top:1.4rem!important}}
.hero{{background:{INK};border-radius:18px 18px 18px 4px;padding:22px 28px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;margin-bottom:14px}}
.hero h1,.hero p{{color:#FFFFFF!important;margin:0;padding:0}} .hero p{{opacity:.9;font-size:.92rem}}
.kpi{{background:#F0ECF5;border:1px solid #DCD3E7;border-radius:13px;padding:13px 15px;margin:0 0 10px;box-shadow:0 3px 10px #54278212;min-height:82px}}
.kpi small{{display:block;font-weight:700;color:#756D7D}} .kpi b{{font:600 1.5rem Fraunces,serif;color:{PURPLE};display:block;margin:4px 0}} .kpi span{{display:block;font-size:.72rem;color:#756D7D}}
[data-testid="stPlotlyChart"]{{background:#fff;border:1px solid #E6DAF3;border-radius:14px;overflow:hidden}}
span[data-baseweb="tag"]{{background:{PURPLE}!important}} span[data-baseweb="tag"] span{{color:#fff!important}}
div[data-testid="stDataFrame"]{{background:#FFFFFF!important;border:1px solid #DCD3E7;border-radius:12px;color:{INK}!important}}
.stDownloadButton button, .stButton button{{background:#F0ECF5!important;color:{PURPLE}!important;border:1px solid #C9B9DD!important;border-radius:9px!important}}
.stDownloadButton button:hover, .stButton button:hover{{background:#E6DDED!important;color:{INK}!important;border-color:{VIOLET}!important}}
.stMarkdown, .stCaption, [data-testid="stExpander"]{{color:{INK}!important}}
div[data-testid="stExpander"]{{background:#FFFFFF;border:1px solid #DCD3E7;border-radius:10px}}
</style>""", unsafe_allow_html=True)


def locate(filename: str) -> Path:
    here = Path(__file__).resolve().parent
    candidates = [here.parent / "data" / "raw" / filename,
                  here.parent / "data" / "processed" / filename,
                  here / "data" / "raw" / filename,
                  Path.cwd() / "data" / "raw" / filename,
                  Path.cwd() / filename]
    for path in candidates:
        if path.exists():
            return path
    st.error(f"Required data file not found: {filename}. Place source CSVs in data/raw/.")
    st.stop()


def canonical_city(value: object) -> str:
    name = str(value).strip()
    return {"blr": "Bengaluru", "bangalore": "Bengaluru", "bengaluru": "Bengaluru",
            "bombay": "Mumbai", "mumbai": "Mumbai", "gurgaon": "Gurugram", "gurugram": "Gurugram",
            "hyd": "Hyderabad", "hyderabad": "Hyderabad"}.get(name.casefold(), name)


@st.cache_data(show_spinner="Preparing cleaned order data…")
def load_data():
    raw = pd.read_csv(locate("orders.csv"), low_memory=False)
    raw_rows = len(raw)
    utc_rows = int(raw["created_at"].astype("string").str.endswith("Z", na=False).sum())
    raw["is_test"] = raw["is_test"].astype("string").str.strip().str.casefold().isin(["true", "1", "yes"])

    # Remove exact duplicate records, then normalize time and city before resolving
    # repeated order IDs. App records take priority over legacy POS records.
    exact_dupes = int(raw.duplicated(keep="first").sum())
    raw = raw.drop_duplicates().copy()
    tests = int(raw["is_test"].sum())
    clean = raw.loc[~raw["is_test"]].copy()
    utc = clean["created_at"].astype("string").str.endswith("Z", na=False)
    stamps = pd.to_datetime(clean["created_at"].astype("string").str.rstrip("Z"), errors="coerce")
    clean["ist"] = stamps + pd.to_timedelta(utc.astype(int) * 330, unit="min")
    clean["city"] = clean["city"].map(canonical_city)
    clean["order_id"] = clean["order_id"].astype("string").str.strip()
    clean["source_priority"] = clean["source_system"].map({"app": 0, "legacy_pos": 1}).fillna(2)
    duplicate_ids = int(clean.duplicated("order_id", keep="first").sum())
    clean = clean.sort_values(["order_id", "source_priority"]).drop_duplicates("order_id", keep="first").drop(columns="source_priority")

    stores = pd.read_csv(locate("stores.csv"))
    stores["city"] = stores["city"].map(canonical_city)
    stores["night_enabled"] = stores["night_enabled"].astype("string").str.casefold().isin(["true", "1", "yes"])
    costs = pd.read_csv(locate("cost_rider_by_hour.csv"))
    rider_cost = costs.set_index("hour")["rider_cost_per_order"].to_dict()
    cost_sheet = json.loads(locate("cost_sheet.json").read_text(encoding="utf-8"))
    assignment = pd.read_csv(locate("experiment_assignment.csv"))
    assignment["customer_id"] = assignment["customer_id"].astype("string")

    # Refund rows are negative GMV events. Link them to their original delivered
    # order so launch, city, and daypart follow the order being refunded.
    orders = clean.loc[clean["status"].ne("REFUNDED")].copy()
    refund_rows = clean.loc[clean["status"].eq("REFUNDED")].copy()
    refund_rows["base_id"] = refund_rows["order_id"].str.replace(r"-R$", "", regex=True)
    refunds = refund_rows.groupby("base_id")["gmv"].sum().abs()
    orders["refund_gmv"] = orders["order_id"].map(refunds).fillna(0.0)
    orders["delivered"] = orders["status"].eq("DELIVERED")
    orders["daypart"] = np.where(orders["ist"].dt.hour.lt(4), "Night", "Day")
    orders["date"] = orders["ist"].dt.normalize()
    orders["gross_gmv"] = np.where(orders["delivered"], orders["gmv"], 0.0)
    orders["net_gmv"] = np.where(orders["delivered"], orders["gmv"] - orders["refund_gmv"], 0.0)
    gm = float(cost_sheet["gross_margin_on_goods"])
    orders["net_revenue"] = np.where(orders["delivered"], gm * (orders["gmv"] - orders["discount"] - orders["refund_gmv"]) + orders["delivery_fee"], 0.0)
    orders["rider_cost"] = np.where(orders["delivered"], orders["ist"].dt.hour.map(rider_cost).fillna(0), 0.0)
    orders["packaging_cost"] = np.where(orders["delivered"], float(cost_sheet["packaging_cost_per_order"]), 0.0)
    orders["on_time"] = orders["delivered"] & orders["delivered_minutes"].notna() & (orders["delivered_minutes"] <= orders["promised_minutes"])

    # Allocate each enabled store's fixed cost over its delivered orders for each
    # night; a zero-order store-night remains in the full fixed-cost total.
    orders["store_night_cost"] = 0.0
    night_delivered = orders.loc[orders["delivered"] & orders["daypart"].eq("Night")].copy()
    store_night_n = night_delivered.groupby(["store_id", "date"])["order_id"].transform("size")
    night_delivered["store_night_cost"] = np.where(
        night_delivered["store_id"].map(stores.set_index("store_id")["night_enabled"]).fillna(False),
        float(cost_sheet["night_store_cost_per_store_per_night_inr"]) / store_night_n,
        0.0)
    orders.loc[night_delivered.index, "store_night_cost"] = night_delivered["store_night_cost"]
    orders["contribution"] = np.where(orders["delivered"], orders["net_revenue"] - orders["rider_cost"] - orders["packaging_cost"] - orders["store_night_cost"], 0.0)

    max_date = orders.loc[orders["delivered"], "date"].max()
    total_nights = max(int((max_date - LAUNCH).days + 1), 0) if pd.notna(max_date) else 0
    enabled_stores = int(stores["night_enabled"].sum())
    audit = {"Raw rows": raw_rows, "Exact duplicate rows removed": exact_dupes,
             "Test rows excluded": tests, "Repeated order-ID rows reconciled": duplicate_ids,
             "UTC-stamped raw rows": utc_rows,
             "Delivered orders after cleaning": int(orders["delivered"].sum())}
    meta = {"cost_sheet": cost_sheet, "stores": stores, "assignment": assignment,
            "audit": audit, "total_nights": total_nights, "enabled_stores": enabled_stores,
            "fixed_night_cost": total_nights * enabled_stores * float(cost_sheet["night_store_cost_per_store_per_night_inr"])}
    return orders, meta


orders, meta = load_data()
delivered = orders.loc[orders["delivered"]].copy()
first_date, last_date = delivered["date"].min().date(), delivered["date"].max().date()


def money(value: float) -> str:
    if pd.isna(value):
        return "—"
    sign, amount = ("−" if value < 0 else ""), abs(float(value))
    if amount >= 1e7: return f"{sign}₹{amount / 1e7:.2f} Cr"
    if amount >= 1e5: return f"{sign}₹{amount / 1e5:.2f} L"
    return f"{sign}₹{amount:,.2f}"


def ratio(a: float, b: float) -> float:
    return a / b if b else float("nan")


def cards(items):
    for col, (label, value, note) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="kpi"><small>{label}</small><b>{value}</b><span>{note}</span></div>', unsafe_allow_html=True)


def draw(fig, title: str, target=st, height: int = 340):
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK)), height=height, template="plotly_white",
                      font=dict(family="Manrope", color=INK), margin=dict(l=15, r=18, t=68, b=14),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", title_text=""))
    target.plotly_chart(fig, theme=None, use_container_width=True, config={"displaylogo": False})


def audit_query_answer(data: pd.DataFrame, metrics: dict[str, object]) -> pd.DataFrame:
    entries = [
        ("1", "How many delivered orders are there after cleaning (all 16 weeks)?", f"{metrics['delivered_count']:,}", "COUNT(*) WHERE status = 'DELIVERED' after exact-row and order-ID deduplication, test exclusion, and city/time cleanup."),
        ("2", "Net GMV (GMV minus refunds) by city since launch, ranked.", metrics["city_answer"], "GROUP BY city; SUM(GMV - linked refunded GMV) WHERE delivered AND IST date >= 2026-09-28; ORDER BY net_gmv DESC."),
        ("3", "Share of orders since launch that are night orders (%).", f"{metrics['night_share']:.2%}" if pd.notna(metrics["night_share"]) else "—", "COUNT(delivered night orders) / COUNT(all delivered orders) since launch; night hour 00:00–03:59 IST."),
        ("4", "Average order value (GMV) of night and day orders since launch.", f"Night {money(metrics['night_aov'])}; Day {money(metrics['day_aov'])}", "AVG(GMV) for delivered orders grouped by daypart since launch."),
        ("5", "On-time % for night and day orders since launch.", f"Night {metrics['night_ontime']:.2%}; Day {metrics['day_ontime']:.2%}" if pd.notna(metrics["night_ontime"]) and pd.notna(metrics["day_ontime"]) else "—", "100 * COUNT(delivered_minutes <= promised_minutes) / COUNT(delivered) by daypart since launch."),
        ("6", "Contribution margin per order for night and day orders since launch.", f"Night {money(metrics['night_margin_per_order'])}; Day {money(metrics['day_margin_per_order'])}", "SUM[22%*(GMV-discount-refunds)+delivery_fee-rider-packaging-allocated_store_cost] / delivered orders. Full fixed cost includes every enabled store-night, including zero-order nights."),
        ("7", "Which city has the most negative contribution margin per night order?", metrics["worst_city"], "GROUP BY city; (night net revenue - rider - packaging - allocated night store cost) / night delivered orders; ORDER BY margin per order ASC."),
        ("8", "Night repeat rate: of customers with a night order since launch, what % placed 2 or more?", f"{metrics['repeat_rate']:.2%}" if pd.notna(metrics["repeat_rate"]) else "—", "100 * COUNT(customers with >=2 delivered night orders) / COUNT(customers with >=1) since launch."),
        ("9", "Refund rate (refunded GMV as % of GMV) for night and day orders since launch.", f"Night {metrics['night_refund_rate']:.2%}; Day {metrics['day_refund_rate']:.2%}" if pd.notna(metrics["night_refund_rate"]) and pd.notna(metrics["day_refund_rate"]) else "—", "SUM(linked refunded GMV) / SUM(delivered GMV) by original order daypart since launch."),
        ("10", "How many duplicate order rows did you remove?", f"{meta['audit']['Exact duplicate rows removed']:,} exact rows; {meta['audit']['Repeated order-ID rows reconciled']:,} additional repeated-ID rows", "COUNT of full-row duplicates removed; then retain one canonical row per order_id (app preferred to legacy_pos)."),
        ("11", "How many raw rows have timestamps in UTC?", f"{meta['audit']['UTC-stamped raw rows']:,}", "COUNT raw orders WHERE created_at ends with 'Z'."),
        ("12", "Experiment: night orders per assigned user in free-delivery and control groups since launch, and the % lift.", f"Free delivery {metrics['treatment']:.3f}; Control {metrics['control']:.3f}; lift {metrics['lift']:+.2%}", "For each assigned customer, count cleaned delivered night orders since launch; compare group means. Lift = (free_delivery mean / control mean) - 1."),
    ]
    return pd.DataFrame(entries, columns=["#", "Question", "Answer", "Query / calculation"])


st.markdown(f"""<div class="hero"><div><h1>🌙 Zippto Night Owl</h1>
<p>Night delivery performance, customer behavior, and unit economics</p></div>
<div><p><b>Order coverage:</b> {first_date:%d %b} – {last_date:%d %b %Y}</p>
<p><b>Night:</b> 00:00–03:59 IST &nbsp; <b>Launch:</b> 28 Sep 2026</p></div></div>""", unsafe_allow_html=True)

# Filter controls apply to exploration charts; the answer table below always shows
# the canonical full-dataset answers and states that scope in its caption.
with st.expander("Explore with filters", expanded=True):
    filter_cols = st.columns([1.25, 1.25, 1, 1.5, .7])
    city_options = sorted(delivered["city"].dropna().unique().tolist())
    chosen_cities = filter_cols[0].multiselect("City", city_options, placeholder="All cities", key="cities")
    chosen_parts = filter_cols[1].multiselect("Daypart", ["Night", "Day"], placeholder="All dayparts", key="parts")
    chosen_dates = filter_cols[2].date_input("Date range", (first_date, last_date), min_value=first_date, max_value=last_date, key="date_range")
    source_options = sorted(delivered["source_system"].dropna().unique().tolist())
    chosen_sources = filter_cols[3].multiselect("Source system", source_options, placeholder="All sources", key="sources")
    if filter_cols[4].button("Reset filters", use_container_width=True):
        for key in ("cities", "parts", "date_range", "sources"):
            st.session_state.pop(key, None)
        st.rerun()

if hasattr(chosen_dates, "__len__") and len(chosen_dates) == 2:
    filter_start, filter_end = map(pd.Timestamp, chosen_dates)
else:
    filter_start, filter_end = pd.Timestamp(first_date), pd.Timestamp(last_date)
filtered = delivered.loc[delivered["date"].between(filter_start, filter_end)].copy()
if chosen_cities: filtered = filtered.loc[filtered["city"].isin(chosen_cities)]
if chosen_parts: filtered = filtered.loc[filtered["daypart"].isin(chosen_parts)]
if chosen_sources: filtered = filtered.loc[filtered["source_system"].isin(chosen_sources)]

if filtered.empty:
    st.warning("No delivered orders match these filters. Adjust the selections above.")
else:
    cards([("Delivered orders", f"{len(filtered):,}", "within current filters"),
           ("Delivered GMV", money(filtered.gmv.sum()), "gross, before refunds"),
           ("Net GMV", money((filtered.gmv - filtered.refund_gmv).sum()), "after linked refunds"),
           ("Night share", f"{ratio((filtered.daypart == 'Night').sum(), len(filtered)):.1%}", "of filtered delivered orders")])
    st.header("City and order performance")
    city_gmv = (filtered.assign(net=filtered["gmv"] - filtered["refund_gmv"])
                .groupby("city")["net"].sum().sort_values(ascending=True))
    fig = go.Figure(go.Bar(x=city_gmv.values, y=city_gmv.index, orientation="h", marker_color=PURPLE,
                           text=[money(x) for x in city_gmv.values], textposition="outside"))
    fig.update_xaxes(title="Net GMV (₹)")
    draw(fig, "Net GMV by city", height=max(300, 48 * len(city_gmv)))
    left, right = st.columns(2)
    mix = filtered.groupby(["city", "daypart"], as_index=False).agg(orders=("order_id", "size"), gmv=("gmv", "sum"))
    draw(px.bar(mix, x="city", y="orders", color="daypart", barmode="group", color_discrete_map=NIGHT_COLORS,
                labels={"city": "", "orders": "Delivered orders"}), "Delivered orders by city and daypart", left, 320)
    daily = filtered.groupby(["date", "daypart"], as_index=False).agg(orders=("order_id", "size"), gmv=("gmv", "sum"))
    draw(px.line(daily, x="date", y="orders", color="daypart", color_discrete_map=NIGHT_COLORS,
                 labels={"date": "", "orders": "Delivered orders"}), "Daily delivered order trend", right, 320)

    st.header("Night economics")
    post = filtered.loc[filtered["date"].ge(LAUNCH)]
    night_data, day_data = post.loc[post.daypart.eq("Night")], post.loc[post.daypart.eq("Day")]
    night_cm = ratio(night_data.contribution.sum(), len(night_data))
    day_cm = ratio(day_data.contribution.sum(), len(day_data))
    cards([("Night contribution / order", money(night_cm), "store cost allocated per store-night"),
           ("Day contribution / order", money(day_cm), "no night store cost"),
           ("Night AOV", money(night_data.gmv.mean()), "since launch, filtered scope"),
           ("Day AOV", money(day_data.gmv.mean()), "since launch, filtered scope")])
    cm_city = night_data.groupby("city").agg(contribution=("contribution", "sum"), orders=("order_id", "size"))
    cm_city["per_order"] = cm_city.contribution / cm_city.orders
    draw(go.Figure(go.Bar(x=cm_city.per_order.sort_values().values, y=cm_city.per_order.sort_values().index,
                          orientation="h", marker_color=[RED if x < 0 else GREEN for x in cm_city.per_order.sort_values().values],
                          text=[money(x) for x in cm_city.per_order.sort_values().values], textposition="outside")),
         "Night contribution margin per delivered order by city", height=max(300, 48 * max(1, len(cm_city))))

# Full-scope answers are calculated independently from exploration filters.
since = delivered.loc[delivered["date"].ge(LAUNCH)].copy()
night_all, day_all = since.loc[since.daypart.eq("Night")], since.loc[since.daypart.eq("Day")]
city_net = (since.assign(net=since.gmv - since.refund_gmv).groupby("city").net.sum().sort_values(ascending=False))
night_counts = night_all.groupby("customer_id").size()
assignment = meta["assignment"].drop_duplicates("customer_id").set_index("customer_id")["experiment_group"]
experiment_data = night_all.groupby("customer_id").size().reindex(assignment.index, fill_value=0).rename("night_orders").to_frame().join(assignment)
treatment = experiment_data.loc[experiment_data.experiment_group.eq("free_delivery"), "night_orders"]
control = experiment_data.loc[experiment_data.experiment_group.eq("control"), "night_orders"]
treatment_mean, control_mean = treatment.mean(), control.mean()
lift = ratio(treatment_mean - control_mean, control_mean)

# Full fixed-cost allocation includes enabled stores with no night orders.
full_night_cm = (night_all.contribution.sum() - night_all.store_night_cost.sum() +
                 night_all.store_night_cost.sum())
# Add zero-order store-nights, since those costs do not appear on order rows.
full_night_cm -= max(meta["fixed_night_cost"] - night_all.store_night_cost.sum(), 0.0)
night_cm_per_order = ratio(full_night_cm, len(night_all))
day_cm_per_order = ratio(day_all.net_revenue.sum() - day_all.rider_cost.sum() - day_all.packaging_cost.sum(), len(day_all))
night_city_cost = night_all.groupby("city").agg(revenue=("net_revenue", "sum"), rider=("rider_cost", "sum"), packaging=("packaging_cost", "sum"), store_cost=("store_night_cost", "sum"), orders=("order_id", "size"))
night_city_cost["cm_per_order"] = (night_city_cost.revenue - night_city_cost.rider - night_city_cost.packaging - night_city_cost.store_cost) / night_city_cost.orders
if len(night_city_cost):
    city_enabled = meta["stores"].groupby("city")["night_enabled"].sum()
    missing_fixed = max(meta["fixed_night_cost"] - night_all.store_night_cost.sum(), 0.0)
    total_enabled = max(meta["enabled_stores"], 1)
    night_city_cost["cm_per_order"] -= (missing_fixed * city_enabled.reindex(night_city_cost.index, fill_value=0) / total_enabled) / night_city_cost.orders
    worst_city = f"{night_city_cost['cm_per_order'].idxmin()} ({money(night_city_cost['cm_per_order'].min())} per order)"
else:
    worst_city = "—"

metrics = {
    "delivered_count": len(delivered), "city_answer": "; ".join(f"{city}: {money(value)}" for city, value in city_net.items()),
    "night_share": ratio(len(night_all), len(since)), "night_aov": night_all.gmv.mean(), "day_aov": day_all.gmv.mean(),
    "night_ontime": ratio(night_all.on_time.sum(), len(night_all)), "day_ontime": ratio(day_all.on_time.sum(), len(day_all)),
    "night_margin_per_order": night_cm_per_order, "day_margin_per_order": day_cm_per_order, "worst_city": worst_city,
    "repeat_rate": ratio((night_counts >= 2).sum(), len(night_counts)),
    "night_refund_rate": ratio(night_all.refund_gmv.sum(), night_all.gmv.sum()),
    "day_refund_rate": ratio(day_all.refund_gmv.sum(), day_all.gmv.sum()),
    "treatment": treatment_mean, "control": control_mean, "lift": lift,
}

st.header("Answers to the 12 business questions")
st.caption("Full cleaned delivered-order scope. The exploration filters above affect charts only. Amounts are INR; all dates and dayparts use IST.")
answers = audit_query_answer(orders, metrics)
st.dataframe(answers, hide_index=True, use_container_width=True, height=520,
             column_config={"#": st.column_config.TextColumn(width="small"),
                            "Question": st.column_config.TextColumn(width="large"),
                            "Answer": st.column_config.TextColumn(width="medium"),
                            "Query / calculation": st.column_config.TextColumn(width="large")})
st.download_button("Download answers and queries (CSV)", answers.to_csv(index=False).encode("utf-8-sig"),
                   "zippto_night_owl_answers.csv", "text/csv")

st.header("Experiment detail")
cards([("Free delivery", f"{treatment_mean:.3f}", f"night orders / assigned user · n={len(treatment):,}"),
       ("Control", f"{control_mean:.3f}", f"night orders / assigned user · n={len(control):,}"),
       ("Relative lift", f"{lift:+.2%}", "(free delivery ÷ control) − 1")])
exp_plot = pd.DataFrame({"Group": ["Control", "Free delivery"], "Night orders per assigned user": [control_mean, treatment_mean]})
draw(px.bar(exp_plot, x="Group", y="Night orders per assigned user", color="Group",
            color_discrete_map={"Control": LILAC, "Free delivery": PURPLE}, text_auto=".3f"),
     "Night orders per assigned user since launch", height=310)

with st.expander("Cleaning audit and metric notes"):
    st.dataframe(pd.DataFrame({"Audit item": list(meta["audit"]), "Rows": list(meta["audit"].values())}), hide_index=True, use_container_width=True)
    st.markdown("""
    - Exact full-row duplicates are removed first. For remaining repeated order IDs, the app keeps one canonical record, preferring `app` over `legacy_pos`.
    - Test orders are excluded. City aliases are normalized (`BLR` → Bengaluru; `Gurgaon` → Gurugram).
    - Timestamps ending in `Z` are converted from UTC to IST; naive timestamps are treated as IST.
    - Refund rows are linked to the original order by removing the `-R` suffix, then assigned to that original order's city, date, and daypart.
    - Net revenue is 22% × (GMV − discount − refunds) + delivery fee. Fixed night store costs cover each enabled store for every calendar night from launch through the final delivered-order date, including nights with no orders.
    """)


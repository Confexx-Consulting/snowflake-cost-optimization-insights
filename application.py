import os
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Snowflake Cost Optimization Insights",
    page_icon=":material/savings:",
    layout="wide",
)

conn = st.connection("snowflake", ttl=os.getenv("SNOWFLAKE_CONNECTION_TTL"))

# Colors from the Retouren-Cockpit theme (.streamlit/config.toml)
PRIMARY = "#475569"
ACCENT = "#E2590F"
MUTED = "#9AA8AD"
ATTRIBUTED_COLOR = PRIMARY
IDLE_COLOR = ACCENT
PIE_COLORS = [
    "#475569", "#E2590F", "#5B5BD6", "#D6409F", "#B87A00", "#0B84E5", "#8E4EC6", "#E5484D",
    "#94A3B8", "#F0A06F", "#A5A5EA", "#E99CC9", "#D9B566", "#7FBEF2", "#C2A2E3", MUTED,
]


@st.cache_data(ttl=600, show_spinner=False)
def run(sql: str) -> pd.DataFrame:
    return conn.query(sql)


def number_or_zero(value: object) -> float:
    return 0.0 if pd.isna(value) else float(value)


def format_month(month: str) -> str:
    return month[:7]


def month_options(months: list[str]) -> list[str]:
    return sorted(months, reverse=True)


def months_from_bounds(
    from_month: str, to_month: str, available: list[str],
) -> list[str]:
    start, end = sorted([from_month, to_month])
    return [m for m in available if start <= m <= end] or available


def current_year_months(available: list[str]) -> list[str]:
    year = str(date.today().year)
    months = [m for m in available if m.startswith(year)]
    return months or available[-3:] if available else []


def initialize_month_selectors(
    prefix: str, selected: list[str], available: list[str],
) -> list[str]:
    sorted_months = sorted(available)
    if not sorted_months:
        sorted_months = [date.today().strftime("%Y-%m-01")]
    from_month = min(selected) if selected else sorted_months[0]
    to_month = max(selected) if selected else sorted_months[-1]
    from_key = f"{prefix}_from_month"
    to_key = f"{prefix}_to_month"
    if st.session_state.get(from_key) not in sorted_months:
        st.session_state[from_key] = from_month
    if st.session_state.get(to_key) not in sorted_months:
        st.session_state[to_key] = to_month
    return sorted(sorted_months, reverse=True)


def apply_filters(available_months: list[str]) -> None:
    st.session_state["active_filters"] = {
        "months": months_from_bounds(
            st.session_state["filter_from_month"],
            st.session_state["filter_to_month"],
            available_months,
        ),
    }


def section(title: str, caption: str | None = None) -> None:
    """Section heading in the Retouren-Cockpit style."""
    st.subheader(title, anchor=False)
    if caption:
        st.caption(caption)


def card_title(title: str, caption: str | None = None) -> None:
    """Bold card title inside a bordered container."""
    st.markdown(f"**{title}**")
    if caption:
        st.caption(caption)


_box_counter = {"n": 0}


def box():
    """Bordered container with a light shadow (styled via its st-key-box_* class)."""
    _box_counter["n"] += 1
    return st.container(border=True, key=f"box_{_box_counter['n']}")


# Light shadow on every box created with box()
st.html(
    """
    <style>
    [class*="st-key-box_"] {
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 2px 8px rgba(15, 23, 42, 0.06);
    }
    </style>
    """
)


# --- Data loading ---

@st.cache_data(ttl=600, show_spinner=False)
def get_warehouse_suspend_periods() -> pd.DataFrame:
    session = conn.session()
    session.sql("SHOW WAREHOUSES").collect()
    result = session.sql(
        'SELECT "name", "auto_suspend" FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))'
    ).to_pandas()
    result.columns = ["WAREHOUSE_NAME", "AUTO_SUSPEND_SECONDS"]
    result["AUTO_SUSPEND_SECONDS"] = pd.to_numeric(result["AUTO_SUSPEND_SECONDS"], errors="coerce")
    return result


@st.cache_data(ttl=600, show_spinner=False)
def get_available_months() -> list[str]:
    return run("""
        SELECT DISTINCT
            TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD') AS billing_month
        FROM snowflake.account_usage.warehouse_metering_history
        WHERE credits_attributed_compute_queries IS NOT NULL
        ORDER BY billing_month DESC
    """)["BILLING_MONTH"].astype(str).tolist()


@st.cache_data(ttl=600, show_spinner=False)
def get_warehouse_data(months_filter: str) -> pd.DataFrame:
    return run(f"""
        SELECT
            warehouse_name,
            start_time::DATE                                                        AS usage_date,
            TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD')               AS billing_month,
            SUM(credits_used_compute)                                               AS compute_credits,
            SUM(credits_used_compute) - SUM(credits_attributed_compute_queries)     AS idle_credits,
            SUM(credits_attributed_compute_queries)                                 AS attributed_credits,
            DIV0(
                SUM(credits_attributed_compute_queries),
                SUM(credits_used_compute)
            )                                                                       AS attributed_share,
            DIV0(
                SUM(credits_used_compute) - SUM(credits_attributed_compute_queries),
                SUM(credits_used_compute)
            )                                                                       AS idle_share
        FROM snowflake.account_usage.warehouse_metering_history
        WHERE credits_attributed_compute_queries IS NOT NULL
          AND TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD') IN ({months_filter})
        GROUP BY warehouse_name, usage_date, billing_month
        ORDER BY usage_date, warehouse_name
    """)


@st.cache_data(ttl=600, show_spinner=False)
def get_kpis(months_filter: str) -> pd.DataFrame:
    return run(f"""
        SELECT
            ROUND(SUM(credits_used_compute), 2)                                     AS total_compute_credits,
            ROUND(SUM(credits_attributed_compute_queries), 2)                       AS total_attributed_credits,
            ROUND(SUM(credits_used_compute) - SUM(credits_attributed_compute_queries), 2) AS total_idle_credits,
            ROUND(DIV0(
                SUM(credits_attributed_compute_queries),
                SUM(credits_used_compute)
            ) * 100, 1)                                                             AS attributed_pct,
            ROUND(DIV0(
                SUM(credits_used_compute) - SUM(credits_attributed_compute_queries),
                SUM(credits_used_compute)
            ) * 100, 1)                                                             AS idle_pct,
            COUNT(DISTINCT warehouse_name)                                          AS warehouse_count,
            MAX(start_time::DATE)                                                   AS latest_date,
            CASE
                WHEN MAX(start_time::DATE) >= DATE_TRUNC('month', CURRENT_DATE())
                THEN 'ON_GOING'
                ELSE 'HISTORICAL'
            END                                                                     AS status
        FROM snowflake.account_usage.warehouse_metering_history
        WHERE credits_attributed_compute_queries IS NOT NULL
          AND TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD') IN ({months_filter})
    """)


def create_months_filter(months: list[str]) -> str:
    return ", ".join(f"'{m}'" for m in months)


@st.cache_data(ttl=600, show_spinner=False)
def get_queuing_data(months_filter: str) -> pd.DataFrame:
    return run(f"""
        SELECT
            start_time::DATE                                            AS usage_date,
            warehouse_name,
            ROUND(SUM(queued_overload_time) / 1000, 2)                  AS queued_overload_sec,
            ROUND(SUM(queued_provisioning_time) / 1000, 2)              AS queued_provisioning_sec,
            ROUND(SUM(queued_repair_time) / 1000, 2)                    AS queued_repair_sec,
            ROUND(SUM(transaction_blocked_time) / 1000, 2)              AS transaction_blocked_sec
        FROM snowflake.account_usage.query_history
        WHERE TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD') IN ({months_filter})
        GROUP BY usage_date, warehouse_name
        ORDER BY usage_date, warehouse_name
    """)


@st.cache_data(ttl=600, show_spinner=False)
def get_queuing_overview(months_filter: str) -> pd.DataFrame:
    return run(f"""
        SELECT
            warehouse_name,
            ROUND(SUM(queued_overload_time) / 1000, 2)                  AS queued_overload_sec,
            ROUND(SUM(queued_provisioning_time) / 1000, 2)              AS queued_provisioning_sec,
            ROUND(SUM(queued_repair_time) / 1000, 2)                    AS queued_repair_sec,
            ROUND(SUM(transaction_blocked_time) / 1000, 2)              AS transaction_blocked_sec,
            ROUND(
                SUM(queued_overload_time + queued_provisioning_time
                    + queued_repair_time + transaction_blocked_time) / 1000, 2
            )                                                           AS total_queued_sec
        FROM snowflake.account_usage.query_history
        WHERE TO_VARCHAR(DATE_TRUNC('month', start_time), 'YYYY-MM-DD') IN ({months_filter})
        GROUP BY warehouse_name
        ORDER BY total_queued_sec DESC
    """)


BYTES_SPILLED_SQL = """
SELECT
    DATE_TRUNC('month', q.start_time)                        AS billing_month,
    q.warehouse_name,
    q.query_parameterized_hash,
    COUNT(*)                                                  AS runs,
    ROUND(SUM(q.bytes_spilled_to_remote_storage) / POWER(1024, 3), 2) AS remote_spill_gb,
    ROUND(SUM(a.credits_attributed_compute), 2)               AS credits
FROM snowflake.account_usage.query_history q
JOIN snowflake.account_usage.query_attribution_history a
  ON a.query_id = q.query_id
WHERE TO_VARCHAR(DATE_TRUNC('month', q.start_time), 'YYYY-MM-DD') IN ({months_filter})
  AND q.bytes_spilled_to_remote_storage > 0
GROUP BY billing_month, q.warehouse_name, q.query_parameterized_hash
ORDER BY credits DESC
"""


@st.cache_data(ttl=600, show_spinner=False)
def get_bytes_spilled(months_filter: str) -> pd.DataFrame:
    return run(BYTES_SPILLED_SQL.format(months_filter=months_filter))





# --- Dashboard ---

PAGES = {
    "Overview": ":material/pie_chart:",
    "Attribution": ":material/stacked_bar_chart:",
    "Queuing/Spillage": ":material/hourglass_top:",
    "Data Catalog": ":material/menu_book:",
}

# Header in the Retouren-Cockpit style: title left, info right
head_left, head_right = st.columns([5, 1], vertical_alignment="center")
with head_right:
    with st.popover("Info", icon=":material/info:", width="stretch"):
        st.markdown("**Snowflake database assets accessed**")
        st.markdown(
            "- `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY`\n"
            "- `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY`\n"
            "- `SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY`"
        )
        st.markdown("**Snowflake database roles required to access them**")
        st.markdown(
            "- `SNOWFLAKE.USAGE_VIEWER`: WAREHOUSE_METERING_HISTORY, QUERY_ATTRIBUTION_HISTORY\n"
            "- `SNOWFLAKE.GOVERNANCE_VIEWER`: QUERY_HISTORY"
        )
title_slot = head_left.empty()

# Load filter options
with st.spinner("Loading filter options..."):
    available_months = get_available_months()

if not available_months:
    st.warning("No data available.", icon=":material/database_off:")
    st.stop()

st.session_state.setdefault(
    "active_filters",
    {"months": current_year_months(available_months)},
)

month_opts = initialize_month_selectors(
    "filter",
    st.session_state["active_filters"]["months"],
    available_months,
)

st.session_state.setdefault("active_page", "Overview")


def set_page(name: str) -> None:
    st.session_state["active_page"] = name


# Filters and page selection share one bordered box
with box():
    # Filter toolbar: months, Run and Refresh in one row (Refresh aligned to the right card edge)
    with st.form("compute_filters", border=False):
        from_col, to_col, run_col, _, refresh_col = st.columns(
            [1.5, 1.5, 1, 5, 1], vertical_alignment="bottom",
        )
        with from_col:
            st.selectbox(
                "From Month", month_opts,
                key="filter_from_month", format_func=format_month,
            )
        with to_col:
            st.selectbox(
                "To Month", month_opts,
                key="filter_to_month", format_func=format_month,
            )
        with run_col:
            st.form_submit_button(
                "Run", type="primary", icon=":material/play_arrow:", width="stretch",
                on_click=apply_filters, args=(available_months,),
            )
        with refresh_col:
            st.form_submit_button(
                "Refresh", icon=":material/refresh:", width="stretch",
                help="Clear cached Snowflake query results and rerun the dashboard.",
                on_click=st.cache_data.clear,
            )

    # Page selector below the month selection
    for col, (name, icon) in zip(st.columns([1.5, 1.5, 1.5, 1.5, 4]), PAGES.items()):
        col.button(
            name, icon=icon, width="stretch", key=f"page_{name}",
            type="primary" if st.session_state["active_page"] == name else "secondary",
            on_click=set_page, args=(name,),
        )
selected_page = st.session_state["active_page"]
title_slot.title("Snowflake Cost Optimization Insights", anchor=False)

active = st.session_state["active_filters"]
from_label = format_month(min(active["months"]))
to_label = format_month(max(active["months"]))

# Load data
months_sql = create_months_filter(active["months"])

with st.spinner("Loading compute data..."):
    kpis = get_kpis(months_sql)
    df = get_warehouse_data(months_sql)
    suspend_df = get_warehouse_suspend_periods()

if df.empty:
    st.info("No compute data available for the selected filters.", icon=":material/filter_alt_off:")
    st.stop()


# --- KPI Metrics ---
kpi_row = kpis.iloc[0]
latest_date = (
    "No data" if pd.isna(kpi_row["LATEST_DATE"])
    else str(kpi_row["LATEST_DATE"])
)
status = str(kpi_row["STATUS"])
status_md_color = {
    "ON_GOING": "orange",
    "HISTORICAL": "green",
}.get(status, "gray")

# --- KPIs: one tile per metric (shown on every page) ---
tiles = [
    ("Total Compute Credits", f"{number_or_zero(kpi_row['TOTAL_COMPUTE_CREDITS']):,.2f}",
     ":material/bolt:"),
    ("Attributed Credits", f"{number_or_zero(kpi_row['TOTAL_ATTRIBUTED_CREDITS']):,.2f}",
     ":material/task_alt:"),
    ("Idle Credits", f"{number_or_zero(kpi_row['TOTAL_IDLE_CREDITS']):,.2f}",
     ":material/hourglass_empty:"),
    ("Attributed / Idle", f"{number_or_zero(kpi_row['ATTRIBUTED_PCT']):.1f}% / "
                          f"{number_or_zero(kpi_row['IDLE_PCT']):.1f}%",
     ":material/percent:"),
    ("Warehouses", f"{int(number_or_zero(kpi_row['WAREHOUSE_COUNT']))}",
     ":material/warehouse:"),
    ("Latest Date", latest_date, ":material/event:"),
]
for col, (label, value, icon) in zip(st.columns(len(tiles)), tiles):
    with col:
        if label == "Latest Date":
            # Status shown inline in the label so the tile keeps the same height
            label = f"{label} &nbsp; :{status_md_color}[**● {status}**]"
        with box():
            st.metric(label, value, icon=icon)

if selected_page == "Overview":

    section("Overview")

    # --- 1. Pie Chart: Overall compute per warehouse ---
    with box():
        card_title("Overall Compute per Warehouse")
        st.caption("Total compute credits per warehouse in the selected period.")

        pie_df = df.copy()
        pie_df["COMPUTE_CREDITS"] = pie_df["COMPUTE_CREDITS"].astype(float)
        pie_data = (
            pie_df.groupby("WAREHOUSE_NAME", as_index=False)["COMPUTE_CREDITS"]
            .sum()
            .sort_values("COMPUTE_CREDITS", ascending=False)
        )
        top_n = 15
        if len(pie_data) > top_n:
            top = pie_data.head(top_n).copy()
            other = pd.DataFrame([{
                "WAREHOUSE_NAME": "OTHER",
                "COMPUTE_CREDITS": pie_data.iloc[top_n:]["COMPUTE_CREDITS"].sum(),
            }])
            pie_data = pd.concat([top, other], ignore_index=True)

        pie_chart = (
            alt.Chart(pie_data)
            .mark_arc(innerRadius=50)
            .encode(
                theta=alt.Theta(
                    "COMPUTE_CREDITS:Q",
                    stack=True,
                    sort=alt.SortField("COMPUTE_CREDITS", order="descending"),
                ),
                color=alt.Color(
                    "WAREHOUSE_NAME:N",
                    scale=alt.Scale(range=PIE_COLORS),
                    legend=alt.Legend(title="Warehouse"),
                    sort=alt.EncodingSortField(
                        field="COMPUTE_CREDITS", order="descending",
                    ),
                ),
                order=alt.Order("COMPUTE_CREDITS:Q", sort="descending"),
                tooltip=[
                    alt.Tooltip("WAREHOUSE_NAME:N", title="Warehouse"),
                    alt.Tooltip("COMPUTE_CREDITS:Q", title="Credits", format=",.2f"),
                ],
            )
            .properties(height=420)
        )
        st.altair_chart(pie_chart, width="stretch")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** The distribution of total compute credits across "
                "warehouses. Warehouses consuming the most credits are the biggest cost drivers.\n\n"
                "**Actions to reduce cost:**\n"
                "- Focus optimization efforts on the top 3–5 warehouses — they likely "
                "account for 80%+ of spend.\n"
                "- Check if large warehouses can be downsized (e.g. from L to M) without "
                "impacting query performance significantly.\n"
                "- Consider consolidating small, low-usage warehouses into shared ones.\n"
                "- Review whether the largest warehouses run scheduled workloads that could "
                "be moved to off-peak hours or use multi-cluster scaling instead of a "
                "permanently large size."
            )

    with box():
        card_title("Total Credit Consumption per Day")
        st.caption("Daily total compute credits across all warehouses.")

        daily_total = (
            df.groupby("USAGE_DATE", as_index=False)["COMPUTE_CREDITS"]
            .sum()
            .sort_values("USAGE_DATE")
        )
        daily_total["COMPUTE_CREDITS"] = daily_total["COMPUTE_CREDITS"].astype(float)
        daily_total["DAY"] = pd.to_datetime(daily_total["USAGE_DATE"])

        daily_line = (
            alt.Chart(daily_total)
            .mark_line(color=ATTRIBUTED_COLOR)
            .encode(
                x=alt.X("DAY:T", title="Day"),
                y=alt.Y("COMPUTE_CREDITS:Q", title="Credits"),
                tooltip=[
                    alt.Tooltip("DAY:T", title="Day", format="%Y-%m-%d"),
                    alt.Tooltip("COMPUTE_CREDITS:Q", title="Credits", format=",.2f"),
                ],
            )
            .properties(height=360)
        )
        st.altair_chart(daily_line, width="stretch")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** The daily trend of total compute credit consumption. "
                "Spikes indicate days with unusually heavy workloads.\n\n"
                "**Actions to reduce cost:**\n"
                "- Investigate spikes: check which warehouses or queries caused them "
                "(use the per-warehouse view below).\n"
                "- Look for weekend/off-hours patterns — if credits are consistently high "
                "on weekends, scheduled jobs may be running unnecessarily.\n"
                "- A steady upward trend may signal uncontrolled growth; review whether "
                "new workloads were onboarded without right-sizing.\n"
                "- Set up resource monitors to alert when daily spend exceeds a threshold."
            )

elif selected_page == "Attribution":

    # --- Attributed section ---
    section("Attribution Analysis")

    # --- 2. Stacked Bar Chart: Overall development ---
    with box():
        card_title("Overall Development (Idle vs. Attributed)")
        st.caption(
            "Daily idle and attributed compute share across all warehouses. "
            "The two shares sum to 1.0 for each day."
        )

        daily = df.copy()
        daily["IDLE_CREDITS"] = daily["IDLE_CREDITS"].astype(float)
        daily["ATTRIBUTED_CREDITS"] = daily["ATTRIBUTED_CREDITS"].astype(float)
        daily["COMPUTE_CREDITS"] = daily["COMPUTE_CREDITS"].astype(float)
        daily = (
            daily.groupby("USAGE_DATE", as_index=False)
            .agg({"IDLE_CREDITS": "sum", "ATTRIBUTED_CREDITS": "sum", "COMPUTE_CREDITS": "sum"})
            .sort_values("USAGE_DATE")
        )
        daily["IDLE_SHARE"] = (daily["IDLE_CREDITS"] / daily["COMPUTE_CREDITS"]).fillna(0)
        daily["ATTRIBUTED_SHARE"] = (daily["ATTRIBUTED_CREDITS"] / daily["COMPUTE_CREDITS"]).fillna(0)
        daily["DAY"] = daily["USAGE_DATE"].astype(str)

        bar_data = daily.melt(
            id_vars=["DAY"],
            value_vars=["ATTRIBUTED_SHARE", "IDLE_SHARE"],
            var_name="Type",
            value_name="Share",
        )
        bar_data["Type"] = bar_data["Type"].map({
            "ATTRIBUTED_SHARE": "Attributed",
            "IDLE_SHARE": "Idle",
        })
        bar_data["Share"] = bar_data["Share"].astype(float)

        bar_chart = (
            alt.Chart(bar_data)
            .mark_bar()
            .encode(
                x=alt.X("DAY:O", title="Day", axis=alt.Axis(labelAngle=-45, labelOverlap="greedy")),
                y=alt.Y("Share:Q", title="Share", stack=True, axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, 1])),
                color=alt.Color(
                    "Type:N",
                    scale=alt.Scale(
                        domain=["Attributed", "Idle"],
                        range=[ATTRIBUTED_COLOR, IDLE_COLOR],
                    ),
                    legend=alt.Legend(title="Type"),
                ),
                order=alt.Order("Type:N", sort="ascending"),
                tooltip=[
                    alt.Tooltip("DAY:O", title="Day"),
                    alt.Tooltip("Type:N", title="Type"),
                    alt.Tooltip("Share:Q", title="Share", format=".1%"),
                ],
            )
            .properties(height=400)
        )
        st.altair_chart(bar_chart, width="stretch")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** The daily split between attributed (query-driven) and "
                "idle compute. A high idle share means warehouses are running without executing "
                "queries — pure waste.\n\n"
                "**Actions to reduce cost:**\n"
                "- **Reduce auto_suspend:** Lower the auto-suspend timeout on warehouses with "
                "high idle share. 60 seconds is a good starting point for most workloads.\n"
                "- **Avoid INITIALLY_SUSPENDED = FALSE** unless a warehouse truly needs "
                "instant availability.\n"
                "- If idle share is consistently above 30%, the warehouse is likely over-provisioned "
                "or suspends too slowly.\n"
                "- Use the per-warehouse view below to identify which specific warehouses "
                "contribute the most idle time."
            )

    # --- 3. Line Chart: Credits per Warehouse ---
    with box():
        card_title("Attributed / Idle Credits per Warehouse")
        st.caption(
            "Daily attributed and idle credits for a single warehouse. "
            "Select a warehouse to inspect its usage pattern."
        )

        all_warehouses = sorted(df["WAREHOUSE_NAME"].unique().tolist())
        selected_warehouse = st.selectbox(
            "Warehouse",
            all_warehouses,
            key="line_chart_warehouse",
        )

        wh_df = df[df["WAREHOUSE_NAME"] == selected_warehouse].copy()
        wh_df["DATE_LABEL"] = wh_df["USAGE_DATE"].astype(str)
        wh_df["ATTRIBUTED_CREDITS"] = wh_df["ATTRIBUTED_CREDITS"].astype(float)
        wh_df["IDLE_CREDITS"] = wh_df["IDLE_CREDITS"].astype(float)

        line_data = wh_df.melt(
            id_vars=["DATE_LABEL"],
            value_vars=["ATTRIBUTED_CREDITS", "IDLE_CREDITS"],
            var_name="Metric",
            value_name="Credits",
        )
        line_data["Metric"] = line_data["Metric"].map({
            "ATTRIBUTED_CREDITS": "Attributed Credits",
            "IDLE_CREDITS": "Idle Credits",
        })
        line_data["Credits"] = line_data["Credits"].astype(float)

        line_chart = (
            alt.Chart(line_data)
            .mark_line()
            .encode(
                x=alt.X("DATE_LABEL:T", title="Date"),
                y=alt.Y("Credits:Q", title="Credits"),
                color=alt.Color(
                    "Metric:N",
                    scale=alt.Scale(
                        domain=["Attributed Credits", "Idle Credits"],
                        range=[ATTRIBUTED_COLOR, IDLE_COLOR],
                    ),
                    legend=alt.Legend(title="Metric"),
                ),
                tooltip=[
                    alt.Tooltip("DATE_LABEL:T", title="Date", format="%Y-%m-%d"),
                    alt.Tooltip("Metric:N", title="Metric"),
                    alt.Tooltip("Credits:Q", title="Credits", format=",.2f"),
                ],
            )
            .properties(height=420)
        )
        st.altair_chart(line_chart, width="stretch")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** Attributed vs. idle credits for a single warehouse over "
                "time. This reveals whether a warehouse consistently wastes credits by idling.\n\n"
                "**Actions to reduce cost:**\n"
                "- If idle credits are consistently high relative to attributed credits, "
                "the auto_suspend is too long — reduce it.\n"
                "- If both lines drop to near zero on some days, consider whether the warehouse "
                "can be suspended entirely on those days (e.g. via a task schedule).\n"
                "- If attributed credits spike on specific days, check for inefficient queries "
                "or missing clustering keys that cause full table scans.\n"
                "- Compare the auto_suspend value (shown in the table below) with the actual "
                "idle pattern to find the right balance."
            )

    # --- 4. Table: Average attributed/idle rate per warehouse per month ---
    with box():
        card_title("Average Attributed / Idle Rate per Warehouse per Month")
        st.caption(
            "Average attributed and idle rate per warehouse, grouped by month."
        )

        table_df = df.copy()
        table_df["ATTRIBUTED_SHARE"] = table_df["ATTRIBUTED_SHARE"].astype(float)
        table_df["IDLE_SHARE"] = table_df["IDLE_SHARE"].astype(float)
        table_df["MONTH"] = table_df["BILLING_MONTH"].astype(str).str[:7]

        all_wh = sorted(table_df["WAREHOUSE_NAME"].unique().tolist())
        filter_col1, filter_col2 = st.columns([2, 1])
        with filter_col1:
            selected_wh = st.multiselect(
                "Warehouses",
                all_wh,
                default=[],
                placeholder="All warehouses",
                key="table_warehouse_filter",
            )
        with filter_col2:
            min_share = st.number_input(
                "Min Share of Total %",
                min_value=0.0,
                max_value=100.0,
                value=0.0,
                step=0.5,
                key="table_min_share_filter",
                help="Hide warehouses with a Share of Total below this threshold.",
            )

        table_df["COMPUTE_CREDITS"] = table_df["COMPUTE_CREDITS"].astype(float)

        total_per_month = (
            df.copy()
            .assign(
                COMPUTE_CREDITS=lambda d: d["COMPUTE_CREDITS"].astype(float),
                MONTH=lambda d: d["BILLING_MONTH"].astype(str).str[:7],
            )
            .groupby("MONTH", as_index=False)["COMPUTE_CREDITS"]
            .sum()
            .rename(columns={"COMPUTE_CREDITS": "TOTAL_CREDITS"})
        )

        if selected_wh:
            table_df = table_df[table_df["WAREHOUSE_NAME"].isin(selected_wh)]

        monthly_rates = (
            table_df.groupby(["WAREHOUSE_NAME", "MONTH"], as_index=False)
            .agg({
                "ATTRIBUTED_SHARE": "mean",
                "IDLE_SHARE": "mean",
                "COMPUTE_CREDITS": "sum",
            })
        )
        monthly_rates = monthly_rates.merge(total_per_month, on="MONTH", how="left")
        monthly_rates = monthly_rates.merge(suspend_df, on="WAREHOUSE_NAME", how="left")
        monthly_rates["ATTRIBUTED_PCT"] = monthly_rates["ATTRIBUTED_SHARE"] * 100
        monthly_rates["IDLE_PCT"] = monthly_rates["IDLE_SHARE"] * 100
        monthly_rates["CREDIT_SHARE_PCT"] = (
            monthly_rates["COMPUTE_CREDITS"] / monthly_rates["TOTAL_CREDITS"] * 100
        ).fillna(0)
        monthly_rates = monthly_rates.sort_values(
            ["MONTH", "CREDIT_SHARE_PCT"], ascending=[True, False],
        )

        if min_share > 0:
            monthly_rates = monthly_rates[monthly_rates["CREDIT_SHARE_PCT"] >= min_share]

        st.dataframe(
            monthly_rates,
            width="stretch",
            hide_index=True,
            column_config={
                "WAREHOUSE_NAME": "Warehouse",
                "MONTH": "Month",
                "ATTRIBUTED_SHARE": None,
                "IDLE_SHARE": None,
                "COMPUTE_CREDITS": st.column_config.NumberColumn(
                    "Credits", format="%.2f",
                ),
                "TOTAL_CREDITS": None,
                "ATTRIBUTED_PCT": st.column_config.NumberColumn(
                    "Avg Attributed %", format="%.1f %%",
                ),
                "IDLE_PCT": st.column_config.NumberColumn(
                    "Avg Idle %", format="%.1f %%",
                ),
                "CREDIT_SHARE_PCT": st.column_config.NumberColumn(
                    "Share of Total %", format="%.1f %%",
                ),
                "AUTO_SUSPEND_SECONDS": st.column_config.NumberColumn(
                    "Auto Suspend (sec)", format="%d",
                ),
            },
        )

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** Monthly average idle/attributed rates per warehouse "
                "with their auto_suspend setting. High idle % combined with a high auto_suspend "
                "is a clear optimization target.\n\n"
                "**Actions to reduce cost:**\n"
                "- Warehouses with >40% idle rate and auto_suspend >60s should have their "
                "suspend timeout reduced.\n"
                "- Warehouses with a large Share of Total % and high idle rate give the "
                "biggest savings when optimized.\n"
                "- Compare months: if idle % is increasing, something changed (new jobs, "
                "different scheduling, user behavior).\n"
                "- Consider setting auto_suspend to 60s for most warehouses; use 300s only "
                "when cold-start latency is unacceptable for interactive users."
            )

elif selected_page == "Queuing/Spillage":

    queuing_status = st.empty()
    queuing_progress = st.progress(0)
    try:
        queuing_status.caption("Loading queuing data...")
        queuing_progress.progress(20)
        queuing_overview = get_queuing_overview(months_sql)
        queuing_progress.progress(60)
        queuing_daily = get_queuing_data(months_sql)
        queuing_progress.progress(100)
    finally:
        queuing_status.empty()
        queuing_progress.empty()

    # --- Queuing section ---
    section("Queuing")

    # --- Overview table ---
    with box():
        card_title("Query Queuing Overview per Warehouse")
        st.caption(
            "Total queuing and blocking time per warehouse in seconds. "
            "Sorted by total queued time descending."
        )

        if queuing_overview.empty:
            st.info("No queuing data available for the selected period.")
        else:
            st.dataframe(
                queuing_overview,
                width="stretch",
                hide_index=True,
                column_config={
                    "WAREHOUSE_NAME": "Warehouse",
                    "QUEUED_OVERLOAD_SEC": st.column_config.NumberColumn(
                        "Overload (sec)", format="%.2f",
                    ),
                    "QUEUED_PROVISIONING_SEC": st.column_config.NumberColumn(
                        "Provisioning (sec)", format="%.2f",
                    ),
                    "QUEUED_REPAIR_SEC": st.column_config.NumberColumn(
                        "Repair (sec)", format="%.2f",
                    ),
                    "TRANSACTION_BLOCKED_SEC": st.column_config.NumberColumn(
                        "Blocked (sec)", format="%.2f",
                    ),
                    "TOTAL_QUEUED_SEC": st.column_config.NumberColumn(
                        "Total (sec)", format="%.2f",
                    ),
                },
            )

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** Total time queries spent waiting in queue per warehouse. "
                "Overload means the warehouse was too busy; Provisioning means clusters were "
                "spinning up; Blocked means transaction locks.\n\n"
                "**Actions to reduce cost:**\n"
                "- **High Overload:** The warehouse is undersized or receives too many concurrent "
                "queries. Consider scaling up (larger size) or enabling multi-cluster auto-scaling.\n"
                "- **High Provisioning:** Clusters take time to start. If this is frequent, keep "
                "a minimum cluster count >1 or accept the trade-off vs. idle cost.\n"
                "- **High Blocked:** Queries are waiting on transaction locks. Review concurrent "
                "DML operations and consider separating read/write workloads into different warehouses.\n"
                "- Zero queuing across all types is ideal — it means warehouses are right-sized."
            )

    # --- Line chart per warehouse ---
    with box():
        card_title("Daily Queuing Time per Warehouse")
        st.caption(
            "Queued overload, provisioning, repair and transaction blocked time "
            "in seconds per day for a selected warehouse."
        )

        if queuing_daily.empty:
            st.info("No queuing data available for the selected period.")
        else:
            q_warehouses = sorted([
                w for w in queuing_daily["WAREHOUSE_NAME"].unique().tolist()
                if w is not None
            ])
            selected_q_wh = st.selectbox(
                "Warehouse",
                q_warehouses,
                key="queuing_warehouse",
            )

            q_wh_df = queuing_daily[queuing_daily["WAREHOUSE_NAME"] == selected_q_wh].copy()
            q_wh_df["DAY"] = pd.to_datetime(q_wh_df["USAGE_DATE"])
            for col in ["QUEUED_OVERLOAD_SEC", "QUEUED_PROVISIONING_SEC", "QUEUED_REPAIR_SEC", "TRANSACTION_BLOCKED_SEC"]:
                q_wh_df[col] = q_wh_df[col].astype(float)

            metric_map = {
                "Overload": "QUEUED_OVERLOAD_SEC",
                "Provisioning": "QUEUED_PROVISIONING_SEC",
                "Repair": "QUEUED_REPAIR_SEC",
                "Blocked": "TRANSACTION_BLOCKED_SEC",
            }
            cb_cols = st.columns(4)
            show_overload = cb_cols[0].checkbox("Overload", value=True, key="q_cb_overload")
            show_provisioning = cb_cols[1].checkbox("Provisioning", value=True, key="q_cb_provisioning")
            show_repair = cb_cols[2].checkbox("Repair", value=True, key="q_cb_repair")
            show_blocked = cb_cols[3].checkbox("Blocked", value=True, key="q_cb_blocked")

            active_metrics = []
            if show_overload:
                active_metrics.append("Overload")
            if show_provisioning:
                active_metrics.append("Provisioning")
            if show_repair:
                active_metrics.append("Repair")
            if show_blocked:
                active_metrics.append("Blocked")

            if not active_metrics:
                st.info("Select at least one queue type.")
            else:
                active_cols = [metric_map[m] for m in active_metrics]
                q_line_data = q_wh_df.melt(
                    id_vars=["DAY"],
                    value_vars=active_cols,
                    var_name="Metric",
                    value_name="Seconds",
                )
                q_line_data["Metric"] = q_line_data["Metric"].map({
                    "QUEUED_OVERLOAD_SEC": "Overload",
                    "QUEUED_PROVISIONING_SEC": "Provisioning",
                    "QUEUED_REPAIR_SEC": "Repair",
                    "TRANSACTION_BLOCKED_SEC": "Blocked",
                })

                color_map = {
                    "Overload": PRIMARY,
                    "Provisioning": "#B87A00",
                    "Repair": "#5B5BD6",
                    "Blocked": ACCENT,
                }

                q_chart = (
                    alt.Chart(q_line_data)
                    .mark_line()
                    .encode(
                        x=alt.X("DAY:T", title="Day"),
                        y=alt.Y("Seconds:Q", title="Seconds"),
                        color=alt.Color(
                            "Metric:N",
                            scale=alt.Scale(
                                domain=active_metrics,
                                range=[color_map[m] for m in active_metrics],
                            ),
                            legend=alt.Legend(title="Queue Type"),
                        ),
                        tooltip=[
                            alt.Tooltip("DAY:T", title="Day", format="%Y-%m-%d"),
                            alt.Tooltip("Metric:N", title="Type"),
                            alt.Tooltip("Seconds:Q", title="Seconds", format=",.2f"),
                        ],
                    )
                    .properties(height=420)
                )
                st.altair_chart(q_chart, width="stretch")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** Daily queuing time breakdown for a single warehouse. "
                "Persistent queuing means queries are waiting instead of executing.\n\n"
                "**Actions to reduce cost:**\n"
                "- **Overload spikes:** The warehouse hit its concurrency limit. Enable "
                "multi-cluster auto-scaling (increase MAX_CLUSTER_COUNT) or move some "
                "workloads to a separate warehouse.\n"
                "- **Provisioning spikes:** New clusters are being added but take time. "
                "This is normal for auto-scaling but excessive spikes mean workloads are "
                "too bursty — consider pre-warming or a higher MIN_CLUSTER_COUNT.\n"
                "- **Transaction blocked:** Long-running DML holds locks. Separate ETL/write "
                "warehouses from read/analytics warehouses.\n"
                "- If all metrics are near zero, the warehouse is well-sized for its workload."
            )

    # --- Spillage section ---
    section("Spillage")

    with box():
        card_title("Bytes Spilled per Query")
        st.caption(
            "Queries that spilled to remote storage, grouped by parameterized hash. "
            "Sorted by attributed credits descending."
        )

        spill_status = st.empty()
        spill_progress = st.progress(0)
        try:
            spill_status.caption("Loading spill data...")
            spill_progress.progress(30)
            spill_df = get_bytes_spilled(months_sql)
            spill_progress.progress(100)
        finally:
            spill_status.empty()
            spill_progress.empty()

        if spill_df.empty:
            st.info("No queries with remote spill in the selected period.")
        else:
            st.dataframe(
                spill_df,
                width="stretch",
                hide_index=True,
                column_config={
                    "BILLING_MONTH": "Month",
                    "WAREHOUSE_NAME": "Warehouse",
                    "QUERY_PARAMETERIZED_HASH": "Query Hash",
                    "RUNS": st.column_config.NumberColumn("Runs", format="%d"),
                    "REMOTE_SPILL_GB": st.column_config.NumberColumn(
                        "Remote Spill (GB)", format="%.2f",
                    ),
                    "CREDITS": st.column_config.NumberColumn(
                        "Credits", format="%.2f",
                    ),
                },
            )

        with st.expander("Look up query by hash"):
            hash_input = st.text_input(
                "Paste a query_parameterized_hash",
                key="query_hash_lookup",
                placeholder="e.g. abc123def456...",
            )
            if hash_input.strip():
                with st.spinner("Loading query text..."):
                    lookup_df = run(
                        "SELECT DISTINCT query_text "
                        "FROM snowflake.account_usage.query_history "
                        "WHERE query_parameterized_hash = '"
                        + hash_input.strip().replace("'", "''")
                        + "' LIMIT 1"
                    )
                if lookup_df.empty:
                    st.warning("No queries found for this hash.")
                else:
                    st.code(lookup_df.iloc[0]["QUERY_TEXT"], language="sql")

        with st.expander("How to interpret & reduce costs"):
            st.caption(
                "**What this shows:** Queries that spilled data to remote storage, ranked by "
                "credited compute cost. Spilling means the warehouse ran out of local memory/disk "
                "and had to use slower remote storage.\n\n"
                "**Actions to reduce cost:**\n"
                "- **Top spilling queries** are prime optimization targets — they use more credits "
                "than necessary because of the spill overhead.\n"
                "- Try a larger warehouse size for these queries (more local cache/memory).\n"
                "- Review query logic: large JOINs, CROSS JOINs, or missing filters can cause "
                "excessive intermediate data.\n"
                "- Add clustering keys on frequently filtered columns to reduce data scanned.\n"
                "- Use the 'Look up query by hash' to see the actual SQL and identify optimization "
                "opportunities."
            )

elif selected_page == "Data Catalog":

    section("Data Catalog", "Terminology used in this dashboard.")

    GLOSSARY = {
        "Compute & Credits": [
            ("Credit", "Snowflake's unit of compute consumption. Warehouses consume credits per "
             "second while running (60-second minimum each time they resume)."),
            ("Warehouse", "A virtual compute cluster that executes queries. Billed only while "
             "running."),
            ("Auto-suspend", "Seconds of inactivity after which a warehouse suspends itself. "
             "Long values increase idle credits & very short values increase cold starts."),
        ],
        "Attribution": [
            ("Attributed Credits", "Share of compute credits Snowflake assigns to the queries that "
             "ran on the warehouse."),
            ("Idle Credits", "Compute credits not attributed to any query: Compute Credits minus "
             "Attributed Credits. Mostly time the warehouse was running without work, e.g. "
             "waiting for auto-suspend."),
            ("Attributed / Idle Rate", "Attributed or idle credits divided by compute credits. "
             "A high idle rate indicates paid but unused capacity."),
        ],
        "Queuing": [
            ("Queued Overload", "Time a query waited because the warehouse was busy with other "
             "queries."),
            ("Queued Provisioning", "Time a query waited for compute to be provisioned, e.g. "
             "while a warehouse resumes or scales up."),
            ("Queued Repair", "Time a query waited while Snowflake repaired compute resources. "
             "Rare and not controllable by the user."),
            ("Transaction Blocked", "Time a query waited for locks held by concurrent DML or "
             "transactions."),
        ],
        "Spillage": [
            ("Spilling", "When a query's intermediate data no longer fits in warehouse memory, "
             "Snowflake writes it to disk."),
            ("Local Spill", "Spill to the warehouse's local storage. Slows queries moderately."),
            ("Remote Spill", "Spill to remote (cloud) storage once local storage is full. Much "
             "slower and a strong signal for a larger warehouse or query rewrite."),
            ("Query Parameterized Hash", "Hash of the query text with literals removed, so "
             "repeated runs of the same query shape group together."),
        ],
    }

    for group, terms in GLOSSARY.items():
        with box():
            card_title(group)
            st.markdown("\n".join(f"- **{term}**: {text}" for term, text in terms))
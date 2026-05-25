"""
消耗数据仪表盘 - 以团队 & K框为核心维度的分析看板
默认读取 Parquet 文件（秒级加载），支持上传 Excel 更新数据。
"""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
from datetime import datetime
import io

# ── Page Config (must be first st call) ───────────────────
st.set_page_config(
    page_title="消耗数据仪表盘",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS Tweaks ───────────────────────────────────────────
st.markdown(
    """
<style>
    [data-testid="stMetricValue"] { font-size: 1.8rem; font-weight: 700; }
    [data-testid="stMetricDelta"]  { font-size: 0.95rem; }
    .block-container  { padding-top: 1.5rem; }
</style>
""",
    unsafe_allow_html=True,
)

# ── Paths ────────────────────────────────────────────────
BASE = Path(__file__).resolve().parent
PARQUET_PATH = BASE / "data.parquet"
DEFAULT_EXCEL = BASE.parent / "powerbi消耗明细.xlsx"


# ── Data Loading ─────────────────────────────────────────


@st.cache_data(ttl=3600)
def load_excel_to_df(excel_bytes: bytes) -> pd.DataFrame:
    """Load Excel bytes → DataFrame — cached so repeat uploads of same file are instant."""
    df = pd.read_excel(io.BytesIO(excel_bytes), sheet_name=0)
    df.columns = df.columns.str.strip()
    df["日期"] = pd.to_datetime(df["日期"])
    for c in ["团队", "K框", "季度", "省份", "直客/渠道", "是否代运营", "一级行业", "账户名称"]:
        if c in df.columns:
            df[c] = df[c].astype(str)
    return df


@st.cache_data(ttl=3600)
def load_parquet_df(path: str) -> pd.DataFrame:
    """Load Parquet file — near-instant for repeat runs."""
    return pd.read_parquet(path)


# ── Helpers ──────────────────────────────────────────────


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    if st.session_state.get("filter_team"):
        m &= df["团队"].isin(st.session_state["filter_team"])
    if st.session_state.get("filter_kframe"):
        m &= df["K框"].isin(st.session_state["filter_kframe"])
    if st.session_state.get("filter_quarter"):
        m &= df["季度"].isin(st.session_state["filter_quarter"])
    if st.session_state.get("filter_province"):
        m &= df["省份"].isin(st.session_state["filter_province"])
    if st.session_state.get("filter_channel"):
        m &= df["直客/渠道"].isin(st.session_state["filter_channel"])
    if st.session_state.get("filter_agency"):
        m &= df["是否代运营"].isin(st.session_state["filter_agency"])
    if st.session_state.get("filter_date"):
        d0, d1 = st.session_state["filter_date"]
        m &= (df["日期"] >= pd.Timestamp(d0)) & (df["日期"] <= pd.Timestamp(d1))
    return df[m]


# ══════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════

# ── Sidebar: Data Source ─────────────────────────────────

st.sidebar.header("📁 数据源")

uploaded = st.sidebar.file_uploader(
    "上传 Excel 更新数据（可选）",
    type=["xlsx", "xls"],
    help=f"上传后自动保存为 Parquet，下次打开秒加载",
)

if uploaded is not None:
    with st.sidebar:
        with st.spinner("正在解析 Excel..."):
            excel_bytes = uploaded.read()
            df_raw = load_excel_to_df(excel_bytes)
            # Persist as parquet so next load is fast
            df_raw.to_parquet(PARQUET_PATH, index=False)
            st.success(f"已加载并保存，{len(df_raw):,} 行")
elif PARQUET_PATH.exists():
    df_raw = load_parquet_df(str(PARQUET_PATH))
    st.sidebar.caption(f"📄 data.parquet  |  {PARQUET_PATH.stat().st_size / 1024:.0f} KB")
elif DEFAULT_EXCEL.exists():
    with st.sidebar:
        with st.spinner("首次加载，正在转换 Excel → Parquet..."):
            df_raw = pd.read_excel(DEFAULT_EXCEL, sheet_name=0)
            df_raw.columns = df_raw.columns.str.strip()
            df_raw["日期"] = pd.to_datetime(df_raw["日期"])
            for c in ["团队", "K框", "季度", "省份", "直客/渠道", "是否代运营", "一级行业", "账户名称"]:
                if c in df_raw.columns:
                    df_raw[c] = df_raw[c].astype(str)
            df_raw.to_parquet(PARQUET_PATH, index=False)
            st.success(f"转换完成，下次秒开！")
else:
    st.sidebar.error("未找到数据文件，请上传 Excel。")
    st.stop()

# ── Sidebar: Global Filters ──────────────────────────────

st.sidebar.header("🔍 全局筛选")

with st.sidebar.expander("📅 日期范围", expanded=True):
    d_min = df_raw["日期"].min().date()
    d_max = df_raw["日期"].max().date()
    st.date_input("选择日期", value=(d_min, d_max), key="filter_date")

with st.sidebar.expander("👥 团队 & K框", expanded=True):
    teams = sorted(df_raw["团队"].unique())
    st.multiselect("团队", teams, default=teams, key="filter_team")
    kframes = sorted(df_raw["K框"].unique())
    st.multiselect("K框", kframes, default=kframes, key="filter_kframe")

with st.sidebar.expander("📋 其他维度", expanded=False):
    st.multiselect("季度", sorted(df_raw["季度"].unique()), default=sorted(df_raw["季度"].unique()), key="filter_quarter")
    st.multiselect("省份", sorted(df_raw["省份"].unique()), default=sorted(df_raw["省份"].unique()), key="filter_province")
    st.multiselect("直客/渠道", sorted(df_raw["直客/渠道"].unique()), default=sorted(df_raw["直客/渠道"].unique()), key="filter_channel")
    st.multiselect("是否代运营", sorted(df_raw["是否代运营"].unique()), default=sorted(df_raw["是否代运营"].unique()), key="filter_agency")

if st.sidebar.button("🔄 重置筛选", use_container_width=True):
    for k in list(st.session_state.keys()):
        if k.startswith("filter_"):
            del st.session_state[k]
    st.rerun()

st.sidebar.divider()
st.sidebar.caption(f"原始 {len(df_raw):,} 行  |  {datetime.now().strftime('%H:%M:%S')}")

# ── Apply Filters ────────────────────────────────────────

df = apply_filters(df_raw)

if df.empty:
    st.warning("筛选后无数据，请调整筛选条件。")
    st.stop()

# ── Unit Conversion ─────────────────────────────────────
df["消耗_万"] = df["消耗"] / 10000
df["吐点_万"] = df["吐点"] / 10000

# ── Derived KPIs ─────────────────────────────────────────

total_spend = df["消耗_万"].sum()
total_tudian = df["吐点_万"].sum()
total_days = df["日期"].nunique()
daily_avg_wan = total_spend / total_days if total_days else 0
total_accounts = df["账户名称"].nunique()
n_teams = df["团队"].nunique()
n_kframes = df["K框"].nunique()

# ══════════════════════════════════════════════════════════
# TITLE
# ══════════════════════════════════════════════════════════

st.title("📊 消耗数据仪表盘")
st.caption(f"核心维度：团队 × K框  |  数据范围：{d_min} ~ {d_max}  |  筛选后：{len(df):,} 行")

# ══════════════════════════════════════════════════════════
# TABS
# ══════════════════════════════════════════════════════════

t1, t2, t3, t4 = st.tabs(["📈 总览", "🎯 核心分析 · 团队 × K框", "📅 趋势 & 多维分析", "📋 数据明细"])

# ─────────────── TAB 1: OVERVIEW ─────────────────────────
with t1:
    # KPI cards
    st.subheader("关键指标")
    cols = st.columns(7)
    cols[0].metric("总消耗（万）", f"{total_spend:,.2f}")
    cols[1].metric("日均消耗（万）", f"{daily_avg_wan:,.2f}")
    cols[2].metric("总吐点（万）", f"{total_tudian:,.2f}")
    cols[3].metric("运营天数", f"{total_days:,.0f}")
    cols[4].metric("账户数", f"{total_accounts:,.0f}")
    cols[5].metric("团队数", f"{n_teams}")
    cols[6].metric("K框数", f"{n_kframes}")

    st.divider()

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("团队消耗占比")
        team_data = df.groupby("团队")["消耗_万"].sum().reset_index().sort_values("消耗_万", ascending=True)
        fig = px.pie(team_data, values="消耗_万", names="团队", hole=0.45, color="团队",
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_traces(textinfo="percent+label", textposition="outside")
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=380)
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.subheader("K框消耗占比")
        kf_data = df.groupby("K框")["消耗_万"].sum().reset_index().sort_values("消耗_万", ascending=True)
        fig = px.pie(kf_data, values="消耗_万", names="K框", hole=0.45, color="K框",
                     color_discrete_sequence=px.colors.qualitative.Pastel)
        fig.update_traces(textinfo="percent+label", textposition="outside")
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=380)
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("季度消耗对比")
    q_data = df.groupby(["季度", "团队"])["消耗_万"].sum().reset_index()
    fig = px.bar(q_data, x="季度", y="消耗_万", color="团队", barmode="group", text_auto=".2f",
                 color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=400,
                      yaxis_title="消耗（万）")
    st.plotly_chart(fig, use_container_width=True)

# ─────────────── TAB 2: CORE ─────────────────────────────
with t2:
    st.subheader("团队 × K框 · 交叉分析")

    pivot = pd.pivot_table(df, values="消耗_万", index="团队", columns="K框", aggfunc="sum", fill_value=0)

    c1, c2 = st.columns([3, 2])
    with c1:
        st.write("**消耗矩阵（热力图·万）**")
        fig = px.imshow(pivot, text_auto=".2f", aspect="auto", color_continuous_scale="Blues")
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=450)
        st.plotly_chart(fig, use_container_width=True)
        with st.expander("📊 查看数据表"):
            st.dataframe(pivot.style.format("{:,.2f}").background_gradient(cmap="Blues", axis=None),
                         use_container_width=True)

    with c2:
        st.write("**Top 15 团队-K框组合**")
        combo = df.groupby(["团队", "K框"])["消耗_万"].sum().reset_index()
        combo["组合"] = combo["团队"] + " · " + combo["K框"]
        combo = combo.sort_values("消耗_万", ascending=False).head(15)
        fig = px.bar(combo, x="消耗_万", y="组合", orientation="h", color="团队", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=450,
                          yaxis=dict(categoryorder="total ascending"),
                          xaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

    st.divider()

    c3, c4 = st.columns(2)
    with c3:
        st.write("**各团队 K框分布**")
        team_kf = df.groupby(["团队", "K框"])["消耗_万"].sum().reset_index()
        fig = px.bar(team_kf, x="团队", y="消耗_万", color="K框", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Pastel)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=400,
                          yaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

    with c4:
        st.write("**各K框 团队分布**")
        kf_team = df.groupby(["K框", "团队"])["消耗_万"].sum().reset_index()
        fig = px.bar(kf_team, x="K框", y="消耗_万", color="团队", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=400,
                          yaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("团队 × K框 · 吐点分析（万）")
    tudian_pivot = pd.pivot_table(df, values="吐点_万", index="团队", columns="K框", aggfunc="sum", fill_value=0)
    fig = px.imshow(tudian_pivot, text_auto=".2f", aspect="auto", color_continuous_scale="Greens")
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=400)
    st.plotly_chart(fig, use_container_width=True)

# ─────────────── TAB 3: TRENDS & MULTI-DIM ───────────────
with t3:
    trend_dim = st.radio("趋势分组", ["团队", "K框", "全部（不分组）"], horizontal=True, key="trend_dim")

    st.subheader("每日消耗趋势（万）")
    if trend_dim == "全部（不分组）":
        daily = df.groupby("日期")["消耗_万"].sum().reset_index()
        fig = px.line(daily, x="日期", y="消耗_万", markers=True, line_shape="spline")
    else:
        daily = df.groupby(["日期", trend_dim])["消耗_万"].sum().reset_index()
        fig = px.line(daily, x="日期", y="消耗_万", color=trend_dim, markers=True, line_shape="spline",
                      color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_traces(line=dict(width=2.5), marker=dict(size=5))
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=420,
                      yaxis_title="消耗（万）")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("每日吐点趋势（万）")
    if trend_dim == "全部（不分组）":
        daily_td = df.groupby("日期")["吐点_万"].sum().reset_index()
        fig = px.area(daily_td, x="日期", y="吐点_万", line_shape="spline")
    else:
        daily_td = df.groupby(["日期", trend_dim])["吐点_万"].sum().reset_index()
        fig = px.area(daily_td, x="日期", y="吐点_万", color=trend_dim, line_shape="spline",
                      color_discrete_sequence=px.colors.qualitative.Set2)
    fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=400,
                      yaxis_title="吐点（万）")
    st.plotly_chart(fig, use_container_width=True)

    st.divider()
    st.subheader("多维分析")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.write("**一级行业消耗 Top 15**")
        industry = df.groupby("一级行业")["消耗_万"].sum().reset_index()
        industry = industry.sort_values("消耗_万", ascending=True).tail(15)
        fig = px.bar(industry, x="消耗_万", y="一级行业", orientation="h", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Pastel)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=420,
                          xaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.write("**省份消耗分布**")
        prov = df.groupby("省份")["消耗_万"].sum().reset_index()
        fig = px.pie(prov, values="消耗_万", names="省份", hole=0.5,
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_traces(textinfo="percent+label")
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=420)
        st.plotly_chart(fig, use_container_width=True)

    with c3:
        st.write("**直客/渠道 消耗对比**")
        ch = df.groupby("直客/渠道")["消耗_万"].sum().reset_index()
        fig = px.pie(ch, values="消耗_万", names="直客/渠道", hole=0.5,
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_traces(textinfo="percent+label")
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=420)
        st.plotly_chart(fig, use_container_width=True)

    c4, c5 = st.columns(2)
    with c4:
        st.write("**是否代运营 消耗对比**")
        agency = df.groupby("是否代运营")["消耗_万"].sum().reset_index()
        fig = px.bar(agency, x="是否代运营", y="消耗_万", color="是否代运营", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=350, showlegend=False,
                          yaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

    with c5:
        st.write("**省份 × 团队 消耗对比**")
        prov_team = df.groupby(["省份", "团队"])["消耗_万"].sum().reset_index()
        fig = px.bar(prov_team, x="省份", y="消耗_万", color="团队", barmode="group", text_auto=".2f",
                     color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=350,
                          yaxis_title="消耗（万）")
        st.plotly_chart(fig, use_container_width=True)

# ─────────────── TAB 4: DATA ─────────────────────────────
with t4:
    st.subheader("数据明细表")

    with st.expander("🔎 表内搜索 & 列筛选", expanded=True):
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            search_term = st.text_input("搜索关键词（匹配账户/行业）", key="tbl_search")
        with fc2:
            tbl_cols = st.multiselect("显示列", options=list(df.columns),
                                      default=list(df.columns), key="tbl_cols")
        with fc3:
            sort_col = st.selectbox("排序依据", options=["消耗_万", "吐点_万", "日期"], key="tbl_sort")

    tbl = df[tbl_cols].copy()
    if search_term:
        mask = pd.Series(False, index=tbl.index)
        for c in tbl.select_dtypes(include="object").columns:
            mask |= tbl[c].str.contains(search_term, case=False, na=False)
        tbl = tbl[mask]
    tbl = tbl.sort_values(sort_col, ascending=False)

    st.dataframe(tbl, use_container_width=True, height=600, hide_index=True)

    csv = tbl.to_csv(index=False).encode("utf-8-sig")
    st.download_button("📥 下载筛选数据 (CSV)", data=csv,
                       file_name=f"消耗明细_{datetime.now().strftime('%Y%m%d')}.csv",
                       mime="text/csv", use_container_width=True)

    st.divider()
    st.subheader("快速聚合")
    agg_dim = st.selectbox("聚合维度", ["团队", "K框", "季度", "省份", "一级行业", "直客/渠道", "是否代运营"], key="agg_dim")
    agg = df.groupby(agg_dim).agg(
        消耗_万=("消耗_万", "sum"), 吐点_万=("吐点_万", "sum"),
        账户数=("账户名称", "nunique"),
        日均消耗_万=("消耗_万", lambda x: x.sum() / max(df["日期"].nunique(), 1)),
    ).reset_index().sort_values("消耗_万", ascending=False)
    st.dataframe(agg.style.format({"消耗_万": "{:,.2f}", "吐点_万": "{:,.2f}", "日均消耗_万": "{:,.2f}"}),
                 use_container_width=True, hide_index=True)

# ── Footer ───────────────────────────────────────────────
st.divider()
st.caption(f"🕐 数据更新：{datetime.now().strftime('%Y-%m-%d %H:%M')}  |  原始：{len(df_raw):,} 行  →  筛选：{len(df):,} 行")

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import re
import os
import json
from datetime import datetime

# ─── CONFIG ──────────────────────────────────────────────────────────────────

st.set_page_config(page_title="DFS Results Analyzer", page_icon="⚡", layout="wide")

DATA_FILE = "dfs_stored_data.parquet"

SPORT_LABELS = {
    "NFL": "NFL", "NBA": "NBA", "MLB": "MLB", "NHL": "NHL", "GOLF": "Golf",
    "CFB": "College FB", "CBB": "College BB", "MMA": "MMA", "SOC": "Soccer",
    "TEN": "Tennis", "NAS": "NASCAR", "F1": "F1", "UFL": "UFL",
    "COD": "Call of Duty", "CS": "Counter-Strike", "WNBA": "WNBA"
}

SPORT_COLORS = {
    "NFL": "#013369", "NBA": "#C9082A", "MLB": "#002D72", "NHL": "#1b1b1b",
    "GOLF": "#006747", "CFB": "#7B2D26", "CBB": "#FF6600", "MMA": "#D20A0A",
    "SOC": "#37003C", "TEN": "#4E9A06", "NAS": "#FFC72C", "F1": "#E10600",
    "UFL": "#0033A0", "COD": "#5C913B", "CS": "#DE9B35", "WNBA": "#FF6600"
}

GREEN = "#00d632"
RED = "#ff4444"
BG = "#0e1015"
CARD_BG = "#12141a"
BORDER = "#1a1d23"

# ─── STYLING ─────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=Space+Grotesk:wght@400;500;600;700&display=swap');
    
    .stApp { background-color: #0e1015; }
    
    section[data-testid="stSidebar"] {
        background-color: #12141a;
        border-right: 1px solid #1a1d23;
    }
    
    .stApp header { background-color: #0e1015 !important; }
    
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Space Grotesk', sans-serif !important;
        color: #ffffff !important;
    }
    
    p, li, span, div { color: #e0e0e0; }
    
    .metric-card {
        background: linear-gradient(135deg, #1a1d23 0%, #15171c 100%);
        border: 1px solid #2a2d35;
        border-radius: 12px;
        padding: 18px 20px;
    }
    .metric-label {
        font-size: 11px; color: #666;
        text-transform: uppercase; letter-spacing: 1.5px;
        margin-bottom: 4px;
    }
    .metric-value {
        font-size: 28px; font-weight: 700;
        font-family: 'JetBrains Mono', monospace;
    }
    .metric-sub { font-size: 12px; color: #555; margin-top: 2px; }
    .pos { color: #00d632; }
    .neg { color: #ff4444; }
    
    .chart-container {
        background: #12141a;
        border: 1px solid #1a1d23;
        border-radius: 12px;
        padding: 20px;
    }
    
    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, #1a1d23 0%, #15171c 100%);
        border: 1px solid #2a2d35;
        border-radius: 12px;
        padding: 16px;
    }
    div[data-testid="stMetric"] label { color: #666 !important; font-size: 12px !important; text-transform: uppercase; letter-spacing: 1px; }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] { font-family: 'JetBrains Mono', monospace !important; color: #fff !important; }
    
    div[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }
    
    .stTabs [data-baseweb="tab-list"] { gap: 0; background: transparent; border-bottom: 1px solid #1a1d23; }
    .stTabs [data-baseweb="tab"] {
        background: transparent; color: #666; border: none;
        border-bottom: 2px solid transparent; padding: 12px 24px; font-weight: 500;
    }
    .stTabs [aria-selected="true"] { color: #fff !important; border-bottom: 2px solid #00d632 !important; background: transparent !important; }
    
    .stMultiSelect > div, .stSelectbox > div { background: #1a1d23; }
    
    div[data-testid="stExpander"] {
        background: #12141a; border: 1px solid #1a1d23; border-radius: 12px;
    }
    
    .opponent-card {
        background: #1a1d23; border: 1px solid #2a2d35; border-radius: 8px;
        padding: 12px 16px; margin-bottom: 8px; transition: all 0.2s;
    }
    .opponent-card:hover { border-color: #00d632; }
</style>
""", unsafe_allow_html=True)

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def parse_money(s):
    if pd.isna(s) or s == "":
        return 0.0
    return float(str(s).replace("$", "").replace(",", ""))

def fmt(n):
    if n is None:
        return "$0.00"
    prefix = "-" if n < 0 else ""
    return f"{prefix}${abs(n):,.2f}"

def pct(n):
    return f"{n*100:.1f}%"

def color_val(n):
    return GREEN if n >= 0 else RED

def classify_contest(entries, places_paid):
    if entries == 2:
        return "H2H"
    if entries > 2 and places_paid / entries >= 0.35:
        return "Cash"
    return "GPP"

USERNAME = "MightyWombats"

def extract_opponent(entry_name):
    m = re.search(r'(\S+)\s+vs\.\s+(\S+)', str(entry_name))
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    b = re.sub(r'\s*\(.*$', '', b)
    if a == USERNAME:
        return b
    if b == USERNAME:
        return a
    return None

def metric_html(label, value, color="#fff", sub=""):
    sub_html = f'<div class="metric-sub">{sub}</div>' if sub else ""
    return f'''
    <div class="metric-card">
        <div class="metric-label">{label}</div>
        <div class="metric-value" style="color:{color}">{value}</div>
        {sub_html}
    </div>
    '''

def make_plotly_layout(title="", height=350):
    return dict(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="JetBrains Mono, monospace", color="#888"),
        title=dict(text=title, font=dict(family="Space Grotesk, sans-serif", color="#fff", size=16)),
        height=height,
        margin=dict(l=60, r=20, t=50, b=60),
        xaxis=dict(gridcolor="#1a1d23", zerolinecolor="#333"),
        yaxis=dict(gridcolor="#1a1d23", zerolinecolor="#333"),
        hoverlabel=dict(bgcolor="#1a1d23", bordercolor="#2a2d35", font=dict(color="#e0e0e0")),
    )

# ─── DATA LOADING / STORAGE ─────────────────────────────────────────────────

@st.cache_data
def process_csv(uploaded_bytes):
    df = pd.read_csv(uploaded_bytes)
    df["fee"] = df["Entry_Fee"].apply(parse_money)
    df["winnings"] = df["Winnings_Non_Ticket"].apply(parse_money) + df["Winnings_Ticket"].apply(parse_money)
    df["net"] = df["winnings"] - df["fee"]
    df["prize_pool"] = df["Prize_Pool"].apply(parse_money)
    df["entries"] = pd.to_numeric(df["Contest_Entries"], errors="coerce").fillna(0).astype(int)
    df["places_paid"] = pd.to_numeric(df["Places_Paid"], errors="coerce").fillna(0).astype(int)
    df["date"] = pd.to_datetime(df["Contest_Date_EST"]).dt.date
    df["contest_class"] = df.apply(lambda r: classify_contest(r["entries"], r["places_paid"]), axis=1)
    df["opponent"] = df.apply(lambda r: extract_opponent(r["Entry"]) if r["entries"] == 2 else None, axis=1)
    df["sport_label"] = df["Sport"].map(SPORT_LABELS).fillna(df["Sport"])
    return df

def load_stored_data():
    if os.path.exists(DATA_FILE):
        return pd.read_parquet(DATA_FILE)
    return None

def save_data(df):
    df.to_parquet(DATA_FILE, index=False)

def merge_data(existing, new_df):
    if existing is None or len(existing) == 0:
        return new_df
    key_cols = ["Sport", "Entry_Fee", "Points", "Contest_Date_EST", "Entry"]
    existing_keys = set(existing[key_cols].astype(str).agg("|".join, axis=1))
    mask = ~new_df[key_cols].astype(str).agg("|".join, axis=1).isin(existing_keys)
    new_rows = new_df[mask]
    if len(new_rows) == 0:
        return existing
    return pd.concat([existing, new_rows], ignore_index=True)

# ─── INIT STATE ──────────────────────────────────────────────────────────────

if "data" not in st.session_state:
    stored = load_stored_data()
    st.session_state.data = stored

# ─── SIDEBAR ─────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("## ⚡ DFS Analyzer")
    st.markdown("---")

    uploaded = st.file_uploader("Upload DraftKings CSV", type=["csv"], help="DraftKings → My Contests → Export History")
    if uploaded:
        with st.spinner("Processing CSV..."):
            new_df = process_csv(uploaded)
            merged = merge_data(st.session_state.data, new_df)
            save_data(merged)
            st.session_state.data = merged
            st.success(f"✅ {len(merged):,} total entries ({len(new_df):,} in upload)")

    if st.session_state.data is not None and len(st.session_state.data) > 0:
        df = st.session_state.data
        st.markdown(f"**{len(df):,}** entries loaded")
        st.markdown("---")

        # Filters
        st.markdown("### Filters")

        all_sports = sorted(df["Sport"].unique())
        sel_sports = st.multiselect("Sports", all_sports, default=all_sports,
                                     format_func=lambda x: SPORT_LABELS.get(x, x))

        all_game_types = sorted(df["Game_Type"].unique())
        sel_game_types = st.multiselect("Game Types", all_game_types, default=all_game_types)

        sel_classes = st.multiselect("Contest Class", ["H2H", "Cash", "GPP"], default=["H2H", "Cash", "GPP"])

        include_bestball = st.toggle("Include Best Ball", value=True)

        date_min = df["date"].min()
        date_max = df["date"].max()
        date_range = st.date_input("Date Range", value=(date_min, date_max), min_value=date_min, max_value=date_max)

        st.markdown("---")
        if st.button("🗑️ Clear All Data", use_container_width=True):
            if os.path.exists(DATA_FILE):
                os.remove(DATA_FILE)
            st.session_state.data = None
            st.rerun()
    else:
        df = None
        sel_sports = []
        sel_game_types = []
        sel_classes = []
        date_range = (None, None)
        include_bestball = True

# ─── MAIN ────────────────────────────────────────────────────────────────────

if df is None or len(df) == 0:
    st.markdown("<br>" * 5, unsafe_allow_html=True)
    col = st.columns([1, 2, 1])[1]
    with col:
        st.markdown("""
        <div style="text-align:center; padding: 60px 0;">
            <div style="font-size:64px; margin-bottom:16px; opacity:0.3">📊</div>
            <div style="font-size:20px; color:#555; margin-bottom:8px">Upload your DraftKings contest history CSV</div>
            <div style="font-size:14px; color:#444">DraftKings → My Contests → Export History</div>
        </div>
        """, unsafe_allow_html=True)
    st.stop()

# Apply filters
filt = df.copy()
filt = filt[filt["Sport"].isin(sel_sports)]
filt = filt[filt["Game_Type"].isin(sel_game_types)]
filt = filt[filt["contest_class"].isin(sel_classes)]
if not include_bestball:
    filt = filt[~filt["Game_Type"].str.contains("Best Ball", case=False, na=False)]
if len(date_range) == 2 and date_range[0] and date_range[1]:
    filt = filt[(filt["date"] >= date_range[0]) & (filt["date"] <= date_range[1])]

# Summary stats
total_fee = filt["fee"].sum()
total_win = filt["winnings"].sum()
net = total_win - total_fee
win_count = (filt["net"] > 0).sum()
total_count = len(filt)
win_rate = win_count / total_count if total_count > 0 else 0
roi = net / total_fee if total_fee > 0 else 0
avg_entry = total_fee / total_count if total_count > 0 else 0

# ─── SUMMARY CARDS ───────────────────────────────────────────────────────────

cols = st.columns(5)
cols[0].markdown(metric_html("Total Entries", f"{total_count:,}", sub=f"Avg {fmt(avg_entry)} per entry"), unsafe_allow_html=True)
cols[1].markdown(metric_html("Total Wagered", fmt(total_fee)), unsafe_allow_html=True)
cols[2].markdown(metric_html("Total Won", fmt(total_win)), unsafe_allow_html=True)
cols[3].markdown(metric_html("Net P/L", fmt(net), color=color_val(net), sub=f"ROI: {pct(roi)}"), unsafe_allow_html=True)
cols[4].markdown(metric_html("Win Rate", pct(win_rate), sub=f"{win_count:,} wins of {total_count:,}"), unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ─── TABS ────────────────────────────────────────────────────────────────────

tab_dash, tab_sport, tab_type, tab_h2h, tab_graph = st.tabs(["📊 Dashboard", "🏈 By Sport", "🎯 By Contest Type", "⚔️ Head to Head", "📈 Results Over Time"])

# ═══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════════

with tab_dash:
    c1, c2 = st.columns(2)

    # P/L by Class
    with c1:
        class_agg = filt.groupby("contest_class").agg(
            fee=("fee", "sum"), winnings=("winnings", "sum"), count=("net", "count")
        ).reset_index()
        class_agg["net"] = class_agg["winnings"] - class_agg["fee"]
        class_agg["color"] = class_agg["net"].apply(lambda x: GREEN if x >= 0 else RED)

        fig = go.Figure(go.Bar(
            y=class_agg["contest_class"], x=class_agg["net"], orientation="h",
            marker_color=class_agg["color"],
            text=class_agg["net"].apply(fmt), textposition="auto",
            textfont=dict(size=12)
        ))
        fig.update_layout(**make_plotly_layout("P/L by Contest Class", 260))
        st.plotly_chart(fig, use_container_width=True)

    # P/L by Sport (top 8)
    with c2:
        sport_agg = filt.groupby("Sport").agg(
            fee=("fee", "sum"), winnings=("winnings", "sum")
        ).reset_index()
        sport_agg["net"] = sport_agg["winnings"] - sport_agg["fee"]
        sport_agg["label"] = sport_agg["Sport"].map(SPORT_LABELS).fillna(sport_agg["Sport"])
        sport_agg = sport_agg.sort_values("net", ascending=False).head(8)
        sport_agg["color"] = sport_agg["net"].apply(lambda x: GREEN if x >= 0 else RED)

        fig = go.Figure(go.Bar(
            x=sport_agg["label"], y=sport_agg["net"],
            marker_color=sport_agg["color"],
            text=sport_agg["net"].apply(fmt), textposition="auto",
            textfont=dict(size=11)
        ))
        fig.update_layout(**make_plotly_layout("P/L by Sport (Top 8)", 260))
        st.plotly_chart(fig, use_container_width=True)

    # Cumulative P/L
    daily = filt.groupby("date").agg(fee=("fee", "sum"), winnings=("winnings", "sum")).reset_index()
    daily["net"] = daily["winnings"] - daily["fee"]
    daily = daily.sort_values("date")
    daily["cum_net"] = daily["net"].cumsum()

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=daily["date"], y=daily["cum_net"], mode="lines",
        line=dict(color=GREEN, width=2),
        fill="tozeroy", fillcolor="rgba(0,214,50,0.08)",
        name="Cumulative P/L"
    ))
    fig.add_hline(y=0, line_dash="dash", line_color="#444")
    fig.update_layout(**make_plotly_layout("Cumulative P/L", 300))
    st.plotly_chart(fig, use_container_width=True)

# ═══════════════════════════════════════════════════════════════════════════════
# BY SPORT
# ═══════════════════════════════════════════════════════════════════════════════

with tab_sport:
    sport_full = filt.groupby("Sport").agg(
        fee=("fee", "sum"), winnings=("winnings", "sum"),
        count=("net", "count"), wins=("net", lambda x: (x > 0).sum())
    ).reset_index()
    sport_full["net"] = sport_full["winnings"] - sport_full["fee"]
    sport_full["roi"] = sport_full.apply(lambda r: r["net"] / r["fee"] if r["fee"] > 0 else 0, axis=1)
    sport_full["win_rate"] = sport_full["wins"] / sport_full["count"]
    sport_full["label"] = sport_full["Sport"].map(SPORT_LABELS).fillna(sport_full["Sport"])
    sport_full = sport_full.sort_values("net", ascending=False)
    sport_full["color"] = sport_full["net"].apply(lambda x: GREEN if x >= 0 else RED)

    fig = go.Figure(go.Bar(
        x=sport_full["label"], y=sport_full["net"],
        marker_color=sport_full["color"],
        text=sport_full["net"].apply(fmt), textposition="outside",
        textfont=dict(size=11)
    ))
    fig.update_layout(**make_plotly_layout("Net P/L by Sport", 380))
    st.plotly_chart(fig, use_container_width=True)

    display_df = sport_full[["label", "count", "fee", "winnings", "net", "roi", "win_rate"]].copy()
    display_df.columns = ["Sport", "Entries", "Wagered", "Won", "Net P/L", "ROI", "Win Rate"]
    display_df["Wagered"] = display_df["Wagered"].apply(fmt)
    display_df["Won"] = display_df["Won"].apply(fmt)
    display_df["Net P/L"] = display_df["Net P/L"].apply(fmt)
    display_df["ROI"] = display_df["ROI"].apply(pct)
    display_df["Win Rate"] = display_df["Win Rate"].apply(pct)
    display_df["Entries"] = display_df["Entries"].apply(lambda x: f"{x:,}")
    st.dataframe(display_df, use_container_width=True, hide_index=True)

# ═══════════════════════════════════════════════════════════════════════════════
# BY CONTEST TYPE
# ═══════════════════════════════════════════════════════════════════════════════

with tab_type:
    type_full = filt.groupby("Game_Type").agg(
        fee=("fee", "sum"), winnings=("winnings", "sum"),
        count=("net", "count"), wins=("net", lambda x: (x > 0).sum())
    ).reset_index()
    type_full["net"] = type_full["winnings"] - type_full["fee"]
    type_full["roi"] = type_full.apply(lambda r: r["net"] / r["fee"] if r["fee"] > 0 else 0, axis=1)
    type_full["win_rate"] = type_full["wins"] / type_full["count"]
    type_full = type_full.sort_values("count", ascending=False)
    type_full["color"] = type_full["net"].apply(lambda x: GREEN if x >= 0 else RED)

    fig = go.Figure(go.Bar(
        x=type_full["Game_Type"].head(15), y=type_full["net"].head(15),
        marker_color=type_full["color"].head(15),
        text=type_full["net"].head(15).apply(fmt), textposition="outside",
        textfont=dict(size=10)
    ))
    lay = make_plotly_layout("Net P/L by Contest Type", 400)
    lay["xaxis"]["tickangle"] = -30
    fig.update_layout(**lay)
    st.plotly_chart(fig, use_container_width=True)

    display_ct = type_full[["Game_Type", "count", "fee", "winnings", "net", "roi", "win_rate"]].copy()
    display_ct.columns = ["Contest Type", "Entries", "Wagered", "Won", "Net P/L", "ROI", "Win Rate"]
    display_ct["Wagered"] = display_ct["Wagered"].apply(fmt)
    display_ct["Won"] = display_ct["Won"].apply(fmt)
    display_ct["Net P/L"] = display_ct["Net P/L"].apply(fmt)
    display_ct["ROI"] = display_ct["ROI"].apply(pct)
    display_ct["Win Rate"] = display_ct["Win Rate"].apply(pct)
    display_ct["Entries"] = display_ct["Entries"].apply(lambda x: f"{x:,}")
    st.dataframe(display_ct, use_container_width=True, hide_index=True)

# ═══════════════════════════════════════════════════════════════════════════════
# HEAD TO HEAD
# ═══════════════════════════════════════════════════════════════════════════════

with tab_h2h:
    h2h_rows = filt[(filt["contest_class"] == "H2H") & (filt["opponent"].notna())].copy()

    if len(h2h_rows) == 0:
        st.info("No H2H contests found in the filtered data.")
    else:
        # Summary stats
        h2h_fee = h2h_rows["fee"].sum()
        h2h_win = h2h_rows["winnings"].sum()
        h2h_net = h2h_win - h2h_fee
        h2h_wins = (h2h_rows["net"] > 0).sum()

        hc1, hc2, hc3 = st.columns(3)
        hc1.markdown(metric_html("H2H Contests", f"{len(h2h_rows):,}",
                                  sub=f"vs {h2h_rows['opponent'].nunique():,} opponents"), unsafe_allow_html=True)
        hc2.markdown(metric_html("H2H Net P/L", fmt(h2h_net), color=color_val(h2h_net)), unsafe_allow_html=True)
        hc3.markdown(metric_html("H2H Win Rate", pct(h2h_wins / len(h2h_rows) if len(h2h_rows) > 0 else 0)), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # Opponent aggregation
        opp_agg = h2h_rows.groupby("opponent").agg(
            fee=("fee", "sum"), winnings=("winnings", "sum"),
            count=("net", "count"), wins=("net", lambda x: (x > 0).sum()),
            sports=("Sport", lambda x: list(x.unique())),
            game_types=("Game_Type", lambda x: list(x.unique())),
            fee_levels=("fee", lambda x: sorted(x.unique().tolist()))
        ).reset_index()
        opp_agg["net"] = opp_agg["winnings"] - opp_agg["fee"]
        opp_agg["losses"] = opp_agg["count"] - opp_agg["wins"]
        opp_agg["win_rate"] = opp_agg["wins"] / opp_agg["count"]
        opp_agg["roi"] = opp_agg.apply(lambda r: r["net"] / r["fee"] if r["fee"] > 0 else 0, axis=1)

        left_col, right_col = st.columns([1, 1])

        with left_col:
            st.markdown("#### Opponents")
            sort_by = st.selectbox("Sort by", ["Most Played", "Net P/L", "Win Rate"], label_visibility="collapsed")
            if sort_by == "Most Played":
                opp_agg = opp_agg.sort_values("count", ascending=False)
            elif sort_by == "Net P/L":
                opp_agg = opp_agg.sort_values("net", ascending=False)
            else:
                opp_agg = opp_agg.sort_values("win_rate", ascending=False)

            # Searchable
            search = st.text_input("🔍 Search opponent", "", placeholder="Type a username...")
            if search:
                opp_display = opp_agg[opp_agg["opponent"].str.contains(search, case=False, na=False)]
            else:
                opp_display = opp_agg

            opponent_list = opp_display.head(100)["opponent"].tolist()
            selected_opp = st.selectbox(
                "Select opponent",
                ["(All opponents)"] + opponent_list,
                format_func=lambda x: x if x == "(All opponents)" else f"{x} — {opp_agg[opp_agg['opponent']==x]['count'].values[0]} games, {fmt(opp_agg[opp_agg['opponent']==x]['net'].values[0])}"
            )

            # Top 20 table
            top_display = opp_agg.head(20)[["opponent", "count", "wins", "losses", "net", "roi", "win_rate"]].copy()
            top_display.columns = ["Opponent", "Games", "W", "L", "Net P/L", "ROI", "Win%"]
            top_display["Net P/L"] = top_display["Net P/L"].apply(fmt)
            top_display["ROI"] = top_display["ROI"].apply(pct)
            top_display["Win%"] = top_display["Win%"].apply(pct)
            st.dataframe(top_display, use_container_width=True, hide_index=True, height=400)

        with right_col:
            if selected_opp and selected_opp != "(All opponents)":
                opp_data = opp_agg[opp_agg["opponent"] == selected_opp].iloc[0]
                opp_entries = h2h_rows[h2h_rows["opponent"] == selected_opp]

                st.markdown(f"#### vs {selected_opp}")
                st.markdown(f"**{opp_data['count']}** contests · **{opp_data['wins']}**W-**{opp_data['losses']}**L · ", unsafe_allow_html=True)
                net_color = "pos" if opp_data["net"] >= 0 else "neg"
                st.markdown(f'<span class="{net_color}" style="font-size:24px;font-weight:700;font-family:JetBrains Mono,monospace">{fmt(opp_data["net"])}</span>', unsafe_allow_html=True)

                # By Sport
                st.markdown("##### By Sport")
                by_sport = opp_entries.groupby("Sport").agg(
                    count=("net", "count"), wins=("net", lambda x: (x > 0).sum()),
                    fee=("fee", "sum"), winnings=("winnings", "sum")
                ).reset_index()
                by_sport["losses"] = by_sport["count"] - by_sport["wins"]
                by_sport["net"] = by_sport["winnings"] - by_sport["fee"]
                by_sport["label"] = by_sport["Sport"].map(SPORT_LABELS).fillna(by_sport["Sport"])
                for _, row in by_sport.iterrows():
                    nc = "pos" if row["net"] >= 0 else "neg"
                    st.markdown(f'🏈 **{row["label"]}** — {row["wins"]}W-{row["losses"]}L · <span class="{nc}">{fmt(row["net"])}</span>', unsafe_allow_html=True)

                # By Dollar Level
                st.markdown("##### By Dollar Level")
                by_fee = opp_entries.groupby("fee").agg(
                    count=("net", "count"), wins=("net", lambda x: (x > 0).sum()),
                    total_fee=("fee", "sum"), winnings=("winnings", "sum")
                ).reset_index()
                by_fee["losses"] = by_fee["count"] - by_fee["wins"]
                by_fee["net"] = by_fee["winnings"] - by_fee["total_fee"]
                by_fee = by_fee.sort_values("fee")
                for _, row in by_fee.iterrows():
                    nc = "pos" if row["net"] >= 0 else "neg"
                    st.markdown(f'💰 **{fmt(row["fee"])}** — {row["wins"]}W-{row["losses"]}L · <span class="{nc}">{fmt(row["net"])}</span>', unsafe_allow_html=True)

                # By Game Type
                st.markdown("##### By Contest Type")
                by_gt = opp_entries.groupby("Game_Type").agg(
                    count=("net", "count"), wins=("net", lambda x: (x > 0).sum()),
                    fee=("fee", "sum"), winnings=("winnings", "sum")
                ).reset_index()
                by_gt["losses"] = by_gt["count"] - by_gt["wins"]
                by_gt["net"] = by_gt["winnings"] - by_gt["fee"]
                for _, row in by_gt.iterrows():
                    nc = "pos" if row["net"] >= 0 else "neg"
                    st.markdown(f'🎯 **{row["Game_Type"]}** — {row["wins"]}W-{row["losses"]}L · <span class="{nc}">{fmt(row["net"])}</span>', unsafe_allow_html=True)

                # Time series for this opponent
                st.markdown("##### Results Over Time")
                opp_ts = opp_entries.groupby("date").agg(fee=("fee", "sum"), winnings=("winnings", "sum")).reset_index()
                opp_ts["net"] = opp_ts["winnings"] - opp_ts["fee"]
                opp_ts = opp_ts.sort_values("date")
                opp_ts["cum_net"] = opp_ts["net"].cumsum()
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=opp_ts["date"], y=opp_ts["cum_net"], mode="lines+markers",
                                          line=dict(color=GREEN, width=2), marker=dict(size=4), name="Cum P/L"))
                fig.add_hline(y=0, line_dash="dash", line_color="#444")
                fig.update_layout(**make_plotly_layout("", 250))
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.markdown("#### Select an opponent")
                st.markdown("Pick an opponent from the list or search to see detailed breakdown by sport, dollar level, contest type, and results over time.")

                # Top 10 most profitable opponents
                st.markdown("##### Most Profitable Opponents")
                top_profit = opp_agg.nlargest(10, "net")[["opponent", "count", "net", "win_rate"]].copy()
                top_profit["net"] = top_profit["net"].apply(fmt)
                top_profit["win_rate"] = top_profit["win_rate"].apply(pct)
                top_profit.columns = ["Opponent", "Games", "Net P/L", "Win%"]
                st.dataframe(top_profit, use_container_width=True, hide_index=True)

                st.markdown("##### Biggest Losses To")
                top_loss = opp_agg.nsmallest(10, "net")[["opponent", "count", "net", "win_rate"]].copy()
                top_loss["net"] = top_loss["net"].apply(fmt)
                top_loss["win_rate"] = top_loss["win_rate"].apply(pct)
                top_loss.columns = ["Opponent", "Games", "Net P/L", "Win%"]
                st.dataframe(top_loss, use_container_width=True, hide_index=True)

# ═══════════════════════════════════════════════════════════════════════════════
# RESULTS OVER TIME
# ═══════════════════════════════════════════════════════════════════════════════

with tab_graph:
    gc1, gc2, gc3 = st.columns(3)
    with gc1:
        graph_sport = st.selectbox("Sport", ["All Sports"] + sorted(filt["Sport"].unique()),
                                    format_func=lambda x: x if x == "All Sports" else SPORT_LABELS.get(x, x))
    with gc2:
        graph_class = st.selectbox("Contest Class", ["All", "H2H", "Cash", "GPP"])
    with gc3:
        graph_period = st.selectbox("Period", ["Daily", "Weekly", "Monthly"])

    graph_data = filt.copy()
    if graph_sport != "All Sports":
        graph_data = graph_data[graph_data["Sport"] == graph_sport]
    if graph_class != "All":
        graph_data = graph_data[graph_data["contest_class"] == graph_class]

    graph_data["date_pd"] = pd.to_datetime(graph_data["date"])
    if graph_period == "Weekly":
        graph_data["period"] = graph_data["date_pd"].dt.to_period("W").dt.start_time.dt.date
    elif graph_period == "Monthly":
        graph_data["period"] = graph_data["date_pd"].dt.to_period("M").dt.start_time.dt.date
    else:
        graph_data["period"] = graph_data["date"]

    ts = graph_data.groupby("period").agg(
        fee=("fee", "sum"), winnings=("winnings", "sum"),
        count=("net", "count"), wins=("net", lambda x: (x > 0).sum())
    ).reset_index()
    ts["net"] = ts["winnings"] - ts["fee"]
    ts = ts.sort_values("period")
    ts["cum_net"] = ts["net"].cumsum()
    ts["color"] = ts["net"].apply(lambda x: GREEN if x >= 0 else RED)

    # Date slider
    if len(ts) > 1:
        slider_min = 0
        slider_max = len(ts) - 1
        slider_range = st.slider("Date Range (index)", 0, slider_max, (0, slider_max), label_visibility="collapsed")
        ts = ts.iloc[slider_range[0]:slider_range[1]+1]
        ts["cum_net"] = ts["net"].cumsum()

    # Cumulative P/L
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=ts["period"], y=ts["cum_net"], mode="lines",
        line=dict(color=GREEN, width=2.5),
        fill="tozeroy", fillcolor="rgba(0,214,50,0.06)",
        name="Cumulative P/L",
        hovertemplate="%{x}<br>Cum P/L: %{y:$,.2f}<extra></extra>"
    ))
    fig.add_hline(y=0, line_dash="dash", line_color="#444")
    fig.update_layout(**make_plotly_layout("Cumulative P/L Over Time", 380))
    st.plotly_chart(fig, use_container_width=True)

    # Period P/L bars
    fig = go.Figure(go.Bar(
        x=ts["period"], y=ts["net"],
        marker_color=ts["color"],
        hovertemplate="%{x}<br>Net: %{y:$,.2f}<extra></extra>"
    ))
    fig.add_hline(y=0, line_color="#444")
    period_label = "Day" if graph_period == "Daily" else "Week" if graph_period == "Weekly" else "Month"
    fig.update_layout(**make_plotly_layout(f"P/L by {period_label}", 320))
    st.plotly_chart(fig, use_container_width=True)

    # Volume + Wagered
    vc1, vc2 = st.columns(2)
    with vc1:
        fig = go.Figure(go.Bar(
            x=ts["period"], y=ts["count"],
            marker_color="#3b82f6",
            hovertemplate="%{x}<br>Entries: %{y:,}<extra></extra>"
        ))
        fig.update_layout(**make_plotly_layout("Entry Volume", 280))
        st.plotly_chart(fig, use_container_width=True)
    with vc2:
        fig = go.Figure(go.Scatter(
            x=ts["period"], y=ts["fee"], mode="lines",
            line=dict(color="#f59e0b", width=2),
            fill="tozeroy", fillcolor="rgba(245,158,11,0.08)",
            hovertemplate="%{x}<br>Wagered: %{y:$,.2f}<extra></extra>"
        ))
        fig.update_layout(**make_plotly_layout("Amount Wagered", 280))
        st.plotly_chart(fig, use_container_width=True)

"""
Carevion | Infusion PMPM Cost Control — Executive Dashboard
Run with:  streamlit run app.py
"""

import os, sys, subprocess, re
from pathlib import Path

import streamlit as st
import psycopg2
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

os.chdir(Path(__file__).parent)
sys.path.insert(0, str(Path(__file__).parent))

from config import DB_CONFIG, SNAPSHOT_ID  # noqa: E402


# ═══════════════════════════════════════════════════════════════════
# Page config — must be FIRST Streamlit call
# ═══════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="Carevion | Infusion Analytics",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ═══════════════════════════════════════════════════════════════════
# Design System CSS
# ═══════════════════════════════════════════════════════════════════

def _inject_css():
    # Inject font separately first
    st.markdown(
        '<link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,300;0,9..40,400;0,9..40,600;0,9..40,700&display=swap" rel="stylesheet">',
        unsafe_allow_html=True,
    )
    st.markdown(
        """<style>
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif !important; }
.stApp { background: #f0f2f6; }
section[data-testid="stSidebar"] { background: #0d1b2a !important; border-right: 1px solid #1e3048; }
section[data-testid="stSidebar"] * { color: #c8d8e8 !important; }
section[data-testid="stSidebar"] .stButton > button { background: #0066cc !important; color: white !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; }
section[data-testid="stSidebar"] .stButton > button:hover { background: #0052a3 !important; }
section[data-testid="stSidebar"] h1, section[data-testid="stSidebar"] h2, section[data-testid="stSidebar"] h3 { color: #ffffff !important; }
.stTabs [data-baseweb="tab-list"] { background: #ffffff; border-radius: 12px 12px 0 0; padding: 6px 8px 0 8px; gap: 4px; border-bottom: 2px solid #e2e8f0; }
.stTabs [data-baseweb="tab"] { background: transparent; border-radius: 8px 8px 0 0; color: #64748b !important; font-weight: 500; padding: 10px 18px; font-size: 0.875rem; }
.stTabs [aria-selected="true"] { background: #0d1b2a !important; color: #ffffff !important; }
.stTabs [data-baseweb="tab-panel"] { background: #ffffff; border-radius: 0 0 12px 12px; padding: 24px; box-shadow: 0 2px 12px rgba(0,0,0,0.06); }
</style>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        """<style>
.kpi-card { background: #ffffff; border-radius: 12px; padding: 16px 20px 18px 20px; border-top: 4px solid #0066cc; box-shadow: 0 2px 8px rgba(0,0,0,0.06); margin-bottom: 4px; min-height: 110px; }
.kpi-card.alert { border-top-color: #dc2626; }
.kpi-card.positive { border-top-color: #16a34a; }
.kpi-card.warning { border-top-color: #d97706; }
.kpi-label { font-size: 0.75rem; font-weight: 600; letter-spacing: 0.8px; text-transform: uppercase; color: #64748b; margin-bottom: 6px; }
.kpi-value { font-size: 1.75rem; font-weight: 700; color: #0d1b2a; line-height: 1.1; }
.kpi-delta { font-size: 0.78rem; font-weight: 500; margin-top: 4px; }
.kpi-delta.up { color: #dc2626; }
.kpi-delta.down { color: #16a34a; }
.kpi-delta.neutral { color: #374151; }
.alert-badge { display: inline-block; background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; border-radius: 20px; padding: 3px 12px; font-size: 0.75rem; font-weight: 700; }
.section-title { font-size: 1rem; font-weight: 700; color: #0d1b2a; margin: 0 0 12px 0; padding-bottom: 8px; border-bottom: 2px solid #e2e8f0; }
.sentinel-card { background: #fff8f8; border: 1px solid #f5c6c6; border-left: 4px solid #dc2626; border-radius: 10px; padding: 16px 18px; margin-bottom: 10px; }
.sentinel-card .s-title { font-weight: 700; color: #7f1d1d; font-size: 0.95rem; margin-bottom: 8px; }
.sentinel-card .s-row { display: flex; gap: 24px; flex-wrap: wrap; }
.sentinel-card .s-stat { font-size: 0.8rem; color: #374151; font-weight: 600; letter-spacing: 0.3px; }
.sentinel-card .s-stat b { color: #b91c1c; font-size: 1.1rem; font-weight: 700; display: block; margin-top: 3px; }
/* Fix multiselect tag color — override Streamlit's red */
[data-baseweb="tag"] { background-color: #0066cc !important; }
[data-baseweb="tag"] span { color: #ffffff !important; }
[data-baseweb="tag"] svg { fill: #ffffff !important; }
/* Fix native metric text visibility */
[data-testid="stMetricValue"] { color: #0d1b2a !important; font-weight: 700 !important; }
[data-testid="stMetricLabel"] { color: #374151 !important; font-weight: 600 !important; }
/* Fix data table text */
[data-testid="stDataFrame"] { background: #ffffff !important; }
</style>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        """<style>
.memo-header { background: linear-gradient(135deg, #0d1b2a 0%, #1e3a5f 100%); color: white; border-radius: 12px; padding: 24px 28px; margin-bottom: 20px; }
.memo-header h2 { font-size: 1.3rem; font-weight: 700; color: white !important; margin: 0 0 4px 0; }
.memo-header .memo-meta { font-size: 0.8rem; color: #93c5fd; margin: 0; }
.memo-section { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px 22px; margin-bottom: 14px; }
.memo-section.action { background: #f8faff; border-color: #bfdbfe; }
.memo-section .ms-title { font-size: 0.72rem; font-weight: 700; letter-spacing: 1px; text-transform: uppercase; color: #0066cc; margin-bottom: 10px; }
.memo-section.action .ms-title { color: #7c3aed; }
.memo-section ul { margin: 0; padding-left: 18px; }
.memo-section li { font-size: 0.875rem; color: #374151; line-height: 1.65; margin-bottom: 2px; }
.memo-two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
hr { border-color: #e2e8f0 !important; }
</style>""",
        unsafe_allow_html=True,
    )

_inject_css()


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════

@st.cache_resource
def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def query(sql: str, params=()) -> pd.DataFrame:
    conn = get_conn()
    try:
        return pd.read_sql(sql, conn, params=params)
    except Exception:
        conn = psycopg2.connect(**DB_CONFIG)
        st.cache_resource.clear()
        return pd.read_sql(sql, conn, params=params)


def run_pipeline(snapshot_id: str) -> tuple[bool, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    result = subprocess.run(
        [sys.executable, "main.py"],
        capture_output=True, text=True,
        cwd=str(Path(__file__).parent), env=env,
    )
    log = result.stdout + ("\n" + result.stderr if result.stderr.strip() else "")
    return result.returncode == 0, log


def fmt_usd(v, sign=False):
    if sign:
        return f"${float(v):+,.0f}"
    return f"${float(v):,.2f}"


CHART_COLORS = {
    "primary":   "#0066cc",
    "secondary": "#64748b",
    "alert":     "#dc2626",
    "positive":  "#16a34a",
    "HOPD":      "#dc2626",
    "OFFICE_ASC":"#0066cc",
    "HOME_INFUSION": "#16a34a",
    "OTHER":     "#94a3b8",
}

CHART_LAYOUT = dict(
    plot_bgcolor="white",
    paper_bgcolor="white",
    font=dict(family="DM Sans, sans-serif", size=13, color="#1e293b"),
    margin=dict(t=40, b=10, l=10, r=10),
)

LEGEND_STYLE = dict(font=dict(color="#1e293b", size=12))

AXIS_STYLE = dict(
    gridcolor="#e2e8f0",
    linecolor="#cbd5e1",
    tickfont=dict(color="#1e293b", size=12),
    title=dict(font=dict(color="#1e293b", size=13)),
)

def chart_header(text: str):
    """Render a chart subheader with guaranteed dark text (avoids Streamlit theme issues)."""
    st.markdown(
        f'<p style="font-size:0.9rem;font-weight:700;color:#1e293b;margin:0 0 6px 0">{text}</p>',
        unsafe_allow_html=True,
    )


# ═══════════════════════════════════════════════════════════════════
# Memo parser — turns raw LLM text into structured HTML cards
# ═══════════════════════════════════════════════════════════════════

def _fix_direction(text: str) -> str:
    """
    Post-process memo bullet text to ensure directional language
    (rose/fell/increased/decreased) matches the actual numbers shown.
    Also labels raw facility IDs for readability.
    """
    import re as _re
    # Fix "rose from X% → Y%" where Y < X  → replace "rose" with "fell"
    def _fix_arrow(m):
        before, arrow, after = m.group(1), m.group(2), m.group(3)
        # Extract numeric values
        nums_before = _re.findall(r"[\d.]+", before)
        nums_after  = _re.findall(r"[\d.]+", after)
        if nums_before and nums_after:
            try:
                if float(nums_after[-1]) < float(nums_before[-1]):
                    return m.group(0).replace("rose", "fell").replace("increased", "decreased")
            except ValueError:
                pass
        return m.group(0)

    text = _re.sub(
        r"(rose|increased)\s+from\s+([\d.]+%?)\s*[→\-–>]+\s*([\d.]+%?)",
        lambda m: m.group(0).replace("rose","fell").replace("increased","decreased")
            if (lambda a,b: float(b.strip('%')) < float(a.strip('%')))(m.group(2), m.group(3))
            else m.group(0),
        text,
        flags=_re.IGNORECASE,
    )
    # Label bare long numeric IDs as "Facility XXXXX"
    text = _re.sub(
        r'\b(\d{8,})\b',
        lambda m: f"Facility {m.group(1)}",
        text,
    )
    return text


def _parse_bullets(text: str) -> list[str]:
    """Extract bullet lines from a text block."""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        line = re.sub(r"^[•\-\*□✓✗►▸]\s*", "", line)
        line = _fix_direction(line)
        if line:
            lines.append(line)
    return lines


def _render_section(title: str, content: str, action: bool = False) -> str:
    cls  = "memo-section action" if action else "memo-section"
    bullets = _parse_bullets(content)
    if not bullets:
        return ""
    items = "".join(f"<li>{b}</li>" for b in bullets)
    return f"""
<div class="{cls}">
  <div class="ms-title">{title}</div>
  <ul>{items}</ul>
</div>"""


def _render_steerage_impact(sim_content: str) -> str:
    """
    Parse the SIMULATION section and render a visual steerage impact table
    showing Baseline Cost → Simulated Cost → Savings for each scenario.
    """
    if not sim_content.strip():
        return ""

    import re as _re

    # Extract cost context line
    cost_context = ""
    for line in sim_content.splitlines():
        if "cost context" in line.lower():
            cost_context = line.strip().lstrip("Cost context:").strip()
            break

    # Extract each scenario block
    # Pattern: "Scenario A/B (X% steerage...)" followed by steer/effect/quarterly lines
    scenarios = []
    current = {}
    for line in sim_content.splitlines():
        line_s = line.strip()
        # Scenario header
        if _re.match(r'scenario\s+[a-z]', line_s, _re.IGNORECASE):
            if current:
                scenarios.append(current)
            current = {"name": line_s.rstrip(":")}
        elif current:
            ls = line_s.lstrip("•").strip()
            if "steer" in ls.lower() and "hopd units" in ls.lower():
                current["units"] = ls
            elif "effect on monthly spend" in ls.lower():
                m = _re.search(r'\$([+\-\d,]+)', ls)
                saves = "saves" in ls.lower()
                current["monthly"] = m.group(0) if m else "—"
                current["saves"]   = saves
            elif "quarterly estimate" in ls.lower():
                m = _re.search(r'\$([+\-\d,]+)', ls)
                current["quarterly"] = m.group(0) if m else "—"

    if current:
        scenarios.append(current)

    if not scenarios:
        return ""

    # Build scenario cards
    cards = ""
    for s in scenarios:
        saves   = s.get("saves", True)
        monthly = s.get("monthly", "—")
        qtr     = s.get("quarterly", "—")
        units   = s.get("units", "")
        color   = "#16a34a" if saves else "#dc2626"
        bg      = "#f0fdf4" if saves else "#fef2f2"
        border  = "#bbf7d0" if saves else "#fecaca"
        icon    = "📉" if saves else "📈"
        outcome = "Cost Reduction" if saves else "Cost Increase"

        cards += f"""
<div style="flex:1;min-width:200px;background:{bg};border:1px solid {border};
            border-top:4px solid {color};border-radius:10px;padding:16px 18px">
  <div style="font-size:0.72rem;font-weight:700;letter-spacing:0.8px;text-transform:uppercase;
              color:{color};margin-bottom:8px">{icon} {s.get('name','Scenario')}</div>
  <div style="font-size:0.78rem;color:#374151;margin-bottom:10px;line-height:1.5">{units}</div>
  <div style="display:flex;flex-direction:column;gap:6px">
    <div style="display:flex;justify-content:space-between;align-items:center;
                padding:6px 10px;background:white;border-radius:6px;border:1px solid {border}">
      <span style="font-size:0.75rem;color:#64748b;font-weight:600">Monthly Impact</span>
      <span style="font-size:1rem;font-weight:700;color:{color}">{monthly}</span>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;
                padding:6px 10px;background:white;border-radius:6px;border:1px solid {border}">
      <span style="font-size:0.75rem;color:#64748b;font-weight:600">Quarterly Est.</span>
      <span style="font-size:1rem;font-weight:700;color:{color}">{qtr}</span>
    </div>
    <div style="text-align:center;font-size:0.72rem;font-weight:700;color:{color};
                margin-top:2px;text-transform:uppercase;letter-spacing:0.5px">{outcome}</div>
  </div>
</div>"""

    # Context banner
    ctx_color = "#0066cc" if "reduces" in cost_context.lower() else "#d97706"
    ctx_bg    = "#eff6ff" if "reduces" in cost_context.lower() else "#fffbeb"
    context_html = f"""
<div style="background:{ctx_bg};border:1px solid {'#bfdbfe' if 'reduces' in cost_context.lower() else '#fde68a'};
            border-radius:8px;padding:10px 14px;margin-bottom:12px;
            font-size:0.82rem;color:{ctx_color};font-weight:500">
  ℹ️ {cost_context}
</div>""" if cost_context else ""

    return f"""
<div class="memo-section">
  <div class="ms-title">💰 Steerage Impact — Cost Effect by Scenario</div>
  {context_html}
  <div style="display:flex;gap:12px;flex-wrap:wrap">{cards}</div>
</div>"""


def _render_intra_soc(content: str) -> str:
    """
    Render the SIMULATION – INTRA-SOC FACILITY OPTIMIZATION section.
    Parses Within HOPD / Within OFFICE_ASC subsections into side-by-side cards.
    """
    if not content.strip():
        return ""

    # Split on "Within X:" lines (may be at start of string or mid-string)
    parts = re.split(r'(?:^|\n)\s*(Within\s+[\w_]+)\s*:', content, flags=re.MULTILINE)
    # parts = [text_before, name1, body1, name2, body2, ...]

    cards_html = ""
    i = 1
    while i < len(parts) - 1:
        name = parts[i].strip()
        body = parts[i + 1] if i + 1 < len(parts) else ""
        i += 2

        bullets = []
        for line in body.splitlines():
            line = line.strip()
            if not line:
                continue
            line = re.sub(r"^[•\-\*□✓✗►▸]\s*", "", line)
            line = _fix_direction(line)
            line = re.sub(r'\b(\d{8,})\b', lambda m: f"Facility {m.group(1)}", line)
            bullets.append(line)

        if not bullets:
            continue

        items = "".join(
            f'<li style="font-size:0.85rem;color:#374151;line-height:1.7;margin-bottom:2px">{b}</li>'
            for b in bullets
        )
        color = "#dc2626" if "HOPD" in name.upper() else "#0066cc"
        cards_html += f"""
<div style="background:#ffffff;border:1px solid #e2e8f0;border-left:4px solid {color};
            border-radius:10px;padding:16px 18px;flex:1;min-width:280px">
  <div style="font-size:0.72rem;font-weight:700;letter-spacing:1px;text-transform:uppercase;
              color:{color};margin-bottom:10px">📍 {name}</div>
  <ul style="margin:0;padding-left:16px">{items}</ul>
</div>"""

    if not cards_html:
        return ""

    return f"""
<div class="memo-section" style="background:#fafbff;border-color:#c7d7f5">
  <div class="ms-title" style="color:#1d4ed8">🏗️ Intra-SOC Facility Optimization</div>
  <div style="display:flex;gap:14px;flex-wrap:wrap">{cards_html}</div>
</div>"""


def render_memo_as_dashboard(memo_text: str, alert_month: str, source: str = "") -> str:
    """
    Parse memo text into sections and render as styled HTML executive dashboard.
    Handles base steerage simulation + intra-SOC facility optimization sections.
    """
    import datetime
    today = datetime.date.today().strftime("%B %d, %Y")

    lines = memo_text.splitlines()

    # Ordered section patterns — more specific ones first to avoid overlap
    SECTION_PATTERNS = [
        ("SIMULATION – INTRA",   "INTRA_SOC"),
        ("INTRA-SOC",            "INTRA_SOC"),
        ("WHAT HAPPENED",        "WHAT"),
        ("WHY IT HAPPENED",      "WHY"),
        ("SIMULATION",           "SIM"),
        ("RECOMMENDED PATH",     "REC"),
        ("KEY KPI",              "KPI"),
        ("UM ACTION",            "UM"),
        ("NETWORK ACTION",       "NETWORK"),
        ("TIMELINE",             "TIMELINE"),
        ("REPORTING",            "CADENCE"),
        ("INTERNAL ACTION PLAN", None),
        ("EXECUTIVE MEMO",       None),
    ]

    sections: dict[str, list[str]] = {}
    current_key = None

    for line in lines:
        upper = line.strip().upper()
        found_key = "NOT_FOUND"
        for pattern, key in SECTION_PATTERNS:
            if pattern.upper() in upper and len(line.strip()) < 100:
                found_key = key
                break

        if found_key != "NOT_FOUND":
            if found_key is not None:
                current_key = found_key
                sections.setdefault(found_key, [])
            else:
                current_key = None  # divider line — stop collecting
        elif current_key is not None and line.strip():
            if not re.match(r"^[=\-]{4,}$", line.strip()):
                sections[current_key].append(line)

    def get(key):
        return "\n".join(sections.get(key, []))

    # ── Build HTML ─────────────────────────────────────────────────
    source_badge = f'<span style="font-size:0.7rem;color:#93c5fd;margin-left:12px;">via {source}</span>' if source else ""

    html = f"""
<div class="memo-header">
  <h2>⚡ Infusion Cost Alert — Executive Memo{source_badge}</h2>
  <p class="memo-meta">Period: {alert_month} &nbsp;|&nbsp; Generated: {today}</p>
</div>"""

    # Row 1: What Happened + Root Cause
    left  = _render_section("📊 What Happened",          get("WHAT"))
    right = _render_section("🔍 Root Cause — SOC Shift", get("WHY"))
    if left or right:
        html += f'<div class="memo-two-col">{left}{right}</div>'

    # Row 2: Simulation bullets + visual steerage impact table
    html += _render_section("💰 Simulation — Steerage Scenarios", get("SIM"))
    html += _render_steerage_impact(get("SIM"))

    # Row 3: Intra-SOC Facility Optimization (full width, only if present)
    html += _render_intra_soc(get("INTRA_SOC"))

    # Row 4: Recommended Path + KPIs
    rec_card = _render_section("✅ Recommended Path",    get("REC"))
    kpi_card = _render_section("📈 Key KPIs to Track",  get("KPI"))
    if rec_card or kpi_card:
        html += f'<div class="memo-two-col">{rec_card}{kpi_card}</div>'

    # Action plan divider
    html += """
<div style="background:#1e1b4b;color:white;border-radius:10px;padding:14px 22px;margin:20px 0 14px 0;">
  <span style="font-size:0.72rem;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:#a5b4fc;">
    Internal Action Plan
  </span>
</div>"""

    # UM + Network
    um_card  = _render_section("🏥 UM Actions",      get("UM"),      action=True)
    net_card = _render_section("🔗 Network Actions", get("NETWORK"), action=True)
    if um_card or net_card:
        html += f'<div class="memo-two-col">{um_card}{net_card}</div>'

    # Timeline + Cadence
    tl_card  = _render_section("📅 Timeline",          get("TIMELINE"), action=True)
    rep_card = _render_section("📋 Reporting Cadence", get("CADENCE"),  action=True)
    if tl_card or rep_card:
        html += f'<div class="memo-two-col">{tl_card}{rep_card}</div>'

    # Fallback
    if not any(sections.values()):
        clean = memo_text.replace("<", "&lt;").replace(">", "&gt;")
        html += f"""
<div class="memo-section">
  <div class="ms-title">Full Memo</div>
  <pre style="font-family:'DM Mono',monospace;font-size:0.8rem;color:#374151;
              white-space:pre-wrap;line-height:1.7;margin:0">{clean}</pre>
</div>"""

    return html


# ═══════════════════════════════════════════════════════════════════
# Sidebar
# ═══════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown("""
    <div style="padding:4px 0 16px 0">
      <div style="display:flex;align-items:center;gap:10px">
        <div style="background:#0066cc;border-radius:8px;width:32px;height:32px;display:flex;
                    align-items:center;justify-content:center;font-size:1rem;flex-shrink:0">💊</div>
        <div>
          <div style="font-size:1.2rem;font-weight:700;color:#ffffff;letter-spacing:-0.3px;line-height:1.1">Carevion</div>
          <div style="font-size:0.7rem;color:#6b8caa;letter-spacing:0.3px">INFUSION COST CONTROL</div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)
    st.divider()

    st.markdown('<div style="font-size:0.7rem;font-weight:700;letter-spacing:1px;color:#6b8caa;text-transform:uppercase;margin-bottom:8px">Pipeline Settings</div>', unsafe_allow_html=True)
    snap_id = st.text_input("Snapshot ID", SNAPSHOT_ID, label_visibility="collapsed")
    st.caption(f"Snapshot: `{snap_id}`")

    st.markdown('<div style="font-size:0.7rem;font-weight:700;letter-spacing:1px;color:#6b8caa;text-transform:uppercase;margin:14px 0 8px 0">Sentinel Thresholds</div>', unsafe_allow_html=True)
    var_pct = st.slider("Variance % threshold", 1, 20, 5, format="%d%%")
    var_abs = st.number_input("Absolute $ threshold", 1000, 50000, 5000, step=1000, format="%d")

    st.markdown('<div style="font-size:0.7rem;font-weight:700;letter-spacing:1px;color:#6b8caa;text-transform:uppercase;margin:14px 0 8px 0">Steerage Scenarios</div>', unsafe_allow_html=True)
    steer_a = st.slider("Scenario A", 5, 30, 10, format="%d%%")
    steer_b = st.slider("Scenario B", 10, 50, 20, format="%d%%")

    st.divider()
    run_btn = st.button("▶ Run Full Pipeline", type="primary", use_container_width=True)
    st.caption(f"DB: `{DB_CONFIG['host'][:30]}…`")


# ═══════════════════════════════════════════════════════════════════
# Pipeline trigger
# ═══════════════════════════════════════════════════════════════════

if run_btn:
    import config as _cfg
    _cfg.SNAPSHOT_ID                        = snap_id
    _cfg.SENTINEL_VARIANCE_PCT_THRESHOLD    = var_pct / 100
    _cfg.SENTINEL_VARIANCE_ABS_THRESHOLD    = var_abs
    _cfg.STEERAGE_SCENARIOS                 = [steer_a / 100, steer_b / 100]

    with st.spinner("Running pipeline…"):
        ok, log = run_pipeline(snap_id)

    st.session_state["last_log"]  = log
    st.session_state["last_snap"] = snap_id
    st.session_state["run_ok"]    = ok
    st.cache_resource.clear()


# ═══════════════════════════════════════════════════════════════════
# Page header
# ═══════════════════════════════════════════════════════════════════

st.markdown(f"""
<div style="padding:8px 0 20px 0;display:flex;align-items:baseline;gap:16px">
  <span style="font-size:1.6rem;font-weight:800;color:#0d1b2a;letter-spacing:-0.5px">
    Infusion PMPM Analytics
  </span>
  <span style="font-size:0.8rem;color:#94a3b8;font-family:'DM Mono',monospace">
    snapshot: {snap_id}
  </span>
</div>
""", unsafe_allow_html=True)

if "last_log" in st.session_state:
    icon = "✅" if st.session_state["run_ok"] else "❌"
    with st.expander(f"{icon} Last pipeline run log"):
        st.code(st.session_state["last_log"], language="text")


# ═══════════════════════════════════════════════════════════════════
# Tabs
# ═══════════════════════════════════════════════════════════════════

tab_pmpm, tab_radar, tab_sim, tab_memos, tab_data = st.tabs([
    "📈 PMPM Monitor",
    "🎯 SOC Radar",
    "💰 Simulation",
    "📄 Executive Memo",
    "🗃️ Raw Data",
])


# ═══════════════════════════════════════════════════════════════════
# TAB 1 – PMPM Monitor
# ═══════════════════════════════════════════════════════════════════

with tab_pmpm:
    try:
        df_metrics = query("""
            SELECT service_month, member_months, total_allowed,
                   allowed_pmpm_actual, allowed_pmpm_expected,
                   variance_pct, variance_abs, confidence_score
            FROM infusion_monthly_metrics
            WHERE snapshot_id = %s AND lob IS NULL
            ORDER BY service_month
        """, (snap_id,))

        df_alerts = query("""
            SELECT alert_id, service_month, variance_pct, variance_abs, confidence_score
            FROM infusion_alerts
            WHERE snapshot_id = %s
            ORDER BY variance_pct DESC
        """, (snap_id,))

        if df_metrics.empty:
            st.info("No metrics found. Run the pipeline first.")
        else:
            latest = df_metrics.iloc[-1]
            peak   = df_metrics.loc[df_metrics["allowed_pmpm_actual"].astype(float).idxmax()]
            vp_val = float(latest["variance_pct"]) * 100

            # ── KPI row ────────────────────────────────────────────
            c1, c2, c3, c4 = st.columns(4)
            kpi_data = [
                (c1, "MONTHS ANALYSED",  str(len(df_metrics)),           "",                         "primary"),
                (c2, "ALERTS FIRED",     str(len(df_alerts)),             "",                         "alert" if len(df_alerts) > 0 else "positive"),
                (c3, "LATEST PMPM",      f"${float(latest['allowed_pmpm_actual']):,.2f}",
                     f"{vp_val:+.1f}% vs expected", "alert" if vp_val > 0 else "positive"),
                (c4, "PEAK PMPM MONTH",  str(peak["service_month"]),      f"${float(peak['allowed_pmpm_actual']):,.2f}", "warning"),
            ]
            for col, label, value, delta, card_cls in kpi_data:
                delta_cls = "up" if delta.startswith("+") else ("down" if delta.startswith("-") else "neutral")
                delta_html = f'<div class="kpi-delta {delta_cls}">{delta}</div>' if delta else ""
                col.markdown(f"""
<div class="kpi-card {card_cls}">
  <div class="kpi-label">{label}</div>
  <div class="kpi-value">{value}</div>
  {delta_html}
</div>""", unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)

            # ── Alert badges ───────────────────────────────────────
            if not df_alerts.empty:
                badges = ""
                for _, row in df_alerts.iterrows():
                    vp = float(row["variance_pct"]) * 100
                    badges += f'<span class="alert-badge">🚨 Alert #{int(row["alert_id"])} — {row["service_month"]} ({vp:+.1f}%)</span>&nbsp;&nbsp;'
                st.markdown(badges, unsafe_allow_html=True)
                st.markdown("<br>", unsafe_allow_html=True)

            # ── PMPM chart ─────────────────────────────────────────
            st.markdown('<div class="section-title">Infusion Allowed PMPM — Actual vs Expected</div>', unsafe_allow_html=True)

            alert_months = set(df_alerts["service_month"].tolist())
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df_metrics["service_month"],
                y=df_metrics["allowed_pmpm_actual"].astype(float),
                name="Actual PMPM", line=dict(color=CHART_COLORS["primary"], width=2.5),
                hovertemplate="<b>%{x}</b><br>Actual: $%{y:,.2f}<extra></extra>",
                fill="tozeroy", fillcolor="rgba(0,102,204,0.06)",
            ))
            fig.add_trace(go.Scatter(
                x=df_metrics["service_month"],
                y=df_metrics["allowed_pmpm_expected"].astype(float),
                name="Expected PMPM", line=dict(color="#94a3b8", width=1.5, dash="dot"),
                hovertemplate="<b>%{x}</b><br>Expected: $%{y:,.2f}<extra></extra>",
            ))
            alert_rows = df_metrics[df_metrics["service_month"].isin(alert_months)]
            if not alert_rows.empty:
                fig.add_trace(go.Scatter(
                    x=alert_rows["service_month"],
                    y=alert_rows["allowed_pmpm_actual"].astype(float),
                    mode="markers", name="🚨 Alert",
                    marker=dict(color=CHART_COLORS["alert"], size=13, symbol="star",
                                line=dict(color="white", width=1.5)),
                    hovertemplate="<b>%{x}</b><br>ALERT: $%{y:,.2f}<extra></extra>",
                ))
            fig.update_layout(
                height=400,
                xaxis_title=None, yaxis_title="PMPM ($)",
                legend=dict(orientation="h", yanchor="top", y=-0.18, x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=13, color="#1e293b")),
                xaxis=dict(**AXIS_STYLE, tickangle=45),
                yaxis=dict(**AXIS_STYLE)
            )
            fig.update_layout(**CHART_LAYOUT)
            st.plotly_chart(fig, use_container_width=True)

            # ── Sentinel alert detail ──────────────────────────────
            if not df_alerts.empty:
                st.markdown('<div class="section-title">Sentinel Alerts Detail</div>', unsafe_allow_html=True)
                cols = st.columns(min(len(df_alerts), 4))
                for i, (_, row) in enumerate(df_alerts.iterrows()):
                    vp   = float(row["variance_pct"]) * 100
                    va   = float(row["variance_abs"])
                    conf = float(row["confidence_score"])
                    with cols[i % 4]:
                        st.markdown(f"""
<div class="sentinel-card">
  <div class="s-title">🚨 Alert #{int(row['alert_id'])} &nbsp;·&nbsp; {row['service_month']}</div>
  <div class="s-row">
    <div class="s-stat">Variance<b>{vp:+.1f}%</b></div>
    <div class="s-stat">Dollar Δ<b>${va:+,.0f}</b></div>
    <div class="s-stat">Confidence<b>{conf:.2f}</b></div>
  </div>
</div>""", unsafe_allow_html=True)

            # ── Metrics table ──────────────────────────────────────
            with st.expander("📋 Full Monthly Metrics Table"):
                disp = df_metrics.copy()
                disp["variance_pct"] = (disp["variance_pct"].astype(float) * 100).map("{:+.1f}%".format)
                disp["allowed_pmpm_actual"]   = disp["allowed_pmpm_actual"].astype(float).map("${:,.2f}".format)
                disp["allowed_pmpm_expected"] = disp["allowed_pmpm_expected"].astype(float).map("${:,.2f}".format)
                disp["variance_abs"]          = disp["variance_abs"].astype(float).map("${:+,.0f}".format)
                disp["total_allowed"]         = disp["total_allowed"].astype(float).map("${:,.0f}".format)
                disp["🚨"] = disp["service_month"].apply(lambda m: "🚨" if m in alert_months else "✓")
                st.dataframe(disp[["🚨","service_month","member_months","total_allowed",
                    "allowed_pmpm_actual","allowed_pmpm_expected","variance_pct","variance_abs","confidence_score"]],
                    use_container_width=True, hide_index=True)

    except Exception as e:
        st.error(f"Could not load PMPM data: {e}")
        st.info("Run the pipeline first using the sidebar button.")


# ═══════════════════════════════════════════════════════════════════
# TAB 2 – SOC Radar
# ═══════════════════════════════════════════════════════════════════

with tab_radar:
    try:
        df_radar = query("""
            SELECT r.alert_id, r.analysis_month, r.soc_bucket,
                   r.share_prev, r.share_curr, r.delta_share,
                   r.pmpm_prev, r.pmpm_curr, r.delta_pmpm,
                   r.volume_effect, r.mix_effect, r.price_effect,
                   r.facility_id, r.delta_allowed
            FROM radar_soc_results r
            WHERE r.snapshot_id = %s
            ORDER BY r.alert_id, r.analysis_month, r.soc_bucket
        """, (snap_id,))

        if df_radar.empty:
            st.info("No radar results found. Run the pipeline first.")
        else:
            df_soc = df_radar[df_radar["facility_id"].isna()].copy()
            df_fac = df_radar[df_radar["facility_id"].notna()].copy()

            alert_ids = sorted(df_soc["alert_id"].unique())
            sel = st.selectbox(
                "Select alert",
                alert_ids,
                format_func=lambda a: f"Alert #{a} — {df_soc[df_soc['alert_id']==a]['analysis_month'].iloc[0]}",
            )
            df_sel = df_soc[df_soc["alert_id"] == sel].copy()
            df_fac_sel = df_fac[df_fac["alert_id"] == sel].copy()
            month = df_sel["analysis_month"].iloc[0]

            st.markdown(f'<div class="section-title">SOC Radar — Alert #{sel} &nbsp;|&nbsp; {month}</div>', unsafe_allow_html=True)

            c1, c2 = st.columns(2)
            with c1:
                chart_header("Volume Share — Baseline vs Alert Month")
                df_bar = df_sel[["soc_bucket","share_prev","share_curr"]].copy()
                df_bar["share_prev"] = (df_bar["share_prev"].astype(float) * 100).round(1)
                df_bar["share_curr"] = (df_bar["share_curr"].astype(float) * 100).round(1)
                df_melt = df_bar.melt("soc_bucket", var_name="Period", value_name="Share %")
                df_melt["Period"] = df_melt["Period"].map({"share_prev":"Baseline","share_curr":"Alert Month"})
                fig2 = px.bar(df_melt, x="soc_bucket", y="Share %", color="Period",
                              barmode="group", text_auto=".1f",
                              color_discrete_map={"Baseline":"#94a3b8","Alert Month":CHART_COLORS["primary"]})
                fig2.update_layout(height=340, xaxis_title=None, xaxis=dict(**AXIS_STYLE), yaxis=dict(**AXIS_STYLE), legend=dict(font=dict(color="#1e293b", size=12)))
                fig2.update_layout(**CHART_LAYOUT)
                st.plotly_chart(fig2, use_container_width=True)

            with c2:
                chart_header("PMPM Contribution by SOC (Alert Month)")
                df_pmpm = df_sel[["soc_bucket","pmpm_curr"]].copy()
                df_pmpm["pmpm_curr"] = df_pmpm["pmpm_curr"].astype(float)
                soc_colors = [CHART_COLORS.get(s, "#94a3b8") for s in df_pmpm["soc_bucket"]]
                fig3 = px.bar(df_pmpm, x="soc_bucket", y="pmpm_curr",
                              text_auto="$.0f", color="soc_bucket",
                              color_discrete_map=CHART_COLORS)
                fig3.update_layout(height=340, xaxis_title=None, yaxis_title="PMPM ($)",
                                   showlegend=False, xaxis=dict(**AXIS_STYLE), yaxis=dict(**AXIS_STYLE))
                fig3.update_layout(**CHART_LAYOUT)
                st.plotly_chart(fig3, use_container_width=True)

            chart_header("Variance Decomposition — Volume / Mix / Price")
            df_decomp = df_sel[["soc_bucket","volume_effect","mix_effect","price_effect"]].copy()
            for col in ["volume_effect","mix_effect","price_effect"]:
                df_decomp[col] = df_decomp[col].astype(float)
            df_melt2 = df_decomp.melt("soc_bucket", var_name="Effect", value_name="$ Impact")
            fig4 = px.bar(df_melt2, x="soc_bucket", y="$ Impact", color="Effect", barmode="group",
                          text_auto="$.0f",
                          color_discrete_map={"volume_effect":"#0066cc","mix_effect":"#d97706","price_effect":"#7c3aed"})
            fig4.add_hline(y=0, line_dash="dot", line_color="#94a3b8")
            fig4.update_layout(height=310, xaxis_title=None, xaxis=dict(**AXIS_STYLE), yaxis=dict(**AXIS_STYLE), legend=dict(font=dict(color="#1e293b", size=12)))
            fig4.update_layout(**CHART_LAYOUT)
            st.plotly_chart(fig4, use_container_width=True)

            if not df_fac_sel.empty:
                chart_header("Top HOPD Facilities — Incremental Spend")
                df_fac_d = df_fac_sel[["facility_id","delta_allowed"]].copy()
                df_fac_d["delta_allowed"] = df_fac_d["delta_allowed"].astype(float)
                df_fac_d = df_fac_d.sort_values("delta_allowed", ascending=False)
                fig5 = px.bar(df_fac_d, x="facility_id", y="delta_allowed",
                              text_auto="$.0f",
                              color_discrete_sequence=[CHART_COLORS["alert"]])
                fig5.update_layout(height=280, xaxis_title=None, yaxis_title="Δ Allowed ($)", xaxis=dict(**AXIS_STYLE), yaxis=dict(**AXIS_STYLE), legend=dict(font=dict(color="#1e293b", size=12)))
                fig5.update_layout(**CHART_LAYOUT)
                st.plotly_chart(fig5, use_container_width=True)

            with st.expander("📋 Detailed SOC Table"):
                df_tbl = df_sel.copy()
                for c in ["share_prev","share_curr","delta_share"]:
                    df_tbl[c] = (df_tbl[c].astype(float)*100).map("{:+.1f}pp".format if "delta" in c else "{:.1f}%".format)
                for c in ["pmpm_prev","pmpm_curr","delta_pmpm"]:
                    df_tbl[c] = df_tbl[c].astype(float).map("${:,.2f}".format)
                st.dataframe(df_tbl[["soc_bucket","share_prev","share_curr","delta_share",
                                     "pmpm_prev","pmpm_curr","delta_pmpm"]],
                             use_container_width=True, hide_index=True)

    except Exception as e:
        st.error(f"Could not load radar data: {e}")
        st.info("Run the pipeline first.")


# ═══════════════════════════════════════════════════════════════════
# TAB 3 – Simulation
# ═══════════════════════════════════════════════════════════════════

with tab_sim:
    try:
        df_sim = query("""
            SELECT s.alert_id, a.service_month, s.scenario_name, s.steerage_pct,
                   s.hopd_units_baseline, s.hopd_cost_baseline,
                   s.hopd_unit_cost_baseline, s.office_asc_unit_cost_target,
                   s.steered_units, s.simulated_cost, s.quarterly_savings_estimate
            FROM sim_steerage_results s
            JOIN infusion_alerts a ON a.alert_id = s.alert_id
            WHERE s.snapshot_id = %s
            ORDER BY a.service_month, s.steerage_pct
        """, (snap_id,))

        if df_sim.empty:
            st.info("No simulation results found. Run the pipeline first.")
        else:
            for col in ["hopd_cost_baseline","simulated_cost","quarterly_savings_estimate",
                        "hopd_unit_cost_baseline","office_asc_unit_cost_target"]:
                df_sim[col] = df_sim[col].astype(float)
            df_sim["monthly_savings"] = df_sim["hopd_cost_baseline"] - df_sim["simulated_cost"]
            def _shorten_label(month, scenario):
                # "STEERAGE_10%" → "10%", "FACILITY_REROUTE_1234_10%" → "FAC_1234 10%"
                s = scenario
                if s.startswith("FACILITY_REROUTE_"):
                    parts = s.replace("FACILITY_REROUTE_", "").rsplit("_", 1)
                    fac_short = parts[0][-6:] if len(parts) > 1 else parts[0][-6:]
                    pct = parts[-1] if len(parts) > 1 else ""
                    s = f"FAC·{fac_short} {pct}"
                else:
                    s = s.replace("STEERAGE_", "")
                return f"{month[-5:]} {s}"

            df_sim["label"] = df_sim.apply(
                lambda r: _shorten_label(r["service_month"], r["scenario_name"]), axis=1
            )

            # ── KPI summary ────────────────────────────────────────
            best = df_sim.loc[df_sim["quarterly_savings_estimate"].idxmax()]
            total_q = df_sim[df_sim["scenario_name"].str.contains("STEERAGE")]["quarterly_savings_estimate"].sum()

            c1, c2, c3 = st.columns(3)
            c1.markdown(f"""
<div class="kpi-card positive">
  <div class="kpi-label">Best Quarterly Estimate</div>
  <div class="kpi-value">${float(best['quarterly_savings_estimate']):,.0f}</div>
  <div class="kpi-delta down">{best['scenario_name']}</div>
</div>""", unsafe_allow_html=True)
            c2.markdown(f"""
<div class="kpi-card primary">
  <div class="kpi-label">Scenarios Modelled</div>
  <div class="kpi-value">{len(df_sim)}</div>
  <div class="kpi-delta neutral">{df_sim['alert_id'].nunique()} alert(s)</div>
</div>""", unsafe_allow_html=True)
            c3.markdown(f"""
<div class="kpi-card warning">
  <div class="kpi-label">Avg HOPD Unit Cost</div>
  <div class="kpi-value">${df_sim['hopd_unit_cost_baseline'].mean():,.0f}</div>
  <div class="kpi-delta neutral">vs ${df_sim['office_asc_unit_cost_target'].mean():,.0f} Office/ASC</div>
</div>""", unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<div class="section-title">Steerage Scenario Outcomes</div>', unsafe_allow_html=True)

            c1, c2 = st.columns(2)
            with c1:
                chart_header("Monthly Savings by Scenario")
                colors = df_sim["monthly_savings"].apply(
                    lambda v: CHART_COLORS["positive"] if v >= 0 else CHART_COLORS["alert"]
                )
                fig6 = go.Figure(go.Bar(
                    x=df_sim["label"], y=df_sim["monthly_savings"],
                    marker_color=colors.tolist(),
                    text=df_sim["monthly_savings"].map("${:+,.0f}".format),
                    textposition="outside",
                ))
                fig6.add_hline(y=0, line_dash="dot", line_color="#94a3b8")
                fig6.update_layout(height=360, xaxis_title=None, yaxis_title="Monthly Savings ($)",
                                   xaxis=dict(**AXIS_STYLE, tickangle=30), yaxis=dict(**AXIS_STYLE),
                                   legend=dict(font=dict(color="#1e293b", size=12)))
                fig6.update_layout(**CHART_LAYOUT)
                st.plotly_chart(fig6, use_container_width=True)

            with c2:
                chart_header("Quarterly Savings Estimate")
                fig7 = go.Figure(go.Bar(
                    x=df_sim["label"], y=df_sim["quarterly_savings_estimate"],
                    marker_color=df_sim["quarterly_savings_estimate"].apply(
                        lambda v: CHART_COLORS["positive"] if v >= 0 else CHART_COLORS["alert"]
                    ).tolist(),
                    text=df_sim["quarterly_savings_estimate"].map("${:+,.0f}".format),
                    textposition="outside",
                ))
                fig7.add_hline(y=0, line_dash="dot", line_color="#94a3b8")
                fig7.update_layout(height=360, xaxis_title=None, yaxis_title="Quarterly Est. ($)",
                                   xaxis=dict(**AXIS_STYLE, tickangle=30), yaxis=dict(**AXIS_STYLE),
                                   legend=dict(font=dict(color="#1e293b", size=12)))
                fig7.update_layout(**CHART_LAYOUT)
                st.plotly_chart(fig7, use_container_width=True)

            chart_header("HOPD vs Office/ASC Unit Cost Comparison")
            df_cost = df_sim[df_sim["steerage_pct"] == df_sim["steerage_pct"].min()].copy()
            df_melt3 = pd.melt(
                df_cost[["service_month","hopd_unit_cost_baseline","office_asc_unit_cost_target"]],
                id_vars="service_month",
                value_vars=["hopd_unit_cost_baseline","office_asc_unit_cost_target"],
                var_name="SOC", value_name="Avg Unit Cost ($)"
            )
            df_melt3["SOC"] = df_melt3["SOC"].map({
                "hopd_unit_cost_baseline": "HOPD",
                "office_asc_unit_cost_target": "Office/ASC"
            })
            fig8 = px.bar(df_melt3, x="service_month", y="Avg Unit Cost ($)",
                          color="SOC", barmode="group", text_auto="$.0f",
                          color_discrete_map={"HOPD": CHART_COLORS["alert"], "Office/ASC": CHART_COLORS["primary"]})
            fig8.update_layout(height=300, xaxis_title=None, xaxis=dict(**AXIS_STYLE), yaxis=dict(**AXIS_STYLE), legend=dict(font=dict(color="#1e293b", size=12)))
            fig8.update_layout(**CHART_LAYOUT)
            st.plotly_chart(fig8, use_container_width=True)

            with st.expander("📋 Full Simulation Table"):
                df_disp = df_sim[[
                    "service_month","scenario_name","hopd_units_baseline","steered_units",
                    "hopd_unit_cost_baseline","office_asc_unit_cost_target",
                    "hopd_cost_baseline","simulated_cost","monthly_savings","quarterly_savings_estimate"
                ]].copy()
                for c in ["hopd_unit_cost_baseline","office_asc_unit_cost_target"]:
                    df_disp[c] = df_disp[c].map("${:,.2f}".format)
                for c in ["hopd_cost_baseline","simulated_cost","monthly_savings","quarterly_savings_estimate"]:
                    df_disp[c] = df_disp[c].map("${:+,.0f}".format)
                st.dataframe(df_disp, use_container_width=True, hide_index=True)

    except Exception as e:
        st.error(f"Could not load simulation data: {e}")
        st.info("Run the pipeline first.")


# ═══════════════════════════════════════════════════════════════════
# TAB 4 – Executive Memo (replaces plain text display)
# ═══════════════════════════════════════════════════════════════════

with tab_memos:
    memo_dir   = Path("output")
    memo_files = sorted(memo_dir.glob("memo_alert_*.txt")) if memo_dir.exists() else []

    if not memo_files:
        st.info("No memos found. Run the pipeline to generate them.")
    else:
        col_sel, col_dl = st.columns([5, 1])
        with col_sel:
            selected_memo = st.selectbox(
                "Select memo",
                memo_files,
                format_func=lambda p: p.stem.replace("memo_alert_", "Alert ").replace("_", " — ", 1),
                label_visibility="collapsed",
            )
        with col_dl:
            if selected_memo:
                st.download_button(
                    "⬇ Download .txt",
                    data=selected_memo.read_text(),
                    file_name=selected_memo.name,
                    mime="text/plain",
                    use_container_width=True,
                )

        if selected_memo:
            text = selected_memo.read_text()
            # Extract alert month from filename:  memo_alert_1_2021-09.txt
            parts = selected_memo.stem.split("_")
            alert_month = parts[-1] if parts else "—"

            # Detect source from text
            source = "Gemini" if "gemini" in text.lower()[:200] else ""

            # Render as executive dashboard
            memo_html = render_memo_as_dashboard(text, alert_month, source)
            st.markdown(memo_html, unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════
# TAB 5 – Raw Data
# ═══════════════════════════════════════════════════════════════════

with tab_data:
    st.markdown('<div class="section-title">Raw Infusion Claims</div>', unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    soc_filter   = c1.multiselect("SOC Bucket",       ["HOPD","OFFICE_ASC","HOME_INFUSION","OTHER"],
                                  default=["HOPD","OFFICE_ASC","HOME_INFUSION","OTHER"])
    lob_filter   = c2.multiselect("Line of Business", ["Commercial","Medicare","Medicaid","OTHER"],
                                  default=["Commercial","Medicare","Medicaid","OTHER"])
    month_filter = c3.text_input("Month (YYYY-MM, blank = all)", "")

    try:
        where_parts, params = ["paid_flag = 'Y'"], []
        if soc_filter:
            where_parts.append("soc_bucket = ANY(%s)")
            params.append(soc_filter)
        if lob_filter:
            where_parts.append("lob = ANY(%s)")
            params.append(lob_filter)
        if month_filter.strip():
            where_parts.append("service_month = %s")
            params.append(month_filter.strip())

        df_claims = query(
            f"""
            SELECT claim_id, member_id, service_month, service_date,
                   allowed_amount, units, hcpcs_cpt_code, soc_bucket,
                   lob, facility_id, region, revenue_code
            FROM infusion_claims
            WHERE {" AND ".join(where_parts)}
            ORDER BY service_date DESC
            LIMIT 5000
            """,
            params,
        )

        if df_claims.empty:
            st.warning("No claims match the selected filters.")
        else:
            st.caption(f"Showing {len(df_claims):,} claims (max 5,000)")
            c1, c2, c3, c4 = st.columns(4)
            raw_kpis = [
                (c1, "CLAIMS",          f"{len(df_claims):,}",                                                       "primary"),
                (c2, "TOTAL ALLOWED",   f"${df_claims['allowed_amount'].astype(float).sum():,.0f}",                  "primary"),
                (c3, "UNIQUE MEMBERS",  f"{df_claims['member_id'].nunique():,}",                                     "primary"),
                (c4, "AVG ALLOWED",     f"${df_claims['allowed_amount'].astype(float).mean():,.2f}",                 "primary"),
            ]
            for col, label, value, cls in raw_kpis:
                col.markdown(f"""
<div class="kpi-card {cls}">
  <div class="kpi-label">{label}</div>
  <div class="kpi-value">{value}</div>
</div>""", unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
            st.dataframe(df_claims, use_container_width=True, hide_index=True)
            st.download_button("⬇ Download CSV", data=df_claims.to_csv(index=False),
                               file_name="infusion_claims_export.csv", mime="text/csv")

    except Exception as e:
        st.error(f"Could not load claims: {e}")
        st.info("Run the pipeline first.")
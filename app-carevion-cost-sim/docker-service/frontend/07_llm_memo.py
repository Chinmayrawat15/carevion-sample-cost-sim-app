"""
Step 7 – LLM Executive Memo + Internal Action Plan

Uses the Gemini API to generate:
  1. A 1-page executive memo (plain language, structured bullets)
  2. A 1-page internal action plan (UM + Network actions, KPIs, timeline)

Falls back to a deterministic template if Gemini is not reachable or
GEMINI_API_KEY is not set.

Model: configured in config.py (GEMINI_MODEL). Default: gemini-2.0-flash
Set your key in .env:  GEMINI_API_KEY=your-key-here

Output is written to output/memo_<alert_id>.txt
"""

import json
import datetime
import requests
from pathlib import Path
from config import GEMINI_API_KEY, GEMINI_MODEL

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent"
)


# ------------------------------------------------------------------ #
# Template fallback
# ------------------------------------------------------------------ #

def _build_intra_soc_section(intra_soc: list) -> str:
    """Build the intra-SOC facility optimization text block."""
    if not intra_soc:
        return "  No intra-SOC facility optimization opportunities identified.\n"

    lines = []
    buckets = {}
    for s in intra_soc:
        buckets.setdefault(s["soc_bucket"], []).append(s)

    for bucket, scenarios in buckets.items():
        fac_count = scenarios[0].get('expensive_fac_count', 1)
        lines.append(f"  Within {bucket}:")
        lines.append(
            f"    Above-median-cost facilities ({fac_count}): "
            f"blended ${scenarios[0]['expensive_unit_cost']:,.0f}/unit"
        )
        lines.append(
            f"    Cheapest alternative: {scenarios[0]['target_facility_id']} "
            f"(${scenarios[0]['target_unit_cost']:,.0f}/unit)"
        )
        lines.append("")
        for s in scenarios:
            pct_label = f"{int(s['steerage_pct']*100)}%"
            lines.append(f"    Scenario ({pct_label} intra-{bucket} steerage):")
            lines.append(
                f"      • Steer {s['steered_units']:,} of "
                f"{s['expensive_units']:,} above-median units to cheaper facility"
            )
            lines.append(f"      • Monthly savings: ${s['monthly_savings']:+,.0f}")
            lines.append(f"      • Quarterly estimate: ${s['quarterly_savings_est']:+,.0f}")
            lines.append("")

    return "\n".join(lines)


def _build_memo_template(alert: dict, radar: dict, sim_groups: list, intra_soc: list = None) -> str:
    month   = alert["service_month"]
    vp      = alert.get("variance_pct", 0) * 100
    va      = alert.get("variance_abs", 0)
    pmpm_a  = alert.get("pmpm_actual", 0)
    pmpm_e  = alert.get("pmpm_expected", 0)

    all_scenarios = sim_groups[0]["scenarios"] if sim_groups else []
    scen_a = next((s for s in all_scenarios if "10%" in s["scenario_name"]), {})
    scen_b = next((s for s in all_scenarios if "20%" in s["scenario_name"]), {})

    hopd_rate   = scen_a.get("hopd_unit_cost_baseline", 0)
    office_rate = scen_a.get("office_asc_unit_cost_target", 0)
    steerage_saves = hopd_rate > office_rate
    cost_direction = "saves" if steerage_saves else "increases spend"
    alt_action = (
        f"Steerage to Office/ASC reduces unit cost "
        f"(HOPD avg ${hopd_rate:.0f} vs Office/ASC avg ${office_rate:.0f})."
        if steerage_saves
        else (
            f"Note: In this period, HOPD avg unit cost (${hopd_rate:.0f}) is LOWER "
            f"than Office/ASC (${office_rate:.0f}). Savings from volume steerage are "
            f"limited; focus instead on HOME_INFUSION expansion and HOPD rate negotiation."
        )
    )

    hopd_row = next(
        (r for r in radar.get("soc_rows", []) if r["soc_bucket"] == "HOPD"), {}
    )
    top_fac = ", ".join(
        f.get("facility_id", "N/A") for f in radar.get("top_facilities", [])[:3]
    ) or "N/A"

    hopd_share_prev = hopd_row.get('share_prev', 0) * 100
    hopd_share_curr = hopd_row.get('share_curr', 0) * 100
    hopd_direction  = "rose" if hopd_share_curr >= hopd_share_prev else "fell"
    today = datetime.date.today().strftime("%B %d, %Y")
    return f"""
==============================================================
EXECUTIVE MEMO – INFUSION COST ALERT
==============================================================
Period:  {month}
Date:    {today}

WHAT HAPPENED
• Infusion Allowed PMPM was ${pmpm_a:,.2f} vs. expected ${pmpm_e:,.2f}
• That is +{vp:.1f}% above baseline (${va:+,.0f} absolute variance)
• Sentinel confidence score: {alert.get("confidence_score", 0):.2f}

WHY IT HAPPENED – SITE-OF-CARE SHIFT
• HOPD volume share {hopd_direction} from {hopd_share_prev:.0f}% → {hopd_share_curr:.0f}%
  (Δ {hopd_row.get('delta_share',0)*100:+.1f} percentage points)
• HOPD carries ~{(hopd_row.get('pmpm_curr',0) / max(pmpm_a,1))*100:.0f}% of the total infusion PMPM
• Top driving facilities: {top_fac}
• Volume effect: ${hopd_row.get('volume_effect',0):+,.0f}  |  Mix effect: ${hopd_row.get('mix_effect',0):+,.0f}  |  Price effect: ${hopd_row.get('price_effect',0):+,.0f}

SIMULATION – HOW TO BRING IT DOWN
  Cost context: {alt_action}

  Scenario A (10% steerage to Office/ASC):
    • Steer {scen_a.get('steered_units',0):,} of {scen_a.get('hopd_units_baseline',0):,} HOPD units → OFFICE_ASC
    • Effect on monthly spend: ${scen_a.get('monthly_savings',0):+,.0f}  ({cost_direction})
    • Quarterly estimate: ${scen_a.get('quarterly_savings_estimate',0):+,.0f}

  Scenario B (20% steerage to Office/ASC):
    • Steer {scen_b.get('steered_units',0):,} of {scen_b.get('hopd_units_baseline',0):,} HOPD units → OFFICE_ASC
    • Effect on monthly spend: ${scen_b.get('monthly_savings',0):+,.0f}  ({cost_direction})
    • Quarterly estimate: ${scen_b.get('quarterly_savings_estimate',0):+,.0f}

SIMULATION – INTRA-SOC FACILITY OPTIMIZATION
{_build_intra_soc_section(intra_soc)}
RECOMMENDED PATH
• Engage top 3 HOPD facilities ({top_fac}) with network steerage guidance
• Update UM rules: add site-of-care flag for HCPCS 96413, 96415, 96416 at HOPD settings
• {"Target Scenario B (20%) over next quarter" if steerage_saves else "Focus on HOME_INFUSION expansion + HOPD rate renegotiation"}; monitor PMPM monthly

KEY KPIs TO TRACK
• Infusion Allowed PMPM (monthly)
• HOPD share of infusion units (%)
• Appeals rate post-steerage
• Quarterly savings realised vs. estimate

==============================================================
INTERNAL ACTION PLAN
==============================================================
UM ACTIONS
  □ Add HOPD site-of-care flag for high-cost infusion HCPCS codes
  □ Require clinical justification for HOPD infusion when OFFICE_ASC available
  □ Expedite prior-auth review for facilities {top_fac}

NETWORK ACTIONS
  □ Notify top 3 HOPD facilities; share cost comparison data
  □ Expand Office/ASC preferred-network tier in high-HOPD regions
  □ Negotiate volume-based steerage incentives with {top_fac.split(',')[0].strip() if top_fac else 'key facilities'}

TIMELINE
  Month 1: UM rule update + facility outreach
  Month 2: Track HOPD share weekly; escalate if no change
  Month 3: Quarterly savings review; adjust scenario target

REPORTING CADENCE
  Weekly:    HOPD unit share dashboard
  Monthly:   PMPM actual vs. expected sentinel report
  Quarterly: Savings realisation vs. estimate

==============================================================
"""


# ------------------------------------------------------------------ #
# Prompt builder
# ------------------------------------------------------------------ #

def _build_prompt(alert: dict, radar: dict, sim_groups: list, intra_soc: list = None) -> str:
    data = {
        "alert":               alert,
        "radar":               radar,
        "simulations":         sim_groups,
        "intra_soc_simulations": intra_soc or [],
    }
    return f"""You are writing a precise internal medical cost-control memo for a healthcare executive audience.

Use ONLY the facts in the JSON below. Do NOT invent numbers.
Be directionally accurate:
- If PMPM actual > PMPM expected → say it is above expected
- If a steerage scenario has negative savings → say it increases spend
- If a steerage scenario has positive savings → say it saves money

JSON:
{json.dumps(data, default=str)}

1. EXECUTIVE MEMO (1 page)
   - What happened (PMPM actual vs expected, % variance)
   - Why it happened (SOC shift, top facilities, decomposition)
   - What we can do:
     a) Cross-SOC steerage (Scenario A 10%, Scenario B 20% – moving HOPD → OFFICE_ASC)
     b) Intra-SOC facility optimization (routing volume from expensive to cheaper
        facilities WITHIN the same site of care) – include facility IDs, unit costs,
        steered units, and savings estimates
   - Recommended path + key KPIs

2. INTERNAL ACTION PLAN (1 page)
   - UM actions (rules, prior auth)
   - Network actions (facility outreach, preferred tiers, intra-SOC rerouting)
   - Timeline (Month 1/2/3)
   - Reporting cadence

Rules:
- Use short, direct bullets — no filler language
- Use exact dollar figures and facility IDs from the JSON
- Do not use jargon unless it appears in the data
- Report increases and decreases exactly as shown in the JSON
- Total length: under 500 words
- Today's date: {datetime.date.today().strftime("%B %d, %Y")}
"""


# ------------------------------------------------------------------ #
# Gemini API call
# ------------------------------------------------------------------ #

def _call_gemini(prompt: str) -> str:
    """
    POST to the Gemini generateContent endpoint.
    Raises requests.HTTPError on non-200 or ValueError if response is malformed.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not set in .env")

    url = GEMINI_ENDPOINT.format(model=GEMINI_MODEL)
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }
    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 1024,
        },
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()

    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        raise ValueError(f"Unexpected Gemini response structure: {data}") from exc


# ------------------------------------------------------------------ #
# Public interface
# ------------------------------------------------------------------ #

def generate_memo(alert: dict, radar: dict, sim_groups: list, intra_soc: list = None) -> tuple[str, str]:
    """
    Returns (memo_text, source_label).
    Tries Gemini first; falls back to deterministic template on any error.
    """
    prompt = _build_prompt(alert, radar, sim_groups, intra_soc)
    try:
        memo_text = _call_gemini(prompt)
        source = f"Gemini ({GEMINI_MODEL})"
    except Exception as e:
        print(f"  [WARN] Gemini unavailable ({e}); falling back to template.")
        memo_text = _build_memo_template(alert, radar, sim_groups, intra_soc)
        source = "template (set GEMINI_API_KEY in .env to use Gemini)"
    return memo_text, source


def run_memo_pipeline(alerts: list, radar_results: list, sim_groups_all: list, intra_soc_all: list = None):
    radar_map = {r["alert_id"]: r for r in radar_results}
    sim_map   = {s["alert_id"]: s for s in sim_groups_all}
    intra_map = {i["alert_id"]: i["intra_scenarios"] for i in (intra_soc_all or [])}

    for alert in alerts[:1]:
        radar      = radar_map.get(alert["alert_id"], {"soc_rows": [], "top_facilities": []})
        sim        = sim_map.get(alert["alert_id"])
        sim_groups = [sim] if sim else []
        intra      = intra_map.get(alert["alert_id"], [])

        memo_text, source = generate_memo(alert, radar, sim_groups, intra)

        out_path = OUTPUT_DIR / f"memo_alert_{alert['alert_id']}_{alert['service_month']}.txt"
        out_path.write_text(memo_text)

        print(f"\n[07] Memo written → {out_path}  (source: {source})")
        print("─" * 70)
        print(memo_text[:1200] + ("…\n[truncated – see file]" if len(memo_text) > 1200 else ""))
        print("─" * 70)


# ------------------------------------------------------------------ #
# Standalone entry point
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    import psycopg2
    from collections import defaultdict
    from config import DB_CONFIG, SNAPSHOT_ID

    conn = psycopg2.connect(**DB_CONFIG)
    cur  = conn.cursor()

    cur.execute(
        """
        SELECT a.alert_id, a.service_month, m.member_months,
               m.allowed_pmpm_actual, m.allowed_pmpm_expected,
               a.variance_pct, a.variance_abs, m.confidence_score
        FROM infusion_alerts a
        JOIN infusion_monthly_metrics m
          ON m.snapshot_id = a.snapshot_id AND m.service_month = a.service_month
        WHERE a.snapshot_id = %s
        ORDER BY a.variance_pct DESC
        """,
        (SNAPSHOT_ID,),
    )
    alerts = [
        {
            "alert_id": r[0], "service_month": r[1], "member_months": r[2],
            "pmpm_actual": float(r[3]), "pmpm_expected": float(r[4]),
            "variance_pct": float(r[5]), "variance_abs": float(r[6]),
            "confidence_score": float(r[7]),
        }
        for r in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT alert_id, analysis_month, soc_bucket,
               share_prev, share_curr, delta_share,
               pmpm_prev, pmpm_curr, delta_pmpm,
               volume_effect, mix_effect, price_effect,
               facility_id, delta_allowed
        FROM radar_soc_results
        WHERE snapshot_id = %s
        ORDER BY alert_id, analysis_month
        """,
        (SNAPSHOT_ID,),
    )
    radar_rows_raw = cur.fetchall()

    cur.execute(
        """
        SELECT alert_id, scenario_name, steerage_pct,
               hopd_units_baseline, hopd_cost_baseline, hopd_unit_cost_baseline,
               office_asc_unit_cost_target, steered_units,
               simulated_cost, quarterly_savings_estimate
        FROM sim_steerage_results
        WHERE snapshot_id = %s
        ORDER BY alert_id, steerage_pct
        """,
        (SNAPSHOT_ID,),
    )
    sim_rows_raw = cur.fetchall()
    cur.close()
    conn.close()

    # Reconstruct radar_results
    radar_map_raw = defaultdict(lambda: {"soc_rows": [], "top_facilities": []})
    for r in radar_rows_raw:
        aid = r[0]
        if r[12]:
            radar_map_raw[aid]["top_facilities"].append(
                {"facility_id": r[12], "delta_allowed": float(r[13] or 0)}
            )
        else:
            radar_map_raw[aid]["soc_rows"].append({
                "soc_bucket": r[2],
                "share_prev": float(r[3] or 0), "share_curr": float(r[4] or 0),
                "delta_share": float(r[5] or 0),
                "pmpm_prev": float(r[6] or 0), "pmpm_curr": float(r[7] or 0),
                "delta_pmpm": float(r[8] or 0),
                "volume_effect": float(r[9] or 0), "mix_effect": float(r[10] or 0),
                "price_effect": float(r[11] or 0),
            })
    radar_results = [{"alert_id": aid, **v} for aid, v in radar_map_raw.items()]

    sim_map_raw = defaultdict(list)
    for r in sim_rows_raw:
        sim_map_raw[r[0]].append({
            "scenario_name": r[1], "steerage_pct": float(r[2]),
            "hopd_units_baseline": r[3], "hopd_cost_baseline": float(r[4] or 0),
            "hopd_unit_cost_baseline": float(r[5] or 0),
            "office_asc_unit_cost_target": float(r[6] or 0),
            "steered_units": r[7], "simulated_cost": float(r[8] or 0),
            "monthly_savings": float(r[4] or 0) - float(r[8] or 0),
            "quarterly_savings_estimate": float(r[9] or 0),
        })
    sim_groups_all = [
        {"alert_id": aid, "alert_month": None, "scenarios": scenarios}
        for aid, scenarios in sim_map_raw.items()
    ]

    run_memo_pipeline(alerts, radar_results, sim_groups_all)
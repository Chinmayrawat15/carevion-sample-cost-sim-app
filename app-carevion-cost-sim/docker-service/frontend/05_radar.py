"""
Step 5 – SOC Radar (Single Radar)

For each alert, decomposes the PMPM variance into:
    volume effect  – more/fewer member-months
    mix effect     – shift in SOC bucket share
    price effect   – change in unit cost within each SOC bucket

Then ranks:
    • Top SOC buckets by delta share
    • Top facilities within HOPD by incremental allowed amount

Writes results to radar_soc_results.
"""

import psycopg2
from config import DB_CONFIG, SNAPSHOT_ID, SOC_HOPD


# ------------------------------------------------------------------ #
# helpers
# ------------------------------------------------------------------ #

def fetch_soc_summary(cur, snapshot_id: str, months: list[str]) -> dict:
    """
    Returns { soc_bucket: {units, total_allowed, member_months} }
    aggregated over the given list of service_months.
    """
    if not months:
        return {}
    placeholders = ",".join(["%s"] * len(months))
    cur.execute(
        f"""
        SELECT
            f.soc_bucket,
            SUM(f.units)                        AS units,
            SUM(f.allowed_amount)               AS total_allowed,
            COUNT(DISTINCT f.member_id)         AS members
        FROM infusion_facts_snapshot f
        WHERE f.snapshot_id = %s
          AND f.service_month IN ({placeholders})
        GROUP BY f.soc_bucket
        """,
        [snapshot_id] + months,
    )
    result = {}
    for row in cur.fetchall():
        soc, units, allowed, members = row
        result[soc] = {
            "units": int(units),
            "total_allowed": float(allowed),
            "members": int(members),
        }
    return result


def fetch_hopd_facilities(cur, snapshot_id: str, months: list[str]) -> list:
    """
    Returns top HOPD facilities by total_allowed in the given months.
    """
    if not months:
        return []
    placeholders = ",".join(["%s"] * len(months))
    cur.execute(
        f"""
        SELECT
            f.facility_id,
            SUM(f.allowed_amount)   AS total_allowed,
            SUM(f.units)            AS units,
            COUNT(*)                AS claim_count
        FROM infusion_facts_snapshot f
        WHERE f.snapshot_id = %s
          AND f.service_month IN ({placeholders})
          AND f.soc_bucket = 'HOPD'
          AND f.facility_id IS NOT NULL
        GROUP BY f.facility_id
        ORDER BY total_allowed DESC
        LIMIT 10
        """,
        [snapshot_id] + months,
    )
    return cur.fetchall()


def get_sorted_months(cur, snapshot_id: str) -> list[str]:
    cur.execute(
        """
        SELECT DISTINCT service_month
        FROM infusion_facts_snapshot
        WHERE snapshot_id = %s
        ORDER BY service_month
        """,
        (snapshot_id,),
    )
    return [r[0] for r in cur.fetchall()]


# ------------------------------------------------------------------ #
# Main radar function
# ------------------------------------------------------------------ #

def run_soc_shift_radar(conn, alert: dict, snapshot_id: str = SNAPSHOT_ID):
    """
    Decompose variance for a single alert month.
    Returns a dict summarising the radar output.
    """
    cur = conn.cursor()
    alert_id      = alert["alert_id"]
    alert_month   = alert["service_month"]
    alert_members = alert["member_months"]

    all_months = get_sorted_months(cur, snapshot_id)
    alert_idx  = all_months.index(alert_month) if alert_month in all_months else -1

    # Baseline = up to 3 months before the alert month
    baseline_months = all_months[max(0, alert_idx - 3): alert_idx]
    curr_months     = [alert_month]

    if not baseline_months:
        print(f"[05] No baseline months available for alert {alert_id}; skipping radar.")
        cur.close()
        return {}

    # Fetch aggregated SOC data for both periods
    prev_data = fetch_soc_summary(cur, snapshot_id, baseline_months)
    curr_data = fetch_soc_summary(cur, snapshot_id, curr_months)

    prev_total_units = sum(v["units"] for v in prev_data.values()) or 1
    curr_total_units = sum(v["units"] for v in curr_data.values()) or 1
    prev_total_allowed = sum(v["total_allowed"] for v in prev_data.values()) or 1
    curr_total_allowed = sum(v["total_allowed"] for v in curr_data.values()) or 1

    all_socs = set(prev_data) | set(curr_data)
    radar_rows = []

    for soc in all_socs:
        p = prev_data.get(soc, {"units": 0, "total_allowed": 0, "members": 0})
        c = curr_data.get(soc, {"units": 0, "total_allowed": 0, "members": 0})

        share_prev = p["units"] / prev_total_units
        share_curr = c["units"] / curr_total_units
        delta_share = share_curr - share_prev

        pmpm_prev = p["total_allowed"] / max(alert_members, 1)
        pmpm_curr = c["total_allowed"] / max(alert_members, 1)
        delta_pmpm = pmpm_curr - pmpm_prev

        # Decompose: ΔTotal = volume_eff + mix_eff + price_eff
        # volume_effect = (curr_units - prev_units) * prev_unit_cost
        prev_unit_cost = (p["total_allowed"] / p["units"]) if p["units"] else 0
        curr_unit_cost = (c["total_allowed"] / c["units"]) if c["units"] else 0

        volume_effect = (c["units"] - p["units"]) * prev_unit_cost
        price_effect  = c["units"] * (curr_unit_cost - prev_unit_cost)
        mix_effect    = (c["total_allowed"] - p["total_allowed"]) - volume_effect - price_effect

        radar_rows.append({
            "soc_bucket":    soc,
            "share_prev":    share_prev,
            "share_curr":    share_curr,
            "delta_share":   delta_share,
            "pmpm_prev":     pmpm_prev,
            "pmpm_curr":     pmpm_curr,
            "delta_pmpm":    delta_pmpm,
            "volume_effect": volume_effect,
            "mix_effect":    mix_effect,
            "price_effect":  price_effect,
        })

        cur.execute(
            """
            INSERT INTO radar_soc_results (
                alert_id, snapshot_id, analysis_month, soc_bucket,
                share_prev, share_curr, delta_share,
                pmpm_prev, pmpm_curr, delta_pmpm,
                volume_effect, mix_effect, price_effect,
                facility_id, delta_allowed
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,NULL)
            """,
            (
                alert_id, snapshot_id, alert_month, soc,
                share_prev, share_curr, delta_share,
                pmpm_prev, pmpm_curr, delta_pmpm,
                volume_effect, mix_effect, price_effect,
            ),
        )

    # Facility attribution for HOPD
    hopd_facilities_curr = fetch_hopd_facilities(cur, snapshot_id, curr_months)
    hopd_facilities_prev = fetch_hopd_facilities(cur, snapshot_id, baseline_months)
    prev_fac_map = {r[0]: r[1] for r in hopd_facilities_prev}  # facility_id -> total_allowed

    top_facilities = []
    for fac_id, curr_allowed, units, claim_count in hopd_facilities_curr[:5]:
        prev_allowed = prev_fac_map.get(fac_id, 0.0)
        delta_allowed = float(curr_allowed) - float(prev_allowed)

        cur.execute(
            """
            INSERT INTO radar_soc_results (
                alert_id, snapshot_id, analysis_month, soc_bucket,
                share_prev, share_curr, delta_share,
                pmpm_prev, pmpm_curr, delta_pmpm,
                volume_effect, mix_effect, price_effect,
                facility_id, delta_allowed
            ) VALUES (%s,%s,%s,'HOPD_FACILITY',
                      NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,%s,%s)
            """,
            (alert_id, snapshot_id, alert_month, fac_id, delta_allowed),
        )
        top_facilities.append({
            "facility_id": fac_id,
            "curr_allowed": float(curr_allowed),
            "delta_allowed": delta_allowed,
            "units": units,
        })

    conn.commit()
    cur.close()

    # Sort SOC rows for display
    radar_rows.sort(key=lambda r: abs(r["delta_share"]), reverse=True)
    top_facilities.sort(key=lambda f: f["delta_allowed"], reverse=True)

    radar_result = {
        "alert_id":       alert_id,
        "analysis_month": alert_month,
        "baseline_months": baseline_months,
        "soc_rows":       radar_rows,
        "top_facilities": top_facilities[:3],
        "primary_cause":  "SOC_SHIFT",
        "summary": (
            f"Volume share of {SOC_HOPD} rose from "
            f"{100*next((r['share_prev'] for r in radar_rows if r['soc_bucket']==SOC_HOPD),0):.0f}% "
            f"to "
            f"{100*next((r['share_curr'] for r in radar_rows if r['soc_bucket']==SOC_HOPD),0):.0f}%; "
            f"top facilities: {', '.join(f['facility_id'] or 'N/A' for f in top_facilities[:3])}."
        ),
    }

    print(f"[05] Radar completed for alert_id={alert_id} ({alert_month}).")
    for r in radar_rows:
        print(
            f"     SOC={r['soc_bucket']:15s} | "
            f"share {r['share_prev']*100:.1f}%→{r['share_curr']*100:.1f}% "
            f"(Δ{r['delta_share']*100:+.1f}pp) | "
            f"PMPM ${r['pmpm_curr']:.2f} (Δ${r['delta_pmpm']:+.2f})"
        )

    return radar_result


def run_radar_pipeline(conn, alerts: list, snapshot_id: str = SNAPSHOT_ID) -> list:
    """Run radar for every alert and return list of RadarResult dicts."""
    results = []
    for alert in alerts:
        r = run_soc_shift_radar(conn, alert, snapshot_id)
        if r:
            results.append(r)
    return results


if __name__ == "__main__":
    import psycopg2
    from config import DB_CONFIG, SNAPSHOT_ID

    conn = psycopg2.connect(**DB_CONFIG)
    # Fetch latest alerts from DB to test standalone
    cur = conn.cursor()
    cur.execute(
        """
        SELECT a.alert_id, a.service_month, m.member_months,
               m.allowed_pmpm_actual, m.allowed_pmpm_expected,
               a.variance_pct, a.variance_abs, m.confidence_score
        FROM infusion_alerts a
        JOIN infusion_monthly_metrics m
          ON m.snapshot_id = a.snapshot_id AND m.service_month = a.service_month
        WHERE a.snapshot_id = %s
        """,
        (SNAPSHOT_ID,),
    )
    rows = cur.fetchall()
    cur.close()
    alerts = [
        {
            "alert_id": r[0], "service_month": r[1], "member_months": r[2],
            "pmpm_actual": r[3], "pmpm_expected": r[4],
            "variance_pct": r[5], "variance_abs": r[6], "confidence_score": r[7],
        }
        for r in rows
    ]
    run_radar_pipeline(conn, alerts, SNAPSHOT_ID)
    conn.close()

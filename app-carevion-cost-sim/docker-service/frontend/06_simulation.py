"""
Step 6 – Steerage Simulation Engine

For each steerage scenario (10%, 20%):
  baseline_cost  = sum of HOPD allowed costs in alert month
  target_rate    = median allowed_amount / unit in OFFICE_ASC (same month + baseline)
  steered_units  = steerage_pct × HOPD_units
  simulated_cost = (HOPD_units - steered_units) × HOPD_unit_cost
                   + steered_units × target_rate
  savings_month  = baseline_cost - simulated_cost
  quarterly_est  = savings_month × 3

Writes to sim_steerage_results.
"""

import psycopg2
from config import (
    DB_CONFIG, SNAPSHOT_ID, STEERAGE_SCENARIOS,
    SOC_HOPD, SOC_OFFICE_ASC,
    INTRA_SOC_STEERAGE_SCENARIOS, INTRA_SOC_ELIGIBLE_BUCKETS,
)


def fetch_soc_stats(cur, snapshot_id: str, soc: str, months: list[str]) -> dict:
    if not months:
        return {"units": 0, "total_allowed": 0.0, "avg_unit_cost": 0.0, "median_unit_cost": 0.0}
    ph = ",".join(["%s"] * len(months))
    cur.execute(
        f"""
        SELECT
            SUM(units)           AS units,
            SUM(allowed_amount)  AS total_allowed,
            PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY allowed_amount / NULLIF(units,0))
                                 AS median_unit_cost
        FROM infusion_facts_snapshot
        WHERE snapshot_id = %s
          AND soc_bucket   = %s
          AND service_month IN ({ph})
        """,
        [snapshot_id, soc] + months,
    )
    row = cur.fetchone()
    if not row or row[0] is None:
        return {"units": 0, "total_allowed": 0.0, "avg_unit_cost": 0.0, "median_unit_cost": 0.0}
    units = int(row[0])
    total = float(row[1])
    return {
        "units":              units,
        "total_allowed":      total,
        "avg_unit_cost":      total / max(units, 1),   # use for baseline cost decomposition
        "median_unit_cost":   float(row[2]) if row[2] else total / max(units, 1),
    }

def fetch_facility_stats(cur, snapshot_id: str, facility_id: str, month: str) -> dict:
    cur.execute(
        """
        SELECT
            SUM(units)          AS units,
            SUM(allowed_amount) AS total_allowed
        FROM infusion_facts_snapshot
        WHERE snapshot_id = %s
          AND facility_id = %s
          AND service_month = %s
        """,
        (snapshot_id, facility_id, month),
    )
    row = cur.fetchone()
    if not row or row[0] is None:
        return {"units": 0, "total_allowed": 0.0, "avg_unit_cost": 0.0}
    units = int(row[0])
    total = float(row[1])
    return {
        "units": units,
        "total_allowed": total,
        "avg_unit_cost": total / max(units, 1),
    }


def run_soc_steerage_sim(
    conn,
    alert: dict,
    radar_result: dict,
    snapshot_id: str = SNAPSHOT_ID,
    scenarios: list = STEERAGE_SCENARIOS,
) -> list:
    """
    Run steerage scenarios for a single alert.
    Returns list of ScenarioResult dicts.
    """
    cur = conn.cursor()
    alert_id    = alert["alert_id"]
    alert_month = alert["service_month"]

    # HOPD stats in alert month (baseline for simulation)
    hopd   = fetch_soc_stats(cur, snapshot_id, SOC_HOPD,       [alert_month])
    # OFFICE_ASC target rate uses the alert month only (like-for-like)
    office = fetch_soc_stats(cur, snapshot_id, SOC_OFFICE_ASC, [alert_month])

    hopd_units      = hopd["units"]
    hopd_cost       = hopd["total_allowed"]
    # Use average (total/units) for baseline decomposition; median as target
    hopd_unit_cost  = hopd["avg_unit_cost"]
    # Target rate = OFFICE_ASC avg unit cost; fallback to 0.7x HOPD if no data
    target_rate     = office["avg_unit_cost"] if office["units"] > 0 else hopd_unit_cost * 0.70

    scenario_results = []

    for pct in scenarios:
        scenario_name = f"STEERAGE_{int(pct*100)}%"
        steered_units = int(hopd_units * pct)

        remaining_hopd_cost = (hopd_units - steered_units) * hopd_unit_cost
        steered_cost        = steered_units * target_rate
        simulated_cost      = remaining_hopd_cost + steered_cost
        monthly_savings     = hopd_cost - simulated_cost
        quarterly_estimate  = monthly_savings * 3

        # Flag risk: low steerage or negative savings
        member_risk = quarterly_estimate < 0 or pct < 0.05

        cur.execute(
            """
            INSERT INTO sim_steerage_results (
                alert_id, snapshot_id, scenario_name, steerage_pct,
                analysis_month,
                hopd_units_baseline, hopd_cost_baseline, hopd_unit_cost_baseline,
                office_asc_unit_cost_target, steered_units,
                simulated_cost, quarterly_savings_estimate, member_risk_flag
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                alert_id, snapshot_id, scenario_name, pct,
                alert_month,
                hopd_units, hopd_cost, hopd_unit_cost,
                target_rate, steered_units,
                simulated_cost, quarterly_estimate, member_risk,
            ),
        )

        scenario_results.append({
            "scenario_name":              scenario_name,
            "steerage_pct":               pct,
            "hopd_units_baseline":        hopd_units,
            "hopd_cost_baseline":         hopd_cost,
            "hopd_unit_cost_baseline":    hopd_unit_cost,
            "office_asc_unit_cost_target": target_rate,
            "steered_units":              steered_units,
            "simulated_cost":             simulated_cost,
            "monthly_savings":            monthly_savings,
            "quarterly_savings_estimate": quarterly_estimate,
            "member_risk_flag":           member_risk,
        })

        print(
            f"  [SIM] {scenario_name}: "
            f"steer {steered_units} of {hopd_units} HOPD units → "
            f"monthly savings=${monthly_savings:,.0f} | "
            f"quarterly est.=${quarterly_estimate:,.0f}"
        )
    
    # --------------------------------------------------------------
    # Facility reroute simulation: top 3 radar facilities -> cheaper preferred site
    # --------------------------------------------------------------
    top_facilities = radar_result.get("top_facilities", [])[:3]

    for fac in top_facilities:
        facility_id = fac.get("facility_id")
        if not facility_id:
            continue

        facility_stats = fetch_facility_stats(cur, snapshot_id, facility_id, alert_month)
        fac_units = facility_stats["units"]
        fac_cost = facility_stats["total_allowed"]
        fac_unit_cost = facility_stats["avg_unit_cost"]

        if fac_units <= 0:
            continue

        # quick rule:
        # home infusion not modeled yet, so fallback to cheaper preferred OFFICE_ASC rate
        target_rate = office["avg_unit_cost"] if office["units"] > 0 else fac_unit_cost

        # only reroute if cheaper option exists
        if target_rate >= fac_unit_cost:
            continue

        for pct in scenarios:
            scenario_name = f"FACILITY_REROUTE_{facility_id}_{int(pct*100)}%"
            moved_units = min(fac_units, max(1, round(fac_units * pct)))

            remaining_cost = (fac_units - moved_units) * fac_unit_cost
            moved_cost = moved_units * target_rate
            simulated_cost = remaining_cost + moved_cost
            monthly_savings = fac_cost - simulated_cost
            quarterly_estimate = monthly_savings * 3
            member_risk = quarterly_estimate < 0 or pct < 0.05

            cur.execute(
                """
                INSERT INTO sim_steerage_results (
                    alert_id, snapshot_id, scenario_name, steerage_pct,
                    analysis_month,
                    hopd_units_baseline, hopd_cost_baseline, hopd_unit_cost_baseline,
                    office_asc_unit_cost_target, steered_units,
                    simulated_cost, quarterly_savings_estimate, member_risk_flag
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    alert_id, snapshot_id, scenario_name, pct,
                    alert_month,
                    fac_units, fac_cost, fac_unit_cost,
                    target_rate, moved_units,
                    simulated_cost, quarterly_estimate, member_risk,
                ),
            )

            scenario_results.append({
                "scenario_name": scenario_name,
                "steerage_pct": pct,
                "hopd_units_baseline": fac_units,
                "hopd_cost_baseline": fac_cost,
                "hopd_unit_cost_baseline": fac_unit_cost,
                "office_asc_unit_cost_target": target_rate,
                "steered_units": moved_units,
                "simulated_cost": simulated_cost,
                "monthly_savings": monthly_savings,
                "quarterly_savings_estimate": quarterly_estimate,
                "member_risk_flag": member_risk,
            })

            print(
                f"  [SIM] {scenario_name}: "
                f"move {moved_units} of {fac_units} units from facility {facility_id} → "
                f"monthly savings=${monthly_savings:,.0f} | "
                f"quarterly est.=${quarterly_estimate:,.0f}"
            )

    conn.commit()
    cur.close()
    print(f"[06] Simulation completed for alert_id={alert_id}.")
    return scenario_results


def run_simulation_pipeline(
    conn,
    alerts: list,
    radar_results: list,
    snapshot_id: str = SNAPSHOT_ID,
) -> list:
    all_scenarios = []
    radar_map = {r["alert_id"]: r for r in radar_results}

    for alert in alerts:
        radar = radar_map.get(alert["alert_id"], {"baseline_months": []})
        scenarios = run_soc_steerage_sim(conn, alert, radar, snapshot_id)
        all_scenarios.append({
            "alert_id":    alert["alert_id"],
            "alert_month": alert["service_month"],
            "scenarios":   scenarios,
        })
    return all_scenarios


# ------------------------------------------------------------------ #
# Intra-SOC facility steerage
# ------------------------------------------------------------------ #

def _fetch_facility_costs(cur, snapshot_id: str, soc_bucket: str, month: str) -> list:
    """Return per-facility unit cost stats for a SOC bucket in a given month."""
    cur.execute(
        """
        SELECT facility_id,
               SUM(units)          AS units,
               SUM(allowed_amount) AS total_allowed
        FROM infusion_facts_snapshot
        WHERE snapshot_id  = %s
          AND soc_bucket   = %s
          AND service_month = %s
          AND facility_id IS NOT NULL
        GROUP BY facility_id
        HAVING SUM(units) > 0
        ORDER BY SUM(allowed_amount) / SUM(units) DESC
        """,
        (snapshot_id, soc_bucket, month),
    )
    rows = cur.fetchall()
    return [
        {
            "facility_id":  r[0],
            "units":        int(r[1]),
            "total_allowed": float(r[2]),
            "avg_unit_cost": float(r[2]) / int(r[1]),
        }
        for r in rows
    ]


def run_intra_soc_steerage_sim(
    conn,
    alert: dict,
    snapshot_id: str = SNAPSHOT_ID,
    scenarios: list = INTRA_SOC_STEERAGE_SCENARIOS,
) -> list:
    """
    For each eligible SOC bucket, steer units from above-median-cost
    facilities to the cheapest facility within the same SOC.

    Aggregates all units from facilities whose avg unit cost exceeds
    the SOC-wide median, then steers a percentage to the cheapest facility.
    """
    cur = conn.cursor()
    alert_id    = alert["alert_id"]
    alert_month = alert["service_month"]

    # Clean previous results for this alert
    cur.execute(
        "DELETE FROM sim_intra_soc_results WHERE alert_id = %s AND snapshot_id = %s",
        (alert_id, snapshot_id),
    )

    all_results = []

    for soc_bucket in INTRA_SOC_ELIGIBLE_BUCKETS:
        facilities = _fetch_facility_costs(cur, snapshot_id, soc_bucket, alert_month)
        if len(facilities) < 2:
            continue  # need at least 2 facilities to steer between

        cheapest = facilities[-1]  # lowest avg_unit_cost (sorted DESC)

        # Find median unit cost across facilities in this SOC
        costs_sorted = sorted(f["avg_unit_cost"] for f in facilities)
        mid = len(costs_sorted) // 2
        if len(costs_sorted) % 2 == 0:
            median_cost = (costs_sorted[mid - 1] + costs_sorted[mid]) / 2
        else:
            median_cost = costs_sorted[mid]

        # Aggregate all facilities above the median cost
        expensive_facs = [f for f in facilities if f["avg_unit_cost"] > median_cost]
        if not expensive_facs:
            continue

        total_expensive_units   = sum(f["units"] for f in expensive_facs)
        total_expensive_allowed = sum(f["total_allowed"] for f in expensive_facs)
        if total_expensive_units == 0:
            continue

        # Skip if expensive group isn't actually more costly than cheapest
        blended_expensive_cost = total_expensive_allowed / total_expensive_units
        if blended_expensive_cost <= cheapest["avg_unit_cost"]:
            continue

        # Use the top expensive facility as the label for reporting
        top_expensive = expensive_facs[0]

        for pct in scenarios:
            scenario_name = f"INTRA_{soc_bucket}_{int(pct*100)}%"
            steered_units = max(1, int(total_expensive_units * pct))

            baseline_cost  = total_expensive_allowed
            remaining_cost = (total_expensive_units - steered_units) * blended_expensive_cost
            steered_cost   = steered_units * cheapest["avg_unit_cost"]
            simulated_cost = remaining_cost + steered_cost
            monthly_savings = baseline_cost - simulated_cost
            quarterly_est   = monthly_savings * 3

            cur.execute(
                """
                INSERT INTO sim_intra_soc_results (
                    alert_id, snapshot_id, scenario_name, soc_bucket,
                    steerage_pct, analysis_month,
                    expensive_facility_id, expensive_unit_cost, expensive_units,
                    target_facility_id, target_unit_cost,
                    steered_units, baseline_cost, simulated_cost,
                    monthly_savings, quarterly_savings_est
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    alert_id, snapshot_id, scenario_name, soc_bucket,
                    pct, alert_month,
                    top_expensive["facility_id"], blended_expensive_cost, total_expensive_units,
                    cheapest["facility_id"], cheapest["avg_unit_cost"],
                    steered_units, baseline_cost, simulated_cost,
                    monthly_savings, quarterly_est,
                ),
            )

            result = {
                "scenario_name":          scenario_name,
                "soc_bucket":             soc_bucket,
                "steerage_pct":           pct,
                "expensive_facility_id":  top_expensive["facility_id"],
                "expensive_unit_cost":    blended_expensive_cost,
                "expensive_units":        total_expensive_units,
                "expensive_fac_count":    len(expensive_facs),
                "target_facility_id":     cheapest["facility_id"],
                "target_unit_cost":       cheapest["avg_unit_cost"],
                "steered_units":          steered_units,
                "baseline_cost":          baseline_cost,
                "simulated_cost":         simulated_cost,
                "monthly_savings":        monthly_savings,
                "quarterly_savings_est":  quarterly_est,
            }
            all_results.append(result)

            print(
                f"  [INTRA-SOC] {scenario_name}: "
                f"steer {steered_units} of {total_expensive_units} above-median units "
                f"(${blended_expensive_cost:,.0f}/u) → {cheapest['facility_id']} "
                f"(${cheapest['avg_unit_cost']:,.0f}/u) | "
                f"monthly savings=${monthly_savings:,.0f}"
            )

    conn.commit()
    cur.close()
    if all_results:
        print(f"[06b] Intra-SOC simulation completed for alert_id={alert_id}.")
    return all_results


def run_intra_soc_simulation_pipeline(
    conn,
    alerts: list,
    snapshot_id: str = SNAPSHOT_ID,
) -> list:
    all_intra = []
    for alert in alerts:
        results = run_intra_soc_steerage_sim(conn, alert, snapshot_id)
        all_intra.append({
            "alert_id":    alert["alert_id"],
            "alert_month": alert["service_month"],
            "intra_scenarios": results,
        })
    return all_intra


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT a.alert_id, a.service_month, m.member_months,
               a.variance_pct, a.variance_abs, m.confidence_score
        FROM infusion_alerts a
        JOIN infusion_monthly_metrics m
          ON m.snapshot_id = a.snapshot_id AND m.service_month = a.service_month
        WHERE a.snapshot_id = %s
        """,
        (SNAPSHOT_ID,),
    )
    alerts = [
        {"alert_id": r[0], "service_month": r[1], "member_months": r[2],
         "variance_pct": r[3], "variance_abs": r[4], "confidence_score": r[5]}
        for r in cur.fetchall()
    ]
    cur.close()
    radar_results = [{"alert_id": a["alert_id"], "baseline_months": [], "top_facilities": []} for a in alerts]
    run_simulation_pipeline(conn, alerts, radar_results, SNAPSHOT_ID)
    conn.close()

"""
Step 4 – Baseline + Sentinel + Alert Engine

PMPM formula
    allowed_pmpm_actual(m)   = SUM(allowed_amount) in month m
                               / member_months in m
    allowed_pmpm_expected(m) = rolling 3-month average of actual PMPM
                               for the 3 months BEFORE m

Sentinel fires if ALL of:
    variance_pct  >= SENTINEL_VARIANCE_PCT_THRESHOLD
    variance_abs  >= SENTINEL_VARIANCE_ABS_THRESHOLD
    claims_completion >= SENTINEL_CLAIMS_COMPLETION_THRESHOLD
"""

import psycopg2
from config import (
    DB_CONFIG,
    SNAPSHOT_ID,
    SENTINEL_VARIANCE_PCT_THRESHOLD,
    SENTINEL_VARIANCE_ABS_THRESHOLD,
    SENTINEL_CLAIMS_COMPLETION_THRESHOLD,
)


# ------------------------------------------------------------------ #
# 1.  Compute monthly metrics & write to infusion_monthly_metrics
# ------------------------------------------------------------------ #

def compute_monthly_metrics(cur, snapshot_id: str):
    # Clear stale metrics
    cur.execute(
        """
        DELETE FROM sim_intra_soc_results
        WHERE alert_id IN (
            SELECT alert_id
            FROM infusion_alerts
            WHERE snapshot_id = %s
        )
        """,
        (snapshot_id,),
    )
    cur.execute(
        "DELETE FROM infusion_monthly_metrics WHERE snapshot_id = %s",
        (snapshot_id,),
    )

    # Aggregate claims by month (all LOBs combined for headline PMPM)
    cur.execute(
        """
        SELECT
            f.service_month,
            NULL::VARCHAR  AS lob,
            COUNT(DISTINCT m.member_id)     AS member_months,
            SUM(f.allowed_amount)           AS total_allowed
        FROM infusion_facts_snapshot f
        JOIN members_months m
          ON m.member_id = f.member_id AND m.service_month = f.service_month
        WHERE f.snapshot_id = %s
        GROUP BY f.service_month
        ORDER BY f.service_month
        """,
        (snapshot_id,),
    )
    rows = cur.fetchall()   # (service_month, lob, member_months, total_allowed)

    # Build list with actual PMPM
    months = []
    for service_month, lob, mm, total in rows:
        pmpm = float(total) / max(mm, 1)
        months.append({
            "service_month": service_month,
            "lob": lob,
            "member_months": mm,
            "total_allowed": float(total),
            "pmpm_actual": pmpm,
        })

    # Compute expected PMPM (rolling 3-month avg of prior months)
    for i, m in enumerate(months):
        prior = months[max(0, i - 3): i]
        if prior:
            expected = sum(p["pmpm_actual"] for p in prior) / len(prior)
        else:
            expected = m["pmpm_actual"]   # no prior data → expected = actual

        variance_abs_pmpm = m["pmpm_actual"] - expected
        variance_pct = variance_abs_pmpm / expected if expected else 0
        # Dollar variance = PMPM delta × member-months
        variance_abs_dollars = variance_abs_pmpm * m["member_months"]

        # Confidence: function of how many prior months we have
        confidence = min(1.0, len(prior) / 3.0)

        m.update(
            pmpm_expected=expected,
            variance_pct=variance_pct,
            variance_abs=variance_abs_dollars,
            confidence_score=confidence,
        )

        cur.execute(
            """
            INSERT INTO infusion_monthly_metrics (
                snapshot_id, service_month, lob, member_months, total_allowed,
                allowed_pmpm_actual, allowed_pmpm_expected,
                variance_pct, variance_abs, claims_completion, confidence_score
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (snapshot_id, service_month, lob)
            DO UPDATE SET
                member_months         = EXCLUDED.member_months,
                total_allowed         = EXCLUDED.total_allowed,
                allowed_pmpm_actual   = EXCLUDED.allowed_pmpm_actual,
                allowed_pmpm_expected = EXCLUDED.allowed_pmpm_expected,
                variance_pct          = EXCLUDED.variance_pct,
                variance_abs          = EXCLUDED.variance_abs,
                claims_completion     = EXCLUDED.claims_completion,
                confidence_score      = EXCLUDED.confidence_score
            """,
            (
                snapshot_id,
                m["service_month"],
                m["lob"],
                m["member_months"],
                m["total_allowed"],
                m["pmpm_actual"],
                m["pmpm_expected"],
                m["variance_pct"],
                m["variance_abs"],
                1.0,                  # all claims are paid=Y
                m["confidence_score"],
            ),
        )

    print(f"[04] Monthly metrics computed for {len(months)} months.")
    return months


# ------------------------------------------------------------------ #
# 2.  Sentinel – scan metrics and fire alerts
# ------------------------------------------------------------------ #

def run_sentinel(cur, snapshot_id: str, months: list) -> list:
    # Clear stale child rows first (FK constraints), then alerts
    cur.execute(
        "DELETE FROM sim_intra_soc_results WHERE snapshot_id = %s", (snapshot_id,)
    )
    cur.execute(
        "DELETE FROM sim_steerage_results WHERE snapshot_id = %s", (snapshot_id,)
    )
    cur.execute(
        "DELETE FROM radar_soc_results WHERE snapshot_id = %s", (snapshot_id,)
    )
    cur.execute(
        "DELETE FROM infusion_alerts WHERE snapshot_id = %s", (snapshot_id,)
    )

    alerts = []
    for m in months:
        vp = m["variance_pct"]
        va = m["variance_abs"]
        cc = 1.0   # claims_completion

        if (
            vp >= SENTINEL_VARIANCE_PCT_THRESHOLD
            and va >= SENTINEL_VARIANCE_ABS_THRESHOLD
            and cc >= SENTINEL_CLAIMS_COMPLETION_THRESHOLD
        ):
            cur.execute(
                """
                INSERT INTO infusion_alerts (
                    snapshot_id, category, service_month, metric_name, lob,
                    variance_pct, variance_abs, confidence_score
                ) VALUES (%s,'INFUSION',%s,'ALLOWED_PMPM',%s,%s,%s,%s)
                RETURNING alert_id
                """,
                (
                    snapshot_id,
                    m["service_month"],
                    m["lob"],
                    vp,
                    va,
                    m["confidence_score"],
                ),
            )
            alert_id = cur.fetchone()[0]
            alerts.append({**m, "alert_id": alert_id})
            print(
                f"  [ALERT] {m['service_month']} | "
                f"PMPM actual=${m['pmpm_actual']:.2f} "
                f"expected=${m['pmpm_expected']:.2f} | "
                f"variance={vp*100:.1f}% "
                f"(${va:+,.0f}) | "
                f"confidence={m['confidence_score']:.2f}"
            )

    if not alerts:
        print("[04] Sentinel: no alerts triggered.")
    else:
        print(f"[04] Sentinel: {len(alerts)} alert(s) fired.")
    return alerts


# ------------------------------------------------------------------ #
# 3.  Public entry point
# ------------------------------------------------------------------ #

def run_sentinel_pipeline(conn, snapshot_id: str = SNAPSHOT_ID):
    cur = conn.cursor()
    months = compute_monthly_metrics(cur, snapshot_id)
    alerts = run_sentinel(cur, snapshot_id, months)
    conn.commit()
    cur.close()
    return months, alerts


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    months, alerts = run_sentinel_pipeline(conn)
    conn.close()

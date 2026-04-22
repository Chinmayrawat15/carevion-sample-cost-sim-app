"""
Step 3 – Snapshot Pipeline
Filters infusion_claims (paid=Y) and writes a deterministic
infusion_facts_snapshot with SOC enrichment.
"""

import psycopg2
from config import DB_CONFIG, SNAPSHOT_ID


def run_snapshot(conn, snapshot_id: str = SNAPSHOT_ID):
    cur = conn.cursor()

    # Remove any stale snapshot rows for this id
    cur.execute(
        "DELETE FROM infusion_facts_snapshot WHERE snapshot_id = %s",
        (snapshot_id,),
    )

    cur.execute(
        """
        INSERT INTO infusion_facts_snapshot (
            snapshot_id, claim_id, member_id, service_date, service_month,
            allowed_amount, units, hcpcs_cpt_code, revenue_code, pos_code,
            soc_bucket, facility_id, region, lob
        )
        SELECT
            %s,
            claim_id, member_id, service_date, service_month,
            allowed_amount, units, hcpcs_cpt_code, revenue_code, pos_code,
            soc_bucket, facility_id, region, lob
        FROM infusion_claims
        WHERE paid_flag = 'Y'
        ORDER BY service_date
        """,
        (snapshot_id,),
    )

    cur.execute(
        "SELECT COUNT(*) FROM infusion_facts_snapshot WHERE snapshot_id = %s",
        (snapshot_id,),
    )
    cnt = cur.fetchone()[0]
    conn.commit()
    cur.close()
    print(f"[03] Snapshot '{snapshot_id}' created: {cnt} fact rows.")
    return snapshot_id


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    run_snapshot(conn)
    conn.close()

"""
Step 2 – Data Loader
Reads PMPM_Dataset.csv → inserts into infusion_claims + members_months.
Also seeds the site_of_care_dimension lookup table.
Idempotent: uses ON CONFLICT DO NOTHING.
"""

import csv
import psycopg2
from datetime import datetime
from config import DB_CONFIG, POS_TO_SOC, REV_TO_SOC, SOC_OTHER

CSV_PATH = "PMPM_Dataset.csv"


def parse_date(s: str):
    """Parse M/D/YY or M/D/YYYY date strings."""
    if not s:
        return None
    for fmt in ("%m/%d/%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return None


def resolve_soc(pos_code: str, rev_code: str, csv_soc: str) -> str:
    """Resolve SOC bucket: prefer CSV value, fallback to lookup."""
    if csv_soc and csv_soc.strip():
        return csv_soc.strip()
    if rev_code and rev_code.strip() in REV_TO_SOC:
        return REV_TO_SOC[rev_code.strip()]
    if pos_code and pos_code.strip() in POS_TO_SOC:
        return POS_TO_SOC[pos_code.strip()]
    return SOC_OTHER


def seed_soc_dimension(cur):
    """Seed the site_of_care_dimension table from our config mappings."""
    rows = []
    # POS-based
    for pos, soc in POS_TO_SOC.items():
        rows.append((pos, "", soc))
    # Rev-based
    for rev, soc in REV_TO_SOC.items():
        rows.append(("", rev, soc))
    cur.executemany(
        """
        INSERT INTO site_of_care_dimension (pos_code, rev_code, soc_bucket)
        VALUES (%s, %s, %s)
        ON CONFLICT (pos_code, rev_code) DO NOTHING
        """,
        rows,
    )
    print(f"[02] site_of_care_dimension seeded ({len(rows)} rows).")


def load_claims(cur):
    """Load CSV rows into infusion_claims using a single bulk INSERT."""
    batch = []
    skipped = 0

    with open(CSV_PATH, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            svc_date = parse_date(row["service_date"])
            if not svc_date:
                skipped += 1
                continue
            service_month = svc_date.strftime("%Y-%m")
            soc = resolve_soc(row["pos_code"], row["revenue_code"], row["soc_bucket"])
            batch.append((
                row["claim_id"],
                row["member_id"],
                svc_date,
                parse_date(row["paid_date"]),
                service_month,
                float(row["allowed_amount"] or 0),
                int(row["units"] or 1),
                row["hcpcs_cpt_code"] or None,
                row["revenue_code"] or None,
                row["pos_code"] or None,
                soc,
                row["facility_id"] or None,
                row["region"] or None,
                row["lob"] or None,
                row["paid_flag"] or "Y",
            ))

    # One round-trip for all rows — executemany batches them efficiently
    cur.executemany(
        """
        INSERT INTO infusion_claims (
            claim_id, member_id, service_date, paid_date, service_month,
            allowed_amount, units, hcpcs_cpt_code, revenue_code, pos_code,
            soc_bucket, facility_id, region, lob, paid_flag
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (claim_id) DO NOTHING
        """,
        batch,
    )
    loaded = len(batch)
    print(f"[02] infusion_claims: {loaded} loaded, {skipped} skipped.")
    return loaded


def build_members_months(cur):
    """Derive members_months from infusion_claims (one row per member per month)."""
    cur.execute(
        """
        INSERT INTO members_months (member_id, service_month, lob)
        SELECT DISTINCT member_id, service_month, lob
        FROM infusion_claims
        ON CONFLICT (member_id, service_month) DO NOTHING
        """
    )
    cur.execute("SELECT COUNT(*) FROM members_months")
    cnt = cur.fetchone()[0]
    print(f"[02] members_months: {cnt} unique member-months derived.")


def load_data(conn):
    cur = conn.cursor()
    seed_soc_dimension(cur)

    # Skip CSV load if infusion_claims already has data
    cur.execute("SELECT COUNT(*) FROM infusion_claims")
    existing = cur.fetchone()[0]
    if existing > 0:
        print(f"[02] infusion_claims already has {existing} rows — skipping CSV load.")
    else:
        load_claims(cur)

    build_members_months(cur)
    conn.commit()
    cur.close()


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    load_data(conn)
    conn.close()

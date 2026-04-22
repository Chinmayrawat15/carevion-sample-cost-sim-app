"""
Step 1 – Schema Setup
Creates all infusion-specific tables in the AWS PostgreSQL database.
Existing tables (claims, simulations, etc.) are left untouched.
"""

import psycopg2
from config import DB_CONFIG


DDL_STATEMENTS = [

    # ------------------------------------------------------------------ #
    # 1. SOC dimension / lookup
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS site_of_care_dimension (
        pos_code    VARCHAR(5),
        rev_code    VARCHAR(10),
        soc_bucket  VARCHAR(30) NOT NULL,
        PRIMARY KEY (pos_code, rev_code)
    )
    """,

    # ------------------------------------------------------------------ #
    # 2. Raw infusion claims
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS infusion_claims (
        claim_id        VARCHAR(64)    PRIMARY KEY,
        member_id       VARCHAR(128)   NOT NULL,
        service_date    DATE           NOT NULL,
        paid_date       DATE,
        service_month   CHAR(7)        NOT NULL,   -- YYYY-MM
        allowed_amount  NUMERIC(12,2)  NOT NULL,
        units           INTEGER        NOT NULL DEFAULT 1,
        hcpcs_cpt_code  VARCHAR(10),
        revenue_code    VARCHAR(10),
        pos_code        VARCHAR(5),
        soc_bucket      VARCHAR(30),
        facility_id     VARCHAR(30),
        region          VARCHAR(5),
        lob             VARCHAR(30),
        paid_flag       CHAR(1)        DEFAULT 'Y'
    )
    """,

    # ------------------------------------------------------------------ #
    # 3. Derived member-months
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS members_months (
        member_id       VARCHAR(128)   NOT NULL,
        service_month   CHAR(7)        NOT NULL,
        lob             VARCHAR(30),
        PRIMARY KEY (member_id, service_month)
    )
    """,

    # ------------------------------------------------------------------ #
    # 4. Snapshot – filtered, SOC-enriched fact rows
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS infusion_facts_snapshot (
        snapshot_id     VARCHAR(50)    NOT NULL,
        claim_id        VARCHAR(64)    NOT NULL,
        member_id       VARCHAR(128)   NOT NULL,
        service_date    DATE           NOT NULL,
        service_month   CHAR(7)        NOT NULL,
        allowed_amount  NUMERIC(12,2)  NOT NULL,
        units           INTEGER        NOT NULL,
        hcpcs_cpt_code  VARCHAR(10),
        revenue_code    VARCHAR(10),
        pos_code        VARCHAR(5),
        soc_bucket      VARCHAR(30),
        facility_id     VARCHAR(30),
        region          VARCHAR(5),
        lob             VARCHAR(30),
        PRIMARY KEY (snapshot_id, claim_id)
    )
    """,

    # ------------------------------------------------------------------ #
    # 5. Monthly PMPM metrics
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS infusion_monthly_metrics (
        id                      SERIAL PRIMARY KEY,
        snapshot_id             VARCHAR(50)   NOT NULL,
        service_month           CHAR(7)       NOT NULL,
        lob                     VARCHAR(30),
        member_months           INTEGER       NOT NULL,
        total_allowed           NUMERIC(14,2) NOT NULL,
        allowed_pmpm_actual     NUMERIC(10,4) NOT NULL,
        allowed_pmpm_expected   NUMERIC(10,4),
        variance_pct            NUMERIC(8,4),
        variance_abs            NUMERIC(14,2),
        claims_completion       NUMERIC(5,4)  DEFAULT 1.0,
        confidence_score        NUMERIC(5,4),
        UNIQUE (snapshot_id, service_month, lob)
    )
    """,

    # ------------------------------------------------------------------ #
    # 6. Sentinel alerts
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS infusion_alerts (
        alert_id            SERIAL PRIMARY KEY,
        snapshot_id         VARCHAR(50)   NOT NULL,
        category            VARCHAR(30)   DEFAULT 'INFUSION',
        service_month       CHAR(7)       NOT NULL,
        metric_name         VARCHAR(50)   DEFAULT 'ALLOWED_PMPM',
        lob                 VARCHAR(30),
        variance_pct        NUMERIC(8,4),
        variance_abs        NUMERIC(14,2),
        confidence_score    NUMERIC(5,4),
        created_at          TIMESTAMP     DEFAULT NOW()
    )
    """,

    # ------------------------------------------------------------------ #
    # 7. SOC Radar results
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS radar_soc_results (
        id                  SERIAL PRIMARY KEY,
        alert_id            INTEGER       REFERENCES infusion_alerts(alert_id),
        snapshot_id         VARCHAR(50)   NOT NULL,
        analysis_month      CHAR(7)       NOT NULL,
        soc_bucket          VARCHAR(30)   NOT NULL,
        share_prev          NUMERIC(8,4),
        share_curr          NUMERIC(8,4),
        delta_share         NUMERIC(8,4),
        pmpm_prev           NUMERIC(10,4),
        pmpm_curr           NUMERIC(10,4),
        delta_pmpm          NUMERIC(10,4),
        volume_effect       NUMERIC(14,2),
        mix_effect          NUMERIC(14,2),
        price_effect        NUMERIC(14,2),
        facility_id         VARCHAR(30),
        delta_allowed       NUMERIC(14,2),
        created_at          TIMESTAMP     DEFAULT NOW()
    )
    """,

    # ------------------------------------------------------------------ #
    # 8. Steerage simulation results
    # ------------------------------------------------------------------ #
    # ------------------------------------------------------------------ #
    # 9. Intra-SOC facility steerage simulation results
    # ------------------------------------------------------------------ #
    """
    CREATE TABLE IF NOT EXISTS sim_intra_soc_results (
        id                      SERIAL PRIMARY KEY,
        alert_id                INTEGER       REFERENCES infusion_alerts(alert_id),
        snapshot_id             VARCHAR(50)   NOT NULL,
        scenario_name           VARCHAR(50)   NOT NULL,
        soc_bucket              VARCHAR(30)   NOT NULL,
        steerage_pct            NUMERIC(5,4)  NOT NULL,
        analysis_month          CHAR(7)       NOT NULL,
        expensive_facility_id   VARCHAR(30),
        expensive_unit_cost     NUMERIC(10,4),
        expensive_units         INTEGER,
        target_facility_id      VARCHAR(30),
        target_unit_cost        NUMERIC(10,4),
        steered_units           INTEGER,
        baseline_cost           NUMERIC(14,2),
        simulated_cost          NUMERIC(14,2),
        monthly_savings         NUMERIC(14,2),
        quarterly_savings_est   NUMERIC(14,2),
        created_at              TIMESTAMP     DEFAULT NOW()
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS sim_steerage_results (
        id                          SERIAL PRIMARY KEY,
        alert_id                    INTEGER       REFERENCES infusion_alerts(alert_id),
        snapshot_id                 VARCHAR(50)   NOT NULL,
        scenario_name               VARCHAR(50)   NOT NULL,
        steerage_pct                NUMERIC(5,4)  NOT NULL,
        analysis_month              CHAR(7)       NOT NULL,
        hopd_units_baseline         INTEGER,
        hopd_cost_baseline          NUMERIC(14,2),
        hopd_unit_cost_baseline     NUMERIC(10,4),
        office_asc_unit_cost_target NUMERIC(10,4),
        steered_units               INTEGER,
        simulated_cost              NUMERIC(14,2),
        quarterly_savings_estimate  NUMERIC(14,2),
        member_risk_flag            BOOLEAN       DEFAULT FALSE,
        created_at                  TIMESTAMP     DEFAULT NOW()
    )
    """
]


def setup_schema(conn):
    cur = conn.cursor()
    for stmt in DDL_STATEMENTS:
        cur.execute(stmt)
    conn.commit()
    cur.close()
    print("[01] Schema created / verified OK.")


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    setup_schema(conn)
    conn.close()

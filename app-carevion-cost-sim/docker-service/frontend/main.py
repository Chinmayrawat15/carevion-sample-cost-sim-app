"""
main.py – Carevion Infusion PMPM  |  End-to-End Orchestrator
=============================================================
Runs all 7 pipeline steps in order:
  1. Schema setup
  2. Data load (CSV → DB)
  3. Snapshot
  4. Sentinel (PMPM metrics + alerts)
  5. SOC Radar
  6. Steerage Simulation
  7. LLM Memo + Action Plan

Usage:
  python main.py
  ANTHROPIC_API_KEY=sk-... python main.py    # for LLM memos
"""

import importlib, sys, psycopg2
from config import DB_CONFIG, SNAPSHOT_ID


def _import(name):
    """Import a module whose file starts with a digit (e.g. 01_setup_schema)."""
    import importlib.util, pathlib
    path = pathlib.Path(__file__).parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod  = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    setup_schema_mod   = _import("01_setup_schema")
    load_data_mod      = _import("02_load_data")
    snapshot_mod       = _import("03_snapshot")
    sentinel_mod       = _import("04_sentinel")
    radar_mod          = _import("05_radar")
    simulation_mod     = _import("06_simulation")
    memo_mod           = _import("07_llm_memo")

    print("=" * 70)
    print("  Carevion | Infusion PMPM Cost Control System")
    print(f"  Snapshot : {SNAPSHOT_ID}")
    print("=" * 70)

    conn = psycopg2.connect(**DB_CONFIG)

    try:
        # ── Step 1: Schema ───────────────────────────────────────── #
        print("\n── Step 1: Schema Setup ──")
        setup_schema_mod.setup_schema(conn)

        # ── Step 2: Load data ────────────────────────────────────── #
        print("\n── Step 2: Load Infusion Claims ──")
        load_data_mod.load_data(conn)

        # ── Step 3: Snapshot ─────────────────────────────────────── #
        print("\n── Step 3: Create Snapshot ──")
        snapshot_mod.run_snapshot(conn, SNAPSHOT_ID)

        # ── Step 4: Sentinel ─────────────────────────────────────── #
        print("\n── Step 4: PMPM Metrics + Sentinel Alerts ──")
        months, alerts = sentinel_mod.run_sentinel_pipeline(conn, SNAPSHOT_ID)

        print(f"\n  {'Month':>8}  {'Members':>8}  {'ActualPMPM':>12}  {'ExpectedPMPM':>13}  {'Var%':>7}  Alert")
        print("  " + "-" * 65)
        for m in months:
            flagged = any(a["service_month"] == m["service_month"] for a in alerts)
            print(
                f"  {m['service_month']:>8}  {m['member_months']:>8,}  "
                f"${m['pmpm_actual']:>10,.2f}  ${m['pmpm_expected']:>11,.2f}  "
                f"{m['variance_pct']*100:>+7.1f}%  {'🚨' if flagged else ''}"
            )

        if not alerts:
            print("\n[INFO] No sentinel alerts fired. Done.")
            return

        # ── Step 5: SOC Radar ────────────────────────────────────── #
        print("\n── Step 5: SOC Radar Analysis ──")
        radar_results = radar_mod.run_radar_pipeline(conn, alerts, SNAPSHOT_ID)

        # ── Step 6a: Cross-SOC Steerage Simulation ──────────────── #
        print("\n── Step 6a: Cross-SOC Steerage Simulation ──")
        sim_groups_all = simulation_mod.run_simulation_pipeline(
            conn, alerts, radar_results, SNAPSHOT_ID
        )

        # ── Step 6b: Intra-SOC Facility Steerage ────────────────── #
        print("\n── Step 6b: Intra-SOC Facility Steerage ──")
        intra_soc_results = simulation_mod.run_intra_soc_simulation_pipeline(
            conn, alerts, SNAPSHOT_ID
        )

        # ── Step 7: Memo ─────────────────────────────────────────── #
        print("\n── Step 7: LLM Executive Memo + Action Plan ──")
        memo_mod.run_memo_pipeline(alerts, radar_results, sim_groups_all, intra_soc_results)

    finally:
        conn.close()

    print("\n" + "=" * 70)
    print("  PIPELINE COMPLETE")
    print("=" * 70)
    print(f"\n  Alerts fired   : {len(alerts)}")
    print(f"  Radar analyses : {len(radar_results)}")
    total_sim = sum(len(g["scenarios"]) for g in sim_groups_all)
    print(f"  Sim scenarios  : {total_sim}")
    print(f"\n  Memos saved to : output/")
    print()


if __name__ == "__main__":
    main()

"""
Central configuration for the Carevion Infusion PMPM System.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

def _load_env(path=None):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
    except FileNotFoundError:
        pass

_load_env()

DB_CONFIG = {
    "host": os.environ["DB_HOST"],
    "port": os.environ.get("DB_PORT", "5432"),
    "database": os.environ["DB_NAME"],
    "user": os.environ["DB_USER"],
    "password": os.environ["DB_PASSWORD"],
}

# Snapshot identifier for this run
SNAPSHOT_ID = "infusion_2021_v1"

# Sentinel thresholds
SENTINEL_VARIANCE_PCT_THRESHOLD = 0.05   # 5%
SENTINEL_VARIANCE_ABS_THRESHOLD = 5000   # $5K (adjusted for dataset size)
SENTINEL_CLAIMS_COMPLETION_THRESHOLD = 0.85

# Simulation steerage scenarios
STEERAGE_SCENARIOS = [0.10, 0.20]       # 10% and 20%

# ── Gemini LLM settings ───────────────────────────────────────────
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL   = "gemini-2.0-flash"     # or "gemini-1.5-pro" for higher quality

# Legacy Ollama settings (kept as fallback reference)
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL    = "llama3.2:1b"

# SOC bucket labels
SOC_HOPD         = "HOPD"
SOC_OFFICE_ASC   = "OFFICE_ASC"
SOC_HOME_INFUSION= "HOME_INFUSION"
SOC_OTHER        = "OTHER"

# Intra-SOC facility steerage scenarios (same percentages)
INTRA_SOC_STEERAGE_SCENARIOS = [0.10, 0.20]
# SOC buckets eligible for intra-SOC facility optimization
INTRA_SOC_ELIGIBLE_BUCKETS = [SOC_HOPD, SOC_OFFICE_ASC]

# POS code → SOC mapping (fallback if rev_code doesn't resolve)
POS_TO_SOC = {
    "11": SOC_OFFICE_ASC,    # Office
    "12": SOC_HOME_INFUSION, # Home
    "19": SOC_HOPD,          # Off-campus outpatient hospital
    "22": SOC_HOPD,          # Outpatient hospital
    "24": SOC_OFFICE_ASC,    # Ambulatory Surgical Center
    "49": SOC_OFFICE_ASC,    # Independent clinic
    "99": SOC_OTHER,
}

# Revenue code → SOC mapping
REV_TO_SOC = {
    "331": SOC_HOPD,
    "332": SOC_HOPD,
    "335": SOC_HOPD,
    "260": SOC_OFFICE_ASC,
    "261": SOC_OFFICE_ASC,
    "269": SOC_OFFICE_ASC,
    "636": SOC_OTHER,
}
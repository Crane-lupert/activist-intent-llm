"""Measure Item 4 extraction success rate over all cached filings.

Day 1 advance gate requires > 90%. Below that, callers should add an LLM
fallback path in `parse.py` (Day 2 work).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running without `uv run -m`: src/ on path.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from activist_intent_llm.parse import measure_success
from activist_intent_llm.sec_fetch import iter_cached_filings


def main() -> int:
    filings = [f for _cik, f in iter_cached_filings()]
    if not filings:
        print(json.dumps({"error": "no_cached_filings", "hint": "queue first via sec_fetch"}, indent=2))
        return 1
    result = measure_success(filings)
    print(json.dumps(result, indent=2))
    gate_pass = result["success_rate"] > 0.90
    print(f"\nDay 1 gate (>0.90): {'PASS' if gate_pass else 'FAIL'}")
    return 0 if gate_pass else 2


if __name__ == "__main__":
    sys.exit(main())

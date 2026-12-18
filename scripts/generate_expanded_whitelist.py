"""Build separated Phase 1 registry for the 8-instrument core research subset without fabricating WHITELISTED status.

Previously, `generate_expanded_whitelist.py` overwrote historical `REJECTED` and `INCONCLUSIVE`
walk-forward outcomes as `"status": "WHITELISTED"`. In Phase 1, this delegates to the separated
registry builder so historical `REJECTED`, `INCONCLUSIVE`, `DISCOVERY_CANDIDATE`, and
`FORWARD_CANDIDATE` statuses remain strictly distinct.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_full_universe import build_separated_registry

if __name__ == "__main__":
    reg = build_separated_registry()
    print("Generated separated Phase 1 strategy registry (zero fabricated WHITELISTED statuses):")
    print(json.dumps(reg["summary"], indent=2))

"""Read and update outputs/results.json, the single source of truth.

Each phase writes only its own top-level sections and keeps the rest,
so rerunning Phase 4 does not wipe out Phase 5 results (and vice versa).
"""

import json

import numpy as np

from config import OUTPUTS_DIR

RESULTS_PATH = OUTPUTS_DIR / "results.json"


def to_builtin(obj):
    """json can't write numpy numbers or NaN; convert to plain Python."""
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        # NaN (e.g. no bootstrap CI for a z-test row) is not valid JSON: use null
        return None if np.isnan(obj) else float(obj)
    return obj


def load_results() -> dict:
    if RESULTS_PATH.exists():
        return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    return {}


def update_results(sections: dict) -> None:
    """Replace the given top-level sections, keep every other section."""
    results = load_results()
    results.update(to_builtin(sections))
    OUTPUTS_DIR.mkdir(exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2, allow_nan=False), encoding="utf-8")

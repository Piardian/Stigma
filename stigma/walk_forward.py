"""Walk-Forward Selection Integrity, Leakage Prevention & Strategy Registry Separation.

Resolves Phase 1 Defects D & E:
1. Walk-Forward Integrity (Defect D):
   - Model/candidate selection (`select_walk_forward_candidate`) inspects ONLY Train and
     Validation splits (`train` + `val`).
   - Out-of-Sample (`oos`) and Full (`full`, which contains `oos`) metrics are strictly
     FORBIDDEN in candidate selection. Passing or relying on OOS/Full for selection is
     architecturally blocked.
   - Untouched OOS evaluation (`audit_locked_oos`) is a separate, single-pass post-selection
     diagnostic that attaches explicit multiple-testing / selection-bias telemetry (`num_hypotheses_tested`,
     `deflated_sharpe_warning`, `oos_sample_warning`) and NEVER auto-promotes to `CONFIRMED_POSITIVE_EDGE`
     when OOS was previously inspected or sample size is insufficient.

2. Whitelist & Discovery Separation (Defect E):
   - Canonical Strategy Lifecycle Statuses:
       * `HISTORICAL_WHITELIST_LEAKED_OOS`: Legacy strategies previously selected using OOS+Full metrics
         (preserved honestly; NOT `CONFIRMED_POSITIVE_EDGE`!).
       * `FORWARD_CANDIDATE`: Selected strictly via Train+Validation rules (or prioritized Phase 2 research scope)
         for paper/shadow observation.
       * `DISCOVERY_CANDIDATE`: Untested or 0-trade universe expansion specs (NEVER classified as WHITELISTED!).
       * `HISTORICAL_REJECTED`: Failed historical walk-forward evaluation (preserved, never overwritten as WHITELISTED).
       * `HISTORICAL_INCONCLUSIVE`: Insufficient trade sample in historical evaluation.
       * `REJECTED`: Failed causal Train+Validation selection gate.
       * `INCONCLUSIVE`: Insufficient Train or Validation trades to evaluate selection gate.
       * `CONFIRMED_POSITIVE_EDGE`: Reserved ONLY for locked pre-registered hypotheses passing untouched OOS + forward sample
         (currently 0 strategies in Stigma).
   - Scanner Execution Gate (`filter_runnable_strategies`):
     Only runs strategies whose status is in `allowed_statuses`. By default, `DISCOVERY_CANDIDATE`,
     `HISTORICAL_REJECTED`, `REJECTED`, `HISTORICAL_INCONCLUSIVE`, and `INCONCLUSIVE` are BLOCKED from
     execution unless explicitly requested in an isolated research scan.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from stigma.config import load_research_config
from stigma.strategy_identity import strategy_identity_from_mapping, normalize_timeframe

CANONICAL_LIFECYCLE_STATUSES = {
    "CONFIRMED_POSITIVE_EDGE",
    "FORWARD_CANDIDATE",
    "HISTORICAL_WHITELIST_LEAKED_OOS",
    "DISCOVERY_CANDIDATE",
    "HISTORICAL_REJECTED",
    "HISTORICAL_INCONCLUSIVE",
    "REJECTED",
    "INCONCLUSIVE",
    "BLOCKED",
}

# Default allowed statuses for paper/shadow scanner:
# Note: legacy `"WHITELISTED"` entries in an unmigrated JSON file are inspected dynamically:
# if `oos_metrics.trades == 0` and `train_metrics.trades == 0`, they are reclassified on-the-fly
# as `DISCOVERY_CANDIDATE` and REFUSED!
DEFAULT_SCANNER_ALLOWED_STATUSES = frozenset({
    "CONFIRMED_POSITIVE_EDGE",
    "FORWARD_CANDIDATE",
})


@dataclass(frozen=True)
class SelectionVerdict:
    selection_status: str  # FORWARD_CANDIDATE | REJECTED | INCONCLUSIVE
    used_splits: tuple[str, ...]  # Strictly ("train", "val")
    oos_inspected_for_selection: bool  # Always False
    full_inspected_for_selection: bool  # Always False
    reasons: tuple[str, ...]
    train_trades: int
    val_trades: int
    train_net_pnl: float
    val_net_pnl: float
    train_pf: float
    val_pf: float
    val_max_dd_pct: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "selection_status": self.selection_status,
            "used_splits": list(self.used_splits),
            "oos_inspected_for_selection": self.oos_inspected_for_selection,
            "full_inspected_for_selection": self.full_inspected_for_selection,
            "reasons": list(self.reasons),
            "train_trades": self.train_trades,
            "val_trades": self.val_trades,
            "train_net_pnl": self.train_net_pnl,
            "val_net_pnl": self.val_net_pnl,
            "train_pf": self.train_pf,
            "val_pf": self.val_pf,
            "val_max_dd_pct": self.val_max_dd_pct,
        }


def _extract_trade_count(metrics: dict[str, Any]) -> int:
    raw = metrics.get("trades", 0)
    if isinstance(raw, (int, float)):
        return int(raw)
    if isinstance(raw, (list, tuple)):
        return len(raw)
    return 0


def select_walk_forward_candidate(
    *,
    train_metrics: dict[str, Any],
    val_metrics: dict[str, Any],
    timeframe: str,
    config: dict[str, Any] | None = None,
    _forbidden_oos: Any = None,
    _forbidden_full: Any = None,
) -> SelectionVerdict:
    """Evaluate pre-specified Train + Validation selection criteria with ZERO OOS or Full leakage.

    Raises ValueError immediately if `_forbidden_oos` or `_forbidden_full` is supplied.
    """
    if _forbidden_oos is not None or _forbidden_full is not None:
        raise ValueError(
            "WALK_FORWARD_LEAKAGE_VIOLATION: OOS and Full split metrics are strictly forbidden during model selection!"
        )

    tf_norm = normalize_timeframe(timeframe=timeframe)
    cfg = config if config is not None else load_research_config().data
    wf_cfg = cfg["walk_forward"]

    min_train = int(wf_cfg["min_train_trades"][tf_norm])
    min_val = int(wf_cfg["min_val_trades"][tf_norm])
    min_train_pf = float(wf_cfg["min_train_profit_factor"])
    min_val_pf = float(wf_cfg["min_val_profit_factor"])
    max_val_dd = float(wf_cfg["max_val_drawdown_pct"])

    n_train = _extract_trade_count(train_metrics)
    n_val = _extract_trade_count(val_metrics)
    train_pnl = float(train_metrics.get("net_pnl", 0.0))
    val_pnl = float(val_metrics.get("net_pnl", 0.0))
    train_pf = float(train_metrics.get("profit_factor", 0.0))
    val_pf = float(val_metrics.get("profit_factor", 0.0))
    val_dd = float(val_metrics.get("max_drawdown_pct", 1.0))

    reasons: list[str] = []
    if n_train < min_train:
        reasons.append(f"INSUFFICIENT_TRAIN_TRADES({n_train}<{min_train})")
    if n_val < min_val:
        reasons.append(f"INSUFFICIENT_VAL_TRADES({n_val}<{min_val})")

    if reasons:
        return SelectionVerdict(
            selection_status="INCONCLUSIVE",
            used_splits=("train", "val"),
            oos_inspected_for_selection=False,
            full_inspected_for_selection=False,
            reasons=tuple(reasons),
            train_trades=n_train,
            val_trades=n_val,
            train_net_pnl=train_pnl,
            val_net_pnl=val_pnl,
            train_pf=train_pf,
            val_pf=val_pf,
            val_max_dd_pct=val_dd,
        )

    fail_reasons: list[str] = []
    if train_pnl <= 0.0:
        fail_reasons.append(f"NON_POSITIVE_TRAIN_PNL({train_pnl:.4f})")
    if train_pf < min_train_pf:
        fail_reasons.append(f"LOW_TRAIN_PF({train_pf:.3f}<{min_train_pf:.3f})")
    if val_pnl <= 0.0:
        fail_reasons.append(f"NON_POSITIVE_VAL_PNL({val_pnl:.4f})")
    if val_pf < min_val_pf:
        fail_reasons.append(f"LOW_VAL_PF({val_pf:.3f}<{min_val_pf:.3f})")
    if val_dd >= max_val_dd:
        fail_reasons.append(f"EXCESSIVE_VAL_DRAWDOWN({val_dd:.4f}>={max_val_dd:.4f})")

    if fail_reasons:
        return SelectionVerdict(
            selection_status="REJECTED",
            used_splits=("train", "val"),
            oos_inspected_for_selection=False,
            full_inspected_for_selection=False,
            reasons=tuple(fail_reasons),
            train_trades=n_train,
            val_trades=n_val,
            train_net_pnl=train_pnl,
            val_net_pnl=val_pnl,
            train_pf=train_pf,
            val_pf=val_pf,
            val_max_dd_pct=val_dd,
        )

    return SelectionVerdict(
        selection_status="FORWARD_CANDIDATE",
        used_splits=("train", "val"),
        oos_inspected_for_selection=False,
        full_inspected_for_selection=False,
        reasons=("PASSED_TRAIN_AND_VAL_STABILITY",),
        train_trades=n_train,
        val_trades=n_val,
        train_net_pnl=train_pnl,
        val_net_pnl=val_pnl,
        train_pf=train_pf,
        val_pf=val_pf,
        val_max_dd_pct=val_dd,
    )


def audit_locked_oos(
    *,
    selection_verdict: SelectionVerdict,
    oos_metrics: dict[str, Any],
    timeframe: str,
    num_hypotheses_tested: int = 1,
    historical_oos_already_reused: bool = True,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Post-selection OOS diagnostic report with explicit multiple-testing & reuse warnings.

    NEVER promotes a rejected/inconclusive Train+Val strategy based on positive OOS!
    NEVER declares `CONFIRMED_POSITIVE_EDGE` if `historical_oos_already_reused` is True
    or if OOS trade count is below statistical significance (<30 trades) or `num_hypotheses_tested > 1`
    without Bonferroni/Deflated Sharpe survival.
    """
    tf_norm = normalize_timeframe(timeframe=timeframe)
    cfg = config if config is not None else load_research_config().data
    wf_cfg = cfg["walk_forward"]

    min_oos = int(wf_cfg["min_oos_audit_trades"][tf_norm])
    min_oos_pf = float(wf_cfg["min_oos_audit_profit_factor"])
    max_oos_dd = float(wf_cfg["max_oos_audit_drawdown_pct"])

    n_oos = _extract_trade_count(oos_metrics)
    oos_pnl = float(oos_metrics.get("net_pnl", 0.0))
    oos_pf = float(oos_metrics.get("profit_factor", 0.0))
    oos_dd = float(oos_metrics.get("max_drawdown_pct", 1.0))

    warnings: list[str] = []
    if historical_oos_already_reused:
        warnings.append(
            "HISTORICAL_OOS_CONTAMINATED: This OOS window was previously inspected across Phases 2-5 calibrations "
            "and CANNOT serve as independent final proof of positive edge."
        )
    if num_hypotheses_tested > 1:
        warnings.append(
            f"MULTIPLE_TESTING_SELECTION_BIAS: Evaluated across N={num_hypotheses_tested} combinations; "
            "unadjusted p-values/Profit Factors overstate true out-of-sample expectancy."
        )
    if n_oos < 30:
        warnings.append(
            f"LOW_STATISTICAL_POWER: OOS sample has only {n_oos} trades (<30 minimum for meaningful inference)."
        )

    if selection_verdict.selection_status != "FORWARD_CANDIDATE":
        oos_audit_outcome = "NOT_ELIGIBLE_FAILED_TRAIN_VAL_SELECTION"
    elif n_oos < min_oos:
        oos_audit_outcome = "OOS_INSUFFICIENT_SAMPLE"
    elif oos_pnl > 0.0 and oos_pf >= min_oos_pf and oos_dd < max_oos_dd:
        oos_audit_outcome = (
            "OOS_DIAGNOSTIC_POSITIVE_CONTAMINATED_WINDOW"
            if historical_oos_already_reused
            else "OOS_DIAGNOSTIC_POSITIVE"
        )
    else:
        oos_audit_outcome = "OOS_DIAGNOSTIC_FAILED"

    return {
        "selection_status": selection_verdict.selection_status,
        "oos_audit_outcome": oos_audit_outcome,
        "confirmed_positive_edge": False,  # Requires fresh untouched OOS + forward sample >= 30
        "oos_trades": n_oos,
        "oos_net_pnl": oos_pnl,
        "oos_profit_factor": oos_pf,
        "oos_max_drawdown_pct": oos_dd,
        "num_hypotheses_tested": int(num_hypotheses_tested),
        "historical_oos_already_reused": bool(historical_oos_already_reused),
        "bias_and_power_warnings": warnings,
    }


def classify_strategy_record_status(
    entry: dict[str, Any],
    *,
    historical_matrix: dict[str, Any] | None = None,
) -> str:
    """Determine the honest Phase 1 lifecycle status of a strategy record.

    Prevents:
      - Unvalidated 0-trade expansion entries (`build_full_universe.py`) from posing as `WHITELISTED`.
      - Historical `REJECTED` or `INCONCLUSIVE` matrix entries (`generate_expanded_whitelist.py`)
        from posing as `WHITELISTED`.
      - Historical OOS-selected entries (`whitelist v5.0`) from posing as `CONFIRMED_POSITIVE_EDGE`.
    """
    explicit = str(entry.get("lifecycle_status") or "").strip().upper()
    if explicit in CANONICAL_LIFECYCLE_STATUSES:
        return explicit

    raw_status = str(entry.get("status") or "").strip().upper()
    if raw_status in CANONICAL_LIFECYCLE_STATUSES and raw_status != "CONFIRMED_POSITIVE_EDGE":
        return raw_status

    ident = str(entry.get("identifier") or "")
    if historical_matrix and ident in historical_matrix:
        hist_st = str(historical_matrix[ident].get("status") or "").strip().upper()
        if hist_st == "REJECTED":
            return "HISTORICAL_REJECTED"
        if hist_st == "INCONCLUSIVE":
            return "HISTORICAL_INCONCLUSIVE"
        if hist_st == "BLOCKED":
            return "BLOCKED"
        if hist_st == "WHITELISTED":
            return "HISTORICAL_WHITELIST_LEAKED_OOS"

    oos_m = entry.get("oos_metrics")
    train_m = entry.get("train_metrics")
    full_m = entry.get("full_metrics")
    has_any_metrics_block = any(isinstance(m, dict) for m in (oos_m, train_m, full_m))

    notes = str(entry.get("audit_notes") or "").lower()
    if "full universe portfolio expansion" in notes or "multi-asset universe expansion" in notes:
        return "DISCOVERY_CANDIDATE"

    if has_any_metrics_block:
        n_oos = _extract_trade_count(oos_m or {})
        n_train = _extract_trade_count(train_m or {})
        n_full = _extract_trade_count(full_m or {})
        if n_oos == 0 and n_train == 0 and n_full == 0:
            return "DISCOVERY_CANDIDATE"

    if raw_status == "WHITELISTED":
        return "HISTORICAL_WHITELIST_LEAKED_OOS"

    # Minimal legacy whitelist spec dict (without status/metrics blocks, e.g. scanner replay fixtures)
    # Fail closed: records without explicit lifecycle status are never auto-approved.
    return "DISCOVERY_CANDIDATE"


def load_and_filter_strategy_registry(
    registry_path: str | Path,
    *,
    allowed_statuses: set[str] | frozenset[str] | None = None,
    historical_matrix_path: str | Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load strategy registry / whitelist JSON, enforce honest status classification, and filter runnable entries.

    Returns:
      `(runnable_strategies, registry_diagnostics)`
    """
    allowed = set(DEFAULT_SCANNER_ALLOWED_STATUSES if allowed_statuses is None else allowed_statuses)
    p = Path(registry_path)
    if not p.exists():
        return [], {"exists": False, "total_entries": 0, "runnable_count": 0, "status_counts": {}}

    payload = json.loads(p.read_text(encoding="utf-8"))
    hist_matrix: dict[str, Any] | None = None
    if historical_matrix_path is not None and Path(historical_matrix_path).exists():
        try:
            hist_matrix = json.loads(Path(historical_matrix_path).read_text(encoding="utf-8"))
        except Exception:
            hist_matrix = None
    elif (p.parent / "walk_forward_matrix.json").exists():
        try:
            hist_matrix = json.loads((p.parent / "walk_forward_matrix.json").read_text(encoding="utf-8"))
        except Exception:
            hist_matrix = None

    # Support both separated Phase 1 registry sections and legacy flat `whitelisted_strategies` list
    raw_entries: list[dict[str, Any]] = []
    if "strategies" in payload and isinstance(payload["strategies"], list):
        raw_entries = list(payload["strategies"])
    else:
        for section_key in (
            "forward_candidates",
            "historical_whitelisted_strategies",
            "whitelisted_strategies",
            "discovery_candidates",
            "historical_rejected_strategies",
            "historical_inconclusive_strategies",
        ):
            sec = payload.get(section_key)
            if isinstance(sec, list):
                raw_entries.extend(sec)

    cfg_loaded = load_research_config()
    seen_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    runnable: list[dict[str, Any]] = []

    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        # Map legacy `Begonya_Macro` label truthfully:
        # If `macro_mode` is not explicitly set and legacy `mode == "Begonya_Macro"`, check whether
        # `macro_source_override` is specified; otherwise default to `External_Begonya_Macro` (causal gate)
        # while recording legacy note if it previously used EMA200.
        raw_macro = entry.get("macro_mode") or entry.get("mode", "Autonomous")
        ident_obj = strategy_identity_from_mapping(
            entry,
            default_source=str(entry.get("source", "MT5")),
            model_version=str(cfg_loaded.data.get("model_version", "stigma-phase1-v1")),
            config_hash=cfg_loaded.config_hash,
            legacy_begonya_target=str(entry.get("legacy_begonya_target", "External_Begonya_Macro")),
        )
        if ident_obj.strategy_id in seen_ids:
            continue
        seen_ids.add(ident_obj.strategy_id)

        true_status = classify_strategy_record_status(entry, historical_matrix=hist_matrix)
        entry["lifecycle_status"] = true_status
        entry["strategy_id"] = ident_obj.strategy_id
        entry["macro_mode"] = ident_obj.macro_mode
        entry["config_hash"] = cfg_loaded.config_hash
        entry["model_version"] = ident_obj.model_version
        entry["legacy_mode_field"] = raw_macro

        status_counts[true_status] = status_counts.get(true_status, 0) + 1
        if true_status in allowed:
            runnable.append(entry)

    diagnostics = {
        "exists": True,
        "registry_path": str(p),
        "total_entries": len(seen_ids),
        "runnable_count": len(runnable),
        "blocked_from_scanner_count": len(seen_ids) - len(runnable),
        "allowed_statuses": sorted(allowed),
        "status_counts": status_counts,
        "confirmed_positive_edge_count": status_counts.get("CONFIRMED_POSITIVE_EDGE", 0),
    }
    return runnable, diagnostics

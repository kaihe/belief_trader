from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = ROOT / "skills" / "manage-beliefs" / "config.json"


@dataclass(frozen=True)
class TradeConfig:
    default_risk_per_trade: float = 0.01
    max_risk_per_trade: float = 0.02
    take_profit_r_multiple: float = 3.0
    default_stop_pct: float = 0.15
    max_position_concentration: float = 0.20
    max_open_positions: int = 5
    max_portfolio_heat: float = 0.10
    # Don't-chase entry band: a pending belief only triggers an entry while the live
    # price is at-or-below the planned entry plus this fraction (and still above the
    # stop). Above the band the scan waits for a pullback instead of paying up.
    entry_chase_tolerance: float = 0.005

    @classmethod
    def load(cls, path: Path | None = None) -> "TradeConfig":
        path = path or DEFAULT_CONFIG_PATH
        data = json.loads(path.read_text()) if path.exists() else {}
        return cls(
            default_risk_per_trade=float(data.get("default_risk_per_trade", 0.01)),
            max_risk_per_trade=float(data.get("max_risk_per_trade", 0.02)),
            take_profit_r_multiple=float(data.get("take_profit_r_multiple", 3.0)),
            default_stop_pct=float(data.get("default_stop_pct", 0.15)),
            max_position_concentration=float(data.get("max_position_concentration", 0.20)),
            max_open_positions=int(data.get("max_open_positions", 5)),
            max_portfolio_heat=float(data.get("max_portfolio_heat", 0.10)),
            entry_chase_tolerance=float(data.get("entry_chase_tolerance", 0.005)),
        )

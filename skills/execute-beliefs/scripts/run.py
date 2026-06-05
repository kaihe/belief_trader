from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from belief_trading.execute_cli import main


if __name__ == "__main__":
    main()

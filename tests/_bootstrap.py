from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (
    ROOT / "src",
    ROOT / "skills" / "build-market-narratives" / "scripts",
    ROOT / "skills" / "rank-market-narratives" / "scripts",
    ROOT / "skills" / "research-market-narratives" / "scripts",
    ROOT / "skills" / "manage-beliefs" / "scripts",
    ROOT / "skills" / "execute-beliefs" / "scripts",
    ROOT / "skills" / "trade" / "scripts",
):
    sys.path.insert(0, str(path))

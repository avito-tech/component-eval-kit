"""Write offline eval results as JSON."""

import json
from dataclasses import asdict
from pathlib import Path


def save_report_json(results: list, path: Path) -> None:
    """Serialize dataclass fields recursively with asdict()."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump([asdict(r) for r in results], f, ensure_ascii=False, indent=2)

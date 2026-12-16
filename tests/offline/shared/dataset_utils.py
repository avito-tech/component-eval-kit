"""Load and validate offline eval datasets."""

from pathlib import Path

import yaml

from tests.offline.shared.case_schema import load_cases


def load_dataset(path: Path) -> tuple[dict, float]:
    """Load a YAML dataset and return it with its pass threshold (default 1.0)."""
    with open(path) as f:
        dataset = yaml.safe_load(f)
    component = path.parent.name
    load_cases(dataset.get("test_cases", []), expected_component=component)
    pass_threshold = float(dataset.get("pass_threshold", 1.0))
    return dataset, pass_threshold

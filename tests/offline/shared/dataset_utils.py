"""Load and validate offline eval datasets."""

from pathlib import Path
from typing import Mapping

import yaml

from tests.offline.shared.case_schema import load_cases


def load_dataset(path: Path) -> tuple[dict, float]:
    """Load a YAML dataset and return it with its pass threshold (default 1.0)."""
    dataset = read_dataset(path)
    return dataset, dataset_pass_threshold(dataset)


def read_dataset(path: Path) -> dict:
    """Load the cases independently so an invalid threshold can be reported."""
    with open(path) as f:
        dataset = yaml.safe_load(f)
    component = path.parent.name
    load_cases(dataset.get("test_cases", []), expected_component=component)
    return dataset


def dataset_pass_threshold(dataset: Mapping[str, object]) -> float:
    value = dataset.get("pass_threshold", 1.0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ValueError("Dataset pass_threshold must be a number between 0 and 1")
    return float(value)

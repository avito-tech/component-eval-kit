"""Shared offline eval constants."""

from pathlib import Path

from tests.offline.shared.config import (
    default_concurrency,
    retry_base_delay_seconds,
    retry_max_retries,
)

RESULTS_DIR = Path("tests/offline/results")
DEFAULT_CONCURRENCY = default_concurrency()
MAX_RETRIES = retry_max_retries()
RETRY_BASE_DELAY = retry_base_delay_seconds()

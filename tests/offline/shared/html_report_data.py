"""Serialize report data for an HTML script element."""

import json
from typing import Any, Mapping


_HTML_SCRIPT_ESCAPES = str.maketrans({"<": "\\u003c", ">": "\\u003e", "&": "\\u0026"})


def dump_report_data(data: Mapping[str, Any]) -> str:
    """Keep JSON embedded in HTML separate from the surrounding markup."""
    return json.dumps(data, ensure_ascii=False, allow_nan=False).translate(_HTML_SCRIPT_ESCAPES)

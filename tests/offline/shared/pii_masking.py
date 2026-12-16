"""Redact common contact details and numeric identifiers in free text.

This helper uses only the Python standard library. Names, postal addresses and
project-specific identifiers require separate review before exporting real data.
"""

import re


_CONTACT = re.compile(
    r"(?P<URL>(?:https?://|www\.)[^\s<>\"']+)"
    r"|(?P<EMAIL>[\w.+%-]+@[\w.-]+\.[^\W\d_]{2,})"
    r"|(?P<LOGIN>(?<!\w)@[\w.-]*\w)",
    re.IGNORECASE,
)
# Permit common separators inside an identifier. Keep short quantities intact.
_NUMBER = re.compile(r"\+?\(?\d(?:[ ().\t/‐‑‒–—−-]*\d){5,}")


def mask_pii(text: str) -> str:
    """Replace contacts and long numeric sequences with bracketed markers."""
    def contact(match: re.Match) -> str:
        value = match.group()
        tail = value[len(value.rstrip(".,!?;:")):] if match.lastgroup == "URL" else ""
        return f"[{match.lastgroup}]{tail}"

    return _NUMBER.sub("[NUMBER]", _CONTACT.sub(contact, text))

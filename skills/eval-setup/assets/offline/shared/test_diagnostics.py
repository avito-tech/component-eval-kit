import pytest

from tests.offline.shared.diagnostics import classify_error


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Authentication service returned 500", "gateway_auth_500"),
        ("Auth endpoint: connection reset", "gateway_auth_500"),
        ("Authorization service returned 503", "gateway_5xx"),
        ("Upstream returned 500", "gateway_5xx"),
        ("Connection reset by peer", "gateway_connection"),
        ("Author lookup returned 500", "gateway_5xx"),
    ],
)
def test_transient_gateway_errors(message: str, expected: str) -> None:
    assert classify_error(RuntimeError(message)) == (expected, True)


def test_invalid_credentials_are_not_retried() -> None:
    assert classify_error(RuntimeError("Authentication failed: 401")) == (
        "agent_or_judge_error", False
    )

import json
from unittest.mock import Mock
import pytest
from core.desktop_commands import dispatch


@pytest.mark.parametrize(
    "msg",
    [
        {"op": "shutdown"},
        {"op": "send", "value": False},
        {"op": "listen", "value": "true"},
        {"op": "approval", "value": {"id": "x", "allow": 1}},
        {"op": "stop", "shell": "anything"},
    ],
)
def test_rejects_invalid_commands(msg):
    c, a = Mock(), Mock()
    with pytest.raises(ValueError):
        dispatch(json.dumps(msg), c, a)
    assert not c.mock_calls and not a.mock_calls


def test_routes_to_existing_owners():
    c, a = Mock(), Mock()
    dispatch('{"op":"expression","value":"hearts_kiss"}', c, a)
    a.expression.assert_called_once_with("hearts_kiss")
    dispatch('{"op":"approval","value":{"id":"x","allow":false}}', c, a)
    c.approve.assert_called_once_with({"id": "x", "allow": False})
    dispatch('{"op":"stop"}', c, a)
    c.stop.assert_called_once()


def test_bounded_bytes():
    with pytest.raises(ValueError):
        dispatch(json.dumps({"op": "send", "value": "x" * 12000}), Mock(), Mock())

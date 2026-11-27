"""Shared, bounded UI command contract for native hosts."""

import json


def dispatch(raw, conversation, avatar):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 12000:
        raise ValueError("Command too large")
    msg = json.loads(raw)
    if not isinstance(msg, dict) or set(msg) - {"op", "value"}:
        raise ValueError("Invalid command")
    op, value = msg.get("op"), msg.get("value")
    if op in ("send", "expression"):
        if not isinstance(value, str) or len(value) > 8000:
            raise ValueError("Expected bounded text")
        if op == "send":
            conversation.send(value)
        else:
            avatar.expression(value)
    elif op in ("speak", "listen"):
        if type(value) is not bool:
            raise ValueError("Expected boolean")
        conversation.set_audio(op, value)
    elif op == "approval":
        if (
            not isinstance(value, dict)
            or set(value) != {"id", "allow"}
            or not isinstance(value["id"], str)
            or type(value["allow"]) is not bool
        ):
            raise ValueError("Invalid approval")
        conversation.approve(value)
    elif op == "model_path":
        conversation.configure_model(value)
    elif op == "stop":
        conversation.stop()
    elif op == "new":
        conversation.new_conversation()
    elif op != "ready":
        raise ValueError("Unknown command")

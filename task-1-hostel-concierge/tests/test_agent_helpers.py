import json

import pytest

from app.agent.graph import _as_dict


def test_as_dict_accepts_dictionary() -> None:
    assert _as_dict({"ok": True}) == {"ok": True}


def test_as_dict_parses_json_string() -> None:
    assert _as_dict('{"status":"ok"}') == {"status": "ok"}


def test_as_dict_rejects_unexpected_payload() -> None:
    with pytest.raises(ValueError):
        _as_dict("not json")

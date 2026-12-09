"""Check fixture sanitization with synthetic credentials."""

import pytest

from tools.anonymize import Anonymizer


@pytest.mark.parametrize("key", ["pin", "userPIN", "code"])
@pytest.mark.parametrize("value", [1234, "1234", [1234], {"number": 1234}])
def test_pin_redaction_depends_on_the_key(key: str, value: object) -> None:
    record = {"users": [{"index": 2, key: value}], "token": None}
    assert Anonymizer().rewrite(record) == {"users": [{"index": 2, key: "0000"}], "token": None}

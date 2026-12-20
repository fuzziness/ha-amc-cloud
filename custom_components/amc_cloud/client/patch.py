"""JSON Patch (RFC 6902) as used by the AMC cloud ``applyPatch`` push.

The document root is ``{"centrals": {<centralID>: <central>}}``. Paths follow
RFC 6902 with one AMC twist, copied from the AMC Plus app: the number after
``/data/`` is the ``index`` field of a section and the number after ``/list/``
is the ``index`` field of an entry, not their position in the array. The one
exception is ``add`` to ``/list/0``, which inserts at the head of the list
(new notifications arrive this way).
"""

from collections.abc import Iterable, Mapping, MutableMapping
from typing import Any

from .errors import AmcProtocolError


class PatchError(AmcProtocolError):
    """A patch operation could not be applied; a full refresh is needed."""


def _unescape(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def _position_by_index(items: list[Any], wanted: str) -> int:
    for position, item in enumerate(items):
        if isinstance(item, Mapping) and str(item.get("index")) == wanted:
            return position
    raise PatchError(f"no entry with index {wanted}")


def _resolve(document: Any, path: str, op: str) -> tuple[Any, str]:
    """Find the parent and final key, translating AMC indexes along the way."""
    if not path.startswith("/"):
        raise PatchError("path must start with /")
    if path == "/":
        raise PatchError("cannot patch the document root")
    tokens = [_unescape(token) for token in path[1:].split("/")]
    node = document
    for depth, token in enumerate(tokens):
        previous = tokens[depth - 1] if depth else None
        is_last = depth == len(tokens) - 1
        head_insert = previous == "list" and op == "add" and token == "0" and is_last
        if (
            previous in ("data", "list")
            and isinstance(node, list)
            and token.isdigit()
            and not head_insert
        ):
            token = str(_position_by_index(node, token))
        if not is_last:
            node = _child(node, token)
    return node, token


def _position(token: str, limit: int) -> int:
    """Reject negative indexes and insertions that Python would silently clamp."""
    try:
        position = int(token)
    except ValueError as err:
        raise PatchError(f"bad array position {token}") from err
    if str(position) != token or not 0 <= position <= limit:
        raise PatchError(f"invalid array position {token}")
    return position


def _child(node: Any, token: str) -> Any:
    if isinstance(node, list):
        return node[_position(token, len(node) - 1)]
    if isinstance(node, MutableMapping):
        if token not in node:
            raise PatchError(f"missing member {token}")
        return node[token]
    raise PatchError(f"cannot descend into {type(node).__name__}")


def _patch_list(items: list[Any], key: str, op: str, value: Any) -> None:
    if op == "add" and key == "-":
        items.append(value)
        return
    position = _position(key, len(items) if op == "add" else len(items) - 1)
    if op == "add":
        items.insert(position, value)
    elif op == "replace":
        items[position] = value
    else:
        del items[position]


def apply_operation(document: MutableMapping[str, Any], operation: Mapping[str, Any]) -> None:
    """Apply one operation in place. Raises PatchError when it does not fit."""
    op = operation.get("op")
    path = operation.get("path")
    if op not in ("add", "replace", "remove") or not isinstance(path, str):
        raise PatchError(f"unsupported operation {op!r}")
    parent, last = _resolve(document, path, op)
    if isinstance(parent, list):
        _patch_list(parent, last, op, operation.get("value"))
    elif not isinstance(parent, MutableMapping):
        raise PatchError(f"cannot patch inside {type(parent).__name__}")
    elif op != "add" and last not in parent:
        raise PatchError(f"missing member {last}")
    elif op == "remove":
        del parent[last]
    else:
        parent[last] = operation.get("value")


def apply_patch(document: MutableMapping[str, Any], operations: Iterable[Any]) -> list[PatchError]:
    """Apply every operation in place, like the app: a failing one is skipped.

    Returns the errors; when the list is not empty the caller should reload
    the full state, because the document may now differ from the cloud's.
    """
    errors: list[PatchError] = []
    for operation in operations:
        if not isinstance(operation, Mapping):
            errors.append(PatchError("operation is not an object"))
            continue
        try:
            apply_operation(document, operation)
        except PatchError as err:
            errors.append(err)
    return errors

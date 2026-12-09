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


def _position_by_index(items: Any, wanted: str) -> int:
    if not isinstance(items, list):
        raise PatchError("expected a list")
    for position, item in enumerate(items):
        if isinstance(item, Mapping) and str(item.get("index")) == wanted:
            return position
    raise PatchError(f"no entry with index {wanted}")


def _resolve(document: Any, tokens: list[str], op: str) -> list[str]:
    """Translate AMC ``data``/``list`` indexes into array positions."""
    resolved: list[str] = []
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
        resolved.append(token)
        if is_last:
            break
        node = _child(node, token)
    return resolved


def _child(node: Any, token: str) -> Any:
    if isinstance(node, list):
        try:
            return node[int(token)]
        except (ValueError, IndexError) as err:
            raise PatchError(f"bad array position {token}") from err
    if isinstance(node, MutableMapping):
        if token not in node:
            raise PatchError(f"missing member {token}")
        return node[token]
    raise PatchError(f"cannot descend into {type(node).__name__}")


def apply_operation(document: MutableMapping[str, Any], operation: Mapping[str, Any]) -> None:
    """Apply one operation in place. Raises PatchError when it does not fit."""
    op = operation.get("op")
    path = operation.get("path")
    if op not in ("add", "replace", "remove") or not isinstance(path, str):
        raise PatchError(f"unsupported operation {op!r}")
    if not path.startswith("/"):
        raise PatchError("path must start with /")
    tokens = [_unescape(token) for token in path.split("/")[1:]]
    if not tokens or tokens == [""]:
        raise PatchError("cannot patch the document root")
    tokens = _resolve(document, tokens, op)
    parent: Any = document
    for token in tokens[:-1]:
        parent = _child(parent, token)
    last = tokens[-1]

    if isinstance(parent, list):
        if op == "add" and last == "-":
            parent.append(operation.get("value"))
            return
        try:
            position = int(last)
        except ValueError as err:
            raise PatchError(f"bad array position {last}") from err
        if op == "add":
            if not 0 <= position <= len(parent):
                raise PatchError(f"array position {position} out of range")
            parent.insert(position, operation.get("value"))
        elif not 0 <= position < len(parent):
            raise PatchError(f"array position {position} out of range")
        elif op == "replace":
            parent[position] = operation.get("value")
        else:
            del parent[position]
        return

    if not isinstance(parent, MutableMapping):
        raise PatchError(f"cannot patch inside {type(parent).__name__}")
    if op == "add":
        parent[last] = operation.get("value")
    elif last not in parent:
        raise PatchError(f"missing member {last}")
    elif op == "replace":
        parent[last] = operation.get("value")
    else:
        del parent[last]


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

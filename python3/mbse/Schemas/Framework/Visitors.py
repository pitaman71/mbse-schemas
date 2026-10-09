"""Visitors: schema-agnostic handles for traversing, analyzing, and modifying data.

For each schema element `OfX`, `Visitors.OfX` is a handle positioned at a value of that kind. A handle can read the
value, visit its parts, and modify it. Client code obtains handles from a store's builders and the serializers, never
by instantiating them. Builders and serializers implement these protocols; proxies do not (a proxy would be
`Visitable`).

Child handles (properties, adjacencies, entries, links, kind-specific values) are never returned: they are passed to a
callback. Every method that is not a query returns `self`, so calls chain.

The value builders used in the DSL are handles: in `.street1(lambda v: v.set('foo'))`, `v` is a `Visitors.OfNative`.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Hashable
from typing import Any, Protocol

__all__ = [
    "Native",
    "OfAny",
    "OfNative",
    "OfProperty",
    "OfObject",
    "OfAdjacency",
    "OfEntry",
    "OfLink",
    "OfRelation",
    "OfUnion",
    "OfIntersection",
    "OfIndexed",
    "OfItem",
    "Visitable",
    "Number",
    "wire_key",
]

Native = int | float | str | bool | bytes


_JSON_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")
_NON_FINITE = {".inf": math.inf, "+.inf": math.inf, "-.inf": -math.inf, ".nan": math.nan}


class Number:
    """A number that is not an integer, as JSON or YAML wrote it: its `text`, kept as read, so that a value no schema
    types (`1.10`, `1E2`, more digits than a float holds) is written back as read and compared by it. A declared float
    converts it (`float(number)`); YAML's spellings of the non-finite numbers (`.inf`, `-.Inf`, `.nan`) convert too."""

    __slots__ = ("text",)
    text: str

    def __init__(self, text: str):
        object.__setattr__(self, "text", text)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Number is immutable")

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Number) and other.text == self.text

    def __hash__(self) -> int:
        return hash(("Number", self.text))

    def __repr__(self) -> str:
        return f"Number({self.text!r})"

    def __copy__(self) -> Number:
        return self  # immutable

    def __deepcopy__(self, memo: dict) -> Number:
        return self

    def __float__(self) -> float:
        lowered = self.text.lower()
        return _NON_FINITE[lowered] if lowered in _NON_FINITE else float(self.text)

    def json(self) -> str:
        """The number's JSON text: its text, when that is a JSON number; otherwise `ValueError`."""
        if not _JSON_NUMBER.fullmatch(self.text):
            raise ValueError(f"the number {self.text} has no JSON form")
        return self.text


def wire_key(value: Any) -> Hashable:
    """The equality key of plain data, by wire value: `1` and `1.0` differ, a `Number` compares by its text, a mapping
    by its keys and values in any order, a list item by item."""
    if isinstance(value, dict):
        return ("mapping", frozenset((key, wire_key(item)) for key, item in value.items()))
    if isinstance(value, (list, tuple)):
        return ("list", tuple(wire_key(item) for item in value))
    if isinstance(value, float):
        return ("float", value.hex())
    return (type(value).__name__, value)


class OfAny(Protocol):
    """A value of any kind.

    Each `as_<kind>` method passes the visitor for that kind to its callback. When reading, only the callback matching
    the value's actual kind is called, so chaining several `as_<kind>` calls dispatches on kind. When writing, the call
    selects the kind.
    """

    def as_native(self, callback: Callable[[OfNative], Any]) -> OfAny: ...

    def as_object(self, callback: Callable[[OfObject], Any]) -> OfAny: ...

    def as_union(self, callback: Callable[[OfUnion], Any]) -> OfAny: ...

    def as_intersection(self, callback: Callable[[OfIntersection], Any]) -> OfAny: ...

    def as_indexed(self, callback: Callable[[OfIndexed], Any]) -> OfAny: ...


class OfNative(Protocol):
    """A native value. Reading an absent value raises."""

    def has(self) -> bool: ...

    def get(self) -> Native: ...

    def set(self, value: Native) -> OfNative: ...

    def clear(self) -> OfNative: ...


class OfProperty(Protocol):
    """One named property of an object or entry. Reading the value of an absent property raises."""

    def name(self) -> str: ...

    def has(self) -> bool: ...

    def value(self, callback: Callable[[OfAny], Any]) -> OfProperty: ...

    def clear(self) -> OfProperty: ...


class OfObject(Protocol):
    """An object: named properties plus adjacencies to relations."""

    def properties(self, callback: Callable[[OfProperty], Any]) -> OfObject:
        """Calls `callback` once for each property that is present."""
        ...

    def has(self, name: str) -> bool: ...

    def property(self, name: str, callback: Callable[[OfProperty], Any]) -> OfObject:
        """Calls `callback` with the named property, present or not."""
        ...

    def clear(self, name: str) -> OfObject: ...

    def adjacencies(self, callback: Callable[[OfAdjacency], Any]) -> OfObject:
        """Calls `callback` once for each adjacency declared by the object's schema."""
        ...

    def adjacency(self, name: str, callback: Callable[[OfAdjacency], Any]) -> OfObject: ...

    def identify(self, value: Visitable) -> OfObject:
        """Called by a value object's `accept`, before anything else, with the value object itself, so that a visitor
        can tell which object it is given (to write its symbol, or to link to it)."""
        ...

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfObject:
        """Calls `callback` with the properties no schema declares, a mutable mapping from name to plain value: a reader
        adds those it holds, and a builder's are those it builds with."""
        ...


class OfAdjacency(Protocol):
    """The entries of one relation seen from one object, which fills its own link (`me`)."""

    def name(self) -> str:
        """Name of the adjacency on the object, e.g. 'addresses'."""
        ...

    def me(self) -> str:
        """Name of the link this object fills."""
        ...

    def entries(self, callback: Callable[[OfEntry], Any]) -> OfAdjacency: ...

    def add(self, callback: Callable[[OfEntry], Any]) -> OfAdjacency:
        """Adds a new entry with this object's own link already filled, after `callback` fills in the rest.
        Adding an entry equal to an existing one is elided."""
        ...

    def remove(self, entry: OfEntry) -> OfAdjacency: ...


class OfEntry(Protocol):
    """One relation entry: its links and properties."""

    def links(self, callback: Callable[[OfLink], Any]) -> OfEntry: ...

    def link(self, name: str, callback: Callable[[OfLink], Any]) -> OfEntry: ...

    def properties(self, callback: Callable[[OfProperty], Any]) -> OfEntry:
        """Calls `callback` once for each property that is present."""
        ...

    def has(self, name: str) -> bool: ...

    def property(self, name: str, callback: Callable[[OfProperty], Any]) -> OfEntry:
        """Calls `callback` with the named property, present or not."""
        ...

    def clear(self, name: str) -> OfEntry: ...

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfEntry:
        """Calls `callback` with the properties no schema declares, a mutable mapping from name to plain value: a reader
        adds those it holds, and a builder's are those it builds with."""
        ...


class OfLink(Protocol):
    """One named link of an entry."""

    def name(self) -> str: ...

    def target(self, callback: Callable[[Visitable], Any]) -> OfLink:
        """Calls `callback` with the linked object."""
        ...

    def set(self, target: Visitable) -> OfLink: ...


class OfRelation(Protocol):
    """All entries of a relation. Internal to implementations; no relation builder is exposed to callers."""

    def links(self, callback: Callable[[str], Any]) -> OfRelation:
        """Calls `callback` once with each link name."""
        ...

    def entries(self, callback: Callable[[OfEntry], Any]) -> OfRelation: ...


class OfUnion(Protocol):
    """A union value: an object whose properties are the union's branches, by name, and which holds exactly one of them.
    Writing a branch clears any other."""

    def properties(self, callback: Callable[[OfProperty], Any]) -> OfUnion:
        """Calls `callback` for the branch that is present, if any."""
        ...

    def has(self, name: str) -> bool: ...

    def property(self, name: str, callback: Callable[[OfProperty], Any]) -> OfUnion:
        """Calls `callback` with the named branch, present or not."""
        ...

    def clear(self, name: str) -> OfUnion: ...

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfUnion:
        """Calls `callback` with the properties no schema declares, a mutable mapping from name to plain value: a reader
        adds those it holds, and a builder's are those it builds with."""
        ...


class OfIntersection(Protocol):
    """An intersection value: an object whose properties are the intersection's parts, by name, and which holds every
    one of them."""

    def properties(self, callback: Callable[[OfProperty], Any]) -> OfIntersection:
        """Calls `callback` once for each part that is present."""
        ...

    def has(self, name: str) -> bool: ...

    def property(self, name: str, callback: Callable[[OfProperty], Any]) -> OfIntersection:
        """Calls `callback` with the named part, present or not."""
        ...

    def clear(self, name: str) -> OfIntersection: ...

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfIntersection:
        """Calls `callback` with the properties no schema declares, a mutable mapping from name to plain value: a reader
        adds those it holds, and a builder's are those it builds with."""
        ...


class OfIndexed(Protocol):
    """A list: its items, in order, each a value of the list's item schema. An item written with no value is left
    out. Items are addressed by position (`item`, `remove`) and by key (`pairs`, `at`, `put`, `discard`): a positional
    list's keys are its positions from its extent's minimum, and a keyed list's are values of its key schema, each
    written through a `Visitors.OfAny` callback."""

    def items(self, callback: Callable[[OfAny], Any]) -> OfIndexed:
        """Calls `callback` once for each item, in order."""
        ...

    def item(self, index: int, callback: Callable[[OfAny], Any]) -> OfIndexed:
        """Calls `callback` with the item at `index`; raises LookupError for an index the list does not have."""
        ...

    def append(self, callback: Callable[[OfAny], Any]) -> OfIndexed:
        """Appends the item `callback` writes."""
        ...

    def remove(self, index: int) -> OfIndexed:
        """Removes the item at `index`; raises LookupError for an index the list does not have."""
        ...

    def clear(self) -> OfIndexed:
        """Removes every item."""
        ...

    def pairs(self, callback: Callable[[OfItem], Any]) -> OfIndexed:
        """Calls `callback` once for each item, in order, with its key and value."""
        ...

    def at(self, key: Callable[[OfAny], Any], callback: Callable[[OfAny], Any]) -> OfIndexed:
        """Calls `callback` with the value of the item whose key `key` writes; raises LookupError when there is none."""
        ...

    def put(self, key: Callable[[OfAny], Any], value: Callable[[OfAny], Any]) -> OfIndexed:
        """Writes, through `value`, the value of the item whose key `key` writes, adding the item when there is none: a
        positional list appends at its next key. A keyed list takes `put`, and raises TypeError on `append`."""
        ...

    def discard(self, key: Callable[[OfAny], Any]) -> OfIndexed:
        """Removes the item whose key `key` writes; raises LookupError when there is none."""
        ...


class OfItem(Protocol):
    """One item of a list, seen through `OfIndexed.pairs`: its key, read-only, and its value."""

    def key(self, callback: Callable[[OfAny], Any]) -> OfItem: ...

    def value(self, callback: Callable[[OfAny], Any]) -> OfItem: ...


class Visitable(Protocol):
    """An in-memory object that can be visited, e.g. a proxy. It is not a visitor itself."""

    def identity(self) -> Hashable:
        """In-memory identity, stable for the object's lifetime. Serializers map it 1:1 to a transaction symbol."""
        ...

    def schema_name(self) -> str:
        """Registered name of the object's schema, carried by serialized references to a reference object; '' for a
        value object whose schema is not registered."""
        ...

    def owner(self) -> Visitable | None:
        """The object that owns this value object, or None for a reference object."""
        ...

    def accept(self, visitor: OfObject) -> None:
        """Writes this object's properties and adjacency entries into `visitor`, then, if it holds any, the properties no
        schema declares (`OfObject.undeclared`)."""
        ...

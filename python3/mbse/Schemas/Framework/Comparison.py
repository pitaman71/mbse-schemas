"""Comparison: compares values under their schema, as EQUALITY.md defines.

For each schema element `OfX`, `Comparison.OfX` implements `Visitors.OfX` and records the value written into it.
`a.compare(b)` compares two recordings and returns -1, 0 or 1 when `a` is less than, equal to or greater than `b`, and
`None` when they are incomparable. `Comparison.OfNative(schema, value)` and `Comparison.OfObject(schema, instance)`
record a value when constructed; an instance writes itself in through `Visitable.accept`.

- Absent compares equal to absent; absent and present are incomparable. So do values under different schemas.
- Properties no schema declares (`undeclared`) compare by wire value: equal when both hold the same names with equal
  plain values, otherwise incomparable.
- `OfNative`: a value must have exactly the schema's native type; one of a type this implementation cannot read is
  plain data, equal by wire value or incomparable. `int`, `float`, `str` and `bytes` are ordered:
  strings by code point, bytes lexicographically, floats by value with `-0.0` before `0.0`. NaNs equal each other
  and are incomparable with other floats. Booleans are equal or incomparable.
- `OfObject`: equal when every property its schema declares is absent in both or equal in both; otherwise
  incomparable. A value object compares deeply: its adjacencies participate too, and so do those of the value objects
  it holds; a recorded object's own adjacencies do not.
- `OfProperty` and `OfAny` compare their values; values of different kinds are incomparable.
- `OfUnion`: equal when both hold the same branch with equal values; otherwise incomparable.
- `OfIntersection`: equal when every part is absent in both or equal in both; otherwise incomparable.
- `OfIndexed`: positional, item by item, under the item schema: the first pair that is not equal decides, and a list
  that is a prefix of the other is less, so lists of ordered natives order lexicographically. Keyed, equal when both
  hold the same keys with equal values, in any order; otherwise incomparable.
- `OfLink`: equal when both link the same object (by identity), or, within two recordings, value objects at the same
  path from their roots (`home`, `reach.phone`); otherwise incomparable.
- `OfEntry`: equal when every link and property is equal; otherwise incomparable.
- `OfAdjacency`: seen from one object (whose own link is implied), the entries of a relation with a `unique` clause
  form a set, so adding an entry equal to one already there is elided, and two adjacencies are equal when both hold
  equal entries; an open relation's are a list, equal entries kept, and two are equal when their entries are, in
  order. Otherwise incomparable.

`Visitors.OfRelation` has no implementation: it declares no way to write
entries into it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable
from typing import Any

from . import Errors, Schemas, Visitors
from .Visitors import Native

__all__ = [
    "Result", "OfAny", "OfNative", "OfProperty", "OfObject", "OfUnion", "OfIntersection", "OfIndexed", "OfItem",
    "OfAdjacency", "OfEntry", "OfLink",
]

Result = int | None
"""-1, 0 or 1 when ordered or equal; None when incomparable."""


def _sign(a: Any, b: Any) -> int:
    return (a > b) - (a < b)


def _all_equal(results: list[Result]) -> Result:
    """Unordered composites: equal when every part is equal, otherwise incomparable."""
    return 0 if all(result == 0 for result in results) else None


def _natives(a: Native, b: Native) -> Result:
    """Compares two values of the same native type."""
    if isinstance(a, bool):
        return 0 if a == b else None
    if isinstance(a, float):
        assert isinstance(b, float)
        if math.isnan(a) or math.isnan(b):
            return 0 if math.isnan(a) and math.isnan(b) else None
        return _sign((a, math.copysign(1.0, a)), (b, math.copysign(1.0, b)))
    return _sign(a, b)


class OfNative:
    """`Visitors.OfNative` recording one native value, which must have exactly the schema's native type."""

    def __init__(self, schema: Schemas.OfNative.Data, value: Native | None = None):
        self._schema = schema
        self._value: tuple[Native, ...] = ()
        if value is not None:
            self.set(value)

    def has(self) -> bool:
        return bool(self._value)

    def get(self) -> Native:
        if not self._value:
            raise AttributeError("the value is not set")
        return self._value[0]

    def set(self, value: Native) -> OfNative:
        if self._schema.type is None:  # plain data, of a type this implementation cannot read
            self._schema.to_plain(value)
            self._value = (value,)
            return self
        host = self._schema.type
        if type(value) is not host:
            raise TypeError(f"expected {host.__name__}, got {type(value).__name__}")
        self._value = (value,)
        return self

    def clear(self) -> OfNative:
        self._value = ()
        return self

    def compare(self, other: OfNative) -> Result:
        if not self._value or not other._value:
            return 0 if not self._value and not other._value else None
        if self._schema.type is not other._schema.type:
            return None
        if self._schema.type is None:
            return _undeclared(self._value[0], other._value[0])
        return _natives(self._value[0], other._value[0])


def _undeclared(a: Any, b: Any) -> Result:
    """Plain data compares by wire value: equal, or incomparable."""
    return 0 if Visitors.wire_key(a) == Visitors.wire_key(b) else None


Path = tuple[str | int, ...]
"""The way from a recorded root to a value in it: property names, and indexes in lists."""


class _Paths:
    """Where the value objects recorded under one root are: the path from the root to each, by identity, so that links
    to them compare by where they are rather than by which object they are."""

    def __init__(self) -> None:
        self.paths: dict[Hashable, Path] = {}


class OfAny:
    """`Visitors.OfAny` recording a value of the kind its schema declares."""

    def __init__(self, schema: Schemas.OfAny.Data, paths: _Paths | None = None, path: Path = ()):
        self._schema, self._paths, self._path = Schemas.structure(schema), paths, path
        self._value: OfNative | OfObject | OfUnion | OfIntersection | OfIndexed | None = None

    def _absent(self) -> bool:
        if isinstance(self._value, OfNative):
            return not self._value.has()
        return self._value is None or (isinstance(self._value, (OfUnion, OfIntersection)) and self._value._absent())

    def as_native(self, callback: Callable[[Visitors.OfNative], Any]) -> OfAny:
        if not isinstance(self._schema, Schemas.OfNative.Data):
            raise TypeError("the schema is not a native schema")
        if not isinstance(self._value, OfNative):
            self._value = OfNative(self._schema)
        callback(self._value)
        return self

    def as_object(self, callback: Callable[[Visitors.OfObject], Any]) -> OfAny:
        if not isinstance(self._schema, Schemas.OfObject.Data):
            raise TypeError("the schema is not an object schema")
        if not isinstance(self._value, OfObject):
            self._value = OfObject(self._schema, paths=self._paths, path=self._path, value=True)
        callback(self._value)
        return self

    def as_union(self, callback: Callable[[Visitors.OfUnion], Any]) -> OfAny:
        if not isinstance(self._schema, Schemas.OfUnion.Data):
            raise TypeError("the schema is not a union schema")
        if not isinstance(self._value, OfUnion):
            self._value = OfUnion(self._schema, self._paths, self._path)
        callback(self._value)
        return self

    def as_intersection(self, callback: Callable[[Visitors.OfIntersection], Any]) -> OfAny:
        if not isinstance(self._schema, Schemas.OfIntersection.Data):
            raise TypeError("the schema is not an intersection schema")
        if not isinstance(self._value, OfIntersection):
            self._value = OfIntersection(self._schema, self._paths, self._path)
        callback(self._value)
        return self

    def as_indexed(self, callback: Callable[[Visitors.OfIndexed], Any]) -> OfAny:
        if not isinstance(self._schema, Schemas.OfIndexed.Data):
            raise TypeError("the schema is not a list schema")
        if not isinstance(self._value, OfIndexed):
            self._value = OfIndexed(self._schema, self._paths, self._path)
        callback(self._value)
        return self

    def compare(self, other: OfAny) -> Result:
        if self._absent() or other._absent():
            return 0 if self._absent() and other._absent() else None
        if type(self._value) is not type(other._value):
            return None
        return self._value.compare(other._value)  # type: ignore[arg-type, union-attr]


class _Members:
    """A union or intersection value, recorded as the `OfProperty`s of its branches or parts."""

    def __init__(self, schema: Schemas.OfUnion.Data | Schemas.OfIntersection.Data, paths: _Paths | None = None,
                 path: Path = ()):
        self._schema = schema
        self._properties = _Properties(schema.properties, paths, path)
        self._undeclared: dict[str, Any] = {}

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> Any:
        self._properties.each(callback)
        return self

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> Any:
        callback(self._undeclared)
        return self

    def has(self, name: str) -> bool:
        return self._properties.has(name)

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> Any:
        self._properties.one(name, callback)
        return self

    def clear(self, name: str) -> Any:
        self._properties.clear(name)
        return self

    def _absent(self) -> bool:
        return not any(self._properties.has(name) for name in self._schema.properties) and not self._undeclared

    def compare(self, other: _Members) -> Result:
        if self._schema is not other._schema:
            return None
        return _all_equal(self._properties.compare(other._properties) + [_undeclared(self._undeclared, other._undeclared)])


class OfUnion(_Members):
    """`Visitors.OfUnion` recording a union value: the branch it holds, and its value. Writing a branch clears any
    other."""

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> OfUnion:
        if name in self._schema.properties:
            for other in self._schema.properties:
                if other != name:
                    self._properties.clear(other)
        self._properties.one(name, callback)
        return self


class OfIntersection(_Members):
    """`Visitors.OfIntersection` recording an intersection value: its parts, and their values."""


class OfIndexed:
    """`Visitors.OfIndexed` recording a list: its items, in order, each an `OfAny` of the item schema, and in a keyed
    list each one's key, an `OfAny` of the key schema. An item written with no value is left out. Positional lists
    compare item by item; keyed lists are equal when they hold equal values under equal keys, in any order."""

    def __init__(self, schema: Schemas.OfIndexed.Data, paths: _Paths | None = None, path: Path = ()):
        self._schema, self._paths, self._path = schema, paths, path
        self._items: list[OfAny] = []
        self._keys: list[OfAny] = []  # a keyed list's

    def _slot(self) -> OfAny:
        return OfAny(self._schema.item, self._paths, (*self._path, len(self._items)))

    def items(self, callback: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        for item in list(self._items):
            callback(item)
        return self

    def item(self, index: int, callback: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        callback(Errors.item(self._items, index))
        return self

    def append(self, callback: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        if not self._schema.positional:
            raise TypeError("a keyed list takes put, not append")
        return self._add(None, callback)

    def _add(self, key: OfAny | None, callback: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        item = self._slot()
        callback(item)
        added = [] if item._absent() else [item]
        self._items.extend(added)
        self._keys.extend([key] * len(added) if key is not None else [])
        return self

    def remove(self, index: int) -> OfIndexed:
        Errors.item(self._items, index)
        del self._items[index]
        del self._keys[index:index + 1]
        return self

    def clear(self) -> OfIndexed:
        self._items, self._keys = [], []
        return self

    def _key(self, position: int) -> OfAny:
        """The key of the item at `position`: a keyed list's own, or a positional list's index from its minimum."""
        if not self._schema.positional:
            return self._keys[position]
        key = OfAny(_INT)
        key.as_native(lambda n: n.set(self._schema.minimum + position))
        return key

    def pairs(self, callback: Callable[[Visitors.OfItem], Any]) -> OfIndexed:
        for position, item in enumerate(list(self._items)):
            callback(OfItem(self._key(position), item))
        return self

    def _written(self, key: Callable[[Visitors.OfAny], Any]) -> OfAny:
        written = OfAny(_INT if self._schema.positional else self._schema.key)
        key(written)
        if written._absent():
            raise ValueError("a key needs a value")
        return written

    def _position(self, key: OfAny, appending: bool = False) -> int:
        """The position of the item at `key`; `appending` admits a positional list's next key."""
        if self._schema.positional:
            index = key._value.get() - self._schema.minimum  # type: ignore[union-attr]
            if not 0 <= index < len(self._items) + appending:
                raise LookupError(f"the list has no item {key._value.get()}")  # type: ignore[union-attr]
            return index
        found = next((i for i, k in enumerate(self._keys) if k.compare(key) == 0), None)
        if found is None:
            raise LookupError("the list has no item with this key")
        return found

    def at(self, key: Callable[[Visitors.OfAny], Any], callback: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        return self.item(self._position(self._written(key)), callback)

    def put(self, key: Callable[[Visitors.OfAny], Any], value: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        written = self._written(key)
        if self._schema.positional:
            index = self._position(written, appending=True)
            return self._add(None, value) if index == len(self._items) else self.item(index, value)
        if any(k.compare(written) == 0 for k in self._keys):
            return self.item(self._position(written), value)
        return self._add(written, value)

    def discard(self, key: Callable[[Visitors.OfAny], Any]) -> OfIndexed:
        return self.remove(self._position(self._written(key)))

    def compare(self, other: OfIndexed) -> Result:
        if self._schema is not other._schema:
            return None
        if not self._schema.positional:
            return self._compare_keyed(other)
        for mine, theirs in zip(self._items, other._items):
            result = mine.compare(theirs)
            if result != 0:
                return result
        return _sign(len(self._items), len(other._items))

    def _compare_keyed(self, other: OfIndexed) -> Result:
        """Equal when both hold the same keys, each with equal values, in any order; otherwise incomparable."""
        if len(self._items) != len(other._items):
            return None
        theirs = list(zip(other._keys, other._items))
        return _all_equal([0 if any(key.compare(k) == 0 and item.compare(v) == 0 for k, v in theirs) else None
                           for key, item in zip(self._keys, self._items)])


_INT = Schemas.OfNative.Data(int)
"""The keys of a positional list."""


class OfItem:
    """`Visitors.OfItem` over one recorded item: its key and its value."""

    def __init__(self, key: OfAny, value: OfAny):
        self._key, self._value = key, value

    def key(self, callback: Callable[[Visitors.OfAny], Any]) -> OfItem:
        callback(self._key)
        return self

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> OfItem:
        callback(self._value)
        return self


class OfProperty:
    """`Visitors.OfProperty` recording one named property's value."""

    def __init__(self, name: str, schema: Schemas.OfAny.Data, paths: _Paths | None = None, path: Path = ()):
        self._name, self._schema, self._paths, self._path = name, schema, paths, path
        self._value = OfAny(schema, paths, path)

    def name(self) -> str:
        return self._name

    def has(self) -> bool:
        return not self._value._absent()

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> OfProperty:
        callback(self._value)
        return self

    def clear(self) -> OfProperty:
        self._value = OfAny(self._schema, self._paths, self._path)
        return self

    def compare(self, other: OfProperty) -> Result:
        return self._value.compare(other._value)


class _Properties:
    """Named properties declared by a schema, recorded as `OfProperty`s."""

    def __init__(self, properties: dict[str, Any], paths: _Paths | None = None, path: Path = ()):
        self._schemas = {name: prop.type for name, prop in properties.items()}  # each property's type, by name
        self._paths, self._path = paths, path
        self._slots: dict[str, OfProperty] = {}

    def each(self, callback: Callable[[Visitors.OfProperty], Any]) -> None:
        for name in self._schemas:
            if self.has(name):
                callback(self._slots[name])

    def has(self, name: str) -> bool:
        return name in self._slots and self._slots[name].has()

    def one(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> None:
        if name not in self._schemas:
            raise KeyError(f"unknown property {name!r}")
        callback(self._slots.setdefault(name, OfProperty(name, self._schemas[name], self._paths, (*self._path, name))))

    def clear(self, name: str) -> None:
        self._slots.pop(name, None)

    def _slot(self, name: str) -> OfProperty:
        """The recorded property, or an absent one if it was never written."""
        return self._slots.get(name) or OfProperty(name, self._schemas[name], self._paths, (*self._path, name))

    def compare(self, other: _Properties) -> list[Result]:
        return [self._slot(name).compare(other._slot(name)) for name in self._schemas]


class OfObject:
    """`Visitors.OfObject` recording an object's properties and adjacency entries. With `instance`, the instance writes
    itself in through `accept`. A value object (`value`) compares its adjacencies too."""

    def __init__(self, schema: Schemas.OfObject.Data, instance: Visitors.Visitable | None = None, *,
                 paths: _Paths | None = None, path: Path = (), value: bool = False):
        self._schema, self._path, self._value = schema, path, value
        self._paths = _Paths() if paths is None else paths
        self._properties = _Properties(schema.properties, self._paths, path)
        self._adjacencies: dict[str, OfAdjacency] = {}
        self._undeclared: dict[str, Any] = {}
        if instance is not None:
            instance.accept(self)

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> OfObject:
        self._properties.each(callback)
        return self

    def has(self, name: str) -> bool:
        return self._properties.has(name)

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> OfObject:
        self._properties.one(name, callback)
        return self

    def clear(self, name: str) -> OfObject:
        self._properties.clear(name)
        return self

    def adjacencies(self, callback: Callable[[Visitors.OfAdjacency], Any]) -> OfObject:
        for name in self._schema.adjacencies:
            self.adjacency(name, callback)
        return self

    def adjacency(self, name: str, callback: Callable[[Visitors.OfAdjacency], Any]) -> OfObject:
        if name not in self._schema.adjacencies:
            raise KeyError(f"unknown adjacency {name!r}")
        callback(self._adjacency(name))
        return self

    def _adjacency(self, name: str) -> OfAdjacency:
        return self._adjacencies.setdefault(name, OfAdjacency(name, self._schema.adjacencies[name], self._paths))

    def identify(self, value: Visitors.Visitable) -> OfObject:
        self._paths.paths[value.identity()] = self._path
        return self

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfObject:
        callback(self._undeclared)
        return self

    def compare(self, other: OfObject) -> Result:
        if self._schema is not other._schema:
            return None
        results = self._properties.compare(other._properties) + [_undeclared(self._undeclared, other._undeclared)]
        if self._value:
            results += [self._adjacency(name).compare(other._adjacency(name)) for name in self._schema.adjacencies]
        return _all_equal(results)


class OfAdjacency:
    """`Visitors.OfAdjacency` recording the entries of one relation seen from one object. Adding an entry equal to one
    already recorded is elided."""

    def __init__(self, name: str, schema: Schemas.OfAdjacency.Data, paths: _Paths | None = None):
        self._name, self._schema, self._paths = name, schema, paths
        self._entries: list[OfEntry] = []

    def name(self) -> str:
        return self._name

    def me(self) -> str:
        return self._schema.me

    def entries(self, callback: Callable[[Visitors.OfEntry], Any]) -> OfAdjacency:
        for entry in list(self._entries):
            callback(entry)
        return self

    def add(self, callback: Callable[[Visitors.OfEntry], Any]) -> OfAdjacency:
        entry = OfEntry(self._schema.relation, self._schema.me, self._paths)
        callback(entry)
        if self._schema.relation.open or not any(entry.compare(existing) == 0 for existing in self._entries):
            self._entries.append(entry)
        return self

    def remove(self, entry: Visitors.OfEntry) -> OfAdjacency:
        self._entries = [e for e in self._entries if e is not entry]
        return self

    def compare(self, other: OfAdjacency) -> Result:
        if self._schema.relation is not other._schema.relation or self._schema.me != other._schema.me:
            return None
        if len(self._entries) != len(other._entries):
            return None
        if self._schema.relation.open:
            return _all_equal([e.compare(o) for e, o in zip(self._entries, other._entries)])
        return _all_equal([0 if any(e.compare(o) == 0 for o in other._entries) else None for e in self._entries])


class OfEntry:
    """`Visitors.OfEntry` recording one relation entry's links and properties. The link named `me`, if any, is the
    owning object's own link: it is implied and cannot be set."""

    def __init__(self, relation: Schemas.OfRelation.Data, me: str | None = None, paths: _Paths | None = None):
        self._relation, self._me, self._paths = relation, me, paths
        self._links: dict[str, OfLink] = {}
        self._properties = _Properties(relation.properties)
        self._undeclared: dict[str, Any] = {}

    def _names(self) -> list[str]:
        return [name for name in self._relation.links if name != self._me]

    def links(self, callback: Callable[[Visitors.OfLink], Any]) -> OfEntry:
        for name in self._names():
            self.link(name, callback)
        return self

    def link(self, name: str, callback: Callable[[Visitors.OfLink], Any]) -> OfEntry:
        if name not in self._names():
            raise KeyError(f"{name!r} is not a link this entry can set")
        callback(self._links.setdefault(name, OfLink(name, self._paths)))
        return self

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> OfEntry:
        self._properties.each(callback)
        return self

    def has(self, name: str) -> bool:
        return self._properties.has(name)

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> OfEntry:
        self._properties.one(name, callback)
        return self

    def clear(self, name: str) -> OfEntry:
        self._properties.clear(name)
        return self

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> OfEntry:
        callback(self._undeclared)
        return self

    def compare(self, other: OfEntry) -> Result:
        if self._relation is not other._relation or self._me != other._me:
            return None
        links = [self._links.get(n, OfLink(n, self._paths)).compare(other._links.get(n, OfLink(n, self._paths))) for n in self._names()]
        return _all_equal(links + self._properties.compare(other._properties)
                          + [_undeclared(self._undeclared, other._undeclared)])


class OfLink:
    """`Visitors.OfLink` recording the object one link targets."""

    def __init__(self, name: str, paths: _Paths | None = None):
        self._name, self._paths = name, paths
        self._target: tuple[Visitors.Visitable, ...] = ()

    def name(self) -> str:
        return self._name

    def target(self, callback: Callable[[Visitors.Visitable], Any]) -> OfLink:
        if not self._target:
            raise ValueError(f"link {self._name!r} is not set")
        callback(self._target[0])
        return self

    def set(self, target: Visitors.Visitable) -> OfLink:
        self._target = (target,)
        return self

    def _where(self) -> Path | None:
        """The path to the linked value object within its recording, if it is one recorded there."""
        return None if self._paths is None else self._paths.paths.get(self._target[0].identity())

    def compare(self, other: OfLink) -> Result:
        if not self._target or not other._target:
            return 0 if not self._target and not other._target else None
        mine, theirs = self._where(), other._where()
        if mine is not None or theirs is not None:
            return 0 if mine == theirs else None
        return 0 if self._target[0].identity() == other._target[0].identity() else None

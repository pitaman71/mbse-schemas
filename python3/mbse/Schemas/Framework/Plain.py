"""Plain: conversion between values and plain data (dicts, lists, strings, numbers, booleans, null).

`ToPlain(store)(schema, value)` and `FromPlain(store)(schema, plain)` dispatch on the schema's kind;
`ToPlain(store).OfObject(...)` etc. are the per-kind forms. The store (see `Stores`) names the schemas of the objects
written, and builds the objects read. JSON and YAML are thin text encodings of plain data.

An object snapshot has the shape `{"root": symbol, "objects": {symbol: object}}`. Each object maps property names to
plain values and adjacency names to lists of entries. An entry maps the other links to references and the entry
properties to plain values; the object's own link is implied. A reference is `{"$ref": symbol, "$schema": name}`:
object content carries no schema, so references carry the schema name, and the root schema is passed in.

`ToPlain(store).OfObject` includes only the root object, so its references are unresolved and `FromPlain` rejects them.
`ToPlain(store).Reachable` also includes every object reachable through adjacencies (see `Reachable`). Decoding builds
new objects in the store, except an object of a singleton schema, which updates the store's instance.

The serializers are visitors: a value writes itself into them through `Visitable.accept`.

Properties that no schema declares are kept, by default: read as their plain data and written back after the
declared ones, in the order read (see `Visitors.OfObject.undeclared`). Reading with `closed=True` refuses them, raising
`DecodeError`. A key that starts with `$` is never an undeclared property, and an undeclared property cannot hold a
reference. JSON and YAML read a number that is not an integer as a `Number`, which keeps its text.

A value object (a property whose schema is an `OfObject`) is written nested, as a mapping of its properties. Union
and intersection values are written the same way, with the union's branches or the intersection's parts as the
properties: a union value `{"phone": {"number": "+44"}}` holds exactly one branch, and an intersection value
`{"stamp": {...}, "audit": {...}}` each of its parts. A positional list is written as an array of its items; a keyed
list as a mapping from its keys' text when its key is a native, otherwise as an array of `{"key": ..., "value": ...}`.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Hashable, Mapping
from typing import Any, NamedTuple, Protocol

from . import Errors, Reachable, Schemas, Stores, Visitors
from .Errors import DecodeError, path
from .Visitors import Native, Number

__all__ = ["PlainData", "Number", "ToPlain", "FromPlain"]

PlainData = None | bool | int | float | Number | str | list["PlainData"] | dict[str, "PlainData"]

REF = "$ref"
SCHEMA = "$schema"
ID = "$id"


# --- Writers: Visitors that write plain data ---


class _NativeWriter:
    """`Visitors.OfNative` writing one key of a plain dict."""

    def __init__(self, out: dict[str, PlainData], name: str, schema: Schemas.OfNative.Data):
        self._out, self._name, self._schema = out, name, schema

    def has(self) -> bool:
        return self._name in self._out

    def get(self) -> Native:
        return self._schema.from_plain(self._out[self._name])

    def set(self, value: Native) -> _NativeWriter:
        self._out[self._name] = self._schema.to_plain(value)
        return self

    def clear(self) -> _NativeWriter:
        self._out.pop(self._name, None)
        return self


Ref = Callable[[Visitors.Visitable], dict[str, PlainData]]
Symbol = Callable[[Visitors.Visitable], "str | None"]


def _unlinked(value: Visitors.Visitable) -> str | None:
    return None


class _AnyWriter:
    """`Visitors.OfAny` writing one key of a plain dict: a native, or a value object (an object's, a union value or an
    intersection value), nested. `ref` writes references to linked objects, and `symbol` gives a value object's symbol
    when something links to it."""

    def __init__(self, out: dict[str, PlainData], name: str, schema: Schemas.OfAny.Data, ref: Ref, symbol: Symbol):
        self._out, self._name, self._ref, self._symbol = out, name, ref, symbol
        self._schema = Schemas.structure(schema)

    def as_native(self, callback: Callable[[Visitors.OfNative], Any]) -> _AnyWriter:
        if not isinstance(self._schema, Schemas.OfNative.Data):
            raise TypeError(f"property {self._name!r} is not native")
        callback(_NativeWriter(self._out, self._name, self._schema))
        return self

    def as_object(self, callback: Callable[[Visitors.OfObject], Any]) -> _AnyWriter:
        return self._record(Schemas.OfObject.Data, "an object", callback)

    def as_union(self, callback: Callable[[Visitors.OfUnion], Any]) -> _AnyWriter:
        return self._record(Schemas.OfUnion.Data, "a union", callback)

    def as_intersection(self, callback: Callable[[Visitors.OfIntersection], Any]) -> _AnyWriter:
        return self._record(Schemas.OfIntersection.Data, "an intersection", callback)

    def as_indexed(self, callback: Callable[[Visitors.OfIndexed], Any]) -> _AnyWriter:
        if not isinstance(self._schema, Schemas.OfIndexed.Data):
            raise TypeError(f"property {self._name!r} is not a list")
        kind = dict if _text_keyed(self._schema) else list
        items = self._out.get(self._name)
        if not isinstance(items, kind):
            items = self._out[self._name] = kind()
        writer = _ListWriter if self._schema.positional else _KeyedWriter
        callback(writer(items, self._name, self._schema, self._ref, self._symbol))
        return self

    def _record(self, kind: type, noun: str, callback: Callable[[Any], Any]) -> _AnyWriter:
        """Writes a value object, a union value or an intersection value, nested as a mapping."""
        if not isinstance(self._schema, kind):
            raise TypeError(f"property {self._name!r} is not {noun}")
        nested = self._out.get(self._name)
        if not isinstance(nested, dict):
            nested = self._out[self._name] = {}
        callback(_ObjectWriter(nested, self._schema, self._ref, self._symbol) if isinstance(self._schema, Schemas.OfObject.Data)
                 else _RecordWriter(nested, self._schema, self._ref, self._symbol))
        if isinstance(self._schema, Schemas.OfUnion.Data) and not nested:
            del self._out[self._name]  # a union value without a branch is no value
        return self


class _ListWriter:
    """`Visitors.OfIndexed` writing a plain list, the value of the property `name`; an item written with no value is left
    out."""

    def __init__(self, out: list[PlainData], name: str, schema: Schemas.OfIndexed.Data, ref: Ref, symbol: Symbol):
        self._out, self._name, self._schema, self._ref, self._symbol = out, name, schema, ref, symbol

    def items(self, callback: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        for index in range(len(self._out)):
            self.item(index, callback)
        return self

    def item(self, index: int, callback: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        held = {self._name: Errors.item(self._out, index)}
        callback(_AnyWriter(held, self._name, self._schema.item, self._ref, self._symbol))
        self._out[index:index + 1] = held.values()
        return self

    def append(self, callback: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        held: dict[str, PlainData] = {}
        callback(_AnyWriter(held, self._name, self._schema.item, self._ref, self._symbol))
        self._out.extend(held.values())
        return self

    def remove(self, index: int) -> _ListWriter:
        Errors.item(self._out, index)
        del self._out[index]
        return self

    def clear(self) -> _ListWriter:
        self._out.clear()
        return self

    def pairs(self, callback: Callable[[Visitors.OfItem], Any]) -> _ListWriter:
        for index in range(len(self._out)):
            callback(_ItemWriter(self, index, self._schema.minimum + index, _INT))
        return self

    def _position(self, key: Callable[[Visitors.OfAny], Any], appending: bool = False) -> int:
        """The position of the item at the key `key` writes; `appending` admits the next key."""
        written = _written_key(self, _INT, key)  # an int: the key is written as a native int
        position = written - self._schema.minimum  # type: ignore[operator]
        if not 0 <= position < len(self._out) + appending:
            raise LookupError(f"the list has no item {written}")
        return position

    def at(self, key: Callable[[Visitors.OfAny], Any], callback: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        return self.item(self._position(key), callback)

    def put(self, key: Callable[[Visitors.OfAny], Any], value: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        position = self._position(key, appending=True)
        return self.append(value) if position == len(self._out) else self.item(position, value)

    def discard(self, key: Callable[[Visitors.OfAny], Any]) -> _ListWriter:
        return self.remove(self._position(key))


_INT = Schemas.OfNative.Data(int)
"""The keys of a positional list."""


def _text_keyed(schema: Schemas.OfIndexed.Data) -> bool:
    """Whether a list is written as a mapping from its keys' text: a keyed list whose key is a native whose text never
    starts with `$` (a float, a bool, bytes), so that no key reads as one of the wire format's markers."""
    key = Schemas.structure(schema.key)
    return not schema.positional and isinstance(key, Schemas.OfNative.Data) and key.type in (float, bool, bytes)


def _written_key(writer: Any, schema: Any, key: Callable[[Visitors.OfAny], Any]) -> PlainData:
    """The plain form of the key that `key` writes, as a value of `schema`."""
    held: dict[str, PlainData] = {}
    key(_AnyWriter(held, writer._name, schema, writer._ref, _unlinked))
    if writer._name not in held:
        raise ValueError("a key needs a value")
    return held[writer._name]


class _ItemWriter:
    """`Visitors.OfItem` over one item of a plain list writer: its key, read from a copy, and its value."""

    def __init__(self, writer: Any, index: int, key: PlainData, schema: Any):
        self._writer, self._index, self._key, self._schema = writer, index, key, schema

    def key(self, callback: Callable[[Visitors.OfAny], Any]) -> _ItemWriter:
        writer = self._writer
        callback(_AnyWriter({writer._name: self._key}, writer._name, self._schema, writer._ref, _unlinked))
        return self

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> _ItemWriter:
        self._writer.item(self._index, callback)
        return self


class _KeyedWriter:
    """`Visitors.OfIndexed` writing a keyed list: a mapping from each key's text to its value when the key is a native,
    otherwise a list of `{"key": key, "value": value}` mappings. Keys are compared by their plain forms."""

    def __init__(self, out: dict[str, PlainData] | list[PlainData], name: str, schema: Schemas.OfIndexed.Data, ref: Ref,
                 symbol: Symbol):
        self._out, self._name, self._schema, self._ref, self._symbol = out, name, schema, ref, symbol
        key = Schemas.structure(schema.key)
        self._pairs: list[list[PlainData]] = (
            [[key.to_plain(key.from_key(text)), value] for text, value in out.items()] if isinstance(out, dict)
            else [[entry["key"], entry["value"]] for entry in out])  # type: ignore[index]

    def _flush(self) -> _KeyedWriter:
        if isinstance(self._out, dict):
            key = Schemas.structure(self._schema.key)
            self._out.clear()
            self._out.update((key.to_key(key.from_plain(k)), v) for k, v in self._pairs)
        else:
            self._out[:] = [{"key": k, "value": v} for k, v in self._pairs]
        return self

    def _find(self, key: PlainData) -> int | None:
        return next((i for i, (k, _) in enumerate(self._pairs) if repr(k) == repr(key)), None)

    def _position(self, key: Callable[[Visitors.OfAny], Any]) -> int:
        index = self._find(_written_key(self, self._schema.key, key))
        if index is None:
            raise LookupError("the list has no item with this key")
        return index

    def items(self, callback: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        for index in range(len(self._pairs)):
            self.item(index, callback)
        return self

    def item(self, index: int, callback: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        pair = Errors.item(self._pairs, index)
        held = {self._name: pair[1]}
        callback(_AnyWriter(held, self._name, self._schema.item, self._ref, self._symbol))
        self._pairs[index:index + 1] = [[pair[0], value] for value in held.values()]
        return self._flush()

    def append(self, callback: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        raise TypeError("a keyed list takes put, not append")

    def remove(self, index: int) -> _KeyedWriter:
        Errors.item(self._pairs, index)
        del self._pairs[index]
        return self._flush()

    def clear(self) -> _KeyedWriter:
        self._pairs.clear()
        return self._flush()

    def pairs(self, callback: Callable[[Visitors.OfItem], Any]) -> _KeyedWriter:
        for index in range(len(self._pairs)):
            callback(_ItemWriter(self, index, self._pairs[index][0], self._schema.key))
        return self

    def at(self, key: Callable[[Visitors.OfAny], Any], callback: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        return self.item(self._position(key), callback)

    def put(self, key: Callable[[Visitors.OfAny], Any], value: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        written = _written_key(self, self._schema.key, key)
        index = self._find(written)
        if index is not None:
            return self.item(index, value)
        held: dict[str, PlainData] = {}
        value(_AnyWriter(held, self._name, self._schema.item, self._ref, self._symbol))
        self._pairs.extend([written, v] for v in held.values())
        return self._flush()

    def discard(self, key: Callable[[Visitors.OfAny], Any]) -> _KeyedWriter:
        return self.remove(self._position(key))


class _PropertyWriter:
    """`Visitors.OfProperty` writing one key of a plain dict."""

    def __init__(self, out: dict[str, PlainData], name: str, schema: Schemas.OfAny.Data, ref: Ref, symbol: Symbol):
        self._out, self._name, self._schema, self._ref, self._symbol = out, name, schema, ref, symbol

    def name(self) -> str:
        return self._name

    def has(self) -> bool:
        return self._name in self._out

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> _PropertyWriter:
        callback(_AnyWriter(self._out, self._name, self._schema, self._ref, self._symbol))
        return self

    def clear(self) -> _PropertyWriter:
        self._out.pop(self._name, None)
        return self


def _property_schema(properties: dict[str, Any], name: str) -> Schemas.OfAny.Data:
    """The type of the property `name` (an `OfProperty`, or a union's or intersection's member)."""
    if name not in properties:
        raise KeyError(f"unknown property {name!r}")
    return properties[name].type


class _LinkWriter:
    """`Visitors.OfLink` writing a reference into a plain entry."""

    def __init__(self, entry: dict[str, PlainData], name: str, ref: Ref):
        self._entry, self._name, self._ref = entry, name, ref

    def name(self) -> str:
        return self._name

    def target(self, callback: Callable[[Visitors.Visitable], Any]) -> _LinkWriter:
        raise NotImplementedError("a plain writer cannot read link targets back")

    def set(self, target: Visitors.Visitable) -> _LinkWriter:
        self._entry[self._name] = self._ref(target)
        return self


class _EntryWriter:
    """`Visitors.OfEntry` writing one plain entry."""

    def __init__(self, entry: dict[str, PlainData], relation: Schemas.OfRelation.Data, me: str, ref: Ref,
                 symbol: Symbol = _unlinked):
        self._entry, self._relation, self._me, self._ref = entry, relation, me, ref
        # A one-link relation's entries are written once, so their value objects can be linked by their symbols.
        self._symbol = symbol if len(relation.links) == 1 else _unlinked

    def links(self, callback: Callable[[Visitors.OfLink], Any]) -> _EntryWriter:
        for name in self._relation.links:
            if name != self._me:
                callback(_LinkWriter(self._entry, name, self._ref))
        return self

    def link(self, name: str, callback: Callable[[Visitors.OfLink], Any]) -> _EntryWriter:
        if name == self._me or name not in self._relation.links:
            raise KeyError(f"{name!r} is not a link this entry can set")
        callback(_LinkWriter(self._entry, name, self._ref))
        return self

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> _EntryWriter:
        for name in self._relation.properties:
            if name in self._entry:
                callback(_PropertyWriter(self._entry, name, self._relation.properties[name].type, self._ref, self._symbol))
        return self

    def has(self, name: str) -> bool:
        return name in self._entry

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> _EntryWriter:
        schema = _property_schema(self._relation.properties, name)
        callback(_PropertyWriter(self._entry, name, schema, self._ref, self._symbol))
        return self

    def clear(self, name: str) -> _EntryWriter:
        self._entry.pop(name, None)
        return self

    def undeclared(self, callback: Callable[[dict[str, PlainData]], Any]) -> _EntryWriter:
        relation = self._relation
        _undeclared(self._entry, lambda name: name in relation.links or name in relation.properties, callback)
        return self


class _AdjacencyWriter:
    """`Visitors.OfAdjacency` writing a list of plain entries."""

    def __init__(self, entries: list[dict[str, PlainData]], name: str, schema: Schemas.OfAdjacency.Data, ref: Ref,
                 symbol: Symbol = _unlinked):
        self._entries, self._name, self._schema, self._ref, self._symbol = entries, name, schema, ref, symbol

    def name(self) -> str:
        return self._name

    def me(self) -> str:
        return self._schema.me

    def entries(self, callback: Callable[[Visitors.OfEntry], Any]) -> _AdjacencyWriter:
        for entry in self._entries:
            callback(_EntryWriter(entry, self._schema.relation, self._schema.me, self._ref, self._symbol))
        return self

    def add(self, callback: Callable[[Visitors.OfEntry], Any]) -> _AdjacencyWriter:
        entry: dict[str, PlainData] = {}
        callback(_EntryWriter(entry, self._schema.relation, self._schema.me, self._ref, self._symbol))
        self._entries.append(entry)
        return self

    def remove(self, entry: Visitors.OfEntry) -> _AdjacencyWriter:
        raise NotImplementedError("a plain writer does not remove entries")


class _RecordWriter:
    """`Visitors.OfUnion` and `Visitors.OfIntersection` writing a union or intersection value, whose properties are the
    branches or parts; the base of `_ObjectWriter`. Writing a union's branch clears any other."""

    def __init__(self, out: dict[str, PlainData], schema: Any, ref: Ref, symbol: Symbol):
        self._out, self._schema, self._ref, self._symbol = out, schema, ref, symbol

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> Any:
        for name, schema in ((n, p.type) for n, p in self._schema.properties.items()):
            if name in self._out:
                callback(_PropertyWriter(self._out, name, schema, self._ref, self._symbol))
        return self

    def has(self, name: str) -> bool:
        return name in self._out

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> Any:
        schema = _property_schema(self._schema.properties, name)
        if isinstance(self._schema, Schemas.OfUnion.Data):
            for other in [n for n in self._out if n != name and n in self._schema.properties]:
                del self._out[other]
        callback(_PropertyWriter(self._out, name, schema, self._ref, self._symbol))
        return self

    def clear(self, name: str) -> Any:
        self._out.pop(name, None)
        return self

    def _declared(self, name: str) -> bool:
        return name in self._schema.properties or name.startswith("$")

    def undeclared(self, callback: Callable[[dict[str, PlainData]], Any]) -> Any:
        _undeclared(self._out, self._declared, callback)
        return self


def _undeclared(out: dict[str, PlainData], declared: Callable[[str], bool],
                callback: Callable[[dict[str, PlainData]], Any]) -> None:
    """Writes the undeclared properties of `out` through `callback`, after its declared ones."""
    held = {name: value for name, value in out.items() if not declared(name)}
    callback(held)
    for name in [name for name in out if not declared(name)]:
        del out[name]
    out.update((name, copy.deepcopy(value)) for name, value in held.items())


class _ObjectWriter(_RecordWriter):
    """`Visitors.OfObject` writing one plain object, a reference object or a value object nested in its owner. A value
    object that something links to is written with its symbol, `$id`."""

    def __init__(self, out: dict[str, PlainData], schema: Schemas.OfObject.Data, ref: Ref, symbol: Symbol = _unlinked):
        super().__init__(out, schema, ref, symbol)

    def identify(self, value: Visitors.Visitable) -> _ObjectWriter:
        symbol = self._symbol(value)
        if symbol is not None:
            self._out[ID] = symbol
        return self

    def adjacencies(self, callback: Callable[[Visitors.OfAdjacency], Any]) -> _ObjectWriter:
        for name in self._schema.adjacencies:
            self.adjacency(name, callback)
        return self

    def _declared(self, name: str) -> bool:
        return super()._declared(name) or name in self._schema.adjacencies

    def adjacency(self, name: str, callback: Callable[[Visitors.OfAdjacency], Any]) -> _ObjectWriter:
        if name not in self._schema.adjacencies:
            raise KeyError(f"unknown adjacency {name!r}")
        entries = self._out.setdefault(name, [])
        assert isinstance(entries, list)
        callback(_AdjacencyWriter(entries, name, self._schema.adjacencies[name], self._ref, self._symbol))
        return self


# --- Snapshots ---


class _Snapshot:
    """Assigns symbols 1:1 to object identities, in first-reference order, and writes the included objects."""

    def __init__(self, store: Stores.Store) -> None:
        self._store = store
        self._symbols: dict[Hashable, str] = {}
        self._typed: set[str] = set()  # the reference objects some reference names the schema of

    def _symbol(self, value: Visitors.Visitable) -> str:
        return self._symbols.setdefault(value.identity(), f"s{len(self._symbols)}")

    def _ref(self, target: Visitors.Visitable) -> dict[str, PlainData]:
        """A reference to a linked object; one to a value object has no schema, which its owner's gives."""
        if target.owner() is not None:
            return {REF: self._symbol(target)}
        self._typed.add(self._symbol(target))
        return {REF: self._symbol(target), SCHEMA: target.schema_name()}

    def run(
        self, schema: Schemas.OfObject.Data, root: Visitors.Visitable, include: list[Visitors.Visitable]
    ) -> dict[str, PlainData]:
        if self._store.schema(root.schema_name()) is not schema:
            raise TypeError(f"value is a {root.schema_name()!r}, not an instance of the given schema")
        if not schema.ref:
            raise TypeError(f"a snapshot's root must be a reference object; {root.schema_name()!r} is a value object schema")
        for value in include:
            self._symbol(value)
        linked = Reachable.targets(include)

        def symbol(value: Visitors.Visitable) -> str | None:
            return self._symbol(value) if value.identity() in linked else None

        objects: dict[str, PlainData] = {}
        for value in include:
            out: dict[str, PlainData] = {}
            schema = self._store.schema(value.schema_name())
            value.accept(_ObjectWriter(out, schema, self._ref, symbol))
            _sort_entries(schema, out)
            objects[self._symbol(value)] = out
        for value in include:  # an object whose schema nothing else gives carries it: one linked only by value objects
            key = self._symbol(value)
            if value is not root and key not in self._typed:
                objects[key] = {SCHEMA: value.schema_name(), **objects[key]}  # type: ignore[dict-item]
        return {"root": self._symbol(root), "objects": objects}


_ORDERED = (bool, int, float, str)


def _sort_entries(schema: Any, plain: PlainData) -> None:
    """Sorts the entries of each adjacency written in `plain`, a value of `schema`, nested value objects' too (those
    its entries hold among them), by the key their relation declares from the adjacency's end
    (`Schemas.OfRelation.Data.key`): where every entry has each of its values, and each holds values of one ordered type (booleans false first, numbers by value, strings by code
    point). Otherwise, as where a key holds a link, entries keep the order they were written in."""
    schema = Schemas.structure(schema)
    if isinstance(schema, Schemas.OfIndexed.Data):
        if isinstance(plain, dict):  # keyed by text
            for item in plain.values():
                _sort_entries(schema.item, item)
        elif schema.positional:
            for item in plain:  # type: ignore[union-attr]
                _sort_entries(schema.item, item)
        else:
            for pair in plain:  # type: ignore[union-attr]  # {key, value}, as written
                _sort_entries(schema.key, pair["key"])  # type: ignore[index]
                _sort_entries(schema.item, pair["value"])  # type: ignore[index]
        return
    if not isinstance(schema, (Schemas.OfObject.Data, Schemas.OfUnion.Data, Schemas.OfIntersection.Data)):
        return
    for name, prop in schema.properties.items():
        if name in plain:
            _sort_entries(prop.type, plain[name])
    for name, adjacency in schema.adjacencies.items() if isinstance(schema, Schemas.OfObject.Data) else ():
        entries, names = plain.get(name), adjacency.relation.key(adjacency.me)
        if not isinstance(entries, list):
            continue
        for entry in entries:  # an entry's value objects, held by its properties
            for held, prop in adjacency.relation.properties.items():
                if held in entry:
                    _sort_entries(prop.type, entry[held])
        if names is None:
            continue
        keys = [tuple(entry.get(n) for n in names) for entry in entries]
        if all(len({type(key[i]) for key in keys}) == 1 and type(keys[0][i]) in _ORDERED for i in range(len(names))):
            entries.sort(key=lambda entry: tuple(entry[n] for n in names))


def _is_ref(value: PlainData) -> bool:
    """A reference: `{'$ref': symbol, '$schema': name}` to a reference object, or `{'$ref': symbol}` to a value object."""
    return (isinstance(value, dict) and set(value) in ({REF, SCHEMA}, {REF})
            and all(isinstance(v, str) for v in value.values()))


class _Link(NamedTuple):
    """A decoded link: the symbol of the target object."""

    symbol: str


class _Record(NamedTuple):
    """A decoded value object (an object's, a union value or an intersection value); `accept` writes its properties into
    a builder, and those no schema declares. Its entries are added once every object is built."""

    schema: Any
    values: dict[str, Any]
    undeclared: dict[str, PlainData] = {}
    rows: dict[str, list[dict[str, Any]]] = {}  # entries decoded where no snapshot holds the value

    def accept(self, visitor: Visitors.OfObject) -> None:
        for name, value in self.values.items():
            _set(visitor, name, value)
        for name, rows in self.rows.items():
            for row in rows:
                visitor.adjacency(name, lambda a, r=row: a.add(lambda x: _fill(x, r, _unresolved)))
        if self.undeclared:
            visitor.undeclared(lambda held: held.update(self.undeclared))


def _unresolved(symbol: str) -> Any:
    raise DecodeError(f"unresolved reference {symbol!r}: no snapshot holds the value")


Rows = dict[str, list[dict[str, Any]]]
"""Per adjacency, its decoded entries: each maps links to `_Link`s and properties to decoded values."""


Step = str | int | tuple[str, int, str]
Steps = tuple[tuple[Step, type], ...]
"""The way from a reference object to a value object in it: each step a property name, an index in a list, or an entry
of a one-link relation's adjacency (its name, its position and the property holding the value), and the kind of the
value found there."""


class _Found(NamedTuple):
    """Where decoding found a value object: its reference object's symbol, and the steps from it."""

    owner: str
    steps: Steps


class _Context:
    """What decoding a reference object's values collects: the symbols of the value objects in it, and their entries."""

    def __init__(self, owner: str, ids: dict[str, _Found], entries: list[tuple[_Found, Rows, Any]]):
        self.owner, self.ids, self.entries = owner, ids, entries


def _decode(schema: Schemas.OfAny.Data, plain: PlainData, where: tuple, context: _Context | None = None,
            steps: Steps = (), closed: bool = False) -> Any:
    """The value `plain` holds under `schema`, located at the path `where`: a native, a `_Record`, or a list of the
    items' values. `closed` refuses properties no schema declares, which are kept otherwise."""
    schema = Schemas.structure(schema)
    if isinstance(schema, Schemas.OfNative.Data):
        try:
            return schema.from_plain(plain)
        except DecodeError as error:
            raise error.at(path(*where)) from None
    if isinstance(schema, Schemas.OfIndexed.Data) and schema.positional:
        if not isinstance(plain, list):
            raise DecodeError(f"a list must be an array, got {type(plain).__name__}", path=path(*where))
        return [_decode(schema.item, item, (*where, i), context, (*steps, (i, _kind(schema.item))), closed)
                for i, item in enumerate(plain)]
    if isinstance(schema, Schemas.OfIndexed.Data):
        return _decode_keyed(schema, plain, where, context, steps, closed)
    noun, owner, member = _RECORDS[type(schema)]
    if not isinstance(plain, dict):
        raise DecodeError(f"{noun} must be a mapping, got {type(plain).__name__}", path=path(*where))
    adjacencies = schema.adjacencies if isinstance(schema, Schemas.OfObject.Data) else {}
    values: dict[str, Any] = {}
    undeclared: dict[str, PlainData] = {}
    rows: Rows = {}
    held: Rows = {}  # entries where no snapshot holds the value, so none of their links resolves
    for key, item in plain.items():
        if key == ID and isinstance(schema, Schemas.OfObject.Data) and context is not None:
            _identify(item, context, steps, (*where, key))
        elif key in adjacencies and context is not None:
            rows[key] = _decode_rows(adjacencies[key], item, where, key, closed, context, steps)
        elif key in adjacencies:
            held[key] = _decode_rows(adjacencies[key], item, where, key, closed)
        elif key in schema.properties:
            values[key] = _decode(schema.properties[key].type, item, (*where, key), context,
                                  (*steps, (key, _kind(schema.properties[key].type))), closed)
        else:
            undeclared[key] = _undeclared_value(key, item, closed, f"{owner} has no {member} {key!r}", where)
    if isinstance(schema, Schemas.OfUnion.Data) and (len(values) > 1 or not values and not undeclared):
        raise DecodeError(f"a union value holds exactly one branch, got {len(values)}", path=path(*where))
    if rows:
        context.entries.append((_Found(context.owner, steps), rows, schema))  # type: ignore[union-attr]
    return _Record(schema, values, undeclared, held)


def _undeclared_value(key: str, item: PlainData, closed: bool, refused: str, where: tuple) -> PlainData:
    """The plain value of a property no schema declares, kept unless `closed`. A key starting with `$` is refused as
    the wire format's own, and so is a reference held in the value."""
    if closed or key.startswith("$"):
        raise DecodeError(refused, path=path(*where, key))
    _references(item, (*where, key), lambda ref, at: _refuse_reference(at))
    return item


def _refuse_reference(where: tuple) -> None:
    raise DecodeError("an undeclared property cannot hold a reference", path=path(*where))


def _kind(schema: Schemas.OfAny.Data) -> type:
    """The kind of a type's values: its structure's (see `Schemas.structure`)."""
    return type(Schemas.structure(schema))


class _Keyed(NamedTuple):
    """A decoded keyed list: its keys and values, in order."""

    pairs: list[tuple[Any, Any]]


def _decode_keyed(schema: Schemas.OfIndexed.Data, plain: PlainData, where: tuple, context: _Context | None,
                  steps: Steps, closed: bool) -> _Keyed:
    """A keyed list: a mapping from its keys' text when its key is a native, else an array of `{key, value}` items, whose
    keys are decoded without a context (a key holds no symbols) and appear once."""
    item = schema.item
    if _text_keyed(schema):
        if not isinstance(plain, dict):
            raise DecodeError(f"a keyed list must be a mapping, got {type(plain).__name__}", path=path(*where))
        pairs = []
        for i, (text, value) in enumerate(plain.items()):
            try:
                key = Schemas.structure(schema.key).from_key(text)
            except DecodeError as error:
                raise error.at(path(*where, text)) from None
            pairs.append((key, _decode(item, value, (*where, text), context, (*steps, (i, _kind(item))), closed)))
        return _Keyed(pairs)
    if not isinstance(plain, list):
        raise DecodeError(f"a keyed list must be an array, got {type(plain).__name__}", path=path(*where))
    pairs, seen = [], {}
    for i, entry in enumerate(plain):
        if not (isinstance(entry, dict) and set(entry) == {"key", "value"}):
            raise DecodeError("an item of a keyed list is {'key': key, 'value': value}", path=path(*where, i))
        key = _decode(schema.key, entry["key"], (*where, i, "key"), closed=closed)
        first = seen.setdefault(_decoded_key(key), i)
        if first != i:
            raise DecodeError(f"the same key as item {first}", path=path(*where, i, "key"))
        pairs.append((key, _decode(item, entry["value"], (*where, i, "value"), context, (*steps, (i, _kind(item))),
                                   closed)))
    return _Keyed(pairs)


def _decoded_key(value: Any) -> Hashable:
    """Equality key of a decoded value, per EQUALITY.md."""
    if isinstance(value, _Keyed):
        return ("map", frozenset((_decoded_key(k), _decoded_key(v)) for k, v in value.pairs))
    if isinstance(value, _Record):
        rows = tuple((name, tuple(tuple(sorted((key, _decoded_key(v)) for key, v in row.items() if key != UNDECLARED))
                                  for row in listed)) for name, listed in sorted(value.rows.items()))
        return ("record", tuple((name, _decoded_key(v)) for name, v in sorted(value.values.items())), rows,
                Visitors.wire_key(value.undeclared))
    if isinstance(value, list):
        return ("list", tuple(_decoded_key(v) for v in value))
    return Visitors.wire_key(value)


def _identify(symbol: PlainData, context: _Context, steps: Steps, where: tuple) -> None:
    if not isinstance(symbol, str):
        raise DecodeError(f"a symbol must be a string, got {type(symbol).__name__}", path=path(*where))
    if symbol in context.ids:
        raise DecodeError(f"{symbol!r} is the symbol of two objects", path=path(*where))
    context.ids[symbol] = _Found(context.owner, steps)


# For messages, per record kind: a value of it, its schema, and what its properties are.
_RECORDS = {
    Schemas.OfObject.Data: ("a value object", "the value object", "property"),
    Schemas.OfUnion.Data: ("a union value", "the union", "branch"),
    Schemas.OfIntersection.Data: ("an intersection value", "the intersection", "part"),
}


def _decode_entry_property(schema: Schemas.OfAny.Data, plain: PlainData, where: tuple, closed: bool) -> Any:
    """An entry property's value: a native or a value object, which has no symbol or adjacencies of its own."""
    return _decode(schema, plain, where, closed=closed)


UNDECLARED = "$undeclared"
"""The key under which a decoded entry holds the properties its relation does not declare."""


def _decode_rows(adjacency: Schemas.OfAdjacency.Data, value: PlainData, where: tuple, key: str, closed: bool,
                 context: _Context | None = None, steps: Steps = ()) -> list[dict[str, Any]]:
    """The entries of one adjacency, at `where` + `key`. The value objects a one-link relation's entries hold, which
    are written only with their one owner, may have symbols and entries of their own: `context` collects them, at
    `steps` from the owner through the entry."""
    if not isinstance(value, list):
        raise DecodeError("an adjacency must be a list of entries", path=path(*where, key))
    relation = adjacency.relation
    rows = []
    for i, entry in enumerate(value):
        if not isinstance(entry, dict):
            raise DecodeError(f"an entry must be a mapping, got {type(entry).__name__}", path=path(*where, key, i))
        row: dict[str, Any] = {}
        for name, item in entry.items():
            at = path(*where, key, i, name)
            if name == adjacency.me:
                raise DecodeError(f"{name!r} is this object's own link, which is implied", path=at)
            if name in relation.links:
                if not _is_ref(item):
                    raise DecodeError("a link must be a reference", path=at)
                row[name] = _Link(item[REF])
            elif name in relation.properties and len(relation.links) == 1 and context is not None:
                held = relation.properties[name].type
                row[name] = _decode(held, item, (*where, key, i, name), context, (*steps, ((key, i, name), _kind(held))),
                                    closed)
            elif name in relation.properties:
                row[name] = _decode_entry_property(relation.properties[name].type, item, (*where, key, i, name), closed)
            else:
                row.setdefault(UNDECLARED, {})[name] = _undeclared_value(
                    name, item, closed, f"the relation has no link or property {name!r}", (*where, key, i))
        missing = [n for n in relation.links if n != adjacency.me and n not in entry]
        if missing:
            raise DecodeError(f"links {missing} are not set", path=path(*where, key, i))
        rows.append(row)
    return rows


def _references(value: PlainData, where: tuple, found: Callable[[dict[str, Any], tuple], None]) -> None:
    """Finds the references among the values of an object, at any depth: in its entries, and in the value objects and
    lists nested in it. A mapping with a `$ref` key is a reference; nothing else is."""
    if isinstance(value, dict) and REF in value:
        if not _is_ref(value):
            raise DecodeError("a reference is {'$ref': symbol, '$schema': name}, or {'$ref': symbol} to a value object",
                              path=path(*where))
        found(value, where)
    elif isinstance(value, (dict, list)):
        for key, item in value.items() if isinstance(value, dict) else enumerate(value):
            _references(item, (*where, key), found)


# Per reference object symbol: its decoded property values, its entries, and its undeclared properties.
_Decoded = dict[str, tuple[dict[str, Any], Rows, dict[str, PlainData]]]


def _check(store: Stores.Store, schema: Schemas.OfObject.Data, plain: PlainData, closed: bool
           ) -> tuple[str, dict[str, str], _Decoded, dict[str, _Found], list[tuple[_Found, Rows, Any]]]:
    """Checks a snapshot against the schemas and decodes its values before anything is built. Returns the root symbol,
    each reference object's schema name, the decoded reference objects, where each value object with a symbol is, and
    the entries of value objects. Problems in the snapshot raise `DecodeError`."""
    if not isinstance(schema, Schemas.OfObject.Data):
        raise TypeError(f"the root schema must be an object schema, got {type(schema).__name__}")
    if not schema.ref:
        raise TypeError("the root schema must be a reference object schema")
    if not isinstance(plain, dict) or set(plain) != {"root", "objects"} or not isinstance(plain["objects"], dict):
        raise DecodeError("expected an object snapshot: {'root': symbol, 'objects': {symbol: object}}", path="$")
    root, objects = plain["root"], plain["objects"]
    if not isinstance(root, str) or root not in objects:
        raise DecodeError(f"root {root!r} is not in the snapshot's objects", path="$.root")
    for symbol, obj in objects.items():
        if not isinstance(obj, dict):
            raise DecodeError(f"an object must be a mapping, got {type(obj).__name__}", path=path("objects", symbol))

    # Pass 1: infer each reference object's schema from the references to it.
    names: dict[str, str] = {root: store.name_of(schema)}
    values: list[tuple[str, tuple]] = []  # references to value objects, checked once their symbols are known

    def found(ref: dict[str, Any], where: tuple) -> None:
        target = ref[REF]
        if SCHEMA not in ref:
            values.append((target, where))
            return
        if target not in objects:
            raise DecodeError(f"unresolved reference {target!r}: the snapshot does not contain it", path=path(*where))
        if names.setdefault(target, ref[SCHEMA]) != ref[SCHEMA]:
            raise DecodeError(f"{target!r} is referenced as both {names[target]!r} and {ref[SCHEMA]!r}",
                              path=path(*where))

    for symbol, obj in objects.items():
        own = obj.get(SCHEMA)
        if own is not None:  # an object carries its schema when nothing else gives it
            if not isinstance(own, str):
                raise DecodeError(f"a schema name must be a string, got {type(own).__name__}",
                                  path=path("objects", symbol, SCHEMA))
            found({REF: symbol, SCHEMA: own}, ("objects", symbol, SCHEMA))
        for key, value in obj.items():
            if key != SCHEMA:
                _references(value, ("objects", symbol, key), found)
    # Pass 2: check every key against the schemas and decode the values.
    decoded: _Decoded = {}
    ids: dict[str, _Found] = {symbol: _Found(symbol, ()) for symbol in objects}
    entries: list[tuple[_Found, Rows, Any]] = []
    for symbol, obj in objects.items():
        if symbol not in names:
            continue
        try:
            object_schema = store.schema(names[symbol])
        except (AttributeError, LookupError, TypeError):
            raise DecodeError(f"no object schema registered as {names[symbol]!r}", path=path("objects", symbol)) from None
        if not object_schema.ref:
            raise DecodeError(f"{names[symbol]!r} is not a reference object schema", path=path("objects", symbol))
        context = _Context(symbol, ids, entries)
        properties: dict[str, Any] = {}
        adjacencies: Rows = {}
        undeclared: dict[str, PlainData] = {}
        for key, value in obj.items():
            where = ("objects", symbol)
            if key == SCHEMA:
                continue
            if key in object_schema.adjacencies:
                adjacencies[key] = _decode_rows(object_schema.adjacencies[key], value, where, key, closed, context)
            elif key in object_schema.properties:
                properties[key] = _decode(object_schema.properties[key].type, value, (*where, key), context,
                                          ((key, _kind(object_schema.properties[key].type)),), closed)
            else:
                undeclared[key] = _undeclared_value(
                    key, value, closed, f"{names[symbol]!r} has no property or adjacency {key!r}", where)
        decoded[symbol] = (properties, adjacencies, undeclared)
    unreached = sorted(set(objects) - set(names))
    if unreached:
        raise DecodeError("nothing references this object, so its schema is unknown", path=path("objects", unreached[0]))
    for target, where in values:
        if target not in ids or not ids[target].steps:
            raise DecodeError(f"unresolved reference {target!r}: no value object in the snapshot has this symbol",
                              path=path(*where))
    return root, names, decoded, {s: f for s, f in ids.items() if f.steps}, entries


def _restore(store: Stores.Store, schema: Schemas.OfObject.Data, plain: PlainData, closed: bool) -> Any:
    """Rebuilds objects from an object snapshot in `store`. Every reference must resolve within the snapshot:
    reference objects are built first, with the value objects they hold, then the entries are added."""
    root, names, decoded, ids, entries = _check(store, schema, plain, closed)

    seen: dict[Hashable, int] = {}

    def kept(schema: Any, owner: Hashable, key: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The entries of an adjacency not already added through another: entries written under each object they
        link are one, by value where the relation has a `unique` clause, and, in an open relation, the k-th equal
        entry in one list is the k-th in another."""
        adjacency = schema.adjacencies[key]
        relation, counts, kept_rows = adjacency.relation, {}, []
        for row in rows:
            row_key = _row_key(relation, adjacency.me, owner, row)
            occurrence = counts[row_key] = counts.get(row_key, -1) + 1
            index = occurrence if relation.open else 0
            if index >= seen.get(row_key, 0):
                seen[row_key] = index + 1
                kept_rows.append(row)
        return kept_rows

    created: dict[str, Any] = {}
    for symbol, (properties, adjacencies, undeclared) in decoded.items():
        object_schema = store.schema(names[symbol])
        global_name = object_schema.singleton  # a singleton is the store's own instance, updated
        builder = store.builder(names[symbol], None if global_name is None else store.singleton(global_name))
        for key, value in properties.items():
            _set(builder, key, value)
        if undeclared:
            builder.undeclared(lambda held, undeclared=undeclared: held.update(undeclared))
        for key, rows in adjacencies.items():  # a one-link relation's entries are its owner's, as its properties are
            if len(object_schema.adjacencies[key].relation.links) == 1:
                for row in kept(object_schema, symbol, key, rows):
                    builder.adjacency(key, lambda a, r=row: a.add(lambda x: _fill(x, r, lambda symbol: None)))
        created[symbol] = builder.create() if global_name is None else builder.update()

    def resolve(symbol: str) -> Any:
        """The object a symbol names: a reference object, or the value object found at its steps."""
        if symbol in created:
            return created[symbol]
        found = ids[symbol]
        target = created[found.owner]
        for key, _ in found.steps:  # a step into a keyed list is by position, as into any list
            if isinstance(key, tuple):  # an entry's value
                adjacency, position, name = key
                target = getattr(store.member(target, adjacency)[position], name)
            elif isinstance(key, int):
                target = list(target.values())[key] if isinstance(target, Mapping) else target[key]
            else:
                target = store.member(target, key)
        return target

    symbols = {(found.owner, found.steps): symbol for symbol, found in ids.items()}

    nested: dict[str, list[tuple[_Found, Rows, Any]]] = {}
    for found, rows, value_schema in entries:
        nested.setdefault(found.owner, []).append((found, rows, value_schema))
    for symbol, (_, adjacencies, _) in decoded.items():
        object_schema = store.schema(names[symbol])
        builder = store.builder(names[symbol], created[symbol])
        for key, rows in adjacencies.items():
            if len(object_schema.adjacencies[key].relation.links) > 1:
                for row in kept(object_schema, symbol, key, rows):
                    builder.adjacency(key, lambda a, r=row: a.add(lambda x: _fill(x, r, resolve)))
        # outer value objects first: decoding found the inner ones first, and an inner one may be held by an outer one's entry
        for found, rows, value_schema in sorted(nested.get(symbol, []), key=lambda held: len(held[0].steps)):
            owner = symbols.get((found.owner, found.steps), found)
            rows = {key: kept(value_schema, owner, key, listed) for key, listed in rows.items()}
            if any(rows.values()):  # an edit with nothing to add would drop what another just added
                _within(builder, found.steps, lambda v, rows=rows: _add_rows(v, rows, resolve))
        builder.update()
    return created[root]


def _row_key(relation: Any, me: str, owner: Hashable, row: dict[str, Any]) -> Hashable:
    """An entry's value, read from one end: its links' symbols, the owner's included, and its properties' values."""
    links = {me: owner, **{name: value.symbol for name, value in row.items() if isinstance(value, _Link)}}
    values = sorted((name, _decoded_key(value)) for name, value in row.items()
                    if not isinstance(value, _Link) and name != UNDECLARED)
    return (id(relation), tuple(sorted(links.items(), key=lambda item: item[0])), tuple(values),
            Visitors.wire_key(row.get(UNDECLARED, {})))


def _add_rows(visitor: Visitors.OfObject, rows: Rows, resolve: Callable[[str], Any]) -> None:
    for key, entries in rows.items():
        for row in entries:
            visitor.adjacency(key, lambda a, r=row: a.add(lambda x: _fill(x, r, resolve)))


def _within(visitor: Any, steps: Steps, then: Callable[[Any], None]) -> None:
    """Calls `then` with the builder of the value object at `steps` from `visitor`, editing each value on the way."""
    if not steps:
        then(visitor)
        return
    (key, kind), rest = steps[0], steps[1:]
    select = {Schemas.OfObject.Data: "as_object", Schemas.OfUnion.Data: "as_union",
              Schemas.OfIntersection.Data: "as_intersection", Schemas.OfIndexed.Data: "as_indexed"}[kind]

    def into(a: Visitors.OfAny) -> None:
        getattr(a, select)(lambda v: _within(v, rest, then))

    if isinstance(key, tuple):  # an entry's value: the entry at its position, then its property
        adjacency, position, name = key
        found: list[Any] = []
        visitor.adjacency(adjacency, lambda a: a.entries(found.append))
        found[position].property(name, lambda p: p.value(into))
    elif isinstance(key, int):
        visitor.item(key, into)
    else:
        visitor.property(key, lambda p: p.value(into))


def _set(visitor: Any, name: str, value: Any) -> None:
    visitor.property(name, lambda p: p.value(lambda a: _write(a, value)))


def _write(visitor: Visitors.OfAny, value: Any) -> None:
    """Writes a decoded value: a native, a value object, union value or intersection value, or a list."""
    if isinstance(value, list):
        visitor.as_indexed(lambda items: _write_items(items, value))
    elif isinstance(value, _Keyed):
        visitor.as_indexed(lambda items: _write_pairs(items, value.pairs))
    elif isinstance(value, _Record):
        if isinstance(value.schema, Schemas.OfUnion.Data):
            visitor.as_union(lambda u: value.accept(u))
        elif isinstance(value.schema, Schemas.OfIntersection.Data):
            visitor.as_intersection(lambda i: value.accept(i))
        else:
            visitor.as_object(lambda o: value.accept(o))
    else:
        visitor.as_native(lambda n: n.set(value))


def _write_items(visitor: Visitors.OfIndexed, items: list[Any]) -> None:
    for item in items:
        visitor.append(lambda a, item=item: _write(a, item))


def _write_pairs(visitor: Visitors.OfIndexed, pairs: list[tuple[Any, Any]]) -> None:
    for key, value in pairs:
        visitor.put(lambda a, key=key: _write(a, key), lambda a, value=value: _write(a, value))


def _fill(visitor: Visitors.OfEntry, row: dict[str, Any], resolve: Callable[[str], Any]) -> None:
    for key, value in row.items():  # links map to target symbols; properties to decoded values
        if key == UNDECLARED:
            visitor.undeclared(lambda held, value=value: held.update(value))
        elif isinstance(value, _Link):
            visitor.link(key, lambda k, target=resolve(value.symbol): k.set(target))
        else:
            _set(visitor, key, value)


# --- Entry points ---


class ToPlain:
    """Serializes values to plain data, naming the schemas of objects in `store`: `ToPlain(store)(schema, value)`
    dispatches on the schema's kind."""

    def __init__(self, store: Stores.Store):
        self._store = store

    def __call__(self, schema: Schemas.OfAny.Data, value: Any) -> PlainData:
        if isinstance(schema, Schemas.OfNative.Data):
            return self.OfNative(schema, value)
        if isinstance(schema, Schemas.OfObject.Data):
            return self.OfObject(schema, value)
        raise NotImplementedError(f"{type(schema).__name__} is not supported by Plain yet")

    @staticmethod
    def OfNative(schema: Schemas.OfNative.Data, value: Native) -> PlainData:
        return schema.to_plain(value)

    def OfObject(self, schema: Schemas.OfObject.Data, value: Visitors.Visitable) -> PlainData:
        """Snapshot of `value` alone; its references to other objects are left unresolved."""
        return _Snapshot(self._store).run(schema, value, [value])

    def Reachable(self, schema: Schemas.OfObject.Data, value: Visitors.Visitable) -> PlainData:
        """Snapshot of `value` and every object reachable from it through adjacencies (see `Reachable`)."""
        return _Snapshot(self._store).run(schema, value, Reachable.of(value))


class FromPlain:
    """Deserializes plain data, building objects in `store`: `FromPlain(store)(schema, plain)` dispatches on the
    schema's kind."""

    def __init__(self, store: Stores.Store):
        self._store = store

    def __call__(self, schema: Schemas.OfAny.Data, plain: PlainData, *, closed: bool = False) -> Any:
        if isinstance(schema, Schemas.OfNative.Data):
            return self.OfNative(schema, plain)
        if isinstance(schema, Schemas.OfObject.Data):
            return self.OfObject(schema, plain, closed=closed)
        raise NotImplementedError(f"{type(schema).__name__} is not supported by Plain yet")

    @staticmethod
    def OfNative(schema: Schemas.OfNative.Data, plain: PlainData) -> Native:
        try:
            return schema.from_plain(plain)
        except DecodeError as error:
            raise error.at("$") from None

    def OfObject(self, schema: Schemas.OfObject.Data, plain: PlainData, *, closed: bool = False) -> Any:
        """Rebuilds the object snapshot `plain`; `closed` refuses properties no schema declares."""
        return _restore(self._store, schema, plain, closed)

    def Reachable(self, schema: Schemas.OfObject.Data, plain: PlainData, *, closed: bool = False) -> Any:
        return _restore(self._store, schema, plain, closed)


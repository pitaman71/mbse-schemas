"""Plain: conversion between values and plain data (dicts, lists, strings, numbers, booleans, null).

`ToPlain(store)(schema, value)` and `FromPlain(store)(schema, plain)` dispatch on the schema's kind;
`ToPlain(store).OfObject(...)` etc. are the per-kind forms. The store (see `Visitors.OfStore`) names the schemas of the objects
written, and builds the objects read. JSON and YAML are thin text encodings of plain data.

A reference object is written as a document (`ToPlain(store).OfObject`, `.Reachable`): one transaction, whose upsert's
symbols are the objects the document holds, numbered in the order it meets them, the root `"0"`; what it does not hold
is referred to by its path. Reading one executes it, within the open transaction, and gives its root. A
store is written as its snapshot (`ToPlain(store).Snapshot()`): two transactions, its schemas, then its data, which
`FromPlain(store).Snapshot` executes in order. A transaction's expression is written nested
(`ToPlain(store).Transaction`). See [CAP-129: journals replayed by execution](mbse:mbse-basis/docs/capabilities/CAP-129.md), [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md) and [CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md).

The serializers read values through the visitor protocol (`Readers.OfObject`), and decoding writes them through a
store's builders (`Visitors.OfObject`).

A standalone value, of a value object, union, intersection, container or `OfAny` schema, is written by
`ToPlain(store)(schema, value)` as a property holding it writes it, and read back by `FromPlain(store)(schema, plain)`
through the store's builder of its schema, which the store registers (`.Value` is the per-kind form).

A value object (a property whose schema is an `OfObject`) is written nested, as a mapping of its properties. Union
and intersection values are written the same way, with the union's branches or the intersection's parts as the
properties: a union value `{"phone": {"number": "+44"}}` holds exactly one branch, and an intersection value
`{"stamp": {...}, "audit": {...}}` each of its parts.

A parameter reference (`References.OfParameter`) held in the place of a value of a schema that does not admit one as
such is written marked with its schema, `{"$schema": "References.OfParameter", "name": n}`, and read back the same,
wherever it stands: a property, a container's element, a union's branch or an intersection's part
([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided)). In the place of an object a link links, a link set refers to it so, beside a symbol or a
path: `{"reference": {"$schema": "References.OfParameter", "name": n}}`.

A schema object's reference (`References.OfSchema`) is written and read as the `References.OfObject` it refines, and
its path is a schema object's, from the root module, `"."`: writing one whose path is not refuses it, a `ValueError`,
and reading one refuses it, a `DecodeError` ([CAP-320: schema and value references](mbse:mbse-basis/docs/capabilities/README.md#CAP-320)).
"""

from __future__ import annotations

import contextlib
import itertools
import json
import math
from collections.abc import Callable, Hashable, Iterator
from typing import Any, NamedTuple, Protocol

from . import Proxies, Reachable, Readers, Schemas, Visitors
from .Errors import DecodeError, path
from .Visitors import Scalar

__all__ = ["PlainData", "ToPlain", "FromPlain"]

PlainData = None | bool | int | float | str | list["PlainData"] | dict[str, "PlainData"]

SCHEMA = "$schema"
REFERENCE = "References.OfObject"
SCHEMA_REFERENCE = "References.OfSchema"
ROOT = "."
"""The singleton a schema object's path starts from, the root module: the path that a schema object's reference, a
`References.OfSchema`, holds starts from it, and its writing and reading refuse any other ([CAP-320: schema and value
references](mbse:mbse-basis/docs/capabilities/README.md#CAP-320))."""
ID = "$id"
PAYLOAD = "Mutations.Payload"

_AT: Any = None
"""What the value being written or read is within, where a schema around it says what a payload in it is
(`Changes._within`): a value of `Mutations.Payload`, a value of any schema, is then written bare by the schema it is
interpreted by, the property's whose value it is, as a recorded spec writes it, and read back by that schema; None
elsewhere, where a payload is written tagged with its schema, as any value of an unrestricted `OfAny` is."""


@contextlib.contextmanager
def _within(at: Any) -> Iterator[None]:
    """Writes or reads what is within `at` (`_AT`)."""
    global _AT
    outer, _AT = _AT, at
    try:
        yield
    finally:
        _AT = outer


def _member_at(store: Any, schema: Any, member: Any, siblings: dict[str, PlainData]) -> Any:
    """What a member of a value of `schema` is within (`_AT`), given those written or read before it."""
    from . import Changes

    return Changes._within(store, schema, _AT, member, siblings)


def _element_at(index: Any) -> Any:
    """What an element of the container being written or read, at `index`, is within (`_AT`)."""
    return None if _AT is None else _AT.element(index)


def _payload() -> Any:
    """The schema a payload being written or read here is interpreted by (`_AT`); None where none says."""
    return None if _AT is None else _AT.payload


# --- A pattern's spec, read and written within its symbols' schemas (`_AT`) ---


class _InSpec:
    """What a part of a pattern's spec is within ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)): a reader and a writer track, as
    context, the schema of the object each clause is of, and so the schema of the property each payload is given to
    ([PRI-025: never guess the schema](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-025), [PRI-026: serialization through the visitor protocol](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-026)). Where it says nothing, a payload is tagged with its schema."""

    payload: Any = None

    def element(self, index: Any) -> Any:
        return self


class _Spec(_InSpec):
    """A pattern's spec: its items, each by symbol, each symbol's clauses of the object it binds, of `schemas`' schema
    by symbol; none where the symbol's schema is not known."""

    def __init__(self, store: Any, schemas: dict[str, Any]) -> None:
        self.store, self.schemas = store, schemas

    def element(self, index: Any) -> Any:
        return _Item(self.store, self.schemas)


class _Item(_Spec):
    def element(self, index: Any) -> Any:
        schema = self.schemas.get(index)
        return None if schema is None else _Clauses(self.store, schema)


class _Clauses(_InSpec):
    """The clauses of an object of `schema`, `Mutations.OfObject`s: a property's verbs within its schema, an
    adjacency's within its relation's entries."""

    def __init__(self, store: Any, schema: Any) -> None:
        self.store, self.schema = store, schema

    def member(self, schema: str, member: str, siblings: dict[str, PlainData]) -> Any:
        if schema == "Mutations.OfObject":
            return self
        if schema == "Mutations.OfObject.AsProperty" and member == "mutations":
            return _Verbs(self.schema.properties[siblings["name"]].schema)
        if schema == "Mutations.OfObject.AsAdjacency" and member == "mutations":
            return _Entries(self.store, self.schema.adjacencies[siblings["name"]].relation)
        return None


class _Verbs(_InSpec):
    """A property's verbs: the value a `set` gives, a payload of the property's schema."""

    def __init__(self, schema: Any) -> None:
        self.schema = schema

    def member(self, schema: str, member: str, siblings: dict[str, PlainData]) -> Any:
        if schema == "Mutations.OfProperty":
            return self
        if schema == "Mutations.OfProperty.Set" and member == "value":
            return _Payload(self.schema)
        return None


class _Payload(_InSpec):
    def __init__(self, schema: Any) -> None:
        self.payload = Proxies._deref(schema)


_ENTRY_PARTS = {"Mutations.OfAdjacency", "Mutations.OfAdjacency.Insert", "Mutations.OfAdjacency.Remove",
                "Mutations.OfEntry", "Mutations.OfEntry.Member"}


class _Entries(_InSpec):
    """An adjacency's verbs, within its relation's entries: an entry's properties' verbs within their schemas, and the
    objects its links define within theirs."""

    def __init__(self, store: Any, relation: Any) -> None:
        self.store, self.relation = store, relation

    def member(self, schema: str, member: str, siblings: dict[str, PlainData]) -> Any:
        if schema in _ENTRY_PARTS:
            return self
        if schema == "Mutations.OfEntry.AsProperty" and member == "mutations":
            return _Verbs(self.relation.entry.properties[siblings["name"]].schema)
        if schema == "Mutations.OfEntry.AsLink" and member == "mutations":
            return _Defined(self.store)
        return None


class _Defined(_InSpec):
    """A link's verbs: the object a `set` defines where it links it, within its schema, which its `schema` names."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def member(self, schema: str, member: str, siblings: dict[str, PlainData]) -> Any:
        if schema in ("Mutations.OfLink", "Mutations.OfLink.Set"):
            return self
        if schema == "Mutations.OfObject.Def" and member == "mutations":
            return _Clauses(self.store, self.store.registered(siblings["schema"]))
        return None


# --- A spec's clauses, written through the `Mutations` builders ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)) ---
# Each writer is given the visitor of the element it writes, a value of the union or the object it is of, and writes it
# through its builder: a clause, a `Mutations.OfObject`; an entry, a `Mutations.OfEntry`; a link set, a
# `Mutations.OfLink.Set`.

Writer = Callable[[Any], Any]


def _fill(writers: list[Writer]) -> Writer:
    """Writes, through a container's visitor, each writer's element after those it holds."""
    def fill(container: Any) -> Any:
        for writer in writers:
            writer(container.at(len(container)))
        return container

    return fill


def _append(member: Any, writers: list[Writer]) -> Any:
    """Writes each writer's element after those a container member, a property's visitor, holds."""
    return member.as_value(lambda a: a.as_container(_fill(writers)))


def _verbs_of(writer: Writer) -> Writer:
    """A list of one verb, the union value `writer` writes, given to a clause's `mutations`."""
    return lambda m: _append(m, [lambda e: e.as_union(writer)])


def _clause_property(name: str, value: Any) -> Writer:
    """A clause setting an object's property `name` to `value`, a value carrying its schema or a scalar, as a payload;
    None, clearing it."""
    verb = (lambda v: v.set(lambda s: s.value(value))) if value is not None else (lambda v: v.clear(lambda c: c))
    return lambda e: e.as_union(lambda u: u.as_property(lambda p: p.name(name).mutations(_verbs_of(verb))))


def _clause_adjacency(name: str, verb: str, entries: list[Writer]) -> Writer:
    """A clause inserting into an object's adjacency `name` the entries `entries` write, or removing those that agree
    with them, or clearing it (`verb`)."""
    def given(v: Any) -> Any:
        if verb == "clear":
            return v.clear(lambda c: c)
        return getattr(v, verb)(lambda g: _append(g.entries, entries))

    return lambda e: e.as_union(lambda u: u.as_adjacency(lambda a: a.name(name).mutations(_verbs_of(given))))


def _entry_of(parts: list[Writer]) -> Writer:
    """An entry a clause inserts or removes, its links' and its properties' mutations each a part's."""
    return lambda e: e.as_object(lambda o: _append(o.mutations, parts))


def _part_link(name: str, target: Writer) -> Writer:
    """An entry's link `name` set to what `target` writes in a `Mutations.OfLink.Set`."""
    return lambda e: e.as_union(lambda u: u.as_link(lambda l: l.name(name).mutations(_verbs_of(
        lambda v: v.set(target)))))


def _part_property(name: str, value: Any) -> Writer:
    """An entry's property `name` set to `value`, as a payload; None, cleared."""
    verb = (lambda v: v.set(lambda s: s.value(value))) if value is not None else (lambda v: v.clear(lambda c: c))
    return lambda e: e.as_union(lambda u: u.as_property(lambda p: p.name(name).mutations(_verbs_of(verb))))


def _to_symbol(symbol: str) -> Writer:
    """A link set to the object a symbol binds."""
    return lambda s: s.reference(lambda r: r.symbol(symbol))


def _to_path(path: Any) -> Writer:
    """A link set to the object at a path, a `Paths.OfRoot` value."""
    return lambda s: s.reference(lambda r: r.path(path))


def _to_parameter(parameter: Any) -> Writer:
    """A link set to a parameter reference standing in an object's place (CAP-312)."""
    return lambda s: s.reference(parameter)


def _to_definition(schema: str, clauses: list[Writer]) -> Writer:
    """A link set to an object defined where it is linked: its schema's registered name and its own clauses."""
    return lambda s: getattr(s, "def")(lambda d: _append(d.schema(schema).mutations, clauses))


def _spec_item(clauses: list[tuple[str, list[Writer]]]) -> Writer:
    """An item of a pattern's spec, a `Mutations.OfPattern`: for each symbol, the clauses of the object it binds."""
    def write(element: Any) -> Any:
        return element.as_container(lambda by: [by.at(symbol).as_container(_fill(writers)) for symbol, writers in clauses])

    return write


def _spec_of(store: Any, items: list[Writer]) -> Any:
    """A pattern's spec, a value built through its builders, its items those `items` write."""
    builder = Proxies._standalone(_spec_schema(store), None, store)
    for item in items:
        item(builder.at(len(builder)))
    return builder.create()


def _held(store: Any, read: Any, schema: Any) -> Any:
    """The value `read`, a `Visitors.OfAny`, holds as a value of `schema`, as a payload is given: a scalar, or a value
    carrying its schema, a parameter reference standing in its place among them; a container a schema object holds,
    which is host data, built through a builder of its schema, each element so. None where it holds none."""
    found: list[Any] = []
    read.as_parameter(lambda p: found.extend([p] if _present(p) else []))
    if found:
        return Proxies._durable(found[0])
    schema = Proxies._deref(schema)
    if isinstance(schema, Schemas.OfScalar.Data):
        read.as_scalar(lambda v: found.append(v.get()))
        return found[0]
    kinds = ((Schemas.OfContainer.Data, "as_container"), (Schemas.OfObject.Data, "as_object"),
             (Schemas.OfUnion.Data, "as_union"), (Schemas.OfIntersection.Data, "as_intersection"))
    if isinstance(schema, Schemas.OfAny.Value):
        read.as_scalar(lambda v: found.extend([] if v.get() is None else [v.get()]))
        selects = [select for _, select in kinds]
    else:
        selects = [select for kind, select in kinds if isinstance(schema, kind)]
    for select in selects:
        getattr(read, select)(lambda v: found.extend([v] if _present(v) else []))
    if not found:
        return None
    held = Proxies._durable(found[0])
    if not isinstance(schema, Schemas.OfContainer.Data) or isinstance(held, Proxies._Containing):
        return held
    builder = Proxies._standalone(schema, None, store)  # a schema object's container: host data
    pairs: list[tuple[Any, Any]] = []
    found[0].as_entries(pairs.extend)
    for index, element in pairs:  # each present: a schema object's containers hold no absent element
        builder.at(index).write(_held(store, element, schema.element))
    return builder.create()


def _plain_of(store: Any, schema: Any, value: Any) -> PlainData:
    """A value as plain data, as a property of `schema` holding it writes it: a scalar, a value carrying its schema, or a
    parameter reference standing in its place, marked where `schema` does not admit one (`_parameter`)."""
    return _any(_Held(value), schema, _Values(store))[1]


def _held_by(store: Any, read: Readers.OfProperty, schema: Any) -> Any:
    """The value a property holds, read through its visitor, as a payload is given (`_held`)."""
    found: list[Any] = []
    read.as_value(lambda a: found.append(_held(store, a, schema)))
    return found[0]


def _spec_schemas(store: Any, symbols: dict[str, Any]) -> dict[str, Any]:
    """The schema of the object each of a pattern's symbols binds, by which its clauses are read and written: its own,
    or that of the object its reference designates; a symbol whose schema cannot be known is left out."""
    from . import Transactions

    schemas = {}
    for name, symbol in symbols.items():
        try:
            schemas[name] = Transactions._recorded_schema(store, name, symbol)
        except (TypeError, LookupError):
            continue
    return schemas


def _spec_schema(store: Any) -> Any:
    """The schema of a pattern's spec: the property `spec` that `Mutations.install` adds to `Schemas.OfPattern`."""
    return store.registered("Schemas.OfPattern").properties["spec"].schema


def _spec_read(store: Any, symbols: dict[str, Any], plain: PlainData, where: tuple = ()) -> Any:
    """A pattern's spec, or items of it, read from plain data within its symbols' schemas (`_Spec`): decoded, for its
    builder to write."""
    with _within(_Spec(store, _spec_schemas(store, symbols))):
        return _decode(_spec_schema(store), plain, where, store)


def _spec_value(store: Any, decoded: Any) -> Any:
    """A pattern's spec as a value, from what `_spec_read` decoded."""
    return _Assigned(_spec_schema(store), decoded, store).make()


def _spec_plain(store: Any, symbols: dict[str, Any], read: Readers.OfProperty, ref: Ref | None = None) -> PlainData:
    """A pattern's spec, read through its visitor, as plain data within its symbols' schemas (`_Spec`), written as
    `ref` writes values."""
    with _within(_Spec(store, _spec_schemas(store, symbols))):
        return _value(read, _spec_schema(store), ref or _Values(store))[1]


# --- Writing: plain data read through the visitor protocol ---


Ref = Callable[[Readers.OfObject], dict[str, PlainData]]


def _present(visitor: Any) -> bool:
    """Whether a value object's visitor visits one: a visitor of nothing has no schema."""
    return visitor.as_schema() is not None


def _value(read: Readers.OfProperty, schema: Schemas.OfAny.Data, ref: Ref) -> tuple[bool, PlainData]:
    """A property's value as plain data, read through its visitor, and whether it has one."""
    found: list[tuple[bool, PlainData]] = []
    read.as_value(lambda a: found.append(_any(a, schema, ref)) or a)
    return found[0]


def _parameter(read: Any, schema: Schemas.OfAny.Data, ref: Ref) -> PlainData:
    """A parameter reference held in the place of a value of `schema`, which does not admit one as such, as plain data:
    marked with its schema, `{"$schema": "References.OfParameter", "name": n}`, since a reader could take it for a value
    of `schema` ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided), [PRI-025: never guess the schema](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-025)); None where none stands in."""
    found: list[Any] = []
    read.as_parameter(lambda p: found.extend([p] if _present(p) else []) or p)
    if not found or Proxies._admits(schema, found[0].as_schema()):
        return None
    return {SCHEMA: Proxies.PARAMETER, **_object(found[0], found[0].as_schema(), ref)}


def _marked(store: Any, reference: Any) -> dict[str, PlainData]:
    """A parameter reference in the place of an object a link links, as a link set refers to it: marked with its
    schema, `{"$schema": "References.OfParameter", "name": n}`, beside a symbol or a path ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided))."""
    reference = Proxies._durable(reference)
    return {SCHEMA: Proxies.PARAMETER, **ToPlain(store)(reference.as_schema(), reference)}


def _is_marked(plain: Any) -> bool:
    """Whether what a link set refers to is a parameter reference, marked."""
    return isinstance(plain, dict) and plain.get(SCHEMA) == Proxies.PARAMETER


def _unmarked(store: Any, plain: dict[str, PlainData], where: tuple = ()) -> Any:
    """The parameter reference a link set refers to, marked, read as a standalone value."""
    schema = store.registered(Proxies.PARAMETER)
    decoded = _decode(schema, {k: v for k, v in plain.items() if k != SCHEMA}, where, store)
    return _Assigned(Proxies.PARAMETER, decoded, store).make()


def _any(read: Readers.OfAny, schema: Schemas.OfAny.Data, ref: Ref) -> tuple[bool, PlainData]:
    """A value of any kind as plain data, read through its `Visitors.OfAny`, and whether it has one; a parameter
    reference in its place, marked (`_parameter`)."""
    marked = _parameter(read, schema, ref)
    if marked is not None:
        return True, marked
    held = schema
    found: list[PlainData] = []
    if isinstance(held, Schemas.OfScalar.Data):
        read.as_scalar(lambda s: found.extend([] if s.get() is None else [held.to_plain(s.get())]) or s)
    elif isinstance(held, Schemas.OfObject.Data):
        read.as_object(lambda o: found.extend([_refined(o, held, ref)] if _present(o) else []) or o)
    elif isinstance(held, Schemas.OfContainer.Data):
        read.as_container(lambda c: found.extend([_container(c, held, ref)] if _present(c) else []) or c)
    elif isinstance(held, Schemas.OfAny.Value):
        return _any_value(read, held, ref)
    else:
        select = "as_union" if isinstance(held, Schemas.OfUnion.Data) else "as_intersection"
        getattr(read, select)(lambda r: found.extend([_record(r, held, ref)] if _present(r) else []) or r)
    return (True, found[0]) if found else (False, None)


_WRAPPERS = ((Schemas.OfScalar.Data, "scalar"), (Schemas.OfObject.Data, "object"), (Schemas.OfUnion.Data, "union"),
             (Schemas.OfIntersection.Data, "intersection"), (Schemas.OfContainer.Data, "container"))
"""The kinds a restricted `OfAny`'s value is wrapped by, `{kind: {schema: value}}`, each by its name on the wire."""
_KIND_NAMES = sorted(name for _, name in _WRAPPERS)
_FORMS = {bool: "bool", int: "int", float: "float", str: "text", dict: "mapping", list: "list"}


def _kind_of(schema: Any) -> str:
    """The name of the kind a restricted `OfAny`'s value is wrapped by."""
    return next(name for kind, name in _WRAPPERS if isinstance(schema, kind))


def _wrapper(plain: PlainData) -> bool:
    """Whether plain data reads as a restricted `OfAny`'s wrapper: a mapping of one key, a kind's name."""
    return isinstance(plain, dict) and len(plain) == 1 and next(iter(plain)) in _KIND_NAMES


def _fitting(schema: Schemas.OfAny.Value, plain: PlainData) -> list[Any]:
    """The schemas of a restricted `OfAny` that take the plain form of `plain`, written bare."""
    return [t for t in schema.schemas if _FORMS.get(type(plain)) in Schemas.plain_forms(t)]


def _wrapped(schema: Schemas.OfAny.Value, own: Any, plain: PlainData, ref: Ref) -> PlainData:
    """A restricted `OfAny`'s value, of its schema `own`, written as `plain`: bare where that is the shorthand, exactly
    one of its schemas taking that plain form, and it does not read as a wrapper; else wrapped by its kind and schema,
    a scalar by its tag (`{"scalar": {"str": "x"}}`), a container by its kind only where it is the one container schema
    (`{"container": [...]}`), any other by its registered name (`{"object": {"crm.Phone": {...}}}`)."""
    if len(_fitting(schema, plain)) == 1 and not _wrapper(plain) and any(t is own for t in schema.schemas):
        return plain  # a refinement of one of its schemas is not one of them: wrapped by its own name
    kind = _kind_of(own)
    if kind == "scalar":
        return {kind: {own.tag: plain}}
    if kind == "container" and sum(isinstance(t, Schemas.OfContainer.Data) for t in schema.schemas) == 1:
        return {kind: plain}
    return {kind: {ref.name_of(own): plain}}


def _any_value(read: Readers.OfAny, schema: Schemas.OfAny.Value, ref: Ref) -> tuple[bool, PlainData]:
    """A value of any schema as plain data, and whether there is one: restricted, as the schema it holds, bare or
    wrapped (`_wrapped`); unrestricted, tagged with its schema, a basic scalar's tag or its schema's registered name; a
    payload whose schema what it is within says, bare, as a value of that schema (`_AT`)."""
    interpreted = _payload() if schema.name == PAYLOAD else None
    if interpreted is not None:
        with _within(None):
            return _any(read, interpreted, ref)
    found: list[Any] = []
    read.as_scalar(lambda s: found.extend([] if s.get() is None else [s.get()]) or s)
    for select in ("as_object", "as_union", "as_intersection", "as_container"):
        getattr(read, select)(lambda v: found.extend([v] if _present(v) else []) or v)
    if not found:
        return False, None
    value, restricted = found[0], list(schema.schemas)
    if type(value) in Schemas.SCALAR_TYPES:
        scalar = Schemas.OfScalar.Data(type(value))
        if not restricted:
            return True, {scalar.tag: scalar.to_plain(value)}
        own = next((t for t in restricted if isinstance(t, Schemas.OfScalar.Data) and t.type is type(value)), None)
        if own is None:  # builders do not check scalars' values; proxies refuse a value of another schema
            raise TypeError(f"a value of any schema holds one of its schemas; {type(value).__name__} is not one")
        return True, _wrapped(schema, own, _any(read, own, ref)[1], ref)
    own = value.as_schema()
    return True, {ref.name_of(own): _any(read, own, ref)[1]} if not restricted else _wrapped(
        schema, own, _any(read, own, ref)[1], ref)


def _tensor(schema: Schemas.OfContainer.Data) -> list[str] | None:
    """The names of a container's int indices, where its index is a value object of ints; None otherwise."""
    index = schema.index
    if not isinstance(index, Schemas.OfObject.Data):
        return None
    hosts = [prop.schema for prop in index.properties.values()]
    return list(index.properties) if all(isinstance(h, Schemas.OfScalar.Data) and h.type is int for h in hosts) else None


def _ints(schema: Schemas.OfContainer.Data) -> bool:
    """Whether a container's index is an int."""
    index = schema.index
    return isinstance(index, Schemas.OfScalar.Data) and index.type is int


def _plain_index(schema: Schemas.OfContainer.Data, index: Any, ref: Ref) -> PlainData:
    """An index as plain data: a scalar's plain form, or a value object index as a mapping of its properties."""
    held = schema.index
    if isinstance(held, Schemas.OfScalar.Data):
        return held.to_plain(index)
    if isinstance(index, tuple):
        return {name: prop.schema.to_plain(value)
                for (name, prop), value in zip(held.properties.items(), index)}
    return _object(index, held, ref)


def _container(read: Readers.OfContainer, schema: Schemas.OfContainer.Data, ref: Ref) -> PlainData:
    """A container as plain data, as its arrangement writes it: a dense one of int indices as an array of its elements
    (null where one is absent), of several int indices as nested arrays, or flat with its shape where the writer is
    configured so (`ToPlain(store, flat=True)`); a sparse one of int indices as its blocks, each the index it starts at
    and its run of elements; a dict by a str index as a mapping; any other as an array of entry-like elements, each its
    index and its element."""
    pairs: list[tuple[Any, Any]] = []
    read.as_entries(lambda it: pairs.extend(it))

    def element(index: Any, visitor: Any) -> PlainData:
        with _within(_element_at(index)):
            return _any(visitor, schema.element, ref)[1]

    names, arrangement = _tensor(schema), schema.arrangement
    if arrangement == "dense" and _ints(schema):
        dense: list[PlainData] = [None] * len(read)
        for index, visitor in pairs:
            dense[index] = element(index, visitor)
        return dense
    if arrangement == "dense" and names is not None and pairs:
        shape = [max(index[d] for index, _ in pairs) + 1 for d in range(len(names))]
        cells: dict[Any, PlainData] = {index: element(index, visitor) for index, visitor in pairs}
        flat = [cells.get(cell) for cell in itertools.product(*[range(n) for n in shape])]
        if getattr(ref, "flat", False):
            return {"shape": shape, "items": flat}
        for n in reversed(shape[1:]):
            flat = [flat[i:i + n] for i in range(0, len(flat), n)]
        return flat
    if arrangement == "sparse" and (_ints(schema) or names is not None):
        blocks: list[dict[str, Any]] = []
        last: Any = None
        for index, visitor in pairs:
            follows = last is not None and (index == last + 1 if _ints(schema) else
                                            index[:-1] == last[:-1] and index[-1] == last[-1] + 1)
            if follows:
                blocks[-1]["items"].append(element(index, visitor))
            else:
                blocks.append({"at": _plain_index(schema, index, ref), "items": [element(index, visitor)]})
            last = index
        return blocks
    held = schema.index
    if arrangement == "dict" and isinstance(held, Schemas.OfScalar.Data) and held.type is str:
        return {index: element(index, visitor) for index, visitor in pairs}
    return [{"index": _plain_index(schema, index, ref), "element": element(index, visitor)} for index, visitor in pairs]


def _member(read: Any, schema: Any, ref: Ref) -> tuple[bool, PlainData]:
    """A union's branch or an intersection's part as plain data: its visitor is of its schema's kind, or, where a
    parameter reference stands in its place, an empty visitor holding it (`_parameter`)."""
    marked = _parameter(read, schema, ref) if isinstance(read, Proxies._Empty) else None
    if marked is not None:
        return True, marked
    held = schema
    if isinstance(held, Schemas.OfScalar.Data):
        value = read.get()
        return (False, None) if value is None else (True, held.to_plain(value))
    if not _present(read):
        return False, None
    if isinstance(held, Schemas.OfContainer.Data):
        return True, _container(read, held, ref)
    return True, _refined(read, held, ref) if isinstance(held, Schemas.OfObject.Data) else _record(read, held, ref)


def _record(read: Any, schema: Any, ref: Ref) -> dict[str, PlainData]:
    """A union value or an intersection value, nested as a mapping of its branch or its parts."""
    out: dict[str, PlainData] = {}
    for name, member in schema.properties.items():
        with _within(_member_at(getattr(ref, "store", None), schema, name, out)):
            present, plain = _member(getattr(read, name), member.schema, ref)
        if present:
            out[name] = plain
    return out


def _refined(read: Readers.OfObject, schema: Schemas.OfObject.Data, ref: Ref) -> dict[str, PlainData]:
    """A value object held where `schema` is declared, as `_object` writes it; a refinement's value marked with its
    schema's registered name, `{"$schema": "P.Term2", ...}`, so that a reader never guesses it ([CAP-251: values of a refinement held where what it refines is declared](mbse:mbse-basis/docs/capabilities/CAP-251.md))."""
    own = read.as_schema()
    if own is schema:
        return _object(read, schema, ref)
    try:
        name = ref.name_of(own)
    except TypeError:
        raise TypeError("a refinement's value is marked with its schema's registered name; its schema has none") from None
    return {SCHEMA: name, **_object(read, own, ref)}


def _object(read: Readers.OfObject, schema: Schemas.OfObject.Data, ref: Ref) -> dict[str, PlainData]:
    """A value object, nested in what holds it, as a mapping of its properties that are set, in the schema's order; it
    has no adjacencies, and nothing links it."""
    out: dict[str, PlainData] = {}
    for prop in read.as_properties:
        name = prop.as_schema().name
        with _within(_member_at(getattr(ref, "store", None), schema, name, out)):
            out[name] = _value(prop, prop.as_schema().schema, ref)[1]
    if schema.name == SCHEMA_REFERENCE and "path" in out:  # a schema object's reference: its path from the root (CAP-320)
        try:
            _schema_steps(out["path"], ())
        except DecodeError as error:
            raise ValueError(f"a schema object's reference ({SCHEMA_REFERENCE}): {error.reason}") from None
    return out


def _linked_as_held(read: Proxies._Entry, link: str) -> Any:
    """What an entry links through `link`, as it holds it."""
    return read._links[link]


def _entry(read: Readers.OfEntry, adjacency: Schemas.OfAdjacency.Data, ref: Ref) -> dict[str, PlainData]:
    """An entry as a mapping: the links other than the object's own, as references, then its properties."""
    out: dict[str, PlainData] = {}
    for name in adjacency.relation.entry.links:
        if name != adjacency.me:
            out[name] = ref(_linked_as_held(read, name))
    for name, prop in adjacency.relation.entry.properties.items():
        present, plain = _value(getattr(read, name), prop.schema, ref)
        if present:
            out[name] = plain
    return out


_VALUES = (Schemas.OfObject.Data, Schemas.OfUnion.Data, Schemas.OfIntersection.Data, Schemas.OfContainer.Data,
           Schemas.OfAny.Value)
"""The schemas of the values `ToPlain(store).Value` and `FromPlain(store).Value` take."""


class _Nothing:
    """The visitor of no value: no schema, and nothing to read."""

    def as_schema(self) -> None:
        return None

    def get(self) -> None:
        return None


class _Held:
    """A standalone value, read as the `Readers.OfAny` that holds it: its own kind's visitor, or nothing for another;
    a scalar given as itself."""

    def __init__(self, value: Any) -> None:
        self._value = value

    def _hand(self, cb: Any, kind: type) -> _Held:
        scalar = type(self._value) in Schemas.SCALAR_TYPES
        if kind is Schemas.OfScalar.Data:
            cb(self if scalar else _Nothing())
        else:
            cb(self._value if not scalar and isinstance(self._value.as_schema(), kind) else _Nothing())
        return self

    def get(self) -> Any:
        return self._value

    def as_scalar(self, cb: Any) -> _Held:
        return self._hand(cb, Schemas.OfScalar.Data)

    def as_object(self, cb: Any) -> _Held:
        return self._hand(cb, Schemas.OfObject.Data)

    def as_union(self, cb: Any) -> _Held:
        return self._hand(cb, Schemas.OfUnion.Data)

    def as_intersection(self, cb: Any) -> _Held:
        return self._hand(cb, Schemas.OfIntersection.Data)

    def as_container(self, cb: Any) -> _Held:
        return self._hand(cb, Schemas.OfContainer.Data)

    def as_parameter(self, cb: Any) -> _Held:
        cb(self._value if Proxies._is_parameter(self._value) else _Nothing())
        return self


# --- What the writers and readers share: values, paths, decoding ---


class _Values:
    """What `_value` needs to write values: the names their schemas are tagged with, and how a dense container of several
    int indices is written (`flat`). A value holds no reference: references are links, written as entries."""

    def __init__(self, store: Visitors.OfStore, flat: bool = False) -> None:
        self.store, self.flat = store, flat

    def __call__(self, target: Any) -> PlainData:  # pragma: no cover - values hold no references
        raise TypeError("a value holds no reference to an object")

    def name_of(self, schema: Any) -> str:
        """The name a value of any schema is tagged with: its schema's registered name."""
        schema = Proxies._deref(schema)  # a path names its schema
        try:
            return self.store.name_of(schema)
        except LookupError:
            raise TypeError(f"a value of any schema is of a registered schema; {schema.name!r} is not registered") from None


_ORDERED = (bool, int, float, str)


def _sorted(adjacency: Schemas.OfAdjacency.Data, entries: list[Any], rows: list[dict[str, PlainData]]) -> list[Any]:
    """An adjacency's entries in the order they are written: sorted by the key its relation declares from its end,
    read from their `rows` as `_entry` writes them, where every entry has each of its values and each holds values of
    one ordered scalar; else as they are."""
    names = adjacency.relation.key(adjacency.me)
    if names is None:
        return entries
    keys = [tuple(row.get(n) for n in names) for row in rows]
    if all(len({type(key[i]) for key in keys}) == 1 and type(keys[0][i]) in _ORDERED for i in range(len(names))):
        return [entries[i] for i in sorted(range(len(keys)), key=lambda i: keys[i])]
    return entries


def _steps(path_plain: PlainData, where: tuple) -> tuple[str, list[tuple[str, str, dict[str, Any]]]]:
    """A path as plain data: the singleton it starts from, and each entry transited (`i`, `o`, keys). `DecodeError`
    where it is not a `Paths.OfRoot` value."""
    def malformed(why: str) -> DecodeError:
        return DecodeError(f"a path is {{'singleton': name, 'next': {{'entry': ...}} or {{'target': {{}}}}}}: {why}",
                           path=path(*where))
    if not isinstance(path_plain, dict) or set(path_plain) != {"singleton", "next"}:
        raise malformed("a mapping of 'singleton' and 'next'")
    singleton, step, steps = path_plain["singleton"], path_plain["next"], []
    if not isinstance(singleton, str):
        raise malformed("its singleton is text")
    while not (isinstance(step, dict) and set(step) == {"target"}):
        entry = step.get("entry") if isinstance(step, dict) and set(step) == {"entry"} else None
        if (not isinstance(entry, dict) or set(entry) != {"i", "o", "properties", "next"}
                or not isinstance(entry["i"], str) or not isinstance(entry["o"], str)
                or not isinstance(entry["properties"], dict)):
            raise malformed("each step an entry of 'i', 'o', 'properties' and 'next'")
        steps.append((entry["i"], entry["o"], dict(entry["properties"])))
        step = entry["next"]
    return singleton, steps


class _Link(NamedTuple):
    """A decoded link: the symbol of the target object."""

    symbol: str


class _Record(NamedTuple):
    """A decoded value object (an object's, a union value or an intersection value), which `_build` writes into its
    builder."""

    schema: Any
    values: dict[str, Any]


class _Assigned(NamedTuple):
    """A decoded value of an `OfAny`'s registered schema, `name`, unrestricted or restricted to others of its kind, or a
    payload's, of the schema it is interpreted by (`_AT`), given as `name` itself: built standalone, through the store's
    builder, and assigned as a value."""

    name: Any
    value: Any
    store: Any

    def make(self) -> Any:
        builder = self.store.builder(self.name) if isinstance(self.name, str) else Proxies._standalone(
            self.name, None, self.store)  # a payload's, of the schema it is interpreted by, which may have no name
        if isinstance(self.value, _Elements):
            _fill_elements(builder, self.value)
        else:
            _build(builder, self.value)
        return builder.create()


class _Elements(NamedTuple):
    """A decoded container: its elements, each with its index, which `_fill` writes into its builder."""

    schema: Any
    items: list[tuple[Any, Any]]


def _build(visitor: Any, record: _Record) -> Any:
    """Writes a decoded value object, union value or intersection value through its builder."""
    for name, value in record.values.items():
        _set(visitor, name, value)
    return visitor


Rows = dict[str, list[dict[str, Any]]]
"""Per adjacency, its decoded entries: each maps links to `_Link`s and properties to decoded values."""


def _decode(schema: Schemas.OfAny.Data, plain: PlainData, where: tuple, store: Any = None) -> Any:
    """The value `plain` holds under `schema`, located at the path `where`: a scalar, a `_Record`, `_Elements`, or an
    `_Assigned` value of a schema `store` registers; a parameter reference, marked, in the place of a value of a schema
    that does not admit one as such (`_decode_parameter`)."""
    if store is not None and isinstance(plain, dict) and plain.get(SCHEMA) == Proxies.PARAMETER:
        own = store.registered(Proxies.PARAMETER)
        if not Proxies._admits(schema, own):
            return _Assigned(Proxies.PARAMETER, _decode(own, {k: v for k, v in plain.items() if k != SCHEMA}, where,
                                                        store), store)
    if isinstance(schema, Schemas.OfAny.Value):
        return _decode_any(schema, plain, where, store)
    if isinstance(schema, Schemas.OfScalar.Data):
        try:
            return schema.from_plain(plain)
        except DecodeError as error:
            raise error.at(path(*where)) from None
    if isinstance(schema, Schemas.OfContainer.Data):
        return _decode_container(schema, plain, where, store)
    noun, owner, member = _RECORDS[type(schema)]
    if not isinstance(plain, dict):
        raise DecodeError(f"{noun} must be a mapping, got {type(plain).__name__}", path=path(*where))
    if isinstance(schema, Schemas.OfObject.Data) and SCHEMA in plain:
        return _decode_refinement(schema, plain, where, store)
    values: dict[str, Any] = {}
    for key, item in plain.items():
        if key not in schema.properties:
            raise DecodeError(f"{owner} has no {member} {key!r}", path=path(*where, key))
        with _within(_member_at(store, schema, key, plain)):
            values[key] = _decode(schema.properties[key].schema, item, (*where, key), store)
    if isinstance(schema, Schemas.OfUnion.Data) and len(values) != 1:
        raise DecodeError(f"a union value holds exactly one branch, got {len(values)}", path=path(*where))
    if schema.name == SCHEMA_REFERENCE and "path" in plain:  # a schema object's reference: its path from the root (CAP-320)
        _schema_steps(plain["path"], (*where, "path"))
    return _Record(schema, values)


def _decode_refinement(schema: Schemas.OfObject.Data, plain: dict[str, PlainData], where: tuple, store: Any) -> Any:
    """A value object marked with its schema, `{"$schema": name, ...}`: of `schema` itself, or of a refinement of it,
    built standalone through the store's builder of that name and assigned as a value; any other is refused, never
    guessed ([CAP-251: values of a refinement held where what it refines is declared](mbse:mbse-basis/docs/capabilities/CAP-251.md))."""
    name, at = plain[SCHEMA], (*where, SCHEMA)
    if not isinstance(name, str):
        raise DecodeError(f"a value object's {SCHEMA} is its schema's registered name, got {type(name).__name__}",
                          path=path(*at))
    try:
        own = store.registered(name)
    except LookupError:
        raise DecodeError(f"no schema registered as {name!r}", path=path(*at)) from None
    if not Proxies._refines(own, schema):
        raise DecodeError(f"{name!r} is not {_shown(schema)} or a refinement of it", path=path(*at))
    record = _decode(own, {k: v for k, v in plain.items() if k != SCHEMA}, where, store)
    return record if own is schema else _Assigned(name, record, store)


def _shown(schema: Any) -> str:
    """A declared schema in a message: its name, quoted, or what it is."""
    return repr(schema.name) if schema.name is not None else "the value object's schema"


def _named(schema: Any, store: Any) -> str | None:
    """The name a restricted `OfAny`'s wrapper names one of its schemas by: a scalar's tag, else its registered name;
    None where it has none."""
    if isinstance(schema, Schemas.OfScalar.Data):
        return schema.tag
    try:
        return store.name_of(schema)
    except LookupError:
        return None


def _restricted(schema: Schemas.OfAny.Value, held: Any, decoded: Any, store: Any) -> Any:
    """A restricted `OfAny`'s value, decoded as its schema `held`: where the restriction holds other schemas of its
    kind, which a Spec would not tell apart, built standalone through the store's builder of its registered name and
    assigned as a value."""
    if isinstance(held, Schemas.OfScalar.Data) or isinstance(decoded, _Assigned) or [
            _kind_of(t) for t in schema.schemas].count(_kind_of(held)) == 1:
        return decoded
    name = _named(held, store)
    return decoded if name is None else _Assigned(name, decoded, store)


def _decode_restricted(schema: Schemas.OfAny.Value, plain: PlainData, where: tuple, store: Any) -> Any:
    """A restricted `OfAny`'s value, never guessed: wrapped, of the schema its kind and name give, which must be one of
    its schemas; bare, the shorthand, only where exactly one of its schemas takes its plain form."""
    if _wrapper(plain):
        ((kind, body),) = plain.items()
        of_kind = [t for t in schema.schemas if _kind_of(t) == kind]
        if not of_kind:
            raise DecodeError(f"no {kind} schema is one of this value's schemas", path=path(*where, kind))
        if kind == "container" and len(of_kind) == 1:
            return _decode(of_kind[0], body, (*where, kind), store)
        if not isinstance(body, dict) or len(body) != 1:
            raise DecodeError(f"a value wrapped as {kind!r} is {{schema: value}}", path=path(*where, kind))
        ((name, value),) = body.items()
        held = next((t for t in of_kind if _named(t, store) == name), None)
        if held is None:
            refined = _refinement_of(of_kind, name, store)
            if refined is None:
                raise DecodeError(f"{name!r} is not one of this value's {kind} schemas", path=path(*where, kind, name))
            return _Assigned(name, _decode(refined, value, (*where, kind, name), store), store)
        return _restricted(schema, held, _decode(held, value, (*where, kind, name), store), store)
    fits = _fitting(schema, plain)
    if isinstance(plain, dict) and len(plain) == 1 and not fits:
        raise DecodeError(f"a value of any schema is wrapped by its kind, one of {_KIND_NAMES}, got {next(iter(plain))!r}",
                          path=path(*where))
    if len(fits) > 1:
        raise DecodeError(f"several of this value's schemas take a bare {type(plain).__name__}: it is wrapped by its kind "
                          "and schema, never guessed", path=path(*where))
    if not fits:
        raise DecodeError(f"a value of any schema takes the plain form of one of its schemas, got "
                          f"{type(plain).__name__}", path=path(*where))
    return _restricted(schema, fits[0], _decode(fits[0], plain, where, store), store)


def _refinement_of(schemas: list[Any], name: str, store: Any) -> Any:
    """The value object schema registered as `name`, where it refines one of `schemas`; else None."""
    try:
        own = store.registered(name)
    except LookupError:
        return None
    return own if any(isinstance(t, Schemas.OfObject.Data) and Proxies._refines(own, t) for t in schemas) else None


def _decode_any(schema: Schemas.OfAny.Value, plain: PlainData, where: tuple, store: Any) -> Any:
    """A value of any schema: restricted, wrapped by its kind and schema or bare where that is unambiguous
    (`_decode_restricted`); unrestricted, a mapping of its schema, a basic scalar's tag or a schema's registered name,
    to its value; a payload whose schema what it is within says, as a value of that schema (`_AT`)."""
    interpreted = _payload() if schema.name == PAYLOAD else None
    if interpreted is not None:
        with _within(None):
            decoded = _decode(interpreted, plain, where, store)
        return _Assigned(decoded.schema, decoded, store) if isinstance(decoded, (_Record, _Elements)) else decoded
    if schema.schemas:
        return _decode_restricted(schema, plain, where, store)
    if not isinstance(plain, dict) or len(plain) != 1:
        raise DecodeError("a value of any schema is {schema: value}, its schema a basic scalar's tag or a registered "
                          "schema's name", path=path(*where))
    ((tag, value),) = plain.items()
    scalar = next((t for t in Schemas.SCALAR_TYPES if Schemas.OfScalar.Data(t).tag == tag), None)
    if scalar is not None:
        return _decode(Schemas.OfScalar.Data(scalar), value, (*where, tag), store)
    try:
        registered = store.registered(tag)
    except LookupError:
        raise DecodeError(f"no schema registered as {tag!r}", path=path(*where, tag)) from None
    if not isinstance(registered, (*_RECORDS, Schemas.OfContainer.Data)) or getattr(registered, "ref", False):
        raise DecodeError(f"{tag!r} is not a value's schema", path=path(*where, tag))
    return _Assigned(tag, _decode(registered, value, (*where, tag), store), store)


def _decode_index(schema: Schemas.OfContainer.Data, plain: PlainData, where: tuple) -> Any:
    """An index read from its plain form: a scalar, or a value object index as the tuple of its properties."""
    held = schema.index
    if isinstance(held, Schemas.OfScalar.Data):
        return _decode(held, plain, where)
    if schema.arrangement == "entries":
        raise DecodeError("a container whose index is neither ordered nor hashable is not read from snapshots yet",
                          path=path(*where))
    if isinstance(plain, dict) and SCHEMA in plain:  # a container's index is held by its own schema only
        raise DecodeError(f"an index is a value of its container's index schema, never marked with {SCHEMA}",
                          path=path(*where, SCHEMA))
    record = _decode(held, plain, where)
    missing = [name for name in held.properties if name not in record.values]
    if missing:
        raise DecodeError(f"an index has every property of its value object; {missing} are not set", path=path(*where))
    return tuple(record.values[name] for name in held.properties)


def _decode_container(schema: Schemas.OfContainer.Data, plain: PlainData, where: tuple, store: Any = None) -> _Elements:
    """A container read from the plain form its arrangement writes (see `_container`); a dense one of several int
    indices nested or flat, whichever it is."""
    items: list[tuple[Any, Any]] = []

    def element(index: Any, value: PlainData, at: tuple) -> None:
        if value is not None:
            with _within(_element_at(index)):
                items.append((index, _decode(schema.element, value, at, store)))

    def entries(value: PlainData) -> None:
        if not isinstance(value, list):
            raise DecodeError(f"a container must be a list, got {type(value).__name__}", path=path(*where))
        for i, entry in enumerate(value):
            if not isinstance(entry, dict) or set(entry) - {"index", "element"} or "index" not in entry:
                raise DecodeError("an entry of a container is {'index': index, 'element': element}", path=path(*where, i))
            element(_decode_index(schema, entry["index"], (*where, i, "index")), entry.get("element"), (*where, i, "element"))

    names, arrangement, held = _tensor(schema), schema.arrangement, schema.index
    if arrangement == "dense" and _ints(schema):
        if not isinstance(plain, list):
            raise DecodeError(f"a dense container must be a list, got {type(plain).__name__}", path=path(*where))
        for i, value in enumerate(plain):
            element(i, value, (*where, i))
    elif arrangement == "dense" and names is not None:
        if isinstance(plain, dict) and set(plain) == {"shape", "items"}:  # flat, with its shape
            shape, flat = plain["shape"], plain["items"]
            if not (isinstance(shape, list) and len(shape) == len(names) and all(type(n) is int and n >= 0 for n in shape)
                    and isinstance(flat, list) and len(flat) == math.prod(shape)):
                raise DecodeError(f"a flat container's shape is {len(names)} sizes, and its items as many as they make",
                                  path=path(*where))
            for i, (cell, value) in enumerate(zip(itertools.product(*[range(n) for n in shape]), flat)):
                element(cell, value, (*where, "items", i))
        else:
            def nested(value: PlainData, prefix: tuple, at: tuple) -> None:
                if len(prefix) == len(names):
                    element(prefix, value, at)
                elif not isinstance(value, list):
                    raise DecodeError(f"a container of {len(names)} indices nests {len(names)} lists", path=path(*at))
                else:
                    for i, inner in enumerate(value):
                        nested(inner, (*prefix, i), (*at, i))
            nested(plain, (), where)
    elif arrangement == "sparse" and (_ints(schema) or names is not None):
        if not isinstance(plain, list):
            raise DecodeError(f"a sparse container must be a list of blocks, got {type(plain).__name__}", path=path(*where))
        for b, block in enumerate(plain):
            if not isinstance(block, dict) or set(block) != {"at", "items"} or not isinstance(block["items"], list):
                raise DecodeError("a block is {'at': index, 'items': [element, ...]}", path=path(*where, b))
            start = _decode_index(schema, block["at"], (*where, b, "at"))
            for i, value in enumerate(block["items"]):
                index = start + i if _ints(schema) else (*start[:-1], start[-1] + i)
                element(index, value, (*where, b, "items", i))
    elif arrangement == "dict" and isinstance(held, Schemas.OfScalar.Data) and held.type is str:
        if not isinstance(plain, dict):
            raise DecodeError(f"a container keyed by text must be a mapping, got {type(plain).__name__}", path=path(*where))
        for key, value in plain.items():
            element(key, value, (*where, key))
    else:
        entries(plain)
    return _Elements(schema, items)


# For messages, per record kind: a value of it, its schema, and what its properties are.
_RECORDS = {
    Schemas.OfObject.Data: ("a value object", "the value object", "property"),
    Schemas.OfUnion.Data: ("a union value", "the union", "branch"),
    Schemas.OfIntersection.Data: ("an intersection value", "the intersection", "part"),
}


# Per reference object symbol: its decoded property values and its entries.
_Decoded = dict[str, tuple[dict[str, Any], Rows]]


def _schema_steps(path_plain: PlainData, where: tuple) -> list[tuple[str, str]]:
    """A schema object's path as plain data: each step's adjacency and the name its entry gives (object
    identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided)). `DecodeError` where it is not one."""
    singleton, steps = _steps(path_plain, where)
    if singleton != ROOT or any(o != "" or set(keys) != {"name"} or not isinstance(keys["name"], str)
                               for _, o, keys in steps):
        raise DecodeError("a schema object's path starts from the root module, '.', and each step names an entry, "
                          "{'i': adjacency, 'o': '', 'properties': {'name': name}}", path=path(*where))
    return [(i, keys["name"]) for i, _, keys in steps]


def _by_path(store: Any, path_plain: PlainData, where: tuple) -> Any:
    """The object a path names in `store`, or None: a schema object from the root module (`Builders.Store.held`), a
    singleton, or through its owner's entries, the one whose keys the path's last step gives and whose other end's owner
    adjacency is `o`: one the store holds, a cache layer's among them, which loads nothing."""
    singleton, steps = _steps(path_plain, where)
    if singleton == ROOT:
        return store._at(_schema_steps(path_plain, where))
    if not steps:
        return store._singletons.get(singleton)
    owner = _by_path(store, _owner_path(singleton, steps), where)
    return None if owner is None else _owned_by(owner, steps[-1])


def _owner_path(singleton: str, steps: list[Any]) -> PlainData:
    """The path of the owner of the object at the path of `singleton` and `steps`."""
    nested: PlainData = {"target": {}}
    for i, o, keys in reversed(steps[:-1]):
        nested = {"entry": {"i": i, "o": o, "properties": keys, "next": nested}}
    return {"singleton": singleton, "next": nested}


def _owned_by(owner: Any, step: Any) -> Any:
    """The object `owner` owns by the path's last step, among the objects present: through the relation of the owner's
    adjacency `i`, where it has one by that name, by the step's keys and the owned object's owner adjacency `o`; else
    None. Keys are compared first, so that no other object is read to be told apart."""
    i, o, keys = step
    tables = Proxies._entries_of(owner)
    adjacency = object.__getattribute__(owner, "_schema").adjacencies.get(i)
    for table in tables.values() if adjacency is None else [tables.get(id(adjacency.relation), {})]:
        for entry in table.values():
            if entry._properties != keys:
                continue
            for link, target in entry._links.items():
                if target is owner or not isinstance(target, Proxies._ObjectData):
                    continue
                schema = object.__getattribute__(target, "_schema")
                owned = [a for a in (*schema.adjacencies.values(), *schema.anonymous)
                         if a.owner and a.name == o and a.relation is entry._relation and a.me == link]
                if owned:
                    return target
    return None


_SELECT = {Schemas.OfObject.Data: "as_object", Schemas.OfUnion.Data: "as_union",
           Schemas.OfIntersection.Data: "as_intersection"}


def _holds_members(visitor: Any) -> bool:
    """Whether a visitor's members are a union's branches or an intersection's parts, each of its own schema's kind,
    rather than properties."""
    return isinstance(visitor.as_schema(), (Schemas.OfUnion.Data, Schemas.OfIntersection.Data))


def _set(visitor: Any, name: str, value: Any) -> None:
    """Writes a decoded value into the member `name`: a scalar, a value object, union value or intersection value, or a
    container."""
    member = getattr(visitor, name)
    if isinstance(value, _Assigned) and _holds_members(visitor):
        member(value.make())
    elif isinstance(value, _Assigned):
        member.as_value(value.make())
    elif isinstance(value, _Elements):
        if _holds_members(visitor):
            member(lambda held: _fill_elements(held, value))
        else:
            member.as_value(lambda a: a.as_container(lambda held: _fill_elements(held, value)) or a)
    elif not isinstance(value, _Record):
        member(value)
    elif _holds_members(visitor):
        member(lambda held: _build(held, value))
    else:
        member.as_value(lambda a: getattr(a, _SELECT[type(value.schema)])(lambda held: _build(held, value)) or a)


def _fill_elements(container: Any, elements: _Elements) -> Any:
    """Writes a decoded container through its builder, each element at its index, over what it held there."""
    for index, value in elements.items:
        _put(container.at(index), value)
    return container


def _put(element: Any, value: Any) -> None:
    """Writes a decoded value through a `Visitors.OfAny`: a scalar, a value object, union value or intersection value,
    or a container."""
    if isinstance(value, _Assigned):
        made = value.make()
        if Proxies._is_parameter(made):  # in the element's place (CAP-312)
            element.as_parameter(made)
        else:
            getattr(element, _SELECT.get(type(made.as_schema()), "as_container"))(made)
    elif isinstance(value, _Elements):
        element.as_container(lambda held: _fill_elements(held, value))
    elif isinstance(value, _Record):
        getattr(element, _SELECT[type(value.schema)])(lambda held: _build(held, value))
    else:
        element.as_scalar(value)


# --- Schema paths ---


def _schema_path(steps: list[tuple[str, str]]) -> PlainData:
    """A schema object's path as plain data (object identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided)): from the root module, the singleton
    `"."`, each step through a keyed adjacency, by name."""
    nested: PlainData = {"target": {}}
    for i, name in reversed(steps):
        nested = {"entry": {"i": i, "o": "", "properties": {"name": name}, "next": nested}}
    return {"singleton": ROOT, "next": nested}


# --- Documents, snapshots and transactions on the wire ([CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md), [CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md), [CAP-129: journals replayed by execution](mbse:mbse-basis/docs/capabilities/CAP-129.md)) ---


class _Document:
    """A Reachable document, or an object's: one transaction (object identity 51, 55 in [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md#decided); Store overhaul,
    4f), one upsert whose symbols are the objects the document holds, named by their number in the order it meets them,
    the root `"0"`: the root, and, for Reachable, the counted objects reachable from it through the objects the document
    holds. Its spec gives each object's properties and its named adjacencies' entries, each entry once, from the first
    object that holds it; an object it does not hold, an owned object, a singleton or a schema object, is referred to by
    its path. Under the caller's uid, which keys its upsert, so that reading it again while its counted objects are held
    finds them (102)."""

    def __init__(self, store: Any, flat: bool) -> None:
        self.store, self.flat = store, flat
        self._numbers: dict[int, int] = {}  # each object the document holds, by id: its number
        self._order: list[Any] = []

    def name_of(self, schema: Any) -> str:  # the values' `Ref`: a value of any schema is tagged with its schema's name
        return _Values(self.store).name_of(schema)

    def __call__(self, target: Any) -> dict[str, PlainData]:  # reading entries' keys: what they link is not referred to
        return {}

    def _hold(self, value: Any) -> None:
        if id(value) not in self._numbers:
            self._numbers[id(value)] = len(self._order)
            self._order.append(value)

    def _entries(self, value: Any) -> list[tuple[str, Any, list[Any]]]:
        """Each named adjacency of `value` that holds entries, with them, in the order they are written."""
        schema, out = value.as_schema(), []
        for name, adjacency in schema.adjacencies.items():
            entries = list(getattr(value, name))
            if entries:
                rows = [_entry(entry, adjacency, self) for entry in entries]
                out.append((name, adjacency, _sorted(adjacency, entries, rows)))
        return out

    def run(self, schema: Schemas.OfObject.Data, root: Readers.OfObject, reachable: bool, uid: str | None) -> PlainData:
        schema = Proxies._deref(schema)  # a path names its schema
        root = Proxies._durable(root)  # what it links is read as the store holds it
        if root.as_schema() is not schema:
            raise TypeError(f"value is a {root.as_schema().name!r}, not an instance of the given schema")
        if not schema.ref:
            raise TypeError(f"a snapshot's root must be a reference object; {schema.name!r} is a value object schema")
        if any(adjacency.owner for adjacency in schema.anonymous) and not any(
                adjacency.owner for adjacency in schema.adjacencies.values()):
            raise ValueError(f"a {self.store.name_of(schema)!r} is owned through an adjacency with no name: a document "
                             "cannot give the entry that owns it; name the adjacency")
        self._hold(root)
        position = 0
        while reachable and position < len(self._order):  # what it holds, in the order it meets them
            value = self._order[position]
            position += 1
            for _, adjacency, entries in self._entries(value):
                for entry in entries:
                    for link in adjacency.relation.entry.links:
                        target = _linked_as_held(entry, link)
                        if link != adjacency.me and isinstance(target, Proxies._ObjectData) and Proxies._counted(target):
                            self._hold(target)
        written: set[int] = set()
        items: list[Writer] = []
        store = self.store
        for number, value in enumerate(self._order):
            clauses = [_clause_property(prop.as_schema().name, _held_by(store, prop, prop.as_schema().schema))
                       for prop in value.as_properties]
            for name, adjacency, entries in self._entries(value):
                fresh = [entry for entry in entries if id(entry) not in written]
                written.update(id(entry) for entry in fresh)
                if fresh:
                    clauses.append(_clause_adjacency(name, "insert", [self._written(entry, adjacency) for entry in fresh]))
            if clauses:
                items.append(_spec_item([(str(number), clauses)]))
        symbols = {str(number): value.as_schema() for number, value in enumerate(self._order)}
        for schema_ in symbols.values():
            if not self.store.holds(schema_):
                raise ValueError(f"a document refers to its objects' schemas by their paths; {schema_.name!r} is a schema "
                                 "the store does not hold")
        spec = _spec_of(store, items) if items else None
        transaction = store.Mutations.OfTransaction(lambda t: (t if uid is None else t.uid(uid)).mutations([
            lambda mu: mu.upsert(lambda u: (u if uid is None else u.key(uid)).exists([
                lambda p: p.symbols(symbols) if spec is None else p.symbols(symbols).spec(spec)]))]))
        return _Expression(store, self.flat).object(transaction)

    def _written(self, entry: Any, adjacency: Any) -> Writer:
        """An entry as a spec inserts it, written through the `Mutations` builders: its links set to what they refer to,
        then its properties, each read through its visitor."""
        relation = adjacency.relation
        parts = [_part_link(link, self._link_to(_linked_as_held(entry, link)))
                 for link in relation.entry.links if link != adjacency.me]
        for name, prop in relation.entry.properties.items():
            value = _held_by(self.store, getattr(entry, name), prop.schema)
            if value is not None:
                parts.append(_part_property(name, value))
        return _entry_of(parts)

    def _link_to(self, target: Any) -> Writer:
        """What an entry links, as a link set refers to it: a symbol, or the path of an object the document does not
        hold, a parameter reference standing in its place (CAP-312) as itself."""
        from . import Paths

        number = self._numbers.get(id(target))
        if number is not None:
            return _to_symbol(str(number))
        if Proxies._is_parameter(target):
            return _to_parameter(target)
        if isinstance(target, Proxies._ObjectData) and Proxies._counted(target):
            raise ValueError(f"a document refers to a counted {self.store.name_of(target.as_schema())!r} it does not "
                             "hold: a counted object has no identity beyond the document that writes it")
        return _to_path(Paths.of(target, self.store))  # an object's, or a schema object's, which an extension's relation links


_READS = itertools.count(1)  # documents read with no uid of their own, each keyed afresh


def _read_document(store: Any, schema: Schemas.OfObject.Data, plain: PlainData) -> Any:
    """Reads a document (`_Document`): executes its transaction, within the store's open one, else as a transaction of
    its own, and gives its root, the object its symbol `"0"` binds. A document with no uid is keyed afresh
    by each read, so that reading it gives new counted objects (object identity 55 in [CAP-118: singletons, owned and counted objects](mbse:mbse-basis/docs/capabilities/CAP-118.md#decided))."""
    from . import Transactions

    schema = Proxies._deref(schema)  # a path names its schema
    if not isinstance(schema, Schemas.OfObject.Data):
        raise TypeError(f"the root schema must be an object schema, got {type(schema).__name__}")
    if not schema.ref:
        raise TypeError("the root schema must be a reference object schema")
    if not isinstance(plain, dict):
        raise DecodeError("expected a document, a transaction's expression", path="$")
    if "uid" not in plain and isinstance(plain.get("mutations"), list) and len(plain["mutations"]) == 1 \
            and isinstance(plain["mutations"][0], dict) and isinstance(plain["mutations"][0].get("upsert"), dict):
        plain = {**plain, "mutations": [{"upsert": {**plain["mutations"][0]["upsert"], "key": f"\0{next(_READS)}"}}]}
    transaction = FromPlain(store).Transaction(plain)
    with store._joined():  # what it writes, kept only where its root is what is asked for: else, the transaction aborts
        frames = Transactions._execute(store, transaction)
        if len(frames) != 1 or "0" not in frames[0]:
            raise DecodeError("a document binds its root, the symbol '0', in one frame", path="$")
        root = frames[0]["0"]
        if not Schemas.is_a(root.as_schema(), schema):
            raise TypeError(f"the document's root is a {store.name_of(root.as_schema())!r}, not an instance of the given "
                            "schema")
    return root


class _StoreSnapshot:
    """A store's snapshot: two transactions (object identity 45, 101 in [CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md#decided); Store overhaul, 4f-4), each one
    upsert, the first of its schemas, the second of its data, so that a schema the store held before is extended when
    the first commits, before the second's data uses it. The first's symbols are its schemas with a name of their own,
    each a symbol of its meta-schema, found by its name (86); the second's, every object its singletons reach, and what
    the entries of an extension's relations linking its schemas reach. A schema the store was made holding is a symbol
    only to write the entries of an extension's relations it holds. Each symbol's spec gives its properties and its named
    adjacencies' entries, each entry once, from the first symbol that holds it; a schema object with no name of its own
    is defined where it is linked; an object neither transaction holds is referred to by its path."""

    def __init__(self, store: Any) -> None:
        from . import Builders

        if not isinstance(store, Builders.Store):
            raise TypeError("a snapshot is of a Builders.Store, which holds its schemas and its modules")
        self.store, self._B, self._names = store, Builders, _Values(store)
        self._numbers: dict[int, int] = {}  # each object the transaction being written holds, by id: its symbol
        self._written: dict[Hashable, int] = {}  # each entry written, by what tells it apart: how often

    def _reader(self, value: Any) -> Any:
        """A visitor of a schema object: its builder, read-only."""
        return self._B._builder_for(value)(value, False, self.store)

    @staticmethod
    def _original(visitor: Any) -> Any:
        return getattr(visitor, "_original", visitor)

    def _target(self, entry: Any, link: str, where: str) -> Any:
        """The object an entry links at `link`, as a visitor; a schema object the store does not hold is refused: there
        are no foreign schemas."""
        target = getattr(entry, link)
        if isinstance(target, self._B._Link):
            target = target._target()
        elif self._B._builder_for(target) is not None:
            target = self._reader(target)
        held = getattr(target, "_original", None)
        if held is not None and not self.store.holds(held):
            shown = getattr(held, "name", None) or type(held).__name__
            raise ValueError(f"{where} links {shown}, a schema the store does not hold: there are no foreign schemas")
        return target

    def _where(self, visitor: Any, adjacency: Any) -> str:
        """Where an entry is, in a message: the object whose adjacency holds it, and its relation."""
        steps = self.store._path(visitor._original) if self._schema(visitor) else None
        shown = ".".join(name for _, name in steps) if steps else self.store.name_of(visitor.as_schema())
        return f"{shown}, {adjacency.relation.name},"

    def _schema(self, visitor: Any) -> bool:
        return not isinstance(visitor, Proxies._ObjectData)

    def _entries(self, visitor: Any) -> list[tuple[str, Any, list[Any]]]:
        """Each named adjacency of an object that holds entries, with them: data's in the order written (`_sorted`), a
        schema object's as held."""
        out = []
        for name, adjacency in visitor.as_schema().adjacencies.items():
            entries = list(getattr(visitor, name))
            if entries and not self._schema(visitor):
                rows = [{n: _value(getattr(e, n), p.schema, self._names)[1]
                         for n, p in adjacency.relation.entry.properties.items()} for e in entries]
                entries = _sorted(adjacency, entries, rows)
            if entries:
                out.append((name, adjacency, entries))
        return out

    def _key(self, visitor: Any, adjacency: Any, entry: Any) -> Hashable:
        """What tells an entry apart, whichever end it is read from: its relation, what it links, its properties."""
        relation = adjacency.relation
        where = self._where(visitor, adjacency)
        links = tuple(sorted((link, self._identity(visitor if link == adjacency.me else self._target(entry, link, where)))
                             for link in relation.entry.links))
        values = tuple((n, repr(_value(getattr(entry, n), p.schema, self._names)[1])) for n, p in relation.entry.properties.items())
        return id(relation), links, values

    def _identity(self, target: Any) -> Hashable:
        """What tells apart what an entry links: the object, or the parameter a parameter reference in its place
        designates (CAP-312)."""
        parameter = Proxies._parameter_in(target)
        return id(self._original(target)) if parameter is None else Proxies._link_key(parameter)

    def _fresh(self, visitor: Any, adjacency: Any, entries: list[Any]) -> list[Any]:
        """The entries not written yet from another end, each counted written."""
        fresh, seen = [], {}
        for entry in entries:
            key = self._key(visitor, adjacency, entry)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > self._written.get(key, 0):
                fresh.append(entry)
        for key, count in seen.items():
            self._written[key] = max(self._written.get(key, 0), count)
        return fresh

    def _refer(self, target: Any) -> Writer:
        """What an entry links, as a link set refers to it: a symbol, a path, or, a schema object with no name of its
        own, its definition where it is linked."""
        from . import Paths

        parameter = Proxies._parameter_in(target)
        if parameter is not None:  # in the place of the object it links (CAP-312)
            return _to_parameter(Proxies._durable(parameter))
        number = self._numbers.get(id(self._original(target)))
        if number is not None:
            return _to_symbol(str(number))
        original = target._original  # not a symbol: a schema object, as every object the snapshot reaches is one
        if self._B._named(original) or self.store.framework(original):
            return _to_path(Paths.of(original, self.store))
        return _to_definition(self.store.name_of(target.as_schema()), self._members(target, None))

    def _members(self, visitor: Any, wanted: Any) -> list[Writer]:
        """What a spec gives of an object, as clauses written through the `Mutations` builders: its properties set, a
        pattern's spec among them, each read through its visitor, then its named adjacencies' entries not yet written;
        `wanted` chooses the entries an extension's relations add (a schema the store was made holding)."""
        store = self.store
        framework = self._schema(visitor) and store.framework(visitor._original)
        clauses = [_clause_property(prop.as_schema().name, _held_by(store, prop, prop.as_schema().schema))
                   for prop in visitor.as_properties if not framework or prop.as_schema().name == "name"]
        if self._schema(visitor) and isinstance(visitor._original, self._B._ModuleData) and visitor._original.name is None:
            clauses.insert(0, _clause_property("name", None))  # the root module: no name
        for name, adjacency, entries in self._entries(visitor):
            relation = adjacency.relation
            if framework and store.framework(relation):
                continue  # the store's own, between its own schemas: never written
            others = [link for link in relation.entry.links if link != adjacency.me]
            where = self._where(visitor, adjacency)
            kept = [entry for entry in entries
                    if wanted is None or wanted(self._target(entry, others[0], where))]
            written = []
            for entry in self._fresh(visitor, adjacency, kept):
                parts = [_part_link(link, self._refer(self._target(entry, link, where))) for link in others]
                for n, prop in relation.entry.properties.items():
                    value = _held_by(store, getattr(entry, n), prop.schema)
                    if value is not None:
                        parts.append(_part_property(n, value))
                written.append(_entry_of(parts))
            if written:
                clauses.append(_clause_adjacency(name, "insert", written))
        return clauses

    def _transaction(self, symbols: list[tuple[Any, Any]]) -> PlainData:
        """One transaction of one upsert over `symbols`, each an object and which of its entries the spec writes."""
        self._numbers = {id(self._original(v)): n for n, (v, _) in enumerate(symbols)}
        items = []
        for number, (visitor, wanted) in enumerate(symbols):
            clauses = self._members(visitor, wanted)
            if clauses:
                items.append(_spec_item([(str(number), clauses)]))
        held = {str(n): v.as_schema() for n, (v, _) in enumerate(symbols)}
        store = self.store
        spec = _spec_of(store, items) if items else None
        transaction = store.Mutations.OfTransaction(lambda t: t.mutations([lambda mu: mu.upsert(lambda u: u.exists([
            lambda p: p.symbols(held) if spec is None else p.symbols(held).spec(spec)]))]))
        return _Expression(store).object(transaction)

    def run(self) -> list[PlainData]:
        store = self.store
        held_in: list[Any] = [store.module()]  # the root module, then what each module holds, in order, nested
        met = {id(store.module())}

        def visit(module: Any) -> None:
            for held in module.schemas.values():
                if id(held) not in met and not store.framework(held):
                    met.add(id(held))
                    held_in.append(held)
                    if isinstance(held, self._B._ModuleData):
                        visit(held)

        visit(store.module())
        held_in += [store.registered(name) for name in store.names()  # a schema no module holds: none, as built
                    if id(store.registered(name)) not in met and not store.framework(store.registered(name))]
        schemas = [self._reader(held) for held in held_in]
        framework = [self._reader(held) for held in store._objects.values()
                     if store.framework(held) and self._B._named(held)]
        is_data = lambda target: not self._schema(target)  # noqa: E731
        ours = lambda target: not is_data(target) and not store.framework(target._original)  # noqa: E731
        extending = [(v, lambda t: not is_data(t)) for v in framework if any(self._linked(v, False))]
        first = self._transaction([(v, ours if isinstance(v._original, self._B._ModuleData) else lambda t: not is_data(t))
                                   for v in schemas] + extending)
        reached: list[Any] = []
        met: set[int] = set()

        def reach(value: Any) -> None:
            if id(value) not in met:
                met.add(id(value))
                reached.append(value)

        for singleton in store._singletons.values():
            reach(singleton)
        holders = [v for v in (*schemas, *framework) if any(self._linked(v, True))]
        for visitor in holders:
            for target in self._linked(visitor, True):
                reach(target)
        position = 0
        while position < len(reached):
            for _, adjacency, entries in self._entries(reached[position]):
                for entry in entries:
                    for link in adjacency.relation.entry.links:
                        if link != adjacency.me:
                            target = self._target(entry, link, self._where(reached[position], adjacency))
                            if is_data(target):
                                reach(target)
            position += 1
        second = self._transaction([(v, None) for v in reached] + [(v, is_data) for v in holders])
        return [first, second]

    def _linked(self, visitor: Any, data: bool) -> Iterator[Any]:
        """What a schema object's entries of an extension's relations link: data (`data`), or schema objects."""
        for _, adjacency, entries in self._entries(visitor):
            if self.store.framework(adjacency.relation):
                continue
            for entry in entries:
                for link in adjacency.relation.entry.links:
                    if link != adjacency.me:
                        target = self._target(entry, link, self._where(visitor, adjacency))
                        if self._schema(target) != data:
                            yield target


_SNAPSHOTS = itertools.count(1)  # snapshots read, each keyed afresh


def _read_snapshot(store: Any, transactions: PlainData, ignored: list[dict[str, str]] | None) -> list[Any]:
    """Reads a store's snapshot (`_StoreSnapshot`): executes each transaction in order, each a transaction of its own, or
    within the one open, and gives the objects the last binds, its data, which the caller holds. What needs an
    extension the store lacks, a member of a schema it was made holding, is ignored, and added to `ignored`, where
    given (Store overhaul, Decided, 19)."""
    from . import Builders, Transactions

    if not isinstance(store, Builders.Store):
        raise TypeError("a snapshot is read into a Builders.Store, which holds its schemas and its modules")
    if not isinstance(transactions, list):
        raise DecodeError("expected a snapshot, a list of transactions", path="$")
    transactions = json.loads(json.dumps(transactions))  # what an extension the store lacks needs is dropped from a copy
    ignored = [] if ignored is None else ignored  # ignored, kept or not
    bound: list[Any] = []
    store._restoring += 1  # it restores what the store held, its records included: no write of its own (Provenance)
    try:
        for i, plain in enumerate(transactions):
            if isinstance(plain, dict) and isinstance(plain.get("mutations"), list) and len(plain["mutations"]) == 1 \
                    and isinstance(plain["mutations"][0], dict) and isinstance(plain["mutations"][0].get("upsert"), dict):
                plain["mutations"][0]["upsert"]["key"] = f"\0snapshot {next(_SNAPSHOTS)}"
            schema = store.registered("Mutations.OfTransaction")
            transaction = store.Mutations.OfTransaction(lambda t, p=plain, at=(i,): _built(store, t, schema, p, at,
                                                                                            ignored))
            with store._joined():
                frames = Transactions._execute(store, transaction)
            bound = [target for target in frames[0].values() if isinstance(target, Proxies._ObjectData)]
    finally:
        store._restoring -= 1
    return bound


class _Expression:
    """A transaction's expression as the wire carries it, nested (object identity 56 in [CAP-129: journals replayed by execution](mbse:mbse-basis/docs/capabilities/CAP-129.md#decided); Store overhaul,
    4f): an object as a mapping of its properties and its named adjacencies' entries. An entry of a relation of one
    other link and no properties is written as what it links, the peer shorthand; of one other link and one property
    (a name), its adjacency as a mapping of that property to what it links; any other as a mapping of its other links
    and its properties. What it links is nested where it has no path (a term, linked from one place; a schema object
    with no name of its own), tagged with its kind where its link is a kind union, or with its schema's name where
    several schemas fill its link; else referred to by its path, as a `References.OfObject` marked with its schema's
    name, `{"$schema": "References.OfObject", "path": path}`, since a reader cannot tell a reference written bare from an
    object nested in its place. A pattern's spec is written within its symbols' schemas (`_spec_plain`)."""

    def __init__(self, store: Any, flat: bool = False) -> None:
        from . import Builders

        self._store, self._B, self._names = store, Builders, _Values(store, flat)
        self._met: list[Any] = []  # what it nested, each once

    def _reader(self, value: Any) -> Any:
        builder = self._B._builder_for(value)
        return builder(value, False, self._store) if builder is not None else value

    def object(self, visitor: Any) -> dict[str, PlainData]:
        schema = visitor.as_schema()
        pattern = isinstance(getattr(visitor, "_original", None), Schemas.OfPattern.Data)
        out: dict[str, PlainData] = {}
        for prop in visitor.as_properties:
            name = prop.as_schema().name
            out[name] = _spec_plain(self._store, visitor._working.symbols, prop, self._names) if pattern and name == "spec" else \
                _value(prop, prop.as_schema().schema, self._names)[1]
        for name, adjacency in schema.adjacencies.items():
            entries = list(getattr(visitor, name))
            if entries:
                out[name] = self._entries(entries, adjacency)
        return out

    def _entries(self, entries: list[Any], adjacency: Any) -> PlainData:
        relation, me = adjacency.relation, adjacency.me
        others = [link for link in relation.entry.links if link != me]
        props = list(relation.entry.properties.items())
        if len(others) == 1 and not props:
            return [self._linked(entry, relation, others[0]) for entry in entries]
        if len(others) == 1 and len(props) == 1:  # keyed by a name: no relation the expressions link has another key
            return {getattr(entry, props[0][0]).get(): self._linked(entry, relation, others[0]) for entry in entries}
        written = []
        for entry in entries:
            out: dict[str, PlainData] = {link: self._linked(entry, relation, link) for link in others}
            for name, prop in props:
                present, plain = _value(getattr(entry, name), prop.schema, self._names)
                if present:
                    out[name] = plain
            written.append(out)
        return written

    def _linked(self, entry: Any, relation: Any, link: str) -> PlainData:
        target = getattr(entry, link)
        parameter = Proxies._parameter_in(target)
        if parameter is not None:  # in the place of the object it links (CAP-312)
            return _marked(self._store, parameter)
        if self._B._builder_for(target) is not None:
            target = self._reader(target)
        elif isinstance(target, self._B._Link):
            target = target._target()
        if not isinstance(target, Proxies._ObjectData):  # data an expression links is its terms, each nested
            steps = self._store._path(target._original)
            if steps is not None:
                return {SCHEMA: REFERENCE, "path": _schema_path(steps)}
        held = getattr(target, "_original", target)
        if any(met is held for met in self._met):
            raise ValueError("an expression links one of its terms from two places: it is written as a tree")
        self._met.append(held)
        body, own = self.object(target), target.as_schema()
        kinds = Proxies._link_kinds(relation, link)
        if kinds is not None:
            return {next(name for name, kind in kinds.items() if Schemas.is_a(own, kind)): body}
        return body if len(_fillers(self._store, relation, link)) == 1 else {self._store.name_of(own): body}


def _built(store: Any, visitor: Any, schema: Any, body: PlainData, where: tuple,
           ignored: list[dict[str, str]] | None = None) -> Any:
    """Builds, through `visitor`, the object an expression's nested form gives (`_Expression`)."""
    if not isinstance(body, dict):
        raise DecodeError(f"expected an object of {schema.name}, a mapping of its members", path=path(*where))
    pattern = schema is store.registered("Schemas.OfPattern")
    for name, value in body.items():
        at = (*where, name)
        if name == "spec" and pattern:
            continue  # read within its symbols' schemas, once they are read
        if name in schema.properties:
            _set(visitor, name, _decode(schema.properties[name].schema, value, at, store))
        elif name in schema.adjacencies:
            getattr(visitor, name)(_given(store, schema.adjacencies[name], value, at, ignored))
        else:
            raise DecodeError(f"{name!r} is not a member of {schema.name}", path=path(*at))
    if "spec" in body and pattern:
        _checked_spec(store, visitor._working.symbols, body["spec"], (*where, "spec"), ignored)
        visitor.spec(_spec_value(store, _spec_read(store, visitor._working.symbols, body["spec"], (*where, "spec"))))
    return visitor


_SPEC = "expected a spec's mutations: as_property {name, mutations}, as_adjacency {name, mutations}, an entry {mutations}"


def _checked_spec(store: Any, symbols: dict[str, Any], spec: PlainData, where: tuple,
                  ignored: list[dict[str, str]] | None = None) -> None:
    """Checks a spec read from the wire before anything is written, so that a document refused writes nothing and says
    where: each symbol the pattern's, each member its object's schema's, each value decoded against its schema."""
    from . import Transactions

    if not isinstance(spec, list):
        raise DecodeError("expected a list of what holds of a frame, by symbol", path=path(*where))
    for i, item in enumerate(spec):
        if not isinstance(item, dict):
            raise DecodeError("expected a mapping of symbols to their objects' mutations", path=path(*where, i))
        for symbol, members in item.items():
            held = symbols.get(symbol)
            if held is None:
                raise DecodeError(f"{symbol!r} is not a symbol of the pattern", path=path(*where, i, symbol))
            try:  # its own schema, or that of the object its reference designates (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))
                schema = Transactions._recorded_schema(store, symbol, held)
            except (TypeError, LookupError) as error:
                raise DecodeError(str(error), path=path(*where, i, symbol)) from None
            _checked_members(store, schema, members, (*where, i, symbol), symbols, ignored)


def _checked_members(store: Any, schema: Any, members: PlainData, where: tuple, symbols: dict[str, Any],
                     ignored: list[dict[str, str]] | None = None) -> None:
    """Checks what a spec gives of an object of `schema` (`_checked_spec`): a fault in its shape is reported where it is
    found, as what a spec's mutations are. A member a schema the store was made holding lacks, which an extension the
    store lacks gives, is dropped and added to `ignored`, where given (Store overhaul, Decided, 19)."""
    dropped: list[int] = []
    for j, member in enumerate(members if isinstance(members, list) else [None]):
        at = (*where, j)
        if not isinstance(member, dict) or len(member) != 1:
            raise DecodeError(_SPEC, path=path(*at))
        ((kind, body),) = member.items()
        try:
            name, verbs = body["name"], body["mutations"]
            if kind == "as_property" and name in schema.properties:
                _checked_values(store, schema.properties[name].schema, verbs, (*at, kind, "mutations"))
            elif kind == "as_adjacency" and name in schema.adjacencies:
                relation = schema.adjacencies[name].relation
                for k, verb in enumerate(verbs):
                    ((verb_kind, verb_body),) = verb.items()
                    if verb_kind not in ("insert", "remove", "clear"):
                        raise KeyError(verb_kind)
                    for e, entry in enumerate([] if verb_kind == "clear" else verb_body["entries"]):  # clear: none
                        entry["mutations"] = [item for m, item in enumerate(entry["mutations"]) if _checked_entry(
                            store, name, relation, item, (*at, kind, "mutations", k, verb_kind, "entries", e, "mutations",
                                                          m), symbols, ignored)]
            elif ignored is not None and store.framework(schema):
                ignored.append({"path": path(*at, kind), "reason": f"{schema.name} has no {kind[3:]} {name!r}"})
                dropped.append(j)
            else:
                raise DecodeError(f"{schema.name} has no {kind[3:]} {name!r}", path=path(*at, kind))
        except (AttributeError, KeyError, TypeError):
            raise DecodeError(_SPEC, path=path(*at)) from None
    for j in reversed(dropped):
        del members[j]


def _checked_values(store: Any, schema: Any, verbs: list[Any], where: tuple) -> None:
    for k, verb in enumerate(verbs):
        if "set" in verb:
            _decode(schema, verb["set"]["value"], (*where, k, "set", "value"), store)


def _checked_entry(store: Any, adjacency: str, relation: Any, member: Any, where: tuple, symbols: dict[str, Any],
                   ignored: list[dict[str, str]] | None = None) -> bool:
    """Checks one of an entry's mutations: its property's value, or what its link refers to or defines; whether it is
    kept, a property a relation the store was made holding lacks dropped where `ignored` is given."""
    ((kind, body),) = member.items()
    at = (*where, kind)
    if kind == "as_property" and body["name"] in relation.entry.properties:
        _checked_values(store, relation.entry.properties[body["name"]].schema, body["mutations"], (*at, "mutations"))
    elif kind == "as_link" and body["name"] in relation.entry.links:
        given = body["mutations"][0].get("set", {})
        if "def" in given:
            definition = given["def"]
            _checked_members(store, store.registered(definition["schema"]), definition["mutations"],
                             (*at, "mutations", 0, "set", "def", "mutations"), symbols, ignored)
        elif "symbol" in given.get("reference", {}) and given["reference"]["symbol"] not in symbols:
            raise DecodeError(f"{given['reference']['symbol']!r} is not a symbol of the pattern",
                              path=path(*at, "mutations", 0, "set", "reference", "symbol"))
        elif _is_marked(given.get("reference")):
            _unmarked(store, given["reference"], (*at, "mutations", 0, "set", "reference"))
        elif "path" in given.get("reference", {}):
            _steps(given["reference"]["path"], (*at, "mutations", 0, "set", "reference", "path"))
    elif ignored is not None and kind == "as_property" and store.framework(relation):
        ignored.append({"path": path(*at), "reason": f"an entry of {adjacency!r} has no property {body['name']!r}"})
        return False
    else:
        raise DecodeError(f"an entry of {adjacency!r} has no {kind[3:]} {body['name']!r}", path=path(*at))
    return True


def _given(store: Any, adjacency: Any, plain: PlainData, where: tuple, ignored: list[dict[str, str]] | None = None) -> Any:
    """An adjacency's entries in an expression's nested form, as its builder takes them: what each links, the peer
    shorthand; a mapping by the entry's one property; or each entry's links and properties."""
    relation, me = adjacency.relation, adjacency.me
    others = [link for link in relation.entry.links if link != me]
    props = list(relation.entry.properties.items())
    if len(others) == 1 and not props:
        if not isinstance(plain, list):
            raise DecodeError("expected a list of what the entries link", path=path(*where))
        return [_item(store, relation, others[0], item, (*where, i), ignored) for i, item in enumerate(plain)]
    if len(others) == 1 and len(props) == 1:
        if not isinstance(plain, dict):
            raise DecodeError(f"expected a mapping of each entry's {props[0][0]} to what it links", path=path(*where))
        return {key: _item(store, relation, others[0], item, (*where, key), ignored) for key, item in plain.items()}
    if not isinstance(plain, list):
        raise DecodeError("expected a list of entries", path=path(*where))

    def entry(item: PlainData, at: tuple) -> Any:
        if not isinstance(item, dict):
            raise DecodeError("expected an entry, a mapping of its links and properties", path=path(*at))

        def build(e: Any) -> Any:
            for name, value in item.items():
                if name in others:
                    getattr(e, name)(_item(store, relation, name, value, (*at, name), ignored))
                elif name in relation.entry.properties:
                    _set(e, name, _decode(relation.entry.properties[name].schema, value, (*at, name), store))
                else:
                    raise DecodeError(f"{name!r} is not a link or property of the entry", path=path(*at, name))
            return e

        return build

    return [entry(item, (*where, i)) for i, item in enumerate(plain)]


def _fillers(store: Any, relation: Any, link: str) -> list[str]:
    """The names of the schemas of what `link` may link: the reference object schema it declares, else each object schema
    that declares an adjacency to `relation` through it."""
    declared = relation.entry.links[link].schema
    if isinstance(declared, Schemas.OfObject.Data) and declared.ref:
        return [store.name_of(declared)]
    return store._filling(relation, link)


def _item(store: Any, relation: Any, link: str, plain: PlainData, where: tuple,
          ignored: list[dict[str, str]] | None = None) -> Any:
    """What an entry links, in an expression's nested form: the object a path names, or a callback defining one where it
    is linked, through its kind where the link is a kind union; where several schemas fill the link, the schema object
    its tag names, built."""
    if _is_marked(plain):  # a parameter reference in the place of the object it links (CAP-312)
        return _unmarked(store, plain, where)
    if isinstance(plain, dict) and plain.get(SCHEMA) == REFERENCE and set(plain) == {SCHEMA, "path"}:
        found = _by_path(store, plain["path"], (*where, "path"))  # a reference, marked: an object nested has no `$schema`
        if found is None:
            raise DecodeError("no object at this path", path=path(*where, "path"))
        return found
    kinds = Proxies._link_kinds(relation, link)
    if kinds is None:
        names = _fillers(store, relation, link)
        if len(names) == 1:
            linked = store.registered(names[0])
            return lambda e: getattr(e, link)(lambda x: _built(store, x, linked, plain, where, ignored))
        if not isinstance(plain, dict) or len(plain) != 1 or next(iter(plain)) not in names:
            raise DecodeError(f"expected an object of one of {', '.join(names)}, as {{schema: object}}",
                              path=path(*where))
        ((name, body),) = plain.items()
        builder = store._meta_builder(name)  # several schemas fill the link: schema objects', which it links built
        return _built(store, builder, store.registered(name), body, (*where, name), ignored).create()
    if not isinstance(plain, dict) or len(plain) != 1 or next(iter(plain)) not in kinds:
        raise DecodeError(f"expected one of the kinds {', '.join(kinds)}, as {{kind: object}}", path=path(*where))
    ((kind, body),) = plain.items()
    return lambda e: getattr(e, kind)(lambda x: _built(store, x, kinds[kind], body, (*where, kind), ignored))


# --- Entry points ---


class ToPlain:
    """Serializes values to plain data, naming the schemas of objects in `store`: `ToPlain(store)(schema, value)`
    dispatches on the schema's kind. `flat=True` writes a dense container of several int indices flat, with its
    shape, rather than as nested arrays; reading takes either."""

    def __init__(self, store: Visitors.OfStore, flat: bool = False):
        self._store, self._flat = store, flat

    def __call__(self, schema: Schemas.OfAny.Data, value: Any) -> PlainData:
        schema = Proxies._deref(schema)  # a path names its schema
        if isinstance(schema, Schemas.OfScalar.Data):
            return self.OfScalar(schema, value)
        if isinstance(schema, Schemas.OfObject.Data) and schema.ref:
            return self.OfObject(schema, value)
        if isinstance(schema, _VALUES):
            return self.Value(schema, value)
        raise NotImplementedError(f"{type(schema).__name__} is not supported by Plain yet")

    @staticmethod
    def OfScalar(schema: Schemas.OfScalar.Data, value: Scalar) -> PlainData:
        schema = Proxies._deref(schema)  # a path names its schema
        Schemas._ready(schema)  # its specs, and those of what it links, run first
        return schema.to_plain(value)

    def OfObject(self, schema: Schemas.OfObject.Data, value: Readers.OfObject, uid: str | None = None) -> PlainData:
        """A document of `value` alone (`_Document`): what it links, by path; a counted object it links is refused."""
        Schemas._ready(Proxies._deref(schema))  # its specs, and those of what it links, run first
        return _Document(self._store, self._flat).run(schema, value, False, uid)

    def Reachable(self, schema: Schemas.OfObject.Data, value: Readers.OfObject, uid: str | None = None) -> PlainData:
        """A document of `value` and the counted objects reachable from it (`_Document`; object identity 51 in [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md#decided)):
        one transaction, under `uid` where given."""
        Schemas._ready(Proxies._deref(schema))  # its specs, and those of what it links, run first
        return _Document(self._store, self._flat).run(schema, value, True, uid)

    def Snapshot(self) -> list[PlainData]:
        """The store's snapshot (`_StoreSnapshot`): two transactions, its schemas, then its data ([CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md))
        ."""
        return _StoreSnapshot(self._store).run()

    def Transaction(self, transaction: Any) -> PlainData:
        """A transaction's expression, as the wire carries it (`_Expression`): a journal is a list of them."""
        return _Expression(self._store).object(transaction)

    def Value(self, schema: Schemas.OfAny.Data, value: Any) -> PlainData:
        """A standalone value as plain data, written as a property holding it writes it: a value object, union value,
        intersection value or container of `schema`, read through its visitor, or a value of any schema (`OfAny`), of a
        registered schema or a scalar."""
        schema = Proxies._deref(schema)  # a path names its schema
        Schemas._ready(schema)  # its specs, and those of what it links, run first
        held = schema
        if not isinstance(held, Schemas.OfAny.Value):
            own = value.as_schema()
            if not Proxies._refines(own, held):
                raise TypeError(f"value is a {own.name!r}, not an instance of the given schema")
        return _any(_Held(value), schema, _Values(self._store, self._flat))[1]


class FromPlain:
    """Deserializes plain data, building objects in `store`: `FromPlain(store)(schema, plain)` dispatches on the
    schema's kind."""

    def __init__(self, store: Visitors.OfStore):
        self._store = store

    def __call__(self, schema: Schemas.OfAny.Data, plain: PlainData) -> Any:
        schema = Proxies._deref(schema)  # a path names its schema
        if isinstance(schema, Schemas.OfScalar.Data):
            return self.OfScalar(schema, plain)
        if isinstance(schema, Schemas.OfObject.Data) and schema.ref:
            return self.OfObject(schema, plain)
        if isinstance(schema, _VALUES):
            return self.Value(schema, plain)
        raise NotImplementedError(f"{type(schema).__name__} is not supported by Plain yet")

    @staticmethod
    def OfScalar(schema: Schemas.OfScalar.Data, plain: PlainData) -> Scalar:
        schema = Proxies._deref(schema)  # a path names its schema
        Schemas._ready(schema)  # its specs, and those of what it links, run first
        try:
            return schema.from_plain(plain)
        except DecodeError as error:
            raise error.at("$") from None

    def OfObject(self, schema: Schemas.OfObject.Data, plain: PlainData) -> Any:
        """Reads a document, executing its transaction, and gives its root (`_read_document`)."""
        Schemas._ready(Proxies._deref(schema))  # its specs, and those of what it links, run first
        return Proxies._given_out(self._store, _read_document(self._store, schema, plain))

    def Reachable(self, schema: Schemas.OfObject.Data, plain: PlainData) -> Any:
        Schemas._ready(Proxies._deref(schema))  # its specs, and those of what it links, run first
        return Proxies._given_out(self._store, _read_document(self._store, schema, plain))

    def Snapshot(self, snapshot: PlainData, ignored: list[dict[str, str]] | None = None) -> list[Any]:
        """Reads a store's snapshot, executing its transactions (`_read_snapshot`); returns its data, the objects its last
        transaction binds, in order, which the caller holds (a store holds its data objects weakly). A member whose
        meaning needs an extension the store lacks is ignored, and added to `ignored`, where given: its path and why."""
        return [Proxies._given_out(self._store, read) for read in _read_snapshot(self._store, snapshot, ignored)]

    def Transaction(self, plain: PlainData) -> Any:
        """A transaction's expression, read from the form `ToPlain(store).Transaction` writes and built through the
        store's builders, as a program builds one; `store.transaction(...)` executes it."""
        schema = self._store.registered("Mutations.OfTransaction")
        return self._store.Mutations.OfTransaction(lambda t: _built(self._store, t, schema, plain, ()))

    def Value(self, schema: Schemas.OfAny.Data, plain: PlainData) -> Any:
        """A standalone value, read from the plain form `ToPlain(store).Value` writes and built through the store's
        builder of its schema, whether or not the store registers it by name, so that what the writer writes, the
        reader reads ([CAP-333: any value built-in serialization writes, it reads](mbse:mbse-basis/docs/capabilities/README.md#CAP-333)); a scalar as itself."""
        schema = Proxies._deref(schema)  # a path names its schema
        Schemas._ready(schema)  # its specs, and those of what it links, run first
        decoded = _decode(schema, plain, (), self._store)
        if isinstance(decoded, (_Record, _Elements)):
            decoded = _Assigned(decoded.schema, decoded, self._store)  # built by its schema, which may have no name
        return decoded.make() if isinstance(decoded, _Assigned) else decoded


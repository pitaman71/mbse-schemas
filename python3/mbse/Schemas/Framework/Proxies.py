"""Proxies: the dynamic implementation.

Programs using proxies skip code generation. A store, `OfStore()`, holds schemas and the proxies built with them (see
`Stores`): `store.register(schema)` makes a schema available, under its name, and `store.<Name>(optional instance)` (or
`store.builder(name, instance)`) returns a builder for it. Instances (`Proxies.OfObject.Data`) are `Visitable`, not
visitors: they expose their properties as read-only attributes and write themselves into a visitor on `accept`.
Builders (`Proxies.OfObject.Builder`) implement `Visitors.OfObject`, like every builder.

A store holds its singletons, created when their schemas are registered (`store.singleton(global_name)`), and through
them its data (see `Stores`); an object nothing reachable from a singleton links is the program's to keep. A relation's
entries live on the objects they link, so they go with them. Adding an entry equal to an existing one is elided where
the relation has a `unique` clause; an open relation's entries are a list from each end, equal entries kept. An
object of one store cannot be linked to, or be a builder's source in, another. An adjacency is a member named after it,
the tuple of its entries in the order they were added (`contact.phones`), with `project(name)`, each entry's link or
property, and `at(key)`, the entry with a key its relation declares; an entry is shared by the objects it links,
and its links and properties are read-only attributes (`entry.phone`, `entry.label`), so that code reads proxies as it
reads generated classes.

A property whose schema is an `OfObject` holds a value object: a read-only record with no identity
(`Proxies.OfObject.Record`), read with attributes like an instance and set with a Spec, e.g.
`.reach(lambda r: r.number('+44'))`. Union and intersection values are records too, whose properties are the union's
branches or the intersection's parts, by name: `.reach(lambda u: u.phone(lambda p: p.number('+44')))` sets the branch
`phone`, read back as `card.reach.phone.number`, and setting one branch clears any other. An intersection value holds
each of its parts, set and read the same way (`card.meta.stamp.updated`).

A property whose schema is an `OfIndexed` holds a list, read as a tuple and set with a list of items, each a value, a
value object or an item's Spec (`.tags(['a', 'b'])`), or with a Spec that receives the list's builder, a
`Visitors.OfIndexed` starting from the items set. The value objects in a list belong to the list's owner. A keyed list
is read as a read-only mapping (`Proxies.OfIndexed.Map`) and set with a mapping or `(key, value)` pairs.

The properties of an object, a value object or an entry that its schema does not declare, kept when reading open-world
data, are read with `Proxies.undeclared(value)`, a read-only mapping from name to plain value, and set through a
builder's `undeclared(callback)`. A name its schema declares, or one starting with `$`, is refused when the builder is
finalized.
"""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Callable, Hashable, Iterator, Mapping
from types import MappingProxyType
from typing import Any, Generic, TypeVar

from . import Errors, Schemas, Stores, Visitors
from .Visitors import Native

__all__ = ["OfStore", "store_of", "undeclared", "OfObject", "OfEntry", "OfAdjacency", "OfIndexed"]

ObjectSchema = Schemas.OfObject.Data
RelationSchema = Schemas.OfRelation.Data


# --- Stores ---

class OfStore(Stores.Catalog):
    """A store of proxies: schemas by name, and the instance of each singleton schema registered, created with it.
    `store.<Name>(optional instance)` is `store.builder(name, instance)`; use `builder` for names that are not
    identifiers, or that a method's name shadows."""

    def __init__(self) -> None:
        super().__init__()
        for schema in Stores.META:
            self.register(schema)

    def register(self, schema: ObjectSchema | RelationSchema) -> None:
        """Registers a schema under its name; a singleton schema's instance is created with it."""
        global_name = schema.singleton if isinstance(schema, ObjectSchema) else None
        if global_name is not None and global_name in self._singletons:
            raise ValueError(f"singleton {global_name!r} is already registered")
        super().register(schema)
        if global_name is not None:
            self._singletons[global_name] = _ObjectData(self, schema, schema.name)

    def builder(self, name: str, instance: Any = None) -> _ObjectBuilder:
        return _ObjectBuilder(self, self.schema(name), name, instance)

    def member(self, instance: Any, name: str) -> Any:
        """The value an instance or value object holds in its property `name`."""
        return _read(instance, name)

    def __getattr__(self, name: str) -> Callable[..., _ObjectBuilder]:
        if name.startswith("_"):
            raise AttributeError(name)
        schema = self.schema(name)
        return lambda instance=None: _ObjectBuilder(self, schema, name, instance)

    def _filled(self, relation: RelationSchema, link: str) -> str:
        """The name of the one object schema that declares an adjacency to `relation` via `link`."""
        names = self._filling(relation, link)
        if len(names) != 1:
            raise TypeError(f"expected exactly one object schema filling link {link!r}, found {names}")
        return names[0]


def _store_of(value: Any) -> OfStore | None:
    """The store a proxy belongs to; a value object's is its owner's, and one not yet placed has none."""
    while isinstance(value, _RecordData):
        value = object.__getattribute__(value, "_owner")
    return object.__getattribute__(value, "_store") if isinstance(value, _ObjectData) else None


def store_of(value: Any) -> OfStore:
    """The store a proxy, or a value object placed in one, belongs to."""
    store = _store_of(value)
    if store is None:
        raise TypeError("the value does not belong to a store")
    return store


def _same_store(store: OfStore | None, value: Any) -> None:
    held = _store_of(value)
    if store is not None and held is not None and held is not store:
        raise TypeError("the object belongs to another store")


# --- Relation entries ---


def _native_key(value: Any) -> Hashable:
    """Equality key per EQUALITY.md: distinct native types never compare equal; floats compare by bit pattern; a value
    object by its schema and properties, whatever its identity, and a generated value object (a dataclass instance,
    mbse-codegen-python's) by its class and the fields it has set."""
    if isinstance(value, _RecordData):
        values = object.__getattribute__(value, "_values")
        return ("object", id(value._schema), tuple(sorted((n, _native_key(v)) for n, v in values.items())),
                Visitors.wire_key(value._undeclared))
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        held = ((f.name, getattr(value, f.name)) for f in dataclasses.fields(value))
        return ("object", id(type(value)), tuple(sorted((n, _native_key(v)) for n, v in held if v is not None)))
    if isinstance(value, _Map):
        return ("map", frozenset((_native_key(k), _native_key(v)) for k, v in value.items()))
    if isinstance(value, (tuple, list)):
        return ("list", tuple(_native_key(item) for item in value))
    if value is None or isinstance(value, (dict, Visitors.Number)):  # plain data, held for a type this cannot read
        return ("plain", Visitors.wire_key(value))
    if type(value) not in (int, float, str, bool, bytes):
        raise TypeError(f"an entry property must be a native value, a list, a value object or plain data, got {type(value).__name__}")
    if isinstance(value, float):
        return ("float", value.hex())
    return (type(value).__name__, value)


class _Entry:
    """An entry of a relation, shared by the objects it links: its links and its properties are read-only attributes
    (`entry.phone`, `entry.label`), and a property that is not set reads as None, as an object's does."""

    __slots__ = ("_relation", "_links", "_properties", "_undeclared")

    def __init__(self, relation: RelationSchema, links: Mapping[str, _ObjectData], properties: Mapping[str, Native],
                 undeclared: Mapping[str, Any] | None = None):
        object.__setattr__(self, "_relation", relation)
        object.__setattr__(self, "_links", dict(links))
        object.__setattr__(self, "_properties", dict(properties))
        object.__setattr__(self, "_undeclared", dict(undeclared or {}))

    def __getattr__(self, name: str) -> Any:
        if name in self._links:
            return self._links[name]
        if name in self._properties:
            return self._properties[name]
        if name in self._relation.properties:
            return None  # not set: nothing is mandatory but by a constraint
        raise AttributeError(name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("entries are read-only; use a builder")

    def _key(self) -> Hashable:
        """What the entry is held by: its value in a relation with a `unique` clause, a set, and itself in an open
        relation, a list from each end, which keeps equal entries."""
        if self._relation.open:
            return ("entry", id(self))
        return (
            tuple(sorted((name, id(target)) for name, target in self._links.items())),
            tuple(sorted((name, _native_key(value)) for name, value in self._properties.items())),
            Visitors.wire_key(self._undeclared),
        )


def _table(target: Any, relation_id: int) -> dict[Hashable, _Entry]:
    """The entries of one relation that link `target`, by key: they live on the objects they link."""
    return object.__getattribute__(target, "_adjacent").setdefault(relation_id, {})


def _add_entry(relation: RelationSchema, entry: _Entry) -> None:
    """Adds `entry` to every object it links, unless the relation holds a set and an equal entry is there already."""
    key = entry._key()
    if key in _table(next(iter(entry._links.values())), id(relation)):
        return
    for target in entry._links.values():
        _table(target, id(relation))[key] = entry


def _linking(relation: RelationSchema, link: str, target: Any) -> list[_Entry]:
    """The entries of `relation` that link `target` via `link`, in the order they were added."""
    return [entry for entry in _table(target, id(relation)).values() if entry._links.get(link) is target]


def _discard(relation_id: int, entries: list[_Entry]) -> None:
    for entry in entries:
        key = entry._key()
        for target in entry._links.values():
            _table(target, relation_id).pop(key, None)


def _discard_linking(relation: RelationSchema, link: str, target: Any) -> None:
    _discard(id(relation), _linking(relation, link, target))


def _discard_target(target: Any) -> None:
    """Discards every entry that links `target`, through any link."""
    for relation_id, table in list(object.__getattribute__(target, "_adjacent").items()):
        _discard(relation_id, list(table.values()))


# --- Instances ---


class _ObjectData:
    """A proxy instance. Properties are read-only attributes; one that is not set reads as None."""

    __slots__ = ("_store", "_schema", "_schema_name", "_values", "_undeclared", "_adjacent", "__weakref__")

    def __init__(self, store: OfStore, schema: ObjectSchema, schema_name: str):
        object.__setattr__(self, "_adjacent", {})
        object.__setattr__(self, "_store", store)
        object.__setattr__(self, "_schema", schema)
        object.__setattr__(self, "_schema_name", schema_name)
        object.__setattr__(self, "_values", {})
        object.__setattr__(self, "_undeclared", {})

    def __getattr__(self, name: str) -> Any:
        return _read(self, name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("proxy properties are read-only; use a builder")

    def identity(self) -> Hashable:
        return id(self)

    def schema_name(self) -> str:
        return self._schema_name

    def owner(self) -> None:
        return None

    def accept(self, visitor: Visitors.OfObject) -> None:
        """Writes properties in the schema's declared order, then entries adjacency by adjacency, then the properties
        the schema does not declare."""
        _write_properties(visitor, self._schema, self._values)
        _write_adjacencies(visitor, self, self._schema)
        _write_undeclared(visitor, self._undeclared)


def _write_undeclared(visitor: Any, held: dict[str, Any]) -> None:
    if held:
        visitor.undeclared(lambda out: out.update(copy.deepcopy(held)))


def undeclared(value: Any) -> Mapping[str, Any]:
    """The properties of an instance, a value object or an entry that its schema does not declare: a read-only mapping
    from name to plain value, in the order read."""
    if not isinstance(value, (_ObjectData, _RecordData, _Entry)):
        raise TypeError(f"expected a proxy instance, a value object or an entry, got {type(value).__name__}")
    return MappingProxyType(copy.deepcopy(object.__getattribute__(value, "_undeclared")))


def _checked_undeclared(held: dict[str, Any], declared: Callable[[str], bool]) -> dict[str, Any]:
    """The undeclared properties a builder holds, refusing a name the schema declares or one starting with `$`."""
    for name, value in held.items():
        why = ("it is not a str" if not isinstance(name, str) else
               "a name starting with '$' is the wire format's" if name.startswith("$") else
               "its schema declares it" if declared(name) else
               None if Schemas.is_plain(value) else f"its value is not plain data, got {type(value).__name__}")
        if why is not None:
            raise ValueError(f"{name!r} cannot be an undeclared property: {why}")
    return copy.deepcopy(held)


def _write_adjacencies(visitor: Any, target: Any, schema: ObjectSchema) -> None:
    """Writes the entries linking `target`, adjacency by adjacency; a value object not yet placed has none."""
    for adjacency_name, adjacency in schema.adjacencies.items():
        for entry in _linking(adjacency.relation, adjacency.me, target):
            visitor.adjacency(
                adjacency_name,
                lambda a, entry=entry, adj=adjacency: a.add(lambda e: _write_entry(e, entry, adj)),
            )


def _read(value: Any, name: str) -> Any:
    """A property of an instance or record, or an adjacency's entries, as an attribute; a flat intersection's parts'
    properties too, as its own."""
    values = object.__getattribute__(value, "_values")
    schema = object.__getattribute__(value, "_schema")
    if name in values:
        return _view(values[name], schema.properties[name].type)
    if name in schema.properties:
        return None  # not set: nothing is mandatory but by a constraint
    part = _owning_part(schema, name)
    if part is not None:
        return None if part not in values else _read(values[part], name)
    adjacency = schema.adjacencies.get(name) if isinstance(schema, ObjectSchema) else None
    if adjacency is not None:
        return _Adjacency(_linking(adjacency.relation, adjacency.me, value), adjacency)
    raise AttributeError(name)


class _Adjacency(tuple):  # type: ignore[type-arg]
    """An adjacency as proxies read it: the tuple of its entries, in the order they were added, indexed by position.
    `project(name)` gives each entry's link or property `name`, in order, and `at(key)` the entry with the key its
    relation declares (`Schemas.OfRelation.Data.key`). Names are arguments, so no link or property can collide."""

    _schema: Schemas.OfAdjacency.Data

    def __new__(cls, entries: Any, schema: Schemas.OfAdjacency.Data) -> _Adjacency:
        adjacency = super().__new__(cls, entries)
        adjacency._schema = schema
        return adjacency

    def project(self, name: str) -> tuple[Any, ...]:
        """Each entry's link or property `name`, in order; None for a property an entry does not set."""
        relation = self._schema.relation
        if name not in relation.links and name not in relation.properties:
            raise KeyError(f"{name!r} is not a link or property of the relation")
        return tuple(getattr(entry, name) for entry in self)

    def at(self, key: Any) -> _Entry:
        """The entry whose key is `key`: one value for a key of one link or property, else a tuple of them in
        declaration order. `KeyError` for none, `TypeError` when the relation declares no key from this end."""
        names = self._schema.relation.key(self._schema.me)
        if names is None:
            raise TypeError("the relation declares no key from this end; index by position")
        wanted = key if len(names) > 1 else (key,)
        if not isinstance(wanted, tuple) or len(wanted) != len(names):
            raise KeyError(f"a key of {list(names)} is a tuple of {len(names)} values, got {key!r}")
        links = self._schema.relation.links
        for entry in self:
            held = [getattr(entry, name) for name in names]
            if all(h is v if name in links else h is not None and _native_key(h) == _native_key(v)
                   for name, h, v in zip(names, held, wanted)):  # a target by identity, a value by schema equality
                return entry
        raise KeyError(f"no entry has the key {key!r}")


def _owning_part(schema: Any, name: str) -> str | None:
    """The part of a flat intersection whose object schema declares the property `name`, if any."""
    if not (isinstance(schema, Schemas.OfIntersection.Data) and schema.flat):
        return None
    return next((part.name for part in schema.parts if name in Schemas.structure(part.type).properties), None)


def _flattens(schema: Any) -> bool:
    """Whether values of `schema` read otherwise than they are held: a flat union's, or a list's of such values."""
    schema = Schemas.structure(schema)
    if isinstance(schema, Schemas.OfUnion.Data):
        return schema.flat
    return isinstance(schema, Schemas.OfIndexed.Data) and _flattens(schema.item)


def _view(value: Any, schema: Any) -> Any:
    """A value as code reads it: a flat union's value as its branch's value, in a list too; one holding no branch it
    declares, only undeclared properties, as itself."""
    if not _flattens(schema):
        return value
    schema = Schemas.structure(schema)
    if isinstance(schema, Schemas.OfUnion.Data):
        if not object.__getattribute__(value, "_values"):
            return value
        ((branch, held),) = object.__getattribute__(value, "_values").items()
        return _view(held, schema.properties[branch].type)
    if isinstance(value, _Map):
        return _Map((key, _view(item, schema.item)) for key, item in value.items())
    return tuple(_view(item, schema.item) for item in value)


def _runtime(value: Any) -> Any:
    """What tells a value apart at run time, as `Schemas` tells a flat union's branches apart: a native's type, a list, a
    mapping, or a value object's schema."""
    if isinstance(value, _RecordData):
        return ("schema", id(object.__getattribute__(value, "_schema")))
    if isinstance(value, (list, tuple)):
        return ("list",)
    if isinstance(value, Mapping):
        return ("map",)
    return ("native", type(value))


def _branch(name: str, schema: Schemas.OfUnion.Data, value: Any) -> Schemas.OfUnion.Branch:
    """The branch of a flat union whose type a value has."""
    found = next((b for b in schema.branches if Schemas._runtime(b.type) == _runtime(value)), None)
    if found is None:
        raise TypeError(f"property {name!r}: a {type(value).__name__} is not a value of any branch of the flat union")
    return found


def _write_properties(visitor: Any, schema: ObjectSchema, values: dict[str, Any]) -> None:
    """Writes the values that are set, in the schema's declared order."""
    for name in schema.properties:
        if name in values:
            visitor.property(name, lambda p, value=values[name]: p.value(lambda a: _write_value(a, value)))


def _write_value(visitor: Visitors.OfAny, value: Any) -> None:
    """Writes a native, a value object, a union value, an intersection value or a list into a `Visitors.OfAny`."""
    if isinstance(value, _RecordData):
        _write_record(visitor, object.__getattribute__(value, "_schema"), lambda r: value.accept(r))
    elif isinstance(value, _Map):
        visitor.as_indexed(lambda items: _write_pairs(items, value))
    elif isinstance(value, tuple):
        visitor.as_indexed(lambda items: _write_items(items, value))
    else:
        visitor.as_native(lambda n: n.set(value))


def _write_items(visitor: Visitors.OfIndexed, items: tuple[Any, ...]) -> None:
    for item in items:
        visitor.append(lambda a, item=item: _write_value(a, item))


def _write_pairs(visitor: Visitors.OfIndexed, items: _Map) -> None:
    for key, value in items.items():
        visitor.put(lambda a, key=key: _write_value(a, key), lambda a, value=value: _write_value(a, value))


_K, _V = TypeVar("_K"), TypeVar("_V")


class _Map(Mapping, Generic[_K, _V]):  # type: ignore[type-arg]
    """A keyed list as proxies read it: a read-only mapping, in insertion order. A key is looked up by schema equality:
    a native by its exact type, a list given as a tuple or list, a value object by its schema and properties. It stands
    alone, `Map(pairs)`, and is generic, `Map[float, str]`, so that generated code holds a keyed list as proxies do
    where a `dict` cannot compare keys as schema equality does."""

    __slots__ = ("_pairs", "_index")

    def __init__(self, pairs: Any):
        self._pairs: tuple[tuple[Any, Any], ...] = tuple((key, value) for key, value in pairs)
        self._index = {_native_key(key): i for i, (key, _) in enumerate(self._pairs)}

    def __getitem__(self, key: Any) -> Any:
        index = self._index.get(_native_key(key))
        if index is None:
            raise KeyError(key)
        return self._pairs[index][1]

    def __iter__(self) -> Iterator[Any]:
        return (key for key, _ in self._pairs)

    def __len__(self) -> int:
        return len(self._pairs)

    def __repr__(self) -> str:
        return f"Map({list(self._pairs)!r})"

    def _replaced(self, key: Any) -> tuple[Any, Any]:
        """The key and value of the item with a key equal to `key`, or Nones."""
        index = self._index.get(_native_key(key))
        return (None, None) if index is None else self._pairs[index]


def _noun(schema: Any) -> str:
    """What a record of `schema` is, for messages."""
    if isinstance(schema, Schemas.OfUnion.Data):
        return "union value"
    if isinstance(schema, Schemas.OfIntersection.Data):
        return "intersection value"
    return "value object"


def _a(noun: str) -> str:
    return f"an {noun}" if noun == "intersection value" else f"a {noun}"


class _RecordData:
    """A value object: the value of a property whose schema is an `OfObject`, which may have adjacencies, or a union or
    intersection value, whose properties are the branches or parts. It belongs to one owner and has an identity of its
    own; its properties are read-only attributes, and one that is not set reads as None. Built but not
    yet placed in an owner, it holds its entries in `_pending` until its owner is created or updated."""

    __slots__ = ("_schema", "_values", "_undeclared", "_owner", "_pending", "_source", "_copy_of", "_adjacent")

    def __init__(self, schema: Any, values: dict[str, Any], pending: dict[str, list[_EntryBuilder]] | None = None,
                 source: _RecordData | None = None, copy_of: Any = None, undeclared: dict[str, Any] | None = None):
        for name, value in (("_schema", schema), ("_values", dict(values)), ("_undeclared", dict(undeclared or {})),
                            ("_owner", None), ("_pending", pending or {}), ("_source", source), ("_copy_of", copy_of),
                            ("_adjacent", {})):
            object.__setattr__(self, name, value)

    def __getattr__(self, name: str) -> Any:
        return _read(self, name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError(f"{_noun(self._schema)}s are read-only; use a builder")

    def identity(self) -> Hashable:
        return id(self)

    def schema_name(self) -> str:
        """The registered name of the value object's schema, or '' when it is not registered in its store."""
        store = _store_of(self)
        return "" if store is None else next((n for n, s in store._schemas.items() if s is self._schema), "")

    def owner(self) -> Any:
        return self._owner

    def accept(self, visitor: Visitors.OfObject) -> None:
        """Identifies itself (an object's value object), then writes its properties in the schema's declared order and
        the entries linking it."""
        if isinstance(self._schema, ObjectSchema):
            visitor.identify(self)
        _write_properties(visitor, self._schema, self._values)
        if isinstance(self._schema, ObjectSchema):
            _write_adjacencies(visitor, self, self._schema)
        _write_undeclared(visitor, self._undeclared)


def _set(target: Any, name: str, value: Any) -> None:
    object.__getattribute__(target, "_values")[name] = value


def _replaced(old: Any, key: Any) -> tuple[Any, Any]:
    """What a keyed list's item replaces in `old`: the key and value of the item with an equal key."""
    return old._replaced(key) if isinstance(old, _Map) else (None, None)


def _counterpart(old: Any, index: int, item: Any) -> Any:
    """What a list's item replaces in the list `old`: the value object it is or edits, or the list at its position."""
    olds = old if isinstance(old, tuple) else ()
    if isinstance(item, tuple):
        return olds[index] if index < len(olds) else None
    return next((o for o in olds if o is item or (isinstance(item, _RecordData) and item._source is o)), None)


def _stage(old: Any, new: Any, mapping: dict[int, Any]) -> Any:
    """Prepares `new` to be placed where `old` was: a value object owned elsewhere is copied, and `mapping` records, for
    each value object copied or edited, the one that takes its place, so that the entries among them link those. A
    list's items are staged each in place of what it replaces."""
    if isinstance(new, tuple) and new is not old:
        return tuple(_stage(_counterpart(old, i, item), item, mapping) for i, item in enumerate(new))
    if isinstance(new, _Map) and new is not old:
        return _Map((_stage(ok, k, mapping), _stage(ov, v, mapping)) for k, v in new.items() for ok, ov in [_replaced(old, k)])
    if not isinstance(new, _RecordData) or new is old:
        return new
    if new._source is not None and new._source is old:  # an edit of `old`, which keeps its identity
        mapping[id(old)] = old
        _stage_values(new, old, mapping)
        return new
    if new._owner is not None:
        new = _copy(new)
    for original in (new._copy_of, new._source):
        if original is not None:
            mapping[id(original)] = new
    _stage_values(new, None, mapping)
    return new


def _stage_values(record: _RecordData, old: _RecordData | None, mapping: dict[int, Any]) -> None:
    held = {} if old is None else old._values
    for name, value in list(record._values.items()):
        _set(record, name, _stage(held.get(name), value, mapping))


def _copy(record: _RecordData) -> _RecordData:
    """A copy of a placed value object, with copies of the entries linking it and the value objects it holds."""
    builder = _RecordBuilder(record._schema, store=_store_of(record))
    record.accept(builder)
    return builder.build()


def _finish(owner: Any, old: Any, new: Any, mapping: dict[int, Any]) -> Any:
    """Places a staged value: an edit is merged into `old`, and a value object built for it is adopted by `owner`, as
    are those in a list."""
    if isinstance(new, tuple) and new is not old:
        return tuple(_finish(owner, _counterpart(old, i, item), item, mapping) for i, item in enumerate(new))
    if isinstance(new, _Map) and new is not old:
        return _Map((_finish(owner, ok, k, mapping), _finish(owner, ov, v, mapping))
                    for k, v in new.items() for ok, ov in [_replaced(old, k)])
    if not isinstance(new, _RecordData) or new is old:
        return new
    if new._source is not None and new._source is old:
        _merge(old, new, mapping)
        return old
    object.__setattr__(new, "_owner", owner)
    for name, value in list(new._values.items()):
        _set(new, name, _finish(new, None, value, mapping))
    _add_pending(new, mapping)
    return new


def _add_pending(record: _RecordData, mapping: dict[int, Any]) -> None:
    """Adds a value object's entries, linked to the value objects that take the place of those in `mapping`."""
    for name, builders in record._pending.items():
        relation = record._schema.adjacencies[name].relation
        for builder in builders:
            builder._links = {link: mapping.get(id(target), target) for link, target in builder._links.items()}
            if _first_copy(relation, builder, record, mapping):
                _add_entry(relation, builder.build(record))
    object.__setattr__(record, "_pending", {})


def _merge(old: _RecordData, new: _RecordData, mapping: dict[int, Any]) -> None:
    """Writes an edit of a placed value object into it, so that it keeps its identity."""
    values = {name: _finish(old, old._values.get(name), value, mapping) for name, value in new._values.items()}
    _drop(old._values.values(), values.values())
    object.__getattribute__(old, "_values").clear()
    object.__getattribute__(old, "_values").update(values)
    object.__setattr__(old, "_undeclared", dict(new._undeclared))
    if isinstance(old._schema, ObjectSchema):
        for adjacency in old._schema.adjacencies.values():
            _discard_linking(adjacency.relation, adjacency.me, old)
    object.__setattr__(old, "_pending", new._pending)
    _add_pending(old, mapping)


def _settle(owner: Any, old: dict[str, Any], new: dict[str, Any], mapping: dict[int, Any]) -> dict[str, Any]:
    """The values `owner` holds after an update from `old` to `new`: every value object is staged before any is placed,
    so that the entries among them link the right ones; value objects no longer held are removed."""
    staged = {name: _stage(old.get(name), value, mapping) for name, value in new.items()}
    placed = {name: _finish(owner, old.get(name), value, mapping) for name, value in staged.items()}
    _drop(old.values(), placed.values())
    return placed


def _records(values: Any) -> list[_RecordData]:
    """The value objects that `values` hold directly, those in lists, keys included, too."""
    found: list[_RecordData] = []
    for value in values:
        if isinstance(value, _Map):
            found += _records([held for pair in value.items() for held in pair])
        elif isinstance(value, tuple):
            found += _records(value)
        elif isinstance(value, _RecordData):
            found.append(value)
    return found


def _drop(before: Any, after: Any) -> None:
    """Removes the value objects held among the values `before` and no longer among those `after`."""
    kept = {id(record) for record in _records(after)}
    for record in _records(before):
        if id(record) not in kept:
            _remove(record)


def _remove(value: _RecordData) -> None:
    """Removes a value object no longer held: the value objects it holds, and every entry linking it."""
    for held in _records(value._values.values()):
        _remove(held)
    _discard_target(value)


def _first_copy(relation: RelationSchema, builder: _EntryBuilder, target: Any, mapping: dict[Any, Any]) -> bool:
    """Whether an entry builder adds its entry: an entry rewritten from one already held (`_source`), linking the same
    objects, is added once in one build, though every object it links gives it, which in an open relation would
    otherwise add it again."""
    source = builder._source
    if source is None or not relation.open:
        return True
    links = {**builder._links, builder._me: target}
    key = ("entry", id(source), tuple(sorted((name, id(linked)) for name, linked in links.items())))
    if key in mapping:
        return False
    mapping[key] = source
    return True


def _write_entry(visitor: Visitors.OfEntry, entry: _Entry, adjacency: Schemas.OfAdjacency.Data) -> None:
    """Writes an entry's links and properties in the relation's declared order, whichever end built the entry. A proxy's
    entry builder remembers the entry it copies."""
    relation = adjacency.relation
    if isinstance(visitor, _EntryBuilder):
        visitor._source = entry
    for name in relation.links:
        if name != adjacency.me:
            visitor.link(name, lambda k, target=entry._links[name]: k.set(target))
    for name in relation.properties:
        if name in entry._properties:
            value = entry._properties[name]
            visitor.property(name, lambda p, value=value: p.value(lambda a: _write_value(a, value)))
    _write_undeclared(visitor, entry._undeclared)


# --- Builders ---


class _NativeSlot:
    """`Visitors.OfNative` over one key of a value dict."""

    def __init__(self, values: dict[str, Native], name: str):
        self._values, self._name = values, name

    def has(self) -> bool:
        return self._name in self._values

    def get(self) -> Native:
        if self._name not in self._values:
            raise AttributeError(f"property {self._name!r} is not set")
        return self._values[self._name]

    def set(self, value: Native) -> _NativeSlot:
        self._values[self._name] = value
        return self

    def clear(self) -> _NativeSlot:
        self._values.pop(self._name, None)
        return self


class _AnySlot:
    """`Visitors.OfAny` over one key of a value dict, holding a value of `schema` (an entry property's schema is not
    given: entry properties are native)."""

    def __init__(self, values: dict[str, Any], name: str, schema: Any = None, store: OfStore | None = None):
        self._values, self._name, self._store = values, name, store
        self._schema = Schemas.structure(schema)

    def as_native(self, callback: Callable[[Visitors.OfNative], Any]) -> _AnySlot:
        callback(_NativeSlot(self._values, self._name))
        return self

    def as_object(self, callback: Callable[[Visitors.OfObject], Any]) -> _AnySlot:
        """Builds a value object, starting from the one already set, if any."""
        return self._record(Schemas.OfObject.Data, "an object", callback)

    def as_union(self, callback: Callable[[Visitors.OfUnion], Any]) -> _AnySlot:
        """Builds a union value, starting from the one already set, if any."""
        return self._record(Schemas.OfUnion.Data, "a union", callback)

    def as_intersection(self, callback: Callable[[Visitors.OfIntersection], Any]) -> _AnySlot:
        """Builds an intersection value, starting from the one already set, if any."""
        return self._record(Schemas.OfIntersection.Data, "an intersection", callback)

    def as_indexed(self, callback: Callable[[Visitors.OfIndexed], Any]) -> _AnySlot:
        """Builds a list, starting from the items already set, if any."""
        if not isinstance(self._schema, Schemas.OfIndexed.Data):
            raise TypeError(f"property {self._name!r} does not hold a list")
        current = self._values.get(self._name)
        if self._schema.positional:
            builder = _ListBuilder(self._name, self._schema, current if isinstance(current, tuple) else (), self._store)
            callback(builder)
            self._values[self._name] = tuple(builder._items)
        else:
            keyed = _MapBuilder(self._name, self._schema, current.items() if isinstance(current, _Map) else (), self._store)
            callback(keyed)
            self._values[self._name] = _Map(keyed._pairs)
        return self

    def _record(self, kind: type, noun: str, callback: Callable[[Any], Any]) -> _AnySlot:
        if not isinstance(self._schema, kind):
            raise TypeError(f"property {self._name!r} does not hold {noun}")
        current = self._values.get(self._name)
        builder = _RecordBuilder(self._schema, current if isinstance(current, _RecordData) else None, self._store)
        callback(builder)
        if isinstance(self._schema, Schemas.OfUnion.Data) and not builder._values and not builder._undeclared:
            self._values.pop(self._name, None)  # a union value without a branch is no value
        else:
            self._values[self._name] = builder.build()
        return self


class _ListBuilder:
    """`Visitors.OfIndexed` building the list a property holds, starting from `items`. Each item is written through an
    `_AnySlot`; an item written with no value is left out."""

    def __init__(self, name: str, schema: Schemas.OfIndexed.Data, items: tuple[Any, ...], store: OfStore | None = None):
        self._name, self._schema, self._items, self._store = name, schema, list(items), store

    def items(self, callback: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        for index in range(len(self._items)):
            self.item(index, callback)
        return self

    def item(self, index: int, callback: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        held = {self._name: Errors.item(self._items, index)}
        callback(_AnySlot(held, self._name, self._schema.item, self._store))
        self._items[index:index + 1] = held.values()
        return self

    def append(self, callback: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        held: dict[str, Any] = {}
        callback(_AnySlot(held, self._name, self._schema.item, self._store))
        self._items.extend(held.values())
        return self

    def remove(self, index: int) -> _ListBuilder:
        Errors.item(self._items, index)
        del self._items[index]
        return self

    def clear(self) -> _ListBuilder:
        self._items.clear()
        return self

    def pairs(self, callback: Callable[[Visitors.OfItem], Any]) -> _ListBuilder:
        for index in range(len(self._items)):
            callback(_ItemSlot(self, index, self._schema.minimum + index, _INT))
        return self

    def _position(self, key: Callable[[Visitors.OfAny], Any], appending: bool = False) -> int:
        """The position of the item at the key `key` writes; `appending` admits the next key."""
        written = _written_key(self._name, _INT, key)
        if type(written) is not int:
            raise TypeError(f"a positional list's keys are ints, got {type(written).__name__}")
        position = written - self._schema.minimum
        if not 0 <= position < len(self._items) + appending:
            raise LookupError(f"the list has no item {written}")
        return position

    def at(self, key: Callable[[Visitors.OfAny], Any], callback: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        return self.item(self._position(key), callback)

    def put(self, key: Callable[[Visitors.OfAny], Any], value: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        position = self._position(key, appending=True)
        return self.append(value) if position == len(self._items) else self.item(position, value)

    def discard(self, key: Callable[[Visitors.OfAny], Any]) -> _ListBuilder:
        return self.remove(self._position(key))


_INT = Schemas.OfNative.Data(int)
"""The keys of a positional list."""


def _written_key(name: str, schema: Any, key: Callable[[Visitors.OfAny], Any]) -> Any:
    """The key that `key` writes, as a value of `schema`."""
    held: dict[str, Any] = {}
    key(_AnySlot(held, name, schema))
    if name not in held:
        raise ValueError("a key needs a value")
    return held[name]


class _ItemSlot:
    """`Visitors.OfItem` over one item of a list builder: its key, read from a copy, and its value."""

    def __init__(self, builder: Any, index: int, key: Any, schema: Any):
        self._builder, self._index, self._key, self._schema = builder, index, key, schema

    def key(self, callback: Callable[[Visitors.OfAny], Any]) -> _ItemSlot:
        name = self._builder._name
        callback(_AnySlot({name: self._key}, name, self._schema))
        return self

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> _ItemSlot:
        self._builder.item(self._index, callback)
        return self


class _MapBuilder:
    """`Visitors.OfIndexed` building a keyed list, starting from `pairs`: items held by unique keys, in insertion order.
    Keys are compared by schema equality; an item written with no value is left out."""

    def __init__(self, name: str, schema: Schemas.OfIndexed.Data, pairs: Any, store: OfStore | None = None):
        self._name, self._schema, self._store = name, schema, store
        self._pairs = [[key, value] for key, value in pairs]

    def _find(self, key: Any) -> int | None:
        wanted = _native_key(key)
        return next((i for i, (k, _) in enumerate(self._pairs) if _native_key(k) == wanted), None)

    def _position(self, key: Callable[[Visitors.OfAny], Any]) -> int:
        index = self._find(_written_key(self._name, self._schema.key, key))
        if index is None:
            raise LookupError("the list has no item with this key")
        return index

    def items(self, callback: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        for index in range(len(self._pairs)):
            self.item(index, callback)
        return self

    def item(self, index: int, callback: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        pair = Errors.item(self._pairs, index)
        held = {self._name: pair[1]}
        callback(_AnySlot(held, self._name, self._schema.item, self._store))
        self._pairs[index:index + 1] = [[pair[0], value] for value in held.values()]
        return self

    def append(self, callback: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        raise TypeError("a keyed list takes put, not append")

    def remove(self, index: int) -> _MapBuilder:
        Errors.item(self._pairs, index)
        del self._pairs[index]
        return self

    def clear(self) -> _MapBuilder:
        self._pairs.clear()
        return self

    def pairs(self, callback: Callable[[Visitors.OfItem], Any]) -> _MapBuilder:
        for index in range(len(self._pairs)):
            callback(_ItemSlot(self, index, self._pairs[index][0], self._schema.key))
        return self

    def at(self, key: Callable[[Visitors.OfAny], Any], callback: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        return self.item(self._position(key), callback)

    def put(self, key: Callable[[Visitors.OfAny], Any], value: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        written = _written_key(self._name, self._schema.key, key)
        index = self._find(written)
        if index is not None:
            return self.item(index, value)
        held: dict[str, Any] = {}
        value(_AnySlot(held, self._name, self._schema.item, self._store))
        self._pairs.extend([written, v] for v in held.values())
        return self

    def discard(self, key: Callable[[Visitors.OfAny], Any]) -> _MapBuilder:
        return self.remove(self._position(key))


class _PropertySlot:
    """`Visitors.OfProperty` over one key of a value dict, holding a value of `schema`."""

    def __init__(self, values: dict[str, Any], name: str, schema: Any = None, store: OfStore | None = None):
        self._values, self._name, self._schema, self._store = values, name, schema, store

    def name(self) -> str:
        return self._name

    def has(self) -> bool:
        return self._name in self._values

    def value(self, callback: Callable[[Visitors.OfAny], Any]) -> _PropertySlot:
        callback(_AnySlot(self._values, self._name, self._schema, self._store))
        return self

    def clear(self) -> _PropertySlot:
        self._values.pop(self._name, None)
        return self


def _setter(visitor: Any, name: str, schema: Any = None) -> Callable[[Any], Any]:
    """DSL setter for a property of `schema`: `.name(value)`, or `.name(Spec)` where the Spec receives the value's
    builder: a `Visitors.OfNative` (`v.set(...)`), or the builder of a value object, a union value or an intersection
    value, which starts from the value already set. A value object given as the value replaces the one set."""

    def setter(spec: Any) -> Any:
        if isinstance(spec, _RecordData):
            visitor.property(name, lambda p: p.clear().value(lambda a: _apply(a, name, schema, spec)))
        else:
            visitor.property(name, lambda p: p.value(lambda a: _apply(a, name, schema, spec)))
        return visitor

    return setter


def _apply(visitor: Visitors.OfAny, name: str, schema: Any, spec: Any) -> None:
    """Writes `spec` (a value, or a callable taking the value's builder) as a value of `schema`. A list or tuple given for
    a list replaces its items, each written the same way under the item schema."""
    schema = Schemas.structure(schema)
    if isinstance(schema, Schemas.OfIndexed.Data):
        if callable(spec):
            visitor.as_indexed(spec)
        elif schema.positional and isinstance(spec, (list, tuple)):
            visitor.as_indexed(lambda items: _apply_items(items.clear(), name, schema.item, spec))
        elif not schema.positional and isinstance(spec, (Mapping, list, tuple)):
            pairs = list(spec.items()) if isinstance(spec, Mapping) else list(spec)
            visitor.as_indexed(lambda items: _apply_pairs(items.clear(), name, schema, pairs))
        else:
            takes = "a list" if schema.positional else "a mapping, (key, value) pairs"
            raise TypeError(f"property {name!r} takes {takes} or a Spec, got {type(spec).__name__}")
    elif isinstance(schema, Schemas.OfUnion.Data) and schema.flat and not callable(spec) and not (
            isinstance(spec, _RecordData) and object.__getattribute__(spec, "_schema") is schema):
        branch = _branch(name, schema, spec)  # a flat union's value: its branch's, told apart by type
        _write_record(visitor, schema, lambda r: r.property(
            branch.name, lambda p: p.value(lambda a: _apply(a, branch.name, branch.type, spec))))
    elif isinstance(schema, (Schemas.OfObject.Data, Schemas.OfUnion.Data, Schemas.OfIntersection.Data)):
        if callable(spec):
            _write_record(visitor, schema, spec)
        elif isinstance(spec, _RecordData):
            _write_record(visitor, schema, lambda r: spec.accept(r))
        else:
            raise TypeError(f"property {name!r} takes {_a(_noun(schema))} or a Spec, got {type(spec).__name__}")
    else:
        visitor.as_native(spec if callable(spec) else (lambda n: n.set(spec)))


def _apply_pairs(visitor: Visitors.OfIndexed, name: str, schema: Schemas.OfIndexed.Data, pairs: list[Any]) -> None:
    for pair in pairs:
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
            raise TypeError(f"property {name!r} takes (key, value) pairs, got {type(pair).__name__}")
        key, value = pair
        visitor.put(lambda a, key=key: _apply(a, name, schema.key, key), lambda a, value=value: _apply(a, name, schema.item, value))


def _apply_items(visitor: Visitors.OfIndexed, name: str, schema: Any, specs: list[Any] | tuple[Any, ...]) -> None:
    for spec in specs:
        visitor.append(lambda a, spec=spec: _apply(a, name, schema, spec))


def _write_record(visitor: Visitors.OfAny, schema: Any, callback: Callable[[Any], Any]) -> None:
    if isinstance(schema, Schemas.OfUnion.Data):
        visitor.as_union(callback)
    elif isinstance(schema, Schemas.OfIntersection.Data):
        visitor.as_intersection(callback)
    else:
        visitor.as_object(callback)


class _RecordBuilder:
    """`Visitors.OfObject` for building a value object, starting from `source` if given; also `Visitors.OfUnion` and
    `Visitors.OfIntersection` for a union or intersection value, whose properties are the branches or parts. DSL:
    `.<property>(value or Spec)` and `.<adjacency>(entry Spec)`. Writing a union's branch clears any other."""

    def __init__(self, schema: Any, source: _RecordData | None = None, store: OfStore | None = None):
        self._schema, self._source, self._copy_of, self._store = schema, source, None, store
        self._values: dict[str, Any] = {} if source is None else dict(object.__getattribute__(source, "_values"))
        self._undeclared: dict[str, Any] = {} if source is None else copy.deepcopy(source._undeclared)
        self._entries: dict[str, list[_EntryBuilder]] = {}
        if source is not None and isinstance(schema, ObjectSchema):
            _load_entries(self._entries, schema, source)
        self._member = ("branch of the union" if isinstance(schema, Schemas.OfUnion.Data) else
                        "part of the intersection" if isinstance(schema, Schemas.OfIntersection.Data) else
                        "property of the value object")

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> _RecordBuilder:
        for name in [n for n in self._schema.properties if n in self._values]:
            callback(_PropertySlot(self._values, name, self._schema.properties[name].type, self._store))
        return self

    def has(self, name: str) -> bool:
        return name in self._values

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> _RecordBuilder:
        if name not in self._schema.properties:
            raise AttributeError(f"{name!r} is not a {self._member}")
        if isinstance(self._schema, Schemas.OfUnion.Data):
            for other in [n for n in self._values if n != name]:
                del self._values[other]
        callback(_PropertySlot(self._values, name, self._schema.properties[name].type, self._store))
        return self

    def clear(self, name: str) -> _RecordBuilder:
        self._values.pop(name, None)
        return self

    def _adjacencies(self) -> dict[str, Any]:
        return self._schema.adjacencies if isinstance(self._schema, ObjectSchema) else {}

    def adjacencies(self, callback: Callable[[Visitors.OfAdjacency], Any]) -> _RecordBuilder:
        for name in self._adjacencies():
            callback(_AdjacencySlot(self, name))
        return self

    def adjacency(self, name: str, callback: Callable[[Visitors.OfAdjacency], Any]) -> _RecordBuilder:
        if not self._adjacencies():
            raise AttributeError(f"{_a(_noun(self._schema))} has no adjacencies, got {name!r}")
        if name not in self._adjacencies():
            raise AttributeError(f"{name!r} is not an adjacency of the {_noun(self._schema)}")
        callback(_AdjacencySlot(self, name))
        return self

    def identify(self, value: Visitors.Visitable) -> _RecordBuilder:
        """A value object replays itself into this builder: the value object built is a copy of it."""
        self._copy_of = value
        return self

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> _RecordBuilder:
        callback(self._undeclared)
        return self

    def __getattr__(self, name: str) -> Callable[[Any], _RecordBuilder]:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._schema.properties:
            return _setter(self, name, self._schema.properties[name].type)
        if name in self._adjacencies():
            return _adder(self, name)
        part = _owning_part(self._schema, name)
        if part is not None:  # a flat intersection's part's property: set in that part, from the value already set
            setter = _setter(self, part, self._schema.properties[part].type)
            return lambda spec: setter(lambda b: getattr(b, name)(spec))
        raise AttributeError(f"{name!r} is not a {self._member}")

    def build(self) -> _RecordData:
        undeclared = _checked_undeclared(self._undeclared, lambda n: n in self._schema.properties or n in self._adjacencies())
        return _RecordData(self._schema, self._values, self._entries, self._source, self._copy_of, undeclared)


def _adder(builder: Any, name: str) -> Callable[[Any], Any]:
    """DSL adder for an adjacency: `.<adjacency>(lambda x: x.<link>(...))`."""

    def adder(spec: Callable[[Visitors.OfEntry], Any]) -> Any:
        if not callable(spec):
            raise TypeError(f"{name!r} takes an entry Spec, e.g. lambda x: x.<link>(...)")
        return builder.adjacency(name, lambda a: a.add(spec))

    return adder


def _load_entries(entries: dict[str, list[_EntryBuilder]], schema: ObjectSchema, source: Any) -> None:
    """Loads the entries linking `source` into a builder, as entry builders, so that an update rewrites them."""
    store = _store_of(source)
    for name, adjacency in schema.adjacencies.items():
        for entry in _linking(adjacency.relation, adjacency.me, source):
            builder = _EntryBuilder(adjacency.relation, adjacency.me, store)
            builder._links = {link: target for link, target in entry._links.items() if link != adjacency.me}
            builder._values = dict(entry._properties)
            builder._source = entry
            builder._undeclared = copy.deepcopy(entry._undeclared)
            entries.setdefault(name, []).append(builder)
    for name, pending in object.__getattribute__(source, "_pending").items() if isinstance(source, _RecordData) else ():
        entries.setdefault(name, []).extend(pending)


class _LinkSlot:
    """`Visitors.OfLink` over one link of an entry builder."""

    def __init__(self, links: dict[str, _ObjectData | _ObjectBuilder], name: str, store: OfStore | None = None):
        self._links, self._name, self._store = links, name, store

    def name(self) -> str:
        return self._name

    def target(self, callback: Callable[[Visitors.Visitable], Any]) -> _LinkSlot:
        callback(self._links[self._name])
        return self

    def set(self, target: Visitors.Visitable) -> _LinkSlot:
        if not isinstance(target, _ObjectData) and not (
                isinstance(target, _RecordData) and isinstance(object.__getattribute__(target, "_schema"), ObjectSchema)):
            raise TypeError("proxies can only link proxy instances and their value objects")
        _same_store(self._store, target)
        self._links[self._name] = target
        return self


class _EntryBuilder:
    """`Visitors.OfEntry` for one entry being added through an adjacency. The object's own link (`me`) is filled when
    the object builder is finalized. DSL: `.<link>(object or Spec)` and `.<property>(value or Spec)`."""

    def __init__(self, relation: RelationSchema, me: str, store: OfStore | None = None):
        self._relation, self._me, self._store = relation, me, store
        self._links: dict[str, _ObjectData | _ObjectBuilder] = {}
        self._values: dict[str, Native] = {}
        self._undeclared: dict[str, Any] = {}
        self._source: _Entry | None = None  # the entry this one rewrites, when copied or loaded from one

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> _EntryBuilder:
        callback(self._undeclared)
        return self

    def _check_link(self, name: str) -> None:
        if name == self._me or name not in self._relation.links:
            raise AttributeError(f"{name!r} is not a link this entry can set")

    def links(self, callback: Callable[[Visitors.OfLink], Any]) -> _EntryBuilder:
        for name in self._relation.links:
            if name != self._me:
                callback(_LinkSlot(self._links, name, self._store))
        return self

    def link(self, name: str, callback: Callable[[Visitors.OfLink], Any]) -> _EntryBuilder:
        self._check_link(name)
        callback(_LinkSlot(self._links, name, self._store))
        return self

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> _EntryBuilder:
        for name in list(self._values):
            callback(_PropertySlot(self._values, name, self._relation.properties[name].type if name in self._relation.properties else None, self._store))
        return self

    def has(self, name: str) -> bool:
        return name in self._values

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> _EntryBuilder:
        if name not in self._relation.properties:
            raise AttributeError(f"{name!r} is not a property of this relation")
        callback(_PropertySlot(self._values, name, self._relation.properties[name].type, self._store))
        return self

    def clear(self, name: str) -> _EntryBuilder:
        self._values.pop(name, None)
        return self

    def __getattr__(self, name: str) -> Callable[[Any], _EntryBuilder]:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._relation.links:
            self._check_link(name)

            def link_setter(spec: Any) -> _EntryBuilder:
                if callable(spec):
                    if self._store is None:
                        raise TypeError("an object is created through a link only by a store's builder")
                    schema_name = self._store._filled(self._relation, name)
                    builder = _ObjectBuilder(self._store, self._store.schema(schema_name), schema_name)
                    spec(builder)
                    self._links[name] = builder
                else:
                    self.link(name, lambda k: k.set(spec))
                return self

            return link_setter
        if name in self._relation.properties:
            return _setter(self, name, self._relation.properties[name].type)
        raise AttributeError(name)

    def build(self, target: _ObjectData) -> _Entry:
        links: dict[str, _ObjectData] = {self._me: target}
        for name in self._relation.links:
            if name == self._me:
                continue
            if name not in self._links:
                raise ValueError(f"link {name!r} is not set")
            value = self._links[name]
            links[name] = value.create() if isinstance(value, _ObjectBuilder) else value
        relation = self._relation
        undeclared = _checked_undeclared(self._undeclared, lambda n: n in relation.links or n in relation.properties)
        source = self._source
        held = source._properties if source is not None and source._links.get(self._me) is target else {}  # an update keeps them
        return _Entry(relation, links, _settle(target, held, self._values, {}), undeclared)  # its value objects: `target`'s


class _AdjacencySlot:
    """`Visitors.OfAdjacency` over one adjacency of an object builder."""

    def __init__(self, builder: _ObjectBuilder, name: str):
        self._builder, self._name = builder, name
        self._schema = builder._schema.adjacencies[name]

    def name(self) -> str:
        return self._name

    def me(self) -> str:
        return self._schema.me

    def entries(self, callback: Callable[[Visitors.OfEntry], Any]) -> _AdjacencySlot:
        for entry in list(self._builder._entries.get(self._name, [])):
            callback(entry)
        return self

    def add(self, callback: Callable[[Visitors.OfEntry], Any]) -> _AdjacencySlot:
        entry = _EntryBuilder(self._schema.relation, self._schema.me, self._builder._store)
        callback(entry)
        self._builder._entries.setdefault(self._name, []).append(entry)
        return self

    def remove(self, entry: Visitors.OfEntry) -> _AdjacencySlot:
        entries = self._builder._entries.get(self._name, [])
        self._builder._entries[self._name] = [e for e in entries if e is not entry]
        return self


class _ObjectBuilder:
    """`Visitors.OfObject` for building a proxy instance. DSL: `.<property>(value or Spec)` and
    `.<adjacency>(entry Spec)`. Finalized by `create()`, `clone()` or `update()`; none validate."""

    def __init__(self, store: OfStore, schema: ObjectSchema, schema_name: str, instance: _ObjectData | None = None):
        if not schema.ref:
            raise TypeError(f"{schema_name!r} is a value object schema; a value object is built through its owner")
        self._store, self._schema, self._schema_name, self._source = store, schema, schema_name, instance
        self._values: dict[str, Native] = {}
        self._undeclared: dict[str, Any] = {}
        self._entries: dict[str, list[_EntryBuilder]] = {}
        if instance is not None:
            if not isinstance(instance, _ObjectData):
                raise TypeError("a builder's source must be a proxy instance")
            if instance.schema_name() != schema_name:
                raise TypeError(f"instance is a {instance.schema_name()!r}, not a {schema_name!r}")
            _same_store(store, instance)
            self._values = dict(instance._values)  # the value objects themselves, so that an update keeps them
            self._undeclared = copy.deepcopy(instance._undeclared)
            _load_entries(self._entries, schema, instance)

    def properties(self, callback: Callable[[Visitors.OfProperty], Any]) -> _ObjectBuilder:
        for name in list(self._values):
            callback(_PropertySlot(self._values, name, self._schema.properties[name].type, self._store))
        return self

    def has(self, name: str) -> bool:
        return name in self._values

    def property(self, name: str, callback: Callable[[Visitors.OfProperty], Any]) -> _ObjectBuilder:
        if name not in self._schema.properties:
            raise AttributeError(f"{name!r} is not a property of {self._schema_name!r}")
        callback(_PropertySlot(self._values, name, self._schema.properties[name].type, self._store))
        return self

    def clear(self, name: str) -> _ObjectBuilder:
        self._values.pop(name, None)
        return self

    def adjacencies(self, callback: Callable[[Visitors.OfAdjacency], Any]) -> _ObjectBuilder:
        for name in self._schema.adjacencies:
            callback(_AdjacencySlot(self, name))
        return self

    def adjacency(self, name: str, callback: Callable[[Visitors.OfAdjacency], Any]) -> _ObjectBuilder:
        if name not in self._schema.adjacencies:
            raise AttributeError(f"{name!r} is not an adjacency of {self._schema_name!r}")
        callback(_AdjacencySlot(self, name))
        return self

    def identify(self, value: Visitors.Visitable) -> _ObjectBuilder:
        return self

    def undeclared(self, callback: Callable[[dict[str, Any]], Any]) -> _ObjectBuilder:
        callback(self._undeclared)
        return self

    def __getattr__(self, name: str) -> Callable[[Any], _ObjectBuilder]:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._schema.properties:
            return _setter(self, name, self._schema.properties[name].type)
        if name in self._schema.adjacencies:
            return _adder(self, name)
        raise AttributeError(f"{name!r} is not a property or adjacency of {self._schema_name!r}")

    def create(self) -> _ObjectData:
        if self._source is not None:
            raise ValueError("create() is only valid without a source instance; use clone() or update()")
        self._not_singleton("create")
        return self._write(_ObjectData(self._store, self._schema, self._schema_name))

    def clone(self) -> _ObjectData:
        if self._source is None:
            raise ValueError("clone() is only valid with a source instance")
        self._not_singleton("clone")
        return self._write(_ObjectData(self._store, self._schema, self._schema_name))

    def update(self) -> _ObjectData:
        if self._source is None:
            raise ValueError("update() is only valid with a source instance")
        for adjacency in self._schema.adjacencies.values():
            _discard_linking(adjacency.relation, adjacency.me, self._source)
        return self._write(self._source)

    def _not_singleton(self, method: str) -> None:
        if self._schema.singleton is not None:
            raise ValueError(f"{method}() would make a second {self._schema_name!r}; its one instance is "
                             f"store.singleton({self._schema.singleton!r})")

    def _write(self, target: _ObjectData) -> _ObjectData:
        schema = self._schema
        undeclared = _checked_undeclared(self._undeclared, lambda n: n in schema.properties or n in schema.adjacencies)
        object.__setattr__(target, "_undeclared", undeclared)
        mapping: dict[int, Any] = {}
        if self._source is not None and target is not self._source:  # a clone: its value objects link it, not the source
            mapping[id(self._source)] = target
        values = _settle(target, dict(target._values), self._values, mapping)
        mapping.pop(id(self._source), None)  # its own entries keep their links (a self-loop links the source)
        target._values.clear()
        target._values.update(values)
        for name, entries in self._entries.items():
            relation = self._schema.adjacencies[name].relation
            for entry in entries:
                entry._links = {link: mapping.get(id(t), t) for link, t in entry._links.items()}
                if _first_copy(relation, entry, target, mapping):
                    _add_entry(relation, entry.build(target))
        return target


class OfObject:
    Data = _ObjectData
    Builder = _ObjectBuilder
    Record = _RecordData


class OfAdjacency:
    """An adjacency as proxies read it: `Data`, the tuple of its entries, with `project(name)` and `at(key)`."""

    Data = _Adjacency


class OfEntry:
    """A relation's entries as proxies hold them: `Data`, an entry with every link, the owner's own included, and its
    properties, as an adjacency's iterable yields it."""

    Data = _Entry


class OfIndexed:
    Map = _Map

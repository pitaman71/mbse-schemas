"""Builders: schema builders as visitors of their meta-schemas, which model schemas as reference objects and
relations, and the store they are built in. They replace the builders and meta-schemas in `Schemas`, which stay beside
them while call sites migrate ([CAP-109: schemas as linked objects in modules](mbse:mbse-basis/docs/capabilities/CAP-109.md)); `Schemas.OfX.Data` is unchanged.

Every schema object is a reference object: a kind of schema, each of its members (a property, an adjacency, a symbol,
a branch or a part), and a parameter. A property of a schema object holds a value (a name, a flag); every
reference from one schema object to another is a relation: a schema to its members (`Schemas.HasProperty`, ...), a
member to its schema (`Schemas.HasSchema`), a refinement to what it refines (`Schemas.Refines`), and so on
(`Schemas.install`): each store makes its own, reading the framework's installs when it is made (the bootstrap, below;
docs/proposals/store-overhaul, Levels).

Each `Schemas.OfX.Builder` is a writable `Visitors.OfObject` over its plain schema (`Schemas.OfX`), as [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md)
gives it: a member for each property (`osv.<propName>`, a `Visitors.OfProperty`) and for each adjacency
(`osv.<adjName>`, a `Visitors.OfAdjacency`, whose entries' links are members, `env.<linkName>`). Called with a
`Specs.Callback`, a member writes or visits through it and returns the builder. Its other methods are named `as_*`. The
builder adapts each member to however `Schemas.OfX.Data` stores it (a dict by name, a field holding a schema); the data implements no visitor.

A builder works on a copy of the data it is given (`_working`), made by `_make` and filled by `_update`, and is
finalized by `create()` (no data given), `clone()` (new data) or `update()` (written back into the data given), through
`_finalize`; none validate.
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
import weakref
from types import SimpleNamespace
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Generic, TypeVar

from . import Proxies
from . import Schemas as S
from .Proxies import _Dunders, _Empty, _Properties, _Unassignable

__all__ = [
    "OfAdjacency",
    "OfAny",
    "OfContainer",
    "OfIntersection",
    "OfObject",
    "OfCollector",
    "OfConstraint",
    "OfExpression",
    "OfParameter",
    "OfPattern",
    "OfProperty",
    "OfRelation",
    "OfScalar",
    "OfSymbol",
    "OfUnion",
    "OfVariable",
    "Store",
    "extend",
]

D = TypeVar("D")

_SCALARS = (S.OfBool, S.OfInt, S.OfFloat, S.OfStr, S.OfBytes)
"""The basic scalars' globals, which every store holds as its own basic scalars of their names."""


def _is_function(spec: Any) -> bool:
    """Whether a `Specs.Callback` is its callable form: not a class (a value, `int`), nor a visitor (a value too)."""
    return callable(spec) and not isinstance(spec, (type, *_VALUES, *Proxies._VALUES))


def _visit(cb: Any, visitor: Any) -> None:
    """Hands `visitor` to a callable Spec, which reads or writes through it; its return value is the visitor's own."""
    cb(visitor)


def _named(data: Any) -> bool:
    """Whether a schema object has a name of its own, which gives its path: a module or a named schema. Anything else
    has a path only as a member of an object that has one (object identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided))."""
    return isinstance(data, (*S._DEFINED, _ModuleData)) and bool(data.name)


def _same(a: Any, b: Any) -> bool:
    """Whether a value agrees with a template's: a reference object by identity, a value by value and host type."""
    return a is b or (type(a) is type(b) and not dataclasses.is_dataclass(a) and a == b)


# --- Properties: values ---


class _Prop:
    """A member for one property of the meta-schema, held in a field of the data (`field`, by default the member's
    name) or read and written through `get` and `put`. Its value is a scalar, or, `container`, a dict of scalars."""

    name: str

    def __init__(self, field: str | None = None, *, get: Callable[[Any], Any] | None = None,
                 put: Callable[[Any, Any], None] | None = None, container: bool = False,
                 shorthand: Callable[[Any], Any] | None = None):
        self._field, self._get, self._put, self.container = field, get, put, container
        self.shorthand = shorthand or (lambda value: value)
        self.extension = False  # whether an extension added it: its value is held apart from the data's fields

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name
        field = self._field or name
        self.get = self._get or (lambda data: getattr(data, field))
        self.put = self._put or (lambda data, value: setattr(data, field, value))

    def __get__(self, builder: Any, owner: type | None = None) -> Any:
        return self if builder is None else _PropertyMember(builder, self)


class _PropertyMember(_Dunders):
    """`Visitors.OfProperty` over one property of the schema object a builder builds."""

    def __init__(self, builder: _Builder[Any], prop: _Prop):
        self._builder, self._prop, self._writable = builder, prop, builder._writable

    def _held(self) -> Any:
        return self._prop.get(self._builder._working)

    def _scalar(self) -> Any:
        held = self._held()
        return held if type(held) in S.SCALAR_TYPES else None

    def _label(self) -> str:
        return f"property {self._prop.name!r}"

    def _write(self, value: Any) -> None:
        self._builder._write(self._prop, value)

    def as_schema(self) -> Any:
        meta = self._builder.as_schema()
        return None if meta is None else meta.properties.get(self._prop.name)

    def get(self) -> Any:
        return self._scalar()

    def as_value(self, cb: Any) -> _PropertyMember:
        if _is_function(cb):
            _visit(cb, _Value(self._label(), self._held, self._write, self._writable, self._prop.container,
                              lambda: getattr(self.as_schema(), "schema", None)))
        else:
            self._write(self._matched(self._prop.shorthand(cb)))
        return self

    def _matched(self, value: Any) -> Any:
        """A value given whole (a shorthand), whose host type must match the property's schema exactly: a scalar of its
        scalar's host type; for a container, an iterable of its elements, or a map of names to them where it is arranged as a dict.
        It sets the value, merging nothing; None clears it."""
        held = getattr(self.as_schema(), "schema", None)
        if value is None or held is None:
            return value
        if isinstance(held, S.OfScalar.Data):
            items = [value]
        elif isinstance(held, S.OfContainer.Data) and held.arrangement == "dict":
            if not isinstance(value, Mapping):
                raise TypeError(f"{self._label()} holds a map, got {type(value).__name__}")
            value = dict(value)
            items = list(value.values())
        elif isinstance(held, S.OfContainer.Data):
            if isinstance(value, (str, bytes, Mapping)) or not isinstance(value, Iterable):
                raise TypeError(f"{self._label()} holds a list, got {type(value).__name__}")
            value = items = list(value)
        else:
            return value
        host = getattr(held if isinstance(held, S.OfScalar.Data) else held.element, "type", None)
        wrong = [item for item in items if host is not None and type(item) is not host]
        if wrong:
            raise TypeError(f"{self._label()} holds {host.__name__}, got {type(wrong[0]).__name__}")
        return value

    def as_scalar(self, cb: Any) -> _PropertyMember:
        return self.as_value(lambda value: value.as_scalar(cb))

    def as_object(self, cb: Any) -> _PropertyMember:
        return self.as_value(lambda value: value.as_object(cb))

    def __call__(self, spec: Any) -> Any:
        if _is_function(spec):
            _visit(spec, self)
        else:
            self.as_value(spec)
        return self._builder

    def __repr__(self) -> str:
        return f"<{self._label()}>"


class _Value(_Unassignable):
    """`Visitors.OfAny` over a value held where `held` reads it and `write` writes it: a scalar, or a container, or, where
    `container` is None (an element of a container not written yet), either, as it is written."""

    def __init__(self, label: str, held: Callable[[], Any], write: Callable[[Any], None], writable: bool,
                 container: bool | None, schema: Callable[[], Any]):
        self._label, self._held, self._write, self._writable = label, held, write, writable
        self._container, self._schema = container, schema

    def as_schema(self) -> Any:
        return self._schema()

    def _other(self, cb: Any) -> _Value:
        reason = f"{self._label} holds {'a container' if self._container else 'a scalar'}"
        if not _is_function(cb):
            raise TypeError(reason)
        _visit(cb, _Empty(reason))
        return self

    def as_scalar(self, cb: Any) -> _Value:
        if self._container is True:
            return self._other(cb)
        if _is_function(cb):
            _visit(cb, _ScalarVisitor(self))
        else:
            self._write(cb)
        return self

    def as_container(self, cb: Any) -> _Value:
        if self._container is False:
            return self._other(cb)
        if _is_function(cb):
            mapping = _Mapping(self)
            if self._writable and self._held() is None:  # selecting the kind writes it, empty until written further
                self._write([] if mapping._positional() else {})
            _visit(cb, mapping)
        else:
            self._write(dict(cb))
        return self

    as_object = as_union = as_intersection = _other

    def as_parameter(self, cb: Any) -> _Value:
        """A schema object's value is a scalar or a container, never a parameter reference: an empty visitor, and a
        write refused."""
        reason = f"{self._label} holds no parameter reference"
        if not _is_function(cb):
            raise TypeError(reason)
        _visit(cb, _Empty(reason))
        return self

    def clear(self) -> None:
        self._write(None)


class _ScalarVisitor(_Dunders):
    """`Visitors.OfScalar` over a value a `_Value` holds."""

    def __init__(self, value: _Value):
        self._value, self._writable = value, value._writable

    def _held(self) -> Any:
        return self._value._held()

    def _scalar(self) -> Any:
        held = self._held()
        return held if type(held) in S.SCALAR_TYPES else None

    def _label(self) -> str:
        return self._value._label

    def as_schema(self) -> Any:
        return self._value.as_schema()

    def get(self) -> Any:
        return self._scalar()

    def set(self, value: Any) -> None:
        self._value._write(value)

    def clear(self) -> None:
        self._value._write(None)


class _Mapping(_Unassignable):
    """`Visitors.OfContainer` over a container a `_Value` holds: a dict, arranged as one (a form's attributes), or a list,
    by position (a relation's `uniques`, each a list of names). An element that is itself a dict or a list is visited as
    a container in turn."""

    def __init__(self, value: _Value):
        self._value = value

    def _positional(self) -> bool:
        """Whether the container holds its elements by position, as a list: as it holds them, or, empty, as its schema
        arranges them."""
        held = self._value._held()
        if isinstance(held, (list, tuple, dict)):
            return not isinstance(held, dict)
        schema = self.as_schema()
        return isinstance(schema, S.OfContainer.Data) and schema.arrangement != "dict"

    def _items(self) -> dict[Any, Any]:
        held = self._value._held()
        return dict(enumerate(held)) if isinstance(held, (list, tuple)) else dict(held or {})

    def _element(self, index: Any) -> _Value:
        positional = self._positional()

        def write(element: Any) -> None:
            items = self._items()
            if element is None:
                items.pop(index, None)
            else:
                items[index] = element
            self._value._write([items[key] for key in sorted(items)] if positional else items)

        held = self._items().get(index)
        container = None if held is None else isinstance(held, (list, tuple, dict))
        return _Value(f"{self._value._label}[{index!r}]", lambda: self._items().get(index), write,
                      self._value._writable, container, lambda: getattr(self.as_schema(), "element", None))

    def as_schema(self) -> Any:
        return self._value.as_schema()

    def __len__(self) -> int:
        return len(self._items())

    def at(self, index: Any) -> _Value:
        return self._element(index)

    def remove(self, index: Any) -> _Mapping:
        self._element(index).clear()
        return self

    def as_ordered(self, cb: Any) -> _Mapping:  # positions are read through `as_entries`: cb is not called
        return self

    def as_dict(self, cb: Any) -> _Mapping:  # by position: cb is not called
        if not self._positional():
            _visit(cb, {index: self._element(index) for index in self._items()})
        return self

    def as_entries(self, cb: Any) -> _Mapping:
        _visit(cb, iter([(index, self._element(index)) for index in self._items()]))
        return self


# --- Adjacencies: references ---


def _by_name(field: str) -> dict[str, Any]:
    """Members stored as a dict by name, in declaration order; a member inserted under a name held replaces it."""
    return {"items": lambda data: list(getattr(data, field).values()),
            "store": lambda data, members: setattr(data, field, {m.name: m for m in members})}


def _in_order(field: str) -> dict[str, Any]:
    """Referents stored as a tuple, in order."""
    return {"items": lambda data: list(getattr(data, field)),
            "store": lambda data, members: setattr(data, field, tuple(members))}


def _one(field: str) -> dict[str, Any]:
    """A referent stored in a field, or None: the adjacency holds at most one entry."""
    return {"items": lambda data: [] if getattr(data, field) is None else [getattr(data, field)],
            "store": lambda data, members: setattr(data, field, members[-1] if members else None), "one": True}


def _is_schema(value: Any) -> bool:
    return isinstance(value, S._KINDS)


def _check_held(builder: Any, link: str, referent: Any) -> None:
    """Refuses a link, from a schema object built in a store, to a schema object that store does not hold: a reference
    object no store built is strictly forbidden, and one another store built is that store's ([CAP-109: schemas as linked objects in modules](mbse:mbse-basis/docs/capabilities/CAP-109.md#decided))."""
    store = builder._store
    if store is not None and _builder_for(referent) is not None and not store.holds(referent):
        raise TypeError(f"link {link!r} cannot link {referent!r}: the store does not hold it; build it in the store, or "
                        "link one it holds (a basic scalar is the store's own: store.Schemas.OfInt, ...)")


class _Members:
    """A member for an adjacency of the meta-schema, whose entries link the schema object being built and, at `link`,
    another (the referent). `items` and `store` read and write the referents from and to however the data stores
    them; `accepts` says which objects `link` may link, and `build` how a callback given to it builds one: through a
    builder (a class, given lazily), or not at all (None: it links an object that exists). `one`: at most one entry,
    as a `unique` clause of its relation makes it. `keyed`: the relation's entries have one property, `name`, of string
    schema, which names the referent within the schema object (the data keeps it as the referent's `name`). `owned`: each
    referent belongs to the schema object alone (keyed ones do), so that a clone of it has clones of them. `names`, for
    a keyed adjacency whose data keeps its entries' names apart from its referents (a module's), reads and writes them:
    `(name_of(data, referent), rename(data, referent, name))`. `extensible`: an extension may add entries to it, after
    those it holds ([CAP-116: framework schemas extended, checked](mbse:mbse-basis/docs/capabilities/CAP-116.md))."""

    name: str

    def __init__(self, link: str, *, items: Callable[[Any], list[Any]], store: Callable[[Any, list[Any]], None],
                 accepts: Callable[[Any], bool], build: Any = None, one: bool = False, keyed: bool = False,
                 owned: bool | None = None, names: tuple[Callable[..., Any], Callable[..., Any]] | None = None,
                 extensible: bool = False):
        self.link, self.items, self.store, self.accepts, self.build, self.one = link, items, store, accepts, build, one
        self.keyed, self.owned, self.extensible = keyed, keyed if owned is None else owned, extensible
        self.extension: tuple[Any, str, str] | None = None  # an extension's: its relation, its object's link, the other
        self.name_of, self.rename = names or (
            lambda data, referent: getattr(referent, "name", None) or None,
            lambda data, referent, name: setattr(referent, "name", name),
        )

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    def __get__(self, builder: Any, owner: type | None = None) -> Any:
        return self if builder is None else _AdjacencyMember(builder, self)

    def referents(self, data: Any) -> list[Any]:
        """The objects its entries link at `link`."""
        return self.items(data)

    def links(self, value: Any) -> bool:
        """Whether an entry's link may link `value`."""
        return self.accepts(value)


class _Records(_Members):
    """An adjacency whose entries the data holds as records (a union's branches, an intersection's parts): each entry
    links, at `link`, a schema that exists, its schema, and carries the record's other `fields` as its properties, its
    `name` and `description`; no object of its own stands between (docs/proposals/store-overhaul, Decided, 4). A record
    is never written in place: an entry written gives its data a new one."""

    def __init__(self, link: str, record: type, fields: tuple[str, ...], noun: str, **kwargs: Any):
        super().__init__(link, accepts=lambda value: isinstance(value, record), keyed=True, owned=False, **kwargs)
        self.record, self.fields, self.noun = record, fields, noun

    def referents(self, data: Any) -> list[Any]:
        return [record.schema for record in self.items(data)]

    def links(self, value: Any) -> bool:
        return _is_schema(value)


def _holds_record(held: list[Any], record: Any) -> bool:
    """Whether `held` has a branch or a part equal to `record`: of its name, its schema and its description. Its relation is
    a set, so that adding it again is elided ([CAP-155: `unique` clauses on relation schemas govern relation cardinality](mbse:mbse-basis/docs/capabilities/CAP-155.md))."""
    return any(other.name == record.name and other.schema is record.schema and other.description == record.description
               for other in held)


class _AdjacencyMember(_Unassignable):
    """`Visitors.OfAdjacency` over one adjacency of the schema object a builder builds: iterated, its entries."""

    def __init__(self, builder: _Builder[Any], members: _Members):
        self._builder, self._members = builder, members

    def _held(self) -> list[Any]:
        return self._members.items(self._builder._working)

    def _store(self, referents: list[Any]) -> None:
        self._members.store(self._builder._working, referents)
        self._builder._written.append(self._members)

    def _replace(self, index: int, referent: Any) -> None:
        if isinstance(self._members, _Extension):  # an entry relinked keeps its properties
            entries = self._entries()
            entries[index] = (referent, entries[index][1])
            self._put(entries)
            return
        referents = self._held()
        referents[index] = referent
        self._store(referents)

    def _entries(self) -> list[tuple[Any, dict[str, Any]]]:
        """An extension's entries, each what it links and its properties' values (`_Extension.entries`)."""
        return self._members.entries(self._builder._working)  # type: ignore[attr-defined]

    def _put(self, entries: list[tuple[Any, dict[str, Any]]]) -> None:
        self._members.put(self._builder._working, entries)  # type: ignore[attr-defined]
        self._builder._written.append(self._members)

    def _add(self, referent: Any, values: dict[str, Any]) -> None:
        """Adds an extension's entry, linking `referent`, with its properties' `values`: elided where one held links it
        with equal values, as a relation holding a set elides it (CAP-117)."""
        values = Proxies._finalized(values)
        entries = self._entries()
        if not any(held is referent and _same_values(held_values, values) for held, held_values in entries):
            self._put([*entries, (referent, values)])

    def as_schema(self) -> Any:
        meta = self._builder.as_schema()
        return None if meta is None else meta.adjacencies.get(self._members.name)

    def __iter__(self) -> Iterator[_Entry]:
        if isinstance(self._members, _Extension):
            return iter([_Entry(self, index, referent, values)
                         for index, (referent, values) in enumerate(self._entries())])
        return iter([_Entry(self, index, referent) for index, referent in enumerate(self._held())])

    def as_iterable(self, cb: Any) -> _AdjacencyMember:
        _visit(cb, iter(self))
        return self

    def insert(self, spec: Any) -> _AdjacencyMember:
        """Adds an entry, linking a referent: given to the entry's link, or built through it; an entry linking a
        referent held is elided, an extension's where its properties are equal too (CAP-117). Where the adjacency holds
        at most one entry, it must be removed before another."""
        if not self._builder._writable:  # skipped, as its mode does not permit it (CAP-346)
            return self
        entry = _Entry(self)
        if _is_function(spec):
            _visit(spec, entry)
        elif isinstance(spec, _Entry):
            entry._referent, entry._name, entry._values = spec._referent, spec._name, dict(spec._values)
        else:
            raise TypeError(f"an entry, or a callback taking one, is expected; got {spec!r}")
        if isinstance(self._members, _Records):  # a record may lack its schema: validation reports it
            if not _holds_record(self._held(), entry._referent):
                self._store([*self._held(), entry._referent])
            return self
        if entry._referent is None:
            raise ValueError(f"link {self._members.link!r} is not set")
        if isinstance(self._members, _Extension):
            self._add(entry._referent, entry._values)
            return self
        if self._members.keyed and entry._name is not None:
            self._members.rename(self._builder._working, entry._referent, entry._name)
        held = self._held()
        if any(referent is entry._referent for referent in held):
            return self
        if self._members.one and held:
            raise ValueError(f"{self._members.name!r} holds one entry; remove it before inserting another")
        self._store([*held, entry._referent])
        return self

    def remove(self, spec: Any) -> _AdjacencyMember:
        """Removes every entry that agrees with `spec`: an entry, linking the same referent, or a template, whose link
        agrees with every property its callback writes."""
        if not self._builder._writable:
            return self
        if _is_function(spec):
            template = _Entry(self)
            _visit(spec, template)
        elif isinstance(spec, _Entry):
            template = spec
        else:
            raise TypeError(f"an entry, or a callback taking one, is expected; got {spec!r}")
        if isinstance(self._members, _Extension):
            self._put([(referent, values) for referent, values in self._entries()
                       if not template._agrees(referent, values)])
            return self
        self._store([referent for referent in self._held() if not template._agrees(referent)])
        return self

    def clear(self) -> _AdjacencyMember:
        """Removes every entry."""
        if not self._builder._writable:
            return self
        self._store([])
        return self

    def __call__(self, spec: Any) -> Any:
        """Called with a callback, it visits through it. Called with an iterable, a shorthand, each item inserted, or
        replacing the entry held where the relation allows one only: an entry (the entry shorthand), or, where the
        relation has two links (the peer shorthand), a `Specs.Callback[OfThem.Visitor]`: the object to link, or a
        callable handed `_Them`, through which it sets the entry's properties, its link, and the linked object's
        members."""
        if _is_function(spec):
            _visit(spec, self)
            return self._builder
        if isinstance(spec, Mapping):
            spec = self._keyed(spec)
        if isinstance(spec, (str, bytes)) or not isinstance(spec, Iterable):
            raise TypeError(f"{self._members.name!r} takes an iterable of what it links, or of entries, a mapping, or a "
                            f"callback taking the adjacency; got {spec!r}")
        if not self._builder._writable:
            return self._builder
        for item in spec:
            item = Proxies._deref(item)
            values: dict[str, Any] = {}  # an extension's entry's properties (CAP-117)
            if isinstance(item, _Entry):
                referent, name, values = item._referent, item._name, item._values
            else:  # every relation between schema objects has two links: the peer shorthand
                if _is_function(item):
                    them = _Them(self)
                    _visit(item, them)
                    referent, name = them._result()
                    values = them._entry._values
                elif self._members.accepts(item):
                    referent, name = item, None
                else:
                    raise TypeError(f"link {self._members.link!r} cannot link {item!r}")
            if isinstance(self._members, _Records):
                _check_held(self._builder, self._members.link, referent.schema)
                if not _holds_record(self._held(), referent):
                    self._store([*self._held(), referent])
                continue
            _check_held(self._builder, self._members.link, referent)
            if isinstance(self._members, _Extension):
                self._add(referent, values)
                continue
            if self._members.keyed and name is not None:
                self._members.rename(self._builder._working, referent, name)
            held = self._held()
            if any(other is referent for other in held):
                continue
            self._store([referent] if self._members.one else [*held, referent])
        return self._builder

    def _keyed(self, mapping: Mapping[Any, Any]) -> list[Any]:
        """A mapping, as the peer shorthand: each item an entry, its key the value of the relation's one property, its
        value given to the entry (mappings for keyed adjacencies, [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md#decided))."""
        schema = self.as_schema()
        if schema is None and self._members.keyed:  # a bootstrap's, before its plain schema is made: keyed by `name`
            key = "name"
        else:
            relation = schema.relation
            if len(relation.entry.links) != 2 or len(relation.entry.properties) != 1:
                raise TypeError(f"{self._members.name!r} takes a mapping only where its relation has two links and one "
                                "property")
            key = next(iter(relation.entry.properties))
        members = self._members
        builder_class = members.build() if members.build is not None else None
        plain = self._builder._store._meta if self._builder._store is not None else _TEMPLATE
        object_meta = getattr(plain, builder_class._meta) if builder_class is not None else None
        store = self._builder._store
        own = {} if builder_class is None else {  # its class's members, and those its store's extensions added
            **builder_class._members_, **(store._added.get(builder_class, {}) if store is not None else {})}

        def item(name: Any, value: Any) -> Any:
            def write(them: _Them) -> None:
                getattr(them, key)(name)
                given = Proxies._deref(value)
                takers = [] if object_meta is None or _is_function(given) else [
                    (member_name, isinstance(member, _Members),
                     member.links(given) if isinstance(member, _Members) else
                     member_name in object_meta.properties and Proxies._holds(object_meta.properties[member_name].schema, given))
                    for member_name, member in own.items() if member_name != key]
                Proxies._given(them, given, members.link, not _is_function(given) and members.accepts(given), takers)
            return write

        return [item(name, value) for name, value in mapping.items()]

    def __repr__(self) -> str:
        return f"<adjacency {self._members.name!r}>"


class _Entry(_Unassignable):
    """`Visitors.OfEntry`: one entry of an adjacency. Its link to the referent is a member (`e.property`), and so is each
    property of an extension's relation's entries (`e.after`, [CAP-117: extension adjacencies to any relation](mbse:mbse-basis/docs/capabilities/CAP-117.md)); the link to the schema
    object being built is filled by the adjacency."""

    def __init__(self, adjacency: _AdjacencyMember, index: int | None = None, referent: Any = None,
                 values: dict[str, Any] | None = None):
        members = adjacency._members
        if referent is None and isinstance(members, _Records):
            referent = members.record()  # a record of nothing yet, written in place until it is inserted
        self._adjacency, self._index, self._referent = adjacency, index, referent
        self._values: dict[str, Any] = dict(values or {})  # an extension's entry's properties' values (CAP-117)
        self._template: list[Any] | None = None  # what the callback that built the referent wrote
        self._name: str | None = None  # the name written (`env.name`), where the entries are keyed
        self._fields: set[str] = set()  # the fields of a record written, and its link, as `link`

    def _records(self) -> _Records | None:
        members = self._adjacency._members
        return members if isinstance(members, _Records) else None

    def _linked(self) -> Any:
        """The object its link links: a record's schema, or the referent."""
        return self._referent.schema if self._records() is not None else self._referent

    def as_schema(self) -> Any:
        schema = self._adjacency.as_schema()
        return None if schema is None else schema.relation.entry

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name == self._adjacency._members.link:
            return _Link(self)
        prop = self._property(name)
        if prop is not None:
            return self._extension_property(name, prop)
        records = self._records()
        if (name == "name" and self._adjacency._members.keyed) or (records is not None and name in records.fields):
            return _EntryField(self, name)
        return _Empty(f"{name!r} is not a link this entry can set, nor a property of the relation")

    def _property(self, name: str) -> Any:
        """A property of an extension's relation's entries, by name; None where there is none."""
        members = self._adjacency._members
        return members.relation.entry.properties.get(name) if isinstance(members, _Extension) else None

    def _extension_property(self, name: str, prop: Any) -> Proxies._Property:
        """`Visitors.OfProperty` over a property of an extension's entry, as a proxy's entry builder has it: of an entry
        held, through a writable builder, the values the builder's working copy holds, so that a write is the builder's
        (CAP-117)."""
        adjacency = self._adjacency
        builder = adjacency._builder
        if self._index is not None and builder._writable:
            entries = adjacency._entries()
            adjacency._members.put(builder._working, entries)  # type: ignore[attr-defined]
            self._values = entries[self._index][1]
        written = (lambda: builder._written.append(adjacency._members)) if self._index is not None else None
        return Proxies._Property(self._values, name, prop, builder._store, self, builder._writable, written)

    def _named(self) -> str | None:
        """The entry's name: the one written, else its referent's."""
        if self._name is not None:
            return self._name
        adjacency = self._adjacency
        return adjacency._members.name_of(adjacency._builder._working, self._referent)

    def _field(self, name: str) -> Any:
        """A property of the entry: its name, or a field of its record."""
        return self._named() if name == "name" else getattr(self._referent, name)

    def _write(self, name: str, value: Any) -> None:
        if self._records() is None:
            self._rename(value)
            return
        if value is not None and (not isinstance(value, str) or (name == "name" and not value)):
            raise TypeError(f"a name is non-empty text, got {value!r}" if name == "name" else
                            f"property {name!r} holds str, got {type(value).__name__}")
        self._fields.add(name)
        self._replace(**{name: "" if name == "name" and value is None else value})

    def _replace(self, **fields: Any) -> None:
        """Gives a record's entry a new record, with `fields` written: in the adjacency's place, where it is held."""
        if self._index is not None and not self._adjacency._builder._writable:
            return
        self._referent = dataclasses.replace(self._referent, **fields)
        if self._index is not None:
            self._adjacency._replace(self._index, self._referent)

    def _rename(self, name: str | None) -> None:
        if name is not None and (not isinstance(name, str) or not name):
            raise TypeError(f"a name is non-empty text, got {name!r}")
        if self._index is not None and not self._adjacency._builder._writable:
            return
        self._name = name
        if self._index is not None:  # an entry held: its referent is renamed in place
            self._adjacency._members.rename(self._adjacency._builder._working, self._referent, name or "")
            self._adjacency._store(self._adjacency._held())

    def _relink(self, referent: Any, template: list[Any] | None) -> None:
        if self._records() is not None:  # a record's link is its schema
            self._fields.add(self._adjacency._members.link)
            self._replace(schema=referent)
            return
        self._referent, self._template = referent, template
        if self._index is not None:  # an entry held: the adjacency links the referent in its place
            self._adjacency._replace(self._index, referent)

    def _agrees(self, referent: Any, values: dict[str, Any] | None = None) -> bool:
        if isinstance(self._adjacency._members, _Extension):  # what it links, if set, and each property written agree
            return ((self._referent is None or referent is self._referent)
                    and all(name in values and Proxies._scalar_key(values[name]) == Proxies._scalar_key(value)
                            for name, value in Proxies._finalized(self._values).items()))  # type: ignore[operator]
        if self._records() is not None:  # each field written, and the schema linked, agree; an entry held, itself
            if self._index is not None:
                return referent is self._referent
            link = self._adjacency._members.link
            return all((referent.schema is self._referent.schema) if name == link else
                       getattr(referent, name) == getattr(self._referent, name) for name in self._fields)
        if self._name is not None and getattr(referent, "name", None) != self._name:
            return False
        if self._referent is None:
            return True
        if self._template is None:
            return referent is self._referent
        return all(_same(member.get(referent), member.get(self._referent)) if isinstance(member, _Prop) else
                   len(held := member.items(referent)) == len(wanted := member.items(self._referent))
                   and all(_same(a, b) for a, b in zip(held, wanted))
                   for member in self._template)

    def __repr__(self) -> str:
        return f"<entry of {self._adjacency._members.name!r}>"


class _EntryField(_Dunders):
    """`Visitors.OfProperty` over a property of an entry: its name, the one property of a keyed adjacency's entries, or
    a field of a record's (its description)."""

    def __init__(self, entry: _Entry, name: str):
        self._entry, self._name, self._writable = entry, name, entry._adjacency._builder._writable

    def _held(self) -> Any:
        return self._entry._field(self._name)

    def _scalar(self) -> Any:
        return self._held()

    def _label(self) -> str:
        return f"property {self._name!r}"

    def as_schema(self) -> Any:
        entry = self._entry.as_schema()
        return None if entry is None else entry.properties.get(self._name)

    def get(self) -> Any:
        return self._held()

    def as_value(self, cb: Any) -> _EntryField:
        if _is_function(cb):
            _visit(cb, _Value(self._label(), self._held, lambda value: self._entry._write(self._name, value),
                              self._writable, False, lambda: getattr(self.as_schema(), "schema", None)))
        else:
            self._entry._write(self._name, cb)
        return self

    def as_scalar(self, cb: Any) -> _EntryField:
        return self.as_value(lambda value: value.as_scalar(cb))

    def __call__(self, spec: Any) -> _Entry:
        if _is_function(spec):
            _visit(spec, self)
        else:
            self.as_value(spec)
        return self._entry


class _Them(_Unassignable):
    """`OfThem.Visitor`, for one item of the peer shorthand: an entry of a relation of two links, and the object it links
    (them). Its members are the entry's properties (`t.name`), its link (`t.property`, to link an object that exists),
    and the members of the object it links (`t.schema`), which are written through that object's builder: a new one, or,
    where the link is set, that one, updated. Each, called, returns the visitor."""

    def __init__(self, adjacency: _AdjacencyMember):
        self._entry = _Entry(adjacency)
        self._object: _Builder[Any] | None = None

    def as_schema(self) -> Any:
        return self._entry.as_schema()

    def _builder(self) -> _Builder[Any]:
        if self._object is None:
            members = self._entry._adjacency._members
            if members.build is None:
                raise TypeError(f"link {members.link!r} links an object that exists: link it, not its members")
            builder_class, referent = members.build(), self._entry._referent
            store = self._entry._adjacency._builder._store
            self._object = builder_class(referent, True, store)
        return self._object

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        members = self._entry._adjacency._members
        if (name == members.link or (name == "name" and members.keyed) or self._entry._property(name) is not None
                or (isinstance(members, _Records) and name in members.fields)):
            return _Chained(getattr(self._entry, name), self, name == members.link)
        return _Chained(getattr(self._builder(), name), self, False)

    def _result(self) -> tuple[Any, str | None]:
        """The object linked: the one given, built, or updated; and the entry's name. A record's entry gives its record."""
        if self._entry._records() is not None:  # a record may lack its schema: validation reports it
            return self._entry._referent, None
        builder, referent = self._object, self._entry._referent
        if builder is None and referent is None and self._entry._adjacency._members.build is not None:
            builder = self._builder()  # nothing linked or written: a new object, with nothing but its entry's name
        if builder is not None and (builder._written or referent is None):
            referent = builder._edited() if builder._original is not None else builder.create()
        if referent is None:
            raise ValueError(f"link {self._entry._adjacency._members.link!r} is not set")
        return referent, self._entry._name


class _Chained(_Unassignable):
    """A member read through `_Them`: read as the member itself; called, it writes through the member and returns the
    `_Them` visitor, so that an item's clauses chain."""

    def __init__(self, member: Any, them: _Them, link: bool):
        self._member, self._them, self._link = member, them, link

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._member, name)

    def __call__(self, spec: Any) -> _Them:
        if self._link:
            if self._them._object is not None and self._them._object._written:
                raise ValueError("link the object before writing its members")
            self._them._object = None  # the members written next are the linked object's
        self._member(spec)
        return self._them


class _Link(_Unassignable):
    """An entry's link to its referent, a `Visitors.OfObject`: read, the referent, read-only, through its builder;
    called with a Spec, it links the referent given, or builds one through the callback: a new one, or, where the
    entry links one, that one, updated."""

    def __init__(self, entry: _Entry):
        self._entry = entry

    def _members(self) -> _Members:
        return self._entry._adjacency._members

    def _target(self) -> Any:
        referent = self._entry._linked()
        if referent is None:
            return _Empty(f"link {self._members().link!r} is not set")
        builder = _builder_for(referent)
        if builder is None:
            return referent  # data, which an extension's relation links: a proxy, read-only as data instances are
        return builder(referent, False, self._entry._adjacency._builder._store)  # read in the store that links it

    def as_schema(self) -> Any:
        return self._target().as_schema()

    @property
    def as_properties(self) -> Any:
        return self._target().as_properties

    def as_adjacencies(self, cb: Any) -> _Link:
        self._target().as_adjacencies(cb)
        return self

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._target(), name)

    def __call__(self, spec: Any) -> _Entry:
        entry, members = self._entry, self._members()
        if entry._index is not None and not entry._adjacency._builder._writable:
            return entry
        if entry._records() is not None and isinstance(spec, (list, tuple)):  # a reference: a list of what it links
            if len(spec) != 1:
                raise TypeError(f"link {members.link!r} links one schema, got {len(spec)}")
            (spec,) = spec
        if _is_function(spec):
            if members.build is None:
                raise TypeError(f"link {members.link!r} links an object that exists: give it, not a callback")
            result, written = _build(members.build(), entry._referent, spec, entry._adjacency._builder._store)
            if result is not None:
                entry._relink(result, written)
            return entry
        spec = Proxies._deref(spec)
        referent = spec._entry._linked() if isinstance(spec, _Link) else spec
        if not members.links(referent):
            raise TypeError(f"link {members.link!r} cannot link {referent!r}")
        _check_held(entry._adjacency._builder, members.link, referent)
        entry._relink(referent, None)
        return entry

    def __repr__(self) -> str:
        return f"<link {self._members().link!r}>"


def _build(builder_class: type, current: Any, cb: Any, store: Store | None = None) -> tuple[Any, list[Any]]:
    """Builds a link's referent through a builder of `builder_class` handed to `cb`: a new referent, or the one linked,
    updated where `cb` writes; with what `cb` wrote. None where it edits the one linked and writes nothing."""
    builder = builder_class(current, True, store)
    _visit(cb, builder)
    if current is not None and not builder._written:
        return None, []
    return (builder._edited() if current is not None else builder.create()), builder._written


# --- Builders ---


class _Builder(_Unassignable, Generic[D]):
    """A writable `Visitors.OfObject` over a plain schema (`_meta`, its name in `Schemas`), building its data (`_data`).
    Read-only, it reads the data it is given and refuses every write: a referent read through a link is."""

    _data: ClassVar[type]
    _meta: ClassVar[str]
    _noun: ClassVar[str]
    _members_: ClassVar[dict[str, _Prop | _Members]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls._members_ = {name: member for base in reversed(cls.__mro__) for name, member in vars(base).items()
                         if isinstance(member, (_Prop, _Members))}

    def __init__(self, original: D | None = None, writable: bool = True, store: Store | None = None):
        original = Proxies._deref(original)
        if original is not None and not isinstance(original, self._data):
            raise TypeError(f"a builder of {self._noun} is given {original!r}")
        self._original, self._writable, self._store = original, writable, store
        added = store._added.get(type(self)) if store is not None else None
        if added:  # the members its store's extensions added to its plain schema: the store's own
            self._members_ = {**type(self)._members_, **added}
        self._written: list[Any] = []  # the members written, in order
        self._working = self._make()
        if original is not None:  # within a transaction, what its writes so far make of it (Object identity, 96)
            self._update(self._working, store._pending(original) if store is not None else original)

    def _make(self) -> D:
        return self._data()

    def _update(self, target: D, source: D) -> int:
        """Writes `source`'s fields into `target`, copying the containers it holds, never the objects they reference;
        the number of fields that held something else."""
        changed = 0
        for field_ in dataclasses.fields(source):  # type: ignore[arg-type]
            old, new = getattr(target, field_.name), getattr(source, field_.name)
            changed += old is not new
            setattr(target, field_.name, S._copy(new))
        for member in self._members_.values():  # the members an extension added, which no field holds
            if isinstance(member, _Prop) and member.extension:
                member.put(target, S._copy(member.get(source)))
            elif isinstance(member, _Extension):  # each entry's properties its own, which a write changes in place
                member.put(target, [(referent, dict(values)) for referent, values in member.entries(source, self._store)])
        return changed

    def _finalize(self, target: D) -> D:
        return target

    def create(self) -> D:
        """Returns new data. Only valid without data given."""
        if self._original is not None:
            raise ValueError("create() is only valid without a source instance; use clone() or update()")
        return self._detached(self._held(self._finalize(self._working)))

    def clone(self) -> D:
        """Returns new data, leaving the data given as it is. Only valid with data given."""
        if self._original is None:
            raise ValueError("clone() is only valid with a source instance")
        self._clone_members()
        return self._detached(self._held(self._finalize(self._working)))

    def _detached(self, data: D) -> D:
        """`data`, finalized, which the builder no longer writes: it goes on working on a copy, so that finalizing it again
        gives other data."""
        self._working = self._make()
        self._update(self._working, data)
        return data

    def _clone_members(self) -> None:
        """A member has one owner, and a schema object with no name of its own is linked by one object alone: a clone
        has its own of each, cloned; those it shares by other means (an object schema's inherited members) stay shared,
        and so does what has a name of its own."""
        for members in self._members_.values():
            if not isinstance(members, _Members) or members.extension is not None:
                continue
            shared = self._shared(members)

            def cloned(referent: Any, members: _Members = members) -> Any:
                builder_class = _builder_for(referent)
                if (id(referent) in shared or builder_class is None or _named(referent)
                        or (self._store is not None and self._store.framework(referent))):
                    return referent
                return builder_class(referent, True, self._store).clone()

            if isinstance(members, _Records):
                members.store(self._working, [dataclasses.replace(record, schema=cloned(record.schema))
                                              for record in members.items(self._working)])
            else:
                members.store(self._working, [cloned(referent) for referent in members.items(self._working)])

    def _shared(self, members: _Members) -> set[int]:
        """The referents of `members` a clone shares with the original rather than owns."""
        return set()

    def update(self) -> D:
        """Writes the builder's state into the data given, and returns it. Only valid with data given."""
        if self._original is None:
            raise ValueError("update() is only valid with a source instance")
        if self._store is not None:
            self._store._permit(self)
            if self._store._defers(self):  # a schema object that existed before the transaction open: at its commit,
                # but for its entries in an extension's relations, which the transaction's proposals hold, as data's
                # are: written now, so that they are read, and committed, with the data they link
                _settle_pending(self._original, self._working.__dict__.get("_pending"), self._store)
                return self._original
        self._update(self._original, self._working)
        return self._held(self._finalize(self._original))

    def _held(self, data: D) -> D:
        """`data`, held by its store where it is built in one, which refuses it where it would share an object with no
        name of its own; the values of its extensions' properties built."""
        extended = data.__dict__.get("_extended", {})
        for member in self._members_.values():
            if isinstance(member, _ValueProp) and member.name in extended:
                member.put(data, member.get(data))
        return _settle_extended(self._store._hold(data) if self._store is not None else data, self._store)

    def _edited(self) -> D:
        """A referent edited through its link: updated, as a reference object is."""
        return self.update()

    def _write(self, prop: _Prop, value: Any) -> None:
        if not self._writable:  # skipped: a referent read through a link is read-only (CAP-346)
            return
        prop.put(self._working, value)
        self._written.append(prop)

    def as_schema(self) -> Any:
        """Its plain schema (`Schemas.OfObject`, ...): its store's, or, outside a store, the template's."""
        return getattr(self._store._meta if self._store is not None else _TEMPLATE, self._meta, None)

    def _ordered(self, kind: type, declared: str) -> list[str]:
        """The names of the members of `kind`, in the order the meta-schema declares them (its `declared` dict)."""
        meta = self.as_schema()
        names = [name for name, member in self._members_.items() if isinstance(member, kind)]
        order = list(getattr(meta, declared, {}))
        return sorted(names, key=lambda name: order.index(name) if name in order else len(order))

    @property
    def as_properties(self) -> _Properties:
        present = [getattr(self, name) for name in self._ordered(_Prop, "properties")
                   if self._members_[name].get(self._working) is not None]
        return _Properties(self, present)

    def as_adjacencies(self, cb: Any) -> Any:
        for name in self._ordered(_Members, "adjacencies"):
            _visit(cb, getattr(self, name))
        return self

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        member = self.__dict__.get("_members_", {}).get(name)  # one its store's extensions added
        if member is not None:
            return member.__get__(self, type(self))
        return _Empty(f"{name!r} is not a member of {self._noun}'s builder")

    def __repr__(self) -> str:
        return f"<builder of {self._noun}>"


def _schema(field: str = "schema") -> _Members:
    """The adjacency to the schema of something's values, of any kind (`Schemas.HasSchema`): a schema that exists, such
    as the store's `Schemas.OfInt`."""
    return _Members("schema", accepts=_is_schema, **_one(field))


def _extension_property(prop: S.OfProperty.Data) -> _Prop:
    """A property an extension declares on a plain schema, held on each schema object apart from its fields: a
    scalar, or a container where its schema is one; a value object, union value or intersection value where its schema
    is one (`_ValueProp`), as `References.install` gives `Schemas.OfSymbol` its `reference`."""
    name = prop.name
    get = lambda data: Proxies._built(data.__dict__.get("_extended", {}).get(name))  # noqa: E731
    put = lambda data, value: data.__dict__.setdefault("_extended", {}).__setitem__(name, value)  # noqa: E731
    if isinstance(prop.schema, Proxies.RECORD_KINDS):
        member: _Prop = _ValueProp(prop, get=get, put=put)
    else:
        member = _Prop(get=get, put=put, container=isinstance(prop.schema, S.OfContainer.Data))
    member.extension = True
    return member


class _ValueProp(_Prop):
    """An extension's property whose value is a value object, a union value or an intersection value: its member is
    data's (`Proxies._Property`), over the values the schema object holds apart from its fields, which a builder
    finalizes (`_held`)."""

    def __init__(self, prop: S.OfProperty.Data, **kwargs: Any):
        super().__init__(**kwargs)
        self.prop = prop

    def __get__(self, builder: Any, owner: type | None = None) -> Any:  # an extension's: read through a builder alone
        values = builder._working.__dict__.setdefault("_extended", {})
        return Proxies._Property(values, self.name, self.prop, builder._store, builder, builder._writable,
                                 lambda: builder._written.append(self))


class _SpecProp(_ValueProp):
    """A pattern's spec ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)): the property `spec` that `Mutations.install` adds to
    `Schemas.OfPattern`, a container of `Mutations.OfPattern`s, held as an extension's property is, apart from the data's
    fields. Its member is data's `Visitors.OfProperty` (`_Spec`), which, called, records what it is given as items."""

    def __init__(self) -> None:
        super().__init__(None, get=lambda data: Proxies._built(data.__dict__.get("_extended", {}).get("spec")),
                         put=lambda data, value: data.__dict__.setdefault("_extended", {}).__setitem__("spec", value))
        self.extension = True

    def __get__(self, builder: Any, owner: type | None = None) -> Any:
        prop = builder.as_schema().properties.get("spec")
        if prop is None:  # outside a store, whose `Mutations.install` adds it
            return _Spec.outside
        values = builder._working.__dict__.setdefault("_extended", {})
        return _Spec(values, "spec", prop, builder._store, builder, builder._writable,
                     lambda: builder._written.append(self))


class _Spec(Proxies._Property):
    """`Visitors.OfProperty` over a pattern's spec. Called, it adds items: each callback given, in order, handed the
    frame, whose members are the symbols declared so far, each the visitor of the object it binds, which records what it
    is given (object identity 76, 95 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided)); each mapping an item as plain data, read within
    the symbols' schemas; given a spec, it holds it in place of its own. Each item is written through the `Mutations`
    builders."""

    @staticmethod
    def outside(specs: Any) -> Any:
        raise TypeError("a spec is written in a store, whose schemas its symbols name")

    def __call__(self, specs: Any) -> Any:
        from . import Plain, Transactions

        builder = self._parent
        if not builder._writable:
            return builder
        store = self._store
        if isinstance(Proxies._durable(specs), Proxies._Containing):
            self.as_value(specs)
            return builder
        symbols = builder._working.symbols
        items = [specs] if _is_function(specs) else list(specs)
        written = [self._read(store, symbols, item) if isinstance(item, Mapping) else
                   Transactions._recorded(store, symbols, item) for item in items]
        if written:
            Plain._append(self, written)
        return builder

    @staticmethod
    def _read(store: Any, symbols: Any, item: Any) -> Any:
        """An item given as plain data, read within the symbols' schemas, as its writer."""
        from . import Plain

        ((_, decoded),) = Plain._spec_read(store, symbols, [dict(item)]).items
        return lambda element: Plain._put(element, decoded)


def _extension_other(adjacency: S.OfAdjacency.Data) -> str:
    """The link an extension's adjacency reaches through, the one of its relation's two that is not `me`; refused where
    the relation has other than two links, which [CAP-117: extension adjacencies to any relation](mbse:mbse-basis/docs/capabilities/CAP-117.md) leaves open. Its
    entries may have properties (CAP-117)."""
    relation = adjacency.relation
    links = list(relation.entry.links)
    if len(links) != 2:
        raise TypeError(f"an extension's adjacency {adjacency.name!r} is to a relation of two links, got {relation.name!r} "
                        f"of {len(links)}")
    return next(link for link in links if link != adjacency.me)


def _check_extensions(store: Store, before: dict[int, set[str]]) -> None:
    """Refuses a transaction's updates of schema objects that gave a plain schema an adjacency that `_extend_builders`
    would refuse once it had committed: `before` holds each plain schema's adjacencies' names before them, by its id."""
    for meta in vars(store._meta).values():
        if isinstance(meta, S.OfObject.Data):
            for name, adjacency in meta.adjacencies.items():
                if name not in before[id(meta)]:
                    _extension_other(adjacency)


def _same_values(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Whether two entries' properties are equal: the same names, each value equal by its schema (CAP-111)."""
    return a.keys() == b.keys() and all(Proxies._scalar_key(a[name]) == Proxies._scalar_key(b[name]) for name in a)


class _Extension(_Members):
    """An adjacency an extension added to a meta-schema: its entries are shared with the objects they link, as a proxy's
    are, each held in the index of every object it links (Proxies' `_add_entry`), so that both ends see one entry. Its
    relation has two links, the schema object's (`me`) and the other, and may have properties
    ([CAP-117: extension adjacencies to any relation](mbse:mbse-basis/docs/capabilities/CAP-117.md)): an entry is what it links and its properties' values (`entries`). A builder writes
    them to its working copy (`put`); finalized, the schema object's entries are made to agree with them
    (`_settle_pending`)."""

    def __init__(self, adjacency: S.OfAdjacency.Data):
        other = _extension_other(adjacency)
        super().__init__(other, items=lambda data, store=None: [referent for referent, _ in self.entries(data, store)],
                         store=lambda data, referents: self.put(data, [(referent, {}) for referent in referents]),
                         accepts=lambda value: True, extensible=True)
        self.relation, self.me = adjacency.relation, adjacency.me
        self.extension = (adjacency.relation, adjacency.me, other)

    def entries(self, data: Any, store: Any = None) -> list[tuple[Any, dict[str, Any]]]:
        """Its entries, each what it links and its properties' values: those its builder wrote, else those held, in the
        store given, else the one holding it (a framework schema's entries are its store's)."""
        pending = data.__dict__.get("_pending", {})
        if self.name in pending:
            return list(pending[self.name])
        store = store if store is not None else data.__dict__.get("_held_by")
        if store is None:  # a schema object no store holds yet, which links nothing
            return []
        return [(entry._links[self.link], dict(entry._properties))
                for entry in Proxies._linking(self.relation, self.me, data, store)]

    def put(self, data: Any, entries: list[tuple[Any, dict[str, Any]]]) -> None:
        data.__dict__.setdefault("_pending", {})[self.name] = list(entries)


def _settle_extended(data: Any, store: Any) -> Any:
    """Makes a schema object's entries in the relations an extension added agree with what its builder wrote, in its
    builder's store."""
    _settle_pending(data, data.__dict__.pop("_pending", None), store)
    return data


def _settle_pending(data: Any, pending: dict[str, list[tuple[Any, dict[str, Any]]]] | None, store: Any) -> None:
    """Makes a schema object's entries in the relations an extension added agree with `pending`, what a builder wrote
    to them, by adjacency: each an entry's other end and its properties' values. An entry held that agrees with none is
    removed, and one written that none held agrees with added (CAP-117)."""
    if not pending:
        return
    added = store._added.get(_builder_for(data), {})
    for name, entries in pending.items():
        relation, me, other = added[name].extension
        wanted = [Proxies._Entry(relation, {me: data, other: referent}, values) for referent, values in entries]
        values = {entry._value() for entry in wanted}
        held = Proxies._linking(relation, me, data, store)
        Proxies._discard(id(relation), [entry for entry in held if entry._value() not in values], store)
        kept = {entry._value() for entry in held}
        for entry in wanted:
            if entry._value() not in kept:
                Proxies._add_entry(relation, entry, store)


def _extend_builders(store: Store, before: dict[int, tuple[set[str], set[str]]]) -> None:
    """Gives each schema builder in `store` the members an extension added to its plain schema (or one it refines):
    `before` holds each plain schema's names before the extension, by its id."""
    for builder_class in set(_BUILDERS.values()):
        meta = getattr(store._meta, builder_class._meta)
        properties, adjacencies = before[id(meta)]
        added = store._added.setdefault(builder_class, {})
        members: dict[str, Any] = {name: _extension_property(prop) for name, prop in meta.properties.items()
                                   if name not in properties and name not in builder_class._members_}
        members.update({name: _Extension(adjacency) for name, adjacency in meta.adjacencies.items()
                        if name not in adjacencies and name not in builder_class._members_})
        for name, member in members.items():
            member.__set_name__(builder_class, name)
            added[name] = member


class _KindBuilder(_Builder[D]):
    """A builder of a kind of schema: named and described. Its parameters are `Parametrics`', where installed."""

    name = _Prop()
    description = _Prop()


# --- Builders of members ---


class _MemberBuilder(_Builder[D]):
    """A builder of a member with a schema: a property or a symbol. Its name is the entry's
    that links it to its owner."""

    description = _Prop()
    schema = _schema()


class PropertyBuilder(_MemberBuilder[S.OfProperty.Data]):
    _data, _meta, _noun = S.OfProperty.Data, "OfProperty", "a property"

    pattern = _Prop()  # a key's naming pattern (object identity 13 in [CAP-120: owned objects named and placed when built](mbse:mbse-basis/docs/capabilities/CAP-120.md#decided))


class ParameterBuilder(_Builder[S.OfParameter.Data]):
    """A parameter: a symbol standing for what is bound where the definition declaring it is referred to, named by its
    set's entry (`Parametrics.Defines`)."""

    _data, _meta, _noun = S.OfParameter.Data, "OfParameter", "a parameter"

    description = _Prop()


class SymbolBuilder(_MemberBuilder[S.OfSymbol.Data]):
    _data, _meta, _noun = S.OfSymbol.Data, "OfSymbol", "a symbol"


class VariableBuilder(_MemberBuilder[S.OfVariable.Data]):
    _data, _meta, _noun = S.OfVariable.Data, "OfVariable", "a variable"


class AdjacencyBuilder(_Builder[S.OfAdjacency.Data]):
    """An adjacency: named by the entry that links it to its object schema, or anonymous, with no name. It fills its
    relation's link `me`, by name: within a schema, its relation's links and properties are named, not referred to."""

    _data, _meta, _noun = S.OfAdjacency.Data, "OfAdjacency", "an adjacency"

    description = _Prop()
    me = _Prop()  # the name of the link it fills
    owner = _Prop()  # it points back to its object's owner (object identity 14 in [CAP-118: singletons, owned and counted objects](mbse:mbse-basis/docs/capabilities/CAP-118.md#decided))
    relation = _Members("relation", accepts=lambda v: isinstance(v, S.OfRelation.Data), build=lambda: RelationBuilder,
                        **_one("relation"))


# --- Builders of kinds ---


def _refines() -> _Members:
    return _Members("refined", accepts=_is_schema, **_one("refines"))


class ScalarBuilder(_KindBuilder[S.OfScalar.Data]):
    """A basic scalar: a store is made holding the five, and builds no other (docs/proposals/store-overhaul, Decided,
    8 and 22)."""

    _data, _meta, _noun = S.OfScalar.Data, "OfScalar", "a scalar schema"


class ObjectBuilder(_KindBuilder[S.OfObject.Data]):
    """A refinement of a reference object schema is one too, and has the members of what it refines."""

    _data, _meta, _noun = S.OfObject.Data, "OfObject", "an object schema"

    ref = _Prop()
    singleton = _Prop()
    refines = _refines()
    # A refinement's own members: those it inherits are the refined schema's, through `refines` (Resolved: "Modules
    # write `refines` and a refinement's own members only"); finalizing settles them in again.
    properties = _Members("property", keyed=True, accepts=lambda v: isinstance(v, S.OfProperty.Data),
                          build=lambda: PropertyBuilder, extensible=True,
                          items=lambda data: [prop for name, prop in data.properties.items()
                                              if name not in S.inherited(data)[0]],
                          store=lambda data, members: setattr(data, "properties", {m.name: m for m in members}))
    adjacencies = _Members(  # named ones by name, then anonymous ones, which have none
        "adjacency", keyed=True, accepts=lambda v: isinstance(v, S.OfAdjacency.Data), build=lambda: AdjacencyBuilder,
        extensible=True, items=lambda data: [*(adjacency for name, adjacency in data.adjacencies.items()
                              if name not in S.inherited(data)[1]),
                            *(adjacency for adjacency in data.anonymous
                              if not any(adjacency is held for held in S.inherited(data)[2]))],
        store=lambda data, members: (setattr(data, "adjacencies", {m.name: m for m in members if m.name}),
                                     setattr(data, "anonymous", [m for m in members if not m.name])))

    def _update(self, target: S.OfObject.Data, source: S.OfObject.Data) -> int:
        """Also which of its members the source inherits, so that its copy settles as it did."""
        changed = super()._update(target, source)
        if "_inherited" in source.__dict__:
            target.__dict__["_inherited"] = source.__dict__["_inherited"]
        return changed

    def _finalize(self, target: S.OfObject.Data) -> S.OfObject.Data:
        base = target.refines
        if isinstance(base, S.OfObject.Data) and base.ref:
            target.ref = True
        return S._settle(target)

    def _shared(self, members: _Members) -> set[int]:
        """The members the original inherits from the schema it refines: a clone inherits them too."""
        properties, adjacencies, anonymous = S.inherited(self._original)
        held = self._working
        if members.name == "properties":
            return {id(held.properties[name]) for name in properties if name in held.properties}
        return ({id(held.adjacencies[name]) for name in adjacencies if name in held.adjacencies}
                | {id(adjacency) for adjacency in anonymous})


class UnionBuilder(_KindBuilder[S.OfUnion.Data]):
    _data, _meta, _noun = S.OfUnion.Data, "OfUnion", "a union"

    flat = _Prop()
    branches = _Records("schema", S.OfUnion.Branch, ("name", "description"), "branch", extensible=True, **_in_order("branches"))


class IntersectionBuilder(_KindBuilder[S.OfIntersection.Data]):
    _data, _meta, _noun = S.OfIntersection.Data, "OfIntersection", "an intersection"

    flat = _Prop()
    parts = _Records("schema", S.OfIntersection.Part, ("name", "description"), "part", **_in_order("parts"))


class ContainerBuilder(_KindBuilder[S.OfContainer.Data]):
    """A refinement takes the index and element of what it refines, unless it is given them."""

    _data, _meta, _noun = S.OfContainer.Data, "OfContainer", "a container schema"

    layout = _Prop()  # "dense", "sparse", or None
    refines = _refines()
    index = _Members("index", accepts=_is_schema, **_one("index"))
    element = _Members("element", accepts=_is_schema, **_one("element"))

    def _finalize(self, target: S.OfContainer.Data) -> S.OfContainer.Data:
        base = target.refines
        if isinstance(base, S.OfContainer.Data):
            target.index = base.index if target.index is None else target.index
            target.element = base.element if target.element is None else target.element
        return target


class AnyValueBuilder(_KindBuilder[S.OfAny.Value]):
    """A value of any schema, or of one of `schemas`."""

    _data, _meta, _noun = S.OfAny.Value, "OfAny", "a value of any schema"

    schemas = _Members("schema", accepts=_is_schema, **_in_order("schemas"))


def _is_pattern(value: Any) -> bool:
    return isinstance(value, S.OfPattern.Data)


def _is_expression(value: Any) -> bool:
    return isinstance(value, S.OfExpression.Data)


class PatternBuilder(_KindBuilder[S.OfPattern.Data]):
    """A pattern: its symbols, then its variables, by name, in declaration order, and its constraints, in order, which
    it owns (object identity 66 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided))."""

    _data, _meta, _noun = S.OfPattern.Data, "OfPattern", "a pattern"

    symbols = _Members("symbol", keyed=True, accepts=lambda v: isinstance(v, S.OfSymbol.Data), build=lambda: SymbolBuilder,
                       **_by_name("symbols"))
    variables = _Members("variable", keyed=True, accepts=lambda v: isinstance(v, S.OfVariable.Data),
                         build=lambda: VariableBuilder, **_by_name("variables"))
    requires = _Members("constraint", accepts=_is_expression, build=lambda: ConstraintBuilder, owned=True,
                        **_in_order("requires"))

    spec = _SpecProp()


class ExpressionBuilder(_KindBuilder[S.OfExpression.Data]):
    """An expression: the pattern it ranges over, and the schema of its result; its terms are mbse-expressions'."""

    _data, _meta, _noun = S.OfExpression.Data, "OfExpression", "an expression"

    pattern = _Members("pattern", accepts=_is_pattern, build=lambda: PatternBuilder, **_one("pattern"))
    result = _Members("schema", accepts=_is_schema, **_one("result"))


class ConstraintBuilder(ExpressionBuilder):
    """An expression whose result is its store's `Schemas.OfBool`: a constraint."""

    _noun = "a constraint"

    def _make(self) -> S.OfExpression.Data:
        return self._data(result=(self._store._meta if self._store is not None else _TEMPLATE).OfBool)


class CollectorBuilder(_KindBuilder[S.OfCollector.Data]):
    """A collector: its pattern, the names of the symbols and variables it collects, how its fold may be ordered, the
    suffixes of their duplicates, and what it computes ([FEA-027: mutations as queries](mbse:mbse-basis/docs/features/FEA-027.md))."""

    _data, _meta, _noun = S.OfCollector.Data, "OfCollector", "a collector"

    pattern = _Members("pattern", accepts=_is_pattern, build=lambda: PatternBuilder, **_one("pattern"))
    symbols = _Prop(container=True, get=lambda data: list(data.symbols) or None,
                    put=lambda data, value: setattr(data, "symbols", tuple(value or ())))
    variables = _Prop(container=True, get=lambda data: list(data.variables) or None,
                      put=lambda data, value: setattr(data, "variables", tuple(value or ())))
    commutative = _Prop()
    associative = _Prop()
    suffixes = _Prop(container=True, get=lambda data: None if data.suffixes is None else dict(data.suffixes),
                     put=lambda data, value: setattr(data, "suffixes", None if value is None else dict(value)))
    computes = _Members("expression", accepts=_is_expression, build=lambda: ExpressionBuilder, **_one("computes"))


def _clauses(value: Any) -> Any:
    """`unique` clauses, each the names of links and properties: a name, one clause of one name; names, one clause; a
    list of lists of names, several clauses."""
    if value is None:
        return None
    if isinstance(value, str):
        return [[value]]
    items = list(value)
    if all(isinstance(item, str) for item in items):
        return [items]
    return [[item] if isinstance(item, str) else list(item) for item in items]


class RelationBuilder(_KindBuilder[S.OfRelation.Data]):
    """A relation's links and properties are its entries': the meta-schema has them as the relation's own. Its
    `unique` clauses name them."""

    _data, _meta, _noun = S.OfRelation.Data, "OfRelation", "a relation"

    links = _Members("link", keyed=True, accepts=lambda v: isinstance(v, S.OfSymbol.Data), build=lambda: SymbolBuilder,
                     items=lambda data: list(data.entry.links.values()),
                     store=lambda data, links: setattr(data.entry, "links", {m.name: m for m in links}))
    properties = _Members("property", keyed=True, accepts=lambda v: isinstance(v, S.OfProperty.Data), build=lambda: PropertyBuilder,
                          extensible=True, items=lambda data: list(data.entry.properties.values()),
                          store=lambda data, props: setattr(data.entry, "properties", {m.name: m for m in props}))
    uniques = _Prop(get=lambda data: [[name for name in [*data.entry.links, *data.entry.properties] if name in unique]
                                      + sorted(unique - {*data.entry.links, *data.entry.properties})
                                      for unique in data.uniques] or None,
                    put=lambda data, value: setattr(data, "uniques", tuple(frozenset(clause) for clause in value or ())),
                    shorthand=lambda value: _clauses(value), container=True)

    def _update(self, target: S.OfRelation.Data, source: S.OfRelation.Data) -> int:
        changed = super()._update(target, source)
        target.entry = S.OfEntry.Data(dict(source.entry.links), dict(source.entry.properties))
        return changed


@dataclass(eq=False)
class _ModuleData:
    """A module: the schemas and the modules it defines, each under its name within it, the last part of its path
    (`Person` in `crm`, defining `crm.Person`). Its name is its path; the store's root module has none."""

    name: str | None = None
    description: str | None = None
    schemas: dict[str, Any] = field(default_factory=dict)


def _defined_name(data: _ModuleData, referent: Any) -> str | None:
    return next((name for name, held in data.schemas.items() if held is referent), None)


def _define(data: _ModuleData, referent: Any, name: str) -> None:
    data.__dict__.setdefault("_names", {})[id(referent)] = name


def _store_defined(data: _ModuleData, referents: list[Any]) -> None:
    names = {id(held): name for name, held in data.schemas.items()}
    names.update(data.__dict__.pop("_names", {}))
    data.schemas = {names.get(id(referent)) or _local(referent): referent for referent in referents}


def _local(schema: Any) -> str:
    """A schema's name within its module: the last part of its path."""
    return str(getattr(schema, "name", "") or "").rsplit(".", 1)[-1]


class ModuleBuilder(_KindBuilder[_ModuleData]):
    """A module, a reference object in the store, whose identity is its path: the root module's is `.`."""

    _data, _meta, _noun = _ModuleData, "OfModule", "a module"

    schemas = _Members("schema", keyed=True, owned=False, names=(_defined_name, _define), extensible=True,
                       accepts=lambda v: isinstance(v, (*S._DEFINED, _ModuleData)),
                       items=lambda data: list(data.schemas.values()), store=_store_defined)


_BUILDERS: dict[type, type] = {
    S.OfScalar.Data: ScalarBuilder, S.OfObject.Data: ObjectBuilder, S.OfUnion.Data: UnionBuilder,
    S.OfIntersection.Data: IntersectionBuilder, S.OfContainer.Data: ContainerBuilder,
    S.OfAny.Value: AnyValueBuilder, S.OfRelation.Data: RelationBuilder,
    S.OfProperty.Data: PropertyBuilder, S.OfParameter.Data: ParameterBuilder, S.OfSymbol.Data: SymbolBuilder,
    S.OfAdjacency.Data: AdjacencyBuilder, S.OfVariable.Data: VariableBuilder, S.OfPattern.Data: PatternBuilder,
    S.OfExpression.Data: ExpressionBuilder, S.OfCollector.Data: CollectorBuilder,
    _ModuleData: ModuleBuilder,
}


def _builder_for(referent: Any) -> type | None:
    """The builder of a schema object's data; None for anything else (data, which proxies are)."""
    return _BUILDERS.get(type(referent))


def _referents(data: Any) -> Iterator[tuple[Any, _Members]]:
    """Each schema object `data` links through an adjacency of its kind's own, in declaration order, with that
    adjacency's member; none for what is not a schema object."""
    builder = _builder_for(data)
    for members in builder._members_.values() if builder is not None else ():
        if isinstance(members, _Members):
            for referent in members.referents(data):
                if _builder_for(referent) is not None:
                    yield referent, members


# What a schema links, for the specs of each schema a first use reaches to run (`Schemas._ready`), as `Store.register`
# walks it ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md#decided)).
S._reach_with(lambda data: [referent for referent, _ in _referents(data)])


_VALUES = (_PropertyMember, _Value, _ScalarVisitor, _Mapping, _AdjacencyMember, _Entry, _EntryField, _Them, _Chained,
           _Link, _Builder, _Empty, _Properties)
"""The classes whose instances are values, not the callable form of a Spec, though some are callable."""


# --- The bootstrap: a store's own schemas, as the framework's installs define them ---


class _BootKind(Proxies._Named):
    """In a bootstrap, `txn.Schemas.OfObject` and its kin: the kind of schema object a symbol is, the schema object a
    name names once it is made, and, called with a callback, a schema object of that kind built through its builder, as
    a spec defines one where it is linked."""

    def __init__(self, made: dict[str, Any], name: str):
        self._made, self._name = made, name

    def _resolve(self) -> Any:
        return self._made[f"Schemas.{self._name}"]

    def __call__(self, spec: Any) -> Any:
        builder = _META_BUILDERS[self._name]()()
        _visit(spec, builder)
        return builder.create()


class _BootSymbol(Proxies._Named):
    """In a bootstrap, a symbol of an install's pattern: the schema object it makes, written through a builder of it, one
    for each spec item (`_begin`), which the item's calls go to, and the object itself wherever one is expected. Named
    by an item as a schema an install read before made (`Schemas.OfSymbol`), it is that schema, which the item, written
    again, extends."""

    def __init__(self, data: Any, builder: type, made: dict[str, Any]):
        self._data, self._builder_class, self._made = data, builder, made
        self._builder: Any = None
        self._extends = False  # it names a schema made before, which the install extends

    def _resolve(self) -> Any:
        return self._data

    def _begin(self) -> None:
        self._builder = self._builder_class(self._data)

    def _extending(self) -> bool:
        """Whether the item just written named it as a schema made before, which it then is."""
        existing = self._made.get(self._builder._working.name)
        if existing is None or existing is self._data:
            return False
        self._data, self._extends = existing, True
        return True

    def __getattr__(self, name: str) -> Any:
        return getattr(self._builder, name)


class _BootFrame:
    """In a bootstrap, the frame one spec item is written over: each symbol it touches begins a builder of its object
    (`_BootSymbol`), which the bootstrap updates after the item."""

    def __init__(self, symbols: dict[str, _BootSymbol]):
        self._symbols: dict[str, _BootSymbol] = symbols
        self._touched: dict[str, _BootSymbol] = {}

    def __getattr__(self, name: str) -> _BootSymbol:
        symbol = self._symbols[name]
        if name not in self._touched:
            symbol._begin()
            self._touched[name] = symbol
        return symbol


class _BootModule:
    """In a bootstrap, another module's schemas, `txn.Paths.OfRoot`: each by its name, once made."""

    def __init__(self, made: dict[str, Any], module: str):
        self._made, self._module = made, module

    def __getattr__(self, name: str) -> Any:
        return _BootKind(self._made, name) if self._module == "Schemas" else self._made[f"{self._module}.{name}"]


class _Bootstrap:
    """Reads an install (`Schemas.install`, `Paths.install`, `References.install`, `Contexts.install`,
    `Mutations.install`) when a store is
    made, which holds nothing yet to run it as a transaction ([CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md#the-bootstrap)): its terms are read
    as they are built, its one upsert making each symbol's schema object through its kind's builder, then writing each
    spec item through those builders. `made` holds what the installs read before made, by name, which
    `txn.Schemas.OfStr` and its kin name."""

    def __init__(self, made: dict[str, Any]):
        self._made = made
        self._symbols: dict[str, _BootSymbol] = {}

    def __getattr__(self, module: str) -> Any:
        return _BootModule(self._made, module)

    def uid(self, uid: str) -> _Bootstrap:
        return self

    def mutations(self, terms: list[Any]) -> _Bootstrap:
        for term in terms:
            term(self)
        return self

    def upsert(self, term: Any) -> _Bootstrap:
        term(self)
        return self

    def exists(self, patterns: list[Any]) -> _Bootstrap:
        for pattern in patterns:
            pattern(self)
        return self

    def symbols(self, symbols: dict[str, Any]) -> _Bootstrap:
        global _TEMPLATE
        for name, kind in symbols.items():
            builder = _META_BUILDERS[kind._name]()
            self._symbols[name] = _BootSymbol(builder().create(), builder, self._made)
        if _TEMPLATE is None:  # the template itself being made: what its builders read their plain schemas from
            _TEMPLATE = self.namespace()
        return self

    def spec(self, items: list[Any]) -> _Bootstrap:
        for item in items:
            touched = self._item(item)
            if [symbol for symbol in touched if symbol._extending()]:
                touched = self._item(item)  # written again, over the schemas it extends
            for symbol in touched:
                symbol._builder.update()
        for symbol in self._symbols.values():
            self._made[symbol._data.name] = symbol._data
        return self

    def _item(self, item: Any) -> list[_BootSymbol]:
        """Writes one spec item through builders of the objects it touches, which it gives."""
        frame = _BootFrame(self._symbols)
        item(frame)
        return list(frame._touched.values())

    def namespace(self) -> SimpleNamespace:
        """The schema objects the install made, by symbol; not those it extends."""
        return SimpleNamespace(**{name: symbol._data for name, symbol in self._symbols.items() if not symbol._extends})


def _bootstrap(install: Any, made: dict[str, Any]) -> SimpleNamespace:
    """The schema objects an install defines, made by reading it (`_Bootstrap`), by symbol."""
    boot = _Bootstrap(made)
    install(boot)
    return boot.namespace()


# --- A store: where schema objects and data are built ---


_META_BUILDERS: dict[str, Callable[[], type]] = {
    "OfScalar": lambda: ScalarBuilder, "OfObject": lambda: ObjectBuilder, "OfUnion": lambda: UnionBuilder,
    "OfIntersection": lambda: IntersectionBuilder, "OfContainer": lambda: ContainerBuilder,
    "OfAny": lambda: AnyValueBuilder, "OfRelation": lambda: RelationBuilder,
    "OfProperty": lambda: PropertyBuilder, "OfParameter": lambda: ParameterBuilder, "OfSymbol": lambda: SymbolBuilder,
    "OfAdjacency": lambda: AdjacencyBuilder, "OfModule": lambda: ModuleBuilder, "OfVariable": lambda: VariableBuilder,
    "OfPattern": lambda: PatternBuilder, "OfExpression": lambda: ExpressionBuilder,
    "OfConstraint": lambda: ConstraintBuilder, "OfCollector": lambda: CollectorBuilder,
}
"""The schema objects a store builds as `store.Schemas.OfX(...)`, each through its builder."""

_TEMPLATE: SimpleNamespace | None = None
"""The plain schemas a builder outside any store reads its own from (`as_schema`), which no store holds."""
_TEMPLATE = _bootstrap(S.install, {})


class Store(Proxies.OfStore):
    """A store of schema objects and data. No reference object is built outside a store, a schema object included.

    The canonical form of building is `store.moduleName.[...moduleName].schemaName(...)`, each part of a schema's name
    an attribute: `store.Schemas.OfObject(...)` builds an object schema, `store.crm.Contact(...)` a contact. Called with
    a `Specs.Callback[Visitors.OfX]`, it creates an object; with an object and a callback, it updates the object; with
    an object alone, it clones it. It returns the object. A schema object built here, and each member built with it, is
    held by the store: a named schema is registered under its name, so that the store builds its objects next, and is
    found by its path, as each member of it is (object identity 80 and 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided)); a schema object with no
    name of its own has no path, and is linked by one object alone.

    A store is made holding its own plain schemas of schemas (`Schemas.OfObject`, ...), basic scalars (`Schemas.OfInt`,
    ...) and mutation schemas, which no other store shares (schema extension 23 in [CAP-116: framework schemas extended, checked](mbse:mbse-basis/docs/capabilities/CAP-116.md#decided)); it changes them, as
    any schema it holds before an extension begins, only through `extend`, which only adds members."""

    def __init__(self, below: Any = None) -> None:
        super().__init__()
        self._below = below  # the layer below, where it is a cache layer, or None (CAP-283)
        self._lower: Any = None  # the layer below's transaction, open while one of this store's is (`Transactions._Lower`)
        self._complete: weakref.WeakSet[Any] = weakref.WeakSet()  # the objects it holds all of (`_knows`)
        self._installing = 0  # how deep in running an install, which a cache layer runs itself, after the layer below
        self._observers: list[Any] = []  # what is given each transaction's changes at its commit (`Changes.observe`)
        self._changes: Any = None  # what the transaction committing changed, gathered for its observers
        self._objects: dict[int, Any] = {}  # the schema objects it holds with a name of their own, and its own, by id
        # those with none, held while what links them is (object identity 94 in [CAP-138: mutation expressions over frame streams](mbse:mbse-basis/docs/capabilities/CAP-138.md#decided)): a term's pattern goes
        # with its transaction
        self._unnamed: weakref.WeakValueDictionary[int, Any] = weakref.WeakValueDictionary()
        # when each schema object was first held, in order (`_held_at` in its data): those held when a transaction began
        # are those whose updates wait for its commit; an `id()` would not do, since one freed is given to another object
        self._held = 0
        from . import Changes, Contexts, Mutations, Paths, References

        made: dict[str, Any] = {}  # its own, as the framework's installs define them, read by the bootstrap
        self._meta = _bootstrap(S.install, made)  # its plain schemas of schemas and basic scalars
        self._paths = _bootstrap(Paths.install, made)
        before = {id(meta): (set(meta.properties), set(meta.adjacencies)) for meta in vars(self._meta).values()
                  if isinstance(meta, S.OfObject.Data)}
        self._references = _bootstrap(References.install, made)  # which extends `Schemas.OfSymbol`
        self._contexts = _bootstrap(Contexts.install, made)  # the contexts procedures take (CAP-319)
        self._mutations = _bootstrap(Mutations.install, made)
        self._changes_schemas = _bootstrap(Changes.install, made)  # the journal language's
        framework = (*vars(self._meta).values(), *vars(self._mutations).values(), *vars(self._paths).values(),
                     *vars(self._references).values(), *vars(self._contexts).values(),
                     *vars(self._changes_schemas).values())
        for schema in framework:
            self._register(schema)
        reached = list(framework)
        while reached:  # each with what it holds: framework schemas share their unnamed ones, never written
            schema = reached.pop()
            if id(schema) not in self._objects:
                self._objects[id(schema)] = schema
                schema.__dict__["_held_by"] = self
                self._number(schema)
                for referent, members in self._referents(schema):
                    referent.__dict__.setdefault("_linker", (weakref.ref(schema), members))
                    reached.append(referent)
        self._framework: set[int] = set(self._objects)
        self._added: dict[type, dict[str, Any]] = {}  # the members its extensions added to builders, by builder class
        _extend_builders(self, before)  # those `References.install` adds
        self._recording = 0  # specs being recorded: within one, `store.Schemas.OfX(cb)` defines where it is linked
        self._modules: dict[str, _ModuleData] = {}  # by path; the root module's is ""
        self._placed: dict[int, tuple[_ModuleData, str]] = {}  # each schema's module, and its name there
        with self._expression():  # made with the store
            self._root = ModuleBuilder(None, True, self).create()
        if below is not None:  # what others write to the layer below, applied to what it holds (CAP-285)
            below.follow(self._arrive)

    def held(self, path: Any) -> Any:
        """The schema object whose path is `path`, a `Paths.OfRoot` value (`Paths.of`) or its plain form; None where the
        store holds none (object identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided))."""
        from . import Plain

        if not isinstance(path, dict):
            path = Plain.ToPlain(None)(path.as_schema(), path)
        try:
            return self._at(Plain._schema_steps(path, ()))
        except Plain.DecodeError:
            return None

    def _at(self, steps: list[tuple[str, str]]) -> Any:
        """The schema object at `steps` from the root module: through modules and then a schema, by name, then through
        the keyed adjacencies that own its members."""
        names = [name for i, name in itertools.takewhile(lambda step: step[0] == "schemas", steps)]
        dotted = ".".join(names)
        current = self._modules.get(dotted) or self._schemas.get(dotted)
        for i, name in steps[len(names):]:
            builder_class = _builder_for(current)
            members = builder_class._members_.get(i) if builder_class is not None else None
            if not isinstance(members, _Members) or not (members.keyed and members.owned):
                return None
            current = next((referent for referent in members.referents(current)
                            if members.name_of(current, referent) == name), None)
        return current

    def _path(self, data: Any) -> list[tuple[str, str]] | None:
        """The steps of a schema object's path from the root module, each the adjacency it goes through and the entry's
        name: a module's and a named schema's, its name's parts, through each module that defines the next; a member's,
        its owner's, then the adjacency that owns it and its name there. None where it has none: an object with no name
        of its own, and what such an object holds (object identity 80 and 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided))."""
        if isinstance(data, _ModuleData) and data.name is None:
            return []
        if _named(data):
            placed = (self._modules.get(data.name) is data or self._schemas.get(data.name) is data
                      or any(data is scalar for scalar in _SCALARS))
            return [("schemas", part) for part in data.name.split(".")] if placed and S._DOTTED.match(data.name) else None
        linker = self._linker(data)
        if linker is None or not (linker[1].keyed and linker[1].owned):
            return None
        owner, members = linker
        name, steps = members.name_of(owner, data), self._path(owner)
        return None if steps is None or not name else [*steps, (members.name, name)]

    def _referents(self, data: Any) -> Iterator[tuple[Any, _Members]]:
        """Each schema object `data` links through an adjacency of its kind's own, with that adjacency's member."""
        return _referents(data)

    def _linker(self, data: Any) -> tuple[Any, _Members] | None:
        """What links an object with no name of its own, and through which adjacency, while it links it still."""
        found = data.__dict__.get("_linker")
        linker = found[0]() if found is not None else None  # weakly: what an object links never keeps it
        if linker is None or all(referent is not data for referent in found[1].referents(linker)):
            return None
        return linker, found[1]

    def _link(self, data: Any, source: Any = None) -> None:
        """Records what links each object with no name of its own that `data` links (or will, its builder's working copy
        `source`), refused where another links it already: it is written nested in the one object that links it
        (object identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided))."""
        for referent, members in self._referents(data if source is None else source):
            if _named(referent) or self.framework(referent):
                continue
            linker = self._linker(referent)
            if linker is not None and linker[0] is not data:
                raise ValueError(f"{_builder_for(referent)._noun} with no name of its own is linked by one schema object "
                                 "alone, and another links it already: name it to share it")
            referent.__dict__["_linker"] = (weakref.ref(data), members)

    def holds(self, data: Any) -> bool:
        """Whether the store holds the schema object `data`: a basic scalar's global (`Schemas.OfStr`) among them, as
        the basic scalar of its name, its own ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md#decided))."""
        return (self._objects.get(id(data)) is data or self._unnamed.get(id(data)) is data
                or any(data is scalar for scalar in _SCALARS))

    def register(self, *schemas: Any) -> None:
        """Holds each global schema given, and each schema object it links, transitively, that the store neither holds
        nor was made holding, with no transaction open: a named schema registered under its name and placed in its
        module, as a schema built here is. A store finds a global schema because code registers it, until a Directory
        exists ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md#decided)). The specs attached to each schema given, and to each it
        links, run first (`Schemas._ready`). A name that the store registers for another schema is refused, as the store
        refuses it, before anything is held, as is anything given that is not a schema. A schema that several stores
        hold records the last as the store that holds it."""
        singletons = [Proxies._deref(given) for given in schemas if Proxies._declaration(given)]  # Create gave (CAP-349)
        schemas = tuple(given for given in schemas if not Proxies._declaration(given)) + tuple(
            object.__getattribute__(singleton, "_schema") for singleton in singletons)
        reached = [Proxies._deref(schema) for schema in reversed(schemas)]
        for given in reached:
            if _builder_for(given) is None:
                raise TypeError(f"store.register takes schemas and singletons, not {given!r}")
        S._ready(*reversed(reached))
        found: list[Any] = []
        while reached:
            data = reached.pop()
            if self.holds(data) or self.framework(data) or any(data is f for f in found):
                continue
            found.append(data)
            reached.extend(referent for referent, _ in reversed(list(self._referents(data))))
        for data in found:
            registered = self._schemas.get(data.name) if isinstance(data, S._DEFINED) and data.name else None
            if registered is not None and registered is not data:
                self._register(data)  # refused
        with self._expression():
            for data in found:
                self._hold(data)
        for singleton in singletons:
            self._hold_singleton(singleton)

    def _hold_singleton(self, declared: Any) -> None:
        """Makes the store's own instance of `declared`, a singleton `Create` declared, under its name, where the store
        has none, and writes into it what the specs attached to `declared` build and the store has not written yet, in
        the order attached, each through a builder of it, writable or read-only, within the transaction open, or within
        one of its own where none is open ([CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md#design)). Each store that registers a declaration holds an instance of its
        own. A name the store holds for another singleton is refused, as is a singleton whose schema is not a reference
        object schema."""
        name, schema = Proxies._global_name(declared), object.__getattribute__(declared, "_schema")
        if not schema.ref:
            raise TypeError(f"{name!r} is a singleton of {schema.name!r}, a value object schema: a singleton's schema must "
                            "be a reference object schema")
        written = self._specs_written  # how many of each declaration's specs the store has written
        if name not in written:
            if name in self._singletons:
                raise ValueError(f"singleton {name!r} is already registered")
            self._singletons[name] = Proxies._singleton_named(Proxies.OfObject.Data(self, schema, schema.name), name)
            written[name] = 0
        specs = object.__getattribute__(declared, "_specs")
        pending = [] if specs is None else specs.pending[written[name]:]
        if not pending:
            return
        written[name] += len(pending)  # a spec that raises is not written again
        with self.transaction() if self._life is None else contextlib.nullcontext():
            target = self.singleton(name)
            for _, spec, writable in pending:
                if writable:
                    builder = Proxies.OfObject.Builder(self, schema, schema.name, target)
                    spec(builder)
                    builder.update()
                else:
                    spec(target)  # a data instance: a read-only visitor, whose writes are skipped (CAP-346)

    def module(self, path: str = "") -> _ModuleData:
        """The module whose path is `path` (`crm.sales`), made with the modules it is in where there is none; the root
        module for "". Every schema is in one: a named schema in the module its name's prefix names, the root module's
        where it has none."""
        found = self._modules.get(path)
        return found if found is not None else ModuleBuilder(None, True, self).name(path).create()

    def framework(self, schema: Any) -> bool:
        """Whether `schema` is one the store was made holding: a plain schema of schemas, a basic scalar, a mutation
        schema. It changes only through `extend`, which adds members to it."""
        return id(schema) in self._framework

    @contextlib.contextmanager
    def _transacting(self) -> Iterator[Any]:
        """A transaction (`Proxies.OfStore._transacting`), after which each schema builder has the members it added to
        its plain schema (`_extend_builders`): a module's install extends a store's own schemas (install
        D5 in [CAP-116: framework schemas extended, checked](mbse:mbse-basis/docs/capabilities/CAP-116.md#decided)). At its commit, within it, `Provenance` records it, where installed (`Provenance._record`) and
        the store has no layer below, the lowest recording it; and what it changed is gathered for the store's
        observers, which are given it as a journal once it has committed (`Changes`).

        A cache layer's transaction, a store given a layer below, opens one transaction of the layer below for its whole
        duration ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): the layer below's commits first, at this one's commit, within it, and what it reports
        of it is taken into this one; a refusal there refuses this one, and where this one raises, the layer below's is
        dropped. Applying what the layer below reports is a transaction of its own, opening none below."""
        before = {id(meta): (set(meta.properties), set(meta.adjacencies)) for meta in vars(self._meta).values()
                  if isinstance(meta, S.OfObject.Data)}
        from . import Parametrics, Provenance, Transactions

        self._changes = None
        lower = self._lower = Transactions._Lower(self) if self._below is not None and not self._applying else None
        committed = False
        try:
            with super()._transacting() as proposals:
                yield proposals
                if not (self._applying or self._restoring):  # checked where committed, as unique clauses are
                    Parametrics._check(self, proposals)  # (CAP-293); a snapshot's restored as it was written
                if not (self._applying or self._below is not None):  # recorded once, in the lowest layer, at its
                    Provenance._record(self, proposals)  # commit, within it
            committed = True
        except BaseException as error:
            if lower is not None:
                lower.close(error)  # dropped with this one
            raise
        finally:
            self._lower = None
            _extend_builders(self, before)
            gathered, self._changes = self._changes if committed else None, None
            if gathered is not None and self._observers:  # once committed: one that raised is observed by none
                from . import Changes

                journal = Changes._journal(self, [gathered])
                for observer in list(self._observers):
                    observer(journal)

    def _settled(self, proposals: Any) -> None:
        """A transaction's changes, for the store's observers, gathered once its ownership is settled, so that what it
        deleted in cascade is among them, just before it commits, with its uid; its journal is written once it has
        (`Changes`). A cache layer's: the layer below's transaction commits first, what it reports of it taken into
        this one."""
        from . import Changes, Provenance

        if self._lower is not None:
            self._lower.close()
        if self._observers:
            self._changes = Changes._gather(self, proposals, Provenance._uid(self, proposals))

    def follow(self, follower: Any) -> Any:
        """Gives `follower` each transaction the store commits, in the order it commits them, as a `Changes.Journal` of
        that one transaction, as plain data; gives back a function that ends it: what a cache layer over the store
        applies to what it holds ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md))."""
        from . import Changes, Plain

        schema = self.registered("Changes.Journal")
        return Changes.observe(self, lambda journal: follower(Plain.ToPlain(self)(schema, journal)))

    def _arrive(self, plain: Any) -> None:
        """What the layer below committed, given as a `Changes.Journal`, as plain data, as its follow gives it: each
        transaction applied to the objects present, under its id (CAP-285). What the layer below reports of this store's
        own transaction, as it commits, is taken into it; another, applied as a transaction of its own, in the order the
        layer below committed them: in a process, the layer below commits none other while a cache layer's transaction
        holds one of its own open."""
        from . import Changes, Plain

        journal = Plain.FromPlain(self)(self.registered("Changes.Journal"), plain)
        for transaction in Changes._transactions(journal):
            self._apply(transaction, joined=self._lower is not None and self._lower.closing)

    def _apply(self, transaction: Any, joined: bool = False) -> None:
        """Applies a transaction of the layer below's, a `Changes.Transaction` of this store's, to the objects present
        alone, as a transaction of this store's that checks nothing and sends nothing below, its followers told what it
        changed (CAP-285); `joined`, within the transaction open, as one write of it. What it creates the store holds all
        of; an object present an entry left out names, not all of (`_knows`)."""
        from . import Changes, Transactions

        present, lost = Changes._present_only(self, transaction)
        for target in lost:
            self._complete.discard(target)
        if present is None:
            return
        self._applying += 1
        try:
            expression = Changes._expression(self, present)
            with self._joined() if joined else self._scope():
                uid = present.id.get()
                if not joined and uid is not None:  # its followers given its journal under the id it arrived with
                    self._proposals.uid = uid
                Transactions._execute(self, expression)
                self._made(self._proposals)
        finally:
            self._applying -= 1

    def _made(self, proposals: Any) -> None:
        """What a write made, which a cache layer holds all of, as it holds every change made to it since
        (`_knows`)."""
        for target in proposals.created.values():
            self._complete.add(target)

    def _knows(self, target: Any) -> bool:
        """Whether the store holds all of an object, so that its interpreter may read it: one with no layer below holds
        all it holds; a cache layer, the objects made in it, by the layer below's changes or its own writes, while it
        holds every entry linking them, being given every change made to them since, and none other
        ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below))."""
        return self._below is None or Proxies._durable(target) in self._complete

    @contextlib.contextmanager
    def _writing(self) -> Iterator[None]:
        """A builder's write (`Proxies.OfStore._writing`). A cache layer's, made in its transaction directly, by no
        interpretation of an expression nor the library's own write (`_joined`), goes through as it is made: once it
        ends, what the transaction has changed is sent to the layer below's transaction, as a mutation transaction
        executed there, writing (`_forward`)."""
        proposals = self._proposals
        if self._lower is None or self._building != 1 or self._applying or self._installing or proposals is None:
            with super()._writing():
                yield
            return
        with super()._writing():
            yield
        self._forward(proposals)

    def _forward(self, proposals: Any) -> None:
        """Sends what a cache layer's transaction has changed so far, net, to the layer below's transaction, writing, as
        its effect, under the transaction's uid: every change it made, those sent before among them, which change
        nothing there again, as a journal applied twice changes nothing the second time (`Changes`). A refusal there
        raises here, and the transaction commits nothing (`Proposals.OfStore.refused`)."""
        try:
            self._send(proposals)
        except BaseException as error:
            proposals.refuse(error)
            raise

    def _send(self, proposals: Any) -> None:
        from . import Changes

        self._made(proposals)
        for target in proposals.created.values():
            if (isinstance(target, Proxies._ObjectData) and Proxies._owner_adjacencies(target._schema)
                    and not Proxies._owner_entries(target)):
                raise ValueError(f"a cache layer writes a {target._schema_name!r} through as it is made, with its owner: "
                                 "give it one in the same write")
        from . import Transactions

        gathered = Changes._gather(self, proposals, Transactions._transaction_uid(self))
        if gathered is not None:
            self._lower.write(gathered)

    def _permit(self, builder: _Builder[Any]) -> None:
        """Refuses a builder's update of a schema the store was made holding that does more than add members to it,
        each under a name it neither has nor inherits, nor a refinement of it declares (schema
        extension 1 in [CAP-116: framework schemas extended, checked](mbse:mbse-basis/docs/capabilities/CAP-116.md#decided)): any transaction may extend one (install D5 in [CAP-116: framework schemas extended, checked](mbse:mbse-basis/docs/capabilities/CAP-116.md#decided)). The entries of an extension's
        relations, which are its store's own, change freely. Of any schema it holds, it refuses an update that adds a branch
        or a part under a name another of them has for another schema ("A
        union's branch names are unique", [CAP-153: unions and intersections of named branches and parts](mbse:mbse-basis/docs/capabilities/CAP-153.md#decided))."""
        original = builder._original
        problems = (_extension_problems(builder) if self.framework(original) else []) + _renamed_records(builder)
        if problems:
            raise TypeError(f"an extension only adds members to {_shown(original)}: it {'; '.join(problems)}")

    def _place(self, data: Any) -> None:
        """Defines a named schema, or a module, in the module its path's prefix names, under the last part of its path;
        a schema renamed moves."""
        if not S._DOTTED.match(data.name):
            return  # not a path: validation reports its name, and it is in no module until it has one
        parent_path, _, local = data.name.rpartition(".")
        parent = self.module(parent_path)
        previous = self._placed.get(id(data))
        if previous is not None:
            if previous == (parent, local):
                return
            ModuleBuilder(previous[0], True, self).schemas(lambda adv: adv.remove(lambda entry: entry.schema(data))).update()
        taken = parent.schemas.get(local)
        if taken is not None and taken is not data:
            raise ValueError(f"the path {data.name!r} names another schema object already: a module and a schema, or two "
                             "schemas, do not share a path")
        self._placed[id(data)] = (parent, local)
        ModuleBuilder(parent, True, self).schemas([lambda t: t.name(local).schema(data)]).update()

    @property
    def Instances(self) -> _Instances:
        """The store's owned objects by their paths (object identity 26 in [CAP-119: owned objects found by path](mbse:mbse-basis/docs/capabilities/CAP-119.md#decided)): `store.Instances.<a
        singleton's global name>` is the singleton, whose adjacencies called with keys continue the path."""
        return _Instances(self, "")

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return _Path(self, name)

    def _hold(self, data: Any) -> Any:
        """Holds a schema object built here, refused where it would share an object with no name of its own; registers a
        named schema and places it in its module. A framework schema, which every store holds as it is, is left so: a
        builder of one writes only its store's entries."""
        if self.framework(data):
            return data
        self._written()
        if isinstance(data, S.OfScalar.Data):
            raise TypeError("a store builds no scalar schema: its scalars are the basic scalars it was made holding, "
                            "store.Schemas.OfBool, OfInt, OfFloat, OfStr and OfBytes")
        self._link(data)
        self._number(data)
        named = _named(data)
        (self._objects if named else self._unnamed)[id(data)] = data
        (self._unnamed if named else self._objects).pop(id(data), None)  # renamed, or its name cleared
        data.__dict__["_held_by"] = self  # its store, which gives its path (`Paths.of`)
        if isinstance(data, S._DEFINED):
            for name in [name for name, schema in self._schemas.items() if schema is data and name != data.name]:
                del self._schemas[name]  # renamed
            if data.name and self._schemas.get(data.name) is not data:
                self._register(data)
            elif data.name:
                self._declared(data)  # a singleton declared after its schema was registered
        if isinstance(data, _ModuleData):
            for path in [path for path, module in self._modules.items() if module is data and path != (data.name or "")]:
                del self._modules[path]  # renamed
            self._modules[data.name or ""] = data
        if isinstance(data, (*S._DEFINED, _ModuleData)) and data.name:
            self._place(data)
        return data

    def transduce(self, spec: Any) -> Callable[..., Iterator[Any]]:
        """A transaction as a transducer, as the user decided (2026-11-29, [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): `spec`, a
        `Mutations.OfTransaction` or a callback building one (object identity 85 to 97 in [CAP-138: mutation expressions over frame streams](mbse:mbse-basis/docs/capabilities/CAP-138.md#decided)), its root term
        given through `mutations`, gives a callable; nothing is executed until it is called, and its stream consumed.

        Called on a stream of frames, `References.OfFrame` values (an iterable, a frame, or a callback building one, as
        `txn.exec` takes them; none, one empty frame), it gives a stream, an iterator, of `References.OfItem` values,
        each made as it is given, none held: each frame as it is made, its errors annotated on it
        ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)), terminal ones among them; each input frame's end
        marker, a `References.OfEnd` value of its scope; and last, the end of the whole stream, a `References.OfEnd`
        value of no scope, which carries the transaction's outcome: `committed`, true, or false, and then why, its
        `refusal`, a `References.OfError`, the error that refused it, annotated on a frame or raised as it ran or at its
        commit. An end marker in the input passes through. Each call is one transaction, the layer's, as its
        interpreter gives it (`Transactions.Interpreter.transaction`): it opens as its stream starts, executing its expression over the input frames by its transaction's `exec`, writing, commits as the
        stream is exhausted, and is dropped where the stream is abandoned (closed before its end), the input stream
        closed with it. Nothing is raised for a refusal. Transducers cascade by composition, `second(first(inputs))`,
        two transactions, each with its outcome: each over a store of its own, as a store has one transaction open at a
        time, stream functions between them as a caller likes (each item read into the other store through its plain
        form)."""
        def transducer(inputs: Any = None) -> Iterator[Any]:
            return self._transduced(spec, inputs)
        return transducer

    def _transduced(self, spec: Any, inputs: Any, kept: list[Any] | None = None) -> Iterator[Any]:
        """`store.transduce`'s stream over `inputs`; `kept`, where given, the deprecated `store.transaction(spec)`'s,
        collecting every frame given, then the error that refused it, or None."""
        from . import Transactions

        refusal: Exception | None = None
        why: Any = None  # the refusal as a frame's annotation gives it, where one does
        txn: Any = None
        try:
            transaction = self.expressed(spec)  # built outside the transaction open, as any expression is (94)
            with self._scope() as txn:  # the layer's transaction (`Interpreter.transaction`), committed at its end
                txn._kept = kept
                yield from txn.exec((lambda f: f) if inputs is None else inputs, transaction, True)
        except Exception as error:  # refused: dropped, and reported as its outcome
            refusal = error
            noted = None if txn is None else txn.refusal
            why = noted if noted is not None and noted.error is error else Transactions.FrameError(
                "$", type(error).__name__, str(error), error)
        finally:
            if isinstance(inputs, Generator):  # a stream abandoned, or refused: its transaction, where it has one, dropped
                inputs.close()
        if kept is not None:
            kept.append(refusal)
        yield self.References.OfEnd(lambda e: e.committed(True) if why is None else e.committed(False).refusal(
            lambda r: r.subterm(why.subterm).kind(why.kind).message(why.message)))

    def transaction(self, spec: Any = None) -> Any:
        """Deprecated, and to be removed: `store.transduce(spec)`, called on no input, gives the same frames as a
        stream, and its outcome without raising. Executes a transaction (object identity 85 to 97 in [CAP-138: mutation expressions over frame streams](mbse:mbse-basis/docs/capabilities/CAP-138.md#decided)): a `Mutations.OfTransaction`, or a
        callback building one, its root term given through `mutations`, as `store.transduce(spec)` over one empty frame,
        collected. Every write it makes is held apart until it ends, and dropped where it is refused. Gives the frames
        its chain of terms ends with, each the objects its symbols bind, by symbol, by their references, each its
        journal, with its `errors`, the terminal ones left out. Where it is refused, it raises the error that refused
        it: where a term failed to process a frame, the frame is annotated with the error (its `errors`) and the
        others go on; then nothing is written, and the error that arose first is raised, its `frames` every frame,
        those annotated among them ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)).

        With no `spec`, a transaction's imperative scope (98), deprecated too: `with store.transaction() as txn: ...`,
        within which builders write as they do anywhere, all or nothing, and `txn`, the transaction open
        (`Transactions.Transaction`), executes expressions over frames within it (`txn.exec`); where a frame its
        `exec` gave is annotated with an error, the scope commits nothing, and raises the first error annotated. Both
        open the layer's transaction as its interpreter gives it (`Transactions.Interpreter.transaction`): a layer gives
        its transaction there, and does not override this method."""
        if spec is None:
            return self._scope()
        kept: list[Any] = []
        for _ in self._transduced(spec, None, kept):
            pass
        *frames, error = kept
        if error is not None:
            if hasattr(error, "frames"):  # raised by exec: the frames given, then those made of its input frame
                error.frames = frames + error.frames
            elif not any(e.error is error for frame in frames for e in frame.errors):  # at the commit, of no frame
                error.frames = [frame for frame in frames if not frame.terminal]
            else:  # annotated: every frame, those annotated among them
                error.frames = frames
            raise error
        return [frame for frame in frames if not frame.terminal]  # terminal ones left out

    def expressed(self, spec: Any) -> Any:
        """A transaction's expression: one given, as it is; or the one a callback builds, given the store's schemas by
        name besides (78), as `store.transaction(callback)` gives them, so that what takes them, `Changes.apply` or an
        install, is given them by any layer; or the one a builder's callback builds. One built is built outside the
        transaction open, as any expression is (94). What a layer's interpreter, or its store, builds a callback with
        (`Transactions.Interpreter`)."""
        from . import Changes

        with Changes._as_committed(self):
            if _is_function(spec):  # a callback building one, given the store's schemas by name besides (78)
                transaction = self.Mutations.OfTransaction(lambda t: spec(_Transaction(self, t)))
            else:
                transaction = self.Mutations.OfTransaction(spec) if callable(spec) else spec
        return Proxies._durable(transaction)

    def _scope(self) -> Any:
        """The layer's transaction, as its interpreter gives it (`Transactions.Interpreter.transaction`): what
        `store.transduce` and the deprecated `store.transaction` open, a layer giving its own by its interpreter's."""
        return self.interpreter().transaction()

    def _defers(self, builder: _Builder[Any]) -> bool:
        """Whether a builder's update of a schema object waits for the commit of the transaction open: where the object
        existed before it began (object identity 96 in [CAP-124: writes all-or-nothing in transactions](mbse:mbse-basis/docs/capabilities/CAP-124.md#decided)). What it would link is checked now."""
        proposals = self._proposals
        if proposals is None or not self._existed(builder._original, proposals):
            return False
        self._written()
        self._link(builder._original, builder._working)
        proposals.deferred[id(builder._original)] = builder  # its last: each began from what the one before made
        return True

    def _pending(self, original: Any) -> Any:
        """A schema object as the transaction open has made it: the working copy of its last deferred update, else
        itself."""
        proposals = self._proposals
        builder = proposals.deferred.get(id(original)) if proposals is not None else None
        return original if builder is None else builder._working

    def _saved(self) -> dict[str, Any]:
        saved = super()._saved()
        saved.update({"_modules": dict(self._modules), "_placed": dict(self._placed), "_objects": dict(self._objects),
                      "_unnamed": weakref.WeakValueDictionary(self._unnamed)})
        return saved

    def _number(self, data: Any) -> None:
        """Numbers a schema object when it is first held, in order."""
        if "_held_at" not in data.__dict__:
            data.__dict__["_held_at"] = self._held
            self._held += 1

    def _existed(self, data: Any, proposals: Any) -> bool:
        """Whether the store held the schema object `data` when the transaction of `proposals` began."""
        return self.holds(data) and data.__dict__["_held_at"] < proposals.existing

    def _existing(self) -> int:
        """The schema objects held when a transaction begins: those its updates of wait for its commit, numbered
        below."""
        return self._held

    def _commit_schemas(self, proposals: Any) -> None:
        """Applies the updates of schema objects that waited for the transaction's commit, in order; where one is
        refused, or they give a plain schema an adjacency an extension may not have (`_check_extensions`), those applied
        are undone."""
        applied: list[tuple[Any, dict[str, Any]]] = []
        before = {id(meta): set(meta.adjacencies) for meta in vars(self._meta).values()
                  if isinstance(meta, S.OfObject.Data)}
        try:
            for builder in proposals.deferred.values():
                original = builder._original
                applied.append((original, {f.name: getattr(original, f.name) for f in dataclasses.fields(original)}))
                builder.update()
            _check_extensions(self, before)  # refused here, where it is undone, not once the transaction has committed
        except BaseException:
            for original, fields in reversed(applied):
                for name, value in fields.items():
                    setattr(original, name, value)
            raise

    def _meta_builder(self, name: str, target: Any = None) -> Any:
        """A builder of a schema object of the meta-schema registered as `name`, new or `target` updated, as a link
        builds one (object identity 97 in [CAP-109: schemas as linked objects in modules](mbse:mbse-basis/docs/capabilities/CAP-109.md#decided)); None where `name` is not a meta-schema."""
        local = name[len("Schemas."):] if name.startswith("Schemas.") else ""
        kind, registered = _META_BUILDERS.get(local), self._schemas.get(name)
        if kind is None or registered is None or registered is not getattr(self._meta, local, None):
            return None
        return kind()(target, True, self)

    def _meta_builder_class_of(self, schema: Any) -> type | None:
        """The builder of the schema objects of `schema`, where it is one of the store's meta-schemas
        (`Schemas.OfRelation`); None otherwise."""
        local = next((name for name, meta in vars(self._meta).items() if meta is schema), "")
        kind = _META_BUILDERS.get(local)
        return kind() if kind is not None else None

    @staticmethod
    def _meta_builder_class(target: Any) -> type:
        """The builder of a schema object."""
        return _builder_for(target)

    def _build(self, name: str, args: tuple[Any, ...]) -> Any:
        if len(args) == 1 and _is_function(args[0]):
            existing, cb = None, args[0]
        elif len(args) == 1:
            existing, cb = args[0], None
        elif len(args) == 2:
            existing, cb = args
        else:
            raise TypeError(f"{name}(...) takes a callback, an object and a callback, or an object")
        existing = Proxies._deref(existing)
        kind = _META_BUILDERS.get(name[len("Schemas."):]) if name.startswith("Schemas.") else None
        if kind is not None:
            builder: Any = kind()(existing, True, self)
        elif name in self._schemas:
            builder = self.builder(name, existing)
        else:
            raise AttributeError(f"no schema registered as {name!r}")
        with self._expression() if name.startswith("Mutations.") else contextlib.nullcontext():  # an expression (94)
            if cb is not None:
                _visit(cb, builder)
            if existing is None:
                return builder.create()
            return builder.update() if cb is not None else builder.clone()


def _shown(schema: Any) -> str:
    """A schema object in a message: its name, else its kind."""
    return repr(getattr(schema, "name", None)) if getattr(schema, "name", None) else _builder_for(schema)._noun


def _extension_problems(builder: _Builder[Any]) -> list[str]:
    """How a builder's update of the schema object it was given would do more than add members to it."""
    original, working, problems = builder._original, builder._working, []
    for name, member in builder._members_.items():
        if isinstance(member, _Prop):
            if member.get(original) != member.get(working):
                problems.append(f"changes {name!r}")
            continue
        if member.extension is not None:  # an extension's relation: its entries are its store's own, as data's are
            continue
        added = _added(member.items(original), member.items(working))
        if added is None:
            problems.append(f"removes or replaces what {name!r} holds")
        elif added and not member.extensible:
            problems.append(f"adds to {name!r}, which an extension cannot")
        elif added and member.keyed and isinstance(original, S.OfObject.Data):
            problems += _clashes(original, [member.name_of(working, referent) for referent in added])
    return problems  # a framework schema refines none, so inherits nothing an addition could redeclare


def _renamed_records(builder: _Builder[Any]) -> list[str]:
    """The branches or parts a builder's update adds (`_Records`) under a name that another of them has, for another schema
    or described otherwise: a union's or an intersection's owner and a name determine the entry (`Schemas.HasBranch`,
    `Schemas.HasPart`), so that one equal to an entry held is elided and any other refused."""
    problems = []
    for member in builder._members_.values():
        if not isinstance(member, _Records):
            continue
        held = member.items(builder._working)
        for record in _added(member.items(builder._original), held) or []:
            other = next((other for other in held if other is not record and other.name == record.name), None)
            if other is not None and other.schema is not record.schema:
                problems.append(f"adds {member.noun} {record.name!r} for {_shown(record.schema)}, which it has for "
                                f"{_shown(other.schema)}")
            elif other is not None and other.description != record.description:
                problems.append(f"adds {member.noun} {record.name!r} for {_shown(record.schema)} again, described otherwise")
    return problems


def _added(before: list[Any], after: list[Any]) -> list[Any] | None:
    """What `after` holds besides what `before` does, which it holds in the same order, wherever the additions stand
    (an object schema's anonymous adjacencies follow its named ones); None where it lacks or replaces one."""
    added, kept = [], iter(before)
    expected = next(kept, None)
    for referent in after:
        if expected is not None and referent is expected:
            expected = next(kept, None)
        else:
            added.append(referent)
    return None if expected is not None else added


def _clashes(schema: S.OfObject.Data, names: list[Any]) -> list[str]:
    """The names an extension adds to an object schema that it has already, as a property or an adjacency, or that a
    schema refining it declares."""
    problems = []
    refinements = list(schema.__dict__.get("_refinements", []))
    for refinement in refinements:
        refinements += [r for r in refinement.__dict__.get("_refinements", []) if all(r is not h for h in refinements)]
    for name in (name for name in names if name):
        if name in schema.properties or name in schema.adjacencies:
            problems.append(f"adds {name!r}, which it has")
        for refinement in refinements:
            own = S.inherited(refinement)
            if (name in refinement.properties and name not in own[0]) or (name in refinement.adjacencies and name not in own[1]):
                problems.append(f"adds {name!r}, which {_shown(refinement)} declares")
    return problems


class _Instances(_Unassignable):
    """`store.Instances.<path>`: a dotted name, each part an attribute, until it names a singleton, which it gives. An
    owned object is found from it through its owners' adjacencies, called with keys; a counted object only by visiting
    what links it (object identity 40 in [CAP-118: singletons, owned and counted objects](mbse:mbse-basis/docs/capabilities/CAP-118.md#decided))."""

    def __init__(self, store: Store, name: str):
        self._store, self._name = store, name

    def __getattr__(self, part: str) -> Any:
        if part.startswith("_"):
            raise AttributeError(part)
        name = f"{self._name}.{part}" if self._name else part
        singletons = self._store._singletons
        return self._store.singleton(name) if name in singletons else _Instances(self._store, name)

    def __call__(self, *args: Any) -> Any:
        raise LookupError(f"no singleton named {self._name!r}: an owned object is found through its owners' adjacencies, "
                          "a counted one only through what links it")

    def __repr__(self) -> str:
        return f"<Instances.{self._name}>"


class _Path(_Unassignable, Proxies._Named):
    """`store.moduleName.[...moduleName].schemaName`: a schema's name, one part per attribute; called, it builds, and
    given where an object is expected, it is the schema it names (`.schema([store.Schemas.OfInt])`)."""

    def __init__(self, store: Store, name: str):
        self._store, self._name = store, name

    def __getattr__(self, part: str) -> _Path:
        if part.startswith("_"):
            raise AttributeError(part)
        return _Path(self._store, f"{self._name}.{part}")

    def __call__(self, *args: Any) -> Any:
        store = self._store
        if store._recording and len(args) == 1 and _is_function(args[0]) and (
                store._meta_builder(self._name) is not None or getattr(store._schemas.get(self._name), "ref", False)):
            from . import Transactions  # within a spec: a schema object defined where it is linked, made by nothing else

            return Transactions._definition(store, self.as_schema(), args[0])
        return store._build(self._name, args)

    def as_schema(self) -> Any:
        """The schema it names: `store.Schemas.OfInt.as_schema()` is the store's `Schemas.OfInt`."""
        return self._store.registered(self._name)

    def _resolve(self) -> Any:
        return self.as_schema()

    def __repr__(self) -> str:
        return f"<{self._name}>"


class _Transaction(_Unassignable):
    """What a callback building a transaction is given (`store.transaction(install)`): the transaction's builder, whose
    members are its own, and the store's schemas by name, `txn.Schemas.OfObject` (object
    identity 78 in [CAP-124: writes all-or-nothing in transactions](mbse:mbse-basis/docs/capabilities/CAP-124.md#decided))."""

    def __init__(self, store: Store, builder: Any):
        self._store, self._builder = store, builder

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        schema = self._builder.as_schema()
        if name in schema.properties or name in schema.adjacencies:
            return _TransactionMember(self, getattr(self._builder, name))
        return _Path(self._store, name)

    def __repr__(self) -> str:
        return "<transaction>"


def _transaction_of(txn: _Transaction) -> tuple[Store, Any]:
    """The store and the builder of what a callback building a transaction is given (`_Transaction`)."""
    return txn._store, txn._builder


class _TransactionMember(_Unassignable):
    """A member of a transaction's builder, as `txn.uid` gives it: called, it gives back the transaction, not the builder,
    so that what follows still names the store's schemas (`txn.uid(...).Schemas`); read, the member's own."""

    def __init__(self, txn: _Transaction, member: Any):
        self._txn, self._member = txn, member

    def __call__(self, *args: Any) -> Any:
        self._member(*args)
        return self._txn

    def __getattr__(self, name: str) -> Any:
        return getattr(self._member, name)


# --- The namespaces, as `Schemas` gives them ---


class OfScalar:
    Data, Builder = S.OfScalar.Data, ScalarBuilder


class OfObject:
    Data, Builder = S.OfObject.Data, ObjectBuilder


class OfProperty:
    Data, Builder = S.OfProperty.Data, PropertyBuilder


class OfAdjacency:
    Data, Builder = S.OfAdjacency.Data, AdjacencyBuilder


class OfRelation:
    Data, Builder = S.OfRelation.Data, RelationBuilder


class OfSymbol:
    Data, Builder = S.OfSymbol.Data, SymbolBuilder


class OfParameter:
    Data, Builder = S.OfParameter.Data, ParameterBuilder


class OfUnion:
    Data, Builder, Branch = S.OfUnion.Data, UnionBuilder, S.OfUnion.Branch


class OfIntersection:
    Data, Builder, Part = S.OfIntersection.Data, IntersectionBuilder, S.OfIntersection.Part


class OfContainer:
    Data, Builder = S.OfContainer.Data, ContainerBuilder


class OfVariable:
    Data, Builder = S.OfVariable.Data, VariableBuilder


class OfPattern:
    Data, Builder = S.OfPattern.Data, PatternBuilder


class OfExpression:
    Data, Builder = S.OfExpression.Data, ExpressionBuilder


class OfConstraint:
    Data, Builder = S.OfConstraint.Data, ConstraintBuilder


class OfCollector:
    Data, Builder = S.OfCollector.Data, CollectorBuilder


class OfAny:
    Data, Builder = S.OfAny.Value, AnyValueBuilder


# `Schemas.OfX.Builder` is this: a schema builder is a `Visitors.OfObject` over its plain schema, its store's
# `Schemas.OfX` ([CAP-109: schemas as linked objects in modules](mbse:mbse-basis/docs/capabilities/CAP-109.md#decided): "Schemas.OfX.Builder must implement Visitors.OfX").
for _namespace, _own in ((S.OfScalar, OfScalar), (S.OfObject, OfObject), (S.OfProperty, OfProperty),
                         (S.OfAdjacency, OfAdjacency), (S.OfRelation, OfRelation), (S.OfSymbol, OfSymbol),
                         (S.OfParameter, OfParameter), (S.OfUnion, OfUnion), (S.OfIntersection, OfIntersection),
                         (S.OfContainer, OfContainer), (S.OfAny, OfAny), (S.OfVariable, OfVariable),
                         (S.OfPattern, OfPattern), (S.OfExpression, OfExpression), (S.OfConstraint, OfConstraint),
                         (S.OfCollector, OfCollector)):
    _namespace.Builder = _own.Builder


def _globals(builder_class: type) -> tuple[Callable[[str, Any], Any], Callable[[Any, Any], Any]]:
    """`Create` and `Update` of a named kind of schema, whose builder is `builder_class`: a global schema, created at
    once with no store and no transaction open, defined by specs attached to it that run on its first use (`Schemas._ready`)
    ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md#decided))."""

    def Create(name: str, spec: Any) -> Any:
        """The schema that `name` names, created now with that name where no schema has it yet, and `spec` attached to it
        to define it; the one `Create` gave before for `name`, where one has it, with `spec` attached to be handed a
        read-only builder: a declaration that names an existing singleton reuses it, and its writes are skipped ([CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md#decided)).
        A name given to another kind of schema, or to a singleton that is not a schema, is refused."""
        found = S._declared(name)
        if found is None:
            schema = builder_class().name(name).create()
            S._declare(name, schema)
            S._attach(builder_class, schema, spec)
            return schema
        if not isinstance(found, builder_class._data):
            raise TypeError(f"{name!r} names {_singleton_noun(found)} already: it cannot name "
                            f"{builder_class._noun} too")
        S._attach(builder_class, found, spec, False)
        return found

    def Update(schema: Any, spec: Any) -> Any:
        """`schema`, with `spec` attached to it, after those attached before, to write into it on its first use, as a
        builder given an existing object writes into that object."""
        if not isinstance(schema, builder_class._data):
            raise TypeError(f"a builder of {builder_class._noun} is given {schema!r}")
        S._attach(builder_class, schema, spec)
        return schema

    return Create, Update


def _singleton_noun(found: Any) -> str:
    """What a singleton is, as a message names it: its kind of schema, or the schema of the object it is."""
    builder = _builder_for(found)
    return builder._noun if builder is not None else f"a {object.__getattribute__(found, '_schema_name')!r}"


def _create_singleton(schema: Any, name: str, spec: Any) -> Any:
    """`schema.Create(name, spec)`: the singleton of `schema` that `name` names, declared now where `Create` gave none
    for `name`, with `spec` attached to it; else the one it gave, with `spec` attached to be handed a read-only builder,
    whose writes are skipped. The declaration is an object of `schema` that no store holds: each store that registers it
    makes an instance of its own. A name given to a schema, or to a singleton
    of another schema, is refused ([CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md#design))."""
    found = S._declared(name)
    if found is None:
        singleton = Proxies._singleton_named(Proxies.OfObject.Data(None, schema, schema.name), name)
        S._declare(name, singleton)
        if not any(s is schema for s in Proxies._SINGLETON_SCHEMAS):
            Proxies._SINGLETON_SCHEMAS.append(schema)
        S._attach(None, singleton, spec)
        return singleton
    if not isinstance(found, Proxies.OfObject.Data) or object.__getattribute__(found, "_schema") is not schema:
        raise TypeError(f"{name!r} names {_singleton_noun(found)} already: it cannot name a {schema.name!r} too")
    S._attach(None, found, spec, False)
    return found


def _update_singleton(schema: Any, singleton: Any, spec: Any) -> Any:
    """`schema.Update(singleton, spec)`: `singleton`, with `spec` attached to it, after those attached before, to write
    into each store's instance when the store registers it, as a builder given an existing object writes into that object."""
    singleton = Proxies._deref(singleton)
    if not Proxies._declaration(singleton) or object.__getattribute__(singleton, "_schema") is not schema:
        raise TypeError(f"{schema.name!r}'s Update is given {singleton!r}, which is not one of its singletons")
    S._attach(None, singleton, spec)
    return singleton


S._singletons_with(_create_singleton, _update_singleton)


# `Schemas.OfX.Create` and `Schemas.OfX.Update`, of each named kind of schema: a module declares a schema as a global.
for _namespace, _own in ((S.OfObject, OfObject), (S.OfRelation, OfRelation), (S.OfUnion, OfUnion),
                         (S.OfIntersection, OfIntersection), (S.OfContainer, OfContainer)):
    _create, _update = _globals(_own.Builder)
    _namespace.Create, _namespace.Update = staticmethod(_create), staticmethod(_update)  # type: ignore[attr-defined]

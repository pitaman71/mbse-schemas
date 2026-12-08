"""Transactions: the writes to a store, as mutation expressions over streams of frames ([FEA-027: mutations as queries](mbse:mbse-basis/docs/features/FEA-027.md);
object identity 38 to 97 in [FEA-030: clean mutation-based transactional API](mbse:mbse-basis/docs/features/FEA-030.md)).

A pattern's `spec` says what must hold of a frame: the property values the objects its symbols bind have, and the
relation entries that link them (object identity 76 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided)). It is written in the builders' own notation, over the frame, whose
members are the pattern's symbols, each a visitor of the object it binds that records mutations rather than writing
objects (58, 95):

    lambda _: _.bob.name("Bob").knows([_.ada])

Each item of a spec is written through the `Mutations` builders as a `Mutations.OfPattern`, held, as schema data, in the
pattern's property `spec`
([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)): for each symbol, the mutations of the object it binds, in order. A property written is `{"as_property": {"name": ..., "mutations": [{"set": {"value": ...}}]}}`, its value as
`Plain` writes a property's; an adjacency's entries are `{"as_adjacency": {"name": ..., "mutations": [{"insert":
{"entries": [...]}}]}}`, each entry `{"mutations": [...]}` of its links (`as_link`) and properties (`as_property`), as a
snapshot writes an entry, leaving out the object's own link. A link's `reference` names the object another symbol binds,
`{"reference": {"symbol": "ada"}}`, or an object by its path, `{"reference": {"path": ...}}` (a schema object, a
singleton or an owned object), as `References.OfObject` writes one; or the link defines a new object where it is linked, `{"def": {"schema": ..., "mutations": [...]}}`. An adjacency's
entries are removed as a builder's adjacency removes them, `knows(lambda a: a.remove(lambda e: e.known(_.bob)))`,
recorded `{"remove": {"entries": [...]}}`, and all of them by `clear()`, recorded `{"clear": {}}`.

`store.transduce(spec)` gives a transaction as a transducer ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below), as the user decided, 2026-11-29): a callable
that, called on a stream of frames, executes the transaction over them within a transaction of its own, streaming each
frame as it is made and last the whole stream's end, which carries its outcome; `store.transaction(spec)`, deprecated,
collects it over one empty frame. A transaction is executed sequentially: its stream starts as one frame, empty, and each term
makes the frames it passes on through `then`. A map binds each symbol its frame lacks to every object of its schema,
reachable from the store's singletons, whose spec holds; an upsert binds what it finds the same way and creates what it
does not, writing its spec where it does not hold; an update writes its spec; a reduce drops symbols; a partition runs
its branches and joins what they end with; an include and an exclude write nothing, passing each frame on, what they
list fetched into its journal or filtered out of it ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md)). It gives the frames its chain
ends with, each the objects its symbols bind, by symbol. A spec holds where the entries it inserts are held and those it
removes are absent: an entry is removed where every link and property the removal gives agrees with it, so that run
again, a spec that removes writes nothing.

Within a transaction, a layer's scope (`with store.transaction() as txn:`, the imperative scope, deprecated), the transaction open (`Transaction`, a first piece of [the
transaction-object proposal](mbse:mbse-schemas/docs/proposals/transaction-object/README.md)) executes the suffix of a transaction's expression over input frames with
`txn.exec(frame, remainder, allow_write)`, giving a stream, a generator, and opening and committing no transaction of
its own ([CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308); [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). What passes is visitors, as [PRI-004: one visitor protocol per kind](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-004)
has it: `frame` a `References.OfFrame` value, built fluently or read from the wire alike, or a stream of them;
`remainder` the term of a `Mutations.OfTransaction` where execution starts, the suffix of the expression whose root
is yet to be executed, the expression itself from its root, or None, nothing. The stream gives `References.OfFrame`
values, each carrying the id of its input frame, `scope`, and each input frame's end with its completion marker, a
`References.OfEnd` value of that scope, which marks the end and nothing else; one in the input is passed through. Each frame given is its journal, a
`Changes.Transaction`: its bindings, each object by its reference, and what its path's clauses referenced or changed,
read or written ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)). Writing, it interprets the expression fully; `store.transduce(spec)`
runs it over its input frames, and the deprecated `store.transaction(spec)` collects that over one empty frame,
leaving out the terminal ones. Read-only, it interprets over what the store
holds, writing nothing: where it holds nothing to bind a symbol, or a term would write, the frame halts, given as
bound so far, its `remainder` the subterm where the rest begins, which `remainder(transaction, subterm)` resolves to
the term there; the same transaction completes it, given it and that term, writing, as the loopback of a store with no
layer below. A partition keeps its join: the rest of a branch a frame halted in is executed by the loopback, within the
transaction. All of it commits, or is dropped, with the scope: a frame annotated with an error, or an error raised
having written, refuses the transaction (`Transaction.refusal`), which its layer's commit reads. `subterm(term)` and `expression(term)` say where a
term is, as the wire writes it, and in what expression.

A symbol of a meta-schema (`store.Schemas.OfObject`, ...) binds schema objects: a module's `install(txn)` upserts its
schemas, each found by its name, so that a transaction defines and extends schemas (object identity 86 in [CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md#decided)).

An upsert's symbol of an owned schema, unless a term before it binds it, is written with its one owning entry in the
same clause, giving every key, its owner a singleton, a symbol given a reference, an object reference, a symbol a term
before it binds, or a symbol so written and listed before it, so that the upsert, binding a clause's symbols in the
order the clause lists them, finds or creates the object through that entry ([CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md)):

    lambda _: _.book.contacts({"ada": lambda e: e.contact(_.ada)})

`validate(store, transaction, context)` reports, on request and from the expression alone, each clause that breaks
that rule; interpreting an expression does not check it, and a clause that breaks it runs as written.

Each layer of a stack interprets with an interpreter of its own, coupled with it ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#stacking-by-mutation-transactions)):
`Interpreter`, the base class, holds what every layer interprets alike, the walk of the terms, binding symbols, frames
and their errors, unique clauses checked at commit and the stream, and drives the layer's reads and writes of its own
storage through the hooks a layer's class gives; `InMemory` is a store in memory's, `Builders.Store`'s, which reads its
proxies and writes through its builders, and keeps a cache layer's forwarding to the layer below.
"""

from __future__ import annotations

import abc
import contextlib
import itertools
import re
import weakref
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from . import Errors, Plain, Proxies
from . import Schemas as S

__all__ = ["FrameError", "InMemory", "Interpreter", "Refused", "Transaction", "expression", "remainder", "single", "subterm",
           "validate"]


def _recorded(store: Any, symbols: Mapping[str, Any], spec: Any) -> Plain.Writer:
    """The item a spec's callback records over a frame of `symbols`, a `Mutations.OfPattern`, written through the
    `Mutations` builders: for each symbol, the clauses of the object it binds ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331))."""
    frame = _SpecFrame(store, symbols)
    store._recording += 1
    try:
        Proxies._visit(spec, frame)
    finally:
        store._recording -= 1
    return Plain._spec_item([(name, state.clauses()) for name, state in frame._states.items() if state.written])


def _definition(store: Any, schema: Any, spec: Any) -> _Recorder:
    """A schema object a spec defines where it is linked, `store.Schemas.OfContainer(cb)` within one: its members as
    `spec` writes them, recorded; linked, it is written as a definition (`Mutations.OfObject.Def`)."""
    recorder = _Recorder(_State(store, schema))
    recorder._state.loose = True
    Proxies._visit(spec, recorder)
    return recorder


class _SpecFrame(Proxies._Unassignable):
    """The frame a spec is written over: its members are the pattern's symbols, each the recording visitor of the
    object it binds."""

    def __init__(self, store: Any, symbols: Mapping[str, Any]):
        object.__setattr__(self, "_store", store)
        object.__setattr__(self, "_symbols", symbols)
        object.__setattr__(self, "_states", {})

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        symbol = self._symbols.get(name)
        if symbol is None:
            return Proxies._Empty(f"{name!r} is not a symbol of the pattern")
        state = self._states.get(name)
        if state is None:
            state = self._states[name] = _State(self._store, _recorded_schema(self._store, name, symbol), name)
        return _Recorder(state)

    def __repr__(self) -> str:
        return "<frame>"


def _given_reference(symbol: Any) -> Any:
    """The `References.OfObject` a pattern's symbol is given in place of a schema (`Schemas.OfSymbol`'s `reference`,
    which `References.install` adds); None where it is given none."""
    return Proxies._built(symbol.__dict__.get("_extended", {}).get("reference"))


def _exactly_one(name: str, symbol: Any, error: type[Exception]) -> Any:
    """A symbol's reference, refused where it has both a schema and a reference, or neither (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))."""
    reference = _given_reference(symbol)
    if (reference is None) == (symbol.schema is None):
        given = "neither a schema nor a reference" if reference is None else "both a schema and a reference"
        raise error(f"symbol {name!r} has {given}: a symbol has exactly one")
    return reference


def _recorded_schema(store: Any, name: str, symbol: Any) -> Any:
    """The schema of the object a symbol binds, by which its spec items are written (its mutation builder's, Object
    identity, Decided, 58 and 76): its own, or, given a reference, that of the object the reference designates where
    the store holds it, else, or where it is not present, the schema its path implies, through the store's schemas
    alone (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)); refused where the path cannot be followed."""
    from . import References

    reference = _exactly_one(name, symbol, TypeError)
    if reference is None:
        return symbol.schema
    path = Plain.ToPlain(store)(reference.as_schema(), reference)["path"]
    designated = References._designated_schema(store, reference)  # as the store's interpreter reads it
    if designated is not None:
        return designated
    try:
        return References.implied(store, path)
    except LookupError as error:
        raise LookupError(f"symbol {name!r} is given a reference whose path {error}: a spec writes what its object's "
                          "schema declares") from None


class _State:
    """What a spec writes of one object: its properties' values, and the entries of its adjacencies, in order."""

    def __init__(self, store: Any, schema: Any, symbol: str | None = None):
        self.store, self.schema, self.symbol = store, schema, symbol
        self.loose = False  # defined by `_definition`, and not linked yet
        self.values: dict[str, Any] = {}
        self.written: list[tuple[str, Any]] = []  # ("property", name) or ("adjacency", (name, entries, verb)), in order

    def clauses(self) -> list[Plain.Writer]:
        """What it records, as clauses written through the `Mutations` builders, in order: a property's value, a
        value's builder finished as a builder's is, or cleared; an adjacency's entries."""
        clauses: list[Plain.Writer] = []
        for kind, what in self.written:
            if kind == "property":
                clauses.append(Plain._clause_property(what, Proxies._built(self.values.get(what))))
            else:
                name, entries, verb = what
                clauses.append(Plain._clause_adjacency(name, verb, [entry.written() for entry in entries]))
        return clauses


class _Recorder(Proxies._Unassignable):
    """`Visitors.OfObject` over the object a symbol binds, or one a spec defines where it is linked: its properties and
    adjacencies are members, which record what they are given."""

    def __init__(self, state: _State):
        object.__setattr__(self, "_state", state)

    def as_schema(self) -> Any:
        return self._state.schema

    @property
    def _linked_schema(self) -> Any:
        """The schema of the object it records, which a link may link (`Proxies._schema_of`)."""
        return self._state.schema

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        state = self._state
        if name == "spec" and state.schema is state.store.registered("Schemas.OfPattern"):
            return _RecordedSpec(self)
        if name in state.schema.properties:
            return _RecordedProperty(self, name)
        if name in state.schema.adjacencies:
            return _RecordedAdjacency(self, name)
        return Proxies._Empty(f"{name!r} is not a property or adjacency of {Proxies._a(Proxies._noun(state.schema))}")

    def __repr__(self) -> str:
        return f"<spec of {self._state.symbol or 'an object'}>"


class _RecordedProperty(Proxies._Unassignable):
    """A property of a recorded object: written as a builder's is (`Visitors.OfProperty`), and recorded."""

    def __init__(self, recorder: _Recorder, name: str):
        object.__setattr__(self, "_recorder", recorder)
        object.__setattr__(self, "_name", name)

    def _visitor(self) -> Proxies._Property:
        state = self._recorder._state
        return Proxies._Property(state.values, self._name, state.schema.properties[self._name], state.store,
                                 self._recorder, True, self._note)

    def _note(self) -> None:
        state = self._recorder._state
        if ("property", self._name) not in state.written:
            state.written.append(("property", self._name))

    def __call__(self, spec: Any) -> _Recorder:
        if not Proxies._is_function(spec):
            spec = _shorthand(self._recorder._state, self._name)(spec)
        self._visitor()(spec)
        self._note()
        return self._recorder

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._visitor(), name)


class _RecordedSpec(Proxies._Unassignable):
    """A pattern's spec, written in a spec: its property `spec` ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)), each callback recorded over the
    symbols the pattern declares before it in the spec, as a pattern's builder records its own (`Builders._Spec`), and
    read within their schemas."""

    def __init__(self, recorder: _Recorder):
        object.__setattr__(self, "_recorder", recorder)

    def __call__(self, specs: Any) -> _Recorder:
        state = self._recorder._state
        symbols = _declared(state)
        items = [specs] if Proxies._is_function(specs) else list(specs)
        written = [_recorded(state.store, symbols, item) for item in items]
        return _RecordedProperty(self._recorder, "spec")(lambda p: Plain._append(p, written))


def _declared(state: _State) -> dict[str, Any]:
    """The symbols a recorded pattern declares, by name, each with the schema its entry links: one the store holds,
    since a spec is recorded before its transaction runs."""
    symbols: dict[str, Any] = {}
    for kind, what in state.written:
        if kind == "adjacency" and what[0] == "symbols" and what[2] == "insert":
            for entry in what[1]:
                held = entry._links["symbol"]
                typed = [w for k, w in held.written if k == "adjacency" and w[0] == "schema" and w[2] == "insert"]
                ref = typed[0][1][0]._links["schema"] if typed else None
                if not isinstance(ref, _Ref) or ref.target is None:
                    raise ValueError(f"symbol {entry._values['name']!r} of a pattern whose spec a spec records names no "
                                     "schema the store holds: name it by its path, an earlier install's")
                symbols[entry._values["name"]] = SimpleNamespace(schema=ref.target)
    return symbols


def _shorthand(state: _State, name: str) -> Any:
    """What a schema object's builder makes of a value given whole to its property `name` (`_Prop.shorthand`), so that
    a spec takes what the builder does (`uniques("schema")`); a value as it is, for data's."""
    from . import Builders

    builder = state.store._meta_builder_class_of(state.schema)
    member = builder._members_.get(name) if builder is not None else None
    return member.shorthand if isinstance(member, Builders._Prop) else (lambda value: value)


class _RecordedAdjacency(Proxies._Unassignable):
    """An adjacency of a recorded object: its entries inserted, removed or cleared, recorded, as a builder's adjacency
    takes them (`insert(cb)`, `remove(cb)`, `clear()`). Called with a callback, it visits through it;
    with an iterable, the peer shorthand, each item an entry's callback or the object to link; with a mapping, where
    its relation has two links and one property, each item an entry keyed by that property (mappings
    for keyed adjacencies, [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md#decided))."""

    def __init__(self, recorder: _Recorder, name: str):
        object.__setattr__(self, "_recorder", recorder)
        object.__setattr__(self, "_name", name)
        state = recorder._state
        object.__setattr__(self, "_schema", state.schema.adjacencies[name])

    def as_schema(self) -> Any:
        return self._schema

    def _other(self) -> str:
        others = [link for link in self._schema.relation.entry.links if link != self._schema.me]
        if len(others) != 1:
            raise TypeError(f"adjacency {self._name!r}: entries of {self._schema.relation.name or 'its relation'} have "
                            "more than two links; give each entry's links")
        return others[0]

    def _record(self, entries: list[_Entry], verb: str = "insert") -> None:
        self._recorder._state.written.append(("adjacency", (self._name, entries, verb)))

    def insert(self, spec: Any) -> _RecordedAdjacency:
        entry = _Entry(self._recorder._state.store, self._schema.relation, self._schema.me)
        Proxies._visit(spec, entry)
        self._record([entry])
        return self

    def remove(self, spec: Any) -> _RecordedAdjacency:
        """Removes every entry that agrees with the one `spec` gives: each link and property it gives equal to the
        entry's; a keyed adjacency's entry by its name."""
        entry = _Entry(self._recorder._state.store, self._schema.relation, self._schema.me)
        Proxies._visit(spec, entry)
        self._record([entry], "remove")
        return self

    def clear(self) -> _RecordedAdjacency:
        """Removes every entry the adjacency holds."""
        self._record([], "clear")
        return self

    def __call__(self, spec: Any) -> _Recorder:
        if Proxies._is_function(spec):
            Proxies._visit(spec, self)
            return self._recorder
        store, relation = self._recorder._state.store, self._schema.relation
        entries = []
        if isinstance(spec, Mapping):
            keys = list(relation.entry.properties)
            if len(relation.entry.links) != 2 or len(keys) != 1:
                raise TypeError(f"adjacency {self._name!r} takes a mapping only where its relation has two links and one "
                                "property")
            for key, value in spec.items():
                entry = _Entry(store, relation, self._schema.me)
                entry._values[keys[0]] = key
                entry._give(self._other(), value)
                entries.append(entry)
        elif isinstance(spec, (str, bytes)) or not isinstance(spec, Iterable):
            raise TypeError(f"adjacency {self._name!r} takes an iterable of entries or of what it links, a mapping, or a "
                            f"callback taking the adjacency; got {spec!r}")
        else:
            for item in spec:
                entry = _Entry(store, relation, self._schema.me)
                if Proxies._is_function(item):
                    entry._other = self._other()
                    Proxies._visit(item, entry)
                    if entry._other not in entry._links:  # given no link, it defines the object it links, as a builder's
                        entry._defined(entry._other)
                else:
                    entry._link(self._other(), item)
                entries.append(entry)
        self._record(entries)
        return self._recorder


class _Entry(Proxies._Unassignable):
    """One entry a spec inserts, as the peer shorthand gives it (`OfThem.Visitor`): its properties, its link, and,
    through the link, the members of a new object it defines where the link is not given; a kind union's kinds too."""

    def __init__(self, store: Any, relation: Any, me: str):
        for name, value in (("_store", store), ("_relation", relation), ("_me", me), ("_values", {}), ("_links", {}),
                            ("_other", None)):
            object.__setattr__(self, name, value)

    def as_schema(self) -> Any:
        return self._relation.entry

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            super().__setattr__(name, value)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name in self._relation.entry.properties:
            return _EntryProperty(self, name)
        if name in self._relation.entry.links and name != self._me:
            return lambda target: self._link(name, target)
        for link in self._relation.entry.links:
            kinds = Proxies._link_kinds(self._relation, link) if link != self._me else None
            if kinds is not None and name in kinds:
                return lambda spec, link=link, kind=kinds[name]: self._define(link, kind, spec)
        if self._other is not None:
            return _Chained(getattr(_Recorder(self._defined(self._other)), name), self)
        return Proxies._Empty(f"{name!r} is not a link or property of the relation")

    def _link(self, link: str, target: Any) -> _Entry:
        """Links what `target` gives: an object another symbol binds, one a path names, or a new one a callback
        defines; in a list of one, as a link's builder takes it."""
        if isinstance(target, (list, tuple)):
            if len(target) != 1:
                raise TypeError(f"link {link!r} links one schema, got {len(target)}")
            (target,) = target
        if Proxies._is_function(target):
            store = self._store
            kinds = Proxies._link_kinds(self._relation, link)
            if kinds is not None:
                raise TypeError(f"link {link!r} is a kind union: define through one of its kinds, {', '.join(kinds)}")
            schema = store.registered(store._filled(self._relation, link))
            return self._define(link, schema, target)
        if isinstance(target, _Recorder) and target._state.loose:
            target._state.loose = False  # defined where it is linked (`_definition`), once
            self._links[link] = target._state
            return self
        self._links[link] = _reference(self._store, target)
        return self

    def _define(self, link: str, schema: Any, spec: Any) -> _Entry:
        Proxies._visit(spec, _Recorder(self._defined(link, schema)))
        return self

    def _defined(self, link: str, schema: Any = None) -> _State:
        """The new object the entry defines through `link`, made the first time it is written."""
        held = self._links.get(link)
        if isinstance(held, _State):
            return held
        if held is not None:
            raise ValueError(f"link {link!r} links an object a spec does not define: write its members in its own spec")
        if schema is None:
            store = self._store
            kinds = Proxies._link_kinds(self._relation, link)
            if kinds is not None:
                raise TypeError(f"link {link!r} is a kind union: define through one of its kinds, {', '.join(kinds)}")
            schema = store.registered(store._filled(self._relation, link))
        state = self._links[link] = _State(self._store, schema)
        return state

    def _give(self, link: str, value: Any) -> None:
        """A mapping's value: a callback given the entry, the key already written, or a value given to the one member
        that accepts it, the entry's link or one of the linked object's properties and adjacencies."""
        if Proxies._is_function(value):
            self._other = link
            Proxies._visit(value, self)
            if link not in self._links:  # given no link, it defines the object it links, as a builder's
                self._defined(link)
            return
        if Proxies._is_parameter(Proxies._durable(value)):  # in the place of the object the entry links (CAP-312)
            self._link(link, value)
            return
        schema, takers = None, [("link", link)] if Proxies._links(self._store, self._relation, link, value) else []
        declared = self._relation.entry.links[link].schema
        known = isinstance(declared, S.OfObject.Data) and declared.ref or len(self._store._filling(self._relation, link)) == 1
        if known or not takers:  # where no one schema fills the link, the object it links has no members known
            schema = self._store.registered(self._store._filled(self._relation, link))
            takers += [("property", name) for name, prop in schema.properties.items() if Proxies._holds(prop.schema, value)]
            takers += [("adjacency", name) for name, adjacency in schema.adjacencies.items()
                       if Proxies._links_through(self._store, adjacency, value)]
        if len(takers) != 1:
            raise TypeError(f"{'no member' if not takers else 'more than one member'} of the entry takes {value!r}: "
                            "give a callback")
        kind, name = takers[0]
        if kind == "link":
            self._link(link, value)
        elif kind == "property":
            _RecordedProperty(_Recorder(self._defined(link, schema)), name)(value)
        else:
            _RecordedAdjacency(_Recorder(self._defined(link, schema)), name)([value])

    def written(self) -> Plain.Writer:
        """The entry as a clause gives it, written through the `Mutations` builders: its links set, each to what it
        refers to or defines, then the properties it gives values."""
        parts = [Plain._part_link(link, Plain._to_definition(self._store.name_of(held.schema), held.clauses())
                                  if isinstance(held, _State) else held.writer) for link, held in self._links.items()]
        for name in self._relation.entry.properties:
            value = Proxies._built(self._values.get(name))
            if value is not None:
                parts.append(Plain._part_property(name, value))
        return Plain._entry_of(parts)


class _EntryProperty(Proxies._Unassignable):
    """A property of an entry a spec inserts."""

    def __init__(self, entry: _Entry, name: str):
        object.__setattr__(self, "_entry", entry)
        object.__setattr__(self, "_name", name)

    def __call__(self, spec: Any) -> _Entry:
        entry = self._entry
        Proxies._Property(entry._values, self._name, entry._relation.entry.properties[self._name], entry._store, entry,
                          True)(spec)
        return entry


class _Chained(Proxies._Unassignable):
    """A member of the object an entry defines, read through the entry: called, it writes, and gives back the entry, so
    that an item's clauses chain."""

    def __init__(self, member: Any, entry: _Entry):
        object.__setattr__(self, "_member", member)
        object.__setattr__(self, "_entry", entry)

    def __call__(self, spec: Any) -> _Entry:
        self._member(spec)
        return self._entry


@dataclass(frozen=True)
class _Ref:
    """How a spec refers to an object it does not define, as a link set's writer; `target`, the object at the path it
    refers to, or None where it refers otherwise."""

    writer: Plain.Writer
    target: Any = None


def _reference(store: Any, target: Any) -> _Ref:
    """How a spec refers to an object it does not define: the symbol that binds it, or its path. A counted object has
    no path: a spec reaches it through a symbol."""
    from . import Paths

    if Proxies._is_parameter(Proxies._durable(target)) or Proxies._parameter_in(target) is not None:
        parameter = Proxies._durable(Proxies._parameter_in(target) or target)
        return _Ref(Plain._to_parameter(parameter))  # in the object's place (CAP-312)
    if isinstance(target, _Recorder):
        if target._state.symbol is None:
            raise ValueError("an object a spec defines is linked where it is defined")
        return _Ref(Plain._to_symbol(target._state.symbol))
    target = Proxies._deref(target)
    if isinstance(target, Proxies._ObjectData) and Proxies._counted(target):
        raise ValueError(f"a counted {target._schema_name!r} has no path: a spec refers to it through a symbol")
    return _Ref(Plain._to_path(Paths.of(target)), target)


# --- The executor ---

@dataclass(frozen=True)
class FrameError:
    """An error annotated on a frame ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)): where in
    the expression it arose, `subterm`, the term that was processing the frame, by its path in the transaction's
    expression on the wire (`Plain.ToPlain(store).Transaction`), as a decoding error locates what it reads there
    (`$.mutations[0].map.then[0].update`); its `kind`, the name of the error's class (`ValueError`); and its `message`.
    `error` is the error itself, where it arose here, None where the annotation was made otherwise; it is not
    compared."""

    subterm: str
    kind: str
    message: str
    error: BaseException | None = field(default=None, compare=False, repr=False)


class _Remainder:
    """Private to the interpreters: the suffix of a transaction's expression yet to be executed over a frame ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)),
    what `txn.exec` resolves the term it is given to (`_located`): the term at `at`, its path in the expression's wire
    form (`("mutations", 0, "map", "then", 0, "update")`, which `subterm` writes `$.mutations[0].map.then[0].update`),
    and the terms after it in its chain, through `then`, to the end of the transaction, or of the branch it is in; at
    `()`, nothing. A position in `transaction`, the original expression, not a copy of it: as it is a suffix, no rewrite
    is required. Where a frame halts within a term, a map that bound some of its symbols and not the rest, the term is
    the remainder's first, and the frame binds those symbols: executed again over it, the term binds the rest, as a term
    binds only the symbols its frame does not."""

    __slots__ = ("transaction", "at")

    def __init__(self, transaction: Any, at: tuple[str | int, ...]):
        self.transaction, self.at = transaction, tuple(at)

    @property
    def subterm(self) -> str:
        """Where the remainder starts, as `FrameError.subterm` writes it; `$` for nothing."""
        return Errors.path(*self.at)


_STEP = re.compile(r"\.([A-Za-z_$][A-Za-z0-9_$]*)|\[(\d+)\]")  # a term's steps: adjacencies, kinds and indexes


def _at(subterm: str) -> tuple[str | int, ...]:
    """The position a subterm names, `$.mutations[0].map.then[0].update`, the inverse of `Errors.path`; refused
    (`ValueError`) where it is no subterm."""
    steps: list[str | int] = []
    rest = subterm[1:] if subterm.startswith("$") else None
    while rest:
        match = _STEP.match(rest)
        if match is None:
            break
        name, index = match.groups()
        steps.append(name if name is not None else int(index))
        rest = rest[match.end():]
    if rest is None or rest or Errors.path(*steps) != subterm:
        raise ValueError(f"not a subterm: {subterm!r}")
    return tuple(steps)


def remainder(transaction: Any, subterm: str | None) -> Any:
    """The remainder a subterm names in `transaction`, a `Mutations.OfTransaction`: the visitor of the term it starts
    at, what `txn.exec` takes. `subterm` is where a frame halted, as `References.OfFrame`'s `remainder` writes it
    (`$.mutations[0].map.then[0].update`), so that a layer given a frame resolves it in its own copy of the expression,
    whose positions are the same, and no one reads a subterm's text; `$` is the expression itself, executed from its
    root; None, where a frame is complete, is None, nothing to execute. Refused (`ValueError`) where it names no term of
    the expression."""
    if subterm is None:
        return None
    at, target = _at(subterm), Proxies._durable(transaction)
    if not at:
        return target
    try:
        term = _term_at(target, at)
        where = _located(Proxies._store_of(target), term)
    except (AttributeError, IndexError, TypeError, ValueError):
        where = None
    if where is None or where[0] is not target or where[1] != at:
        raise ValueError(f"{subterm} names no term of the transaction's expression")
    return term


def _located(store: Any, term: Any) -> tuple[Any, tuple[str | int, ...]]:
    """Where a term is: the `Mutations.OfTransaction` it is of, and its path in that expression's wire form, found by the
    entries that link it, each relation of the expression to the term before it; a whole transaction is at its root
    term, `()` where it has none. Refused where it is no term, or of no transaction."""
    target = Proxies._durable(term)
    schema = target.as_schema() if isinstance(target, Proxies._ObjectData) else None
    name = None if schema is None else store.name_of(schema)
    if name == "Mutations.OfTransaction":
        root = _next(target, "mutations")
        return target, () if root is None else ("mutations", 0, _kind(store, root))
    if name is None or _kind(store, target) is None:
        raise TypeError("txn.exec takes a remainder: a term of a transaction's expression, the expression, a callback "
                        f"building one, or None, not {term!r}")
    steps: list[str | int] = []
    links = (("Mutations.HasRoot", "term", "transaction", "mutations"), ("Mutations.Then", "next", "term", "then"),
             ("Mutations.Otherwise", "next", "partition", "none"), ("Mutations.Branching", "branch", "partition",
                                                                       "branches"))
    while True:
        found = [(adjacency, getattr(entry, before)) for relation, me, before, adjacency in links
                 for entry in Proxies._table(target, id(store.registered(relation)), store).values()
                 if Proxies._durable(getattr(entry, me)) is target]
        if not found:
            raise ValueError("a remainder is a term of a transaction's expression, and this one is of none")
        adjacency, parent = found[0]
        parent = Proxies._durable(parent)
        if adjacency == "branches":
            steps[:0] = ["branches", [Proxies._durable(e.branch) for e in parent.branches].index(target)]
        else:
            steps[:0] = [adjacency, 0, _kind(store, target)]
        if adjacency == "mutations":
            return parent, tuple(steps)
        target = parent


def subterm(term: Any) -> str:
    """Where a term is in the transaction's expression it is of, as the wire writes it and `remainder` reads it,
    `$.mutations[0].map.then[0].update`; `$` for the expression itself."""
    target = Proxies._durable(term)
    store = Proxies._store_of(target)
    transaction, at = _located(store, target)
    return "$" if transaction is target else Errors.path(*at)


def expression(term: Any) -> Any:
    """The transaction's expression, a `Mutations.OfTransaction`, that a term is of; the expression itself for one."""
    target = Proxies._durable(term)
    return _located(Proxies._store_of(target), target)[0]


class _Frame(dict[str, Any]):
    """A frame, as the interpreters keep it, private to them ([PRI-044: schema-governed data, else private bespoke structures](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-044)): what `txn.exec` takes and gives is
    `References.OfFrame` values, and what it keeps of each it gave that binds a counted object is this, so that one given
    back to it within the transaction is resumed as it was (`Transaction._counted`). The objects its symbols
    bind, by symbol; and its `errors`, each what failed as a term processed it ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)),
    none where none did. The deprecated `store.transaction` gives these, each a mapping of its symbols to their objects'
    references.

    One `store.transaction` or `txn.exec` gives back is its `journal` ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318),
    as the user decided: "frames contained journals which contained changes"): a `Changes.Transaction`, a value that
    outlives the transaction, whose `symbols` are the frame's bindings, each a `Changes.Symbol`, an object by its
    reference, a schema object by its reference from the root module (`References.OfSchema`'s path), and whose `changes`
    are what its path's clauses referenced or changed, read or written alike: each property a clause of the term that made it,
    or of an ancestor of that term, names of an object a symbol binds, set to the value it holds, or cleared where it
    holds none; each relation entry such a clause names that is held, inserted, with its properties; and each one it
    removes, or a map finds absent, that is not, removed (`Changes.OfEntry.Remove`). Nothing else:
    the schema is not consulted for more, and a sibling branch's clauses are not on its path. Its id is the
    transaction's uid and the frame's position in the stream (`uid#n`). Its bindings, by symbol, are read from its
    journal, each symbol's reference, as data (`frame["ada"]`), holding no visitor ([CAP-315: every read within a
    transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#decided)). A counted object, or one the transaction deleted, has no reference: it is left out of
    the journal, and the frame refuses it, its symbol read raising `LookupError`, `References.of` writing it as an
    error annotated on the frame.

    One `txn.exec` gives also carries `scope`, the id of the input frame it descends from, and, where it halted
    unfinished, its `remainder`, the suffix of the expression yet to be executed over it (`_Remainder`); None where it
    is complete. Given to `txn.exec`, a frame's `scope` is its id, where it has one. A frame the interpreter makes as it
    walks the terms binds the objects themselves, and carries no journal.

    A frame a term drops (a map whose spec fails, a reduce or a partition discarding it) whose path changed anything is
    `terminal`, a routing mark: every later term and every layer below passes it through, uninterpreted, down to the
    layer that commits. `txn.exec` gives it, as it gives every frame; the outermost caller, `store.transaction`, leaves
    it out, and a layer above passes it down. Its writes are in the committing layer's transaction already, which
    commits them; its journal is not what commits. A frame dropped whose path changed nothing is dropped."""

    def __init__(self, bound: Mapping[str, Any] | None = None, errors: Iterable[FrameError] = (),
                 remainder: _Remainder | None = None, scope: str | None = None, journal: Any = None,
                 terminal: bool = False):
        super().__init__(bound or {})
        self.errors: list[FrameError] = list(errors)
        self.remainder, self.scope, self.journal, self.terminal = remainder, scope, journal, terminal
        self._trail: tuple[Any, ...] = ()  # the terms that made it, in order, within the layer that walks them
        self._changed = False  # whether its path changed anything, within the layer that walks it

    def __getitem__(self, name: str) -> Any:
        found = super().__getitem__(name)
        if isinstance(found, Refused):
            raise LookupError(f"symbol {name!r} of the frame: {found.message}")
        return found

    def get(self, name: str, default: Any = None) -> Any:  # type: ignore[override]
        return self[name] if name in self else default


class Refused:
    """What a frame given back holds for a symbol that binds an object that has no reference, a counted object or one
    the transaction deleted: its every use is refused, saying why, `message`; but where it has a `target`, the object it
    binds, a frame given back that binds it is kept by the transaction that gave it (`Transaction._counted`), so that
    given again to `exec` within it, `target` is resumed there. A layer's `Interpreter.given` gives one for such an
    object, `Refused(message, target, interpreter.life)`, or with no `target` where nothing is to be resumed; `life`,
    the transaction's life, is kept as it is given, the transaction keeping the frame deciding where it is resumed."""

    def __init__(self, message: str, target: Any = None, life: Any = None):
        self.message, self._target, self._life = message, target, life

    def __getattr__(self, name: str) -> Any:
        raise LookupError(self.message)

    def __repr__(self) -> str:
        return "<refused: a counted object>"


_REFUSALS: dict[str, type[Exception]] = {"ValueError": ValueError, "TypeError": TypeError, "LookupError": LookupError}


def _refusal(kind: str, message: str) -> Exception:
    """The error an annotation read from a frame's value stands for, raised where the scope commits nothing: of the kind
    it names, where it is one the framework raises (`ValueError`, `TypeError`, `LookupError`), else `RuntimeError`."""
    return _REFUSALS.get(kind, RuntimeError)(message)


def _frame_of(store: Any, plain: Mapping[str, Any], transaction: Any = None) -> _Frame:
    """The frame a `References.OfFrame` value is, from its plain form, as `store`'s: its bindings, its journal's
    symbols, each by its reference; its errors, each standing for an error of its kind (`_refusal`); its scope; whether
    it is terminal; its journal; and, where `transaction` is the expression it was executed over, its remainder in
    it."""
    from . import Changes

    held = plain.get("journal")
    journal = None if held is None else Plain.FromPlain(store)(store.registered("Changes.Transaction"), held)
    errors = [FrameError(e.get("subterm", "$"), e.get("kind", ""), e.get("message", ""),
                         _refusal(e.get("kind", ""), e.get("message", ""))) for e in plain.get("errors", [])]
    rest = plain.get("remainder")
    return _Frame({} if journal is None else Changes._bindings(journal), errors,
                  None if rest is None or transaction is None else _Remainder(transaction, _at(rest)),
                  plain.get("scope"), journal, bool(plain.get("terminal")))


class _Halt(Exception):
    """A term that would write, interpreted read-only: its frame halts at it, writing nothing (`Interpreter._written`)."""


_ABSENT = object()
"""What a frame's reference binds where it designates nothing the layer holds."""


def _raised(frames: list[_Frame]) -> list[_Frame]:
    """`frames`, where none is annotated with an error; else the first error annotated is raised, the one that arose
    first, as it arose, its `frames` all the frames, those annotated among them ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309))."""
    failed = next((frame for frame in frames if frame.errors), None)
    if failed is not None:
        error = failed.errors[0].error
        assert error is not None  # annotated here
        error.frames = frames  # type: ignore[attr-defined]
        raise error
    return frames


def _execute(store: Any, transaction: Any) -> list[_Frame]:
    """Executes a transaction's expression over the store, sequentially, by its interpreter (`Interpreter._execute`):
    the library's own (a decoder's, a cache layer's applying what the layer below changed). A store standing in for
    another, which reads and writes through it, as a test's recorder does, is interpreted as itself."""
    interpreter = store.interpreter()
    if interpreter.store is not store:
        interpreter = InMemory(store)
    return interpreter._execute(transaction)


def _expression(store: Any, given: Any) -> Any:
    """What `txn.exec` is given to execute, as an expression or a term: a callback building one, built as an expression
    is, outside the transaction (94), given the store's schemas by name (`Builders.Store.expressed`); else as it is."""
    from . import Builders

    return store.expressed(given) if Builders._is_function(given) else Proxies._durable(given)


def _remainder(store: Any, given: Any) -> _Remainder:
    """What `txn.exec` is given to execute, as the interpreters keep it: the term a visitor is of, where it is in its
    expression (`_located`); a whole transaction's expression from its root term, at `()` where it has none; None,
    nothing, at `()`."""
    return _Remainder(None, ()) if given is None else _Remainder(*_located(store, given))


def _term_at(transaction: Any, at: tuple[str | int, ...]) -> Any:
    """The term at `at` in a transaction's expression, its path in the wire form: each step an adjacency of one entry
    (`mutations`, `then`, `none`), its index and the kind of the term it links, or `branches` and a branch's index."""
    term, step = transaction, 0
    while step < len(at):
        if at[step] == "branches":
            term = list(term.branches)[at[step + 1]].branch
            step += 2
        else:
            term = _next(term, str(at[step]))
            step += 3
    return term


def _ancestors(transaction: Any, at: tuple[str | int, ...]) -> tuple[Any, ...]:
    """The terms before the term at `at` on its path in a transaction's expression, from its root: what a frame given
    with a remainder at `at` went through, derived from the expression and the remainder's position alone, so that
    nothing more is carried with a frame (CAP-318)."""
    terms: list[Any] = []
    term, step = transaction, 0
    while step < len(at):
        if at[step] == "branches":
            term = list(term.branches)[at[step + 1]].branch
            step += 2
        else:
            term = _next(term, str(at[step]))
            step += 3
        terms.append(term)
    return tuple(terms[:-1])


def _chain(term: Any) -> tuple[Any, ...]:
    """A term and those after it through `then`, to the end of its chain: what the rest of a branch executed below went
    through, a partition within it as itself."""
    terms: list[Any] = []
    while term is not None:
        terms.append(term)
        term = _next(term, "then")
    return tuple(terms)


def _on(frames: list[_Frame], origin: _Frame, term: Any = None, changed: bool = False) -> list[_Frame]:
    """`frames`, made of `origin` by `term`, each with `origin`'s path and, where given, `term` after it; each having
    changed something where `origin` had, or `term` changed something making them (`changed`)."""
    trail = origin._trail if term is None else (*origin._trail, term)
    for frame in frames:
        frame._trail, frame._changed = trail, origin._changed or changed
    return frames


def _terminal(frames: list[_Frame], changed: bool = False) -> list[_Frame]:
    """Of `frames`, which a term drops, those whose path changed anything, or that the term changed something
    processing (`changed`), marked terminal: passed through by every later term and layer, down to the layer that
    commits, and given to no caller. The rest are dropped."""
    kept = [frame for frame in frames if frame._changed or changed]
    for frame in kept:
        frame.terminal = True
    return kept


def _is_reference(store: Any, value: Any) -> bool:
    """Whether a value is an object's reference of `store`'s: a `References.OfObject`, or a schema object's,
    `References.OfSchema`, which refines it."""
    return isinstance(value, Proxies._RecordData) and S.is_a(value._schema, store.registered("References.OfObject"))


def _identified(store: Any, journal: Any, uid: str) -> Any:
    """A frame's journal, a `Changes.Transaction`, with its id `uid`."""
    schema = store.registered("Changes.Transaction")
    return Plain.FromPlain(store)(schema, {**Plain.ToPlain(store)(schema, journal), "id": uid})


class Transaction:
    """The transaction open on a layer, an object of its own, which a layer's scope gives (`store.transduce` opens one
    for each stream it gives; the imperative scope, `with store.transaction() as txn:`, deprecated, another): a first
    piece of [the transaction-object proposal](mbse:mbse-schemas/docs/proposals/transaction-object/README.md), holding the transaction, and executing expressions within it
    (`exec`) by its layer's interpreter (`Interpreter`). Its writes commit, or are dropped, with it: where a frame its
    `exec` gave is annotated with an error, or its `exec` raised having written, it is refused, `refusal` (CAP-309),
    and its layer's commit commits nothing. It holds none of the frames its `exec` gave. It lives within its
    transaction, `life`, whose `ended` says it has ended: used after, it is refused."""

    def __init__(self, interpreter: Interpreter, life: Any):
        self._interpreter, self._life = interpreter, life
        self._count = 0  # how many items its `exec` gave, frames and markers: the next one's position
        self._refusal: FrameError | None = None
        self._raised = False  # whether its refusal is an error its `exec` raised having written, not an annotation
        # by the id of each value its `exec` gave that binds a counted object: it, and its frame, which is resumed
        # given back within the transaction, as no value names a counted object (a private optimization, PRI-044)
        self._counted: dict[int, tuple[Any, _Frame]] = {}
        self._kept: list[_Frame] | None = None  # the deprecated `store.transaction(spec)`'s, collecting its frames

    @property
    def refusal(self) -> FrameError | None:
        """What refuses the transaction, None while nothing does: the first error its `exec` raised having written,
        which a caller may have caught, else the first error annotated on a frame its `exec` gave (CAP-309), each as a
        `FrameError`, the error itself its `error`. A layer's commit reads it: where it is set, the layer commits
        nothing, and reports it as the outcome (`store.transduce`)."""
        return self._refusal

    def exec(self, frame: Any, remainder: Any, allow_write: bool) -> Iterator[Any]:
        """Executes the suffix of a transaction's expression over input frames, within this transaction, giving a
        stream, a generator ([CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308), [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)).
        It opens and commits no transaction of its own: what a layer's interpreter uses within a transaction open,
        and what stacking composes. What it takes and gives is visitors ([PRI-004: one visitor protocol per kind](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-004)).

        `frame` is the current execution frame, a `References.OfFrame` value: its journal's symbols the symbols bound
        so far, each by its reference, a schema object's a `References.OfSchema`, built fluently
        (`store.References.OfFrame(lambda f: f.journal(...))`, or the callback itself), read from the wire
        (`Plain.FromPlain`, `JSON.FromJSON`), or given by an `exec` before; or a stream of them, an iterable each item of
        which is taken as it arrives, a `References.OfEnd` value among them passed through as it is. `remainder` is the
        visitor of the term where execution starts, of a
        `Mutations.OfTransaction`: the suffix of the expression whose root is yet to be executed, which `remainder`
        resolves from where a frame halted; the expression itself, from its root, or a callback building one, as
        `store.transduce` takes it; or None, nothing, each frame given back as it is. Where `allow_write` is true, the
        expression is interpreted fully, writing; where false, read-only, over what the store holds: where it holds
        nothing to bind a symbol, or a term would write, the frame halts, and is given as bound so far, carrying its
        `remainder`, which `txn.exec(halted, Transactions.remainder(expression, ...), True)` completes, in the same
        transaction, a counted object it binds among it. A partition keeps its join: a frame that halts within one of
        its branches, the rest of that branch alone is executed below it, by the loopback, this store having no layer
        below, writing within this transaction, and what each branch ends with is joined.

        Each input frame gives the frames made of it, each a `References.OfFrame` value, its journal (CAP-318),
        carrying its `scope`, the input frame's id (its own `scope`, else its position among the input frames, `"0"`,
        `"1"`, ...), then its completion marker, a `References.OfEnd` value of that scope; the stream ends where the
        generator does. Every frame is given, a terminal one among them, dropped where its path changed something: the
        outermost caller leaves it out, and a layer above passes it down; one given is passed through, uninterpreted.
        An error a term meets is annotated on the frame it processed (CAP-309), which refuses the transaction
        (`refusal`); an error of no one frame is raised, its `frames` those made of the input frame it arose
        processing and not given."""
        return self._interpreter.exec(self, frame, remainder, allow_write)

    def _open(self) -> None:
        """Refuses a transaction that has ended."""
        if self._life.ended:
            raise ValueError("a transaction's exec runs within it: this one has ended (store.transaction)")

    def _give(self, store: Any, frame: _Frame) -> Any:
        """A frame its `exec` gives, as its `References.OfFrame` value (`References.of`); one annotated with an error
        refuses the transaction; one that binds a counted object kept, so that given back to it, it is resumed as it
        was."""
        from . import References

        value = References.of(store, frame)
        if frame.errors:
            self._refuse(frame.errors[0])
        if any(isinstance(held, Refused) and held._target is not None for held in dict.values(frame)):
            self._counted[id(value)] = (value, frame)
        if self._kept is not None:
            self._kept.append(frame)
        return value

    def _taken(self, store: Any, given: Any) -> _Frame:
        """An input frame, a `References.OfFrame` value, or a callback building one: one its `exec` gave that binds a
        counted object, as it was; else as its plain form reads (`_frame_of`)."""
        from . import Builders

        value = store.References.OfFrame(given) if Builders._is_function(given) else given
        held = self._counted.get(id(value))
        if held is not None:
            return held[1]
        target = Proxies._durable(value)
        if not (isinstance(target, Proxies._RecordData) and target._schema is store.registered("References.OfFrame")):
            raise TypeError("txn.exec takes frames, each a References.OfFrame value or a callback building one, not "
                            f"{given!r}")
        return _frame_of(store, Plain.ToPlain(store)(target._schema, target))

    def _refuse(self, refusal: FrameError, raised: bool = False) -> None:
        """Notes what refuses the transaction: the first error its `exec` raised having written (`raised`), else the
        first error annotated on a frame it gave."""
        if self._refusal is None or (raised and not self._raised):
            self._refusal, self._raised = refusal, raised


def _marker(store: Any, value: Any) -> bool:
    """Whether an input item is a completion marker, a `References.OfEnd` value of `store`'s: passed through."""
    target = Proxies._durable(value)
    return isinstance(target, Proxies._RecordData) and target._schema is store.registered("References.OfEnd")


class _Run:
    """What executing a transaction over one input frame keeps: whether it writes (`write`), else interprets read-only,
    halting; the frames a term failed to process (`failed`) and those that halted (`halted`), each carrying its
    remainder; the input frame's id (`scope`); and how many branches it sent below (`sent`), each a scope of its own."""

    def __init__(self, transaction: Any, write: bool, scope: str | None, sent: Any = None):
        self.transaction, self.write, self.scope = transaction, write, scope
        self.sent = itertools.count() if sent is None else sent
        self.failed: list[_Frame] = []
        self.halted: list[_Frame] = []

    def arm(self) -> _Run:
        """The run of a branch of a partition: its own halted frames, which the partition joins; the rest shared."""
        run = _Run(self.transaction, self.write, self.scope, self.sent)
        run.failed = self.failed
        return run

    def halt(self, frame: _Frame, at: tuple[str | int, ...]) -> None:
        frame.remainder = _Remainder(self.transaction, at)
        self.halted.append(frame)


# --- What an expression says, read through the store's schemas alone ---


def _next(term: Any, name: str) -> Any:
    """The term a term's adjacency of one entry links (91): a transaction's root, a term's next; None where it holds
    none."""
    entries = list(getattr(term, name))
    if not entries:
        return None
    me = term.as_schema().adjacencies[name].me
    return getattr(entries[0], next(link for link in entries[0].as_schema().links if link != me))


def _kind(store: Any, term: Any) -> str | None:
    """A term's kind, the branch of `Mutations.OfTerm` whose schema is its own, as the union declares its branches:
    `map`, `reduce`, `partition`, `update`, `upsert`, `include` or `exclude`; `branch` for a partition's arm, a
    `Mutations.OfBranch`; None for an object of any other schema ([CAP-327: mutation expressions read with no bespoke
    schema-aware code](mbse:mbse-basis/docs/capabilities/README.md#CAP-327))."""
    schema = term.as_schema()
    if schema is store.registered("Mutations.OfBranch"):
        return "branch"
    return next((name for name, branch in store.registered("Mutations.OfTerm").properties.items()
                 if branch.schema is schema), None)


def _pattern(term: Any, adjacency: str, kind: str) -> Any:
    """The pattern a term's adjacency links, refused where it is an expression (87)."""
    entries = list(getattr(term, adjacency))
    if len(entries) != 1:
        raise ValueError(f"{_a(kind)} takes one pattern in {adjacency!r}, not {len(entries)}")
    pattern = entries[0].pattern
    if pattern.variables:
        raise ValueError(f"{_a(kind)}'s pattern has variables: transactions bind no variables until expressions are "
                         "evaluated")
    if pattern.requires:
        raise ValueError(f"{_a(kind)}'s pattern requires constraints: transactions evaluate no expressions yet")
    return pattern


def _listed(term: Any) -> tuple[list[Any], list[Any]]:
    """What an include or an exclude lists ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md#design)): its property schemas and its adjacencies, each the
    schema object of the schema that declares it, read through the term's visitor."""
    return ([Proxies._durable(entry.property) for entry in term.properties],
            [Proxies._durable(entry.adjacency) for entry in term.adjacencies])


def _declaring(members: Mapping[str, Any], listed: list[Any]) -> list[str]:
    """The names under which an object's or an entry's schema declares, by its members by name, those of `listed`: a
    listed member applies only where the schema declares it, matched by identity, never by name (CAP-324)."""
    return [name for name, member in members.items() if any(member is given for given in listed)]


def _a(kind: str) -> str:
    return f"an {kind}" if kind[0] in "aeiou" else f"a {kind}"


def _union(element: Any) -> Any:
    """The union value an element of a spec's container holds, read through its visitor: a clause, a
    `Mutations.OfObject`; a verb; an entry's part, a `Mutations.OfEntry.Member`."""
    found: list[Any] = []
    element.as_union(found.append)
    return found[0]


def _branch(element: Any) -> tuple[str, Any]:
    """The branch the union value an element holds holds, read through its visitor ([CAP-327: mutation expressions read
    with no bespoke schema-aware code](mbse:mbse-basis/docs/capabilities/README.md#CAP-327)): its name, as the union's schema declares its branches, and its visitor; a branch
    not held reads as empty."""
    union = _union(element)
    return next((name, held) for name, held in ((name, getattr(union, name)) for name in union.as_schema().properties)
                if held.as_schema() is not None)


def _elements(prop: Any) -> list[Any]:
    """The elements of the container a property holds, read through its visitor, in order, without their indices."""
    return [element for _, element in _held_by(prop)]


def _verb(member: Any) -> Any:
    """The union value of a clause's or an entry's member that says what is done to it, its one verb, read through its
    visitor: a property's `Mutations.OfProperty`, a link's `Mutations.OfLink`."""
    return _union(_held_by(member.mutations)[0][1])


def _held_object(prop: Any) -> Any:
    """The value object a property holds, its visitor; None where it holds none, or a parameter reference in its place."""
    found: list[Any] = []
    prop.as_object(lambda o: found.extend([o] if o.as_schema() is not None else []))
    return found[0] if found else None


def _parameter_of(prop: Any) -> Any:
    """The parameter reference a property holds in its value's place, its visitor; None where it holds none (CAP-312)."""
    found: list[Any] = []
    prop.as_value(lambda a: a.as_parameter(lambda p: found.extend([p] if p.as_schema() is not None else [])))
    return found[0] if found else None


def _plain(store: Any, prop: Any) -> Any:
    """The value a property holds as plain data, as `Plain` writes it, read through its visitor by the schema it
    declares: a reference's path, as the layer's `designated` and a `Changes.OfLink` take it."""
    return Plain._value(prop, prop.as_schema().schema, Plain._Values(store))[1]


def _verbs(clause: Any) -> list[tuple[str, list[Any]]]:
    """An adjacency's clause's verbs, in order, each the branch it holds by name with the entries it gives, read through
    their visitors: `insert` and `remove` theirs, `clear` none (`Mutations.OfAdjacency`)."""
    return [(kind, _elements(verb.entries)) for kind, verb in (_branch(given) for given in _elements(clause.mutations))]


def _links_set(spec: dict[str, list[Any]]) -> None:
    """Refuses a spec whose entry, inserted or removed, clears a link, which a spec read from the wire may give: every
    link of an entry but its object's own is set; `spec` its clauses by symbol (`_clauses`). An entry's property cleared
    is left out of the entry inserted."""
    for clauses in spec.values():
        for clause in clauses:
            kind, body = _branch(clause)
            if kind != "as_adjacency":
                continue
            for _, entries in _verbs(body):
                for entry in entries:
                    for part in _elements(entry.mutations):
                        part_kind, part_body = _branch(part)
                        if part_kind != "as_link":
                            continue
                        given = _verb(part_body).set
                        if given.as_schema() is None:
                            raise ValueError("a spec's entry clears a link: every link of an entry but its object's "
                                             "own is set")
                        defined = _held_object(getattr(given, "def"))
                        if defined is not None:
                            _links_set({"": _elements(defined.mutations)})


def _check(store: Any, term: Any, bound: set[str]) -> set[str]:
    """Checks a term and those after it, given the symbols bound before it: that each refers only to symbols a term
    before it binds (85), and binds no variable and evaluates no expression (87). Gives the symbols bound after the
    chain. Whether an upsert places each owned object it may create is validation's, on request (`validate`,
    [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design))."""
    kind = _kind(store, term)
    if kind == "branch":
        if list(term.requires):
            raise ValueError("a branch requires constraints: transactions evaluate no expressions yet")
    elif kind in ("map", "reduce") and list(term.variables):
        raise ValueError(f"{_a(kind)} of variables: transactions bind no variables until expressions are evaluated")
    if kind == "map":
        pattern = _pattern(term, "symbols", kind)
        _symbols(store, pattern)
        _links_set(_clauses(store, pattern))
        bound = bound | set(pattern.symbols)
    elif kind == "upsert":
        pattern = _pattern(term, "exists", kind)
        _symbols(store, pattern)
        _links_set(_clauses(store, pattern))
        bound = bound | set(pattern.symbols)
    elif kind == "update":
        pattern = _pattern(term, "apply", kind)
        _links_set(_clauses(store, pattern))
        _unbound(pattern.symbols, bound, kind)
    elif kind == "reduce":
        entries = list(term.symbols)
        if len(entries) != 1:
            raise ValueError(f"a reduce takes one collector in 'symbols', not {len(entries)}")
        collector = entries[0].collector
        if collector.suffixes is not None or collector.computes is not None or collector.variables:
            raise ValueError("a reduce that collects (`suffixes`, `computes`, `variables`): transactions evaluate no "
                             "expressions yet; a reduce drops symbols")
        _unbound(collector.symbols, bound, kind)
        bound = bound - set(collector.symbols)
    elif kind in ("include", "exclude"):
        properties, adjacencies = _listed(term)
        if not all(isinstance(listed, S.OfProperty.Data) for listed in properties) or \
                not all(isinstance(listed, S.OfAdjacency.Data) for listed in adjacencies):
            raise ValueError(f"{_a(kind)} lists property schemas in 'properties' and adjacencies in 'adjacencies', each "
                             "by reference to the schema that declares it: no relation, nor another schema object")
    elif kind == "partition":
        if store.member(term, "first") and store.member(term, "last"):
            raise ValueError("a partition dispatches to its first matching branch or its last, not both")
        arms = [entry.branch for entry in term.branches]
        otherwise = _next(term, "none")
        joined = [_check(store, arm, bound) for arm in ([*arms, otherwise] if otherwise is not None else arms)]
        if joined:
            bound = set.intersection(*joined)
    after = _next(term, "then")
    return bound if after is None else _check(store, after, bound)



def _unbound(symbols: Iterable[str], bound: set[str], kind: str) -> None:
    for name in symbols:
        if name not in bound:
            raise ValueError(f"symbol {name!r} of {_a(kind)} is bound by no term before it")


def _symbols(store: Any, pattern: Any) -> None:
    """Refuses a symbol a transaction cannot bind: one given both a schema and a reference, or neither; one of a kind
    union, or of no reference object schema."""
    for name, symbol in pattern.symbols.items():
        if _exactly_one(name, symbol, ValueError) is not None:
            continue  # it binds what its reference designates
        schema = symbol.schema
        if not isinstance(schema, S.OfObject.Data) or not schema.ref:
            raise ValueError(f"symbol {name!r} binds no reference object of one schema: transactions bind objects of an "
                             "object schema")


def _owning(store: Any, pattern: Any) -> dict[str, list[tuple[str | None, list[str]]]]:
    """The owning entries a pattern's spec writes for each of its symbols given an owned schema ([CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design)),
    each as the owner it links, the owner's symbol, or None where the entry gives the owner otherwise, by an object
    reference, which places it as a symbol given a reference is placed; and the keys it leaves open, those of the
    relation's keys (`Proxies._key_names`) it gives no value. An owning entry is an `as_adjacency` clause's
    entry inserted, in the symbol's own clauses through an adjacency of its schema marked `owner()`, or in another
    symbol's, linking it through the link such an adjacency fills. A symbol given a reference, a singleton's, a counted
    object's (until [INI-082: eliminate counted objects](mbse:mbse-basis/proposals/PRIORITIES.md#ini-082--eliminate-counted-objects)) and a meta-schema's, placed by its name (object identity 86), are left out: the
    rule leaves them alone. Read through the visitors of the spec's clauses, each the branch its union holds
    ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331))."""
    clauses = _clauses(store, pattern)
    schemas = {name: _recorded_schema(store, name, symbol) for name, symbol in pattern.symbols.items()}
    owning: dict[str, list[tuple[str | None, list[str]]]] = {}
    read: list[tuple[str, Any, dict[str, str | None], set[str]]] | None = None  # the entries, once read
    for name, symbol in pattern.symbols.items():
        schema = symbol.schema
        if schema is None or Proxies._counted_schema(schema) or schema.singleton is not None or _meta(store, schema):
            continue
        owners = Proxies._owner_adjacencies(schema)
        found = owning[name] = []
        if read is None:  # the first symbol's walk reads them, in order; the others walk what it read
            read = []
            walk: Iterable[tuple[str, Any, dict[str, str | None], set[str]]] = \
                _inserted_entries(clauses, schemas, read)
        else:
            walk = read
        for other, adjacency, links, values in walk:
            relation = adjacency.relation
            if other == name and adjacency.owner:  # its own: the entry links its owner
                link = next(link for link in relation.entry.links if link != adjacency.me)
                keys = Proxies._key_names(relation, link, adjacency.me)
                found.append((links.get(link), [key for key in keys if key not in values]))
                continue
            for link, linked in links.items():  # its owner's: the entry links it
                if linked == name and any(a.relation is relation and a.me == link for a in owners):
                    keys = Proxies._key_names(relation, adjacency.me, link)
                    found.append((other, [key for key in keys if key not in values]))
    return owning


def _inserted_entries(clauses: dict[str, list[Any]], schemas: dict[str, Any],
                      read: list[tuple[str, Any, dict[str, str | None], set[str]]]
                      ) -> Iterator[tuple[str, Any, dict[str, str | None], set[str]]]:
    """Each entry a pattern's `as_adjacency` clauses insert, in spec order, as the symbol whose clause inserts it, the
    adjacency of that symbol's schema it is inserted through, and what it gives (`_entry_given`), each appended to
    `read` as it is yielded, so that `_owning` reads the entries once, however many symbols it walks them for."""
    for other, given in clauses.items():
        for clause in given:
            written = clause.as_adjacency  # the branch its union holds; empty where it holds another
            if written.as_schema() is None:
                continue
            adjacency = schemas[other].adjacencies[written.name.get()]
            for _, verb in _held_by(written.mutations):
                inserted = verb.insert
                if inserted.as_schema() is None:
                    continue
                for _, entry in _held_by(inserted.entries):
                    links, values = _entry_given(entry)
                    read.append((other, adjacency, links, values))
                    yield other, adjacency, links, values


def _entry_given(entry: Any) -> tuple[dict[str, str | None], set[str]]:
    """What an entry's clause gives, read through its visitors, each part the branch its union holds: the links it sets,
    each the symbol whose object it links, or None where it links an object otherwise, by an object reference, a
    parameter reference, or one it defines; and the properties it gives a value."""
    links: dict[str, str | None] = {}
    values: set[str] = set()
    for _, part in _held_by(entry.mutations):
        link, value = part.as_link, part.as_property
        if link.as_schema() is not None:
            for _, verb in _held_by(link.mutations):
                links[link.name.get()] = verb.set.reference.symbol.get()
            continue
        values.update(value.name.get() for _, verb in _held_by(value.mutations) if verb.set.as_schema() is not None)
    return links, values


def _ownership(store: Any, pattern: Any, shown: set[str]) -> list[str]:
    """The problems of an upsert's pattern by the rule of [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design), read from the expression alone: each
    symbol given an owned schema that its clause writes without its owning entry, with more than one, or with one that
    leaves a key open; each listed before its owner, which the upsert binds in the order the clause lists them; and
    symbols whose owners own each other, none placed by a singleton or a reference. A symbol `shown` bound by a term
    before it, which the upsert finds and never creates, is not checked, and places what it owns."""
    owning = {name: owners for name, owners in _owning(store, pattern).items() if name not in shown}
    listed = list(pattern.symbols)
    problems: list[str] = []
    for name, owners in owning.items():
        schema = store.name_of(pattern.symbols[name].schema)
        if len(owners) != 1:
            written = "without its owning entry" if not owners else f"with {len(owners)} owning entries"
            problems.append(f"symbol {name!r} of an upsert, a {schema!r}, is written {written}: an upsert finds or "
                            "creates an owned object through its one owning entry, written in the same clause")
            continue
        (owner, open_keys), = owners
        if open_keys:
            keys = ", ".join(repr(key) for key in open_keys)
            problems.append(f"symbol {name!r} of an upsert, a {schema!r}, is written with its owning entry leaving "
                            f"{keys} open: an owning entry gives every key, so that the upsert finds what it created")
        if owner in pattern.symbols and owner not in shown and listed.index(owner) > listed.index(name):
            problems.append(f"symbol {name!r} of an upsert, a {schema!r}, is listed before its owner {owner!r}: an "
                            "upsert binds a clause's symbols in the order it lists them, an owner before what it owns")
    placed = {name: owners[0][0] for name, owners in owning.items() if len(owners) == 1}
    cycles: list[list[str]] = []
    for name in placed:
        chain = [name]
        owner = placed[name]
        while owner in placed:  # an owner placed by a singleton, a reference or an object reference ends it
            if owner in chain:
                cycle = chain[chain.index(owner):]
                if not any(set(cycle) == set(seen) for seen in cycles):
                    cycles.append(cycle)
                    listing = ", ".join(repr(symbol) for symbol in cycle)
                    problems.append(f"symbols {listing} of an upsert own each other: an owned object's chain of owners "
                                    "starts from a singleton, a symbol given a reference or an object reference")
                break
            chain.append(owner)
            owner = placed[owner]
    return problems


def validate(store: Any, transaction: Any, context: Any = None) -> list[str]:
    """The problems of a transaction's expression (a `Mutations.OfTransaction`), on request ([PRI-007: three-valued checking on request](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-007)), read from the
    expression alone, statically, reading no data and running nothing: each upsert clause that breaks the rule of
    [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design) (`_ownership`). It takes a context, a `Contexts.OfContext`, as every validator does
    ([CAP-319: contexts as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-319)), None for an empty one: the symbols its `symbols` names are bound before the expression runs, such
    as by its input frames. Traversing the expression, it keeps a context by its scoping rules
    ([CAP-313: parameter references valid where their parameters are assigned or bound](mbse:mbse-basis/docs/capabilities/CAP-313.md#decided)): a map's and an upsert's symbols are bound in the sub-context
    their term passes on through `then`, a reduce drops its collector's, and a partition passes on those that every
    branch binds; a symbol the context binds when an upsert is reached is found, never created, and not checked."""
    from . import Contexts

    root = _next(transaction, "mutations")
    scope = store.Contexts.OfContext(lambda c: c) if context is None else context
    return [] if root is None else _validated(store, root, scope)[0]


def _validated(store: Any, term: Any, context: Any) -> tuple[list[str], Any]:
    """The problems of a term and those after it (`validate`), given the context it is reached in; and the context
    its chain ends with."""
    from . import Contexts

    problems: list[str] = []
    kind = _kind(store, term)
    if kind in ("map", "upsert"):
        for entry in getattr(term, {"map": "symbols", "upsert": "exists"}[kind]):
            pattern = entry.pattern
            if kind == "upsert":
                problems += _ownership(store, pattern, set(Contexts.entries(store, context, "symbols")))
            own = store.Contexts.OfContext(lambda c, names=list(pattern.symbols): c.symbols(
                {name: lambda s, name=name: s.name(name) for name in names}))
            context = Contexts.within(store, context, own)
    elif kind == "reduce":
        for entry in term.symbols:
            dropped = set(entry.collector.symbols)
            context = _keeping(store, context, set(Contexts.entries(store, context, "symbols")) - dropped)
    elif kind == "partition":
        arms = [entry.branch for entry in term.branches]
        otherwise = _next(term, "none")
        joined = [_validated(store, arm, context) for arm in ([*arms, otherwise] if otherwise is not None else arms)]
        problems += [problem for found, _ in joined for problem in found]
        if joined:
            kept = set.intersection(*(set(Contexts.entries(store, scope, "symbols")) for _, scope in joined))
            context = _keeping(store, joined[0][1], kept)
    after = _next(term, "then")
    if after is None:
        return problems, context
    found, context = _validated(store, after, context)
    return problems + found, context


def _keeping(store: Any, context: Any, names: set[str]) -> Any:
    """A context as `context`, but binding only the symbols `names` names: as a reduce leaves it, dropping symbols, or a
    partition's join, keeping those every branch binds. A copy, as `Contexts.within` makes one."""
    from . import Contexts

    schema = store.registered(Contexts.CONTEXT)
    written = Plain.ToPlain(store)(schema, context)
    written["symbols"] = {name: entry for name, entry in written.get("symbols", {}).items() if name in names}
    return Plain.FromPlain(store)(schema, {name: entries for name, entries in written.items() if entries})


def _meta(store: Any, schema: Any) -> bool:
    """Whether `schema` is a meta-schema: its objects are schema objects (`Schemas.OfObject`, ...), written by their
    builders (object identity 86 in [CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md#decided))."""
    return store._meta_builder(store.name_of(schema)) is not None


def _writes_schemas(store: Any, transaction: Any) -> bool:
    """Whether an expression writes schemas: an upsert or an update of it binds a symbol of a meta-schema. A cache
    layer runs such a transaction, an install, itself, after the layer below has, as a store with no layer below
    does."""
    terms = [] if transaction is None else [_next(transaction, "mutations")]
    while terms:
        term = terms.pop()
        if term is None:
            continue
        kind = _kind(store, term)
        if kind in ("upsert", "update"):
            for entry in getattr(term, {"upsert": "exists", "update": "apply"}[kind]):
                if any(symbol.schema is not None and _meta(store, symbol.schema)
                       for symbol in entry.pattern.symbols.values()):
                    return True
        elif kind == "partition":
            terms += [entry.branch for entry in term.branches] + [_next(term, "none")]
        terms.append(_next(term, "then"))
    return False


def _entries(container: Any) -> list[Any]:
    """The elements of a container, read through its visitor, in order."""
    found: list[Any] = []
    container.as_container(lambda c: c.as_entries(found.extend))
    return found


def _held_by(prop: Any) -> list[Any]:
    """The elements of the container a property holds, read through its visitor, in order."""
    found: list[Any] = []
    prop.as_value(lambda a: found.extend(_entries(a)))
    return found


_Inserted = tuple[list[tuple[str, str | None]], list[Any]]
"""An entry a spec's clause inserts, as `_insertions` reads it: the links it sets, each with the symbol whose object it
links, None where it links one otherwise, in order; and its properties' clauses, each its visitor, in order."""


def _insertions(clauses: dict[str, list[Any]]) -> dict[str, list[tuple[str, list[_Inserted]]]]:
    """A spec's adjacency clauses, by symbol (`clauses`, as `_clauses` gives them): each as the adjacency's name and the
    entries it inserts, read through their visitors once, so that `Interpreter._located` reads none again for each
    symbol it places (object identity 60 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided))."""
    found: dict[str, list[tuple[str, list[_Inserted]]]] = {}
    for other, given in clauses.items():
        found[other] = []
        for clause in given:
            kind, body = _branch(clause)
            if kind != "as_adjacency":
                continue
            entries: list[_Inserted] = []
            for entry in (entry for verb, held in _verbs(body) if verb == "insert" for entry in held):
                parts = [_branch(part) for part in _elements(entry.mutations)]
                entries.append(([(part.name.get(), _verb(part).set.reference.symbol.get())
                                 for part_kind, part in parts if part_kind == "as_link"],
                                [part for part_kind, part in parts if part_kind == "as_property"]))
            found[other].append((body.name.get(), entries))
    return found


def _clauses(store: Any, pattern: Any) -> dict[str, list[Any]]:
    """A pattern's spec, by symbol: the clauses of the object each binds, each a `Mutations.OfObject` union's visitor,
    its items in order, read through the visitors of its spec, a container of `Mutations.OfPattern`s ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331))."""
    from . import Builders

    reader = Builders._builder_for(pattern)(pattern, False, store)
    clauses: dict[str, list[Any]] = {}
    for _, item in _held_by(reader.spec):
        for name, given in _entries(item):
            clauses.setdefault(name, []).extend(written for _, written in _entries(given))
    return clauses


def _identifies(store: Any, schema: Any, clause: Any) -> bool:
    """Whether a spec's clause gives its object's identity, by which an upsert finds it: a schema object's name (86),
    an owned object's owning entry (60)."""
    kind, body = _branch(clause)
    if kind == "as_property":
        return body.name.get() == "name" and _meta(store, schema)
    return schema.adjacencies[body.name.get()].owner and any(verb == "insert" for verb, _ in _verbs(body))


def _removal(store: Any, relation: Any, entry: Any) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """An entry a spec removes, as a `Changes.OfEntry.Remove` names it: its links, each a `Changes.OfLink` as plain data,
    by the symbol or the path the spec gives, and the properties it gives values, as plain data; None where it defines
    an object where it links it, or stands a parameter in one's place, which a removal cannot name. Read through the
    entry's visitors."""
    links: dict[str, Any] = {}
    values: dict[str, Any] = {}
    for part in _elements(entry.mutations):
        kind, body = _branch(part)
        name = body.name.get()
        if kind == "as_property":
            present, plain = _given(store, body, relation.entry.properties)
            values.update({name: plain} if present else {})
            continue
        given = _held_object(_verb(body).set.reference)
        if given is None:
            return None
        symbol = given.symbol.get()
        links[name] = {"symbol": symbol} if symbol is not None else {"reference": {"path": _plain(store, given.path)}}
    return links, values


def _symbol_refs(entry: Any) -> list[str]:
    """The symbols whose objects an entry links, read through its visitors, its own and those of the objects it
    defines."""
    found = []
    for part in _elements(entry.mutations):
        kind, body = _branch(part)
        if kind == "as_link":
            held = _verb(body).set
            symbol = held.reference.symbol.get()
            defined = _held_object(getattr(held, "def"))
            if symbol is not None:
                found.append(symbol)
            elif defined is not None:
                for clause in _elements(defined.mutations):
                    clause_kind, clause_body = _branch(clause)
                    if clause_kind == "as_adjacency":
                        for _, nested in _verbs(clause_body):
                            for given in nested:
                                found += _symbol_refs(given)
    return found


def _payload(store: Any, member: Any, properties: Mapping[str, Any]) -> Any:
    """The value a spec's property clause, or an entry's, gives, read through its visitor, as schema data: the value its
    verb's `set` holds as a value of the property's schema, `properties` its holder's (a scalar, or a value carrying its
    schema, a parameter reference standing in its place among them); None where it clears the property."""
    held = _verb(member).set
    if held.as_schema() is None:
        return None
    return Plain._held_by(store, held.value, properties[member.name.get()].schema)


def _given(store: Any, member: Any, properties: Mapping[str, Any]) -> tuple[bool, Any]:
    """What a spec's property clause, or an entry's, gives, as `(present, plain)`, read through its visitor: the value
    its verb's `set` gives, as `Plain` writes a value of the property's schema, `properties` its holder's; absent where
    it clears the property. A layer's `value` gives a property's value the same way, so that the two compare."""
    held = _verb(member).set
    if held.as_schema() is None:
        return False, None
    return True, Plain._value(held.value, properties[member.name.get()].schema, Plain._Values(store))[1]


# --- The interpreter: what every layer interprets alike ---


def single(relation: Any, me: str) -> bool:
    """Whether an object holds one entry of `relation` at most from its link `me`: a `unique` clause makes `me` determine
    every other link and property. What a layer's `Interpreter.insert` checks before it inserts an entry through an
    adjacency of link `me`, to replace the one held, but where a removal from the relation removed nothing (CAP-293)."""
    return Proxies._single(relation, me)


class Interpreter(abc.ABC):
    """A layer's transaction interpreter, the base class of each kind of layer's: what every layer interprets alike
    ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#stacking-by-mutation-transactions)), so
    that each refuses what every layer refuses. It drives the walk of a transaction's terms (map, upsert, update,
    reduce, partition, include, exclude, then), binding symbols; the frames, each annotated with what failed as a term
    processed it ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)); unique clauses, which a layer checks at its commit
    (`check_uniques`); and the stream `txn.exec` gives, each frame carrying its scope and, where it halted, its
    remainder, each input frame's frames ending with its completion marker, the first carrying its journal.

    Each kind of layer's class, coupled with the layer, gives what only that layer knows, as the hooks below: its
    reads of its own storage, which the interpreter drives as the walk needs them, not through the Store interface;
    its writes; and its transaction's uid. `store` is the store whose schemas the expressions are read by. Every write
    is made in the layer's transaction open, its one proposals: a frame's writes are visible to the frames interpreted
    after it, and an error annotated on any frame aborts the transaction, whole (CAP-124).
    An object the layer holds is, to the interpreter, what its hooks give for it, compared by identity
    ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#design)): a store in memory's are its proxies'
    durable objects (`InMemory`)."""

    def __init__(self, store: Any):
        self.store = store
        self._reading = 0  # how deep in interpreting a term read-only: a write halts the frame (`_written`)
        self._writes = 0  # how many writes it made: whether a term changed anything processing a frame

    # --- What a layer gives: reads of its own storage ---

    @abc.abstractmethod
    def candidates(self, schema: Any) -> list[Any]:
        """The objects a symbol of `schema` ranges over, among those the layer holds: a singleton schema's, its
        singleton; a meta-schema's, the named schema objects of its kind, the framework's left out; data's, every
        object of it."""

    @abc.abstractmethod
    def named(self, schema: Any, name: str | None) -> list[Any]:
        """The schema object of the meta-schema `schema` named `name`, the layer's own included, a module by its path,
        the root module where `name` is None; none where it holds none (86)."""

    @abc.abstractmethod
    def designated(self, path: Any) -> Any:
        """The object an object reference designates among what the layer holds, given the reference's path as plain
        data (`References.OfObject`'s `path`); None where it holds none (references 8 in
        [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))."""

    @abc.abstractmethod
    def schema_of(self, target: Any) -> Any:
        """The schema of an object the layer holds."""

    @abc.abstractmethod
    def key(self, target: Any) -> Any:
        """What tells an object the layer holds apart from every other, hashable: frames that bind the same objects
        are one, where a reduce drops symbols, and a counted object an upsert made is found again by it (63)."""

    @abc.abstractmethod
    def value(self, holder: Any, schema: Any, name: str) -> tuple[bool, Any]:
        """A property's value, `(present, plain)`, as a spec gives it: the property `name` of `holder`, an object of
        `schema` or an entry of the relation whose entry schema is `schema`, its value as `Plain` writes it. Of a
        pattern (`Schemas.OfPattern`), `name` "spec" gives its spec, read through its visitors ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331))."""

    @abc.abstractmethod
    def entries(self, target: Any, schema: Any, name: str) -> list[Any]:
        """The entries of an object's adjacency `name`, `schema` the object's, in the order they were added: those of
        its relation that link it through the adjacency's link."""

    @abc.abstractmethod
    def link(self, entry: Any, name: str) -> Any:
        """The object an entry links through its link `name`, a parameter reference in its place (CAP-312); None where
        the link is not set."""

    @abc.abstractmethod
    def linking(self, target: Any, relation: Any) -> list[Any]:
        """Every entry of `relation` that links `target`, through any of its links: those a unique clause is checked
        against."""

    @abc.abstractmethod
    def part(self, entry: Any, name: str) -> Any:
        """An entry's property `name`, as its relation's unique clauses compare it, hashable; None where it is not
        set ([CAP-111: equality and ordering defined by the schema](mbse:mbse-basis/docs/capabilities/CAP-111.md))."""

    @abc.abstractmethod
    def shown(self, entry: Any, names: list[str]) -> str:
        """An entry's links and properties `names`, as a message shows them."""

    @abc.abstractmethod
    def given(self, target: Any) -> Any:
        """What a frame given back binds for an object ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#decided)): its
        reference, a `References.OfObject`, a value that outlives the transaction (a schema object as itself), or a
        `Refused` where it has none. Its journal's state is read through the hooks that read (`value`, `entries`,
        `link`, `schema_of`), and written in the journal language (`Changes.state`)."""

    # --- What a layer gives: its writes, which the interpreter makes only writing (`_written`) ---

    @abc.abstractmethod
    def assign(self, target: Any, schema: Any, name: str, value: Any) -> None:
        """Writes a property of an object of `schema`, as a spec gives it: set to `value`, a scalar or a value carrying
        its schema (a parameter reference standing in its place among them), or cleared where it is None; of a pattern,
        `name` "spec", its spec, in place of what it held."""

    @abc.abstractmethod
    def insert(self, target: Any, schema: Any, name: str, links: dict[str, Any], values: dict[str, Any]) -> None:
        """Adds an entry to an object's adjacency `name`: linking it and `links`, each an object by its link, its
        properties `values` by name, each a scalar or a value carrying its schema; replacing the one it holds where its
        relation lets it hold one at most, but where a removal from the relation removed nothing (CAP-293)."""

    @abc.abstractmethod
    def remove(self, target: Any, schema: Any, name: str, positions: list[int]) -> None:
        """Removes the entries of an object's adjacency `name` at `positions`, as `entries` gives them, deleting what
        an owning entry owned (object identity 48 in [CAP-121: owned objects deleted in cascade](mbse:mbse-basis/docs/capabilities/CAP-121.md#decided)); none, a removal that removed nothing,
        is noted (CAP-293)."""

    @abc.abstractmethod
    def create(self, schema: Any, values: dict[str, Any], within: tuple[Any, str] | None = None) -> Any:
        """A new object of `schema`, its properties `values` set by name, each a scalar or a value carrying its schema;
        `within`, where it is defined where an adjacency links it, the schema of the object that holds the adjacency and
        its name."""

    @abc.abstractmethod
    def upserted(self, index: tuple[Any, ...], made: Any = None) -> Any:
        """The counted object an upsert made for `index`, as long as the layer holds it, None where none (63); given
        `made`, remembers it."""

    # --- What a layer gives: its transaction ---

    @abc.abstractmethod
    def transaction(self) -> contextlib.AbstractContextManager[Transaction]:
        """The layer's transaction, a context manager giving the transaction open (`Transaction`), whose `exec` this
        interpreter runs: what `store.transduce` opens for each stream, and the deprecated `store.transaction` too, so
        that a layer gives its transaction here, not by the store's methods. At its end it commits; it commits nothing
        where the transaction is refused (`Transaction.refusal`, CAP-309) or a write within it failed having written,
        raising that error, nor where its scope raises; it checks the unique clauses of what it inserted
        (`check_uniques`) at its commit. A store in memory's is `InMemory`'s."""

    @abc.abstractmethod
    def uid(self) -> str:
        """The uid of the transaction open, as its record and its journal give it: an upsert that gives no key is keyed
        by it (102 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided))."""

    # --- What a layer gives: what it does where it holds no such object ---

    cache = False
    """Whether the layer is a cache layer, a store over another, which interprets read-only over what it can know it
    holds all of, halting a frame elsewhere for the layer below (a cache layer's completeness rule)."""

    life: Any = None
    """The life of the layer's transaction open, which a layer may give a frame's `Refused` (`given`); a store in
    memory's gives its store's own."""

    def knows(self, target: Any) -> bool:
        """Whether the layer holds all of an object, so that its interpreter may read it: a layer with no layer below
        holds all it holds."""
        return True

    # --- The stream ---

    def exec(self, txn: Transaction, frame: Any, remainder: Any, allow_write: bool) -> Iterator[Any]:
        """`txn.exec`: the stream of the frames `remainder`, the visitor of a term, a whole transaction's expression, a
        callback building one (`Builders.Store.expressed`) or None, makes of `frame`, a `References.OfFrame` value or a
        stream of them, within `txn`."""
        return self._exec(txn, frame, _remainder(self.store, _expression(self.store, remainder)), allow_write)

    def _exec(self, txn: Transaction, given: Any, remainder: _Remainder, write: bool) -> Iterator[Any]:
        """`txn.exec`'s stream ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)), within the transaction `txn` holds: each input frame, as it
        arrives, taken as the interpreter binds (`Transaction._taken`), extended through `remainder`, its frames given as
        they are made of it, each a `References.OfFrame` value (`Transaction._give`), then a `References.OfEnd` value of
        its scope, its id, which marks the end and carries nothing else; a `References.OfEnd` value in the input,
        passed through as it is. Each given back is its journal (CAP-318,
        `_given_back`), whose id is the transaction's uid and the frame's position in the stream, carries its input
        frame's id, `scope`, and, where it halted read-only, its `remainder`. A terminal frame is given too; an input
        frame that is terminal is passed through, uninterpreted. What a frame changed is in the layer's transaction,
        which commits it. An error a term meets processing a frame is annotated on it (CAP-309), refusing the
        transaction. An error of no one frame is raised, its `frames` those made of the input frame it arose
        processing, not given; where that input frame's interpretation had written, what it wrote stays until the
        transaction aborts, and the transaction is refused (`Transaction.refusal`), committing nothing."""
        from . import Builders

        store = self.store
        one = Builders._is_function(given) or isinstance(Proxies._deref(given), Proxies._RecordData)
        inputs = [given] if one else given  # a frame, or a stream of them, consumed as it arrives
        made: list[_Frame] = []
        writes = self._writes
        index = 0  # the input frames' positions
        try:
            for value in inputs:
                writes = self._writes
                txn._open()
                if _marker(store, value):  # an end in the input: passed through
                    txn._count += 1
                    yield value
                    continue
                frame = txn._taken(store, value)
                scope = str(index) if frame.scope is None else frame.scope
                index += 1
                if frame.terminal:  # a routing mark, passed through
                    ahead = [_Frame(dict.items(frame), frame.errors, frame.remainder, scope, frame.journal, True)]
                else:
                    ahead = self._extended(remainder, frame, write, scope, made)
                made = []
                for item in ahead:
                    if item.journal is not None:
                        item.journal = _identified(store, item.journal, f"{self.uid()}#{txn._count}")
                    txn._count += 1
                    yield txn._give(store, item)
                txn._count += 1
                yield store.References.OfEnd(lambda e, s=scope: e.scope(s))
        except Exception as error:
            error.frames = made  # type: ignore[attr-defined]
            if self._writes != writes:  # a frame's partial writes: the transaction commits nothing
                txn._refuse(FrameError("$", type(error).__name__, str(error), error), True)
            raise

    def _extended(self, remainder: _Remainder, frame: Mapping[str, Any], write: bool, scope: str,
                  made: list[_Frame]) -> list[_Frame]:
        """The frames given back of one input frame, extended through `remainder`; `made` gathers them as made, for an
        error raised after."""
        made += self._one(remainder, frame, write, scope)
        return self._given_back(made, scope)

    def _execute(self, transaction: Any) -> list[_Frame]:
        """Executes a transaction's expression over the layer, sequentially (object identity 85 to 89 in [FEA-030: clean mutation-based transactional API](mbse:mbse-basis/docs/features/FEA-030.md)): its
        stream starts as one frame, empty, which its root term transforms and passes on through `then`, within the
        transaction open. Gives the frames its chain ends with, as bound. Where a frame is annotated with an error, it
        raises the first error annotated (`_raised`), what it wrote staying until the transaction aborts."""
        return _raised(self._frames(transaction))

    def _frames(self, transaction: Any) -> list[_Frame]:
        """The frames a transaction's expression gives, raising nothing for an error a term meets processing a frame:
        that frame is annotated with it, as bound as it was, and the others go on ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)). Gives the frames
        its chain ends with, then those annotated, in the order their errors arose; what it wrote is the transaction
        open's, which an annotated frame's error aborts, whole (CAP-124). An error in the expression itself, found
        before it runs, is raised, its `frames` none; one raised at the commit, which no frame made, is raised as it
        is, its `frames` all the frames, none annotated. What `txn.exec` gives, as a stream, is `_exec`'s."""
        root = _next(transaction, "mutations")
        made: list[_Frame] = []
        try:
            if root is not None:
                _check(self.store, root, set())
            run = _Run(transaction, True, None)
            made = [_Frame()] if root is None else self._run(root, [_Frame()], ("mutations", 0, _kind(self.store, root)),
                                                            run)
            made = [frame for frame in made if not frame.terminal] + run.failed
        except Exception as error:
            error.frames = made  # type: ignore[attr-defined]
            raise
        return made

    def _given_back(self, frames: list[_Frame], scope: str | None = None) -> list[_Frame]:
        """The frames a transaction gives back, made within it, each its journal (CAP-318, `_Frame`): its symbols, each
        bound object by its reference (CAP-315, `given`), a counted one left out and refused; and the state its path's
        clauses reference (`_referenced`), read through the layer's hooks and written in the journal language
        (`Changes.state`). Its bindings are read from its journal; each carries `scope`, and its remainder where it
        halted."""
        from . import Changes

        given = []
        for frame in frames:
            references = {symbol: self.given(target) for symbol, target in dict.items(frame)}
            properties, entries, removed = self._referenced(frame, references)
            journal = Changes.state(self, {symbol: (dict.__getitem__(frame, symbol), reference)
                                           for symbol, reference in references.items()}, properties, entries, removed)
            bound = Changes._bindings(journal)
            given.append(_Frame({symbol: bound.get(symbol, reference) for symbol, reference in references.items()},
                               frame.errors, frame.remainder, scope, journal, frame.terminal))
        return given

    def _referenced(self, frame: _Frame, references: dict[str, Any]) -> tuple[
            list[tuple[str, str]], list[tuple[str, str, Any, tuple[str, ...]]],
            list[tuple[str, str, dict[str, Any], dict[str, Any]]]]:
        """The state a frame's path's clauses reference or change (CAP-318): of each term that made it, and each
        ancestor of that term (`_trail`), each a map, an upsert or an update, the properties each clause names of an
        object a symbol binds that has a reference, `(symbol, name)`; the relation entries it names on an adjacency of
        one that are held, `(symbol, adjacency, entry, names)`, `names` the entry's properties it carries, all of them;
        and those it removes, or a map finds absent, that are not, `(symbol, adjacency, links, properties)`, its links
        each a `Changes.OfLink` as plain data, by the symbol or the path the clause gives, all of an adjacency it clears
        none and no properties. An entry's that links a symbol the frame does not bind, or one refused, is left out, and
        a removal's that defines an object where it links it or stands a parameter in one's place. The schema is not
        consulted for more.

        An include on the path adds, of each such object, each property it lists that the object's schema declares, and
        each entry held of each adjacency it lists that the schema declares, carrying those of its relation's
        properties the include lists; an exclude takes out each property it lists, from objects and from the entries
        held alike, and each entry, held or removed, of each adjacency it lists. The terms apply in the path's order, so
        that the later decides ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md#design))."""
        properties: dict[tuple[str, str], None] = {}
        entries: list[tuple[str, str, Any, tuple[str, ...]]] = []
        removed: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = []
        data = {symbol for symbol, reference in references.items()
                if _is_reference(self.store, reference) and reference is not dict.__getitem__(frame, symbol)}
        for term in frame._trail:
            kind = _kind(self.store, term)
            if kind in ("include", "exclude"):
                self._listing(kind, _listed(term), frame, data, properties, entries, removed)
                continue
            if kind not in ("map", "upsert", "update"):
                continue
            pattern = _pattern(term, {"map": "symbols", "upsert": "exists", "update": "apply"}[kind], kind)
            for symbol, clauses in _clauses(self.store, pattern).items():
                if symbol not in data:
                    continue
                target = dict.__getitem__(frame, symbol)
                schema = self.schema_of(target)
                written = [(kind_, body, body.name.get()) for kind_, body in map(_branch, clauses)]
                properties.update(dict.fromkeys((symbol, name) for kind_, _, name in written if kind_ == "as_property"))
                for body, name in ((body, name) for kind_, body, name in written if kind_ == "as_adjacency"):
                    relation = schema.adjacencies[name].relation
                    held = self.entries(target, schema, name)
                    for verb, specs in _verbs(body):
                        if verb == "clear" and not held:  # every entry of the adjacency removed
                            removed.append((symbol, name, {}, {}))
                        for spec in specs:
                            if any(given not in data for given in _symbol_refs(spec)):
                                continue
                            found = [(symbol, name, entry, tuple(relation.entry.properties)) for entry in held
                                     if self._matches(relation, entry, spec, frame)]
                            entries += found
                            removal = None if found or verb != "remove" else _removal(self.store, relation, spec)
                            if removal is not None:
                                removed.append((symbol, name, *removal))
        return list(properties), entries, removed

    def _listing(self, kind: str, listed: tuple[list[Any], list[Any]], frame: _Frame, data: set[str],
                 properties: dict[tuple[str, str], None], entries: list[tuple[str, str, Any, tuple[str, ...]]],
                 removed: list[tuple[str, str, dict[str, Any], dict[str, Any]]]) -> None:
        """What an include adds to the state a frame's path references, or an exclude takes out of it, of each object a
        symbol binds that has a reference, in place (`_referenced`, CAP-324): never a relation entry a symbol binds, and
        never the objects an entry links, which are not bound."""
        listed_properties, listed_adjacencies = listed
        schemas = {symbol: self.schema_of(dict.__getitem__(frame, symbol))
                   for symbol in dict.keys(frame) if symbol in data}
        if kind == "include":
            for symbol, schema in schemas.items():
                names = _declaring(schema.properties, listed_properties)
                properties.update(dict.fromkeys((symbol, name) for name in names))
                for adjacency in _declaring(schema.adjacencies, listed_adjacencies):
                    relation = schema.adjacencies[adjacency].relation
                    carried = tuple(_declaring(relation.entry.properties, listed_properties))
                    entries += [(symbol, adjacency, entry, carried)
                                for entry in self.entries(dict.__getitem__(frame, symbol), schema, adjacency)]
            return
        for symbol, schema in schemas.items():
            for name in _declaring(schema.properties, listed_properties):
                properties.pop((symbol, name), None)
        excluded = {symbol: _declaring(schema.adjacencies, listed_adjacencies) for symbol, schema in schemas.items()}
        removed[:] = [item for item in removed if item[1] not in excluded[item[0]]]
        entries[:] = [(symbol, adjacency, entry, tuple(name for name in carried if name not in _declaring(
            schemas[symbol].adjacencies[adjacency].relation.entry.properties, listed_properties)))
            for symbol, adjacency, entry, carried in entries if adjacency not in excluded[symbol]]

    # --- The walk of the terms ---

    def _one(self, remainder: _Remainder, given: Mapping[str, Any], write: bool, scope: str) -> list[_Frame]:
        """The frames one input frame gives, within the transaction open: those the remainder's chain ends with, then
        those that halted read-only, then those annotated with an error. A frame given annotated is given back as it
        is, executed no further; one whose reference designates nothing is annotated so, but where a cache layer
        interprets read-only, where it holds the reference, unresolved, and halts. An error in the expression, as the
        frame's symbols leave it, is raised."""
        frame = self._taken(given, remainder, not write and self.cache)
        if frame.errors or not remainder.at:  # annotated, given back as it is; or nothing to execute
            return [frame]
        term = _term_at(remainder.transaction, remainder.at)
        _check(self.store, term, set(frame))
        run = _Run(remainder.transaction, write, scope)
        made = self._run(term, [frame], remainder.at, run)
        return made + run.halted + run.failed

    def _taken(self, given: Mapping[str, Any], remainder: _Remainder, keep: bool = False) -> _Frame:
        """An input frame, as the interpreter binds: each symbol's object by what its reference designates, a schema
        object or a layer's object as itself; annotated where one designates nothing, or is refused (CAP-309); `keep`,
        a reference that designates nothing the layer holds kept as it is, unresolved (`_unresolved`). Its path, the
        terms before the remainder's, is derived from the expression and the remainder's position (`_ancestors`)."""
        frame = _Frame(errors=getattr(given, "errors", ()))
        frame._trail = _ancestors(remainder.transaction, remainder.at)
        for name, value in given.items():  # a frame's as it holds them, a counted object resumed among them
            bound = self._bound(value)
            if bound is not _ABSENT:
                frame[name] = bound
            elif keep:
                frame[name] = Proxies._durable(value)
            else:
                error = LookupError(f"symbol {name!r} of the frame: no object of the store has its reference's path")
                frame.errors.append(FrameError(remainder.subterm, type(error).__name__, str(error), error))
        return frame

    def _bound(self, value: Any) -> Any:
        """What a symbol of an input frame binds: the object its reference designates, `_ABSENT` where it designates
        nothing the layer holds; a counted object, which a frame given back within the transaction binds
        (`Transaction._counted`), itself; else what it holds."""
        if isinstance(value, Refused):
            return value._target
        target = Proxies._deref(value)
        if _is_reference(self.store, target):
            found = self.designated(Plain.ToPlain(self.store)(target._schema, target)["path"])
            return _ABSENT if found is None else Proxies._durable(found)
        return Proxies._durable(value)

    def _unresolved(self, frame: Mapping[str, Any]) -> bool:
        """Whether a frame holds a reference that designates nothing the layer holds, which a cache layer's
        interpretation read-only kept (`_taken`): it halts at the next term, for the layer below to resolve."""
        return any(_is_reference(self.store, value) for value in dict.values(frame))

    @contextlib.contextmanager
    def _read_only(self) -> Iterator[None]:
        """A read-only interpretation of a term over a frame (`txn.exec`, `allow_write` false): a write it would make
        halts the frame (`_written`)."""
        self._reading += 1
        try:
            yield
        finally:
            self._reading -= 1

    def _written(self) -> None:
        """Before each write the interpreter makes: within a read-only interpretation, the frame halts (`_Halt`),
        writing nothing."""
        if self._reading:
            raise _Halt()
        self._writes += 1

    def _run(self, term: Any, frames: list[_Frame], at: tuple[str | int, ...], run: _Run) -> list[_Frame]:
        """The frames a term, `at` its path in the expression's wire form, and those after it, make of `frames`: those
        its chain ends with. A frame a term fails to process is annotated with the error, as bound as it was, and added
        to `run.failed`, the others going on ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)). Each frame a term makes has that term on its
        path (`_Frame._trail`), after the terms of the frame it was made of: what its journal's state is read for.

        Read-only (`run.write` false), a term is interpreted over each frame, and where it would write, before it writes
        anything, or a map finds nothing the layer holds to bind a symbol, the frame halts, added to `run.halted` with its
        remainder: as it was given to the term, or, where a map bound some of its symbols, binding those. A partition
        keeps its join: a frame halted within a branch is sent below with the rest of the branch alone, and what comes
        back is joined (`_below`)."""
        store = self.store
        kind = _kind(store, term)
        if kind in ("map", "upsert", "update"):
            pattern = _pattern(term, {"map": "symbols", "upsert": "exists", "update": "apply"}[kind], kind)
            key = (store.member(term, "key") or self.uid()) if kind == "upsert" else None
            made: list[_Frame] = []
            for frame in frames:
                if frame.terminal:  # a routing mark: passed through, not interpreted
                    made.append(frame)
                    continue
                try:
                    if run.write:
                        before = self._writes
                        found = _on(self._term(kind, pattern, frame, key, None), frame, term, self._writes > before)
                        made += found or _terminal([frame], self._writes > before)
                        continue
                    if self.cache and (kind != "map" or self._unresolved(frame)):
                        run.halt(frame, at)  # a cache layer's: what writes, or what it cannot resolve, the layer below
                        continue
                    halted: list[dict[str, Any]] = []
                    try:
                        with self._read_only():  # it halts before its first write: nothing to drop
                            made += _on(self._term(kind, pattern, frame, key, halted), frame, term)
                    except _Halt:  # it would write: the frame halts at the term, as it was given to it
                        run.halt(frame, at)
                        continue
                    for partial in halted:  # a symbol nothing the layer holds binds: the frame halts within the term
                        run.halt(_on([_Frame(partial)], frame)[0], at)
                except Exception as error:
                    frame.errors.append(FrameError(Errors.path(*at), type(error).__name__, str(error), error))
                    run.failed.append(frame)
            frames = made
        elif kind == "reduce":
            dropped = set(next(iter(term.symbols)).collector.symbols)
            unique: dict[tuple[Any, ...], _Frame] = {}
            passing = [frame for frame in frames if frame.terminal]
            frames = [frame for frame in frames if not frame.terminal]
            if not run.write and self.cache:
                for frame in [frame for frame in frames if self._unresolved(frame)]:
                    run.halt(frame, at)  # a cache layer's: it cannot tell what it does not hold apart
                frames = [frame for frame in frames if frame.remainder is None]
            for frame in frames:
                (kept,) = _on([_Frame({name: target for name, target in frame.items() if name not in dropped})], frame, term)
                identity = tuple((name, self.key(target)) for name, target in kept.items())
                if identity in unique:  # dropped, the same as one kept: terminal, where its path changed anything
                    passing += _terminal([frame])
                    continue
                unique[identity] = kept
            frames = [*unique.values(), *passing]
        elif kind in ("include", "exclude"):  # reading only: each frame passes on, the term on its path (CAP-324)
            listed = _listed(term)
            made = []
            for frame in frames:
                if frame.terminal:  # a routing mark: passed through, not interpreted
                    made.append(frame)
                elif kind == "include" and not run.write and self.cache and self._unknown(frame, *listed):
                    run.halt(frame, at)  # a cache layer's: what it does not know of an object, the layer below
                else:
                    made += _on([_Frame(frame)], frame, term)
            frames = made
        elif kind == "partition":
            arms = [((*at, "branches", index), entry.branch) for index, entry in enumerate(term.branches)]
            first = store.member(term, "first")
            if arms and (first or store.member(term, "last")):  # every branch matches, none requiring constraints (87)
                arms = [arms[0] if first else arms[-1]]
            otherwise = _next(term, "none")
            if not arms and otherwise is not None:
                arms = [((*at, "none", 0, _kind(store, otherwise)), otherwise)]
            joined = [frame for frame in frames if frame.terminal]
            frames = [frame for frame in frames if not frame.terminal]
            if not arms:  # no branch: its frames end, a frame whose path changed anything terminal
                joined += _terminal(frames)
            for arm_at, arm in arms:
                branch = run.arm()
                joined += self._run(arm, [_on([_Frame(frame)], frame, term)[0] for frame in frames], arm_at, branch)
                for partial in branch.halted:  # the layer that split keeps the join
                    joined += self._below(run, partial)
            frames = joined
        after = _next(term, "then")
        return frames if after is None else self._run(after, frames, (*at, "then", 0, _kind(store, after)), run)

    def _unknown(self, frame: _Frame, properties: list[Any], adjacencies: list[Any]) -> bool:
        """Whether a cache layer, interpreting an include read-only over a frame, does not know what it lists of an
        object the frame binds: the frame holds a reference it cannot resolve, or binds an object whose schema declares
        a listed property or adjacency and that it does not hold all of (`knows`), so that the frame halts at the term
        for the layer below (CAP-324)."""
        if self._unresolved(frame):
            return True
        for target in dict.values(frame):
            if not self.knows(target):
                schema = self.schema_of(target)
                if _declaring(schema.properties, properties) or _declaring(schema.adjacencies, adjacencies):
                    return True
        return False

    def _term(self, kind: str, pattern: Any, frame: _Frame, key: str | None,
              halted: list[dict[str, Any]] | None) -> list[_Frame]:
        """The frames a map, an upsert or an update makes of one frame; `halted`, where it interprets read-only,
        gathers the frames a map halts within it."""
        if kind == "update":
            self._write_spec(pattern, frame)
            return [frame]
        return [_Frame(found) for found in self._bind(pattern, frame, kind == "upsert", key, halted)]

    def _below(self, run: _Run, partial: _Frame) -> list[_Frame]:
        """The frames a branch ends with where a frame halted within it, the rest of the branch alone executed below,
        collected until the completion marker of the scope it was sent with, a branch's own: here by the loopback, the
        layer having no layer below ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). Those annotated with an error go on to
        `run.failed`, as they came."""
        partial.scope = f"{run.scope}/{next(run.sent)}"
        joined: list[_Frame] = []
        stream = self._loopback(run, partial)
        item = next(stream)
        while isinstance(item, _Frame):  # until the completion marker, `{"end": scope}`
            (run.failed if item.errors else joined).append(item)
            item = next(stream)
        return joined

    def _loopback(self, run: _Run, frame: _Frame) -> Iterator[Any]:
        """What a layer with no layer below gives back for a frame sent below with its remainder: the frame executed
        again by the same layer, writing, within the transaction open; its frames, each carrying the frame's scope, then
        the completion marker, `{"end": scope}`."""
        for made in self._one(frame.remainder, frame, True, frame.scope):
            made.scope = frame.scope
            yield made
        yield {"end": frame.scope}

    def _bind(self, pattern: Any, frame: dict[str, Any], upsert: bool, key: str | None = None,
              halted: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """The frames binding a pattern's symbols that `frame` does not, each to every object of its schema whose
        members its spec gives hold: a singleton's to the singleton (77). A symbol given a reference binds what it
        designates, and no frame where the layer holds none (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)). An upsert creates, where none is
        found, the object of a symbol, and writes its spec where it does not hold; a counted object it created before
        from the same frame, for the same symbol and key, it finds again (63), and finds none otherwise (102).
        Read-only, a map gives to `halted`, rather than dropping, each frame as bound so far where nothing the layer
        holds binds a symbol; a cache layer's, each whose spec does not hold, or reads what it does not hold all of,
        so that the layer below decides."""
        store = self.store
        clauses = _clauses(store, pattern)
        inserted: dict[str, list[tuple[str, list[_Inserted]]]] | None = None  # the entries it inserts, once read
        frames = [dict(frame)]
        cache = halted is not None and self.cache  # a cache layer's, read-only: what it can know alone
        for name in [name for name in pattern.symbols if name not in frame]:  # in the order the clause lists them
            symbol = pattern.symbols[name]
            reference = _given_reference(symbol)
            if reference is not None:  # what it designates, or no frame where the layer holds none (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))
                path = Plain.ToPlain(store)(reference.as_schema(), reference)["path"]
                target = Proxies._durable(self.designated(path))
                if target is None and halted is not None:
                    halted += frames
                frames = [] if target is None else [{**partial, name: target} for partial in frames]
                continue
            schema = symbol.schema
            if cache and schema.singleton is None:  # it cannot know it holds every object of a schema: below
                halted += frames
                return []
            grown = []
            for partial in frames:
                if schema.singleton is not None:
                    grown += [{**partial, name: target} for target in self.candidates(schema)]
                    continue
                if upsert and Proxies._counted_schema(schema) and not _meta(store, schema):  # found only by what made it (102)
                    index = self._upsert_index(key, name, frame)
                    made = self.upserted(index)
                    if made is None:
                        self._written()
                        made = self.create(schema, {})
                        self.upserted(index, made)
                    grown.append({**partial, name: made})
                    continue
                own = clauses.get(name, [])
                identifying = [clause for clause in own if _identifies(store, schema, clause)]
                located = None
                if not identifying:  # the entries read once, where a symbol is first placed by its owner's
                    inserted = _insertions(clauses) if inserted is None else inserted
                    located = self._located(pattern, inserted, name, schema, partial)
                if located is not None:  # placed by its owner's entries, which a symbol bound before it gives (60)
                    found = located
                elif identifying and _meta(store, schema):  # a schema object by its name, the store's own included (86)
                    found = self.named(schema, _given(store, _branch(identifying[0])[1], schema.properties)[1])
                else:
                    found = [target for target in self.candidates(schema)
                             if self._holds(target, schema, identifying or own, partial, partial)]
                if not found and halted is not None and not upsert:
                    halted.append(partial)
                if found or not upsert:
                    grown.extend({**partial, name: target} for target in found)
                    continue
                grown.append({**partial, name: self._created(schema, identifying)})
            frames = grown
        if upsert:
            declared = [*frame, *(name for name in pattern.symbols if name not in frame)]
            frames = [{name: bound[name] for name in declared} for bound in frames]  # as the pattern declares them
            for bound in frames:
                self._write_spec(pattern, bound)
            return frames
        kept = []
        for bound in frames:
            if cache and not all(self.knows(bound[name]) for name in clauses):
                halted.append(bound)  # what its spec reads, it does not hold all of: below
            elif all(self._holds(bound[name], self._schema(pattern, name, bound), given, bound, None)
                     for name, given in clauses.items()):
                kept.append(bound)
            elif cache:  # a cache layer drops no frame of its own judgment: what does not hold here, below decides
                halted.append(bound)
        return kept

    def _schema(self, pattern: Any, name: str, frame: dict[str, Any]) -> Any:
        """The schema of the object a pattern's symbol binds in `frame`: its own, or, given a reference, the bound
        object's."""
        schema = pattern.symbols[name].schema
        return self.schema_of(frame[name]) if schema is None else schema

    def _upsert_index(self, key: str | None, name: str, frame: dict[str, Any]) -> tuple[Any, ...]:
        """What tells apart a counted object an upsert makes (63): the upsert's key, the symbol, and the objects of the
        frame that reached it, each as the layer tells it apart."""
        return key, name, tuple((bound, self.key(target)) for bound, target in sorted(frame.items()))

    def _created(self, schema: Any, identifying: list[Any]) -> Any:
        """An object an upsert makes where it finds none: a schema object made with the name it was looked up by, so
        that what links it before its spec is written links a named schema (86)."""
        values = {}
        for clause in identifying:
            kind, body = _branch(clause)
            if kind == "as_property":
                values[body.name.get()] = _payload(self.store, body, schema.properties)
        self._written()
        return self.create(schema, values)

    def _located(self, pattern: Any, inserted: dict[str, list[tuple[str, list[_Inserted]]]], name: str, schema: Any,
                 frame: dict[str, Any]) -> Any:
        """Where a symbol's object is owned through an adjacency it has no name for, the entry that places it in a
        symbol's spec bound before it (object identity 60 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided)): the objects linked by each of the owner's entries
        agreeing with the properties it gives, one where they give its keys, every one where they leave them open,
        none where none agrees; None where no spec gives such an entry. `inserted` is the spec's entries, as
        `_insertions` reads them, once for every symbol a pattern binds."""
        owning = [a for a in (*schema.adjacencies.values(), *schema.anonymous) if a.owner]
        for other, given in inserted.items():
            if other not in frame or not owning:
                continue
            for adjacency, entries in given:
                other_schema = self._schema(pattern, other, frame)
                relation = other_schema.adjacencies[adjacency].relation
                for links, properties in entries:
                    link = next((link for link, symbol in links if symbol == name), None)
                    if link is None or not any(a.relation is relation and a.me == link for a in owning):
                        continue
                    return [self.link(held, link) for held in self.entries(frame[other], other_schema, adjacency)
                            if all(self.value(held, relation.entry, p.name.get()) ==
                                   _given(self.store, p, relation.entry.properties) for p in properties)]
        return None

    def _holds(self, target: Any, schema: Any, clauses: list[Any], frame: dict[str, Any],
               partial: dict[str, Any] | None) -> bool:
        """Whether what a spec gives of an object holds of `target`: its properties' values, the entries it inserts
        held, and those it removes absent, none where it clears the adjacency. Finding the object of a symbol
        (`partial`, the frame as bound so far), an entry linking a symbol not yet bound is left out."""
        for clause in clauses:
            kind, body = _branch(clause)
            name = body.name.get()
            if kind == "as_property":
                if self.value(target, schema, name) != _given(self.store, body, schema.properties):
                    return False
                continue
            relation = schema.adjacencies[name].relation
            held = self.entries(target, schema, name)
            unmatched = list(held)
            for verb, entries in _verbs(body):
                if verb == "clear" and held:
                    return False
                for entry in entries:
                    if partial is not None and any(symbol not in partial for symbol in _symbol_refs(entry)):
                        continue
                    if verb == "insert" and self._match(relation, unmatched, entry, frame) is None:
                        return False
                    if verb == "remove" and self._removed(relation, held, [entry], frame):
                        return False
        return True

    def _matches(self, relation: Any, held: Any, entry: Any, frame: dict[str, Any]) -> bool:
        """Whether an entry held is one a spec gives: the objects it links, and its properties' values."""
        for part in _elements(entry.mutations):
            kind, body = _branch(part)
            name = body.name.get()
            if kind == "as_property":
                if self.value(held, relation.entry, name) != _given(self.store, body, relation.entry.properties):
                    return False
                continue
            given = _verb(body).set
            linked = self.link(held, name)
            defined = _held_object(getattr(given, "def"))
            if Proxies._is_parameter(linked) or _parameter_of(given.reference) is not None:  # by the parameter's name (CAP-312)
                if defined is not None or not Proxies._is_parameter(linked) or \
                        Proxies._link_key(linked) != Proxies._link_key(self._resolve(given, frame)):
                    return False
                continue
            if defined is not None:
                schema = self.store.registered(defined.schema.get())
                if self.schema_of(linked) is not schema or not self._holds(
                        linked, schema, _elements(defined.mutations), frame, None):
                    return False
            elif linked is not self._resolve(given, frame):
                return False
        return True

    def _resolve(self, given: Any, frame: dict[str, Any]) -> Any:
        """The object a spec's link set refers to, read through its visitor: the one a symbol binds, or the one at a
        path; or the parameter reference standing in its place (CAP-312), a value of its own."""
        parameter = _parameter_of(given.reference)
        if parameter is not None:
            return Proxies._durable(Proxies._standalone(parameter.as_schema(), Proxies._durable(parameter),
                                                        self.store).create())
        reference = _held_object(given.reference)
        symbol = reference.symbol.get()
        if symbol is not None:
            return Proxies._durable(frame[symbol])
        found = Proxies._durable(self.designated(_plain(self.store, reference.path)))
        if found is None:
            raise LookupError("no object of the store has the path a spec refers to")
        return found

    def _write_spec(self, pattern: Any, frame: dict[str, Any]) -> None:
        """Writes a pattern's spec over a frame where it does not hold (object identity 76 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided))."""
        for name, clauses in _clauses(self.store, pattern).items():
            self._write(frame[name], self._schema(pattern, name, frame), clauses, frame)

    def _write(self, target: Any, schema: Any, clauses: list[Any], frame: dict[str, Any]) -> None:
        """Writes what a spec gives of an object where it does not hold: a property's value, a pattern's spec among them,
        and an entry, its links resolved and the objects it defines made."""
        for clause in clauses:
            kind, body = _branch(clause)
            name = body.name.get()
            if kind == "as_property":
                if self.value(target, schema, name) == _given(self.store, body, schema.properties):
                    continue
                self._written()
                self.assign(target, schema, name, _payload(self.store, body, schema.properties))
                continue
            adjacency = schema.adjacencies[name]
            for verb, entries in _verbs(body):
                held = self.entries(target, schema, name)
                if verb != "insert":
                    self._remove(target, schema, name, None if verb == "clear" else entries, held, frame)
                    continue
                for entry in entries:
                    if self._match(adjacency.relation, held, entry, frame) is None:
                        self._insert(target, schema, name, entry, frame)

    def _removed(self, relation: Any, held: list[Any], entries: list[Any], frame: dict[str, Any]) -> list[int]:
        """The positions of the entries `held` that agree with one of the entries a spec removes."""
        return [index for index, candidate in enumerate(held)
                if any(self._matches(relation, candidate, entry, frame) for entry in entries)]

    def _remove(self, target: Any, schema: Any, name: str, entries: list[Any] | None, held: list[Any],
                frame: dict[str, Any]) -> None:
        """Removes from an object's adjacency, `held` as read, each entry that agrees with one of `entries`, a spec's
        removal, or every entry where it gives None (`clear`); a removal that removed nothing is given the layer too,
        which notes it (CAP-293)."""
        relation = schema.adjacencies[name].relation
        removed = list(range(len(held))) if entries is None else self._removed(relation, held, entries, frame)
        if removed:
            self._written()
        if removed or entries is not None:
            self.remove(target, schema, name, removed)

    def _match(self, relation: Any, held: list[Any], entry: Any, frame: dict[str, Any]) -> Any:
        """The first of the entries `held` that agrees with an entry a spec gives, taken from them, so that the k-th
        equal entry a spec gives is the k-th such entry held; None where none agrees."""
        for index, candidate in enumerate(held):
            if self._matches(relation, candidate, entry, frame):
                return held.pop(index)
        return None

    def _insert(self, target: Any, schema: Any, name: str, entry: Any, frame: dict[str, Any]) -> None:
        """Adds an entry a spec gives to an object's adjacency: its links resolved, the objects it defines made, its
        properties as given, but one cleared, with which it is inserted without it."""
        properties = schema.adjacencies[name].relation.entry.properties
        links: dict[str, Any] = {}
        values: dict[str, Any] = {}
        for part in _elements(entry.mutations):
            kind, body = _branch(part)
            if kind == "as_property":
                value = _payload(self.store, body, properties)
                if value is not None:  # a property cleared: the entry is inserted without it
                    values[body.name.get()] = value
                continue
            given = _verb(body).set
            defined = _held_object(getattr(given, "def"))
            if defined is not None:
                made_of = self.store.registered(defined.schema.get())
                self._written()
                made = self.create(made_of, {}, (schema, name))
                self._write(made, made_of, _elements(defined.mutations), frame)
                links[body.name.get()] = made
            else:
                links[body.name.get()] = self._resolve(given, frame)
        self._written()
        self.insert(target, schema, name, links, values)

    # --- Unique clauses, which a layer checks at its commit ---

    def check_uniques(self, relation: Any, inserted: list[Any]) -> None:
        """Raises `ValueError` where an entry `inserted` agrees with another entry of `relation` on the key of one of its
        `unique` clauses, the clause's complement, every link and property outside it, and so differs on the clause
        ([CAP-155: `unique` clauses on relation schemas govern relation cardinality](mbse:mbse-basis/docs/capabilities/CAP-155.md)): what a layer checks at its commit, once a transaction's
        writes are all made (CAP-124), each entry it inserted, as its hooks give it, and still holds, against those its
        result holds, a layer calling it once for each relation with a unique clause. The entries that could
        agree with one are those held by the object it links through a link of the key, all of them (`linking`), and
        the others inserted. Where the key holds no link that links an object present, those are the ones held by
        every object it links and the others inserted."""
        names = [*relation.entry.links, *relation.entry.properties]

        def part(entry: Any, name: str) -> Any:
            target = self.link(entry, name)
            if target is not None:
                return ("link", Proxies._link_key(target))
            return ("value", self.part(entry, name))

        def identity(entry: Any) -> Any:  # what an entry is held by: its value, its relation, with a unique clause, not open
            return tuple(part(entry, name) for name in names)

        def objects(entry: Any, among: Iterable[str]) -> list[Any]:
            return [target for target in (self.link(entry, name) for name in among)
                    if target is not None and not Proxies._is_parameter(target)]

        for clause in relation.uniques:
            key = [name for name in names if name not in clause]
            held: dict[Any, dict[Any, Any]] = {}  # the entries that could agree, by their key's values
            scanned: set[int] = set()
            for entry in inserted:
                held.setdefault(tuple(part(entry, n) for n in key), {}).setdefault(identity(entry), entry)
                for target in objects(entry, key)[:1] or objects(entry, relation.entry.links):
                    if id(target) not in scanned:
                        scanned.add(id(target))
                        for other in self.linking(target, relation):
                            held.setdefault(tuple(part(other, n) for n in key), {}).setdefault(identity(other), other)
            for entry in inserted:
                agreeing = held.get(tuple(part(entry, n) for n in key), {})
                other = next((e for k, e in agreeing.items() if k != identity(entry)), None)
                if other is not None:
                    raise ValueError(
                        f"an entry of {relation.name!r} breaks unique({', '.join(sorted(clause))}): two entries agree on "
                        f"its key, the links and properties outside it, {self.shown(entry, key)}, and differ on it, "
                        f"{self.shown(other, sorted(clause))} and {self.shown(entry, sorted(clause))}; an entry is "
                        "refused, not replaced: remove the one held to write the other")


# --- A store in memory: the layer-coupled interpreter of `Builders.Store` ---


def _transaction_uid(store: Any) -> str:
    """The uid of the transaction open, as `Provenance` records it and its journal gives it: an upsert that gives no key
    is keyed by it, so that a counted object it makes is found again where the same transaction is replayed, and by no
    other transaction (102 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided))."""
    from . import Provenance

    return Provenance._uid(store, store._proposals)


def _reader(store: Any, target: Any) -> Any:
    """A visitor of an object, to read: a schema object's builder, read-only, which sees what the transaction open has
    made of it, or data's proxy."""
    kind = store._meta_builder_class(target)
    return target if kind is None else kind(target, False, store)


def _writer(store: Any, schema: Any, target: Any = None) -> Any:
    """A builder of an object of `schema`, new or `target`: a schema object's by its meta-schema, data's by its
    schema."""
    name = store.name_of(schema)
    return store._meta_builder(name, target) if _meta(store, schema) else store.builder(name, target)


def _linked(value: Any) -> Any:
    """The object an entry links, as read: a schema object's entry gives a link, read through its builder where it links
    a schema object, else the data it links (an extension's relation's, or data's entry)."""
    from . import Builders

    if not isinstance(value, Builders._Link):
        return Proxies._durable(value)  # compared by identity with what frames bind: durable objects
    target = value._target()
    return target._original if isinstance(target, Builders._Builder) else target


def _defining(store: Any, schema: Any, name: str, defined: Any) -> Any:
    """A builder of an object a spec defines where an adjacency `name` of an object of `schema` links it: the one that
    adjacency's member declares, where it builds `defined`'s kind (a pattern's `requires`, a constraint, whose result is
    the store's `Schemas.OfBool`), as a builder's member does; else `defined`'s own."""
    from . import Builders

    owner = store._meta_builder_class_of(schema)
    member = owner._members_.get(name) if owner is not None else None
    builder = member.build() if isinstance(member, Builders._Members) and member.build is not None else None
    if builder is not None and getattr(store._meta, builder._meta, None) is defined:
        return builder(None, True, store)
    return _writer(store, defined)


def _written_as(store: Any, schema: Any, value: Any) -> Any:
    """A value a spec gives, as a store in memory writes it through a builder: decoded from its plain form, as `Plain`
    writes a property of `schema` holding it, so that a container is written over what the builder holds at each index,
    as a property read from plain data is (CAP-327, a private detail of `InMemory`)."""
    return Plain._decode(schema, Plain._plain_of(store, schema, value), (), store)


class InMemory(Interpreter):
    """The interpreter of a store in memory, `Builders.Store`, coupled with it: it reads the store's objects, its
    proxies' durable objects, as the store's own visitors and builders do, within the transaction open, and writes them
    through its builders, a schema object's through its meta-schema's. A store given a layer below, a cache layer,
    interprets read-only over what it holds all of, halting a frame elsewhere, and sends each frame and the rest of the
    expression to the layer below's transaction, writing (`_cached`); an install it runs the layer below's first, then
    its own ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below))."""

    # --- Its reads ---

    def candidates(self, schema: Any) -> list[Any]:
        store = self.store
        if schema.singleton is not None:
            return [store._singleton_of(schema.singleton)]
        if not _meta(store, schema):
            return [Proxies._durable(found) for found in store.extent(store.name_of(schema))]
        return [held for held in store._objects.values()
                if not store.framework(held) and _reader(store, held).as_schema() is schema]

    def named(self, schema: Any, name: str | None) -> list[Any]:
        store = self.store
        if schema is store.registered("Schemas.OfModule"):
            held = store._modules.get(name or "")
            return [] if held is None else [held]
        try:
            held = store.registered(name)
        except LookupError:
            return []
        return [held] if _reader(store, held).as_schema() is schema else []

    def designated(self, path: Any) -> Any:
        try:
            return Plain._by_path(self.store, path, ())
        except Plain.DecodeError:  # a schema object's path whose steps name no entries: nothing has it
            return None

    def schema_of(self, target: Any) -> Any:
        return _reader(self.store, target).as_schema()

    def key(self, target: Any) -> Any:
        return Proxies._key_of(_reader(self.store, target))

    def value(self, holder: Any, schema: Any, name: str) -> tuple[bool, Any]:
        visitor = _reader(self.store, holder)
        return Plain._value(getattr(visitor, name), schema.properties[name].schema, Plain._Values(self.store))

    def entries(self, target: Any, schema: Any, name: str) -> list[Any]:
        return list(getattr(_reader(self.store, target), name))

    def link(self, entry: Any, name: str) -> Any:
        return _linked(entry._links.get(name) if isinstance(entry, Proxies._Entry) else getattr(entry, name))

    def linking(self, target: Any, relation: Any) -> list[Any]:
        return list(Proxies._table(target, id(relation), self.store).values())

    def part(self, entry: Any, name: str) -> Any:
        value = entry._properties.get(name)
        return None if value is None else Proxies._scalar_key(value)

    def shown(self, entry: Any, names: list[str]) -> str:
        return Proxies._shown_parts(entry, names)

    def given(self, target: Any) -> Any:
        from . import References

        store = self.store
        if not isinstance(target, Proxies._ObjectData):
            return target  # a schema object, as itself
        if Proxies._counted(target):
            return Refused(f"a counted {target._schema_name!r} has no reference: nothing names it (make it a "
                           "singleton's or an owner's)", target, store._life)
        if Proxies._deleted(target):
            return Refused(f"a {target._schema_name!r} the transaction deleted has no reference: nothing designates "
                           "it")
        return References.of(store, target)

    # --- Its writes, through its builders ---

    def assign(self, target: Any, schema: Any, name: str, value: Any) -> None:
        store = self.store
        builder = _writer(store, schema, target)
        prop = schema.properties[name]
        decoded = None if value is None else _written_as(store, prop.schema, value)
        if name == "spec" and schema is store.registered("Schemas.OfPattern") and decoded is None:  # cleared (CAP-331)
            builder.spec.as_value(lambda a: a.clear())
        elif name == "spec" and schema is store.registered("Schemas.OfPattern"):  # in place of what it held
            builder.spec(Plain._spec_value(store, decoded))
        else:
            Plain._set(builder, name, decoded)
        builder.update()

    def insert(self, target: Any, schema: Any, name: str, links: dict[str, Any], values: dict[str, Any]) -> None:
        store = self.store
        adjacency = schema.adjacencies[name]
        properties = adjacency.relation.entry.properties
        decoded = {prop: _written_as(store, properties[prop].schema, value) for prop, value in values.items()}

        def fill(added: Any) -> Any:
            for link, linked in links.items():
                getattr(added, link)(linked)
            for prop, value in decoded.items():
                Plain._set(added, prop, value)
            return added

        builder = _writer(store, schema, target)
        member = getattr(builder, name)
        # one entry at most: the one held is replaced, but where a removal from the relation removed nothing, so that the
        # entry inserted beside it is refused at the commit (CAP-293)
        if single(adjacency.relation, adjacency.me) and not Proxies._missed(store, adjacency.relation):
            member(lambda held: held.remove(lambda old: old))
        member(lambda held: held.insert(fill))
        builder.update()

    def remove(self, target: Any, schema: Any, name: str, positions: list[int]) -> None:
        store = self.store
        if not positions:  # a removal that removed nothing: what a writer whose view was stale sends (CAP-293)
            Proxies._note_missed(store, schema.adjacencies[name].relation)
            return
        builder = _writer(store, schema, target)  # its builder removes the entries it holds at those positions
        member = getattr(builder, name)
        written = list(member)
        for index in positions:
            member.remove(written[index])
        builder.update()

    def create(self, schema: Any, values: dict[str, Any], within: tuple[Any, str] | None = None) -> Any:
        store = self.store
        builder = _writer(store, schema) if within is None else _defining(store, *within, schema)
        for name, value in values.items():
            Plain._set(builder, name, _written_as(store, schema.properties[name].schema, value))
        return Proxies._durable(builder.create())

    def upserted(self, index: tuple[Any, ...], made: Any = None) -> Any:
        if made is not None:
            self.store._upserted[index] = weakref.ref(made)
            return made
        held = self.store._upserted.get(index)
        return held() if held is not None else None

    # --- Its transaction ---

    def uid(self) -> str:
        return _transaction_uid(self.store)

    @contextlib.contextmanager
    def transaction(self) -> Iterator[Transaction]:
        """The store's transaction (`Interpreter.transaction`): its proposals (`Proxies.OfStore._transacting`),
        committed at its end; where the transaction is refused (`Transaction.refusal`), or a write within it failed
        having written and was caught (`Proposals.OfStore.refused`), it raises that error, what it wrote dropped."""
        store = self.store
        with store._transacting() as proposals:
            txn = Transaction(self, store._life)
            yield txn
            if proposals.refused is not None:
                raise proposals.refused
            if txn.refusal is not None:
                raise txn.refusal.error  # type: ignore[misc]

    @property
    def cache(self) -> bool:  # type: ignore[override]
        return self.store._below is not None

    def knows(self, target: Any) -> bool:
        return self.store._knows(target)

    # --- Its stream, and a cache layer's ---

    def exec(self, txn: Transaction, frame: Any, remainder: Any, allow_write: bool) -> Iterator[Any]:
        """`txn.exec` (`Interpreter.exec`); `remainder` may be a callback building a transaction, built as an expression
        is, outside the transaction (94). A scope's transaction takes the first expression its `exec` is given as its
        own: its record's, and its uid (`Provenance`)."""
        store = self.store
        remainder = _remainder(store, _expression(store, remainder))
        proposals = store._proposals
        if proposals is not None and proposals.expression is None and proposals.uid is None:
            proposals.expression = remainder.transaction  # a scope's: its record's, and its uid (Provenance)
        return self._exec(txn, frame, remainder, allow_write)

    def _extended(self, remainder: _Remainder, frame: Mapping[str, Any], write: bool, scope: str,
                  made: list[_Frame]) -> list[_Frame]:
        """A cache layer's, writing: an install, the layer below's first, executed there as it reaches this layer,
        then this layer's, as one with no layer below; else its frames, interpreted here as far as it can know, each
        sent below (`_cached`)."""
        store = self.store
        if not write or store._lower is None or store._installing:
            return super()._extended(remainder, frame, write, scope, made)
        if not _writes_schemas(store, remainder.transaction):
            return self._cached(remainder, frame, scope)
        store._lower.run(store._lower.term(remainder), frame)
        store._installing += 1
        try:
            return super()._extended(remainder, frame, write, scope, made)
        finally:
            store._installing -= 1

    def _given_back(self, frames: list[_Frame], scope: str | None = None) -> list[_Frame]:
        """The frames given back (`Interpreter._given_back`), once the owners the store gives are settled, so that each
        object has its path."""
        if self.store._unowned:
            self.store._settle_owners()
        return super()._given_back(frames, scope)

    def _below(self, run: _Run, partial: _Frame) -> list[_Frame]:
        """A cache layer's: the rest of the branch executed by the layer below's transaction, what comes back taken
        here, its path the partial frame's and the rest of the branch's chain; else the loopback
        (`Interpreter._below`)."""
        store = self.store
        if store._lower is None or store._installing:
            return super()._below(run, partial)
        scope = partial.scope = f"{run.scope}/{next(run.sent)}"
        rest = partial.remainder
        trail = (*partial._trail, *_chain(_term_at(rest.transaction, rest.at)))
        joined: list[_Frame] = []
        (given,) = self._given_back([partial], scope)
        for item in self._from_below(given, rest, scope):
            if item.errors:
                run.failed.append(item)
                continue
            if item.terminal:  # dropped below, its path having changed something: passed through the join
                joined.append(item)
                continue
            taken = self._taken(item, rest, True)
            taken._trail = trail
            joined.append(taken)
        return joined

    def _cached(self, remainder: _Remainder, given: Mapping[str, Any], scope: str) -> list[_Frame]:
        """The frames a cache layer gives of one input frame, writing ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): it interprets it
        read-only over what it holds, as far as it can know (`_bind`, `knows`); each frame that halts, with its
        remainder, and each it completes, with nothing left to execute, goes to the layer below's transaction, which
        executes it, writing; and each that comes back is given (`_from_below`). A frame annotated with an error here is
        given as it is. One it completed is given with its own journal, the layer below having executed nothing of
        it."""
        made = self._one(remainder, given, False, scope)
        frames: list[_Frame] = []
        for local in self._given_back(made, scope):
            if local.errors:
                frames.append(local)
                continue
            complete = local.remainder is None
            rest = local.remainder or _Remainder(remainder.transaction, ())  # complete: down too, for the layer below
            local.remainder = None
            for item in self._from_below(local, rest, scope):
                if complete and not item.errors:
                    item.journal = local.journal
                frames.append(item)
        return frames

    def _from_below(self, local: _Frame, rest: _Remainder, scope: str) -> list[_Frame]:
        """What the layer below's transaction gives back of a frame a cache layer sends it with the rest of the
        expression to execute, writing: each frame annotated with an error, as it is; each complete, its journal, the
        state its path referenced or changed, applied to what the cache layer holds, and given as it is; each terminal,
        its journal applied, and given as it is, for the outermost caller to leave out; each partial, executed again by
        the cache layer, writing, its writes sent below as it makes them (`Builders.Store._forward`), a frame of it that
        a term drops terminal, sent straight down, and given as it comes back. Applying a journal the cache layer holds
        already changes nothing; what the layer below commits reaches the cache layer by its follow, as it commits."""
        store = self.store
        frames: list[_Frame] = []
        for item in store._lower.forward(local, rest):
            if item.errors:
                frames.append(item)
                continue
            self._apply_journal(item.journal)
            if item.terminal or item.remainder is None:  # complete, or terminal: applied, and given as it is
                frames.append(item)
                continue
            with Proxies.OfStore._writing(store):  # partial: executed again here, writing, as one write
                made = self._one(item.remainder, item, True, scope)
            store._forward(store._proposals)  # what it wrote, sent below
            for given in self._given_back(made, scope):
                if given.terminal:  # sent straight down, a routing mark, to the layer that commits, and given back
                    frames += store._lower.forward(given, _Remainder(None, ()))
                else:
                    frames.append(given)
        return frames

    def _apply_journal(self, journal: Any) -> None:
        """Applies a frame's journal a layer below gave back, a `Changes.Transaction` of the cache layer's, to what the
        cache layer holds, as it applies what the layer below's follow gives it (`Builders.Store._apply`)."""
        self.store._apply(journal, joined=True)


class _Lower:
    """The layer below's transaction, which a cache layer's transaction opens for its whole duration
    ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): it commits first, at the cache layer's commit (`close`), what it reports of it,
    as it commits (`closing`), taken into the cache layer's; and where the cache layer's raises, it is dropped. What
    passes between them is `exec`, its frames, remainders and journals each made a value of the store it goes to,
    through their plain forms: an object by its reference, a schema object by its path, an expression by its wire form,
    whose positions are the same in both."""

    def __init__(self, store: Any):
        self.store, self.below = store, store._below
        self.closing = self.closed = False
        self.copies: dict[int, tuple[Any, Any]] = {}  # by an expression of the cache layer's: it, and its copy below
        self._scope = self.below.interpreter().transaction()  # the layer below's own (`Interpreter.transaction`)
        self.txn = self._scope.__enter__()

    def close(self, error: BaseException | None = None) -> None:
        """Commits the layer below's transaction, raising where it is refused; or, given the error the cache layer's
        raised, drops it."""
        if self.closed:
            return
        self.closed = True
        if error is not None:
            self._scope.__exit__(type(error), error, error.__traceback__)
            return
        self.closing = True
        try:
            self._scope.__exit__(None, None, None)
        finally:
            self.closing = False

    def copy(self, transaction: Any) -> Any:
        """The layer below's copy of an expression of the cache layer's, under the cache layer's transaction's uid, so
        that the layer below's transaction takes it as its own, and records it so (`Provenance`)."""
        from . import Changes

        held = self.copies.get(id(transaction))
        if held is None:
            plain = Plain.ToPlain(self.store).Transaction(transaction)  # as the transaction sees it, made within it maybe
            plain["uid"] = _transaction_uid(self.store)
            with Changes._as_committed(self.below):
                copied = Plain.FromPlain(self.below).Transaction(plain)
            held = self.copies[id(transaction)] = (transaction, copied)
        return held[1]

    def term(self, rest: _Remainder) -> Any:
        """The visitor of the term where `rest`, a remainder of the cache layer's, starts, in the layer below's copy of its
        expression, whose positions are the same; None, nothing."""
        return None if not rest.at else _term_at(self.copy(rest.transaction), rest.at)

    def forward(self, frame: _Frame, rest: _Remainder) -> Iterator[Any]:
        """The items the layer below's transaction's `exec` gives of `frame`, a frame of the cache layer's given back,
        and `rest`, writing: the frame as the layer below's `References.OfFrame` value, and the term where the rest
        starts in its copy of the expression, as any layer below takes them (`exec`), each frame it gives as the cache
        layer's, its remainder in the cache layer's expression; its completion markers left out."""
        OfFrame = self.below.registered("References.OfFrame")
        for item in self.txn.exec(self.down(frame), self.term(rest), True):
            if item.as_schema() is OfFrame:
                yield self.up(item, rest.transaction)

    def write(self, transaction: Any) -> None:
        """Executes a cache layer's own write, what it changed, a `Changes.Transaction` of the cache layer's whose id is
        its transaction's uid, in the layer below's transaction, as the mutation transaction that makes those changes
        there (`Changes._expression`); raises the first error a frame of it is annotated with."""
        from . import Changes

        schema = self.store.registered("Changes.Transaction")
        copied = Plain.FromPlain(self.below)(self.below.registered("Changes.Transaction"),
                                             Plain.ToPlain(self.store)(schema, transaction))
        self.run(Changes._expression(self.below, copied))

    def run(self, remainder: Any, frame: Mapping[str, Any] | None = None) -> None:
        """Executes a transaction of the layer below's in its transaction, writing, from `remainder`, a term of the layer
        below's or its expression, over `frame`, one of the cache layer's, else one empty: an install, the layer
        below's before the cache layer's, or a cache layer's own write; raises the first error a frame of it is
        annotated with, as the layer below's interpreter annotated it."""
        OfFrame = self.below.registered("References.OfFrame")
        given = self.down(frame if isinstance(frame, _Frame) else _Frame(frame))
        _raised([self.up(item) for item in self.txn.exec(given, remainder, True) if item.as_schema() is OfFrame])

    def down(self, frame: _Frame) -> Any:
        """A frame of the cache layer's as the layer below's `References.OfFrame` value: each object by its reference, a
        schema object by its path. What it binds is what the cache layer's interpretation bound, or was given: an object
        it holds, by its reference, or a schema object the layer below holds, every install having run there first. A
        terminal one is a routing mark, its scope alone: what it binds, the layer below does not interpret."""
        from . import References

        if frame.terminal:
            return References.of(self.below, _Frame(scope=frame.scope, terminal=True))
        bound = {name: _carried(self.store, self.below, value) for name, value in dict.items(frame)}
        return References.of(self.below, _Frame(bound, frame.errors, scope=frame.scope))

    def up(self, value: Any, transaction: Any = None) -> _Frame:
        """A `References.OfFrame` value the layer below gave back, as the cache layer's frame, read through its plain form
        (`_frame_of`): its journal, its bindings read from it, its errors, and its remainder in `transaction`, the cache
        layer's expression. A symbol bound to an object that has no reference, which the value leaves out of its
        journal, it annotates as an error, as any frame's value does (`References.of`)."""
        OfFrame = self.below.registered("References.OfFrame")
        return _frame_of(self.store, Plain.ToPlain(self.below)(OfFrame, value), transaction)


def _carried(source: Any, target: Any, value: Any) -> Any:
    """What a frame binds, of `source`'s, as `target`'s: an object's reference, by its path, a schema object's among
    them; refused, `LookupError`, where it has none: a counted object."""
    from . import References

    reference = References.of(source, value)
    return Plain.FromPlain(target)(target.registered("References.OfObject"),
                                   Plain.ToPlain(source)(reference.as_schema(), reference))

"""Changes: what a transaction changed, gathered at its commit as schema data, a journal
([CAP-270: a transaction's changes observed at its commit](mbse:mbse-basis/docs/capabilities/README.md#CAP-270),
[CAP-269: transactions resolved into their effects](mbse:mbse-basis/docs/capabilities/README.md#CAP-269),
[CAP-271: the journal language](mbse:mbse-basis/docs/capabilities/README.md#CAP-271),
[CAP-321: changes gathered as schema data](mbse:mbse-basis/docs/capabilities/CAP-321.md),
[the journals proposal](mbse:mbse-basis/proposals/JOURNALS.md#the-changes-schemas-proposed)).

The journal language's value schemas, which every store holds, its own, as it holds `References` (`install`):

- `Changes.Journal`, a journal: its transactions, in order, a container of `Changes.Transaction` by position. A journal
  is data: built, sliced, written, read and compared as any value is, with no store of its own; its transactions are
  read by iterating it. Whole transactions taken from a journal, in order, are a journal too.
- `Changes.Transaction`, one transaction: its `id`, unique, the uid `Provenance` records it by; its `symbols`, each by
  its name (`Changes.Symbol`), the transaction's own; then its `changes`, in order, each a `Changes.Change`.
- `Changes.Symbol`, an object that exists (A): an object held before, by its `reference` (`References.OfObject`), or a
  new object, by its `schema` (`References.OfSchema`) alone. An object held before is given its `schema` too where its
  path does not imply it, as where objects of several schemas are owned through one relation, so that a reader never
  guesses it.
- `Changes.Change`, a change: the union of the kinds of change, a relation entry's (`entry`, `Changes.OfEntry`) and a
  property's (`property`, `Changes.OfProperty`).
- `Changes.OfEntry`, a relation entry inserted or removed (B): the union of its actions, `Changes.OfEntry.Insert` and
  `Changes.OfEntry.Remove`. Each action is written on its `holder`'s adjacency named `adjacency`, and names its other
  `links`, each by its name, and its `properties`' values.
- `Changes.OfLink`, an object that an entry change names, as `References` names one: a `symbol` of the transaction; an
  object held, by its `reference` (`References.OfObject`); a counted object, which has no reference, by its value
  (`counted`, a `Changes.Counted`: its `schema`, a `References.OfSchema`, and its `properties`' values), found by that
  value or made; or a `parameter` reference in the object's place (`References.OfParameter`).
- `Changes.OfProperty`, a property changed (C): the union of its actions, `Changes.OfProperty.Set`, which gives its
  `holder`'s symbol, the property's `name` and its whole `value`, and `Changes.OfProperty.Clear`, which gives its
  `holder` and `name`. A change within a property's value is
  [CAP-272: surgical mutations of a property's value](mbse:mbse-basis/docs/capabilities/README.md#CAP-272)'s.

`install` also extends `References.OfFrame` with its `journal`, a `Changes.Transaction`, which a frame is, and a frame
stream's parts, `scope` and `remainder`, and defines `References.OfEnd`, the stream's completion marker, and `References.OfItem`, an
item of the stream, a frame or an end ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318),
stage 1): `References.install` runs before the journal language is defined, and a frame's journal is one. The end of a
whole stream `store.transduce` gives carries its transaction's outcome: `committed`, true or false, and where false,
its `refusal`, a `References.OfError`, the error that refused it.

Every `Changes` schema is a value object. A value, a property's in a change, an entry's or a counted object's, is a
payload (`Mutations.Payload`), written by the schema of the property it is the value of, and marked with its schema
only where that schema cannot tell it ([PRI-025: never guess the schema](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-025)):
the plain form reads a transaction's symbols first, and each payload by the schema that its holder's schema gives the
property (`_within`), so that a journal is read where the store holds the schemas that its objects are of.

`observe(store, observer)` calls `observer(journal)` after each transaction of `store` that commits having changed
something, a `Changes.Journal` of that one transaction, a value that outlives it, and returns a function that ends the
observing; a transaction that raises, its writes dropped, is observed by none. What a transaction changed is net of what
it undid within itself: its symbols, each object the transaction touched that was held before it, by its reference as
it was, and each owned object it created, by its schema, after its owner's, so that applying finds it by its ownership
entry; then its changes, the relation entries it removed, then those it inserted, each written on the adjacency of one
object it links, then the properties it changed, each set to its value or cleared. An object the transaction deleted is
never named: the entry that owned it is removed by its owner's key for it, written on its owner's adjacency, and what
its deletion removed in cascade, every entry linking it and what it owned, is left to follow from that, as it does in
every store that applies the journal. `store.follow(follower)` gives the same journal as plain data.

`apply(txn, journal)` writes, within the transaction `txn` builds, each transaction of a journal, in order: applied to
the store as it was before them, it makes the same changes, and applied again, it changes nothing. A transaction's
changes are applied as one upsert, which `_upsert` builds through the builders from the `Changes.Transaction`, read
through the visitors: of its symbols, of each object that an entry change names by its reference, and of each counted
object that it names inline, one symbol for each value, whose spec writes its changes where they do not hold.

The changes are gathered from the transaction's proposals just before it commits, after `Provenance` records it and
its ownership is settled, so that what it deleted in cascade, and every entry linking it, is among them; what an object
was before is read from what the store holds as committed. `gather` builds them as a `Changes.Transaction`, from what
a layer changed, net, read through its interpreter's hooks, which give each value as schema data, and built through the
transaction's builders, with no plain form between
([CAP-328: journals built through the builders](mbse:mbse-basis/docs/capabilities/README.md#CAP-328)), a value that outlives the transaction: a store in
memory's (`_gather`) and any other layer's alike. An expression's terms, and the entries linking schema objects, are no data, and are left
out. What a transaction commits is what its layer's transaction holds, gathered at its commit: a frame's journal is
not what commits.

`state` writes a frame given back as its journal ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)), read
through the same hooks, and built through the same builders: its symbols the frame's bindings, by its own names, and
its changes the state its path's clauses referenced or changed, each property set, or cleared where it holds none, each
relation entry held inserted with its properties, each one removed, or found absent, removed, read or written alike.

A cache layer, a store given a layer below, applies to what it holds the journals that the frames the layer below gives
back are, and those that the layer below's follow gives, as a transaction of its own (`Builders.Store._apply`): to the
objects present in it alone. `_present_only` reads the layer below's `Changes.Transaction` through the visitors, and
builds the one that changes those objects alone, making an object created under one present, and leaving out an entry
that names one not present. What the cache layer writes itself, by builders, it sends below, as each write ends, as the
`Changes.Transaction` of what its transaction has changed so far, which the layer below's transaction executes as the
mutation transaction that makes those changes (`_expression`): what it sent before changes nothing there again.
"""

from __future__ import annotations

import contextlib
import itertools
import json
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from . import Paths, Plain, Proxies, References
from . import Schemas as S
from .Builders import _transaction_of
from .Plain import PlainData

__all__ = ["install", "observe", "apply", "gather", "state"]


def install(txn: Any) -> Any:
    """The journal language's schemas, defined in the store a transaction writes: `store.transaction(Changes.install)`.
    A store is made by it, after `References.install` and `Mutations.install`, read by the bootstrap (`Builders`); run
    again in a store, it finds each by its name and writes nothing."""
    S = txn.Schemas  # the store's meta-schemas and basic scalars (78)
    R = txn.References

    def entry(_: Any) -> dict[str, Any]:
        """An entry change's members, an insert's and a remove's alike."""
        return {
            "holder": _.OfLink,  # the object whose adjacency writes it
            "adjacency": S.OfStr,  # the holder's, by name
            "links": S.OfContainer(lambda c: c.index([S.OfStr]).element([_.OfLink])),  # its other links, by name
            "properties": S.OfContainer(lambda c: c.index([S.OfStr]).element([txn.Mutations.Payload])),
        }

    return txn.uid("mbse.Schemas.Changes/1").mutations([lambda mu: mu.upsert(lambda u: u.exists([lambda p: p
        .symbols({"Journal": S.OfContainer, "Transaction": S.OfObject, "Symbol": S.OfObject, "Change": S.OfUnion,
                  "OfEntry": S.OfUnion, "Insert": S.OfObject, "Remove": S.OfObject, "OfProperty": S.OfUnion,
                  "Set": S.OfObject, "Clear": S.OfObject, "OfLink": S.OfUnion, "Counted": S.OfObject,
                  "OfFrame": S.OfObject, "OfEnd": S.OfObject, "OfItem": S.OfUnion})
        .spec([
            lambda _: _.Journal.name("Changes.Journal").index([S.OfInt]).element([_.Transaction]),  # in order
            lambda _: _.Transaction.name("Changes.Transaction").properties({
                "id": S.OfStr,  # unique: the uid Provenance records it by
                "symbols": S.OfContainer(lambda c: c.index([S.OfStr]).element([_.Symbol])),  # by name: its own
                "changes": S.OfContainer(lambda c: c.index([S.OfInt]).element([_.Change])),  # in order
            }),
            lambda _: _.Symbol.name("Changes.Symbol").properties({  # A: an object exists
                "reference": R.OfObject,  # held before
                "schema": R.OfSchema,  # alone, a new one's; else where its path does not imply it
            }),
            lambda _: _.Change.name("Changes.Change").branches([
                lambda t: t.name("entry").schema([_.OfEntry]),
                lambda t: t.name("property").schema([_.OfProperty]),
            ]),
            lambda _: _.OfEntry.name("Changes.OfEntry").branches([  # B: a relation entry inserted or removed
                lambda t: t.name("insert").schema([_.Insert]),
                lambda t: t.name("remove").schema([_.Remove]),
            ]),
            lambda _: _.Insert.name("Changes.OfEntry.Insert").properties(entry(_)),
            lambda _: _.Remove.name("Changes.OfEntry.Remove").properties(entry(_)),
            lambda _: _.OfProperty.name("Changes.OfProperty").branches([  # C: a property set or cleared
                lambda t: t.name("set").schema([_.Set]),
                lambda t: t.name("clear").schema([_.Clear]),
            ]),
            lambda _: _.Set.name("Changes.OfProperty.Set").properties({
                "holder": S.OfStr,  # a symbol
                "name": S.OfStr,
                "value": txn.Mutations.Payload,  # its whole value
            }),
            lambda _: _.Clear.name("Changes.OfProperty.Clear").properties({
                "holder": S.OfStr,  # a symbol
                "name": S.OfStr,
            }),
            lambda _: _.OfLink.name("Changes.OfLink").branches([  # an object an entry change names
                lambda t: t.name("symbol").schema([S.OfStr]),  # a symbol of the transaction
                lambda t: t.name("reference").schema([R.OfObject]),  # an object held, by its reference
                lambda t: t.name("counted").schema([_.Counted]),  # a counted object, by its value
                lambda t: t.name("parameter").schema([R.OfParameter]),  # a parameter reference in its place (CAP-312)
            ]),
            lambda _: _.Counted.name("Changes.Counted").properties({  # no reference: found by its value, or made
                "schema": R.OfSchema,
                "properties": S.OfContainer(lambda c: c.index([S.OfStr]).element([txn.Mutations.Payload])),
            }),
            # --- A frame stream's items as schema data, for a layer across a process boundary (CAP-318, stage 1) ---
            lambda _: _.OfFrame.name("References.OfFrame").properties({
                "scope": S.OfStr,  # the id of the input frame it descends from, as `txn.exec` gives it
                "remainder": S.OfStr,  # where the rest begins, as `References.OfError`'s subterm; unset where complete
                "journal": _.Transaction,  # the frame itself: its bindings, and what its path referenced or changed (CAP-318)
                "terminal": S.OfBool,  # dropped where its path changed something: a routing mark; unset where false
            }),
            lambda _: _.OfEnd.name("References.OfEnd").properties({  # the completion marker of a scope
                "scope": S.OfStr,  # a branch's or an input frame's; unset where it ends the whole stream
                "committed": S.OfBool,  # the whole stream's, of `store.transduce`: its transaction's outcome
                "refusal": R.OfError,  # why it was refused, where it was: the error that refused it
            }),
            lambda _: _.OfItem.name("References.OfItem").branches([  # an item of a frame stream
                lambda t: t.name("frame").schema([_.OfFrame]),
                lambda t: t.name("end").schema([_.OfEnd]),
            ]),
        ])]))])


def observe(store: Any, observer: Callable[[Any], None]) -> Callable[[], None]:
    """Calls `observer` with a `Changes.Journal` of each transaction of `store` that commits having changed something,
    that one transaction; returns a function that ends it."""
    store._observers.append(observer)

    def end() -> None:
        if observer in store._observers:
            store._observers.remove(observer)

    return end


def apply(txn: Any, journal: Any) -> Any:
    """Writes each transaction of `journal`, a `Changes.Journal`, in order, within the transaction `txn` builds: each
    one upsert, its symbols its own, chained, so that what one makes the next finds; gives `txn`, as an install does:
    `store.transaction(lambda txn: Changes.apply(txn, journal))`."""
    store, _ = _transaction_of(txn)
    term = None
    for i, transaction in reversed(list(enumerate(_transactions(journal)))):
        term = _upsert(store, transaction, f"t{i}_", term)
    return txn if term is None else txn.mutations([term])


# --- Reading a `Changes` value through the visitors ---


def _transactions(journal: Any) -> list[Any]:
    """A journal's transactions, in order, each as its visitor."""
    found: list[Any] = []
    journal.as_entries(found.extend)
    return [_object(element) for _, element in found]


def _visited(member: Any) -> Any:
    """The visitor of the value a member holds (`Visitors.OfAny`), or an element, as it is one."""
    if not isinstance(member, Proxies._Property):
        return member
    found: list[Any] = []
    member.as_value(lambda a: found.append(a) or a)
    return found[0]


def _items(member: Any) -> list[tuple[Any, Any]]:
    """The elements of the container a member holds, each with its index, in order; none where it holds none."""
    found: list[tuple[Any, Any]] = []

    def entries(c: Any) -> Any:
        c.as_entries(found.extend)
        return c

    _visited(member).as_container(entries)
    return found


def _object(member: Any) -> Any:
    """The value object a member or an element holds, as its visitor; None where it holds none."""
    found: list[Any] = []
    _visited(member).as_object(lambda o: found.append(o) or o)
    return found[0] if Plain._present(found[0]) else None


def _union(member: Any) -> Any:
    """The union value a member or an element holds, as its visitor."""
    found: list[Any] = []
    _visited(member).as_union(lambda u: found.append(u) or u)
    return found[0]


def _branch(union: Any) -> tuple[str, Any]:
    """The branch a union value holds, by name, and what it holds: a scalar, or a value object's visitor."""
    schema = union.as_schema()
    for branch in [] if schema is None else schema.branches:
        held = getattr(union, branch.name)
        scalar = isinstance(Proxies._deref(branch.schema), S.OfScalar.Data)
        value = held.get() if scalar else held
        if (value is not None) if scalar else Plain._present(value):
            return branch.name, value
    raise ValueError("a union of the journal language holds one of its branches, and one here holds none")


def _payload(member: Any) -> Any:
    """The value a payload holds, a member's or an element's: a scalar, a parameter reference in its place, or the
    visitor of a value object, a union's, an intersection's or a container's value."""
    found: list[Any] = []

    def read(a: Any) -> Any:
        a.as_parameter(lambda p: found.extend([p] if Plain._present(p) else []) or p)
        a.as_scalar(lambda s: found.extend([] if s.get() is None else [s.get()]) or s)
        for select in ("as_object", "as_union", "as_intersection", "as_container"):
            getattr(a, select)(lambda v: found.extend([v] if Plain._present(v) else []) or v)
        return a

    read(_visited(member))
    return found[0]


def _path(store: Any, reference: Any) -> PlainData:
    """The path of an object's reference, or a schema object's, as plain data, as `Plain` writes it."""
    return Plain.ToPlain(store)(reference.as_schema(), reference)["path"]


def _schema_of(store: Any, reference: Any) -> Any:
    """The schema a schema object's reference (`References.OfSchema`) designates in `store`."""
    return Plain._by_path(store, _path(store, reference), ())


# --- Applying: a `Changes.Transaction` as the mutation transaction that makes its changes ---


def _upsert(store: Any, transaction: Any, prefix: str, then: Any) -> Callable[[Any], Any]:
    """A `Changes.Transaction` as the upsert that makes its changes, a term's Spec, built through the builders: under
    its id, of its symbols, each named with `prefix` before its name, of an object held named by its reference, and of
    each counted object written inline, one symbol for each value, bound to its schema, whose values the spec writes
    after its changes, so that it is found by its value, or made; `then`, where given, the term after it."""
    uid = transaction.id.get()
    symbols: dict[str, Any] = {}
    for name, element in _items(transaction.symbols):
        symbol = _object(element)
        reference = _object(symbol.reference)
        symbols[prefix + name] = reference if reference is not None else _schema_of(store, _object(symbol.schema))
    inline: dict[str, str] = {}  # each symbol bound to an object named inline, by what names it
    values: list[Callable[[Any], Any]] = []

    def bound(key: str, kind: str, to: Any) -> str:
        """The symbol an object named inline is bound to, one for each reference or value, declared where first
        named."""
        if key not in inline:
            inline[key] = next(name for n in itertools.count(len(inline))
                               if (name := f"{prefix}{kind}{n}") not in symbols)
            symbols[inline[key]] = to
        return inline[key]

    def named(link: Any, holder: bool = False) -> Callable[[Any], Any]:
        """What an entry change's link names, as a spec links it: a symbol's object, or a parameter reference, which
        names no object whose adjacency writes the entry, as its holder must."""
        kind, held = _branch(_union(link))
        if kind == "parameter" and holder:
            raise ValueError("an entry change is written on an object's adjacency: its holder names an object")
        if kind == "parameter":
            return lambda _: held
        if kind == "symbol":
            name = prefix + held
        elif kind == "reference":
            name = bound(json.dumps(["r", _path(store, held)], sort_keys=True), "r", held)
        else:
            schema = _schema_of(store, _object(held.schema))
            given = {n: _payload(v) for n, v in _items(held.properties)}
            key = json.dumps(["c", store.name_of(schema), {n: Plain.ToPlain(store)(schema.properties[n].schema, v)
                                                           for n, v in given.items()}], sort_keys=True)
            fresh = key not in inline
            name = bound(key, "c", schema)
            if fresh:
                values.extend(lambda _, n=n, v=v: getattr(getattr(_, name), n)(v) for n, v in given.items())
        return lambda _: getattr(_, name)

    spec: list[Callable[[Any], Any]] = []
    for _, element in _items(transaction.changes):
        kind, change = _branch(_union(element))
        verb, body = _branch(change)
        if kind == "property":
            value = _payload(body.value) if verb == "set" else None
            spec.append(lambda _, s=prefix + body.holder.get(), n=body.name.get(), v=value: getattr(getattr(_, s), n)(v))
            continue
        holder = named(body.holder, True)
        links = {n: named(link) for n, link in _items(body.links)}
        properties = {n: _payload(v) for n, v in _items(body.properties)}

        def fill(e: Any, _: Any, links: dict[str, Any] = links, properties: dict[str, Any] = properties) -> Any:
            for n, link in links.items():
                e = getattr(e, n)(link(_))
            for n, v in properties.items():
                e = getattr(e, n)(v)
            return e

        spec.append(lambda _, h=holder, a=body.adjacency.get(), v=verb, f=fill: getattr(h(_), a)(
            lambda adv: getattr(adv, v)(lambda e: f(e, _))))

    def upsert(u: Any) -> Any:
        u = (u if uid is None else u.key(uid)).exists([lambda p: p.symbols(symbols).spec(spec + values)])
        return u if then is None else u.then([then])

    return lambda mu: mu.upsert(upsert)


def _expression(store: Any, transaction: Any) -> Any:
    """A `Changes.Transaction` of `store`'s as the mutation transaction that makes its changes, one upsert under its id,
    built through the builders outside the transaction open's proposals, as any expression is."""
    uid = transaction.id.get()
    with _as_committed(store):
        return store.Mutations.OfTransaction(lambda t: (t if uid is None else t.uid(uid)).mutations([
            _upsert(store, transaction, "", None)]))



# --- Gathering: what a transaction changed, as a `Changes.Transaction`, built through the builders ---


@contextlib.contextmanager
def _as_committed(store: Any) -> Iterator[None]:
    """Reads what the store holds as committed, while a transaction is open: its state before the transaction."""
    proposals, store._proposals = store._proposals, None
    try:
        yield
    finally:
        store._proposals = proposals


def _schema(x: Any) -> Any:
    return object.__getattribute__(x, "_schema")


def _value(store: Any, holder: Any, name: str) -> tuple[PlainData, Any]:
    """A property's value, as plain, as its schema writes it, to compare, and as the value itself; each None where the
    object holds none."""
    value = store.member(holder, name)
    if value is None:
        return None, None
    value = Proxies._durable(value)
    if Proxies._is_parameter(value):  # a parameter in its place (CAP-312)
        return Plain._marked(store, value), value
    return Plain.ToPlain(store)(_schema(holder).properties[name].schema, value), value


def _data(store: Any, entry: Any) -> bool:
    """Whether an entry links data alone, objects or parameter references in their place: one that links a schema
    object, an extension's, is no data (CAP-315), nor one that links an expression's term, of a schema the store was
    made holding (`Mutations`), and either is left out of what a transaction changed."""
    return all((isinstance(x, Proxies._ObjectData) and not store.framework(_schema(x))) or Proxies._is_parameter(x)
               for x in entry._links.values())


def _gather(store: Any, proposals: Any, uid: str) -> Any:
    """What the transaction whose proposals these are changed, gathered just before it commits, as a
    `Changes.Transaction` of id `uid`, a value that outlives the transaction; None where it changed nothing: a store in
    memory's, its net changes read from its proposals, then gathered by `gather`, as every layer's are."""
    from . import Transactions

    base = proposals.base
    removed: dict[Any, Any] = {}
    inserted: dict[Any, Any] = {}
    for holder, tables in proposals.entries_.values():  # an object's tables, copied whole when first written
        if not isinstance(holder, Proxies._ObjectData):  # a schema object's: no data (CAP-315)
            continue
        before = base.entries(holder)
        for relation, table in tables.items():
            old = before.get(relation, {})
            inserted.update({(relation, key): entry for key, entry in table.items() if key not in old and _data(store, entry)})
            removed.update({(relation, key): entry for key, entry in old.items() if key not in table and _data(store, entry)})
    made = {id(x): x for x in proposals.created.values() if isinstance(x, Proxies._ObjectData)}
    deleted = {id(x): x for entry in removed.values() for x in entry._links.values()
               if isinstance(x, Proxies._ObjectData) and id(x) not in made
               and Proxies._owner_adjacencies(_schema(x)) and not Proxies._owner_entries(x)}
    changed: list[tuple[Any, str]] = []
    for holder, values in proposals.values_.values():
        if not isinstance(holder, Proxies._ObjectData) or id(holder) in deleted or store.framework(_schema(holder)):
            continue  # a value object's, read with the object that holds it; a deleted object's, which goes; a term's
        names = list(dict.fromkeys([*base.values(holder), *values]))
        after = {name: _value(store, holder, name)[0] for name in names}
        with _as_committed(store):
            before = {name: None if id(holder) in made else _value(store, holder, name)[0] for name in names}
        changed += [(holder, name) for name in names if before[name] != after[name]]

    def held(x: Any) -> Any:
        with _as_committed(store):
            return References.of(store, x)

    return gather(Transactions.InMemory(store), uid, made.values(), deleted.values(),
                  [(entry._relation, entry) for entry in removed.values()],
                  [(entry._relation, entry) for entry in inserted.values()], changed, held)


def gather(interpreter: Any, uid: str, made: Iterable[Any], deleted: Iterable[Any], removed: Iterable[tuple[Any, Any]],
           inserted: Iterable[tuple[Any, Any]], changed: Iterable[tuple[Any, str]], held: Callable[[Any], Any]) -> Any:
    """What a transaction changed, as a `Changes.Transaction` of id `uid`, a value of the store
    whose schemas `interpreter` reads by (`interpreter.store`), that outlives the transaction; None where it changed
    nothing. Every layer's journal is gathered by it, a store in memory's (`Transactions.InMemory`) and any other's, the
    layer giving what it changed, net, of its own objects and entries, as its interpreter's hooks give them, and read
    through them alone (`schema_of`, `value`, `link`, `linking`):

    - `made`: the objects it created that are held after it;
    - `deleted`: the objects held before it that it deleted;
    - `removed`, `inserted`: the entries held before it that it removed, and those it inserted that are held after it,
      each with its relation, `(relation, entry)`; an entry linking a schema object, or an expression's term, is no
      data, and is left out by the layer;
    - `changed`: the properties whose values it changed, each `(holder, name)`, of an object held after it; the value
      after is read through the interpreter;
    - `held(x)`: the reference of an object held before it, as it was then, a `References.OfObject`.

    Its symbols: each object it names that was held before, by its reference as it was, its schema too where its path
    does not imply it (`References.implied`), and each object it made, by its schema, after its owner's. Its changes:
    for each object deleted, the entry that owned it, removed by its owner's key for it; the entries it removed, then
    those it inserted, each written on the adjacency of an object it links, one held before and not counted where one
    can; then the properties it changed, each set to its value or cleared. A counted object is named by its value, a
    parameter reference in an object's place as itself (CAP-312). Built through the builders, from the values the hooks
    give, as schema data from the start
    ([CAP-328: journals built through the builders](mbse:mbse-basis/docs/capabilities/README.md#CAP-328))."""
    store = interpreter.store
    made_ids = {id(x) for x in made}
    deleted_ids = {id(x) for x in deleted}
    removed, inserted, changed = list(removed), list(inserted), list(changed)
    if not (removed or inserted or changed):
        return None
    symbols: dict[str, Writer] = {}  # each a `Changes.Symbol`'s, in the order first named
    named: dict[Any, str] = {}  # by the object

    def owners(x: Any, schema: Any) -> list[Any]:
        """The objects that own `x`, through each entry that owns it."""
        found = []
        for adjacency in Proxies._owner_adjacencies(schema):
            for entry in interpreter.linking(x, adjacency.relation):
                if interpreter.link(entry, adjacency.me) is x:
                    found += [other for link in adjacency.relation.entry.links if link != adjacency.me
                              and (other := interpreter.link(entry, link)) is not None]
        return found

    def symbol(x: Any) -> str:
        """The symbol of an object the transaction changed, declared where first needed: a created owned object's after
        its owner's."""
        found = named.get(Proxies._link_key(x))
        if found is not None:
            return found
        schema = interpreter.schema_of(x)
        if id(x) in made_ids:
            for owner in owners(x, schema):
                symbol(owner)
            spec = _symbol(None, _schema_reference(store, schema))
        else:
            reference = held(x)
            spec = _symbol(reference, _unimplied(store, reference, schema))
        name = named[Proxies._link_key(x)] = f"o{len(named)}"
        symbols[name] = spec
        return name

    def link(x: Any) -> Writer:
        """What an entry change names an object by, a `Changes.OfLink`: a parameter reference, as itself (CAP-312); a
        counted object, by its value, which it never changes; else its symbol."""
        if Proxies._is_parameter(x):
            return _link("parameter", Proxies._durable(x))
        schema = interpreter.schema_of(x)
        if Proxies._counted_schema(schema):
            return _counted(store, schema, _values(interpreter, x, schema))
        return _link("symbol", symbol(x))

    changes: list[Writer] = []

    def linked(relation: Any, entry: Any) -> dict[str, Any]:
        return {name: interpreter.link(entry, name) for name in relation.entry.links}

    for relation, entry in removed:  # a deleted object's: its owning entry, by its key; the rest follows from that
        links = linked(relation, entry)
        lost = [name for name, x in links.items() if id(x) in deleted_ids]
        owned = _owning(interpreter, relation, links, lost)
        if owned is not None:
            adjacency, me = owned
            keys = _values(interpreter, entry, relation.entry)
            changes.append(_entry("remove", link(links[me]), adjacency, None,
                                  {k: keys[k] for k in Proxies._key_names(relation, me, lost[0]) if k in keys}))
    for verb, entries in (("remove", [(r, e) for r, e in removed
                                      if not any(id(x) in deleted_ids for x in linked(r, e).values())]),
                          ("insert", inserted)):
        for relation, entry in entries:
            links = linked(relation, entry)
            writer, adjacency = _writer(interpreter, relation, links, made_ids)
            others = {other: link(x) for other, x in links.items() if other != writer}  # named before its holder
            holder = link(links[writer])
            changes.append(_entry(verb, holder, adjacency, others, _values(interpreter, entry, relation.entry)))
    for holder, name in changed:
        schema = interpreter.schema_of(holder)
        if Proxies._counted_schema(schema):  # found by its value, which it never changes
            continue
        changes.append(_property(symbol(holder), name, interpreter.value(holder, schema, name)))
    return _transaction(store, uid, symbols, changes)


def state(interpreter: Any, bound: dict[str, tuple[Any, Any]], properties: Iterable[tuple[str, str]],
          entries: Iterable[tuple[str, str, Any, Iterable[str]]],
          removed: Iterable[tuple[str, str, dict[str, tuple[str, Any]], dict[str, Any]]]) -> Any:
    """A frame's journal ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)): a `Changes.Transaction`, a value of
    the store whose schemas `interpreter` reads by, with no id, of the state a frame's path's clauses reference, read
    through the interpreter's hooks (`schema_of`, `value`, `link`, `given`), as `gather` reads what changed, and built
    through the builders, as `gather` builds one:

    - `bound`: each of the frame's symbols, `(target, reference)`, the object it binds and what `interpreter.given`
      gives for it: a `References.OfObject`; a schema object as itself; or a `Transactions.Refused`, a counted object
      or one deleted, which has no reference and is left out. A reference the layer holds nothing for, kept unresolved,
      is its own target;
    - `properties`: `(symbol, name)`, each property a clause names of an object a symbol binds;
    - `entries`: `(symbol, adjacency, entry, names)`, each entry held that a clause names on an adjacency of one, or
      that an include ships ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md#design)), and `names`, the properties of its relation it carries;
    - `removed`: `(symbol, adjacency, links, properties)`, each entry a clause removes, or finds absent, that is not
      held, its links each `(kind, given)`, a `Changes.OfLink`'s branch, `"symbol"` or `"reference"`, and its symbol or
      its path's value, and its properties' values, all of an adjacency none.

    Its symbols are the frame's own, by its names, each a `Changes.Symbol`: an object by its reference, its schema too
    where its path does not imply it, as `gather` writes one; a schema object by its reference from the root module, a
    `References.OfSchema`. Its changes: each entry removed, written on its holder's adjacency, by the links and
    properties the clause gave, then each entry inserted, written on its holder's adjacency, the holder by its symbol,
    its other links each by the symbol that binds it, else by its reference, a schema object's a `References.OfSchema`,
    a counted object by its value, a parameter reference as itself (CAP-312), with each property it holds of those it
    carries; each the same entry once, carrying what each time it is given carries. Then each property, set to the value
    it holds, or cleared where it holds none."""
    from . import Transactions

    store = interpreter.store
    symbols: dict[str, Writer] = {}
    named: dict[Any, str] = {}  # the symbol that binds an object, by the object

    def given(reference: Any) -> Any:
        """What `interpreter.given` gives for an object, as a `References.OfObject`: a schema object by its reference
        from the root module, a `References.OfSchema`. A reference is named by its path alone, a `References.OfObject`,
        as a frame's journal has always named one, a refinement's (a `References.OfSchema` kept unresolved) among
        them."""
        if not Transactions._is_reference(store, reference):
            return _schema_reference(store, reference)
        if reference.as_schema() is store.registered("References.OfObject"):
            return reference
        return store.References.OfObject(lambda r: r.path(_object(reference.path)))

    for name, (target, reference) in bound.items():
        if isinstance(reference, Transactions.Refused):
            continue
        if not Transactions._is_reference(store, reference) or reference is target:
            # a schema object, no data; or a reference kept unresolved, what it designates the layer not holding
            symbols[name] = _symbol(given(reference), None)
            continue
        named.setdefault(Proxies._link_key(target), name)
        symbols[name] = _symbol(given(reference), _unimplied(store, reference, interpreter.schema_of(target)))

    def link(x: Any) -> Writer:
        """What an entry names an object by, a `Changes.OfLink`."""
        if Proxies._is_parameter(x):
            return _link("parameter", Proxies._durable(x))
        symbol = named.get(Proxies._link_key(x))
        if symbol is not None:
            return _link("symbol", symbol)
        schema = interpreter.schema_of(x)
        if Proxies._counted_schema(schema):
            return _counted(store, schema, _values(interpreter, x, schema))
        return _link("reference", given(interpreter.given(x)))

    def removing(kind: str, held: Any) -> Writer:
        """A link a removal names, by the symbol or the path its clause gives."""
        return _link(kind, held if kind == "symbol" else store.References.OfObject(lambda r: r.path(held)))

    changes: list[Writer] = []
    for symbol, adjacency, named_links, values in removed:
        changes.append(_entry("remove", _link("symbol", symbol), adjacency,
                              {name: removing(*held) for name, held in named_links.items()}, values))
    inserted: dict[Any, tuple[str, str, dict[str, Writer], dict[str, Any], set[str]]] = {}
    for symbol, adjacency, entry, names in entries:
        schema = interpreter.schema_of(bound[symbol][0])
        relation = schema.adjacencies[adjacency].relation
        me = schema.adjacencies[adjacency].me
        links = {name: interpreter.link(entry, name) for name in relation.entry.links if name != me}
        held = _values(interpreter, entry, relation.entry)
        written = {name: Plain._plain_of(store, relation.entry.properties[name].schema, value)
                   for name, value in held.items()}  # a matching key: the same entry, its values written alike
        key = (id(relation), frozenset((name, Proxies._link_key(x)) for name, x in
                                       [*links.items(), (me, bound[symbol][0])]), json.dumps(written, sort_keys=True))
        if key not in inserted:
            inserted[key] = (symbol, adjacency, {name: link(x) for name, x in links.items()}, held, set())
        inserted[key][4].update(names)
    for symbol, adjacency, others, held, carried in inserted.values():
        changes.append(_entry("insert", _link("symbol", symbol), adjacency, others,
                              {name: value for name, value in held.items() if name in carried}))
    for symbol, name in properties:
        target = bound[symbol][0]
        changes.append(_property(symbol, name, interpreter.value(target, interpreter.schema_of(target), name)))
    return _transaction(store, None, symbols, changes)


# --- Building a `Changes.Transaction` through its builders, from values ---


Writer = Callable[[Any], Any]
"""What writes a value through its visitor: a `Changes` value's spec, as a builder's member takes one."""


def _schema_reference(store: Any, schema: Any) -> Any:
    """A schema object's reference from the root module, a `References.OfSchema`, built through its builder."""
    return store.References.OfSchema(lambda r: r.path(Paths.of(schema)))


def _unimplied(store: Any, reference: Any, schema: Any) -> Any:
    """The reference of the schema of an object held, `schema`, where the path of its reference does not imply it
    (`References.implied`), so that a reader never guesses it; else None."""
    try:
        implied = References.implied(store, _path(store, reference))
    except LookupError:
        implied = None
    return None if schema is implied else _schema_reference(store, schema)


def _symbol(reference: Any, schema: Any) -> Writer:
    """A `Changes.Symbol`: an object held, by its reference, and its schema where given; a new one, by its schema."""
    def write(s: Any) -> Any:
        s = s if reference is None else s.reference(reference)
        return s if schema is None else s.schema(schema)

    return write


def _put(a: Any, value: Any) -> Any:
    """Writes a value, a scalar or a value carrying its schema, a parameter reference standing in its place among them,
    through the `Visitors.OfAny` that holds a payload, by its kind."""
    if Proxies._is_parameter(value):
        return a.as_parameter(value)
    if type(value) in S.SCALAR_TYPES:
        return a.as_scalar(value)
    return getattr(a, Plain._SELECT.get(type(value.as_schema()), "as_container"))(value)


def _payloads(values: dict[str, Any]) -> Writer:
    """A container of payloads by name, each a property's value."""
    def fill(c: Any) -> Any:
        for name, value in values.items():
            _put(c.at(name), value)
        return c

    return lambda p: p.as_value(lambda a: a.as_container(fill))


def _link(kind: str, given: Any) -> Writer:
    """A `Changes.OfLink`: its branch `kind` holding `given`, a symbol's name, or a reference's value."""
    return lambda l: getattr(l, kind)(given)


def _counted(store: Any, schema: Any, values: dict[str, Any]) -> Writer:
    """A `Changes.OfLink` naming a counted object by its value: its schema and its properties' values."""
    reference = _schema_reference(store, schema)
    return lambda l: l.counted(lambda c: c.schema(reference).properties(_payloads(values)))


def _values(interpreter: Any, holder: Any, schema: Any) -> dict[str, Any]:
    """The values a holder, an object or an entry, holds of the properties `schema` declares, as the interpreter's
    `value` gives them, by name; those it holds none of left out."""
    return {name: value for name in schema.properties
            if (value := interpreter.value(holder, schema, name)) is not None}


def _entry(verb: str, holder: Writer, adjacency: str, links: dict[str, Writer] | None,
           properties: dict[str, Any]) -> Writer:
    """A `Changes.Change` of an entry, inserted or removed (`verb`), written on its holder's adjacency: its other links,
    where given, and its properties' values, where it has any."""
    def body(b: Any) -> Any:
        b = b.holder(holder).adjacency(adjacency)
        if links is not None:
            b = b.links(lambda p: p.as_value(lambda a: a.as_container(lambda c: _filled(c, links, "as_union"))))
        return b.properties(_payloads(properties)) if properties else b

    return lambda u: u.entry(lambda e: getattr(e, verb)(body))


def _property(holder: str, name: str, value: Any) -> Writer:
    """A `Changes.Change` of a property of the object a symbol names: set to its value, or cleared where it is None."""
    if value is None:
        return lambda u: u.property(lambda p: p.clear(lambda c: c.holder(holder).name(name)))
    return lambda u: u.property(lambda p: p.set(lambda s: s.holder(holder).name(name).value(
        lambda v: v.as_value(lambda a: _put(a, value)))))


def _filled(c: Any, elements: Iterable[tuple[Any, Writer]] | dict[Any, Writer], select: str) -> Any:
    """A container written through its visitor, each element at its index, by its writer through `select`."""
    for index, write in (elements.items() if isinstance(elements, dict) else elements):
        getattr(c.at(index), select)(write)
    return c


def _transaction(store: Any, uid: str | None, symbols: dict[str, Writer], changes: list[Writer]) -> Any:
    """A `Changes.Transaction` of `store`'s, built through its builders: its id, where given, its symbols and its
    changes."""
    def container(elements: Iterable[tuple[Any, Writer]] | dict[Any, Writer], select: str) -> Writer:
        return lambda p: p.as_value(lambda a: a.as_container(lambda c: _filled(c, elements, select)))

    return store.Changes.Transaction(lambda t: (t if uid is None else t.id(uid))
                                     .symbols(container(symbols, "as_object"))
                                     .changes(container(enumerate(changes), "as_union")))


def _bindings(transaction: Any) -> dict[str, Any]:
    """A frame's bindings, read from its journal (CAP-318): each symbol's reference, by its name."""
    return {name: Proxies._durable(_object(_object(element).reference)) for name, element in _items(transaction.symbols)}


def _writer(interpreter: Any, relation: Any, links: dict[str, Any], made: set[int]) -> tuple[str, str]:
    """The link, and its object's adjacency by name, that writes an entry: preferably an object held before, not
    counted, so that what the entry links is found through it."""
    choices = []
    for link, x in links.items():
        if Proxies._is_parameter(x):
            continue
        schema = interpreter.schema_of(x)
        choices += [(Proxies._counted_schema(schema) or id(x) in made, link, name)
                    for name, adjacency in schema.adjacencies.items()
                    if adjacency.relation is relation and adjacency.me == link]
    if not choices:
        raise ValueError(f"no object an entry of {relation.name!r} links has an adjacency to it by name, so "
                         "that its change cannot be written: name one")
    _, link, name = min(choices, key=lambda choice: choice[0])
    return link, name


def _owning(interpreter: Any, relation: Any, links: dict[str, Any], lost: list[str]) -> tuple[str, str] | None:
    """Where an entry of `relation` linking `links` owns the one deleted object it links, through `lost`, and its owner
    survives: the owner's adjacency by name that writes it, and the owner's link; else None."""
    if len(lost) != 1:
        return None
    x = links[lost[0]]
    owns = any(a.relation is relation and a.me == lost[0]
               for a in Proxies._owner_adjacencies(interpreter.schema_of(x)))
    if not owns:
        return None
    (me,) = [link for link in links if link != lost[0]]
    names = [name for name, a in interpreter.schema_of(links[me]).adjacencies.items()
             if a.relation is relation and a.me == me]
    if not names:
        raise ValueError(f"no owner of an entry of {relation.name!r} has an adjacency to it by name, so that "
                         "its change cannot remove what the entry owned: name one")
    return names[0], me


def _journal(store: Any, transactions: list[Any]) -> Any:
    """A `Changes.Journal` of `store`'s of these transactions, in order, built through the builders: a value that
    outlives them."""
    def fill(j: Any) -> Any:
        for i, transaction in enumerate(transactions):
            j.at(i).as_object(transaction)
        return j

    return store.Changes.Journal(fill)


# --- A cache layer: a layer below's changes, to the objects it holds alone ---


def _present_only(store: Any, transaction: Any) -> tuple[Any, list[Any]]:
    """A `Changes.Transaction` of the layer below's, read in `store`, made to change only the objects present in it
    ([CAP-285: writes through, others' writes in](mbse:mbse-basis/docs/capabilities/README.md#CAP-285), its second decision): each object is named by its path, an object it created by its
    owner's and its owning entry's keys, and is present where the store holds it, or where it was created owned by one
    present, which applying it creates; a counted object is found by its value, or made. A property of an object present
    is set; an entry is written where every object it names is present, and left out otherwise, nothing being made that
    is not present. Gives that transaction, built through the builders, None where it changes nothing present; and the
    objects present an entry left out names, whose entries the store no longer holds all of (`_complete`)."""
    symbols = {name: _object(element) for name, element in _items(transaction.symbols)}
    schemas: dict[str, Any] = {}  # each symbol's schema: one created's, or an object present's
    present: set[str] = set()
    held: dict[str, Any] = {}
    for name, symbol in symbols.items():
        reference = _object(symbol.reference)
        if reference is None:
            schemas[name] = _schema_of(store, _object(symbol.schema))
            continue
        x = store._present(_path(store, reference))
        if isinstance(x, Proxies._ObjectData):
            present.add(name)
            held[name], schemas[name] = x, _schema(x)

    def at(link: Any) -> tuple[str, str | None, Any, Any]:
        """What an entry change's link names: its kind; its symbol, where it is one; the object present it names, where
        any; and its schema, where known."""
        kind, given = _branch(_union(link))
        if kind == "symbol":
            return kind, given, held.get(given), schemas.get(given)
        if kind == "reference":
            x = store._present(_path(store, given))
            return (kind, None, x, _schema(x)) if isinstance(x, Proxies._ObjectData) else (kind, None, None, None)
        return kind, None, None, _schema_of(store, _object(given.schema)) if kind == "counted" else None

    def known(link: tuple[str, str | None, Any, Any]) -> bool:
        """Whether a link names an object present: a symbol present, an object held by its reference, or a counted
        object, found by its value or made; a parameter reference names none, and is kept."""
        kind, name, x, _ = link
        return name in present if kind == "symbol" else x is not None or kind != "reference"

    changes: list[tuple[Any, str, str, Any, Any, dict[str, Any]]] = []  # each: its value, kind, action, holder, links
    for _, element in _items(transaction.changes):
        value = _union(element)
        kind, change = _branch(value)
        verb, body = _branch(change)
        if kind == "property":
            changes.append((value, kind, verb, body.holder.get(), None, {}))
            continue
        changes.append((value, kind, verb, at(body.holder), body.adjacency.get(),
                        {name: at(link) for name, link in _items(body.links)}))

    def owned(name: str) -> bool:
        """Whether an entry the transaction inserts owns the object it created a symbol names, written on the
        adjacency of an object present."""
        for _, kind, verb, holder, adjacency, links in changes:
            if kind != "entry" or verb != "insert" or holder[3] is None or not known(holder):
                continue
            relation = holder[3].adjacencies[adjacency].relation
            symbols_of = {link: symbol for link, (_, symbol, _, _) in links.items()}
            if any(symbols_of.get(a.me) == name for a in Proxies._owner_adjacencies(schemas[name]) if a.relation is relation):
                return True
        return False

    created = [name for name, symbol in symbols.items() if _object(symbol.reference) is None]
    grown = True
    while grown:  # an object created owned by one present: present once applied
        grown = False
        for name in created:
            if name not in present and owned(name):
                present.add(name)
                grown = True
    kept: list[Any] = []
    lost: list[Any] = []
    used: set[str] = set()  # the symbols what is kept names
    for value, kind, _, holder, _, links in changes:
        if kind == "property":
            if holder in present:
                kept.append(value)
                used.add(holder)
            continue
        named = [holder, *links.values()]
        if all(known(link) for link in named):
            kept.append(value)
            used.update(link[1] for link in named if link[1] is not None)
        else:  # it names one not present: left out, and each present it names holds its entries no more all
            lost += [link[2] for link in named if link[2] is not None]
    if not kept:
        return None, lost
    uid = transaction.id.get()
    return store.Changes.Transaction(lambda t: (t if uid is None else t.id(uid)).symbols(
        {name: symbol for name, symbol in symbols.items() if name in used}).changes(kept)), lost


# --- What a payload is interpreted by, as `Plain` writes and reads a journal (`Plain._AT`) ---


def _within(store: Any, schema: Any, at: Any, member: str, siblings: dict[str, PlainData]) -> Any:
    """What the member `member` of a value of `schema` is within, the value being within `at`, given its members
    written or read before it, `siblings`: a transaction's changes, within its symbols; a payload in them, within the
    schema of the property it is the value of. None where nothing says, or where what it says names no schema the
    store holds, so that the payload is written, or refused, as any value of any schema is."""
    name = schema.name
    if name == "Changes.Transaction":
        return _Symbols(store, siblings.get("symbols")) if member == "changes" else None
    if at is None:
        return None
    try:
        return at.member(name, member, siblings)
    except (KeyError, LookupError, AttributeError, TypeError, ValueError, Plain.DecodeError):
        return None


class _At:
    """What a value is within, as `Plain` writes and reads it: what its members and elements are within, and the
    schema a payload is interpreted by, where it is one."""

    payload: Any = None

    def element(self, index: Any) -> Any:
        return self


_UNIONS = {"Changes.Change", "Changes.OfEntry", "Changes.OfProperty", "Changes.OfLink"}
"""The unions of a transaction's changes, and of what an entry change names: each branch within what the union is."""

_ENTRIES = {"Changes.OfEntry.Insert", "Changes.OfEntry.Remove"}


class _Symbols(_At):
    """A transaction's changes: within its symbols, each bound to the schema of the object it names."""

    def __init__(self, store: Any, symbols: Any) -> None:
        self.store, self.symbols = store, symbols or {}

    def schema(self, symbol: str) -> Any:
        """The schema of the object a symbol names: the one it is given, else, one held before's, as its path implies."""
        bound = self.symbols[symbol]
        if "schema" in bound:
            return Plain._by_path(self.store, bound["schema"]["path"], ())
        return References.implied(self.store, bound["reference"]["path"])

    def linked(self, link: PlainData) -> Any:
        """The schema of the object an entry change names: a symbol's, an object's held by its reference, as the store
        holds it or its path implies it, or a counted object's, inline."""
        ((kind, given),) = link.items()
        if kind == "symbol":
            return self.schema(given)
        if kind == "counted":
            return Plain._by_path(self.store, given["schema"]["path"], ())
        held = self.store._present(given["path"])
        return _schema(held) if isinstance(held, Proxies._ObjectData) else References.implied(self.store, given["path"])

    def member(self, schema: str, member: str, siblings: dict[str, PlainData]) -> Any:
        if schema in _UNIONS or (schema in _ENTRIES and member in ("holder", "links")):
            return self
        if schema == "Changes.OfProperty.Set" and member == "value":
            return _Value(self.schema(siblings["holder"]).properties[siblings["name"]].schema)
        if schema in _ENTRIES and member == "properties":
            return _Properties(self.linked(siblings["holder"]).adjacencies[siblings["adjacency"]].relation.entry)
        if schema == "Changes.Counted" and member == "properties":
            return _Properties(Plain._by_path(self.store, siblings["schema"]["path"], ()))
        return None


class _Properties(_At):
    """The properties of an entry, or of a counted object, each within its schema: a container, whose elements are
    within, not its members."""

    def __init__(self, schema: Any) -> None:
        self.schema = schema

    def element(self, index: Any) -> Any:
        found = self.schema.properties.get(index)
        return None if found is None else _Value(found.schema)


class _Value(_At):
    """A property's value, a payload: interpreted by the property's schema."""

    def __init__(self, schema: Any) -> None:
        self.payload = Proxies._deref(schema)

"""Reflection: schemas as reference objects.

A schema is a reference object of its kind's meta-schema (`Schemas.OfObject.Schema`, named 'Schemas.OfObject', and the
like for every kind, parameters included): it is identified by itself, and writes itself through `accept`, each schema
it refers to a link to that schema's object (`Schemas.Properties`, `Schemas.Specializes`, ...). A named schema's
symbol, in a snapshot, is its name. What refers to a schema is held by the schema that refers to it, so the ends at
which a schema is referred to are implied: nothing writes them, and a builder ignores entries added to them.

`of(store)` is a store whose objects are schemas: it registers the meta-schemas and meta-relations, builds schema data
by their bindings (so that snapshots of schemas are read back as schemas, a term as its neutral form), and resolves a reference that a snapshot does
not hold by name among the schemas `store` registers (`outside`). The extent of each meta-schema is the schemas of its
kind that `store` registers, and the named schemas they refer to, in name order, read from the registry when asked.
Predicates (mbse-patterns) read schemas there with `get` and quantify over their entries.

A module (`Schemas.OfModule`) is a reference object too, a named set of schemas; a snapshot of one holds the schemas it
defines and the unnamed schemas they refer to, and refers to any other by name.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from . import Bindings, Schemas, Stores, Validators, Visitors
from .Bindings import Entry, State

__all__ = ["META", "of", "OfStore", "form_plain", "form_of", "native_plain", "native_of"]

META: tuple[Schemas.OfObject.Data, ...] = (
    Schemas.OfNative.Schema, Schemas.OfObject.Schema, Schemas.OfName.Schema, Schemas.OfUnion.Schema,  # type: ignore[attr-defined]
    Schemas.OfIntersection.Schema, Schemas.OfApply.Schema,  # type: ignore[attr-defined]
    Schemas.OfRelation.Schema)  # type: ignore[attr-defined]
"""The meta-schemas of the kinds of named schemas."""


# --- Terms and native values, in their plain form ---


def native_plain(value: Any, what: str) -> dict[str, Any]:
    """A native value's plain form, as a `Schemas.Form.Value`: its basic type's branch, e.g. `{"int": 3}`."""
    if type(value) not in Schemas.NATIVE_TYPES:
        raise TypeError(f"{what} is not a native value: {value!r}")
    native = Schemas.OfNative.Data(type(value))
    return {native.token.name: native.to_plain(value)}


def native_of(plain: dict[str, Any]) -> Any:
    """The native value of a `Schemas.Form.Value`'s plain form, e.g. `{"int": 3}`."""
    ((name, value),) = plain.items()
    return Schemas.OfNative.Data(Schemas.OfNative.Token(Schemas.BASIC, name)).from_plain(value)


def form_plain(term: Any) -> dict[str, Any]:
    """A term's plain form: its neutral form, `Schemas.Form.Schema`'s."""
    form = Schemas.Form.of(term)
    return _present(dialect=form.dialect, kind=form.kind,
                    attributes=[{"name": name, "value": native_plain(value, f"attribute {name!r} of a term")}
                                for name, value in form.attributes.items()],
                    arguments=[{"term": form_plain(argument)} for argument in form.arguments])


def form_of(plain: dict[str, Any]) -> Any:
    """The form a plain form describes."""
    _once(plain.get("attributes", []), "attribute")
    return Schemas.Form.Data(plain["kind"], {a["name"]: native_of(a["value"]) for a in plain.get("attributes", [])},
                             tuple(form_of(argument["term"]) for argument in plain.get("arguments", [])),
                             plain.get("dialect"))


def _present(**contents: Any) -> dict[str, Any]:
    """`contents` without what is absent or empty."""
    return {key: value for key, value in contents.items() if value is not None and value != []}


def _once(members: list[dict[str, Any]], what: str) -> None:
    """Refuses a list of a schema's members that names one twice: a schema's lists are in declaration order, so
    nothing but this keeps their names distinct."""
    names = [member["name"] for member in members]
    for name in names:
        if names.count(name) > 1:
            raise ValueError(f"{what} {name!r} is listed twice")


# --- Schemas as states: what each kind writes, and how it is built from what is read ---

def _linked(schema: Any) -> Any:
    """A schema a link targets: one of any kind, a relation included."""
    if not isinstance(schema, (*Schemas._KINDS, Schemas.OfRelation.Data)):
        raise TypeError(f"not a schema: {schema!r}")
    return schema


def _typed(members: Any) -> list[Entry]:
    """Properties, branches or parts, as entries linking their types."""
    return [Entry({"type": _linked(m.type)}, {"name": m.name, "description": m.description}) for m in members]


def _read(schema: Any) -> State:
    """A schema's state: its properties in its meta-schema's terms, and its lists as entries."""
    values: dict[str, Any] = {"name": schema.name, "description": schema.description}
    entries: dict[str, list[Entry]] = {}
    if isinstance(schema, Schemas.OfParameter.Data):
        entries["typing"] = [] if schema.type is None else [Entry({"type": _linked(schema.type)})]
        return State({k: v for k, v in values.items() if v is not None}, entries)
    entries["parameters"] = [Entry({"parameter": p}) for p in schema.parameters.values()]
    if not isinstance(schema, Schemas.OfRelation.Data):
        entries["specializes"] = [Entry({"general": _linked(e.general)}, {"description": e.description})
                                  for e in schema.specializes]
    if isinstance(schema, Schemas.OfNative.Data):
        if not isinstance(schema.token, Schemas.OfNative.Token):
            raise TypeError(f"unsupported native type {schema.token!r}")
        widths = (("bits", schema.bits), ("bytes", schema.bytes))
        terms = {slot: form_plain(width) for slot, width in widths if Schemas.Form.is_term(width)}
        values.update(format=schema.token.format, token=schema.token.name, terms=terms or None,
                      **{slot: None if Schemas.Form.is_term(width) else width for slot, width in widths})
    elif isinstance(schema, Schemas.OfObject.Data):
        values.update(singleton=schema.singleton, ref=schema.ref or None)
        entries["properties"] = _typed(schema.properties.values())
        entries["adjacencies"] = [Entry({"relation": _linked(a.relation)}, {"name": name, "me": a.me, "description": a.description})
                                  for name, a in schema.adjacencies.items()]
    elif isinstance(schema, Schemas.OfRelation.Data):
        entries["links"] = [Entry(properties={"name": link}) for link in schema.links]
        entries["properties"] = _typed(schema.properties.values())
        entries["uniques"] = [Entry(properties={"clause": _present(names=[{"name": n} for n in sorted(unique)])})
                              for unique in schema.uniques]
    elif isinstance(schema, Schemas.OfUnion.Data):
        values["flat"] = schema.flat or None
        entries["branches"] = _typed(schema.branches)
    elif isinstance(schema, Schemas.OfIntersection.Data):
        values["flat"] = schema.flat or None
        entries["parts"] = _typed(schema.parts)
    elif isinstance(schema, Schemas.OfApply.Data):
        entries["of"] = [] if schema.of is None else [Entry({"of": _linked(schema.of)})]
        entries["arguments"] = [Entry(properties={"name": name, "term": form_plain(value)} if Schemas.Form.is_term(value)
                                      else {"name": name, "value": native_plain(value, f"argument {name!r}")})
                                for name, value in schema.arguments.items()]
    return State({k: v for k, v in values.items() if v is not None}, entries)


def _members(entries: list[Entry], data: type, what: str) -> list[Any]:
    """Properties, branches or parts (`what`), as elements of `data`'s kind."""
    _once([e.properties for e in entries], what)
    return [data(e.properties["name"], e.links["type"], e.properties.get("description")) for e in entries]


def _assign(schema: Any, state: State) -> Any:
    """Writes `state` into `schema`, a schema of its kind, and returns it. What specializes it is kept: the specific
    types hold it."""
    values, entries = state.values, state.entries
    schema.name, schema.description = values.get("name"), values.get("description")
    if isinstance(schema, Schemas.OfParameter.Data):
        schema.type = next((e.links["type"] for e in entries.get("typing", [])), None)
        return schema
    parameters = [e.links["parameter"] for e in entries.get("parameters", [])]
    _once([{"name": p.name} for p in parameters], "parameter")
    schema.parameters = {p.name: p for p in parameters}
    if isinstance(schema, Schemas.OfRelation.Data):
        links = entries.get("links", [])
        _once([e.properties for e in links], "link")
        schema.links = tuple(e.properties["name"] for e in links)
        schema.properties = {p.name: p for p in _members(entries.get("properties", []), Schemas.OfProperty.Data, "property")}
        schema.uniques = tuple(frozenset(n["name"] for n in e.properties["clause"].get("names", []))
                               for e in entries.get("uniques", []))
        return schema
    schema.specializes = _specializations(schema, entries.get("specializes", []))
    if isinstance(schema, Schemas.OfNative.Data):
        schema.token = Schemas.OfNative.Token(values["format"], values["token"])
        terms = values.get("terms", {})
        schema.bits, schema.bytes = (form_of(terms[slot]) if slot in terms else values.get(slot)
                                     for slot in ("bits", "bytes"))
    elif isinstance(schema, Schemas.OfObject.Data):
        schema.singleton, schema.ref = values.get("singleton"), values.get("ref", False)
        schema.properties = {p.name: p for p in _members(entries.get("properties", []), Schemas.OfProperty.Data, "property")}
        adjacencies = entries.get("adjacencies", [])
        _once([e.properties for e in adjacencies], "adjacency")
        schema.adjacencies = {e.properties["name"]: Schemas.OfAdjacency.Data(
            e.properties["name"], e.links["relation"], e.properties["me"], e.properties.get("description"))
            for e in adjacencies}
    elif isinstance(schema, Schemas.OfUnion.Data):
        schema.flat = values.get("flat", False)
        schema.branches = tuple(_members(entries.get("branches", []), Schemas.OfUnion.Branch, "branch"))
    elif isinstance(schema, Schemas.OfIntersection.Data):
        schema.flat = values.get("flat", False)
        schema.parts = tuple(_members(entries.get("parts", []), Schemas.OfIntersection.Part, "part"))
    elif isinstance(schema, Schemas.OfApply.Data):
        schema.of = next((e.links["of"] for e in entries.get("of", [])), None)
        arguments = entries.get("arguments", [])
        _once([e.properties for e in arguments], "argument")
        schema.arguments = {e.properties["name"]: form_of(e.properties["term"]) if "term" in e.properties
                            else native_of(e.properties["value"]) for e in arguments}
    return Schemas._join(schema)


def _specializations(schema: Any, entries: list[Entry]) -> tuple[Any, ...]:
    """A type's `Specializes` entries from what is read: one it holds already is kept, so that rewriting a type leaves
    each entry once at the general end, and one no longer read leaves the general end too."""
    held = list(schema.specializes)
    kept = []
    for e in entries:
        same = next((x for x in held if x.general is e.links["general"] and x.description == e.properties.get("description")), None)
        if same is not None:
            held.remove(same)
        kept.append(same or Schemas.Specializes.Data(schema, e.links["general"], e.properties.get("description")))
    for gone in held:
        gone.general.specialized_by = tuple(x for x in gone.general.specialized_by if x is not gone)
    return tuple(kept)


_BLANK: dict[Schemas.OfObject.Data, Callable[[], Any]] = {
    Schemas.OfNative.Schema: Schemas.OfNative.Data, Schemas.OfObject.Schema: Schemas.OfObject.Data,  # type: ignore[attr-defined]
    Schemas.OfName.Schema: Schemas.OfName.Data, Schemas.OfUnion.Schema: Schemas.OfUnion.Data,  # type: ignore[attr-defined]
    Schemas.OfIntersection.Schema: Schemas.OfIntersection.Data, Schemas.OfApply.Schema: Schemas.OfApply.Data,  # type: ignore[attr-defined]
    Schemas.OfRelation.Schema: Schemas.OfRelation.Data, Schemas.OfParameter.Schema: Schemas.OfParameter.Data}  # type: ignore[attr-defined]


def _module_state(module: Any) -> State:
    return State({k: v for k, v in (("name", module.name), ("description", module.description)) if v is not None},
                 {"defines": [Entry({"schema": _linked(d.schema)}, {"name": d.name})
                              for d in sorted(module.definitions, key=lambda d: d.name)]})  # as they are written


def _module(state: State, module: Any = None) -> Any:
    """A module from what is read, refusing a name defined twice or a schema defined under a name not its own."""
    module = Schemas.OfModule.Data() if module is None else module
    module.name, module.description = state.values.get("name"), state.values.get("description")
    module.definitions = tuple(Schemas.OfModule.Definition(module, e.properties["name"], e.links["schema"])
                               for e in state.entries.get("defines", []))
    problems = module.validate()
    if problems:
        raise ValueError(f"the module {problems[0]}")
    return module


_BINDINGS = {meta.name: Bindings.Binding(meta, _read, lambda state, blank=blank: _assign(blank(), state), _assign,
                                         implied=Schemas._IMPLIED[meta.name])
             for meta, blank in _BLANK.items()}
_BINDINGS[Schemas.OfModule.Schema.name] = Bindings.Binding(  # type: ignore[attr-defined]
    Schemas.OfModule.Schema, _module_state, _module, lambda module, state: _module(state, module))  # type: ignore[attr-defined]


def _accept(schema: Any, visitor: Any) -> None:
    """Writes a schema into `visitor`, as a reference object of its kind's meta-schema."""
    Bindings.accept(_BINDINGS[schema.schema_name()], schema, visitor)


Schemas._REFLECTION["accept"] = _accept


# --- The store of schemas ---


def _referred(schema: Any) -> Iterator[Any]:
    """The types and relations a schema refers to directly."""
    for parameter in schema.parameters.values():
        if parameter.type is not None:
            yield parameter.type
    yield from (entry.general for entry in getattr(schema, "specializes", ()))
    if isinstance(schema, (Schemas.OfObject.Data, Schemas.OfRelation.Data)):
        yield from (p.type for p in schema.properties.values())
    if isinstance(schema, Schemas.OfObject.Data):
        yield from (a.relation for a in schema.adjacencies.values())
    elif isinstance(schema, Schemas.OfUnion.Data):
        yield from (b.type for b in schema.branches)
    elif isinstance(schema, Schemas.OfIntersection.Data):
        yield from (p.type for p in schema.parts)
    elif isinstance(schema, Schemas.OfApply.Data):
        yield schema.of


def _named(roots: list[Any]) -> list[Any]:
    """The named schemas reachable from `roots`, through the types and relations they refer to, in name order."""
    seen: set[int] = set()
    found: list[Any] = []
    pending = list(roots)
    while pending:
        schema = pending.pop(0)
        if id(schema) in seen:
            continue
        seen.add(id(schema))
        if schema.name is not None:
            found.append(schema)
        pending.extend(_referred(schema))
    return sorted(found, key=lambda schema: schema.name)


class OfStore(Bindings.OfStore):
    """A store whose objects are schemas: the meta-schemas and meta-relations, schema data built by their bindings, the
    schemas `store` registers as extents, and references a snapshot does not hold resolved by name in `store`."""

    def __init__(self, store: Stores.Store):
        super().__init__([(binding.schema, lambda instance=None, b=binding: Bindings.Builder(b, instance))
                          for binding in _BINDINGS.values()], Schemas.META_RELATIONS)
        self.store = store

    @property
    def schemas(self) -> list[Any]:
        """The schemas, read from the store's registry when asked, so that a schema registered later is among them."""
        return _named([self.store.registered(name) for name in self.store.names()])

    def extent(self, name: str) -> tuple[Any, ...]:
        self.schema(name)
        return tuple(schema for schema in self.schemas if schema.schema_name() == name)

    def member(self, instance: Any, name: str) -> Any:
        return Validators.properties_of(instance).get(name)

    def outside(self, symbol: str) -> Any:
        """The schema `store` registers under the name `symbol`, which a snapshot refers to without holding it; None
        when it registers none."""
        return self.store.registered(symbol) if symbol in self.store.names() else None

    def within(self, root: Any, value: Any) -> bool:
        """Whether a snapshot of `root` holds `value`: a module holds its schemas and the unnamed schemas and parameters
        they refer to, and a schema itself and those; another named schema is referred to by name."""
        held = [d.schema for d in root.definitions] if isinstance(root, Schemas.OfModule.Data) else [root]
        return value.symbol() is None or any(value is schema for schema in held)


def of(store: Stores.Store) -> OfStore:
    """A store whose objects are schemas, resolving names among those `store` registers."""
    return OfStore(store)

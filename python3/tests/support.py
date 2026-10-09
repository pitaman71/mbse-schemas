"""Shared helpers for the test notebooks. Each notebook runs in its own kernel and makes its own stores."""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from mbse.Schemas.Framework import Plain, Proxies, Reachable, Schemas


@contextmanager
def raises(*errors: type[BaseException], match: str | None = None) -> Iterator[None]:
    """Asserts that the block raises one of `errors`, optionally with `match` in the message."""
    try:
        yield
    except errors as error:
        if match is not None and match not in str(error):
            raise AssertionError(f"expected {match!r} in {str(error)!r}") from error
        return
    raise AssertionError(f"expected one of {[e.__name__ for e in errors]}")


def floats(plain: Any) -> Any:
    """Plain data with each `Number` (a non-integer as JSON or YAML wrote it) as the float it reads as, so that what a
    text encoding read compares with what Plain wrote."""
    if isinstance(plain, Plain.Number):
        return float(plain)
    if isinstance(plain, list):
        return [floats(item) for item in plain]
    if isinstance(plain, dict):
        return {key: floats(item) for key, item in plain.items()}
    return plain


def text(name: str, native: type = str):
    """Property Spec for a native-typed property."""
    return lambda prop: prop.name(name).of(Schemas.OfNative.Data(native))


def set_property(visitor: Any, name: str, value: Any) -> None:
    """Writes a native property through the visitor protocols (works for property names the DSL cannot reach)."""
    visitor.property(name, lambda p: p.value(lambda a: a.as_native(lambda n: n.set(value))))


def get_property(visitor: Any, name: str) -> Any:
    """Reads a native property through the visitor protocols."""
    found: list[Any] = []
    visitor.property(name, lambda p: p.value(lambda a: a.as_native(lambda n: found.append(n.get()))))
    return found[0]


def entries(schema: Any, obj: Any, adjacency: str) -> list[dict[str, Any]]:
    """An object's entries with references resolved to objects, read from a Reachable snapshot (symbols follow
    `Reachable.of` order)."""
    graph = Plain.ToPlain(Proxies.store_of(obj)).Reachable(schema, obj)
    objects = Reachable.of(obj)

    def resolve(value: Any) -> Any:
        return objects[int(value["$ref"][1:])] if isinstance(value, dict) else value

    return [{k: resolve(v) for k, v in e.items()} for e in graph["objects"][graph["root"]].get(adjacency, [])]


def is_adjacency(value: Any) -> bool:
    """Whether a snapshot's list is an adjacency: each of its entries links something, while a list a property holds
    never has a reference at its top level."""
    return isinstance(value, list) and bool(value) and all(
        isinstance(e, dict) and any(isinstance(v, dict) and "$ref" in v for v in e.values()) for e in value)


def same_graph(a: dict, b: dict) -> bool:
    """Snapshot equality up to symbol numbering and entry order. Objects are identified by their own property values,
    which must be distinct within each graph, and value objects by their owner's and the path to them."""

    def content(value: Any) -> Any:
        """A value without the symbols and entries in it."""
        if isinstance(value, dict):
            return sorted((k, content(v)) for k, v in value.items() if k != "$id" and not is_adjacency(v))
        if isinstance(value, list):
            return [content(v) for v in value]
        return value

    def canonical(graph: dict) -> tuple:
        objects = graph["objects"]
        labels = {s: repr(content(o)) for s, o in objects.items()}
        assert len(set(labels.values())) == len(labels), "objects must have distinct property values"
        holders: list[tuple[str, dict]] = []  # every object and value object, by label

        def visit(label: str, value: Any) -> None:
            if isinstance(value, list):
                for i, item in enumerate(value):
                    visit(f"{label}[{i}]", item)
            elif isinstance(value, dict):
                holders.append((label, value))
                if "$id" in value:
                    labels[value["$id"]] = label
                for key, item in value.items():
                    if key != "$schema" and not is_adjacency(item):
                        visit(f"{label}.{key}", item)

        for symbol, obj in objects.items():
            visit(labels[symbol], obj)

        def entry(e: dict) -> str:
            return repr(sorted((k, labels[v["$ref"]] if isinstance(v, dict) and "$ref" in v else v) for k, v in e.items()))

        return labels[graph["root"]], {
            label: {k: sorted(map(entry, v)) for k, v in mapping.items() if is_adjacency(v)} for label, mapping in holders
        }

    return canonical(a) == canonical(b)


class Fake:
    """A minimal hand-written `Visitors.Visitable`, independent of Proxies.

    `values` maps property names to native values. `adjacencies` maps adjacency names to lists of entries; an entry
    maps link names to `Fake` objects and property names to native values. Nothing is checked against a schema, so
    fakes can express data that proxies would never produce.
    """

    def __init__(self, schema_name: str, values: dict | None = None, adjacencies: dict | None = None,
                 identity: Any = None):
        self._schema_name = schema_name
        self.values = dict(values or {})
        self.adjacencies = {k: list(v) for k, v in (adjacencies or {}).items()}
        self._identity = identity

    def identity(self) -> Any:
        return id(self) if self._identity is None else self._identity

    def schema_name(self) -> str:
        return self._schema_name

    def owner(self) -> Any:
        return None

    def accept(self, visitor: Any) -> None:
        for name, value in self.values.items():
            set_property(visitor, name, value)
        for name, items in self.adjacencies.items():
            for item in items:
                visitor.adjacency(name, lambda a, item=item: a.add(lambda e: _write(e, item)))


def _write(entry: Any, item: dict) -> None:
    for key, value in item.items():
        if isinstance(value, Fake):
            entry.link(key, lambda k, value=value: k.set(value))
        else:
            set_property(entry, key, value)


def protocol_methods(protocol: type) -> dict[str, inspect.Signature]:
    """Public methods declared by a `typing.Protocol`, with their signatures."""
    return {
        name: inspect.signature(member)
        for name, member in vars(protocol).items()
        if callable(member) and not name.startswith("_")
    }


def conformance_problems(implementation: type, protocol: type) -> list[str]:
    """Methods of `protocol` that `implementation` lacks, or declares with a different number of parameters."""
    problems = []
    for name, expected in protocol_methods(protocol).items():
        member = getattr(implementation, name, None)
        if not callable(member):
            problems.append(f"{implementation.__name__} lacks {protocol.__name__}.{name}")
            continue
        actual = inspect.signature(member)
        if len(actual.parameters) != len(expected.parameters):
            problems.append(
                f"{implementation.__name__}.{name}{actual} does not match {protocol.__name__}.{name}{expected}"
            )
    return problems


def instance_problems(instance: Any, protocol: type) -> list[str]:
    """The conformance check on a live instance: catches instance attributes that shadow protocol methods."""
    return [
        f"{type(instance).__name__} instance: {protocol.__name__}.{name} is not callable"
        for name in protocol_methods(protocol)
        if not callable(getattr(instance, name, None))
    ]

"""Modules: named sets of schemas, written and read as snapshots.

A module is a `Schemas.OfModule`, a reference object that defines schemas, each under its own name
(`Schemas.Defines(module, name, schema)`). Every schema is a reference object of its kind's meta-schema, and every
reference to a schema is a link, so a module is written as an object snapshot in a store of schemas
(`Reflection.of(store)`): it holds the schemas the module defines, each under its name, and the unnamed schemas and
parameters they refer to, under symbols of their own; a named schema the module does not define is referred to by name,
and read back from `store`:

    text = JSON.ToJSON(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, Modules.module([Contact, Phone]))
    schemas = Modules.schemas(JSON.FromJSON(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, text))

`write(store, schemas)` and `read(store, plain)` do the same through plain data. A term (where a width or an argument
stands) is written as its neutral form, `Schemas.Form`, and read back as one; `make`, given to `read`, makes a
dialect's term of each form instead.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from . import Plain, Reflection, Schemas, Stores

__all__ = ["module", "schemas", "write", "read"]


def module(schemas: Iterable[Any], name: str | None = None) -> Any:
    """A module defining `schemas`, each under its own name."""
    schemas = list(schemas)
    if any(getattr(schema, "name", None) is None for schema in schemas):
        raise ValueError("a module holds named schemas; name each with its builder's .name()")
    builder = Schemas.OfModule.Builder().defines(*[lambda d, s=s: d.name(s.name).schema(s) for s in schemas])
    return (builder if name is None else builder.name(name)).create()


def schemas(module: Any) -> dict[str, Any]:
    """The schemas `module` defines, by name."""
    return {definition.name: definition.schema for definition in module.definitions}


def write(store: Stores.Store, schemas: Iterable[Any]) -> Plain.PlainData:
    """The snapshot of a module holding `schemas`, referring by name to the named schemas it does not hold."""
    return Plain.ToPlain(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, module(schemas))  # type: ignore[attr-defined]


Make = Callable[[Any], Any]
"""Makes a dialect's term of a form read back."""


def read(store: Stores.Store, plain: Plain.PlainData, make: Make | None = None) -> dict[str, Any]:
    """The schemas a module's snapshot holds, by name, a name it does not hold resolved among those `store` registers;
    terms read as forms, or made by `make`."""
    module = Plain.FromPlain(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, plain)  # type: ignore[attr-defined]
    if make is not None:
        _make(module, make)
    return schemas(module)


def _make(module: Any, make: Make) -> None:
    """Makes a term of each form the module's schemas, and the unnamed ones they refer to, hold."""
    seen: set[int] = set()
    defined = [definition.schema for definition in module.definitions]
    pending = list(defined)
    while pending:
        schema = pending.pop(0)
        if id(schema) in seen or (schema.name is not None and all(schema is not s for s in defined)):
            continue
        seen.add(id(schema))
        if isinstance(schema, Schemas.OfNative.Data):
            schema.bits, schema.bytes = (make(w) if isinstance(w, Schemas.Form.Data) else w for w in (schema.bits, schema.bytes))
        elif isinstance(schema, Schemas.OfApply.Data):
            schema.arguments = {k: make(v) if isinstance(v, Schemas.Form.Data) else v for k, v in schema.arguments.items()}
        pending.extend(Reflection._referred(schema))

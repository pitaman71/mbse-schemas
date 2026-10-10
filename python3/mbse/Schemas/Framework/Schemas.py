"""Schemas: schema elements and their builders.

For each schema element `OfX`, `Schemas.OfX.Data` captures a schema and `Schemas.OfX.Builder` builds one. Builders
take an optional source instance, keep shallow copies of its data, are fluent, and are finalized by `create()`,
`clone()` or `update()`; none validate. Arguments describing a sub-structure are `Spec`s: a direct value, or a
callable that takes and returns the corresponding builder.

`validate()` on each `Data` returns a list of problems and runs only when the caller asks.

Every kind of schema may have a `name`, set by its builder's `.name('crm.Contact')`: identifiers separated by dots, the
part before the last dot its namespace. A named schema is referred to by its name wherever it is written (a module, a
predicate's symbols), and a store registers it under that name; an unnamed one is written inline.

Every kind of schema may declare `parameters` (`OfParameter`), variables determined where the schema is referred to:
`OfApply` applies a parametric schema to arguments. Where a literal width stands, a term may stand instead:
an expression term, such as mbse-expressions', or its neutral `Form`, which may refer to parameters.
"""

from __future__ import annotations

import base64
import binascii
import copy
import dataclasses
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Generic, TypeVar

from .Errors import DecodeError
from .Visitors import Native, Number

__all__ = [
    "Type",
    "OfName",
    "Specializes",
    "supertypes",
    "subtypes",
    "properties",
    "OfNative",
    "OfProperty",
    "OfObject",
    "OfAdjacency",
    "OfRelation",
    "OfUnion",
    "OfIntersection",
    "OfParameter",
    "OfApply",
    "OfModule",
    "Form",
    "Evaluate",
    "structure",
    "equivalent",
]

NATIVE_TYPES: tuple[type[Native], ...] = (int, float, str, bool, bytes)

D = TypeVar("D")


def _copy(value: Any) -> Any:
    """Shallow-copies the builder's own containers; references to other schemas are kept, never copied."""
    return copy.copy(value) if isinstance(value, (dict, list, set)) else value


class _Builder(Generic[D]):
    """Shared builder mechanics. Subclasses set `_data` and add fluent accessors that edit `self._fields`."""

    _data: ClassVar[type]

    def __init__(self, instance: D | None = None):
        self._source = instance
        self._fields: dict[str, Any] = (
            {} if instance is None else {f.name: _copy(getattr(instance, f.name)) for f in dataclasses.fields(instance)}
        )

    def _final(self) -> dict[str, Any]:
        return {name: _copy(value) for name, value in self._fields.items()}

    def create(self) -> D:
        """Returns a new `Data`. Only valid without a source instance."""
        if self._source is not None:
            raise ValueError("create() is only valid without a source instance; use clone() or update()")
        return self._data(**self._final())

    def clone(self) -> D:
        """Returns a new `Data`, leaving the source instance untouched. Only valid with a source instance."""
        if self._source is None:
            raise ValueError("clone() is only valid with a source instance")
        return self._data(**self._final())

    def update(self) -> D:
        """Writes the builder state back into the source instance and returns it. Only valid with a source instance."""
        if self._source is None:
            raise ValueError("update() is only valid with a source instance")
        for name, value in self._final().items():
            setattr(self._source, name, value)
        return self._source

    def description(self, text: str) -> Any:
        """What the element is for, in prose: documentation, which no validation or comparison of data reads."""
        self._fields["description"] = text
        return self


class _NamedBuilder(_Builder[D]):
    """A builder of a kind of schema, which may be named."""

    def name(self, name: str) -> Any:
        """The schema's name: identifiers separated by dots, e.g. `'crm.Contact'`."""
        self._fields["name"] = name
        return self

    def parameters(self, *specs: OfParameter.Spec) -> Any:
        """Parameters the schema declares, in order, e.g. `.parameters(lambda p: p.name('n').of(...))`."""
        parameters = self._fields.setdefault("parameters", {})
        for spec in specs:
            parameter = _resolve(spec, _ParameterData, _ParameterBuilder)
            parameters[parameter.name] = parameter
        return self


class _TypeBuilder(_NamedBuilder[D]):
    """A builder of a type, which may state what it specializes and what specializes it: entries of `Specializes`,
    held by both types they link once the builder is finalized."""

    def specializes(self, *specs: Callable[[_SpecializationBuilder], _SpecializationBuilder]) -> Any:
        """Every value of this type is of each `general`: `.specializes(lambda e: e.general(Shape))`."""
        self._fields["specializes"] = (*self._fields.get("specializes", ()),
                                       *(_resolve(spec, _SpecializationData, _SpecializationBuilder) for spec in specs))
        return self

    def specialized_by(self, *specs: Callable[[_SpecializationBuilder], _SpecializationBuilder]) -> Any:
        """Every value of each `specific` is of this type: `.specialized_by(lambda e: e.specific(Circle))`."""
        self._fields["specialized_by"] = (*self._fields.get("specialized_by", ()),
                                          *(_resolve(spec, _SpecializationData, _SpecializationBuilder) for spec in specs))
        return self

    def create(self) -> D:
        return _join(super().create())

    def clone(self) -> D:
        return _join(super().clone())

    def update(self) -> D:
        return _join(super().update())


_DOTTED = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*\Z")


def _name_problems(name: Any) -> list[str]:
    """A schema's name, when it has one, is identifiers separated by dots."""
    if name is None or (isinstance(name, str) and _DOTTED.match(name)):
        return []
    return [f"name {name!r} is not identifiers separated by dots, e.g. 'crm.Contact'"]


def _description_problems(description: Any, where: str = "") -> list[str]:
    """An element's description, when it has one, is text."""
    if description is None or isinstance(description, str):
        return []
    return [f"{where}a description is text, got {type(description).__name__}"]


def _reserved(names: Any) -> list[str]:
    """Problems with names that start with `$`, which the wire format keeps for its own markers (`$ref`, `$schema`,
    `$id`)."""
    return [f"name {name!r} is reserved: names starting with '$' belong to the wire format"
            for name in names if isinstance(name, str) and name.startswith("$")]


_REFLECTION: dict[str, Any] = {"accept": None}
"""Filled by `Reflection`, which writes a schema in its module form, so that this module need not import `Modules`."""


class _Reflected:
    """A schema as an object predicates match (see `Reflection`): a reference object, identified by itself, whose schema
    is its kind's meta-schema."""

    def identity(self) -> int:
        return id(self)

    def symbol(self) -> str | None:
        """A named schema's symbol, in a snapshot, is its name; an unnamed one is given a symbol."""
        return self.name  # type: ignore[attr-defined]

    def schema_name(self) -> str:
        return _KIND_NAMES[type(self)]

    def owner(self) -> None:
        return None

    def accept(self, visitor: Any) -> None:
        _REFLECTION["accept"](self, visitor)


def _resolve(spec: Any, data: type, builder: Callable[[], Any]) -> Any:
    """Resolves a `Spec`: an instance of `data` is used as is; a callable is given a new builder and must return it."""
    if isinstance(spec, data):
        return spec
    if isinstance(spec, type):
        raise TypeError(f"a class is not a Spec here; for a native type use OfNative.Data({spec.__name__})")
    if callable(spec):
        built = spec(builder())
        if built is None or not callable(getattr(built, "create", None)):
            raise TypeError(f"a Spec callable must return its builder, got {built!r}")
        return built.create()
    raise TypeError(f"expected a schema or a callable taking its builder, got {spec!r}")


# --- Terms: expressions where a literal may stand ---


@dataclass(frozen=True)
class _Form:
    """A term's structure, in the neutral form mbse-expressions' terms give (`term.form()`): its `kind`, its native
    `attributes` by name, its ordered `arguments`, each a form, and the `dialect` it is read in, given at its root.
    A form is itself a term, which a module writes and reads back without knowing its dialect."""

    kind: str = ""
    attributes: Mapping[str, Native] = field(default_factory=dict)
    arguments: tuple[Any, ...] = ()
    dialect: str | None = None

    @staticmethod
    def of(term: Any) -> _Form:
        """The form of a term: a form as it is, or the form of a term of a dialect (`term.form()`, whose arguments
        are terms, and `term.dialect().name()`), its arguments' forms within it."""
        if isinstance(term, _Form):
            return term
        if not _is_term(term):
            raise TypeError(f"not a term: {term!r}")
        form = term.form()
        return _Form(form.kind, dict(form.attributes), tuple(_Form._of_argument(a) for a in form.arguments),
                     term.dialect().name())

    @staticmethod
    def _of_argument(term: Any) -> _Form:
        form = _Form.of(term)
        return dataclasses.replace(form, dialect=None) if not isinstance(term, _Form) else form

    def validate(self) -> list[str]:
        problems = [] if isinstance(self.kind, str) and self.kind else [f"a term needs a kind, got {self.kind!r}"]
        if self.dialect is not None and not isinstance(self.dialect, str):
            problems.append(f"a term's dialect is a name, got {self.dialect!r}")
        problems += [f"attribute {name!r} is not a native value: {value!r}" for name, value in self.attributes.items()
                     if type(value) not in NATIVE_TYPES]
        for i, argument in enumerate(self.arguments):
            problems += ([f"argument {i}: {p}" for p in argument.validate()] if isinstance(argument, _Form)
                         else [f"argument {i} is not a term: {argument!r}"])
        return problems


def _is_term(value: Any) -> bool:
    """Whether `value` is a term: a form, or anything with a `form()` and a `dialect()`, as mbse-expressions' terms."""
    return isinstance(value, _Form) or (callable(getattr(value, "form", None)) and callable(getattr(value, "dialect", None)))


def _term_problems(value: Any, what: str) -> list[str]:
    """Problems with a form standing for `what`; a term of a dialect is that dialect's to check."""
    return [f"{what}: {p}" for p in value.validate()] if isinstance(value, _Form) else []


class Form:
    """The neutral form of a term. `Form(kind, attributes, arguments, dialect)`; `Form.of(term)` gives a term's."""

    Data = _Form
    of = staticmethod(_Form.of)
    is_term = staticmethod(_is_term)


# --- OfParameter: a variable a schema declares ---


@dataclass
class _ParameterData(_Reflected):
    """A parameter of the schema that declares it: a variable, named, of a type (None for any), determined where the
    schema is referred to (`OfApply`) and referred to within it by name, as a variable is. It is a reference object of
    `OfParameter.Schema`, as KerML's Feature is, so that its type is a link where it has one."""

    name: str = ""
    type: Any = None  # Type
    description: str | None = None

    def symbol(self) -> None:
        """A parameter's name is not a schema's: a snapshot gives it a symbol."""
        return None


class _ParameterBuilder(_Builder[_ParameterData]):
    _data = _ParameterData

    def name(self, name: str) -> _ParameterBuilder:
        self._fields["name"] = name
        return self

    def of(self, type: Type) -> _ParameterBuilder:
        """The type, given as itself: a named schema, or an inline one built by its kind's builder."""
        self._fields["type"] = _type(type)
        return self


class OfParameter:
    Data = _ParameterData
    Builder = _ParameterBuilder
    Spec = _ParameterData | Callable[[_ParameterBuilder], _ParameterBuilder]


def _parameter_problems(parameters: dict[str, _ParameterData]) -> list[str]:
    problems = _reserved(parameters)
    for name, parameter in parameters.items():
        typed = [] if parameter.type is None else _validate(parameter.type)
        problems += [f"parameter {name!r}: {p}" for p in typed + _description_problems(parameter.description)]
    return problems


# --- OfNative ---


BASIC, PYTHON3 = "basic", "python3"
_BASIC_NAMES = {bool: "bool", int: "int", float: "float", str: "str", bytes: "bytes"}


@dataclass(frozen=True)
class _Token:
    """A native type, named in a format: `basic`, the neutral vocabulary (`bool`, `int`, `float`, `str`, `bytes`), a
    language's (`python3`, `typescript5`, `ccpp`, ...), or any other."""

    format: str = BASIC
    name: str = ""

    def __str__(self) -> str:
        return f"the {self.format} type {self.name!r}"


@dataclass(frozen=True)
class _Plain(_Token):
    """The token of a name's values, held as plain data: a name gives them no type of its own."""

    def __str__(self) -> str:
        return f"the name {self.name!r}"


_HOSTS = {_Token(fmt, name): host for host, name in _BASIC_NAMES.items() for fmt in (BASIC, PYTHON3)}
"""The host types of the tokens this implementation reads: the `basic` ones, and its own format's."""


@dataclass(init=False)
class _NativeData(_Reflected):
    """A native type: a token, and optionally a width in bits or in bytes, an int or a term. A host type given in place
    of the token (`OfNative.Data(int)`) is shorthand for the `basic` token of the same name."""

    token: Any
    bits: Any  # int, a term, or None
    bytes: Any
    name: str | None
    description: str | None
    parameters: dict[str, _ParameterData]
    specializes: tuple[_SpecializationData, ...]
    specialized_by: tuple[_SpecializationData, ...]

    def __init__(self, token: Any = None, bits: Any = None, bytes: Any = None, name: str | None = None,
                 description: str | None = None, parameters: dict[str, _ParameterData] | None = None,
                 specializes: tuple[_SpecializationData, ...] = (), specialized_by: tuple[_SpecializationData, ...] = ()):
        self.token = _Token(BASIC, _BASIC_NAMES[token]) if isinstance(token, type) and token in _BASIC_NAMES else token
        self.bits, self.bytes, self.name, self.description = bits, bytes, name, description
        self.parameters = {} if parameters is None else parameters
        self.specializes, self.specialized_by = specializes, specialized_by

    @property
    def type(self) -> type[Native] | None:
        """The host type the token maps to, or None when this implementation cannot read the token."""
        return _HOSTS.get(self.token) if isinstance(self.token, _Token) else None

    def host(self) -> type[Native]:
        """The host type the token maps to; raises TypeError when this implementation cannot read the token."""
        if self.type is None:
            raise TypeError(f"{self.token} has no type in this implementation")
        return self.type

    def validate(self) -> list[str]:
        problems = _name_problems(self.name) + _description_problems(self.description) + _parameter_problems(self.parameters)
        if not isinstance(self.token, _Token):
            problems.append(f"unsupported native type {self.token!r}")
        elif not (isinstance(self.token.format, str) and self.token.format and isinstance(self.token.name, str)
                  and self.token.name):
            problems.append("a token needs a format and a name")
        elif self.token.format in (BASIC, PYTHON3) and self.type is None:  # python3: the basic types, by Python's names
            problems.append(f"{self.token.format} has no type {self.token.name!r}")
        for unit, width in (("bits", self.bits), ("bytes", self.bytes)):
            if _is_term(width):
                problems += _term_problems(width, f"a width in {unit}")
            elif width is not None and (type(width) is not int or width < 1):
                problems.append(f"a width in {unit} must be a positive int or a term, got {width!r}")
        if self.bits is not None and self.bytes is not None:
            problems.append("a width is in bits or in bytes, not both")
        return problems + _type_problems(self)

    def to_plain(self, value: Native) -> Any:
        """Converts a native value to plain data that every text encoding can hold: `bytes` become base64 text, and
        non-finite floats become the strings 'NaN', 'Infinity' and '-Infinity'. A value of a token this implementation
        cannot read is plain data already, written as it is."""
        if self.type is None:
            if not is_plain(value):
                raise TypeError(f"{self.token} has no type in this implementation, so its value is plain data, "
                                f"got {type(value).__name__}")
            return value
        host = self.type
        if type(value) is not host:
            raise TypeError(f"expected {host.__name__}, got {type(value).__name__}")
        if isinstance(value, bytes):
            return base64.b64encode(value).decode("ascii")
        if isinstance(value, float) and not math.isfinite(value):
            return "NaN" if math.isnan(value) else "Infinity" if value > 0 else "-Infinity"
        return value

    def from_plain(self, plain: object) -> Any:
        """Converts plain data back to a native value. Distinct native types are never coerced into each other; a
        float is read from a `Number` too. Plain data that does not hold such a value raises `Errors.DecodeError`. A
        token this implementation cannot read holds its plain data as it is (see `Visitors.Number`)."""
        if self.type is None:
            return plain
        host = self.type
        if host is bytes:
            if not isinstance(plain, str):
                raise DecodeError(f"expected base64 text for bytes, got {type(plain).__name__}")
            try:
                return base64.b64decode(plain, validate=True)
            except binascii.Error:
                raise DecodeError("invalid base64 text") from None
        if host is float and isinstance(plain, Number):
            return float(plain)
        if host is float and isinstance(plain, str):
            if plain not in _NON_FINITE:
                raise DecodeError(f"expected a float or one of {sorted(_NON_FINITE)}, got {plain!r}")
            return _NON_FINITE[plain]
        if type(plain) is not host:
            raise DecodeError(f"expected {host.__name__}, got {type(plain).__name__}")
        return plain


_NON_FINITE = {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}


def is_plain(value: Any) -> bool:
    """Whether `value` is plain data: None, a bool, an int, a float, a `Number`, a str, or a list or str-keyed dict of
    plain data."""
    if type(value) is list:
        return all(is_plain(item) for item in value)
    if type(value) is dict:
        return all(isinstance(key, str) and is_plain(item) for key, item in value.items())
    return value is None or type(value) in (bool, int, float, str, Number)


class _NativeBuilder(_TypeBuilder[_NativeData]):
    _data = _NativeData

    def type(self, native: type[Native]) -> _NativeBuilder:
        """A host type: shorthand for the `basic` token of the same name."""
        self._fields["token"] = _NativeData(native).token
        return self

    def token(self, format: str, name: str) -> _NativeBuilder:
        """A token in any format, e.g. `.token('ccpp', 'int32_t')`."""
        self._fields["token"] = _Token(format, name)
        return self

    def bits(self, width: Any) -> _NativeBuilder:
        """A width in bits: an int, or a term."""
        self._fields["bits"] = width
        return self

    def bytes(self, width: Any) -> _NativeBuilder:
        self._fields["bytes"] = width
        return self


class OfNative:
    """A native value. Conversion to and from the wire format is the responsibility of this element."""

    Data = _NativeData
    Builder = _NativeBuilder
    Token = _Token
    Spec = type | Callable[[_NativeBuilder], _NativeBuilder]

    @staticmethod
    def resolve(spec: OfNative.Spec) -> _NativeData:
        if isinstance(spec, type):
            return _NativeData(spec)
        return _resolve(spec, _NativeData, _NativeBuilder)


# --- OfProperty: a named property of an object or relation ---


@dataclass(eq=False)
class _PropertyData:
    name: str = ""
    type: Any = None  # Type
    description: str | None = None


class _PropertyBuilder(_Builder[_PropertyData]):
    _data = _PropertyData

    def name(self, name: str) -> _PropertyBuilder:
        self._fields["name"] = name
        return self

    def of(self, type: Type) -> _PropertyBuilder:
        """The type, given as itself: a named schema, or an inline one built by its kind's builder."""
        self._fields["type"] = _type(type)
        return self


class OfProperty:
    Data = _PropertyData
    Builder = _PropertyBuilder
    Spec = Callable[[_PropertyBuilder], _PropertyBuilder]


def _properties(fields: dict[str, Any], specs: tuple[OfProperty.Spec, ...]) -> None:
    properties = fields.setdefault("properties", {})
    for spec in specs:
        prop = _resolve(spec, _PropertyData, _PropertyBuilder)
        properties[prop.name] = prop


# --- OfRelation ---


@dataclass(eq=False)
class _RelationData(_Reflected):
    links: tuple[str, ...] = ()
    properties: dict[str, _PropertyData] = field(default_factory=dict)
    uniques: tuple[frozenset[str], ...] = ()
    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)

    def validate(self) -> list[str]:
        problems = (_name_problems(self.name) + _description_problems(self.description)
                    + _parameter_problems(self.parameters) + _reserved([*self.links, *self.properties]))
        if not self.links:
            problems.append("a relation needs at least one link")
        if len(set(self.links)) != len(self.links):
            problems.append(f"duplicate link names in {self.links}")
        clashes = set(self.links) & set(self.properties)
        if clashes:
            problems.append(f"names used as both link and property: {sorted(clashes)}")
        for unique in self.uniques:
            unknown = unique - set(self.links) - set(self.properties)
            if unknown:
                problems.append(f"unique({', '.join(sorted(unique))}) names unknown links or properties {sorted(unknown)}")
        for name, prop in self.properties.items():
            held = _entry_value_problems(prop.type) if len(self.links) > 1 else []  # one owner: written once
            problems += [f"property {name!r}: {p}" for p in _validate(prop.type) + _embedded_problems(prop.type)
                         + held + _description_problems(prop.description)]
        return problems

    @property
    def open(self) -> bool:
        """Whether the relation is open: it has no `unique` clause, so from each end its entries are a list, in the order
        added, equal entries kept; with one, they are a set."""
        return not self.uniques

    def keys(self, me: str) -> list[tuple[str, ...]]:
        """The keys of the entries seen from the link `me`, one per `unique(S)` clause in declaration order whose
        complement holds `me` and something else: that complement less `me`, in declaration order. `unique(S)` makes
        the links and properties outside `S` determine `S`, so from `me`'s end each key picks out one entry."""
        names = [*self.links, *self.properties]
        rests = [[name for name in names if name not in unique] for unique in self.uniques]
        return [tuple(name for name in rest if name != me) for rest in rests if me in rest and len(rest) > 1]

    def key(self, me: str) -> tuple[str, ...] | None:
        """The first of `keys(me)`, which an adjacency from `me` is indexed by (`at`); None when there is none."""
        keys = self.keys(me)
        return keys[0] if keys else None


def _entry_value_problems(schema: Any, seen: frozenset[int] = frozenset()) -> list[str]:
    """An entry property's value object has no adjacencies, where the entry links two objects or more: it is written
    under each, so its value objects would be too, and nothing could link them once. `seen` holds the schemas on the
    way, so that a schema that holds itself is checked once."""
    if id(schema) in seen:
        return []
    if isinstance(schema, _ObjectData) and schema.adjacencies:
        return ["a value object held by an entry cannot have adjacencies"]
    inner = seen | {id(schema)}
    return sorted({problem for member in _members_of(schema) for problem in _entry_value_problems(member, inner)})


class _RelationBuilder(_NamedBuilder[_RelationData]):
    _data = _RelationData

    def links(self, *names: str) -> _RelationBuilder:
        self._fields["links"] = tuple(names)
        return self

    def properties(self, *specs: OfProperty.Spec) -> _RelationBuilder:
        _properties(self._fields, specs)
        return self

    def unique(self, *names: str) -> _RelationBuilder:
        """Adds a `unique(S)` clause: the links and properties outside `S` determine `S`."""
        self._fields["uniques"] = (*self._fields.get("uniques", ()), frozenset(names))
        return self


class OfRelation:
    """A relationship between objects, with a named link per linked object. Relations have no caller-facing
    instance builder; entries are added through the adjacencies of the objects they link."""

    Data = _RelationData
    Builder = _RelationBuilder
    Spec = _RelationData | Callable[[_RelationBuilder], _RelationBuilder]

    @staticmethod
    def resolve(spec: OfRelation.Spec) -> _RelationData:
        return _resolve(spec, _RelationData, _RelationBuilder)


# --- OfAdjacency ---


@dataclass(eq=False)
class _AdjacencyData:
    name: str = ""
    relation: _RelationData | None = None
    me: str = ""
    description: str | None = None

    def validate(self) -> list[str]:
        problems = _description_problems(self.description, f"adjacency {self.name!r}: ")
        if problems:
            return problems
        if self.relation is None:
            return [f"adjacency {self.name!r} has no relation"]
        if self.me not in self.relation.links:
            return [f"adjacency {self.name!r}: {self.me!r} is not a link of its relation {self.relation.links}"]
        return []


class _AdjacencyBuilder(_Builder[_AdjacencyData]):
    _data = _AdjacencyData

    def name(self, name: str) -> _AdjacencyBuilder:
        """Name of the accessor on the object, e.g. 'addresses'."""
        self._fields["name"] = name
        return self

    def of(self, spec: OfRelation.Spec) -> _AdjacencyBuilder:
        self._fields["relation"] = OfRelation.resolve(spec)
        return self

    def me(self, link: str) -> _AdjacencyBuilder:
        """The link this object fills."""
        self._fields["me"] = link
        return self


class OfAdjacency:
    """Declares that an `OfObject` is adjacent to an `OfRelation` via a particular link."""

    Data = _AdjacencyData
    Builder = _AdjacencyBuilder
    Spec = Callable[[_AdjacencyBuilder], _AdjacencyBuilder]


# --- OfObject ---


_VALIDATING: set[int] = set()
"""The object schemas being validated, so that one that holds itself is validated once."""


@dataclass(eq=False)
class _ObjectData(_Reflected):
    properties: dict[str, _PropertyData] = field(default_factory=dict)
    adjacencies: dict[str, _AdjacencyData] = field(default_factory=dict)
    singleton: str | None = None
    ref: bool = False  # a reference object schema; otherwise a value object schema
    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)
    specializes: tuple[_SpecializationData, ...] = ()
    specialized_by: tuple[_SpecializationData, ...] = ()

    def validate(self) -> list[str]:
        """The schema's problems. A value object schema may hold itself, through a property or an entry: its problems
        are reported once, where it is first reached."""
        if id(self) in _VALIDATING:
            return []
        _VALIDATING.add(id(self))
        try:
            return self._problems()
        finally:
            _VALIDATING.discard(id(self))

    def _problems(self) -> list[str]:
        problems = (_name_problems(self.name) + _description_problems(self.description)
                    + _parameter_problems(self.parameters) + _reserved([*self.properties, *self.adjacencies]))
        if self.singleton is not None and not self.ref:
            problems.append("a singleton's schema must be a reference object schema")
        clashes = set(self.properties) & set(self.adjacencies)
        if clashes:
            problems.append(f"names used as both property and adjacency: {sorted(clashes)}")
        for name, prop in self.properties.items():
            problems += [f"property {name!r}: {p}" for p in _validate(prop.type) + _embedded_problems(prop.type)
                         + _description_problems(prop.description)]
        for adjacency in self.adjacencies.values():
            problems += adjacency.validate()
        return problems + _type_problems(self)


class _ObjectBuilder(_TypeBuilder[_ObjectData]):
    _data = _ObjectData

    def properties(self, *specs: OfProperty.Spec) -> _ObjectBuilder:
        _properties(self._fields, specs)
        return self

    def relations(self, *specs: OfAdjacency.Spec) -> _ObjectBuilder:
        adjacencies = self._fields.setdefault("adjacencies", {})
        for spec in specs:
            adjacency = _resolve(spec, _AdjacencyData, _AdjacencyBuilder)
            adjacencies[adjacency.name] = adjacency
        return self

    def singleton(self, name: str) -> _ObjectBuilder:
        """Declares a singleton global name: the one instance exists implicitly and is referenced by this name. A
        singleton is a reference object."""
        self._fields["singleton"] = name
        self._fields["ref"] = True
        return self

    def ref(self) -> _ObjectBuilder:
        """Marks a reference object schema: its objects stand on their own, reached through relations, and no property
        holds one. Without it, the schema describes value objects, which properties hold."""
        self._fields["ref"] = True
        return self


class OfObject:
    Data = _ObjectData
    Builder = _ObjectBuilder
    Spec = _ObjectData | Callable[[_ObjectBuilder], _ObjectBuilder]

    @staticmethod
    def resolve(spec: OfObject.Spec) -> _ObjectData:
        return _resolve(spec, _ObjectData, _ObjectBuilder)


# --- OfName, and Specializes: a name for a type, and what is stated about it ---


@dataclass(eq=False)
class _SpecializationData:
    """An entry of the relation `Specializes`: every value of `specific` is of `general`. KerML's Specialization, it is
    a statement about `specific`; one entry is held by both types, as `specializes` and `specialized_by`."""

    specific: Any = None  # Type
    general: Any = None  # Type
    description: str | None = None


class _SpecializationBuilder(_Builder[_SpecializationData]):
    _data = _SpecializationData

    def specific(self, type: Type) -> _SpecializationBuilder:
        """The type specialized by the other, given as itself."""
        self._fields["specific"] = _type(type)
        return self

    def general(self, type: Type) -> _SpecializationBuilder:
        """The type that specializes, given as itself."""
        self._fields["general"] = _type(type)
        return self


def _join(schema: Any) -> Any:
    """Makes a finalized type's `Specializes` entries its own and held at their far end too. An entry its builder added
    links it; one copied from the schema it was cloned from is restated for it where it is the specific type, which
    the statement is about, and dropped where it is the general one, a statement about another type."""
    for own, near, far, theirs, restate in (("specializes", "specific", "general", "specialized_by", True),
                                            ("specialized_by", "general", "specific", "specializes", False)):
        entries = []
        for entry in getattr(schema, own):
            if getattr(entry, near) is not schema:
                if getattr(entry, near) is not None and not restate:
                    continue
                entry = _SpecializationData(**{near: schema, far: getattr(entry, far)}, description=entry.description)
            other = getattr(entry, far)
            if isinstance(other, _KINDS) and not any(e is entry for e in getattr(other, theirs)):
                setattr(other, theirs, (*getattr(other, theirs), entry))
            entries.append(entry)
        setattr(schema, own, tuple(entries))
    return schema


class Specializes:
    """The relation `Specializes(specific, general)`: every value of `specific` is of `general`. Its entries are added
    through either type's builder, `.specializes(lambda e: e.general(Shape))` or `.specialized_by(lambda e:
    e.specific(Circle))`, or through the relation, `Specializes.Mutator()`, with the same effect."""

    Data = _SpecializationData
    Builder = _SpecializationBuilder

    class Mutator:
        """Adds and removes entries of `Specializes`, each given as its links, `{'specific': Circle, 'general': Shape}`,
        updating both types."""

        def insert(self, *entries: Mapping[str, Any]) -> Specializes.Mutator:
            for links in entries:
                entry = _entry(links)
                if not any(e.general is entry.general for e in entry.specific.specializes):
                    entry.specific.specializes = (*entry.specific.specializes, entry)
                    _join(entry.specific)
            return self

        def remove(self, *entries: Mapping[str, Any]) -> Specializes.Mutator:
            for links in entries:
                entry = _entry(links)
                entry.specific.specializes = tuple(e for e in entry.specific.specializes if e.general is not entry.general)
                entry.general.specialized_by = tuple(e for e in entry.general.specialized_by
                                                     if e.specific is not entry.specific)
            return self


def _entry(links: Mapping[str, Any]) -> _SpecializationData:
    """An entry given as its links, each a type given as itself."""
    unknown = sorted(set(links) - {"specific", "general"})
    if unknown:
        raise KeyError(f"Specializes has no link {unknown[0]!r}; its links are ['specific', 'general']")
    if set(links) != {"specific", "general"}:
        raise KeyError("an entry of Specializes links both 'specific' and 'general'")
    return _SpecializationData(_type(links["specific"]), _type(links["general"]))


@dataclass(eq=False)
class _NameData(_Reflected):
    """A name for a type, and nothing else: its values have no structure of their own. What is stated about it
    (`Specializes`) gives it one; until then a value of it is held as its plain data."""

    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)
    specializes: tuple[_SpecializationData, ...] = ()
    specialized_by: tuple[_SpecializationData, ...] = ()

    def validate(self) -> list[str]:
        problems = _name_problems(self.name) + _description_problems(self.description) + _parameter_problems(self.parameters)
        if self.name is None:
            problems.append("an OfName is a name, so it needs one")
        return problems + _type_problems(self)


class _NameBuilder(_TypeBuilder[_NameData]):
    _data = _NameData


class OfName:
    """A name for a type, and nothing else: `OfName.Builder().name('Shape').create()`."""

    Data = _NameData
    Builder = _NameBuilder
    Spec = _NameData | Callable[[_NameBuilder], _NameBuilder]
    Plain = _Plain

    @staticmethod
    def resolve(spec: OfName.Spec) -> _NameData:
        return _resolve(spec, _NameData, _NameBuilder)


def supertypes(schema: Any) -> list[Any]:
    """The types `schema` specializes, directly or through others, nearest first, each once; not `schema` itself."""
    return _closure(schema, "specializes", "general")


def subtypes(schema: Any) -> list[Any]:
    """The types that specialize `schema`, directly or through others, nearest first, each once; not `schema` itself."""
    return _closure(schema, "specialized_by", "specific")


def _closure(schema: Any, own: str, far: str) -> list[Any]:
    seen, found, pending = {id(schema)}, [], [schema]
    while pending:
        for entry in getattr(pending.pop(0), own):
            other = getattr(entry, far)
            if isinstance(other, _KINDS) and id(other) not in seen:
                seen.add(id(other))
                found.append(other)
                pending.append(other)
    return found


def properties(schema: Any) -> dict[str, tuple[Any, ...]]:
    """The properties stated for values of `schema`: its own, then each supertype's, nearest first. A property stated
    more than once has each statement, and a value's property is of every type stated for it."""
    stated: dict[str, tuple[Any, ...]] = {}
    for type_ in [schema, *supertypes(schema)]:
        if isinstance(type_, _ObjectData):
            for name, prop in type_.properties.items():
                stated[name] = (*stated.get(name, ()), prop)
    return stated


def _label(schema: Any) -> str:
    """A type, as a finding names it."""
    if getattr(schema, "name", None) is not None:
        return repr(schema.name)
    return str(schema.token) if isinstance(schema, _NativeData) else "an unnamed type"


def _disjoint(a: Any, b: Any) -> bool:
    """Whether no value is of both types, as far as their kinds tell: two natives of different tokens, or a native and
    an object. A name, an application or a union may hold anything, as far as this knows."""
    a, b = _structure(a), _structure(b)
    if isinstance(a, _NativeData) and isinstance(b, _NativeData):
        return a.token != b.token
    return isinstance(a, _NativeData) and isinstance(b, _ObjectData) or isinstance(a, _ObjectData) and isinstance(b, _NativeData)


def _type_problems(schema: Any) -> list[str]:
    """A type's `Specializes` entries link types, and its properties, stated more than once, can be present: a
    property whose stated types share no value never is, which is a finding, not a refusal."""
    problems = [f"specializes: not a type: {e.general!r}" for e in schema.specializes if not isinstance(e.general, _KINDS)]
    problems += [f"specialized by: not a type: {e.specific!r}" for e in schema.specialized_by
                 if not isinstance(e.specific, _KINDS)]
    for entry in (*schema.specializes, *schema.specialized_by):
        problems += _description_problems(entry.description, "a specialization: ")
    for name, stated in properties(schema).items():
        types = [prop.type for prop in stated]
        pairs = [(a, b) for i, a in enumerate(types) for b in types[i + 1:] if _disjoint(a, b)]
        if pairs:
            a, b = pairs[0]
            problems.append(f"property {name!r} can never be present: no value is both {_label(a)} and {_label(b)}")
    return problems


# --- OfUnion / OfIntersection ---


@dataclass(eq=False)
class _MemberData:
    """A named member of a union (a branch) or of an intersection (a part)."""

    name: str = ""
    type: Any = None  # Type
    description: str | None = None


class _MemberBuilder(_Builder[_MemberData]):
    _data = _MemberData

    def name(self, name: str) -> _MemberBuilder:
        self._fields["name"] = name
        return self

    def of(self, type: Type) -> _MemberBuilder:
        """The type, given as itself: a named schema, or an inline one built by its kind's builder."""
        self._fields["type"] = _type(type)
        return self


def _member_problems(a_kind: str, member: str, plural: str, members: tuple[_MemberData, ...]) -> list[str]:
    """Problems with a union's branches (`a_kind` 'a union', `member` 'branch') or an intersection's parts."""
    kind = a_kind.split(" ")[1]
    problems = _reserved(m.name for m in members)
    if len(members) < 2:
        problems.append(f"{a_kind} needs at least two {plural}")
    if len({type(_structure(m.type)) for m in members}) > 1:
        problems.append(f"{kind} {plural} must all be the same kind")
    seen: set[str] = set()
    for i, m in enumerate(members):
        if not isinstance(m.name, str) or not m.name:
            problems.append(f"{member} {i} has no name")
        elif m.name in seen:
            problems.append(f"{member} name {m.name!r} is used more than once")
        seen.add(m.name)
        problems += _description_problems(m.description, f"{member} {m.name!r}: ")
    return problems


def _runtime(schema: Any) -> Any:
    """What tells a value of `schema` apart at run time: a native's host type, or any other schema itself."""
    schema = _structure(schema)
    if isinstance(schema, _NativeData):
        return ("native", schema.type if schema.type is not None else schema.token)
    return ("schema", id(schema))


def _flat_union_problems(branches: tuple[_MemberData, ...]) -> list[str]:
    """A flat union's branches are told apart by their values' types."""
    problems: list[str] = []
    seen: dict[Any, str] = {}
    for branch in branches:
        key = _runtime(branch.type)
        if key in seen:
            problems.append(f"flat union: branches {seen[key]!r} and {branch.name!r} are not told apart by type")
        seen.setdefault(key, branch.name)
    return problems


def _flat_intersection_problems(parts: tuple[_MemberData, ...]) -> list[str]:
    """A flat intersection's parts are object schemas whose properties have distinct names: its own properties."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for part in parts:
        schema = _structure(part.type)
        if not isinstance(schema, _ObjectData):
            problems.append(f"flat intersection: part {part.name!r} is not an object schema")
            continue
        for name in schema.properties:
            if name in seen:
                problems.append(f"flat intersection: parts {seen[name]!r} and {part.name!r} both declare {name!r}")
            seen.setdefault(name, part.name)
    return problems


def _members(specs: tuple[Callable[[_MemberBuilder], _MemberBuilder], ...]) -> tuple[_MemberData, ...]:
    return tuple(_resolve(spec, _MemberData, _MemberBuilder) for spec in specs)


@dataclass(eq=False)
class _UnionData(_Reflected):
    branches: tuple[_MemberData, ...] = ()
    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)
    flat: bool = False
    """Whether a value reads as its branch's value, told apart by type, rather than as an object of one branch."""
    specializes: tuple[_SpecializationData, ...] = ()
    specialized_by: tuple[_SpecializationData, ...] = ()

    @property
    def properties(self) -> dict[str, _MemberData]:
        """The branches by name: a union value is an object holding exactly one of them."""
        return {branch.name: branch for branch in self.branches}

    def validate(self) -> list[str]:
        return (_name_problems(self.name) + _description_problems(self.description) + _parameter_problems(self.parameters)
                + _member_problems("a union", "branch", "branches", self.branches)
                + (_flat_union_problems(self.branches) if self.flat else []) + _type_problems(self))


class _UnionBuilder(_TypeBuilder[_UnionData]):
    _data = _UnionData

    def branches(self, *specs: Callable[[_MemberBuilder], _MemberBuilder]) -> _UnionBuilder:
        """Named branches, e.g. `.branches(lambda b: b.name('phone').of(Phone), ...)`."""
        self._fields["branches"] = (*self._fields.get("branches", ()), *_members(specs))
        return self

    def flat(self, flat: bool = True) -> _UnionBuilder:
        """A value reads as its branch's value, told apart by type (`Phone | Email`), not as an object of one branch."""
        self._fields["flat"] = flat
        return self


class OfUnion:
    Data = _UnionData
    Builder = _UnionBuilder
    Spec = _UnionData | Callable[[_UnionBuilder], _UnionBuilder]
    Branch = _MemberData

    @staticmethod
    def resolve(spec: OfUnion.Spec) -> _UnionData:
        return _resolve(spec, _UnionData, _UnionBuilder)


@dataclass(eq=False)
class _IntersectionData(_Reflected):
    parts: tuple[_MemberData, ...] = ()
    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)
    flat: bool = False
    """Whether a value reads its parts' properties as its own, rather than as an object of its parts."""
    specializes: tuple[_SpecializationData, ...] = ()
    specialized_by: tuple[_SpecializationData, ...] = ()

    @property
    def properties(self) -> dict[str, _MemberData]:
        """The parts by name: an intersection value is an object holding every one of them."""
        return {part.name: part for part in self.parts}

    def validate(self) -> list[str]:
        return (_name_problems(self.name) + _description_problems(self.description) + _parameter_problems(self.parameters)
                + _member_problems("an intersection", "part", "parts", self.parts)
                + (_flat_intersection_problems(self.parts) if self.flat else []) + _type_problems(self))


class _IntersectionBuilder(_TypeBuilder[_IntersectionData]):
    _data = _IntersectionData

    def parts(self, *specs: Callable[[_MemberBuilder], _MemberBuilder]) -> _IntersectionBuilder:
        """Named parts, e.g. `.parts(lambda p: p.name('stamp').of(Stamp), ...)`."""
        self._fields["parts"] = (*self._fields.get("parts", ()), *_members(specs))
        return self

    def flat(self, flat: bool = True) -> _IntersectionBuilder:
        """A value reads its parts' properties as its own (`x.name`), not as an object of its parts (`x.Named.name`)."""
        self._fields["flat"] = flat
        return self


class OfIntersection:
    Data = _IntersectionData
    Builder = _IntersectionBuilder
    Spec = _IntersectionData | Callable[[_IntersectionBuilder], _IntersectionBuilder]
    Part = _MemberData

    @staticmethod
    def resolve(spec: OfIntersection.Spec) -> _IntersectionData:
        return _resolve(spec, _IntersectionData, _IntersectionBuilder)


# --- OfApply: a parametric schema applied to arguments ---


@dataclass(eq=False)
class _ApplyData(_Reflected):
    """A parametric schema applied to arguments: a type whose values are the applied schema's (`of`), with arguments
    for its parameters by name, each a native value or a term. Parameters given no argument stay unbound."""

    of: Any = None  # Type
    arguments: dict[str, Any] = field(default_factory=dict)
    name: str | None = None
    description: str | None = None
    parameters: dict[str, _ParameterData] = field(default_factory=dict)
    specializes: tuple[_SpecializationData, ...] = ()
    specialized_by: tuple[_SpecializationData, ...] = ()

    def validate(self) -> list[str]:
        problems = _name_problems(self.name) + _description_problems(self.description) + _parameter_problems(self.parameters)
        if not isinstance(self.of, _KINDS):
            return [*problems, f"an application applies a schema, got {self.of!r}"]
        if _structure(self) is None:
            return [*problems, "an application cannot apply itself"]
        for name, value in self.arguments.items():
            parameter = self.of.parameters.get(name)
            if parameter is None:
                problems.append(f"the applied schema has no parameter {name!r}")
            else:
                problems += [f"argument {name!r}: {p}" for p in _argument_problems(parameter, value)]
        return problems + [f"of: {problem}" for problem in _validate(self.of)] + _type_problems(self)


def _argument_problems(parameter: _ParameterData, value: Any) -> list[str]:
    """An argument is a term, or a native value, of the parameter's type where that is a native type."""
    if _is_term(value):
        return _term_problems(value, "a term")
    if type(value) not in NATIVE_TYPES:
        return [f"an argument is a native value or a term, got {value!r}"]
    host = parameter.type.type if isinstance(parameter.type, _NativeData) else None
    return [f"expected {host.__name__}, got {type(value).__name__}"] if host is not None and type(value) is not host else []


def _structure(schema: Any) -> Any:
    """The schema that gives a type its structure: an application's applied schema, followed through applications,
    else the schema itself; None for an application that applies itself."""
    seen: set[int] = set()
    while isinstance(schema, _ApplyData):
        if id(schema) in seen:
            return None
        seen.add(id(schema))
        schema = schema.of
    return schema


def structure(schema: Any) -> Any:
    """The schema that gives a type its structure: an application's applied schema (followed through applications),
    else the schema itself. Data of an application is data of its applied schema. A name gives its values none: they
    are held as plain data, as a native's of a token this implementation cannot read, so its structure is such a
    native, whose token is the name (`OfName.Plain`)."""
    schema = _structure(schema)
    if not isinstance(schema, _NameData):
        return schema
    if "_plain" not in vars(schema):
        schema._plain = _NativeData(_Plain("name", schema.name))  # type: ignore[attr-defined]
    return schema._plain  # type: ignore[attr-defined]


Evaluate = Callable[[Any, Mapping[str, Any]], Any]
"""An evaluator the caller gives: the value of a term with parameters' values by name (`evaluate(term, scope)`), or
None where it is unknown, e.g. a parameter it refers to has no value. This package evaluates nothing itself."""

_UNKNOWN = object()


def _applied(schema: Any, evaluate: Evaluate | None) -> tuple[Any, dict[str, Any]]:
    """The schema a type applies, followed through applications, and the values its parameters take: each
    application's arguments, evaluated with the values the application around it gives its own parameters (an unknown
    one as `_UNKNOWN`). A parameter given no argument is left out."""
    values: dict[str, Any] = {}
    seen: set[int] = set()
    while isinstance(schema, _ApplyData) and id(schema) not in seen:
        seen.add(id(schema))
        scope = {name: value for name, value in values.items() if value is not _UNKNOWN}
        values = {name: _evaluated(value, scope, evaluate) for name, value in schema.arguments.items()}
        schema = schema.of
    return schema, values


def _evaluated(value: Any, scope: Mapping[str, Any], evaluate: Evaluate | None) -> Any:
    """An argument's value: a native as it is, a term's as `evaluate` gives it, or `_UNKNOWN`."""
    if not _is_term(value):
        return value
    result = None if evaluate is None else evaluate(value, scope)
    return _UNKNOWN if result is None else result


def equivalent(a: Any, b: Any, evaluate: Evaluate | None = None) -> bool | None:
    """Whether two types are the same after substitution: they apply the same schema (natives by value, other schemas
    by identity), and give its parameters the same values, a parameter unbound in both alike. `Square(4)` and
    `Matrix(4, 4)` are, where `Square[n]` applies `Matrix(n, n)`. None when that depends on a value that is unknown:
    a term with no evaluator, or one `evaluate` cannot evaluate."""
    (base, values), (other, others) = _applied(a, evaluate), _applied(b, evaluate)
    if base != other or set(values) != set(others):
        return False
    pairs = [(values[name], others[name]) for name in values]
    if any(type(x) is not type(y) or x != y for x, y in pairs if x is not _UNKNOWN and y is not _UNKNOWN):
        return False
    return None if any(_UNKNOWN in pair for pair in pairs) else True


class _ApplyBuilder(_TypeBuilder[_ApplyData]):
    _data = _ApplyData

    def of(self, type: Type) -> _ApplyBuilder:
        """The parametric schema applied, given as itself."""
        self._fields["of"] = _type(type)
        return self

    def argument(self, name: str, value: Any) -> _ApplyBuilder:
        """The argument for the parameter `name`: a native value or a term."""
        self._fields.setdefault("arguments", {})[name] = value
        return self

    def arguments(self, **values: Any) -> _ApplyBuilder:
        """Arguments by the names of the applied schema's parameters: an application binds by name only."""
        for name, value in values.items():
            self.argument(name, value)
        return self


class OfApply:
    """A parametric schema applied to arguments, where a type is expected."""

    Data = _ApplyData
    Builder = _ApplyBuilder
    Spec = _ApplyData | Callable[[_ApplyBuilder], _ApplyBuilder]

    @staticmethod
    def resolve(spec: OfApply.Spec) -> _ApplyData:
        return _resolve(spec, _ApplyData, _ApplyBuilder)


# --- Types ---

_KINDS = (_NativeData, _ObjectData, _NameData, _UnionData, _IntersectionData, _ApplyData)


def _validate(schema: Any) -> list[str]:
    if not isinstance(schema, _KINDS):
        return [f"not a schema: {schema!r}"]
    return schema.validate()


def _members_of(schema: Any) -> list[Any]:
    """The schemas of the values a value of `schema` holds: a value object's properties, a union's branches, an
    intersection's parts, through applications."""
    schema = _structure(schema)
    return [m.type for m in schema.properties.values()] if isinstance(schema, (_ObjectData, _UnionData, _IntersectionData)) else []


def _embedded_problems(schema: Any, seen: frozenset[int] = frozenset()) -> list[str]:
    """Problems with a property's schema as a value: an object held by a property is a value object, so its schema is
    not a reference object schema; nor are the schemas of the objects a union or an intersection holds. `seen` holds
    the schemas on the way, so that one that holds itself is checked once."""
    schema = _structure(schema)
    if isinstance(schema, _ObjectData):
        return ["a reference object schema cannot be a property's type"] if schema.ref else []
    if id(schema) in seen:
        return []
    inner = seen | {id(schema)}
    return sorted({problem for member in _members_of(schema) for problem in _embedded_problems(member, inner)})


Type = _NativeData | _ObjectData | _NameData | _UnionData | _IntersectionData | _ApplyData
"""A type: the data of a schema of any kind but a relation."""


def _type(value: Any) -> Type:
    """A type given as itself; a builder's callable is refused, since what kind it builds is never inferred."""
    if isinstance(value, _KINDS):
        return value
    if isinstance(value, type):
        raise TypeError(f"a class is not a type; for a native type use OfNative.Data({value.__name__})")
    if callable(value):
        raise TypeError("a type is given as itself: a schema, or one built by its kind's builder")
    raise TypeError(f"not a schema: {value!r}")


# --- OfModule: a named set of schemas, and Defines ---


@dataclass(eq=False)
class _DefinitionData:
    """An entry of the relation `Defines(module, name, schema)`: `module` defines `schema` under `name`, which is the
    schema's own name."""

    module: Any = None
    name: str = ""
    schema: Any = None


class _DefinitionBuilder(_Builder[_DefinitionData]):
    _data = _DefinitionData

    def name(self, name: str) -> _DefinitionBuilder:
        self._fields["name"] = name
        return self

    def schema(self, schema: Any) -> _DefinitionBuilder:
        """The schema defined, given as itself: a type or a relation."""
        self._fields["schema"] = schema if isinstance(schema, _RelationData) else _type(schema)
        return self


@dataclass(eq=False)
class _ModuleData(_Reflected):
    """A named set of schemas: what it defines (`Defines`), each schema under its own name."""

    name: str | None = None
    description: str | None = None
    definitions: tuple[_DefinitionData, ...] = ()

    def symbol(self) -> None:
        """A module's name is not a schema's: a snapshot gives it a symbol."""
        return None

    def validate(self) -> list[str]:
        problems = _name_problems(self.name) + _description_problems(self.description)
        names = [d.name for d in self.definitions]
        for d in self.definitions:
            if not isinstance(d.schema, (*_KINDS, _RelationData)):
                problems.append(f"defines {d.name!r}: not a schema: {d.schema!r}")
            elif d.schema.name != d.name:
                problems.append(f"defines {d.name!r} as a schema named {d.schema.name!r}")
        problems += [f"defines {name!r} twice" for i, name in enumerate(names) if name in names[:i]]
        return problems


class _ModuleBuilder(_Builder[_ModuleData]):
    _data = _ModuleData

    def name(self, name: str) -> _ModuleBuilder:
        self._fields["name"] = name
        return self

    def defines(self, *specs: Any) -> _ModuleBuilder:
        """Schemas the module defines, each under its name: `.defines(lambda d: d.name('Contact').schema(Contact))`."""
        self._fields["definitions"] = (*self._fields.get("definitions", ()),
                                       *(_resolve(spec, _DefinitionData, _DefinitionBuilder) for spec in specs))
        return self

    def _own(self, module: _ModuleData) -> _ModuleData:
        module.definitions = tuple(d if d.module is module else _DefinitionData(module, d.name, d.schema)
                                   for d in module.definitions)
        return module

    def create(self) -> _ModuleData:
        return self._own(super().create())

    def clone(self) -> _ModuleData:
        return self._own(super().clone())

    def update(self) -> _ModuleData:
        return self._own(super().update())


class OfModule:
    """A named set of schemas, each defined under its own name: `OfModule.Builder().name('crm').defines(lambda d:
    d.name('crm.Contact').schema(Contact)).create()`. See `Modules`."""

    Data = _ModuleData
    Builder = _ModuleBuilder
    Definition = _DefinitionData
    Spec = _ModuleData | Callable[[_ModuleBuilder], _ModuleBuilder]

    @staticmethod
    def resolve(spec: OfModule.Spec) -> _ModuleData:
        return _resolve(spec, _ModuleData, _ModuleBuilder)


# --- Meta-schemas: the schemas of schema data, so that schemas are written, read, validated and compared as objects ---


_Text = _NativeData(str)
_int = _NativeData(int)
_bool = _NativeData(bool)


def _named_text(name: str) -> OfProperty.Spec:
    return lambda p: p.name(name).of(_Text)


def _listing(adjacency: str, fields: dict[str, Any]) -> Callable[[Any], Any]:
    """An adjacency listing values a schema holds: a one-link relation of its own (`owner`), each entry holding `fields`,
    a list, in declaration order, which a schema read back keeps."""
    return lambda r: r.name(adjacency).me("owner").of(
        lambda rel: rel.links("owner").properties(*[lambda p, n=n, t=t: p.name(n).of(t) for n, t in fields.items()]))




def _relation(name: str, links: tuple[str, str], *fields: str) -> _RelationData:
    """A meta-relation linking two schema objects, its entries holding text `fields`: an open relation, so that from
    either end its entries are a list, in declaration order."""
    return OfRelation.Builder().name(name).links(*links).properties(*[_named_text(f) for f in fields]).create()


_Properties = _relation("Schemas.Properties", ("owner", "type"), "name", "description")
_Specializations = _relation("Schemas.Specializes", ("specific", "general"), "description")
_Adjacencies = _relation("Schemas.Adjacencies", ("owner", "relation"), "name", "me", "description")
_Applies = _relation("Schemas.Applies", ("application", "of"))
_Parameters = _relation("Schemas.Parameters", ("owner", "parameter"))
_Typing = _relation("Schemas.Typing", ("parameter", "type"))
_Defines = OfRelation.Builder().name("Schemas.Defines").links("module", "schema").properties(_named_text("name")).unique(
    "schema").create()  # a module's names determine its schemas, so its definitions are keyed and written sorted by name
META_RELATIONS: tuple[_RelationData, ...] = (_Properties, _Specializations, _Adjacencies, _Applies, _Parameters, _Typing,
                                             _Defines)
"""The meta-relations: what links one schema object to another."""

_IMPLIED: dict[str, tuple[str, ...]] = {}
"""Per meta-schema, the adjacencies at a type's own end of what refers to it, which nothing writes: KerML keeps no
inverse of a typing, an application or a specialization, and a reference is held by the schema that makes it."""


def _adjacency(name: str, relation: _RelationData, me: str) -> OfAdjacency.Spec:
    return lambda a: a.name(name).of(relation).me(me)


def _referred(*ends: Any) -> list[OfAdjacency.Spec]:
    """Adjacencies to meta-relations, each `(name, relation, me)`, and listings, each an adjacency's Spec."""
    return [end if callable(end) else _adjacency(*end) for end in ends]


_TYPE_ENDS = (("typed", _Properties, "type"), ("applied", _Applies, "of"), ("typed_parameters", _Typing, "type"),
              ("modules", _Defines, "schema"), ("specialized_by", _Specializations, "general"))
"""The ends at which a type is referred to."""
_OWN_LISTS = (("parameters", _Parameters, "owner"), ("specializes", _Specializations, "specific"))


def _kind(name: str, properties: list[Any], *lists: Any,
          ends: tuple[tuple[str, _RelationData, str], ...] = _TYPE_ENDS) -> _ObjectData:
    """The meta-schema of a kind of schema: a reference object schema, its own properties, then its lists, then the ends
    at which it is referred to, which are implied."""
    _IMPLIED[name] = tuple(end[0] for end in ends)
    return OfObject.Builder().name(name).ref().properties(*properties).relations(*_referred(*lists, *ends)).create()


_NativeValue = OfUnion.Builder().branches(
    *[lambda b, n=n, t=t: b.name(n).of(_NativeData(t)) for t, n in _BASIC_NAMES.items()]).create()
_FormSchema = OfObject.Builder().properties(_named_text("dialect"), _named_text("kind")).relations(
    _listing("attributes", {"name": _Text, "value": _NativeValue})).create()
OfObject.Builder(_FormSchema).relations(_listing("arguments", {"term": _FormSchema})).update()
_WidthTerms = OfObject.Builder().properties(lambda p: p.name("bits").of(_FormSchema),
                                            lambda p: p.name("bytes").of(_FormSchema)).create()
_ParameterSchema = _kind("Schemas.OfParameter", [_named_text("name"), _named_text("description")],
                         ("typing", _Typing, "parameter"), ends=(("owners", _Parameters, "parameter"),))
_NativeSchema = _kind("Schemas.OfNative", [
    _named_text("name"), _named_text("format"), _named_text("token"), lambda p: p.name("bits").of(_int),
    lambda p: p.name("bytes").of(_int), lambda p: p.name("terms").of(_WidthTerms), _named_text("description")], *_OWN_LISTS)
_NameSchema = _kind("Schemas.OfName", [_named_text("name"), _named_text("description")], *_OWN_LISTS)
_Clause = OfObject.Builder().relations(_listing("names", {"name": _Text})).create()
_RelationSchema = _kind("Schemas.OfRelation", [_named_text("name"), _named_text("description")],
                        ("parameters", _Parameters, "owner"), _listing("links", {"name": _Text}),
                        ("properties", _Properties, "owner"), _listing("uniques", {"clause": _Clause}),
                        ends=(("adjacent", _Adjacencies, "relation"), ("modules", _Defines, "schema")))
_ObjectSchema = _kind("Schemas.OfObject", [
    _named_text("name"), _named_text("singleton"), lambda p: p.name("ref").of(_bool), _named_text("description")],
    *_OWN_LISTS, ("properties", _Properties, "owner"), ("adjacencies", _Adjacencies, "owner"))
_Flat: OfProperty.Spec = lambda p: p.name("flat").of(_bool)  # noqa: E731
_UnionSchema = _kind("Schemas.OfUnion", [_named_text("name"), _Flat, _named_text("description")], *_OWN_LISTS,
                     ("branches", _Properties, "owner"))
_IntersectionSchema = _kind("Schemas.OfIntersection", [_named_text("name"), _Flat, _named_text("description")],
                            *_OWN_LISTS, ("parts", _Properties, "owner"))
_ApplySchema = _kind("Schemas.OfApply", [_named_text("name"), _named_text("description")], *_OWN_LISTS,
                     ("of", _Applies, "application"),
                     _listing("arguments", {"name": _Text, "value": _NativeValue, "term": _FormSchema}))

_ModuleSchema = _kind("Schemas.OfModule", [_named_text("name"), _named_text("description")], ("defines", _Defines, "module"),
                      ends=())

OfParameter.Schema = _ParameterSchema  # type: ignore[attr-defined]
OfModule.Schema = _ModuleSchema  # type: ignore[attr-defined]
OfNative.Schema = _NativeSchema  # type: ignore[attr-defined]
OfRelation.Schema = _RelationSchema  # type: ignore[attr-defined]
OfObject.Schema = _ObjectSchema  # type: ignore[attr-defined]
OfName.Schema = _NameSchema  # type: ignore[attr-defined]
OfUnion.Schema = _UnionSchema  # type: ignore[attr-defined]
OfIntersection.Schema = _IntersectionSchema  # type: ignore[attr-defined]
OfApply.Schema = _ApplySchema  # type: ignore[attr-defined]
Form.Schema = _FormSchema  # type: ignore[attr-defined]
Form.Value = _NativeValue  # type: ignore[attr-defined]
_KIND_NAMES: dict[type, str] = {
    _NativeData: _NativeSchema.name, _ObjectData: _ObjectSchema.name, _NameData: _NameSchema.name, _UnionData: _UnionSchema.name,
    _IntersectionData: _IntersectionSchema.name, _ApplyData: _ApplySchema.name,
    _RelationData: _RelationSchema.name, _ParameterData: _ParameterSchema.name, _ModuleData: _ModuleSchema.name}

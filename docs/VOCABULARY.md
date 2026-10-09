<!-- nav -->
[← Open-world modeling](OPEN_WORLD.md) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

<!-- nav -->

# Schema vocabulary

How mbse-schemas' vocabulary is refactored for open-world modeling, as in SysML v2: a type is a name, refined later by
relations that any module may add to, over a base palette of datatypes on which every concrete one is based. This is a
proposal of the work: what is decided is in the [framework design](FRAMEWORK.md), Resolved, "The schema vocabulary is
refactored for open-world modeling", which this does not restate. Nothing in it is built, and it changes the module
format, so every repository that reads schemas adapts.

## Why

- **Open-world modeling.** A type may gain refinements its author never saw, from modules that do not own it
  ([Open-world modeling](OPEN_WORLD.md)). Today a schema is closed when built: an intersection's parts and a union's
  branches are lists inside it.
- **Scalars.** Three type systems for scalars were unaware of each other: `OfNative`'s tokens, Basic's value domains,
  and each language's own types (`ccpp` `int32_t`). With the palette, `uint32_t` and IEEE 754's formats are based on
  the same few datatypes.
- **Imported types.** MBSE must interoperate with imported datatypes (NumPy, Safetensors, Pandas DataFrames,
  Protobufs; TODO.md), which add names and `Intersects` and `Unions` entries of their own.

## The vocabulary

| Element | Is | Replaces |
|---|---|---|
| `OfName` | a name for a type, by itself nothing more | `OfAny`, and `OfNative`'s placeholder role |
| `Intersects(ta, variant_name, tb)` | type `ta` must be of type `tb`, as its variant `variant_name` | `OfIntersection`'s parts; inheritance, by subsumption only |
| `Unions(ta, variant_name, tb)` | type `ta` may be of type `tb`, as its variant `variant_name`; open, with no way yet to close it | `OfUnion`'s branches |
| `OfParameter` | a type parameter, a subject of `Intersects` and `Unions` too | parameters held in a list |
| `uses(type, param)` | a type uses a parameter | |
| `OfText`, `OfBinary`, `OfInteger`, `OfFloat`, `OfDecimal`, `OfEnum` | the base palette: `OfBinary` has a width and `OfEnum` members; `OfInteger`, `OfFloat` and `OfDecimal` are unbounded, of unlimited precision and signed until derived types constrain them | `OfNative` |
| `OfApply` | a parametric schema applied to arguments, as today | |
| `OfRelation` and `OfAdjacency` | lists, dicts and maps too, their indexes the entries' properties | `OfIndexed` |
| `OfObject`, `OfProperty`, ... | unchanged | |

`Intersects` and `Unions` are meta-relations of the schema, KerML's Intersecting and Unioning, and like every relation are
stored as adjacencies, to which a module adds entries later. For example,
`uint32_t` is an `OfName` with `Intersects(uint32_t, OfInteger)` and `Intersects(uint32_t, OfBinary)` of 32 bits: its
size restriction is the intersection of the two, and its range a constraint on `uint32_t`.

## Still decided, from before

- **Semantics of operations belong to dialects** ([framework design](FRAMEWORK.md), Resolved), whose operations are
  over these datatypes; arithmetic behavior options (rounding, overflow) are parameters of the operation, not of a
  type.
- **Imported types** add names, refinements and compound schemas, in modules of their own namespace, and importing
  may use code generation's round trips (reading source back into schemas).

## Open questions

- **Lists as adjacencies**: an entry's index is a property of the relation, a shape constraint is expressed with
  parameters of those properties, and a value object no longer holds a list of text (or of anything). Open: order on
  the wire, and JSON arrays; how codegen renders an adjacency as a `list` or a `dict` (a transform's choice); what
  becomes of `Proxies.OfIndexed.Map`; and data that holds lists today (mbse-expressions' collections, tensors). The
  meta-schemas' own lists (`properties`, `branches`, `links`) become adjacencies, as decided.
- **The meta-schemas' own datatypes**: names are text, widths integers, `ref` a boolean, so mbse-schemas
  describes itself with the palette.
- **What replaces Basic** in mbse-expressions (EXPRESSIONS.md, Removing Basic), now that the palette holds its
  datatypes.
- **Migration**: the module format, the conformance corpora, builders, proxies, validation, equality, the tutorials
  and the skill, in both implementations, and every dependent (mbse-expressions, mbse-patterns, mbse-programs, the
  code generators), together.

---

<!-- nav -->
[← Open-world modeling](OPEN_WORLD.md) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

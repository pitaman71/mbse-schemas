<!-- nav -->
[← Open-world modeling](OPEN_WORLD.md) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

<!-- nav -->

# Schema vocabulary

How mbse-schemas' vocabulary is refactored for open-world modeling, as in SysML v2: a type is a name, refined later by
relations, with datatypes that model standards (ISO/IEC 11404, IEEE 754) in dialects. This is a
proposal of the work: what is decided is in the [framework design](FRAMEWORK.md), Resolved, "The schema vocabulary is
refactored for open-world modeling", which this does not restate. Nothing in it is built, and it changes the module
format, so every repository that reads schemas adapts.

## Why

- **Open-world modeling.** A type may gain refinements its author never saw, from modules that do not own it
  ([Open-world modeling](OPEN_WORLD.md)). A schema was closed when built: an intersection's parts and a union's
  branches were lists inside it.
- **Scalars.** Three type systems for scalars were unaware of each other: `OfNative`'s tokens, Basic's value domains,
  and each language's own types (`ccpp` `int32_t`). Modeled on ISO/IEC 11404 in one dialect, `uint32_t` and IEEE
  754's formats refine the same few datatypes.
- **Imported types.** MBSE must interoperate with imported datatypes (NumPy, Safetensors, Pandas DataFrames,
  Protobufs; TODO.md), which add names and `Specializes` entries of their own.

## The vocabulary

| Element | Is | Replaces |
|---|---|---|
| `OfName` | a name for a type, by itself nothing more | `OfAny`, and `OfNative`'s placeholder role |
| `Specializes(specific, general)` | every `specific` is a `general`: a statement about `specific`, held by it (`specializes`), and seen from `general` (`specialized_by`) | `OfIntersection`'s parts (inheritance, by subsumption only) and `OfUnion`'s branches (open unions) |
| `Intersects`, `Unions` | later, with KerML's exact meaning (`T = A ∩ B`, `T = A ∪ B`), owned by the type they define | |
| `OfParameter` | a type parameter, a subject of `Specializes` too | parameters held in a list |
| `uses(type, param)` | a type uses a parameter | |
| (no datatypes) | mbse-schemas names a datatype by an `OfName`; ISO/IEC 11404's datatypes are defined, with their operations, in mbse-expressions' 11404 dialect | `OfNative` |
| `OfApply` | a parametric schema applied to arguments, as today | |
| `OfRelation` and `OfAdjacency` | lists, dicts and maps too, their indexes the entries' properties | `OfIndexed` |
| `OfObject`, `OfProperty`, ... | unchanged | |

`Specializes` is a meta-relation of the schema, KerML's Specialization, and like every relation is stored as
adjacencies at both ends: `specializes` on the specific type, which KerML has own it, and `specialized_by` on the
general one. For example, `uint32_t` is an `OfName` that specializes the 11404 dialect's integer
and its bit string of 32 bits: it lies within both, and its range is a constraint on `uint32_t`.

A scalar value is held as its plain wire value and written back as read, whatever its type, as is a property no
schema declares; mbse-schemas holds no dialect's code. Its own `OfName`s for plain scalars (`Schemas.Text`, `Number`,
`Integer`, `Boolean`) type the meta-schemas' names, widths and flags, so mbse-schemas needs no dialect to describe
itself.

## Still decided, from before

- **Semantics of operations belong to dialects** ([framework design](FRAMEWORK.md), Resolved), whose operations are
  over these datatypes; arithmetic behavior options (rounding, overflow) are parameters of the operation, not of a
  type.
- **Imported types** add names, refinements and compound schemas, in modules of their own namespace, and importing
  may use code generation's round trips (reading source back into schemas).

## Plan

mbse-schemas first, on a branch in a workspace, in slices that each keep both implementations equivalent and at 100%
coverage, the corpora, tutorials and skill regenerated; then mbse-expressions (the ISO/IEC 11404 dialect, Basic
removed), mbse-patterns, mbse-programs and the code generators, each pinning the new release. Nothing lands until its
dependents can follow. The slices, the first ones additive to today's vocabulary:

1. **Plain values and preserved properties** (done; FRAMEWORK.md, Resolved, Reading open-world data): integers exact, other numbers held as their text, compared by wire
   value; undeclared properties preserved by default, closed an option set per call; validation reporting both as
   unknown.
2. **Adjacencies that project** (done, with `project(name)` and `at(key)` as methods, as amended): an adjacency member iterates its entries, projects them by its relation's links and
   properties, and indexes by its `unique` clause's key; entries written sorted by that key.
3. **Lists as adjacencies** (done. 3a: one-link relations, open relations as lists, reading deduplicated, value
   objects with adjacencies in one-link entries; 3c: the meta-schemas' own lists as adjacencies, in declaration order,
   a module's schemas keyed by name, and `OfApply` binding by name only; 3d: `OfIndexed` removed, extents with it, and
   validation evaluating no term): positional and keyed lists as relations, and the meta-schemas' own lists as
   adjacencies, which changes the module format.
4. **`OfName` and `Specializes`**: `OfUnion`, `OfIntersection` and `OfAny` removed; classification, flat in memory
   and on the wire, a value naming its type only where the data would not show it; properties of a type through its
   supertypes, their stated types intersected; subsumption. In two parts (FRAMEWORK.md,
   Resolved, `Intersects` and `Unions` replace `OfIntersection` and `OfUnion`, as amended there by `Specializes`): 4a for values, in steps (done: links built with a schema given as itself, `.of`; `OfAny` removed; `OfName` and `Specializes`; every schema a reference object and every reference to one a link, modules as snapshots; `OfUnion` and `OfIntersection` removed, values classified);
   4b subsumption between reference objects (done).
5. **`OfNative` removed**: a scalar type is an `OfName`, its values plain data; mbse-schemas' own names for plain
   scalars, `Schemas.Text`, `Number`, `Integer` and `Boolean`, which a dialect's types specialize (FRAMEWORK.md,
   Resolved, Datatypes' operations are modeled, not coded).
6. **`OfParameter` and `uses`**, with `OfApply` kept.
7. **The release**, a minor version.

## Open questions

- **A value object held by an entry of a relation of two or more links, with adjacencies.** The entry is written under
  each object it links, so the value object is too, with one `$id`; reading would count the copies as one object, as
  it counts the entry once. Until then, only a one-link relation's entries may hold value objects with adjacencies.

- **The 11404 dialect**: checked against the standard's text (the list as recalled: primitives boolean, state,
  enumerated, character, ordinal, date-and-time, integer, rational, scaled, real, complex and void, with their
  parameters; bit string, character string and octet string among the defined datatypes, atomic by an intentional
  dispensation); its qualities (`Equatable`, ...) as `OfName`s and its operations as relations, each modeled
  externally, by reference code or in a formal logic (decided: FRAMEWORK.md, Resolved, Datatypes' operations are
  modeled, not coded).
- **Migration**: the module format, the conformance corpora, builders, proxies, validation, equality, the tutorials
  and the skill, in both implementations, and every dependent (mbse-expressions, mbse-patterns, mbse-programs, the
  code generators), together.

---

<!-- nav -->
[← Open-world modeling](OPEN_WORLD.md) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

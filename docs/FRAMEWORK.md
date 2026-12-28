<!-- nav -->
[← 9 · When requirements change: evolving schemas (TypeScript)](../typescript5/tutorials/09_When_Requirements_Change.ipynb) · [Home](../README.md) · [Equality →](EQUALITY.md)

# Schemas Framework

A framework that allows programmers to encode data structure schema
with a robust language-independent type algebra using an in-language DSL.

Given a schema, bindings for a wide variety of
programming languages such as Python, Typescript, C++, SystemVerilog, etc.
can be automatically and deterministically generated.

All bindings also support "dynamic" implementations which allow programs to
be written that forego the code-generation step entirely, using lazily typed
proxies as the in-memory representation.

## Elements

The schema elements include:

- `OfNative` : a native value, whose type is a token `{format, name}` (see Native types below), with an optional width in
               bits or bytes. In Python the host types are `int`, `float`, `str`, `bool` and `bytes`.
               Conversion between the native format and the over-the-wire format is the responsibility of `Schemas.OfNative`.
- `OfObject` : named properties list where each property has a type, a schema of any kind but a relation. An `OfObject` schema describes
               reference objects when marked `.ref()`, and otherwise value objects; see Value objects and
               reference objects. An `OfObject` schema may declare
               a singleton global name; that single instance is created implicitly, must always exist, and is referenced
               by its global name. Properties are optional: nothing is mandatory except as specified by a constraint.
- `OfName` : a name for a type, and nothing else. What specializes it gives it shape; until then a value of it is held as
             its plain data.
- `Specializes` : the relation `Specializes(specific, general)`, every value of `specific` is of `general` (KerML's
                  Specialization). An entry is stated on either type's builder (`.specializes(lambda e:
                  e.general(Shape))`, `.specialized_by(lambda e: e.specific(Circle))`) or through
                  `Specializes.Mutator()`, and held by both. `Schemas.properties(t)` are a type's own and its
                  supertypes'; validation reports a property whose stated types share no value.
- `OfRelation` : describes a relationship between objects (must be objects not values)
                 with a named link for each linked object. No particular cardinality
                 is assumed unless declared by `unique` clauses (see Cardinality below). Relations completely subsume maps/dictionaries and pointers: since entries
                 carry properties, a map `a -> [key] -> b` is represented as a relation with
                 links `a` and `b` and property `key`.
                 A relation may have one link: its entries hold values for their one owner, as a list does (a
                 contact's own phone numbers as entries holding `number`), declared inline in the adjacency:
                 `r.name("numbers").me("contact").of(lambda rel: rel.links("contact").properties(...))`. Data
                 that several objects share is an `OfObject`, linked to each.
- `OfProperty` : a property of an object or a relation's entries: its `name` and `type`, a `Schemas.Type`. An object's or
                 relation's `properties` map each name to its `OfProperty`, in declared order, so a property's type is
                 `schema.properties['home'].type`.
- `OfParameter` : a parameter a schema of any kind declares: its `name`, `type` and `description`, a variable determined
                  where the schema is referred to (see Parametrics).
- `OfApply` : a parametric schema applied to arguments, a type whose values are the applied schema's (see Parametrics).
- `OfAdjacency` : declares that a particular `OfObject` is adjacent to an `OfRelation` via
                  a particular link name. Relations name their links without types
                  (`.links('contact', 'address')`); each object declares its adjacencies:
                  `.relations(lambda adj: adj.name('addresses').of(ContactAddresses).me('contact'))`, where
                  `name` is the accessor on the object, `of` the relation, and `me` the link the object fills.
                  Because relations and objects refer to each other, schemas are typically defined in phases:
                  objects first, then relations, then each object's adjacencies added with
                  `Schemas.OfObject.Builder(existing).relations(...).update()`.
- `OfEntry` : describes the contents of entries which must include the links
              and may include properties
- `OfName` : a name and nothing else, a type that what specializes it gives shape. A value of a name is a value object
             of a type that specializes it, which names its schema, or plain data, held as it is.
- `Specializes` : the relation `Specializes(specific, general)`, KerML's Specialization: every `specific` is a
                  `general`. A type's properties are its own and its supertypes', and where a value of a type is
                  expected, a value of a type that specializes it may stand (see Names and specialization).

A list, a dict or a map is not a kind of schema: it is an adjacency to a one-link relation of its own (see Lists).

Every element may be described: each kind of schema, each property, adjacency and specialization takes
`.description(text)` on its builder, and its data holds `description`, text or none. A description is
documentation, for people and for generated code; validation reports one that is not text, and no validation,
conversion or comparison of data reads it. A native's description is part of the native, as its name is.

A property whose schema is an `OfObject` holds a *value object*: a read-only record of that
schema's properties that belongs to its owner, copied with it and written nested in its owner's snapshot. It has an
identity, and its schema may declare adjacencies; see Value objects and reference objects. A one-link relation's
entry holds a value object for its owner the same way, and no property holds a list (see Lists).
A property whose type is a name, or an object schema that other types specialize, may hold a value object of a type
that specializes it; that value names its schema (`identify`), on the wire `{"$schema": "Circle", ...}` (see Names and
specialization).

Named references are handled entirely by relations with a property (or properties) for the index value.
For example, a global ID directory is a relation linking a singleton directory object to each object, with the ID as a
property of the entry.
In a well-formed database, and at the end of a well-formed mutation transaction, every object whose schema declares a
directory entry has exactly one, under its schema-defined key.

Well-formedness is checked by validation, which runs only when the caller invokes it. It is not checked automatically
at the end of a transaction.

An object may have more than one owner.

When an object is deleted, every relation entry linking it vanishes with it.

Packing is captured separately as a process, steps of which have their own schema.

Relation data must live either on object adjacencies or in a global table, and the choice is implementation defined.

### Cardinality

Whether a relation's entries form a set or a list depends on `unique`. A relation with a `unique` clause holds a set:
adding an entry equal to an existing one (see `EQUALITY.md`) is silently elided. One without is *open*: from each
end its entries are a list, in the order added, equal entries kept, their index their position. `.unique()`, a
clause naming nothing, constrains nothing else and makes a relation a set.

No cardinality is assumed by default. A relation declares cardinality with zero or more `unique(S)` clauses, where `S`
is a set of its links and properties. `unique(S)` means that the links and properties not in `S`, taken together,
determine the values of `S`: any two entries that agree on everything outside `S` must also agree on `S`.
Equivalently, the links and properties outside `S` form a key. Each clause is a separate constraint, so any combination of keys can be expressed.
Seen from one link, `me`, a clause whose complement holds `me` keys the entries by the rest of that complement:
`Schemas.OfRelation.Data.keys(me)` lists those keys in declaration order, and `key(me)` is the first, which an
adjacency is indexed by (`at`), its entries sorted by on the wire, and `Paths` name them by (the first key a path
can write).

- Pure ownership, where each child has at most one parent:
  `.links(parent, child).unique(parent)`
- Keyed ownership, where each child has at most one parent and one key within it (a parent may still have several
  children under the same key):
  `.links(parent, child).properties(key).unique(parent, key)`
- Directory, which is keyed ownership where each key also resolves to at most one child per parent:
  `.links(parent, child).properties(key).unique(parent, key).unique(child)`
- Global ID directory, where each ID resolves to at most one object:
  `.links(directory, object).properties(id).unique(object)`, where `directory` is a singleton
  Adding `.unique(id)` also limits each object to at most one ID.
- `unique` over every link and property of the relation : at most one entry in the relation

Uniqueness gives only an upper bound. Requiring at least one entry is a separate constraint, written with
[mbse-patterns](https://github.com/pitaman71/mbse-patterns): `count(entries(this, 'phones')) >= 1`.

### Equality

Equality is defined by the schema, never by host-language `==`, and ordering only for ordered native types. See
[Equality](EQUALITY.md) for its definition, hashing, ordering, the `Comparison` module, and the edge cases still to
confirm.

## Builder pattern

The schema must itself be serializable. For that reason, a model implemented as `Schemas.OfX.Data` will have two additional classes:
`Schemas.OfX.Builder` and `Schemas.OfX.Schema`. `Schemas.OfX.Schema` is the meta-schema that defines `Schemas.OfX.Data`.

`Schemas.OfX.Builder` - takes an optional instance of `Schemas.OfX.Data` as the sole argument, stores the data as mutable shallow copies
separate from the optional instance, and exposes accessor methods that the caller can use to modify the schema. The builder is finalized by one of:

- `create()` : returns a new `Schemas.OfX.Data` built from the builder state. Only valid when no source instance was given.
- `clone()` : returns a new `Schemas.OfX.Data` built from the builder state, leaving the source instance untouched. Only valid when a source instance was given.
- `update()` : writes the builder state back into the source instance and returns it. Only valid when a source instance was given.

None of these validate; validation happens only when the caller asks for it.

A type is given as itself wherever one is expected (a property's, a parameter's, an application's `of`): a schema of
any kind but a relation, its data a `Schemas.Type`. There is no builder selecting a kind (Resolved, `Intersects` and
`Unions` replace `OfIntersection` and `OfUnion`: `OfAny` is removed); a type written inline is built by its own kind's
builder.

Builder methods are fluent: they return the builder itself (`self`).

Throughout the builder pattern, an argument that describes a sub-structure is a `Spec`: an auxiliary type that is either
a direct value or a callable that takes and returns the corresponding builder. For example:

- An object's `properties(...)` takes `Schemas.OfProperty.Spec`s, each a `Callable[[Schemas.OfProperty.Builder],
  Schemas.OfProperty.Builder]`, and a property's `of(...)` takes its type as itself: `prop.name('street1').of(Text)`,
  where `Text = Schemas.OfNative.Data(str)` (the `basic` token `str`). A native's builder sets a host type
  (`.type(int)`), a token in any format (`.token('ccpp', 'int32_t')`) and a width (`.bits(32)`, `.bytes(4)`):
  `prop.name('n').of(Schemas.OfNative.Builder().type(int).bits(32).create())`.

The lambda only configures the builder; it is not part of the resulting schema, which stays serializable.

Instances of a user schema follow the same pattern. With the dynamic (proxy) implementation (see `python3/mbse/Schemas/Examples/AddressBook.py` and `typescript5/src/Examples/AddressBook.ts`):

- A schema is named by its builder: `Schemas.OfObject.Builder().name('crm.Contact')`, on any kind of schema. A name
  is identifiers separated by dots, the part before the last dot its namespace; `validate()` reports any other.
- `store = Proxies.OfStore()` makes a store (see Stores), and `store.register(schema)` registers a named schema in it,
  under its name; an unnamed schema is refused.
- `store.Name(optional instance)` returns a builder for that schema with one fluent setter per property
  (e.g. `.street1('foo')`), finalized by `create()` / `clone()` / `update()` as above.
- Relation entries are added through the object builder's adjacency accessors, or through the relation's own
  builder with equivalent effect (Resolved, `Intersects` and `Unions` replace `OfIntersection` and `OfUnion`; this
  supersedes "never through a relation builder"). An accessor takes a `Spec` for the entry. The object fills its own link (`me`); the
  entry builder sets the other links and the entry properties. A link takes an existing object, `.<link>(obj)`, or
  builds one with `.<link>.of(schema, spec)`: `schema`, given as itself, is one that may fill the link (that declares an
  adjacency to the relation via it), even where there is one, and `spec` receives its builder (Resolved, `Intersects`
  and `Unions` replace `OfIntersection` and `OfUnion`). Building with the schema of a link's existing target, when an
  entry is rewritten, edits that target in place; building with another makes a new object and relinks:

  ```python
  .addresses(lambda x: x.address(addr1).label('work'))
  .phones(lambda x: x.phone.of(Phone, lambda p: p.number('+447700900123')).label('mobile'))
  ```
- Each setter takes a `Spec` like any other builder argument: a direct value, or a callable that takes and returns a
  value builder:

  ```python
  .street1('foo')
  # equivalent to
  .street1(lambda v: v.set('foo'))
  ```

- A property is cleared (made absent) through the value builder: `.street2(lambda v: v.clear())`.
- A builder has a setter for every property in `Schemas.properties(schema)`, its schema's own and its supertypes'
  (`.doors(4).mass(1200)` where `Car` specializes `Vehicle`), and an instance reads each the same way (`car.mass`).
  A property may hold a value of a type that specializes its own, a name included: a setter's `.of(Type, spec)` builds
  one with that type given as itself (`.reach.of(Email, lambda e: e.address('a@b'))`), and a value object of such a
  type, given as the value, is set as it is. A Spec given to a property whose type is a name edits the value already
  set; where none is, the type is required (Resolved, Values are classified).
- Instances expose their properties for reading as ordinary attributes (e.g. `addr1.street1`). This access is
  read-only; changes go through a builder. A property that is not set reads as `None` (`null` in TypeScript): no
  property holds `None` as a value, so it means absent, as in generated classes, whose fields default to `None`.

To make schemas fully serializable, `Schemas.OfX.Builder` must implement `Visitors.OfX`.

This is known as the "builder pattern" and must be followed by proxies, generated code, expression models, etc.

## Implementation

Implementation is strictly typed in all languages - parameters, returns, etc.

- `Visitors` : for each schema element `OfX`, `Visitors.OfX` defines a schema-agnostic interface for a handle that can traverse, analyze, and modify a data structure provided its schema object regardless of whether or not the source for that process knows the schema at compile time. `Visitors.OfAny` dispatches on kind through `as_<kind>(callback)` methods: each passes the kind's visitor to the callback and returns `self`, so calls chain; when reading, only the callback for the value's actual kind runs. More generally, visitors never return child visitors (properties, adjacencies, entries, links, value objects); they pass them to callbacks. Every visitor method that is not a query returns `self`, so calls chain.
- `Schemas` : for each schema element `OfX`, `Schemas.OfX.Data` is used to capture a schema. Schemas may be named (registered by a name in a store) or appear inline without a name.
- `Stores` : `Stores.Store` is the protocol of a store, the root object through which schemas, builders and objects
  are located (see Stores). Everything that looks a schema up by name takes a store.

- `Mutations` : for each schema element `OfX`, `Mutations.OfX` is used to represent incremental changes to anything that has a schema,
  including schemas themselves (via their meta-schemas). Mutation types scale with the number of schema elements, not with the number of user schemas.
  The vocabulary for each kind is the obvious set for that kind (e.g. creating and deleting an `OfObject`, setting its
  properties, adding and removing `OfRelation` entries).

- `Validators` : `Validators.Validate(store)(schema, value)` checks data against its schema and returns a list of
  problems, each with a path (e.g. `Student#0.enrollments[1].credits: expected int, got bool`). `.Reachable(schema, root)`
  checks everything reachable from the root. It is constructed with the store that looks schemas up by name, and runs
  only when the caller asks. It checks the schemas' own `validate()`, exact native types
  of properties and entry properties, that every link is set and filled by an object whose schema declares an
  adjacency via that link, `unique(...)` clauses over the entries seen, value objects' properties and entries
  recursively (a link to a value object is checked against its schema when its owner is validated too), each
  property's value against every type stated for it, and a value object that names its schema against that schema,
  which must specialize the type expected. The validator is a visitor: objects write
  themselves into it through `accept`. `Validators.properties_of(value)` returns the property values any object writes when
  visited, and `Validators.entries_of(value)` its entries by adjacency
  (each an `EntryRecord` of its other links' targets and its property values), for other modules and packages that
  read objects (e.g. mbse-expressions' evaluators). A value object read so writes its entries back through `accept`
  as well as its properties, and compares by both. `Validators.Check(store)` checks the same and also reports what it
  cannot decide: a property no schema declares, and a value of a type this implementation cannot read.

- `Comparison` : for each schema element `OfX`, `Comparison.OfX` implements `Visitors.OfX`, records the value written
  into it, and compares it with another recording: `a.compare(b)` returns -1, 0, 1, or `None` when incomparable. See
  `EQUALITY.md`.

- `Modules` : named sets of schemas, written and read as snapshots. `Modules.module(schemas)` returns a module, an
  `OfModule` defining named schemas, `Modules.write(store, schemas)` its snapshot and
  `Modules.read(store, plain)` the schemas a snapshot holds, by name. See Meta-schemas.

- `Adapters` : translate between a language's own type declarations and schemas, so they are specific to each
  language. Python has `Adapters.Dataclasses`: `FromDataclass(cls)` returns the `OfObject` a dataclass describes and
  `ToDataclass(schema, name)` returns a new dataclass, both through `ast` trees rather than source text;
  `FromDataclass.model(*classes)` and `ToDataclass.model(schemas)` translate several at once. Only types are
  translated. Native fields are properties. A container of dataclasses (`set[X]`, `list[X]`, `dict[K, X]`) is a
  relation with links `owner` and `item`, plus `index: int` or `key: K` with `unique(item)` for lists and dicts: the
  owner's adjacency is the field, and each element class gets an adjacency via `item`. Adjacencies declare which
  object schemas may fill a link, so writing a class finds a container's element type by reverse lookup, and writes
  fields only for adjacencies via a relation's first link. Defaults, mandatoriness and nested classes (value
  objects) are left out or refused.

## Stores

A store is the root object of a body of data: it holds named schemas, and the data reachable from its roots. Code
locates schemas, builders and objects through a store, never through a global. Implemented in `Proxies.OfStore` and
`Bindings.OfStore`; envisioned also for generated (language-optimized) data structures, SQL and noSQL databases, and
in-memory cache slices.

- **`Stores.Store` is the protocol**, which every implementation of the framework meets:
  - `schema(name)`: the object schema registered as `name` (`AttributeError` if none is; `TypeError` for a relation);
    `registered(name)`: the schema registered as `name`, of any kind (`LookupError` if none is); `name_of(schema)`: the name a schema
    is registered under (`LookupError` if it is not); `names()`: every registered name, in registration order.
  - `builder(name, instance=None)`: a builder for the object schema `name`, a `Visitors.OfObject` finalized by
    `create()`, or by `clone()` / `update()` of `instance`.
  - `member(instance, name)`: the value an instance holds in its property `name` (a native, a value object or plain
    data).
  - `singleton(name)`: the one instance of the singleton schema whose global name is `name` (`LookupError` if there is
    none).
  - `extent(name)`: the store's reference objects of the schema `name`, or of a type that specializes it (`name` may
    be a name, an `OfName`): those reachable from its singletons, in first-reference order. A relation has none.
- **Stores combine.** `Stores.Combined(*stores)` is one store of several: each name belongs to the one store that
  registers it (a name two register is refused), which gives its schema, builds its objects and reads their members;
  its singletons are all of theirs, and an extent is the owning store's and what every store's singletons reach, so the
  objects of one store may link to another's, and combined stores combine again. A transform reads a store of schemas
  (`Reflection.of`) and writes a store of syntax trees (mbse-programs) through one.
- **A random source is given to whatever draws from it** (mbse-patterns' samplers and generators:
  `Generate(store, weights, Stores.PCG32(42))`), not held by a store, which is data access alone. `Stores.Random` is the
  protocol: `next_u32()`, the next 32 random bits, and
  `split(key)`, an independent stream determined by the source's seed and `key` alone, not by what was drawn before.
  `Stores.PCG32(seed, sequence)` is the reference source, specified exactly so that every implementation draws the
  same numbers: PCG-XSH-RR with a 64-bit state, seeded as `pcg32_srandom`; `split(key)` seeds a new PCG32, with the
  same sequence, from FNV-1a 64 of the key's UTF-8 bytes, starting from the offset basis XOR the seed. Any other source
  meets the protocol, at the cost of drawing other numbers.
- **A store's roots are its singletons.** Registering a singleton schema (`.singleton("GlobalName")`) makes its one
  instance, which the store holds for as long as it lives; registering a second schema with the same global name is
  refused ("singleton 'X' is already registered"). A builder refuses to `create()` or `clone()` a singleton schema's
  object ("create() would make a second 'X'; its one instance is store.singleton('GlobalName')"); it is changed by
  `update()`, and decoding a snapshot that holds one updates the store's instance rather than making another.
- **A store's data is what its roots reach**: every reference object reachable from a singleton through relation
  entries (see `Reachable`), with the value objects those own. Everything else built with a store's builders is
  *transient*: it belongs to the store (its schemas, isolation) but lives only while the program holds it, and is
  garbage-collected when it no longer does. Linking a transient object to data makes it data. So a long-lived store
  (a dialect's, say) does not accumulate the objects built with it.
- **Entries live on the objects they link**, each end holding its side; a store keeps no relation tables. An entry
  linking a transient object is reachable only through that object, and goes with it.
- **Stores are isolated.** Each store has its own schemas, objects and entries: two stores may register the same name,
  and an object of one store cannot be linked to, or used as the source of a builder in, another ("the object belongs
  to another store"). Tests and programs make the stores they need. Objects move between stores, or implementations,
  as snapshots.
- **A store holds what it registers.** A store of proxies or of bound classes starts empty; modules of schemas are held
  by a store of schemas, `Reflection.of(store)` (see Meta-schemas). This supersedes every store of proxies starting
  with a module's meta-schema registered (`Stores.META`).
- **A proxy knows its store.** `Proxies.store_of(value)` gives the store a proxy belongs to, and a placed value
  object's is its owner's.
- **Everything that looks schemas up takes a store**: `Plain.ToPlain(store)` and `Plain.FromPlain(store)`, the JSON and
  YAML forms, `Validators.Validate(store)`, `Reflection.of(store)` and `Modules.write(store, ...)` and
  `Modules.read(store, ...)`, and a
  builder offering the schemas that may fill a link it builds an object through (from the store's schemas).
- **Queries are an extension.** The protocol locates schemas, builders, singletons and extents; selecting objects by a
  condition belongs to [mbse-patterns](https://github.com/pitaman71/mbse-patterns), whose queryable store protocol adds
  `select` and whose `Scan` answers queries over any store's extents, with mbse-expressions' expressions as the
  conditions. A store that can answer a query natively (a database) implements `select` itself.

## Proxies

- `Proxies` : for each schema element `OfX`, `Proxies.OfX.Data` defines how the schema can be stored in memory as schema-independent types, and `Proxies.OfX.Builder`, like every builder, implements `Visitors.OfX`. Proxies themselves do not implement `Visitors`; if they have an interface for traversal, it is `Visitable` (a proxy accepts a visitor), not `Visitor`. `Proxies.OfX.Builder.validate` can be used to check the current state of the configured item. Validation is never implicit: it runs only when the caller invokes it.
- **Objects read alike, whatever implements them.** A proxy reads a property as an attribute (`contact.name`) and an
  adjacency as one member named after it, the iterable of its entries in order (`contact.phones`, a tuple in Python
  and a frozen array in TypeScript). An entry is one object, shared by the objects it links, whose links and properties
  are read-only attributes (`entry.owner`, `entry.phone`, `entry.label`). Generated classes (mbse-codegen-*) have the
  same members, so code that reads objects works on proxies and generated classes alike, as Resolved specifies
  (Adjacencies): an entry is a `Proxies.OfEntry.Data`. Any iterable will do; a set sorted by a comparator, which
  would serve retrieval, is an open question. A proxy's adjacency (`Proxies.OfAdjacency.Data`) also has
  `project(name)`, each entry's link or property `name` in order, and `at(key)`, the entry with the key its relation
  declares from this end (`Schemas.OfRelation.Data.key`), a `KeyError` for none and a `TypeError` where the relation
  declares none (in TypeScript it replaces the array's own `at(index)`). On the wire, an entry is written in its
  adjacency's form, without the link the adjacency implies, and an adjacency's entries are written sorted by that key
  where every entry holds it as values of one ordered type (booleans false first, numbers by value, strings by code
  point), and in the order they were added otherwise (a key holding a link, an entry without one).

## Typed bindings

`Proxies` gives any registered schema dynamic instances; `Bindings` gives a program's own classes, written or generated
in its language, the same part in the framework: their instances are `Visitable`, they have builders that implement
`Visitors.OfObject`, and a store rebuilds them from snapshots. It is the core the generated bindings (mbse-python,
mbse-typescript, ...) will share, and mbse-expressions' expressions are its first user.

- **A binding pairs a reference object schema with a class.** `Bindings.Binding(schema, read, make)` is the schema, the
  source of truth, with two functions: `read(instance)` gives an instance's `State`, and `make(state)` builds an
  instance from one; `assign(instance, state)` writes a state into an existing instance, for `update()`.
- **A state is the instance's data in the schema's terms**: each property's value, natives as natives and other values
  (value objects, a name's plain data, lists) in their plain form, which no snapshot holds, so a reference in a value object's
  entries does not resolve (`unresolved reference 's1': no snapshot holds the value`); and each adjacency's entries, each an `Entry` of its links (the
  linked instances) and its properties. The class keeps its own fields; the binding's two functions translate.
- **Everything else is generic.** `Bindings.accept(binding, instance, visitor)` writes an instance through the
  visitor protocols, so the class's `accept` is one line; `Bindings.Builder(binding, instance)` is a
  `Visitors.OfObject` over a state, with every value kind the schema declares (natives checked by type, value objects
  and lists through plain data), `create()`, `clone()` and `update()`; and `Bindings.OfStore(bindings)` is a
  store of bound classes (see Stores), whose builders make the instance of each singleton schema when the store is made. A class's own builder derives from `Bindings.Builder` for its DSL.
- **A binding may declare what the schema cannot**: `fixed` properties, whose value is the class's (a tag, such as an
  expression's `kind`), so that writing another raises; `exclusive` groups of properties, of which a state holds at
  most one, so that writing one clears the others (a literal's value, under the property named after its native type);
  and `implied` adjacencies, whose entries the other ends imply, so that the builder ignores entries added to them.
- **Absent is no value.** A state has no key for an absent property, and a builder drops the keys a class's `read`
  gives without a value (None, null); an entry property without a value is not written. A fixed property is compared
  by value, bytes included, and type-checked first, as every native is.

## Serialization

Both in-memory objects and mutations (see `Mutations`) are serializable.

Over the wire, object content carries no schema. Association of an object with a schema is done dynamically, starting
from the expected root schema, which is why deserializers such as `Plain.FromPlain(store)(schema, ...)` take it as an
argument, and continuing through property types and the schema a value names where it is not the type expected
(`$schema`). Links are untyped, so a serialized
reference to a linked reference object carries that object's schema name alongside its symbol. Consequently, a
reference object that is linked from another object must have a named (registered) schema. A reference to a value
object carries no schema, since its owner's schema gives it, and a reference object that only such references reach
carries its schema itself, `{"$schema": "Card", ...}`: an object carries its schema whenever nothing else gives it.

A transaction is a flat sequence of symbol bindings and mutations. Mutations may be nested; transactions are not.

- Objects are identified over the wire by transaction symbols, which are strings. The identity of each object is
  recorded as a direct assignment to its symbol.
- A symbol binding is local to its transaction. A later transaction in the same file refers to the same object by
  repeating the same string.
- The serializer and deserializer are responsible for a precisely 1:1 mapping between in-memory identities and
  symbols. The mapping must be consistent (the same object always gets the same symbol, different objects never share
  one) and checkably so: a deserializer must reject a symbol assigned to two objects or an object assigned two symbols.
- Symbols bind only to objects, never to values or entries.
- Singletons are referenced by their global name and never need a symbol.
- A value object is written nested, as a mapping of its properties and its adjacencies, with its symbol as `$id`
  when something links to it, its properties its own and its supertypes'. A value object of a type that specializes
  the one expected names its schema, `{"$schema": "Circle", "radius": 1}`, which the store resolves on writing and on
  reading, and which must be a value object schema that specializes the type expected; a value of a name that names no
  schema is plain data, held as it is.
- Only a `create` mutation creates an object. A reference never creates one.

- `Plain` : for each schema element `OfX`, `Plain.ToPlain.OfX` and `Plain.FromPlain.OfX` implement `Visitors.OfX` and
  convert between values and plain data (dicts, lists, strings, numbers, booleans, null). `Plain.ToPlain(store)(schema,
  value)` and `Plain.FromPlain(store)(schema, plain)` dispatch on the schema's kind; the store names the schemas of the
  objects written, and builds the objects read. `Schemas.OfNative` converts natives to forms plain
  data can hold (`bytes` as base64 text; non-finite floats as the strings `NaN`, `Infinity`, `-Infinity`), so text
  encodings never handle that themselves. An object's plain form includes its
  adjacencies; linked objects appear as transaction symbol references, not nested content. Deserializing a snapshot
  that references an object it does not contain is an error.
  An object snapshot is `{"root": symbol, "objects": {symbol: object}}`. Each object maps property names to plain
  values and adjacency names to lists of entries; an entry maps the other links to references and the entry properties
  to plain values (the object's own link is implied). A reference is `{"$ref": symbol, "$schema": name}`, or
  `{"$ref": symbol}` to a value object. Symbols are assigned in the order objects are first referenced, value objects
  included. `Plain.ToPlain(store).OfObject` includes only the root, so its references
  are unresolved; `Plain.ToPlain(store).Reachable` includes every object reachable through adjacencies. An entry appears under
  each object it links, and reading counts it once: by value where the relation has a `unique` clause, and in an open
  relation the k-th entry equal to a given one in one list is the k-th in another. A one-link relation's entries
  are written once, with their owner, so their value objects may have `$id`s and entries of their own.
- Open-world reading (see Resolved, Reading open-world data): a property that no schema declares, of a reference
  object, a value object or an entry, is kept as its plain data and written back after
  the declared properties and adjacencies, in the order read; `Proxies.undeclared(value)` reads it. Reading with
  `closed=True` (`{ closed: true }` in TypeScript) refuses it with `DecodeError`, as every read did before. A key
  starting with `$` is never an undeclared property, and an undeclared property cannot hold a reference ("an undeclared
  property cannot hold a reference").
- `JSON` : `JSON.ToJSON(store)(schema, value)` returns JSON text and `JSON.FromJSON(store)(schema, text)` rebuilds values;
  both mirror `Plain` (`.OfNative`, `.OfObject`, `.Reachable`). Output is strict JSON (RFC 8259) with key order kept;
  input with NaN / Infinity literals or duplicate keys is rejected. A number that is not an integer is read as a
  `Plain.Number`, which keeps its text as read and is written back as it (a declared float converts it), so that
  plain data no schema types round-trips exactly; a `Plain.Number` whose text is not a JSON number (YAML's `.inf`)
  raises `ValueError` when written as JSON.
- `YAML` : `YAML.ToYAML(store)` / `YAML.FromYAML(store)`, mirroring `JSON`. Requires PyYAML (the `yaml` extra), imported
  only when used. Loading follows the YAML 1.2 core schema rather than PyYAML's YAML 1.1 defaults: only `true` /
  `false` are booleans, `010` is ten, `1:30` and unquoted dates are strings. Duplicate keys, multiple documents,
  non-string keys and non-plain values (e.g. `!!binary`, `!!set`) are rejected. Dumping quotes any string a YAML 1.1
  or 1.2 reader would misread and never emits aliases. A float is read as a `Plain.Number`, as JSON reads one.
- JSON and YAML are thin text encodings of `Plain` data.

### Decoding errors

Every problem in the data being decoded raises `Errors.DecodeError`, a subclass of `ValueError`. This covers
`JSON.loads`, `YAML.loads`, `Plain.FromPlain`, `JSON.FromJSON`, `YAML.FromYAML` and `Schemas.OfNative.Data.from_plain`.
Mistakes in the calling program keep their usual classes, e.g. a root schema that is not an object schema raises
`TypeError`.

- `reason` is one line of text with no location in it.
- The location is `line` and `column` for text (1-based, counted in code points), or `path` for plain data, e.g.
  `$.objects.s0.addresses[1].label`. Keys that are not identifiers are written in brackets, as JSON strings:
  `$.objects["my key"]`. A problem may have no location, e.g. undecodable bytes.
- The message is `line 3, column 7: reason`, or `$.path: reason`, or just the reason.
- If text has several problems, the first in the text is reported. A snapshot is checked in a fixed order that every
  binding follows: its shape, then the references (inferring each object's schema), then each object's keys and
  values in snapshot order, and last any object nothing references.
- Nothing is built when a `DecodeError` is raised: a snapshot's shape, references and native values are all checked
  before any builder is called.
- Reasons and locations are identical in every binding, with one exception. For YAML syntax errors (and for
  constructs that one parser accepts and another rejects), the reason text and location come from each binding's
  parser. The framework's own YAML profile is identical: one document, string keys, no duplicate keys, no tags except
  `!`, `!!str`, `!!seq` and `!!map`, and no undefined aliases.
- Bytes are decoded as UTF-8, UTF-16 or UTF-32, detected as JSON specifies (RFC 8259 and its predecessors) for both
  JSON and YAML input. Undecodable bytes give `input is not valid <encoding>`.

## Value objects and reference objects

Implemented, except where a bullet says otherwise. This lifts the earlier decision that a value object has no identity
and no adjacencies, so that an object can be composed of parts that take part in relations (a component's ports, a
schema's properties). The terms are to replace "value object" and "object" throughout the API's messages and these
documents.

- **Every object has an identity**, and any object can be linked by relations. What distinguishes the two kinds is
  ownership, and the schema says which kind it describes: `Schemas.OfObject.Builder().ref()` marks a *reference object
  schema*; an object schema without it is a *value object schema*. A singleton's schema is a reference object schema.
- **A reference object** stands on its own: a snapshot writes it once among its `objects`, under its symbol. A
  snapshot's root is a reference object, and a store's builders (`store.<Name>()`) make only reference objects. A reference
  object schema is never a property's type, nor an entry property's: `validate()` reports it ("a reference object schema cannot be a property's
  type"). Reference objects are reached through relations only.
- **A value object** is held by a property whose schema is a value object schema, and belongs to that one owner, a
  reference object or another value object.
  `Visitable.owner()` gives a value object's owner, and None for a reference object.
- **A value object may have adjacencies**, and its entries link it like any object. The decision "a value object cannot
  have adjacencies" is dropped. A value object's schema follows from its owner's, so a value object schema needs no
  registration, and a link to a value object carries no `$schema`: `{"$ref": "s3"}`.
- **Ownership is exclusive and deep.** Editing a value object through its owner's builder keeps its identity. Setting
  it into another owner, or `clone()` of its owner, copies it with a new identity, with the entries among the copied
  objects (re-linked to the copies) and a copy of each entry that links them to objects outside. Clearing the property,
  or replacing its value, removes the value object and every entry linking it.
- **Entry properties may be value objects, never reference objects.** Such a value object is owned by the object that
  added its entry, is written nested in the entry, and keys and compares the entry by its properties. Where the entry
  links two objects or more, it cannot have adjacencies, since the entry is written under each object it links ("a
  value object held by an entry cannot have adjacencies"); a one-link relation's entry is written once, so its value
  objects may.
- **Value objects are written nested**, inside their owner, with their adjacencies nested in them as a reference
  object's are. A value object that something links to carries its symbol, `"home": {"$id": "s3", "number": "1"}`,
  and is referred to by it, `{"$ref": "s3"}`; one that nothing links to has no `$id`. Symbols are
  assigned in first-reference order, value objects and reference objects alike. A reference object that only
  references to its value objects reach carries its own `$schema`.
- **Reachability goes through value objects**: their entries are followed as a reference object's are, and an object
  reached that is a value object brings in the reference object that owns it, which is where it is written.
- **Decoding** rebuilds a value object through its owner's builder, and finds it again to link it with
  `Store.member(instance, name)`, the value an instance holds in a property; a `$ref` to an `$id` resolves to that value object.
- **Value objects compare deeply**: by their properties, recursively, and by their entries, whose links to reference
  objects compare by identity and to value objects deeply. Their identity does not take part. Reference objects
  compare by identity when linked. A link from one value object to another within the two compared objects compares
  by where the target is, the path from the object compared, so that a copy equals its original.
- **Proxies keep value objects read-only**, with adjacencies set through the owner's builder, e.g.
  `.home(lambda r: r.number("1").ports(lambda x: x.port(p)))`.

## Names and specialization

These replace unions and intersections (`OfUnion`, `OfIntersection`), whose values were records keyed by branch or part
name (Resolved, `Intersects` and `Unions` replace `OfIntersection` and `OfUnion`, as amended there by `Specializes`, and
Values are classified).

- **A name is a type and nothing else** (`OfName`); what specializes it gives it shape. `Specializes(specific,
  general)` states that every `specific` is a `general`, held by `specific` (`specializes`) and seen from `general`
  (`specialized_by`). Nothing closes a name: a later module adds a type that specializes it without touching it.
- **A type's properties are its own and its supertypes'.** `Schemas.supertypes(t)` and `Schemas.subtypes(t)` follow
  `Specializes`, nearest first; `Schemas.properties(t)` gives each property with every statement of it, the type's own
  first, and `Schemas.declared(t)` each by its nearest statement. A property stated more than once is of every type
  stated for it, and one whose stated types share no value can never be present, which `validate()` reports as a
  finding, not a refusal.
- **A value of a type that specializes the one expected names its schema**: in memory, a value object's
  `schema_name()`, which it gives every visitor through `identify`; on the wire, `{"$schema": "Circle", ...}`. The store
  resolves the name, writing and reading, and the schema must be a value object schema that specializes the type
  expected ("'Card' is not a value object schema", "'Meta' does not specialize 'Reach'"). A value of the type expected
  names nothing, so data written before a type was specialized reads the same.
- **A value of a name is a value object of a type that specializes it, or plain data.** One that names no schema is held
  as it is, as a value of a type this implementation cannot read is, and compared by wire value; validation reports it
  as unknown, not as a problem.
- **A type's adjacencies are its own and its supertypes'** (`Schemas.adjacencies(t)`, each by its nearest statement), so
  a reference object of a type that specializes another fills the links its supertypes' adjacencies do: a `Car`
  where `Vehicle` declares `drivers` via `vehicle` holds those entries as its own (`car.drivers`), fills `vehicle`
  (`.vehicle(car)`, `.vehicle.of(Car, spec)`), and is in `store.extent("Vehicle")`. A link's reference names the
  object's own schema (`{"$ref": "s1", "$schema": "Car"}`), as it always has. `validate()` reports, as findings, an
  adjacency that a type and a supertype state differently ("adjacency 'drivers' is stated differently by 'Bus' and
  'Vehicle'"), and a name that is a property of one and an adjacency of another.
- **Proxies and builders** read and set a type's properties as its own (`car.mass`, `.mass(1200)`), and build a value
  of a type that specializes the property's with that type given as itself, `.reach.of(Email, spec)`.
- **Packed forms are the bindings'.** A generated binding may represent a value of a name the way its language does
  (`std::variant` or RTTI in C++, a tagged union in SystemVerilog, a discriminated union or a subclass in TypeScript);
  the classified form above is the neutral one.

## Lists

A list, a dict or a map is an adjacency's entries, never a property's value: `OfIndexed` is gone (Resolved, The schema
vocabulary is refactored for open-world modeling, which decides what follows: one-link relations, sets and lists by
`unique`, the wire form, deduplication, and extents giving way to constraints).

- **A list is a one-link relation of its own**, declared inline in its owner's adjacency, its entries holding the
  values: `r.name("tags").me("owner").of(lambda rel: rel.links("owner").properties(text("value")))`. Without a
  `unique` clause it is open, a list in the order added, equal entries kept; with one it is a set, keyed by the
  properties the clause leaves out (`OfRelation.Data.key`): `.properties(text("key"), text("value")).unique("value")`
  is a dict, and `i`, `j` and `value` with `unique("value")` a matrix.
- **Entries hold the owner's values.** A value object a one-link entry holds belongs to the entry's owner: it has an
  identity, may have entries of its own, nested lists among them, is copied with its owner and removed with its
  entry, and is written nested in the entry, with its `$id` when something links to it. A two-link relation's entry
  holds value objects without adjacencies only (Value objects and reference objects).
- **Proxies read a list as its adjacency**: iterate its entries, index them by position (`tags[0]`), project them by a
  property (`tags.project("value")`), and find one by its key (`attrs.at("gain")`, `matrix.at((1, 2))`). A builder
  adds entries (`.tags(lambda e: e.value("a"))`), and edits or removes them through `adjacency(name, callback)`,
  `Visitors.OfAdjacency`'s `entries`, `add` and `remove`; an edited value object keeps its identity.
- **Over the wire, a list is an array of entries**, `"tags": [{"value": "a"}]`, sorted by the key where its values
  are ordered (Serialization). Reading counts an entry once however many lists repeat it.
- **Validation** checks each entry's values at the path `label.tags[0].value`, and a keyed list's key as a `unique`
  clause (Cardinality).
- **Comparison**: an open list's entries compare in order, and a set's as a set (Equality). Lists are not ordered
  against each other: they are equal or incomparable.
- **No bound is part of a list.** An array's size, a capacity or a tensor's shape is a constraint on the type of the
  property that keys the entries, which constraints (planned) will express; until then nothing checks it.

## Native types

Native types and their widths are implemented, and written over the wire by their meta-schema (see Meta-schemas).

- **Native types are tokens, `{format, name}`** (`Schemas.OfNative.Token`). A format is a language or a neutral vocabulary; `basic` is the
  neutral one, with the names `bool`, `int`, `float`, `str` and `bytes` (the names of mbse-expressions' Basic
  dialect). `{format: 'python3', name: 'int'}` and `{format: 'typescript5', name: 'BigInt'}` are the host types of the
  two implementations (a `python3` token names one of the basic types, by Python's name for it: `bool`, `int`,
  `float`, `str`, `bytes`; any other is a problem, "python3 has no type 'decimal.Decimal'"), and other formats name other languages' types (`{format: 'ccpp', name: 'int32_t'}`). An
  implementation reads `basic` tokens and its own format's; a value of a token in any other format is held as plain
  data (below). Responsible code keeps Basic on one side or both: it holds `basic` tokens in memory, or
  writes them over the wire. Snapshots written that way are byte-identical across implementations, and the conformance
  corpora use only `basic`; a token in a language's format is a deliberate choice to be read by that language only.
- **`OfNative.Data` holds its token**, in memory as on the wire, so a schema can name a type that no implementation
  here has. A host type given to the builder or the data (`OfNative.Data(int)` in Python, `OfNative.Data(BigInt)` in TypeScript) is
  shorthand for the `basic` token it corresponds to, `{format: 'basic', name: 'int'}`; a token in another format is
  given explicitly. Values are converted through the host type the token maps to. `OfNative.Data.type` is that host
  type, or none, and `host()` raises `TypeError` for a token this implementation cannot read ("the ccpp type
  'int32_t' has no type in this implementation"). A value of such a token is held as its plain data, read and written
  as it is and compared by wire value, and `Check` reports it as unknown (see Resolved, Reading open-world data). The
  token itself is valid: `validate()` reports only a token without a format or a name, or a `basic` name that Basic
  lacks.
- **A native may have a width**, in bits (`bits`) or in bytes (`bytes`), at most one of them, a positive int. The width
  is size only: how the bits are interpreted (signedness, encoding, float format, text encoding), and so whether a
  value fits, is not the schema's, and values are not checked against it. mbse-expressions' value domains interpret it.

## Meta-schemas

Schemas are data: every schema is a reference object of its kind's meta-schema, `Schemas.OfX.Schema` (named
`Schemas.OfObject` and the like, parameters' `Schemas.OfParameter` included), and every reference to a schema is a
link, so schemas are written, read, validated and compared like any other objects (Resolved, `Intersects` and `Unions`
replace `OfIntersection` and `OfUnion`: a property's type is a link, every reference to a schema a link, and the
schemas themselves the reference objects).

- **Meta-relations link schemas**: `Schemas.Properties` (`owner`, `type`; `name`, `description`) for an object's or a
  relation's properties; `Schemas.Specializes` (`specific`, `general`;
  `description`); `Schemas.Adjacencies` (`owner`, `relation`; `name`, `me`, `description`); `Schemas.Applies`
  (`application`, `of`); `Schemas.Parameters` (`owner`, `parameter`), a parameter being a reference object of its own,
  whose `Schemas.Typing` (`parameter`, `type`) entry exists only where it has a type; and `Schemas.Defines` (`module`,
  `schema`; `name`). Each but `Defines` is open, so from either end its entries are a list, in declaration order; a
  module's definitions are keyed by name (`unique("schema")`), so written sorted by it.
- **What refers to a schema is held by the schema that refers to it.** A kind's meta-schema lists its own properties,
  ending with its `description`, then its lists, starting with its `parameters`, then the ends at which it is referred
  to (`typed`, `applied`, `typed_parameters`, `modules`, `specialized_by`), which are implied: nothing writes them, as
  KerML keeps no inverse of a typing, an application or a specialization, and a builder ignores entries added to them.
  Values a schema holds alone are one-link listings: a relation's `links` and `uniques`, an application's `arguments`
  (`name`, and a native `value` or a `term`), a form's `attributes` and `arguments`. What is absent, false or empty is
  left out. Reading refuses a list that names a member twice (`property 'p' is listed twice`).
- **A module defines named schemas.** `Schemas.OfModule` is a kind of its own, with its data, builder and Spec
  (`OfModule.Builder().name("crm").defines(lambda d: d.name("crm.Contact").schema(Contact))`), a reference object of
  `Schemas.OfModule.Schema` whose `defines` are entries of `Schemas.Defines(module, name, schema)`. A schema keeps its
  own name, and a module defines it under that name: `validate()` reports a schema defined under another name, and a
  name defined twice. `Modules.module(schemas)` builds one, refusing an unnamed schema, and `Modules.schemas(module)`
  gives its schemas by name. A module is written in a store of schemas, `Reflection.of(store)`:
  `Plain.ToPlain(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, module)`, or `Modules.write(store, schemas)`,
  and read with `Plain.FromPlain(...)` or `Modules.read(store, plain)`, which refuses what `validate()` reports.
- **A snapshot holds the module's schemas, each under its name.** A named schema's symbol is its name (`symbol()`), an
  unnamed one's is generated (`s` and a number, skipping a name taken), and two objects that claim one symbol are
  refused. The snapshot holds the module's schemas and the unnamed schemas and parameters they reach; a named schema
  the module does not hold is referred to by name alone (`{"$ref": "Phone", "$schema": "Schemas.OfObject"}`), and
  reading resolves it among the schemas the store registers (`outside`), refusing a name the store does not register
  (`unresolved reference`) or of another kind. Recursive schemas, named or not, are links like any other.
- **One schema is a snapshot of its own too**, rooted at it: `Plain.ToPlain(Reflection.of(store)).Reachable(
  Schemas.OfObject.Schema, schema)`, and read back the same way, so other data can refer to schemas by link
  (mbse-patterns' predicates name their symbols' schemas so).
- **Meta-schemas are defined in code**, never read from data, and bound to the schema data classes (`Bindings`), so
  that a store of schemas builds schema data when it reads; the DSL builders, whose methods (`properties(*specs)`)
  would clash with the visitor protocols (`properties(callback)`), are not involved.
- **A schema may hold itself**, as a node holds a list of nodes. Validating it reports each problem once.

## Reflection: schemas as objects

Codegen and other transforms (mbse-patterns) match schemas, not data: a predicate's symbol is declared with the schema
of what it binds, and the predicate itself says which objects match. To bind a schema, a symbol is declared with its
kind's meta-schema (`Schemas.OfObject.Schema`, named `Schemas.OfObject`, and the like for `Schemas.OfNative`,
`Schemas.OfName`, `Schemas.OfApply` and `Schemas.OfRelation`).

- **A schema is a reference object of its kind's meta-schema**: `identity()` (Python's `id`, TypeScript's
  `"schema N"`), `schema_name()` (the meta-schema's name), `symbol()` (its name, or none), `owner()` (none) and
  `accept(visitor)`, which writes its properties and, as the entries of its adjacencies (read with `entries_of`), links
  to the schemas it refers to. `Reflection` supplies `accept`, since this module cannot import it.
- **`Reflection.of(store)`** is a store whose objects are schemas: it registers the meta-schemas and meta-relations,
  builds schema data by their bindings, and resolves a reference a snapshot does not hold by name in `store`. Each
  meta-schema's extent is the schemas of its kind that `store` registers, and the named schemas they refer to (found by
  following the types and relations each refers to), in name order (names that tie in the order reached), as the store
  registers them when the extent is asked for, so a schema registered later is among them. It reads no data.
- **A native's token** is written `format` and `token`, so that `name` is a schema's name in every kind (0.8).

## Paths

`Paths.of(store)` names every object a store's roots reach, so that diffs, traces and logs name objects across runs
(mbse-patterns' transforms key their steps by paths).

- **Roots are named.** A schema of a store of schemas (`Reflection.of`) is named by its name, and a singleton by its
  global name; the schemas come first, in name order, then the singletons, in global-name order.
- **Other objects are named by route**, the first that reaches them, breadth first through each object's entries
  (adjacencies in their schema's order, entries in order). A step is `/adjacency[key]`: the entry's key is the property
  values that a unique constraint of its relation declares with the object's own link (`phones[label="home"]`), else
  its position (`items[0]`); an entry of a relation of more than two links names the link (`/enrolled[0].course`). A
  key writes a string as JSON does, an integer in decimal and a boolean as `true` or `false`; another type makes the
  key positional.
- **A path survives** a change that does not touch the route: a property set, an object added elsewhere, an entry
  added after a positional one. Renaming a root, or inserting an entry before a positional one, changes the paths
  under it. `paths.find(path)` gives the object at a path; both raise `LookupError` for what they do not hold.

## Expressions

Constraints are serializable expressions, kept beside the schemas in
[mbse-patterns](https://github.com/pitaman71/mbse-patterns), which also validates data against them and queries stores
by them. Expressions are a separate package, [mbse-expressions](https://github.com/pitaman71/mbse-expressions), which
depends on this one: its expressions are ordinary objects with registered meta-schemas, so this package serializes,
validates and compares them like any others. See its `docs/EXPRESSIONS.md` for the expression kinds, the core vocabulary
and evaluation.

Nothing in this package evaluates expressions: a value names its schema where it is not the type expected, so neither
decoding nor validation needs an evaluator. Anything here that comes to evaluate constraints will take an evaluator from its caller rather than
import one, so the dependency keeps pointing one way.

## Parametrics

Status: declaring, applying and writing parameters is built (0.7), and so is evaluating them for equivalence, through
an evaluator the caller gives (0.7.1). Validation no longer evaluates terms: the extents it evaluated went with
`OfIndexed` (Resolved, The schema vocabulary is refactored for open-world modeling). What is not built yet is listed
below.

A parameter is a variable of a schema, or of anything else that declares it, that is determined where that element is
referred to, not by data. mbse-patterns' symbols are the other kind of variable: a predicate's symbol ranges over a
store's data, and its parameters are given where the predicate is applied. In the terms of
[MBSE.md](../MBSE.md#what-a-specification-is-made-of), an argument is a value constraint (`rows = 3`) and a parameter
without one is an unrestricted variable, so inferring a shape (a concatenation's length, the sum of its parts') is
resolving constraints.

### Decided

- **No defaults.** A parameter given no argument stays unbound.
- **A parameter is a variable whose binder is a schema** (or, elsewhere, a predicate, a statement, a definition).
  Its `OfParameter` declares it; a reference to it is an ordinary variable, mbse-expressions' `OfVariable` (or a
  dialect's `identifier`), resolved by name to the innermost binder that declares it, as a `let` or an `import`
  resolves its names. A parameter shadows the same name declared further out. (This replaces an earlier decision, that
  a reference holds its parameter by link: within a binder the name resolves to exactly one declaration, which is the
  link, and a reference reads the same in a schema, in an expression and in a module.)
- **Parameters stay parameters in generated code.** Each target language expresses them as its own construct (a C++
  template parameter, a SystemVerilog `parameter`), not as values substituted before generating.
- **At a reference**, named arguments (positional ones went: `OfApply` binds by name only, Resolved), partial binding, arguments that depend on the referring
  element's own parameters, and equality after substitution, each to the extent possible.
- **Unknown is an outcome of validation.** Data checked against a schema whose unbound parameters it depends on is
  neither valid nor invalid there.
- **A term in a schema is written as a nested form**, `Schemas.Form`: mbse-expressions' `Terms.Form` is this class.

### Built

- **`Schemas.OfParameter` is an element**, like a property: a `name`, a `type` (a schema, or none for a parameter of
  any type) and a `description`. It is not a kind of schema, since no property's value is a parameter. A native's
  parameters are part of it, as its name is; a parameter compares by what it holds.
- **Every kind of schema binds parameters**: `.parameters(spec, ...)`, held in declared order as `parameters`, by name,
  as properties are. A parameter's scope is its binder, inline schemas nested in it included. `validate()` reports
  reserved names and bad types and descriptions; it cannot see which names a term refers to, so a variable no
  enclosing binder declares is for whoever understands the term's dialect to report (mbse-expressions).
- **A term stands where a literal does**: a native's `bits` and `bytes` each take an int or a term. A term is anything with `form()` and `dialect()`, as mbse-expressions' terms are, or a
  `Schemas.Form`: `Form(kind, attributes, arguments, dialect)`, native attributes by name and forms as arguments, the
  dialect given at the root. `Form.of(term)` gives a term's form. `validate()` checks a form's shape and leaves a
  dialect's term to its dialect.
- **`Schemas.OfApply` refers to a parametric schema with arguments**: a type, built by `.of(schema)` and
  `.argument(name, value)` or `.arguments(**values)` (TypeScript: `.arguments({ name: value })` or a `Map`), by
  parameter name only.
  An argument is a native value or a term. Applying with some arguments leaves the others unbound (partial binding); an
  argument may be a term over a parameter of the application's own (`Square[n] = Matrix(rows=n, cols=n)`, dependent
  arguments). `validate()` reports unknown parameters, literal arguments of the wrong native type and arguments that
  are neither, an application of itself, and the applied schema's own problems. An application is equal to itself
  alone, as other schemas are. mbse-patterns' `OfApply` applies a predicate the same way, so the two share a name.
- **Data of an application is data of its applied schema.** `Schemas.structure(type)` follows applications to the
  schema that gives a type its structure; proxies, snapshots, validation, comparison and bound classes all read and
  write through it, wherever a type stands: a property, an entry property.
- **Modules write all of it** (see Meta-schemas): a kind's `parameters`, each a parameter object, a width's term in
  the native's `terms` (`{"terms": {"bits": {...}}}`), and an application's `of`, a link, and `arguments`,
  `[{"name": "rows", "value": {"int": 3}}, {"name": "cols", "term": {...}}]`. A form is
  `{"dialect", "kind", "attributes": [{"name", "value"}], "arguments": [{"term"}]}`, each attribute's and argument's native value
  by its basic type (`{"float": "NaN"}`, `{"bytes": "AA=="}`). Reading gives forms back, or what the caller's `make`
  makes of each (`Modules.read(store, plain, make)`), e.g. a dialect's terms.

- **A term's value comes from an evaluator the caller gives** (`Schemas.Evaluate`, see Expressions):
  `evaluate(term, scope)`, the scope the values of the parameters in scope by name, gives the term's value, or none
  where it is unknown. This package evaluates nothing itself.
- **Scopes are lexical.** Within a schema, its parameters are in scope, and so, for an unnamed schema, are those of the
  schema it stands in; a named schema is a scope of its own. Its own parameters shadow those further out. An
  application's arguments are evaluated in the scope the application stands in and become the values of the applied
  schema's parameters; one with no value leaves its parameter unbound.
- **Validation evaluates no term.** `Validators.Check(store)(schema, value)` checks an application's data as its
  applied schema's; a width is size only, and a bound on a list's index is a constraint on its type (Lists), so
  nothing in a schema is checked against a term's value. Its `Outcome` still holds `unknowns` (Validators).
- **Equality after substitution**: `Schemas.equivalent(a, b, evaluate)` follows applications to the schema they apply
  and the values they give its parameters, each application's arguments evaluated with the values given its own
  parameters, so `Square(4)` and `Matrix(4, 4)` are equivalent where `Square[n]` applies `Matrix(n, n)`. Two types are
  equivalent when they apply the same schema (natives by value) with the same parameters bound to the same values; the
  answer is None where it depends on a value that is unknown.

### Not yet built

- **Substitution as an operation**: applying literal arguments to give the schema they determine, for code that
  needs a concrete schema. Nothing needs it yet: equivalence compares values, and generated code keeps the parameters.
- **Symbolic equality**: two applications whose arguments are the same unevaluated terms (`Matrix(n, n)` within two
  schemas) are not known to be equivalent.

### Later, elsewhere

- mbse-expressions: schemas as binders, so that `free` and validation's "bound" see their parameters; the free names of
  the terms a schema holds; an evaluator for those terms; a `make` for modules.
- mbse-patterns: a predicate's parameters become `OfParameter`s, and applying one binds its symbols and its parameters
  apart (today both are one positional list). Both are variables the predicate binds; they differ in what
  determines them, data or the application.
- mbse-programs: statements and definitions bind and refer to parameters.
- mbse-codegen-*: a parametric schema as each language's own construct. Where a language has no value parameters
  (Python, TypeScript), how to express one is a parameter of the generating step.

## Language bindings

Two implementations exist: `python3/` and `typescript5/`. Their APIs use the same names (snake_case included), the
same error classes and messages, and produce byte-identical JSON; a shared conformance corpus (`conformance/`) checks
that each reads the other's JSON and YAML back to the same graphs. Generated bindings (typed code per schema) will
live in separate repositories, one per target language (e.g. mbse-cpp, mbse-python, mbse-typescript,
mbse-systemverilog), each depending on this one as mbse-expressions does. Where a language forces a difference,
it is fixed here:

| Concept | Python | TypeScript |
|---|---|---|
| Importing the framework | `from mbse.Schemas.Framework import ...` (the `mbse` namespace package) | `import ... from "@mbse/schemas/Framework"` (the `@mbse` scope) |
| Native host types (for `basic` tokens) | `int`, `float`, `str`, `bool`, `bytes` | `BigInt`, `Number`, `String`, `Boolean`, `Uint8Array` |
| Own token format | `python3` | `typescript5` |
| Native widths | `int` | `bigint` |
| Native values | `int`, `float`, `str`, `bool`, `bytes` | `bigint`, `number`, `string`, `boolean`, `Uint8Array` |
| Plain mappings | `dict` | `Map<string, PlainData>` (order-preserving for every key) |
| Lists in proxies | `tuple` | frozen array |
| Keyed lists in proxies | `Mapping` (`m[key]`, iterates keys) | `Map`-shaped (`m.get(key)`, iterates entries) |
| Schema data equality | `==` | `.equals()` |
| Errors | built-in `TypeError`, `ValueError`, `AttributeError`, `KeyError`, `LookupError`, `NotImplementedError`; `Errors.DecodeError` | built-in `TypeError`; the others and `DecodeError` exported from `Errors`, with the same names |
| Callable entry points | `Plain.ToPlain(store)(...)`, `Plain.FromPlain(store)(...)` (objects with `__call__`) | functions with the per-kind forms attached |
| Keyword arguments | `ToJSON(..., indent=2)` | options objects: `ToJSON(..., { indent: 2 })` |
| Dynamic proxies | `__getattr__` | `Proxy`; JavaScript protocol probes (`then`, `toJSON`, symbols) are not schema lookups |
| Object identity | `id(self)` | a counter, never reused |
| Incomparable (`Comparison`) | `None` | `null` |
| JSON | `json` with strict options | own reader and writer reproducing Python's output; ints and floats kept distinct |
| YAML | PyYAML (optional extra), YAML 1.2 core loader | `yaml` package loader, own block emitter; the same quoting |

## Open questions

- **Where constraints attach.** A specification is constraints attached to the parts of a system they constrain, each
  held by a property named `requires` ([MBSE.md](../MBSE.md#what-a-specification-is-made-of)); mbse-patterns'
  predicates already hold theirs so. Which scopes a constraint attaches to (a schema, a property, a relation, an
  interface, a whole specification), and how attached constraints combine into one conjunction, is not decided.
  The elements that bind parameters (see Parametrics) are likely the same scopes.
- **Open-world modeling**: independent extension of schemas a module does not own, by intersections as subtyping
  (reference intersections, extents over parts), policies for undeclared properties (preserved, or extension
  properties declared elsewhere), and evolution that keeps data valid. A proposal, with its decisions and the work
  it entails, in [Open-world modeling](OPEN_WORLD.md).
- **The schema vocabulary, refactored for open-world modeling** (Resolved): its open questions, and the work it
  entails, in [Schema vocabulary](VOCABULARY.md).
- **Parametrics**, beyond the proposal (see Parametrics): type parameters now or later; equality of differently
  written applications that substitute alike (`Matrix(n, n)` and `Square(n)`); and what proxies accept for data
  whose shape depends on an unbound parameter.

Findings from the test plans (`python3/tests/TestPlan.md`, `typescript5/tests/TestPlan.md`) that need a design decision:

- Reserved names (F2): names starting with `$` are reserved for the wire format (see Resolved). Other property and
  adjacency names that collide with binding members (e.g. `create`, `accept`, or
  names starting with `_` in Python; `constructor`, `toString`, `then` in JavaScript) cannot be set through the DSL or
  read as attributes in some bindings, and `validate()` accepts them. Should schemas reject names that any target language reserves, or should bindings rename them?
- Concurrent builders (F4): two builders over the same object each hold a copy; the last `update()` wins and drops
  entries the other added. Is that the intended semantics of `update()`?
- Cloning self-loops (F5): `clone()` copies entries with the clone in place of the source, so a self-loop's clone
  links back to the original rather than to itself. Intended?
- Snapshots whose two ends disagree (F13) are accepted and restore the union of both ends' entries. Should
  deserialization reject them instead of leaving it to validation?

- Versioning schema names: whether a version is part of a name (`crm.Contact.v2`) or beside it.
- Equality edge cases listed in `EQUALITY.md` are proposals; confirm them.
- Multi-object snapshot naming: confirm `Plain.ToPlain(store).Reachable(schema, value)` /
  `Plain.FromPlain(store).Reachable(schema, plain)` (still marked PROPOSED in the example).
- Snapshot determinism: must two serializations of the same state produce identical output? Entries are now written
  with links and properties in the relation's declared order, and an adjacency's entries sorted by its key where the
  key is of ordered values, but symbols are numbered in first-reference order, and other adjacencies' entry order
  depends on history, so a round trip can renumber symbols (see the `FamilyTree` and `University` examples, which
  compare snapshots up to renumbering). Full determinism would need a canonical order for entries keyed by links, or
  not keyed at all.
- Uniqueness is global to a relation, but `Validators.Validate(...).Reachable` checks it only over the entries
  reachable from what was validated. Entries in another component that share only property values can go unchecked.
  Is a relation-wide check needed?
- Builder syntax proposed by the draft `Schemas.py`, to confirm:
  - `unique` clauses: `.unique('parent', 'key')`, one call per clause.
  - Singletons: `Schemas.OfObject.Builder().singleton('GlobalName')`.
  - `validate()` on each `Schemas.OfX.Data` returns a list of problems (empty when valid).
- Reading an object's entries back (e.g. a contact's phones), and removing an entry through a builder.
- Is "an owned child must be part of an ownership chain rooted in an object with a directory entry" still a
  well-formedness constraint under symbol-based serialization?

### Resolved

- **Reading open-world data**, as the user agreed (slice 1 of [Schema vocabulary](VOCABULARY.md), Plan):
  - undeclared properties are kept on reference objects, value objects and relation entries; a union value whose
    one key is not a branch is kept with no branch selected;
  - code reads them through `Proxies.undeclared(obj)`, a read-only mapping from name to plain value, which no property
    name can collide with; visitors pass them through `undeclared(callback)` on objects and entries;
  - they are written after the declared properties, in the order read;
  - they take part in equality, compared by wire value;
  - closed reading is a keyword of each reading call (`FromPlain(store).OfObject(schema, plain, closed=True)`, and
    `FromJSON` and `FromYAML` alike), raising `DecodeError` as before;
  - `Check` reports each undeclared property and each value held plain as an unknown ("x.foo: not declared by
    'Contact'"), and `Validate`, which reports problems, no longer reports them;
  - the JSON and YAML readers hold every non-integer number as a `Plain.Number`, its text as read; a declared float
    converts it, and a plain value keeps it; a YAML spelling with no JSON form (`.inf`, `+1.5`) raises `ValueError`
    when written as JSON;
  - a native in a format this implementation cannot read (`ccpp` `int32_t`) is held as its plain value, not refused,
    and `Check` reports it as an unknown.

- **The schema vocabulary is refactored for open-world modeling**, as the user decided, "studying SysMLv2", in these
  words:
  - "OBJECT Schemas.OfName - a name for a type, by itself nothing more";
  - "RELATION Schemas.Must(ta, tb) - type ta must be of type tb";
  - "RELATION Schemas.May(ta, tb) - type ta may be of type tb";
  - "OBJECT Schemas.OfParameter - a type parameter, also a subject of May/Must", and "RELATION Schemas.uses(type,
    param)";
  - "Schemas.OfAny - goes away"; "Schemas.OfIntersection - goes away (replaced by Schemas.Must)";
    "Schemas.OfUnion - goes away (replaced by Schemas.May)";
  - "Basic domains": OBJECTs `Schemas.OfText`, `Schemas.OfBinary`, `Schemas.OfInteger`, `Schemas.OfFloat`,
    `Schemas.OfDecimal` and `Schemas.OfEnum`, "the base palette on which concrete datatypes - even uint32_t and
    ieee754 etc. are based. Size restriction now becomes an intersection between OfInteger and OfBinary";
  - "OBJECT Schemas.OfRelation + OBJECT Schemas.OfAdjacency completely replaces OBJECT OfIndexed": "get rid of indexed
    entirely. Adjacencies emulate indexed things like dicts, maps, and lists. The index(es) are now relation value
    props and a shape constraint is expressed as prop parameters";
  - "OBJECT Schemas.OfObject, OBJECT Schemas.OfProperty, etc. remain untouched";
  - "a value object no longer holds a list of text": with `OfIndexed` gone, no property holds a list; a list, a dict
    or a map is only an adjacency's entries;
  - "subsumption vs. composition is a translation-time policy choice" (superseded below: subsumption only);
  - "flat unions and intersections are now the default".
  - `OfApply` stays ("keep OfApply for sure"): it binds a parametric schema's parameters;
  - "OfBinary has a width and OfEnum has members. OfInteger, OfFloat, OfDecimal default to infinite range, precision,
    and signed unless/until they are constrained by derived types";
  - `Must` and `May` are meta-relations of the schema, named, as the user chose: "RELATION Schemas.Intersects(ta, tb) -
    type ta must be of type tb" and "RELATION Schemas.Unions(ta, tb) - type ta may be of type tb" (KerML's Intersecting
    and Unioning; `Conjoins` and `Disjoins` were considered, and KerML's Disjoining means two types share no instances).
    Each names its variant: "RELATION Schemas.Intersects(ta, variant_name, tb)" and "RELATION Schemas.Unions(ta,
    variant_name, tb)";
  - "any relation, even a meta-relation, is stored as adjacencies which can be added later", so a module refines a
    type it does not own by adding an entry;
  - "unions are open - we don't presently have a way to close them";
  - with flat unions and intersections the default, subsumption only ("subsumption only - I think", then agreed): a
    `Car` is a `Vehicle` wherever one is expected, and reads `car.mass`; composition (`car.Vehicle.mass`) is not a
    policy;
  - a derived type constrains the palette by "constraints *on* the derived type typically";
  - flat in memory, tagged by `variant_name` on the wire, so that alike variants (two datatypes on `OfText`, an integer
    and a float in JSON) are told apart without inference;
  - equality by value belongs to the palette and the datatypes built on it; ownership is a property of an adjacency
    or a property;
  - "a reference object schema cannot be a property's type" remains: "the right way to do this is a relation not a
    property", so a property always owns its value, and referring to an object is a relation's;
  - `.ref()` stays ("ref stays"): it marks a schema whose objects stand alone, reached through relations only;
  - lists, dicts and maps as adjacencies mimic the behavior `OfIndexed` has as built: the index is the key a
    `unique(S)` clause declares (the properties outside `S`), positional when it is an integer and keyed otherwise,
    with no marker of its own;
  - an adjacency's entries are written as an array of entries, each an object of its properties, sorted by their key
    where a `unique` clause gives one and in insertion order otherwise; no compact forms (`["a", "b"]`, `{"k": v}`);
  - the adjacency contract is kept ("Iterable over full relation entries"); in codegen, "a relation whose properties
    boil down to a tuple of integer-like-things should be automatically promoted to an indexable. Similar cases may
    be inferred if unambiguous for map, dict, etc.";
    a promoted indexable iterates over entries, "to keep it simple";
  - a relation may have one link, its entries holding values for their one owner, as the user decided ("eliminating
    OfIndexed necessitates (a)"): a list of plain values (text, numbers) is a one-link relation whose entries hold a
    value, which no second object stands for;
  - "whether it is a set or a list depends entirely on the use of `unique`. Absent unique, it's an open relation": a
    relation with a `unique` clause holds a set of entries (an entry equal to one held is one entry), keyed from an
    end as `OfRelation.Data.key` gives; a relation without one is open, and from each end its entries are a list, in
    the order added, equal entries kept, its index their position ("index is implied", as `OfIndexed` as built has
    it), stored nowhere. A list is declared inline in its adjacency, by the relation builder's lambda ("you can use
    lambda builder shorthand within the adjacency so the relation doesn't need a separate decl"):
    `r.name("tags").me("owner").of(lambda rel: rel.links("owner").properties(text("value")))`. Code generators name
    such a relation where they need one;
  - "relation entries may be written on every named adjacency. If for any reason entries appear for the same relation
    on multiple lists, deserialization must dedup the entries according to `unique` if present or value if not": an
    entry is written under each object it links, as now, and reading counts it once: in a relation with a `unique`
    clause, entries equal by value are one (the set); in an open relation, the k-th entry equal to a given one in one
    list is the k-th in another, so equal entries the lists repeat are not merged;
  - extents go "completely away in favor of shape constraints": a bound on an index, a capacity or a tensor's shape is
    a constraint on the type of the property that keys the entries, not part of the schema;
  - the schema model's own lists, as adjacencies, need only a consistent order ("declaration order or key sorted order,
    as long as it's consistent"). Sorting them by name proved inconsistent: a schema read back from a module would
    write its objects' properties in another order than the schema built, and the order of a key's tuple (`at`) and
    of entries sorted on the wire would change with its links'. So the user chose declaration order: a schema's member
    lists (parameters, properties, links, branches, parts, adjacencies, uniques, applications' arguments, and a form's
    attributes and arguments) are open relations, lists in declaration order, so that a schema read back equals the
    one built; only a module's schemas are keyed by name and sorted by it; and reading refuses a member name listed
    twice, as validation would;
  - `OfApply` binds by name only ("OfApply - bind by name only"): positional arguments go, `.arguments` takes them by
    name;
  - the work is split as the user agreed: 3a one-link relations, and value objects held by entries having
    adjacencies; 3b lists as relations beside `OfIndexed`; 3c the schema model's lists as adjacencies (the module
    format); 3d `OfIndexed` removed;
  - "make the adjacency handle it": iterating an adjacency gives its entries, and the adjacency projects them by a link
    name, giving that link of each entry: `for entry in p1.friends`, `for p1 in p1.friends.friend`. "The projection
    name *is* the adjacency's link name by design", and "adjacency offers projections for links and values": an
    adjacency's named members are its relation's links and properties (`contact.tags.value`, a list's values), and
    nothing else of its own (in Python, dunders only; in TypeScript, symbols); indexing gives the entry (`tags[0]`);
    entries are added through the owner's builder;
  - amended, as the user agreed: projection is a method, `project(name)` ("perhaps projection should be a method
    `.project(name)` rather than an attribute of the adjacency"), and lookup by key is `at(key)` (a `KeyError` for
    none), so no link or property name can collide with anything; the adjacency member stays a tuple (a frozen array
    in TypeScript) of its entries, indexed by position, with these two methods. An adjacency's key is the
    complement of the first `unique(S)` clause, in declaration order, whose complement holds the owner's link, less
    that link; with no such clause, or an empty key, there is no `at`;
  - `Paths` reads `unique(S)` backwards (`S` as the key, where the links and properties outside `S` are), which the
    user confirmed is wrong; it is fixed to read keys as adjacencies do (`OfRelation.Data.keys(me)`, the first of them a
    path can write), and paths, not identities, keep naming objects for transforms (the user: "we can keep paths"):
    identities do not survive a reload, and paths survive a model rebuilt from its source. Relations declared with the
    backwards reading (mbse-codegen-python's `Codegen.Defined`, `unique(output, name)`) are corrected where their
    repositories adopt this release;
  - the palette models a standard, ISO/IEC 11404 (General-Purpose Datatypes), rather than inventing one, as the user
    agreed: 11404 characterizes a datatype by its values and properties (its conceptual notion), apart from its
    implementation in an environment, which is what dialects of IEEE 754, IEEE 1164 and each language's built-ins
    model, refining the palette. The user decided further: the palette uses 11404's names, follows the standard where
    it differs from what was listed (its boolean is a primitive, not an enumerated, so `Bool` as an `OfEnum` is
    superseded), and models all of 11404's datatypes now, not only the six listed. One intentional dispensation, as the
    user decided ("keep the atomic as an intentional dispensation"): character string, bit string and octet string,
    which 11404 defines as sequences, are atomic in the palette, not adjacencies of characters, bits or octets;
  - the meta-schemas use the palette directly: names are `OfText`, widths and bounds `OfInteger`;
  - a boolean is a built-in `OfEnum`, `Bool`, of the members `false` and `true`, written in JSON and YAML as their own
    `true` and `false`, so that the corpora stay byte-identical;
  - proxies hold each palette datatype's host type, as today: `OfText` as `str` and `string`, `OfInteger` as `int`
    and `BigInt`, `OfFloat` as `float` and `number`, `OfBinary` as `bytes` and `Uint8Array`, `OfEnum` as its member's
    name, `Bool` as `bool` and `boolean`, and `OfDecimal` as Python's `decimal.Decimal` and, in TypeScript, which has
    no decimal, as its text, written as a JSON string so that it stays exact in both;
  - "a value object held by an entry cannot have adjacencies" "should go": an entry is written once, with its owner, so
    a value object it holds is written once too, and an inline type held in an entry may have properties of its own;
  - what a schema holds as lists today (an object schema's properties and adjacencies, a union's branches, a
    relation's links) become adjacencies;
  - the palette is not defined in mbse-schemas: "I don't actually care if we define these in Schemas at all" (of
    `OfText`, `OfBinary`, `OfInteger`, `OfFloat`, `OfDecimal`, `OfEnum`). The ISO/IEC 11404 datatypes are defined
    entirely in mbse-expressions' 11404 dialect, with `OfName`, `Intersects` and `Unions`, together with their
    operations; mbse-schemas names a datatype by an `OfName` and knows nothing of its values. This supersedes, above:
    the palette as objects of mbse-schemas, the meta-schemas using it directly, `Bool` built in, proxies holding its
    host types, and equality by value belonging to it (it belongs to the 11404 dialect);
  - "commensurate with open-world design, unknown properties and untyped or undertyped values should be representable
    in memory and roundtrip back to wire format": a value whose type is unrefined, or refined by nothing this program
    has loaded, is held as its plain wire value and written back as read, and so is a property no schema declares. So
    the meta-schemas, whose names, widths and flags are JSON's own strings, numbers and booleans, need no dialect, and
    a dialect that is loaded (the 11404 dialect) supplies how its types' values are held, encoded and compared;
  - plain values compare by wire value ("Yes by wire value"): `1` and `1.0` differ. Integers are held exactly, as
    Python's `int` and TypeScript's `BigInt` (whose JSON reader and YAML reader already keep them apart from floats);
    a non-integer number whose type nothing loaded refines is held as its text ("hold as text"), written back and
    compared as read, so that `1.10`, `1E2` and digits beyond a binary64 survive the round trip;
  - how a type's values are held, encoded and compared is declared by the dialect that defines the type (C's for
    `uint32_t`, though it intersects both integer and bit string), as the user chose: how a value is held is
    implementation, which 11404 keeps apart from a datatype; a type no loaded dialect declares it for is held plain;
  - validation reports a value whose type nothing loaded refines, and a preserved undeclared property, as unknown,
    neither valid nor a problem;
  - preserving undeclared properties is the default, and closed (refusing them) stays "as an option", set per call;

  It supersedes, where they differ: OPEN_WORLD.md's "Intersections are the mechanism of inheritance" and "Each part is
  a member" (inheritance is `Intersects`, by subsumption); the placeholder as an `OfAny` (below, it is an `OfName`); and
  `OfNative`, already gone. Nothing of it is built.

- **`Intersects` and `Unions` replace `OfIntersection` and `OfUnion`** (slice 4 of [Schema vocabulary](VOCABULARY.md)),
  as the user decided, refining the refactored vocabulary (above):
  - the slice is split as the user chose: 4a for values, replacing `OfUnion` and `OfIntersection` (`Intersects` and
    `Unions` entries on an `OfName`, flat in memory, tagged by `variant_name` on the wire, open unions, refinement
    from another module), and 4b for subsumption between reference objects (a `Car` filling `Vehicle`'s links, with
    its adjacencies, in `store.extent("Vehicle")`);
  - the subject of `Intersects` may be an `OfObject` with properties of its own, as well as an `OfName`: `Car {doors}`
    intersects `Vehicle` as `vehicle`, written `{"doors": 4, "vehicle": {"mass": 1}}` and read as `car.doors` and
    `car.mass`, so a variant's name differs from the object's own properties' names;
  - one type may have both `Intersects` and `Unions` entries: a value holds every intersected variant and at most one
    union variant, tagged by variant name in one mapping on the wire, the names distinct;
  - `OfAny` is removed ("I think we can remove OfAny"; "generally we don't need it"), in 4a, not deferred to slice 5;
  - "OfName : just a named thing. later applications of unions/intersections give it shape", and "OfAny does *NOT*
    become OfName. OfName is just a name. Nothing else.";
  - a meta-schema is named after its class, the `Of` prefix restored "for consistency and sanity's sake", as in the
    user's "OBJECT Schemas.OfName": `Schemas.OfName`, `Schemas.OfObject`, `Schemas.OfNative`, `Schemas.OfRelation`,
    `Schemas.OfApply` (they were `Schemas.Object` and so on); `Schemas.Intersects`, `Schemas.Unions` and
    `Schemas.Module` are not kinds, and keep their names;
  - "the argument for an adjacency can only be an entry for that adjacency by established convention": `intersects`
    and `unions` are adjacencies via `ta`, and take an entry Spec, `.intersects(lambda e: e.variant_name("vehicle")
    .tb(Vehicle))`;
  - a link takes a link Spec, as the user put it: "a Link.Spec ... that gives the set of types adjacent to that
    particular link of that particular relation. That Link.Spec can either be a Data instance of one of the valid
    types, or it can be a transitional builder that just selects the type of the target object. Both forms must work
    regardless of whether or not the entry and linked object already exists." The set is the types that declare an
    adjacency via that link (`store._filling`). Building a target always selects its type, even where the set has one
    member ("yes for consistency"), so that a type another module adds to the set breaks nothing written before it.
    On a new entry, a selection builds a new object of that type; on an entry rewritten whose link has a target,
    selecting the target's own type starts from it and edits it in place, and selecting another builds a new one and
    relinks ("agreed"); a Data instance sets the link in either case;
  - the type is selected as itself, never by name ("We avoid using strings to refer to model elements"), as the
    user wrote it, `entry.link.of(Type, lambda t: ...)`, its Spec receiving that type's builder ("use 'of' instead of
    'as'"): `x.phone.of(Phone, lambda p: p.number(...))`. A link given a callable is refused, so a type is never
    inferred; a selector receiving a callable, and selection by a name (`select("crm.Phone", spec)`), were built
    first and replaced. A type that may not fill the link is refused in the user's words: "'Person' is not adjacent to link
    'item' of relation 'Owns'; those are ['Pet', 'Robot']" ("of an unnamed relation" where it has no name).
  - (reversed below: registration freezes nothing) "Once registered, a model should be immutable. That's not to say it cannot be extended by another named definition
    in a downstream module." `Intersects` and `Unions` are relations, not objects ("In my original spec it was a
    relation"), and an entry is added, as every entry is, through an adjacency of an object's builder or through the
    relation's builder (below). A downstream module therefore extends a registered type from the end it owns: `Triangle`
    declares, through its own adjacency, that `Shape` may be a `Triangle`, and `Shape`'s definition never changes
    ("yes, that works"):

    ```python
    Shape = S.OfName.Builder().name("Shape").unions(lambda e: e.variant_name("circle").variant(Circle),
                                                    lambda e: e.variant_name("square").variant(Square)).create()
    Triangle = S.OfObject.Builder().name("geometry.Triangle").unioned_by(
        lambda e: e.variant_name("triangle").type(Shape)).create()
    ```

  - the symbols the user wrote, `ta` and `tb`, are not names ("I provided those as symbol names, not keywords"): each
    relation's links are `type`, the type being defined, and `variant`, the type it must be (`Intersects`) or may be
    (`Unions`), and a `Unions` entry has the property `variant_name` (an `Intersects` entry none, below); each type has four adjacencies, `intersects` and `unions` via
    `type`, and `intersected_by` and `unioned_by` via `variant`.
  - `Unions` "is a relation and should behave like a relation": its entries are held by the types they link and seen
    from both ends, as any relation's entries are;
  - entries of any relation are added and removed at either end, as the user decided: "I think it is useful to allow
    entries to be added/removed either with a relation builder or on the adjacency with equivalent effect that
    preserves the relation's configured properties". Adding an entry through the relation updates the adjacencies of
    the objects it links, and through an adjacency, the relation; either way the relation's `unique` clauses and its
    properties apply alike. The user's sketch, with the links named `type` and `variant`:

    ```python
    Pet = Schemas.OfName.Builder().name('Pet').create()
    Cat = Schemas.OfName.Builder().name('Cat').create()
    Dog = Schemas.OfName.Builder().name('Dog').create()

    # relation entry builder automatically updates adjacencies
    Schemas.Unions.Mutator().insert({'type': Pet, 'variant': Cat}, {'type': Pet, 'variant': Dog})
    ```

    "Adjacency modifications are mutations by definition": adding or removing an entry, through either end, mutates
    every object it links, whichever builder does it;
  - so a registered schema is never refined in place: asked whether a downstream module may add an entry that links
    a registered type, the user chose "1": a downstream module extends a registered type only by a new named
    definition of its own, and nothing it adds touches the registered one. This supersedes `Triangle` declaring
    `Unions(Shape, Triangle)` from its own end while "`Shape`'s definition never changes" (above), and "refinement by
    adding entries from another module";
  - a union value is set by type, as proposed and agreed: `.code(7)` takes the variant whose type the value has, and
    `.reach.of(Circle, spec)` builds one of a type given as itself, so two variants of one type are refused by
    validation, as alike flat branches are today;
  - the subject of `Unions` may be an `OfObject` with properties of its own, as for `Intersects`;
  - the model is classification-based, and what follows from it is the resolution rule below, as the user put it: "I
    want the model to be classification-based but during codegen the decision of whether unions and intersections get
    variant/part tags is a choice", and "We need a proper resolution rule for how a type behaves and can be accessed
    in an expression that is properly open world and can be incrementally refined". Two rules proposed on the way
    were not it: one resolving `x.f` only through the static type ("this is not open world"), and one evaluating
    classification sets three-valued ("we are trying to build too much into this"). The user's frame: "the space of
    model-conforming implementations shrinks with every refinement". So, agreed ("yes"):
    - a model is a set of statements, each a constraint on implementations; an implementation conforms if it
      satisfies every one; what is not stated is not constrained, and refinement adds statements, so the conforming
      implementations only shrink;
    - `Intersects(T, A)` states that every `T` is an `A`: it constrains `T`, wherever it is stated, a downstream
      module adding it about an upstream `T` included, since that adds a statement and edits no definition;
    - `Unions(T, V)` states that every `V` is a `T`: it constrains `V`, not `T`, which stays open; closing a union,
      that every `T` is one of its variants, would be a statement about `T`, which there is no way to make yet;
    - "A property is like a feature but is also optional by default (open world)": a property `f` of `T` states that
      where a `T` has an `f`, it is of the stated type; absence always conforms, and making `f` mandatory is a further
      statement (a constraint);
    - two statements of `f`'s type, from two supertypes or a subtype narrowing a supertype's, both apply: `f`'s type
      is their intersection, and a subtype narrowing it is a refinement, not an override; where the intersection is
      known empty (`int` and `str`), no conforming `T` has an `f`, which is reported as a finding, not refused;
    - mbse-schemas holds the statements (types, properties, `Intersects`, `Unions`, constraints later), computes a
      type's supertypes and its properties through them, reports properties whose types cannot intersect, and checks
      data against everything stated about its type, keeping what nothing states; what generated code does where the
      model is silent, tagged unions and per-part fields among it, is codegen's choice;
    - neither relation names its variant in the model, nor tags the wire: a value names its type (`$schema`) exactly
      where the data would otherwise not show which statements apply, a `Circle` held where a `Shape` is expected.
    This supersedes, above and in the refactored vocabulary: the variant's name on both relations ("RELATION
    Schemas.Intersects(ta, variant_name, tb)", and `variant_name` on `Unions` entries), values tagged by it on the
    wire, an intersected variant written nested under its name (`{"doors": 4, "vehicle": {"mass": 1}}`, now
    `{"doors": 4, "mass": 1}`), the names of a type's variants distinct from its properties' and each other's, and two
    variants of one type refused; the builder examples keep their shape without `variant_name`.
  - a registered schema is immutable ("yes"), and freezing is "ownership transitive": it freezes what the schema owns,
    and not the named schemas it refers to. The user proposed freezing as a relation, "Schemas.OfFreezes relating a
    frozen reference object to its owner on registration", and "if we fully commit to value objects being only
    referencable by path, not by an id, then the reference object can mediate whether or not the owned thing is
    mutable". Reversed by the user ("let's reverse the decision that registration freezes a type"), once it was seen
    that a downstream definition relating to a registered type adds an entry to the registered type's adjacency, a
    mutation ("Adjacency modifications are mutations by definition"; "builder.create is not registration"):
    registration freezes nothing, and the immutability step, with "Schemas.OfFreezes", is dropped;
  - a third meta-relation, `Refines`, as the user specified: "If module Mb wants to refine schema Sa in module Ma, then
    Mb should create its own name Sb, +Refines(Sa, Sb), and then add Unions(Sb, ...) and Intersects (Sb, ...) as
    desired. Refines should make use of the nameless adjacency which means 'type' can be adjacent but does not have
    its own adjacency container". The refined type's end is a nameless adjacency, as TODO.md's "Anonymous
    adjacencies" defines it: an object schema "may declare an adjacency without naming it. In this case, it denotes
    the relation has no storage on the object. It merely denotes that this object may participate in a particular
    link `me` of the designated relation." So refining `Sa` adds nothing to `Sa`: the entry is held by `Sb`, in `Mb`;
  - "With this, a module can be frozen": a module that others refine is never changed by them, so freezing returns,
    for a module, not by registration (reversed above);
  - `Specializes` replaces `Intersects` and `Unions` in this slice ("Agreed"). KerML's own, checked against its text
    (KerML 1.1 Beta 2, 8.4.3.2, rules 3 and 4), are exact: "The interpretations of a Type that has unioningTypes are
    all and only the interpretations of those Types", and of intersectingTypes "all and only the interpretations in
    common between all the Types"; they are owned by the type they define. Each is a pair of specializations and a
    closing condition:

    | KerML | Means | Specialization (open) | Closing |
    |---|---|---|---|
    | `T intersects A, B` | `T = A ∩ B` | `T ⊆ A`, `T ⊆ B` | `A ∩ B ⊆ T` |
    | `T unions A, B` | `T = A ∪ B` | `A ⊆ T`, `B ⊆ T` | `T ⊆ A ∪ B` |

    Everything this design calls open is specialization alone, in both directions: inheritance (`Car` specializes
    `Vehicle`, and may be more) and open unions ("unions are open", `Circle ∪ Square ∪ *`: `Circle` and `Square`
    specialize `Shape`). So:
    - `Specializes(specific, general)` states that every `specific` is a `general`; it constrains `specific`, and is
      held there, by its adjacency `specializes`, as KerML's Specialization is owned by its specific type; the
      `general` end has an adjacency too, `specialized_by` ("Let's have an adjacency on the general end too"), so a
      type's specializations are seen from it, as any relation's entries are from both ends;
    - `Intersects` and `Unions` wait until something needs their closing half (an exhaustive match over a union's
      variants; a value classified as a `T` because it is both an `A` and a `B`), and then take KerML's exact meaning,
      owned by the type they define;
    - the resolution rule above stands, read with `Specializes`: `Intersects(T, A)` there is `Specializes(T, A)`, and
      `Unions(T, V)` is `Specializes(V, T)`;
    - a downstream module states that every `Triangle` is a `Shape` from `Triangle`'s end:

    ```python
    Shape = S.OfName.Builder().name("Shape").create()
    Circle = S.OfObject.Builder().name("Circle").specializes(lambda e: e.general(Shape)).properties(...).create()
    Triangle = S.OfObject.Builder().name("geometry.Triangle").specializes(lambda e: e.general(Shape)).create()
    ```
  - no freezing and no `Refines`, as the user decided: "no freezing and no refines. I wasn't trying to invent
    open-worldness that kerML does not itself offer". This withdraws, above, `Refines`, a module frozen, and "1" (a
    downstream module extending a registered type only by a new named definition), which rested on freezing: an
    entry that links a registered type mutates it, and is allowed, as any mutation is;
  - a property's type is a link, as KerML's FeatureTyping is a specialization owned by the feature; the user chose
    "A" over a value of a named type standing for any schema (which would be `OfAny` again by another name). So:
    - the caller gives a property's type as itself, `p.name("phone").of(Phone)`, an inline one built by its kind's
      builder, with no `OfAny` selector;
    - in the user's words, "the type of a property is a link to the schema of that property, which is an object and
      may be a Name": an object schema's or a relation's `properties` relation links `owner` and `type`, so every
      schema is a reference object in the meta-store, an inline one included. Whether every other reference to a
      schema (an adjacency's relation, an application's `of`, a parameter's type, a module's schemas, `Specializes`)
      is a link too was extended from "A", and then decided by the user: "Yes, every reference to a schema be a link";
    - in memory a reference is a link; on the wire, as the user chose ("2"), it is written either as a link to an
      object the snapshot holds or by name alone, which the store resolves (the reference across modules, below);
    - a module is a kind of its own, as the user specified: "Schemas.OfModule - builder/spec/visitor compliant storage
      for definitions", "Schemas.Defines(module, name, schema)", and "Schemas.OfModule.Schema - meta-schama, as per
      usual". Asked whether a schema keeps its own name once `Defines` names it, the user chose yes, and that a
      schema's symbol in a snapshot is the name it is defined under: the two names agree, which a module refuses
      otherwise;
    - a parameter's type is a link only where it has one (the user: "keep a parameter's type as a link only when it
      has one"); since an entry sets every link of its relation, a parameter is a reference object, as KerML's
      Feature is, whose type is an entry of its own relation, absent where it has none. Slice 6 makes `OfParameter` a
      type that `Specializes` may link, which this anticipates;
    - the schemas themselves are those reference objects, as the user chose ("yes to 1"), not proxies that mirror
      them: a module is a `Schemas.Module` object whose entries link the schema data, and its snapshot writes every
      schema reachable from it; how natives are written is left open, since they go away ("do what you will for
      now");
    - a module is written as a snapshot, each schema an object with a symbol, a type a reference
      (`{"$ref": "p", "$schema": "Schemas.OfObject"}`); `Modules`, the corpora and every dependent that reads modules
      follow;
    - a reference across modules, as the user chose ("1"): a named schema's symbol is its name, and only an unnamed
      one is given a symbol; a `$ref` the snapshot does not hold resolves by name in the store, as KerML refers by
      qualified name, and is an error only where the store does not hold it either
      (`{"$ref": "crm.Phone", "$schema": "Schemas.OfObject"}`); a module's entries link its schemas, whose names are
      their symbols;

- **Values are classified** (slice 4a's last step, [Schema vocabulary](VOCABULARY.md)): `OfUnion` and `OfIntersection`
  are removed, and a value is of a type through `Specializes`, as the user approved, following "a value names its
  type (`$schema`) exactly where the data would otherwise not show which statements apply" (above). So:
  - a builder has "one setter for every property in `S.properties(Car)`: `.doors(4).mass(1200)`", as the user agreed,
    and an instance reads each the same way (`car.mass`); visitors, snapshots, validation and comparison likewise take
    a type's properties through its supertypes (`Schemas.declared`, each property by its nearest statement);
  - a value object gives its schema to every visitor through `identify`, which a value object's `accept` always calls;
    a visitor that expects another type looks the name up in its store and switches to it, refusing a schema that is
    not a value object schema ("'Card' is not a value object schema") or does not specialize the type expected
    ("'Meta' does not specialize 'Reach'"), and a visitor with no store refuses the value ("a value of 'Email' is
    written where a store gives its schema"; `Comparison.OfObject` takes the store as `store=`);
  - on the wire the value names its schema, `{"$schema": "Circle", "radius": 1}`, only where it is not the type
    expected; reading resolves the name in the store;
  - a property's setter builds a value of a type that specializes its own with that type given as itself,
    `.shape.of(Circle, spec)`, as a link's does (above), so that no type is inferred; a Spec given to a property whose
    type is a name edits the value already set, and where none is, it is refused ("a value of 'Reach' is built with its
    type given as itself: .of(Type, spec)"); a value object given as the value is set as it is, of its own schema;
  - a value of a name that is not a value object is plain data, held as it is (as a value of a token this
    implementation cannot read is), written as it is, compared and keyed by wire value, and reported by validation as
    unknown; a value object of a name that names no schema is refused ("a value object of
    'Reach' is of a named type that specializes it, which it names");
  - a module writes no `branches`, `parts` or `flat`, and the meta-schemas `Schemas.OfUnion` and
    `Schemas.OfIntersection` are gone; `Schemas.Form.Value`, a native value by its basic type's name (`{"int": 3}`),
    is an object with one property per basic type, its wire form unchanged.

  This supersedes Unions and intersections by name (now Names and specialization), flat unions and intersections
  (0.9, below), a union value without a branch being no value, and, in Reading open-world data, a union value kept with
  no branch selected.

- **Reference objects are subsumed** (slice 4b, [Schema vocabulary](VOCABULARY.md)): "a `Car` filling `Vehicle`'s
  links, with its adjacencies, in `store.extent("Vehicle")`" (above), built as follows, where the user has not
  decided otherwise:
  - a type's adjacencies are its own and its supertypes', each by its nearest statement (`Schemas.adjacencies`), as
    its properties are (`Schemas.declared`); every reader and writer of an object's adjacencies takes them so;
  - a type fills a relation's link where it, or a type it specializes, declares an adjacency via it, in proxies
    (`store._filling`, `.link.of(Type, spec)`) and in validation;
  - `extent(name)` holds the objects of `name` and of the types that specialize it, and `name` may be an `OfName`;
  - an adjacency stated by a type and a supertype differently (another relation, or another link) is a finding, the
    nearest statement the one that applies, as a property whose stated types share no value is; a name used as a
    property by one and an adjacency by another is the finding a type's own such name always was;
  - a reference object schema and a value object schema may specialize each other's types: nothing refuses it, since
    a property's value must still be a value object schema (`_classified`) and a link may already target either.

- **Datatypes' operations are modeled, not coded; scalars are plain, typed by `Schemas`' own names** (slice 5,
  [Schema vocabulary](VOCABULARY.md)), as the user decided, rejecting a protocol through which a dialect's host-language
  code would hold, encode and compare its types' values in mbse-schemas: "inventing a Python-native format for
  expressing algebras as Python source code is both out of scope and a break from the purpose and design of this
  project by making one particular dialect the root of all." So:
  - in the user's words, "In mbse-expressions can use Schemas.OfName to create labels for qualities like 'Equatable'
    and Schemas.OfRelations/OfAdjacency to name operations that will have dialect-specific models which may be any of
    these: a - external to the model b - supported by reference code in various languages that can be used by codegen
    without the implementation on-hand c - specified in a formal logic which itself will be modeled as a dialect";
  - a type has a quality "by specializes, at least for now. in the future we may devise a more useful basis for type
    relationships (we recently discarded intersects and unions as defined by sysml v2) but it's not worth extra
    time/effort now": `Specializes(Integer, Equatable)`. A qualitative basis for types (cardinality, order, exactness
    as theories) was considered and set aside ("let's skip the qualitative type basis");
  - mbse-schemas holds no dialect's code: a scalar value is held as plain data, written as read, and compared and
    keyed by wire value, whatever its type;
  - mbse-schemas defines `OfName`s for plain scalars, as the user proposed ("perhaps Schemas should define OfName for
    plain scalars?") and accepted as named here "for this iteration": `Schemas.Text` (a JSON string),
    `Schemas.Number` (a JSON number, an integer held exactly and any other number as its text), `Schemas.Integer` (a
    JSON number with no fraction or exponent, which specializes `Number`, as in JSON Schema) and `Schemas.Boolean`
    (`true`, `false`). They say only how a value appears on the wire, which mbse-schemas checks; the meta-schemas'
    names, widths and flags are typed by them; a dialect's type whose values are written so specializes one
    (`Specializes(iso11404.Integer, Schemas.Integer)`), and is checked as it; a type that specializes none is plain
    data, reported as unknown. Bytes, non-finite floats and fixed widths have no JSON form of their own and are the
    dialects'; there is no null (absence is absence) and no list (a list is a relation's entries).

  This supersedes, in The schema vocabulary is refactored for open-world modeling (above): "a dialect that is loaded
  (the 11404 dialect) supplies how its types' values are held, encoded and compared", and "how a type's values are
  held, encoded and compared is declared by the dialect that defines the type".

- **Scalars are placeholders; `OfNative` goes away entirely**, as the user decided: "schemas model scalars as type
  placeholders. There is no OfNative", "Only Schemas.OfAny", which "makes it open world and refineable later". And:
  "Schemas.OfAny should already be linked to its refining type by a relation. If so, then one can already just create
  an OfAny as the placeholder, hold a ref to it, and then refine it later by adding the adjacency." So:
  - a scalar type is an `OfAny` placeholder, with no format, token, width or semantics of its own;
  - a schema that needs it holds a reference to the placeholder;
  - the placeholder is linked to the type that refines it by a relation, and is refined later by adding that
    adjacency's entry, without editing the placeholder or what refers to it.

  As built, this did not hold: `OfAny.Data` is only the union of the kinds' data, with no value to hold or refine,
  and there is no refinement relation. Superseded by the refactored vocabulary (above): the placeholder is an
  `OfName`, and refining it is adding an `Intersects` or a `Unions`.

- **Semantics of datatypes and operations belong to dialects, not to schemas**, as the user decided: "I generally
  dislike semantics of datatypes and operations leaking into the modeling language as currently built." So:
  - mbse-schemas gives the ability to model datatypes that later code can open-world refine;
  - mbse-expressions gives the ability to define dialects, each comprising a vocabulary of datatypes, scalars
    included, and the syntax of operations over those datatypes;
  - expression dialects exist for each programming language's built-ins, and for interoperation types such as
    IEEE 754;
  - a neutral Basic dialect "seems like it may have been a mistake and should be removed". The mistake, as the user
    then put it: "the attempt to invent a neutral type system was a mistake. we should model standards not invent
    them". So Basic's value domains go, to the palette and to dialects that model standards (IEEE 754, IEEE 1164, each
    language's built-ins), and its translators go, to transforms; but its job as the language constraints are written
    in stays, as the palette's dialect: the expression kinds (literal, operation, variable, let, quantifier), the
    operations over the palette's datatypes, and three-valued and partial evaluation, which mbse-patterns' predicates
    and the code generators' transforms extend. That dialect is the ISO/IEC 11404 dialect (above, the refactored vocabulary). Basic's collection
    operations, inventions now redundant, go, as the user agreed: the quantifier (`all`, `any`, `count`) stays, an
    expression kind, ranging three-valued over an adjacency or a projection of it; `entries(o, "x")` is the adjacency
    `o.x`, `item` and `in` its key and a quantifier; and other aggregate operations (`sum`, `min`, `max`, `unique`)
    come from standards' or languages' dialects (a Python comprehension, SystemVerilog's `xs.sum()`), translated by
    transforms;
  - translating expressions and statements across language boundaries is part of the same gamified-transforms process
    being prototyped in mbse-codegen-python (mbse-patterns' `Transforms`).

  In mbse-schemas, scalars become placeholders (above, Scalars are placeholders).

- **A `python3` token names a basic type** (0.10), as the user decided: a `python3` token that is not a basic type's
  name should not be configurable in `OfNative`. Validation reports one ("python3 has no type 'decimal.Decimal'"), as
  it does an unknown `basic` name, in both implementations. Code generators then never meet a Python native they
  cannot hold.

- **Adjacencies, as specified:** "adjacencies are always stored in a class under the name of the adjacency and must
  store an Iterable over full relation entries, such as `Proxies.OfEntry.Data` or generated equivalent." So: the one
  member, named after the adjacency, in every implementation, proxies and every mbse-codegen-* alike; it holds an
  Iterable (a tuple, a frozen array, or any other: the type is not part of the contract); each item is a full entry,
  every link the owner's own included, and its properties, an object of `Proxies.OfEntry.Data` or of the generated
  entry class. Only the wire form leaves out the link the adjacency implies (0.8.3, 0.9.1).

- Unions and intersections may be flat (0.9; superseded by Values are classified, above), configured on the schema so that proxies and generated bindings agree:
  a flat union reads as its branch's value, told apart by type, as Python's `A | B` or TypeScript's `A | B` would hold
  it, and a flat intersection's parts' properties as its own. The wire form stays per branch and per part, so decoding
  needs no inference.

- A property that is not set reads as `None` (0.8.4), not an error, on proxies, value objects and entries, so that code
  reads proxies and generated classes alike: no property holds `None` as a value, so `None` means absent, and absent
  properties are still left out of what is written. Reading a name the schema does not declare still raises.

- Adjacencies are members (0.8.3): a proxy reads an adjacency as the entries it holds, and an entry's links and
  properties as attributes, as generated classes will, so that code reads either without change.

- Objects outside snapshots are named by paths (0.8.2): `Paths.of(store)`, from the store's named roots by route,
  keyed by unique properties where a relation declares them. Snapshots keep their symbols.
- Nothing is mandatory except as specified by a constraint: properties are optional by default, and mandatory
  participation in a relation is expressed as a constraint (directory membership is required by well-formedness).
- `OfValue` is not a base class; renamed `OfAny`.
- Parameters (0.7): every kind of schema declares `OfParameter`s, `OfApply` applies a parametric schema to arguments,
  and a term (a `Schemas.Form`, or a dialect's term) may stand where a width does (and where an extent's bound did,
  until extents went with `OfIndexed`). A parameter is a
  variable whose binder is the schema; data of an application is data of its applied schema (`Schemas.structure`). See
  Parametrics, which also lists what is not built yet.
- Stores of different implementations combine, by name (0.7.3): `Stores.Combined(*stores)`, each name its one store's,
  the singletons all of theirs and the extents what they all reach. A store itself still has one implementation.
- Reflection (0.8): a schema is a reference object of its kind's meta-schema, the module form's, and writes its module
  form with its name; `Reflection.of(store)` holds the schemas a store registers and those they refer to. It replaces
  0.7.2's catalog and the elements bound as objects of their own, linked by relations: a predicate selects schemas
  itself, reading and comparing what is within them as values, and a store's named schemas are its roots, so nothing
  lists them again. A native's token is written `token`, so that `name` is a schema's name in every kind (see
  Reflection: schemas as objects).
- Evaluation (0.7.1): terms are evaluated by an evaluator the caller gives, in lexical scopes; `Validators.Check` gives
  problems and unknowns, three-valued; `Schemas.equivalent` is equality after substitution. With extents gone,
  validation evaluates no term, and `Check` takes no evaluator.
- Every element may be described (0.6): schemas, properties, adjacencies, branches and parts hold an optional
  `description`, written in modules and read back. So that a property can hold one, a property is an element,
  `OfProperty.Data`, and `properties` maps a name to it rather than to its type, as a union's or intersection's
  `properties` maps a name to its branch or part.
- Names starting with `$` are reserved for the wire format's markers (`$ref`, `$schema`, `$id`): `validate()` reports
  a property, adjacency or link name that starts with `$` ("name '$ref' is reserved: names starting with
  '$' belong to the wire format"). It depends on the schema alone, so no data can collide with a marker.
- Object-valued properties hold value objects: read-only values owned by their owner, written
  nested; they have identities and may have adjacencies. Reference objects are reached through relations.
- Union branches and intersection parts are named, and their values are records keyed by those names, in proxies and
  over the wire; there are no branch predicates (superseded by Values are classified, above). Intersections as registered
  object schemas (objects with identity composed from aspects) are a later step.
- `OfNative` wire conversion (including for literals in expressions) belongs to `Schemas.OfNative`.
- Builder finalization is `create()` / `clone()` / `update()`; none validate.
- A program's own classes take part through `Bindings`: a binding pairs a reference object schema with `read`, `make`
  and `assign`, and the framework gives the rest (`accept`, builders, a store), so classes and proxies are
  interchangeable wherever a `Visitable` and its builders are expected (see Typed bindings).
- Validation, including well-formedness, runs only when the caller invokes it.
- `Schemas.OfX.Schema` is the meta-schema for `Schemas.OfX.Data`; a module of schemas is a `Schemas.OfModule`
  (see Meta-schemas).
- Mutations apply to anything with a schema; one vocabulary per schema kind.
- A map `a -> [key] -> b` is a relation with links `a`, `b` and property `key`; named references work the same way.
- A relation may have one link, its entries holding values for their one owner (relaxed from "a one-link relation
  merges a relation and an object", as the user decided).
- Entries are added through adjacency accessors on the object builder, or through the relation's builder with
  equivalent effect (superseding "no relation builder is exposed to the caller", Resolved, `Intersects` and `Unions`
  replace `OfIntersection` and `OfUnion`); accessors take an entry `Spec`, e.g. `.addresses(lambda x: x.address(addr1).label('work'))`. A link takes an existing
  object or a `Spec` that builds a new one.
- An object's serialized form includes its adjacencies; linked objects appear as symbol references, not nested content.
- Deserializing a snapshot that references an object it does not contain is an error.
- Relation links are untyped names (`.links('contact', 'address')`); objects declare adjacencies with
  `.relations(lambda adj: adj.name(...).of(Relation).me(link))`.
- Lists, dicts and maps are adjacencies to one-link relations, declared inline, whose entries hold the values for
  their owner; no property holds a list (see Lists). Collections of linked objects are relations of two links or more.
- Cardinality is declared with `unique(S)` clauses; ownership is `unique(parent)`; a relation with a `unique` clause
  holds a set and duplicates are elided, and one without is open, its entries a list from each end.
- An object may have more than one owner.
- Entries linking a deleted object vanish with it.
- Singletons declare a global name in their `OfObject` schema, exist implicitly (a store makes the one instance when the
  schema is registered: `store.singleton(name)`), and are referenced by that name. They are a store's roots.
- Object identity on the wire uses transaction-local string symbols with a checkable 1:1 mapping; only `create` creates
  objects.
- Transactions are flat; mutations may be nested.
- A random source is given to what draws from it, not held by a store: a store is data access alone, and a caller
  chooses a seed per draw (0.5; in 0.4, a store was equipped with one when made). PCG32 is the reference source, and
  split streams depend on the seed and key, not on what was drawn.
- A schema's name is its own, set by its builder (`.name('crm.Contact')`), on any kind of schema: identifiers separated
  by dots, the part before the last dot its namespace. A store registers a schema under its name (`register(schema)`),
  so a schema has one name in every store, and a reference to a named schema is written by that name with no store.
- Stores replace the `Factories` design and every registry: a store (`Stores.Store`) locates schemas, builders,
  members, singletons and extents; its data is what its singletons reach, and everything else is transient; it is
  isolated from other stores (see Stores). There is no global registry.
  Queries are mbse-patterns' (`Queries.QueryableStore`, and `Queries.Scan` over any store).
- Constraints are kept beside the schemas, in mbse-patterns (named predicates about a schema, by its registered
  name), not in them: this package does not depend on mbse-expressions, and several sets may apply to one schema.
- `clone()` copies the source's adjacency entries to the clone.
- Building a new object inline through a link names its schema, as itself (`x.phone.of(Phone, ...)`), even where one
  schema may fill the link; until slice 4 it was inferred, and refused where more than one could fill it.
- Builders and serializers implement `Visitors`; proxies do not. Proxies implement `Visitors.Visitable`: `identity()`,
  `schema_name()`, `owner()`, and `accept(visitor)`, which writes the object's properties and adjacency entries into
  the visitor; a value object first calls the visitor's `identify(value)` with itself.
- Schemas may be named or inline; inline (anonymous) sub-schemas are created with the lambda-builder notation.
- `Schemas.OfAny.Builder` selects a kind via `as_<kind>` methods (e.g. `as_native`).
- `Visitors.OfAny.as_<kind>` takes a callback that receives the kind's visitor and returns `self`; chained calls dispatch on
  the value's actual kind.
- Visitors never return child visitors; they pass them to callbacks. Non-query visitor methods return `self`.
- A `Schemas.OfAny.Builder` configured with `as_<kind>` finalizes to that kind's data (e.g. `Schemas.OfNative.Data`).
- Builder methods are fluent and return `self`.
- Instances of a registered schema are built through `store.Name(optional instance)` (the dynamic implementation,
  `Proxies.OfStore`), which has one fluent setter per property.
- Instance properties are read as ordinary attributes (e.g. `addr1.street1`), read-only; changes go through a builder.
  A property that is not set reads as `None` (`null` in TypeScript).
- Instance setters take a `Spec`: `.street1('foo')` is equivalent to `.street1(lambda v: v.set('foo'))`.
- A property is cleared with `.street2(lambda v: v.clear())`.
- JSON and YAML are implemented as `JSON.ToJSON(store)` / `JSON.FromJSON(store)` and `YAML.ToYAML(store)` /
  `YAML.FromYAML(store)`; YAML loads with the YAML 1.2 core schema.
- Non-finite floats are plain strings `NaN`, `Infinity`, `-Infinity`, so JSON output stays strict.
- Serialization goes through one plain-data form, `Plain.ToPlain(store)(schema, value)` / `Plain.FromPlain(store)(schema, plain)`;
  JSON and YAML are thin text encodings of it.
- `JSON.ToJSON(store)(schema, value)` / `JSON.FromJSON(store)(schema, text)` take the schema explicitly, dispatch on its
  kind (equivalent to `JSON.ToJSON(store).OfX(...)`), and produce/consume a snapshot.
- Sub-structure arguments throughout the builder pattern are `Spec`s: a direct value, or a callable that takes and returns
  the corresponding builder (e.g. `of(...)` takes `Schemas.OfAny.Spec`; `as_native` takes `Schemas.OfNative.Spec`).
- Both in-memory objects and mutations are serializable, so JSON/YAML cover both.
- Implementations are equivalent: same API names and messages, byte-identical JSON, and a shared conformance corpus
  checked by each implementation's CONF suite (see Language bindings).
- Data is validated by `Validators.Validate(store)`, only when the caller asks; builders do not validate.
- Values are compared by `Comparison.OfX` visitors, one per `Visitors.OfX`: `a.compare(b)` is -1, 0, 1, or `None`
  when incomparable. Only `int`, `float`, `str` and `bytes` are ordered.
- Decoding errors are normalized: every problem in decoded data raises `Errors.DecodeError` (a `ValueError`) with a
  one-line reason and a text or path location, identical across bindings except YAML syntax errors (see Decoding
  errors).
- `Plain.ToPlain` and `Plain.FromPlain` are constructed with a store, which names the schemas written and builds the
  objects read: `Plain.FromPlain(store)(schema, plain)`.
- Reachability is its own visitor, `Reachable.of(root)`, which returns the root and every reference object reachable
  through adjacencies, value objects' included, in first-reference order. `Plain.ToPlain(store).Reachable` uses it.
- Over the wire, object content carries no schema. Association with a schema is dynamic, starting from the expected
  root schema (hence `FromPlain(store)(schema, ...)` takes it) and continuing through property types and the
  branch written with each union value. Serialized references to linked reference objects carry the object's schema
  name; an object carries its own schema when nothing else gives it.

---

<!-- nav -->
[← 9 · When requirements change: evolving schemas (TypeScript)](../typescript5/tutorials/09_When_Requirements_Change.ipynb) · [Home](../README.md) · [Equality →](EQUALITY.md)

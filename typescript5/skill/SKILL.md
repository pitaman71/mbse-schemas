---
name: mbse-schemas
description: Model structured data and interfaces once, as a neutral, language-independent schema (objects, relations with properties, unions, intersections, containers), then build, serialize (JSON/YAML), validate, compare and query instances in Python or TypeScript. Use when formalizing an interface or data model (MBSE/SysML blocks and associations, interface control documents, API or data-exchange models, data models shared across languages), or when writing code that imports mbse.Schemas.Framework or @mbse/schemas/Framework.
---

# mbse-schemas

A schema here is data, not a class: an object in a store, built with the same fluent calls as the data it describes.
It is a semantically normalized formalization of an interface: shared objects are linked by relations, values are held
by properties and containers, nothing is implicit, and one schema means the same thing in every language. Python
(`mbse.Schemas.Framework`) and TypeScript (`@mbse/schemas/Framework`) implement the same API, name for name, and write
byte-identical JSON. What it can do is mbse-basis'
[schema-driven data features](mbse:mbse-basis/docs/features/README.md#schema-driven-data),
[FEA-025: serialization behavior conventions in schema](mbse:mbse-basis/docs/features/FEA-025.md) to
[FEA-037: the framework built on its own protocols](mbse:mbse-basis/docs/features/FEA-037.md), and their capabilities.

This skill says why and when to do each thing, and how in general terms, in the names both implementations share. Each
how links its case in the tutorials or tests of each language, where it runs, with its output: read the one for your
language. Where the languages spell a thing differently, [In each language](#in-each-language) says so.

## When to use it
<!-- no case: says when to use the package, not how -->

- You need one description of an interface or data model that several programs, languages or tools must agree on.
- The data is a graph: shared objects, relationships with their own attributes, inverse navigation, cycles.
- You are formalizing an MBSE model (blocks, ports, associations, multiplicities, variants, parameters) outside a
  modeling tool.

It is a poor fit for one-off, tree-shaped records used by a single program, where a plain class is simpler. Why the mbse
repositories exist, and this one's part: [Why the mbse repositories exist](mbse:mbse-schemas/MBSE.md).

## Practices that prevent most mistakes

1. **Everything is built in a store, and a module defines its schemas in an install.** *Why*: a schema written as
   data in a store is one description that every program and language reads alike; an install that finds before it
   makes can run at every start, and another can add to it. *When*: always; a program makes the stores it needs, and
   each is separate from the others. *How*: make a store (`Builders.Store`); write a module-scope `install(txn)` that
   returns one upsert whose symbols are the schemas it defines, each of its kind (`txn.Schemas.OfObject`), and whose
   spec writes each with the builders' fluent calls (`.name(...)`, `.ref(...)`, `.properties(...)`); run it with
   `store.transaction(install)`. Its symbols may link each other in any order; run again, it finds them by name and
   writes nothing. Build data with `store.<dotted name>(...)`, and pass the store to every serializer and validator.
   Stores share nothing: objects move between them as documents or snapshots, and `Proxies.store_of(x)` gives the
   store an object belongs to. A library may instead declare its schemas as globals, which each store registers
   (practice 17).
   [CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md),
   [CAP-161: isolated stores, with no global registry](mbse:mbse-basis/docs/capabilities/CAP-161.md).
   - Python: [T01.1: Describing the record](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.1) · TypeScript: [T01.1: Describing the record](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.1)
   - Python: [T02.1: The schemas](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.1) · TypeScript: [T02.1: The schemas](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.1)
   - Python: [INS-01: A module's install defines its schemas, each kind a symbol of its meta-schema](mbse:mbse-schemas/python3/tests/32_Installs.ipynb#INS-01) · TypeScript: [INS-01: A module's install defines its schemas, each kind a symbol of its meta-schema](mbse:mbse-schemas/typescript5/tests/32_Installs.ipynb#INS-01)
   - Python: [STO-03: Stores are isolated; objects move between them as snapshots](mbse:mbse-schemas/python3/tests/20_Stores.ipynb#STO-03) · TypeScript: [STO-03: Stores are isolated; objects move between them as snapshots](mbse:mbse-schemas/typescript5/tests/20_Stores.ipynb#STO-03)
2. **Link shared objects with relations; hold values in containers.** *Why*: a list of shared objects copies them,
   can't be navigated back from, and has nowhere for a fact about the link itself (a label, a date). *When*: a
   collection. *How*: objects that stand on their own (reference objects) are linked by a relation of two links or
   more, whose entries may carry properties; each object sees the relation through an adjacency, which names the link
   it fills (`.me(...)`). Values one owner holds (a list, a dict, a tensor) are a property holding a container, its
   index and element schemas given where it is linked.
   [CAP-108: relations as scalable containers](mbse:mbse-basis/docs/capabilities/CAP-108.md).
   - Python: [T02.1: The schemas](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.1) · TypeScript: [T02.1: The schemas](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.1)
   - Python: [T02.4: Shared addresses: one entry, two views](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.4) · TypeScript: [T02.4: Shared addresses: one entry, two views](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.4)
   - Python: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.7) · TypeScript: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.7)
   - Python: [T04.1: One relation, two adjacencies on the same schema](mbse:mbse-schemas/python3/tutorials/04_A_Family_Tree.ipynb#T04.1) · TypeScript: [T04.1: One relation, two adjacencies on the same schema](mbse:mbse-schemas/typescript5/tutorials/04_A_Family_Tree.ipynb#T04.1)
3. **Reference object or value object.** *Why*: a thing with identity must be shared, not copied; a value must be
   copied, never shared. *When*: each object schema. *How*: mark a reference object schema with `.ref(...)`: it is
   built on its own and reached through relations. Any other object schema is a value object's: held by a property, a
   container or an entry, copied with its owner, never linked, and without adjacencies.
   [CAP-154: value objects and reference objects](mbse:mbse-basis/docs/capabilities/CAP-154.md).
   - Python: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.7) · TypeScript: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.7)
   - Python: [T09.4: Variants: unions and intersections](mbse:mbse-schemas/python3/tutorials/09_When_Requirements_Change.ipynb#T09.4) · TypeScript: [T09.4: Variants: unions and intersections](mbse:mbse-schemas/typescript5/tutorials/09_When_Requirements_Change.ipynb#T09.4)
   - Python: [EMB-09: Value objects hold containers of their own](mbse:mbse-schemas/python3/tests/14_Embedded.ipynb#EMB-09) · TypeScript: [EMB-09: Value objects hold containers of their own](mbse:mbse-schemas/typescript5/tests/14_Embedded.ipynb#EMB-09)
4. **Nothing is mandatory; absent is not a value.** *Why*: old data lacks new properties, and "unset" must differ
   from `""`, `0` or false. *When*: reading any property. *How*: an absent property's `get()` reads as none (`None`,
   `null`), which no property holds as a value, and an absent one is left out of what is written; clear a value
   through its visitor (`as_value`, then `clear()`). An empty value object is a value, not absence: a Spec that sets
   nothing in it still writes it, as `{}`, and it reads back present (a union value without a branch is no value).
   Cardinality is a relation's `unique` clauses (`.uniques(...)`),
   which name its links and properties: an upper bound only, and a set of entries where a clause is declared. "At
   least one" is a constraint, written with mbse-patterns.
   [CAP-025: nothing mandatory but by constraint](mbse:mbse-basis/docs/capabilities/CAP-025.md),
   [CAP-155: `unique` clauses on relation schemas govern relation cardinality](mbse:mbse-basis/docs/capabilities/CAP-155.md),
   [CAP-152: relation constraint terms as mandatory, possible, or forbidden entry patterns](mbse:mbse-basis/docs/capabilities/CAP-152.md).
   - Python: [T01.6: "Not set" reads as None](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.6) · TypeScript: [T01.6: "Not set" reads as null](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.6)
   - Python: [T02.6: Entries form a set, because the relation says so](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.6) · TypeScript: [T02.6: Entries form a set, because the relation says so](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.6)
   - Python: [T05.2: Reading unique(S)](mbse:mbse-schemas/python3/tutorials/05_A_Price_List.ipynb#T05.2) · TypeScript: [T05.2: Reading unique(S)](mbse:mbse-schemas/typescript5/tutorials/05_A_Price_List.ipynb#T05.2)
   - Python: [EMB-13: An empty value object is present, never absent](mbse:mbse-schemas/python3/tests/14_Embedded.ipynb#EMB-13) · TypeScript: [EMB-13: An empty value object is present, never absent](mbse:mbse-schemas/typescript5/tests/14_Embedded.ipynb#EMB-13)
5. **Read through visitors; change through builders; both within a transaction.** *Why*: a change can touch several
   objects at once, so it is assembled in one place and takes effect at one moment, all of it or none; and what a read
   sees is the store as that transaction has it. *When*: every write, to a schema or to data, and every read of data.
   *How*: an object is read-only; each member is its property's visitor, read with
   `get()`. One call builds: given a callback it creates, given an object and a callback it updates that object,
   given an object alone it clones it. Entries are inserted and removed through an adjacency's visitor (`insert`,
   `remove`, which removes every entry agreeing with a template, and `clear`), or given as a list of what they link
   (the peer shorthand) or, for a keyed adjacency, as a mapping from key to entry. Each `unique` clause declares a key,
   the links and properties outside it, and a relation's keys hold at once: a transaction that leaves two entries
   agreeing on the key of any clause and differing on the clause is refused when it commits, however its entries were
   written (an `insert`, a mapping, a spec, a decoder), and no entry held is removed to make room. To move an object
   to another key, remove its entry first, in that transaction or an earlier one. (The shorthand on an adjacency whose
   own end alone is the key of a unique clause, so that it holds one entry at most, sets that entry, replacing the one
   held, as it always has.) An adjacency iterates its entries, each link the linked object itself; `project(name)` gives
   each entry's link or property, and `at(key)` the entry by the key its relation declares. Write within
   `store.transaction`, the imperative scope, deprecated, as `store.transaction(spec)` is for `store.transduce(spec)`
   (practice 10); a write outside one is refused, and one that raises writes nothing. Read within one too: an
   object, and every visitor read from it (a member, an adjacency, an entry, a value it holds), lives only within the
   transaction that made it, and any use after it ends is refused, so a later transaction reads the store again,
   finding an object from a singleton or by a reference kept. What you copy out (a `str`, plain data) is yours, stale
   from then on. A value built on its own (a value schema's `create()`, a reference) is plain data, readable anywhere;
   given to an object, it is copied. A schema that existed before a transaction changes when it ends, so write data of
   a schema you extend in the next one; a schema object is not a visitor, and is read anywhere.
   [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md),
   [CAP-124: writes all-or-nothing in transactions](mbse:mbse-basis/docs/capabilities/CAP-124.md),
   [CAP-125: imperative transaction scope](mbse:mbse-basis/docs/capabilities/CAP-125.md),
   [CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md).
   - Python: [T01.3: Making contacts](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.3) · TypeScript: [T01.3: Making contacts](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.3)
   - Python: [T01.4: Instances are read-only](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.4) · TypeScript: [T01.4: Instances are read-only](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.4)
   - Python: [T01.5: Changing things: one call, three meanings](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.5) · TypeScript: [T01.5: Changing things: one call, three meanings](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.5)
   - Python: [T02.3: Adding entries](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.3) · TypeScript: [T02.3: Adding entries](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.3)
   - Python: [T03.1: Removing an entry](mbse:mbse-schemas/python3/tutorials/03_Moving_House.ipynb#T03.1) · TypeScript: [T03.1: Removing an entry](mbse:mbse-schemas/typescript5/tutorials/03_Moving_House.ipynb#T03.1)
   - Python: [T03.4: What an update replaces](mbse:mbse-schemas/python3/tutorials/03_Moving_House.ipynb#T03.4) · TypeScript: [T03.4: What an update replaces](mbse:mbse-schemas/typescript5/tutorials/03_Moving_House.ipynb#T03.4)
   - Python: [PRX-19: An adjacency is a tuple of its entries](mbse:mbse-schemas/python3/tests/03_Proxies.ipynb#PRX-19) · TypeScript: [PRX-19: An adjacency is a tuple of its entries](mbse:mbse-schemas/typescript5/tests/03_Proxies.ipynb#PRX-19)
   - Python: [BLD-13: Proxies: a container property's value given whole](mbse:mbse-schemas/python3/tests/25_Builders.ipynb#BLD-13) · TypeScript: [BLD-13: Proxies: a container property's value given whole](mbse:mbse-schemas/typescript5/tests/25_Builders.ipynb#BLD-13)
   - Python: [TXN-11: A transaction's imperative scope](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-11) · TypeScript: [TXN-11: A transaction's imperative scope](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-11)
   - Python: [TXN-21: Every unique clause's key held, a write that breaks any refused](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-21) · TypeScript: [TXN-21: Every unique clause's key held, a write that breaks any refused](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-21)
6. **Scalars are exact, and there are five.** *Why*: coercion is where data silently changes meaning between
   languages. *When*: every property of a value. *How*: a store's basic scalars, `store.Schemas.OfBool`, `OfInt`,
   `OfFloat`, `OfStr` and `OfBytes`, are its only scalar schemas; `1`, `1.0` and true are different values, and none
   is converted; a path names the schema, which `as_schema()` gives where an object is wanted. A finer scalar (a
   date, a 32-bit int) is a domain, mbse-expressions'; until then, give the property its basic scalar and say what it
   means in its description. Builders take any value; the validators and the serializers refuse a value of another
   scalar.
   [CAP-156: the five basic scalars with boundless domains](mbse:mbse-basis/docs/capabilities/CAP-156.md).
   - Python: [T01.1: Describing the record](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.1) · TypeScript: [T01.1: Describing the record](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.1)
   - Python: [T01.7: Builders don't check values](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.7) · TypeScript: [T01.7: Builders don't check values](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.7)
   - Python: [T06.4: Serializers check values](mbse:mbse-schemas/python3/tutorials/06_Saving_And_Loading.ipynb#T06.4) · TypeScript: [T06.4: Serializers check values](mbse:mbse-schemas/typescript5/tutorials/06_Saving_And_Loading.ipynb#T06.4)
   - Python: [SCH-02: The scalar schemas are the basic scalars every store holds, or given as data by host type](mbse:mbse-schemas/python3/tests/01_Schemas.ipynb#SCH-02) · TypeScript: [SCH-02: The scalar schemas are the basic scalars every store holds, or given as data by host type](mbse:mbse-schemas/typescript5/tests/01_Schemas.ipynb#SCH-02)
7. **Validate when you ask.** *Why*: building is cheap and may pass through incomplete states; a check on every
   assignment would refuse them, and stop at the first problem. *When*: before you trust data, and when a schema is
   done. *How*: `schema.validate()` lists a schema's problems; `Validators.Validate(store)(schema, value)` checks a
   value and its entries, and `.Reachable(schema, root)` everything connected to it, each problem with a path.
   `Validators.Check` gives an outcome that may also be unknown. Each takes a context (`Contexts.OfContext`) as an
   optional last argument, against which it checks parameter references
   ([Designing and extending schemas](references/schemas.md), item 12). Decoding does not validate, but a store refuses, at every commit, entries that break the key of a `unique`
   clause (item 5).
   [CAP-160: data validated against its schema on request](mbse:mbse-basis/docs/capabilities/CAP-160.md).
   - Python: [T01.2: Checking the schema, when you ask](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.2) · TypeScript: [T01.2: Checking the schema, when you ask](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.2)
   - Python: [T05.3: Good data](mbse:mbse-schemas/python3/tutorials/05_A_Price_List.ipynb#T05.3) · TypeScript: [T05.3: Good data](mbse:mbse-schemas/typescript5/tutorials/05_A_Price_List.ipynb#T05.3)
   - Python: [T05.4: Bad data, all of it at once](mbse:mbse-schemas/python3/tutorials/05_A_Price_List.ipynb#T05.4) · TypeScript: [T05.4: Bad data, all of it at once](mbse:mbse-schemas/typescript5/tutorials/05_A_Price_List.ipynb#T05.4)
   - Python: [T05.8: Validating a single value](mbse:mbse-schemas/python3/tutorials/05_A_Price_List.ipynb#T05.8) · TypeScript: [T05.8: Validating a single value](mbse:mbse-schemas/typescript5/tutorials/05_A_Price_List.ipynb#T05.8)
   - Python: [VAL-16: Check gives an Outcome: its problems and unknowns, and whether the data holds](mbse:mbse-schemas/python3/tests/08_Validators.ipynb#VAL-16) · TypeScript: [VAL-16: Check gives an Outcome: its problems and unknowns, and whether the data holds](mbse:mbse-schemas/typescript5/tests/08_Validators.ipynb#VAL-16)
8. **Give what must be found again an identity.** *Why*: an object found again by loading, or designated in a
   request, needs a name that outlives the program; a counted object has none, beyond a document's number. *When*: an
   object is updated in place, shared between programs, or referred to. *How*: a singleton (`.singleton(...)`) is
   found by its global name; an owned object, linked to its owner by a keyed relation whose adjacency is marked
   `.owner(...)`, by its owner's path and its key, which a naming pattern on the key can give; everything else is
   counted. Within a transaction, `store.singleton(...)` gives a singleton, `store.Instances` finds one by its global
   name, and any adjacency looks its entries up by their keys. Designate an object, a relation entry or a frame with a
   reference, `References.of(store, x)`, a value written and read as any is, which outlives the transaction, and find
   what it designates within a transaction, as every read of a store's data is: a map whose symbol is given the
   reference binds it. A counted object has none: after the transaction that made it, a program reaches it only
   through what links it.
   [CAP-118: singletons, owned and counted objects](mbse:mbse-basis/docs/capabilities/CAP-118.md),
   [CAP-130: references to objects, entries and frames](mbse:mbse-basis/docs/capabilities/CAP-130.md),
   [CAP-133: no durable references to counted objects](mbse:mbse-basis/docs/capabilities/CAP-133.md).
   - Python: [T09.3: Unique customer IDs: a directory](mbse:mbse-schemas/python3/tutorials/09_When_Requirements_Change.ipynb#T09.3) · TypeScript: [T09.3: Unique customer IDs: a directory](mbse:mbse-schemas/typescript5/tutorials/09_When_Requirements_Change.ipynb#T09.3)
   - Python: [T06.1: One object](mbse:mbse-schemas/python3/tutorials/06_Saving_And_Loading.ipynb#T06.1) · TypeScript: [T06.1: One object](mbse:mbse-schemas/typescript5/tutorials/06_Saving_And_Loading.ipynb#T06.1)
   - Python: [T10.7: Handing frames on](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.7) · TypeScript: [T10.7: Handing frames on](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.7)
   - Python: [IDN-05: An object built without an owner is given the one its schema allows](mbse:mbse-schemas/python3/tests/29_Identity.ipynb#IDN-05) · TypeScript: [IDN-05: An object built without an owner is given the one its schema allows](mbse:mbse-schemas/typescript5/tests/29_Identity.ipynb#IDN-05)
   - Python: [IDN-06: Lookup by keys](mbse:mbse-schemas/python3/tests/29_Identity.ipynb#IDN-06) · TypeScript: [IDN-06: Lookup by keys](mbse:mbse-schemas/typescript5/tests/29_Identity.ipynb#IDN-06)
   - Python: [REF-03: A counted object has no reference; a frame that binds one leaves it out of its journal](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-03) · TypeScript: [REF-03: A counted object has no reference; a frame that binds one leaves it out of its journal](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-03)
9. **Grow schemas by installs; refine, version and generate them as data.** *Why*: a schema changes as requirements
   do, and every program must see one change, not copies. *When*: adding, removing or narrowing members, versioning, or
   making schemas from another description. Load [Designing and extending schemas](references/schemas.md).
   [FEA-031: schemas as extensible data](mbse:mbse-basis/docs/features/FEA-031.md).
   - Python: [T09.1: Adding a property](mbse:mbse-schemas/python3/tutorials/09_When_Requirements_Change.ipynb#T09.1) · TypeScript: [T09.1: Adding a property](mbse:mbse-schemas/typescript5/tutorials/09_When_Requirements_Change.ipynb#T09.1)
   - Python: [T11.1: A refinement: a resistor is a part](mbse:mbse-schemas/python3/tutorials/11_A_Parts_Catalog.ipynb#T11.1) · TypeScript: [T11.1: A refinement: a resistor is a part](mbse:mbse-schemas/typescript5/tutorials/11_A_Parts_Catalog.ipynb#T11.1)
10. **Ask the store with a transaction's expression.** *Why*: a query written as data runs the same in every
   language and store, and an upsert that finds before it creates can run again harmlessly. *When*: finding,
   filtering, traversing or writing data by a pattern. Load [Querying with transactions](references/queries.md).
   [FEA-027: mutations as queries](mbse:mbse-basis/docs/features/FEA-027.md).
   *How*: `store.transduce(spec)` gives a callable, which executes nothing until it is called on a stream of frames, or
   none, and its stream consumed: one transaction, its frames streamed as they are made, and last the whole stream's
   end, which says whether it committed and, where refused, why, raising nothing; `store.transaction(spec)`, which
   collects it and raises a refusal, is deprecated.
   - Python: [TRD-01: A transducer is lazy](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-01) · TypeScript: [TRD-01: A transducer is lazy](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-01)
   - Python: [TRD-03: Refused, an error annotated on a frame](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-03) · TypeScript: [TRD-03: Refused, an error annotated on a frame](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-03)
   - Python: [T10.1: A transaction as an expression](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.1) · TypeScript: [T10.1: A transaction as an expression](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.1)
11. **Exchange data as documents, journals and snapshots, strictly.** *Why*: what one program writes, another must
   read exactly, never by guessing. *When*: saving, loading, sending or replaying data. Load
   [Saving, loading and exchanging data](references/serialization.md).
   [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md).
   - Python: [T06.2: A whole graph](mbse:mbse-schemas/python3/tutorials/06_Saving_And_Loading.ipynb#T06.2) · TypeScript: [T06.2: A whole graph](mbse:mbse-schemas/typescript5/tutorials/06_Saving_And_Loading.ipynb#T06.2)
   - Python: [T12.3: A journal, replayed in another store](mbse:mbse-schemas/python3/tutorials/12_Keeping_History.ipynb#T12.3) · TypeScript: [T12.3: A journal, replayed in another store](mbse:mbse-schemas/typescript5/tutorials/12_Keeping_History.ipynb#T12.3)
12. **Keep history with Provenance.** *Why*: who changed what, when and from where, must be data in the store, made
   the same way when a journal is replayed. *When*: an app must attribute or audit writes. *How*: install `Provenance`
   after the app's own install, and `Provenance.extend` the schemas whose objects it links to their records. Give each
   transaction's expression its `uid`, `when` (UTC ISO 8601 text), `session` (an `id`, `who`, `locale`, `device`) and
   `where`; a service sets them from the request, the session and identity from the token it validated. An
   imperative write gets placeholders. An object's links to its records are anonymous: read them from the record's
   side, with a map whose symbol is given the object's reference.
   [CAP-134: transactions recorded with provenance](mbse:mbse-basis/docs/capabilities/CAP-134.md),
   [CAP-135: provenance records reproducible and attributable](mbse:mbse-basis/docs/capabilities/CAP-135.md),
   [CAP-177: sessions and identities from a validated token](mbse:mbse-basis/docs/capabilities/CAP-177.md),
   [CAP-178: an object's provenance read through its own named adjacencies](mbse:mbse-basis/docs/capabilities/CAP-178.md).
   - Python: [T12.1: Who changed what: provenance](mbse:mbse-schemas/python3/tutorials/12_Keeping_History.ipynb#T12.1) · TypeScript: [T12.1: Who changed what: provenance](mbse:mbse-schemas/typescript5/tutorials/12_Keeping_History.ipynb#T12.1)
   - Python: [T12.2: An object's records, read from the record's side](mbse:mbse-schemas/python3/tutorials/12_Keeping_History.ipynb#T12.2) · TypeScript: [T12.2: An object's records, read from the record's side](mbse:mbse-schemas/typescript5/tutorials/12_Keeping_History.ipynb#T12.2)
   - Python: [PRV-06: Replaying the same expression writes nothing twice](mbse:mbse-schemas/python3/tests/34_Provenance.ipynb#PRV-06) · TypeScript: [PRV-06: Replaying the same expression writes nothing twice](mbse:mbse-schemas/typescript5/tests/34_Provenance.ipynb#PRV-06)
13. **Write tools once, for every schema.** *Why*: a tool written per class must be rewritten for each; one written
   against the visitor protocol and the schemas as data works for any. *When*: documentation, audit logs, dumps,
   generators, comparisons. *How*: walk a schema's members (`properties`, `adjacencies`, `links`, `uniques`); read any
   object with `as_schema()`, `as_properties` and `as_adjacencies(...)`; list what is connected to an object with
   `Reachable.of`; compare values under their schema with `Comparison`, which says equal, ordered or incomparable. A
   comparison that meets a parameter reference in the place of a value halts and says incomparable.
   [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md),
   [CAP-111: equality and ordering defined by the schema](mbse:mbse-basis/docs/capabilities/CAP-111.md).
   - Python: [T08.1: Tool 1: a data dictionary, generated from schemas](mbse:mbse-schemas/python3/tutorials/08_Tools_For_Every_Schema.ipynb#T08.1) · TypeScript: [T08.1: Tool 1: a data dictionary, generated from schemas](mbse:mbse-schemas/typescript5/tutorials/08_Tools_For_Every_Schema.ipynb#T08.1)
   - Python: [T08.2: Tool 2: reading any object, through the visitor protocol](mbse:mbse-schemas/python3/tutorials/08_Tools_For_Every_Schema.ipynb#T08.2) · TypeScript: [T08.2: Tool 2: reading any object, through the visitor protocol](mbse:mbse-schemas/typescript5/tutorials/08_Tools_For_Every_Schema.ipynb#T08.2)
   - Python: [T04.5: Everything connected: Reachable.of](mbse:mbse-schemas/python3/tutorials/04_A_Family_Tree.ipynb#T04.5) · TypeScript: [T04.5: Everything connected: Reachable.of](mbse:mbse-schemas/typescript5/tutorials/04_A_Family_Tree.ipynb#T04.5)
   - Python: [CMP-05: Objects are equal when their declared properties are, and are otherwise incomparable](mbse:mbse-schemas/python3/tests/13_Comparison.ipynb#CMP-05) · TypeScript: [CMP-05: Objects are equal when their declared properties are, and are otherwise incomparable](mbse:mbse-schemas/typescript5/tests/13_Comparison.ipynb#CMP-05)
   - Python: [CMP-14: A comparison halts on a parameter reference](mbse:mbse-schemas/python3/tests/13_Comparison.ipynb#CMP-14) · TypeScript: [CMP-14: A comparison halts on a parameter reference](mbse:mbse-schemas/typescript5/tests/13_Comparison.ipynb#CMP-14)
14. **Pass randomness in.** *Why*: data drawn from a source the program holds is the same in both languages, today
   and later, from the same seed; a store holds none. *When*: anything draws pseudorandom values. *How*: make a
   source, `Stores.PCG32(seed)`, split it by a key for each use (`split(key)`), and give it to what draws.
   [PRI-013: nondeterminism passed in](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-013).
   - Python: [RND-02: A split stream is determined by the seed and the key alone](mbse:mbse-schemas/python3/tests/21_Random.ipynb#RND-02) · TypeScript: [RND-02: A split stream is determined by the seed and the key alone](mbse:mbse-schemas/typescript5/tests/21_Random.ipynb#RND-02)
   - Python: [RND-03: A source is given to what draws from it; a store holds none](mbse:mbse-schemas/python3/tests/21_Random.ipynb#RND-03) · TypeScript: [RND-03: A source is given to what draws from it; a store holds none](mbse:mbse-schemas/typescript5/tests/21_Random.ipynb#RND-03)
15. **Stack a store on the layer below it, as a cache layer.** *Why*: a program holds one store, which keeps what it
   has seen and sends what it cannot answer, and what it writes, to where the data is kept, in one round trip, with no
   snapshot taken or moved; whatever keeps it, in memory, a database or another process over a network, is the same
   to the program. *When*: data kept elsewhere than in the program's memory, or shared with other programs. *How*:
   give the store the one below it, `Builders.Store(below)`, and install its schemas in it, which runs each install
   below first, however it reaches the store, by `store.transduce` or a layer above's `txn.exec`; write and query with transactions (`store.transduce(spec)`, `txn.exec`). Its transaction holds one
   transaction of the layer below open, which commits first, a refusal there refusing both. It reads what it holds
   alone, loading nothing: a frame it cannot bind, as far as it can know what it holds is all there is, goes below with
   the rest of the expression, and the frames that come back are given, each its journal, what its path referenced or
   changed, applied to what it holds, a terminal one's too, which it gives for the outermost caller to leave out; it
   drops no frame of its own judgment, the layer below deciding; and the layer below's commit, which it follows, brings
   what was written on a dropped path; a builder's write goes through as it is made. What it sends below is what any
   layer below's `txn.exec` takes, `References.OfFrame` values and the term where the rest starts in the layer below's
   copy of the expression, so that a layer in another process is stacked on alike; a counted object made below comes
   back annotated on its frame's value, as any frame's value names one. What others commit below reaches it by the layer below's follow, which
   gives each transaction as a journal (practice 16), applied to the objects it holds alone. Read the frames it gives,
   not its visitors, for data it did not make.
   [CAP-283: a store given a store below](mbse:mbse-basis/docs/capabilities/README.md#CAP-283),
   [CAP-285: writes through, others' writes in](mbse:mbse-basis/docs/capabilities/README.md#CAP-285),
   [CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308),
   [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below).
   - Python: [TRD-08: A cache layer under `transduce`](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-08) · TypeScript: [TRD-08: A cache layer under `transduce`](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-08)
   - Python: [BLW-01: A store given a layer below is a cache layer, `store._below`: an install runs below first, then in it, one the layer below refuses refused before it runs in it; it loads nothing on a read, holding none of what the layer below held before it, which a visitor of it does not find; a transaction's frames come from below, the same as a store with no layer below gives, each by its reference](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-01) · TypeScript: [BLW-01: A store given a layer below is a cache layer, `store._below`: an install runs below first, then in it, one the layer below refuses refused before it runs in it; it loads nothing on a read, holding none of what the layer below held before it, which a visitor of it does not find; a transaction's frames come from below, the same as a store with no layer below gives, each by its reference](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-01)
   - Python: [BLW-02: Writes go through: a frame that halts where a term would write goes below with its remainder, and the layer below's transaction writes it; what it made comes back as the frame's journal, applied to what the cache layer holds, within the same transaction, so that an object made through the cache layer is held by it, all of it; the frame given carries the cache layer's journal, under the transaction's uid; what changed only what the cache layer does not hold changes nothing in it](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-02) · TypeScript: [BLW-02: Writes go through: a frame that halts where a term would write goes below with its remainder, and the layer below's transaction writes it; what it made comes back as the frame's journal, applied to what the cache layer holds, within the same transaction, so that an object made through the cache layer is held by it, all of it; the frame given carries the cache layer's journal, under the transaction's uid; what changed only what the cache layer does not hold changes nothing in it](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-02)
   - Python: [BLW-04: The layer below commits first: the cache layer's transaction holds one transaction of the layer below open for its whole duration, which commits within the cache layer's commit, before it; a refusal below, a unique clause broken against an entry the cache layer does not hold, refuses both, and where the cache layer's raises, the layer below's is dropped](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-04) · TypeScript: [BLW-04: The layer below commits first: the cache layer's transaction holds one transaction of the layer below open for its whole duration, which commits within the cache layer's commit, before it; a refusal below, a unique clause broken against an entry the cache layer does not hold, refuses both, and where the cache layer's raises, the layer below's is dropped](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-04)
   - Python: [BLW-07: Others' writes in: what another commits below, the layer below's follow gives the cache layer as a one-transaction journal, which it applies to what it holds alone, in the order the layer below committed: an object made under one it holds is made in it, and one made under one it does not hold is not, nor changed; a property of one it holds is set; what it does not hold changes nothing; an entry linking one it does not hold is left out, and the objects it holds that the entry links it holds not all of from then; its followers are told what changed, under the id it arrived with](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-07) · TypeScript: [BLW-07: Others' writes in: what another commits below, the layer below's follow gives the cache layer as a one-transaction journal, which it applies to what it holds alone, in the order the layer below committed: an object made under one it holds is made in it, and one made under one it does not hold is not, nor changed; a property of one it holds is set; what it does not hold changes nothing; an entry linking one it does not hold is left out, and the objects it holds that the entry links it holds not all of from then; its followers are told what changed, under the id it arrived with](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-07)
   - Python: [BLW-09: The completeness rule: a cache layer interpreting read-only binds and reads only what it can know it holds all of; elsewhere the frame halts, and the layer below binds it. A symbol of a schema halts, the cache layer holding no whole extent; a singleton binds, but its spec halts, the cache layer holding not all of it; a reference binds where the cache layer holds its object, and its spec is read there where it holds all of it, halting where it holds not all of it, or none; an update or an upsert halts. Whatever halts, a cache layer gives the frames a store with no layer below holding the same gives, never fewer](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-09) · TypeScript: [BLW-09: The completeness rule: a cache layer interpreting read-only binds and reads only what it can know it holds all of; elsewhere the frame halts, and the layer below binds it. A symbol of a schema halts, the cache layer holding no whole extent; a singleton binds, but its spec halts, the cache layer holding not all of it; a reference binds where the cache layer holds its object, and its spec is read there where it holds all of it, halting where it holds not all of it, or none; an update or an upsert halts. Whatever halts, a cache layer gives the frames a store with no layer below holding the same gives, never fewer](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-09)
   - Python: [BLW-15: An install reaches each layer however it reaches it](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-15) · TypeScript: [BLW-15: An install reaches each layer however it reaches it](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-15)
   - Python: [BLW-16: A cache layer applies the frames that come back](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-16) · TypeScript: [BLW-16: A cache layer applies the frames that come back](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-16)
   - Python: [BLW-17: A terminal frame through layers](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-17) · TypeScript: [BLW-17: A terminal frame through layers](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-17)
16. **Follow what a store changes, as a journal.** *Why*: a viewer, a replica or a journal needs exactly what each
   transaction changed, resolved, not the expression that changed it, which reads like a query. *When*: mirroring,
   recording, streaming or reacting to a store's changes. *How*: `Changes.observe(store, observer)` gives the observer
   a `Changes.Journal` of each transaction that changed something, a value read outside any transaction;
   `store.follow(follower)` gives its plain form. A journal is data: its transactions, in order, each its `id`, the uid
   `Provenance` records it by, its symbols, an object held before by its reference and a new one by its schema's, and
   its changes. Each kind of change is a union of its actions: an entry change inserts or removes an entry
   (`Changes.OfEntry.Insert`, `Changes.OfEntry.Remove`), and a property change sets the whole value or clears it
   (`Changes.OfProperty.Set`, `Changes.OfProperty.Clear`). An entry change names each object it links as a
   `Changes.OfLink`: a symbol of the transaction, an object's reference, a counted object by its value, which has no
   reference, or a parameter reference. Each value is written by its property's schema. A journal is a value of the
   `Changes` schemas, value objects: build one through the builders, and write, read and compare it as any value; whole
   transactions taken from it are a journal; `Changes.apply(txn, journal)` applies it within a transaction, and applied
   again it changes nothing.
   [CAP-270: a transaction's changes observed at its commit](mbse:mbse-basis/docs/capabilities/README.md#CAP-270),
   [CAP-271: the journal language](mbse:mbse-basis/docs/capabilities/README.md#CAP-271),
   [CAP-321: changes gathered as schema data](mbse:mbse-basis/docs/capabilities/CAP-321.md),
   [the journals proposal](mbse:mbse-basis/proposals/JOURNALS.md#the-changes-schemas-proposed).
   - Python: [CHG-01: Each transaction that commits having changed something is given to the observer as a journal of that one transaction, after its commit, a value that outlives it; one that changes nothing is not](mbse:mbse-schemas/python3/tests/35_Changes.ipynb#CHG-01) · TypeScript: [CHG-01: Each transaction that commits having changed something is given to the observer as a journal of that one transaction, after its commit, a value that outlives it; one that changes nothing is not](mbse:mbse-schemas/typescript5/tests/35_Changes.ipynb#CHG-01)
   - Python: [CHG-06: A counted object, immutable, is written by its value, inline, in the entry change that links it, never bound to a symbol: found by its value where the journal is applied, or made](mbse:mbse-schemas/python3/tests/35_Changes.ipynb#CHG-06) · TypeScript: [CHG-06: A counted object, immutable, is written by its value, inline, in the entry change that links it, never bound to a symbol: found by its value where the journal is applied, or made](mbse:mbse-schemas/typescript5/tests/35_Changes.ipynb#CHG-06)
   - Python: [CHG-12: A journal is data, with no store of its own: its transactions read by iterating it, written and read as plain data the same, and compared as any value is; whole transactions taken from it, in order, are a journal, which applies alone, and applies again changing nothing; a journal that says what no journal can is refused](mbse:mbse-schemas/python3/tests/35_Changes.ipynb#CHG-12) · TypeScript: [CHG-12: A journal is data, with no store of its own: its transactions read by iterating it, written and read as plain data the same, and compared as any value is; whole transactions taken from it, in order, are a journal, which applies alone, and applies again changing nothing; a journal that says what no journal can is refused](mbse:mbse-schemas/typescript5/tests/35_Changes.ipynb#CHG-12)
   - Python: [CHG-14: `store.follow(follower)` gives each transaction the store commits as a journal of that one transaction, as plain data, the journal `Changes.observe` gives; a cache layer over it applies it to what it holds, under its id (suite BLW)](mbse:mbse-schemas/python3/tests/35_Changes.ipynb#CHG-14) · TypeScript: [CHG-14: `store.follow(follower)` gives each transaction the store commits as a journal of that one transaction, as plain data, the journal `Changes.observe` gives; a cache layer over it applies it to what it holds, under its id (suite BLW)](mbse:mbse-schemas/typescript5/tests/35_Changes.ipynb#CHG-14)
   - Python: [CHG-15: An entry change names its holder and its links by an object's reference as well as by a symbol of its transaction, a counted object by its value: a journal so written inserts and removes the entries it names, applied twice the same; built through the builders, it is the same value](mbse:mbse-schemas/python3/tests/35_Changes.ipynb#CHG-15) · TypeScript: [CHG-15: An entry change names its holder and its links by an object's reference as well as by a symbol of its transaction, a counted object by its value: a journal so written inserts and removes the entries it names, applied twice the same; built through the builders, it is the same value](mbse:mbse-schemas/typescript5/tests/35_Changes.ipynb#CHG-15)
17. **Declare a library's schemas as globals, and register them with each store.** *Why*: a module that declares its
   schemas as globals defines them when it is loaded, with no store and no transaction, so that code refers to each
   schema by its global, and the wire names it by the name its creator gave it. *When*: a library or a program whose
   schemas are fixed in its code. *How*: `Schemas.OfObject.Create(name, spec)` gives the schema that `name` names at
   once, and attaches `spec` to it, which writes the schema with the builders' fluent calls;
   `Schemas.OfObject.Update(schema, spec)` attaches a spec that writes into a schema already created. `OfRelation`,
   `OfUnion`, `OfIntersection` and `OfContainer` have both. A schema's specs run, in the order attached, on its first
   use (validation, serialization, comparison or registration), which runs those of each schema it links too, so that
   a spec may link a global declared below it, or in a module that imports its own; an error in a spec surfaces there.
   There is nothing to call to run them: a schema that nothing uses keeps its specs. A name declared again gives the schema that it named first, and its spec is skipped. A global schema links the basic
   scalars' globals, `Schemas.OfStr` and the others, which every store holds as its own. Before a store builds data of
   a global schema, register the schema with it: `store.register(Person)` holds the schema and the schemas it links,
   with no transaction open, and refuses a name that the store registers for another schema.
   [CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md),
   [CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md).
   - Python: [GLB-01: Create gives a named schema at once and runs no spec](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-01) · TypeScript: [GLB-01: Create gives a named schema at once and runs no spec](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-01)
   - Python: [GLB-03: Update writes into the existing schema](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-03) · TypeScript: [GLB-03: Update writes into the existing schema](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-03)
   - Python: [GLB-04: Two schemas that link each other, each created before either is defined](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-04) · TypeScript: [GLB-04: Two schemas that link each other, each created before either is defined](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-04)
   - Python: [GLB-05: Create of a declared name gives the existing schema and skips its spec](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-05) · TypeScript: [GLB-05: Create of a declared name gives the existing schema and skips its spec](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-05)
   - Python: [GLB-10: An error in a spec surfaces on first use](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-10) · TypeScript: [GLB-10: An error in a spec surfaces on first use](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-10)
   - Python: [GLB-14: Reaching a schema through another runs its specs](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-14) · TypeScript: [GLB-14: Reaching a schema through another runs its specs](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-14)
   - Python: [GLB-11: The basic scalars' globals equal a store's basic scalars](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-11) · TypeScript: [GLB-11: The basic scalars' globals equal a store's basic scalars](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-11)
   - Python: [GLB-12: store.register holds a global schema and the schemas it links](mbse:mbse-schemas/python3/tests/43_Globals.ipynb#GLB-12) · TypeScript: [GLB-12: store.register holds a global schema and the schemas it links](mbse:mbse-schemas/typescript5/tests/43_Globals.ipynb#GLB-12)

## Load the reference for your task
<!-- no case: a table routing each task to its reference -->

| Task | Read |
|---|---|
| Decide how to model something: MBSE, UML, ORM or JSON Schema concepts mapped to schema elements | [Modeling with mbse-schemas](references/modeling.md) |
| Design new schemas, or extend, version, refine or generate existing ones; values of any schema; parameters | [Designing and extending schemas](references/schemas.md) |
| Find, filter, traverse or write data with a transaction's expression: terms, patterns, specs, frames and their references; a transaction's stream of frames (`txn.exec`) | [Querying with transactions](references/queries.md) |
| Save, load or exchange data: documents, journals, snapshots and strict decoding | [Saving, loading and exchanging data](references/serialization.md) |
| Constraints over data: mandatory, possible or forbidden entries | the separate [mbse-patterns](https://github.com/pitaman71/mbse-patterns) package, and its skill |
| Expressions and value domains | the separate [mbse-expressions](https://github.com/pitaman71/mbse-expressions) package, and its skill |

## In each language

The two implementations are equivalent: the same names, results, messages and JSON. Where a language forces a
difference (mbse-schemas' [Equivalence of the implementations](mbse:mbse-schemas/docs/EQUIVALENCE.md)), each case shows its own:

- **Scalars.** Python's host types are `int`, `float`, `str`, `bool` and `bytes`; TypeScript's are `BigInt`,
  `Number`, `String`, `Boolean` and `Uint8Array`, and an int is a `bigint` (`7n`), where `7` is a float. Absent is
  `None` in Python, `null` in TypeScript. Python's `True` is no int, though its `bool` subclasses `int`.
  - Python: [T01.6: "Not set" reads as None](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.6) · TypeScript: [T01.6: "Not set" reads as null](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.6)
  - Python: [T04.2: Building a family from either side](mbse:mbse-schemas/python3/tutorials/04_A_Family_Tree.ipynb#T04.2) · TypeScript: [T04.2: Building a family from either side](mbse:mbse-schemas/typescript5/tutorials/04_A_Family_Tree.ipynb#T04.2)
  - Python: [SCH-03: to_plain / from_plain: exact scalars, both directions](mbse:mbse-schemas/python3/tests/01_Schemas.ipynb#SCH-03) · TypeScript: [SCH-03: to_plain / from_plain: exact scalars, both directions](mbse:mbse-schemas/typescript5/tests/01_Schemas.ipynb#SCH-03)
- **Reading a scalar.** Python reads a member with `str(...)`, `int(...)` or `get()`, and a member compares, orders
  and hashes as its value; but `bool()` of a member is its value, raising where it is absent, so ask `get()` for
  presence. TypeScript reads with `` `${...}` ``, `BigInt(...)` or `get()`, and compares once read
  (`x.name.get() === "Ada"`): a member is a callable `Proxy`, never `===` a scalar, and always truthy.
  - Python: [T01.3: Making contacts](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.3) · TypeScript: [T01.3: Making contacts](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.3)
  - Python: [VIS-06: Scalar dunders](mbse:mbse-schemas/python3/tests/02_Visitors.ipynb#VIS-06) · TypeScript: [VIS-06: Scalar sugar](mbse:mbse-schemas/typescript5/tests/02_Visitors.ipynb#VIS-06)
- **The store and its builders.** Python makes a store with `Builders.Store()` and writes within
  `with store.transaction():`; TypeScript with `new Builders.Store()`, declared `any`, its callbacks annotated
  `(x: any) =>`, and writes within `store.transaction(() => ...)`, which gives back what the function returns: the
  imperative scope, deprecated. `store.transduce(spec)(inputs)` gives a generator in Python, an observable in
  TypeScript, consumed by subscribing, abandoned by unsubscribing. A
  schema builder is `Builders.OfObject.Builder(schema, store=store)` in Python, `new Builders.OfObject.Builder(schema,
  true, store)` in TypeScript.
  - Python: [T01.5: Changing things: one call, three meanings](mbse:mbse-schemas/python3/tutorials/01_A_Contact_Card.ipynb#T01.5) · TypeScript: [T01.5: Changing things: one call, three meanings](mbse:mbse-schemas/typescript5/tutorials/01_A_Contact_Card.ipynb#T01.5)
  - Python: [T09.2: A second version, side by side](mbse:mbse-schemas/python3/tutorials/09_When_Requirements_Change.ipynb#T09.2) · TypeScript: [T09.2: A second version, side by side](mbse:mbse-schemas/typescript5/tutorials/09_When_Requirements_Change.ipynb#T09.2)
- **Plain data.** Python's plain mappings are `dict`s; TypeScript's are `Map`s, as are a transaction's frames, and a
  map given whole may be a `Map` or a record. TypeScript's decoders return `unknown`: cast the result.
  - Python: [T06.1: One object](mbse:mbse-schemas/python3/tutorials/06_Saving_And_Loading.ipynb#T06.1) · TypeScript: [T06.1: One object](mbse:mbse-schemas/typescript5/tutorials/06_Saving_And_Loading.ipynb#T06.1)
  - Python: [T10.1: A transaction as an expression](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.1) · TypeScript: [T10.1: A transaction as an expression](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.1)
- **Errors and names.** TypeScript's `ValueError`, `AttributeError`, `KeyError`, `LookupError` and `DecodeError` are
  classes in `@mbse/schemas/Framework/Errors`; `TypeError` is JavaScript's. In both, names starting with `_`, and a
  builder's own methods (`create`, `clone`, `update`), are never members.
  - Python: [T06.5: Loading errors: DecodeError](mbse:mbse-schemas/python3/tutorials/06_Saving_And_Loading.ipynb#T06.5) · TypeScript: [T06.5: Loading errors: DecodeError](mbse:mbse-schemas/typescript5/tutorials/06_Saving_And_Loading.ipynb#T06.5)
  - Python: [PRX-04: Finding F2 (pinned): names that collide with builder or instance members](mbse:mbse-schemas/python3/tests/03_Proxies.ipynb#PRX-04) · TypeScript: [PRX-04: Finding F2 (pinned): names that collide with builder or instance members](mbse:mbse-schemas/typescript5/tests/03_Proxies.ipynb#PRX-04)
- **Traps of both.** A relation has two links or more, and a value object no adjacencies. Setting a value object into
  a property or an entry copies it: one built on its own stays the program's, held by nothing, and what the object
  holds is its own copy (`Proxies.owner_of(x)` gives the object it belongs to); edit one in place through a callback.
  A schema builder's value properties take exactly their schema's values (a reference object schema is marked with
  true, never `1`), and a reference to another schema object is a list of what it links, even where only one is
  allowed.
  - Python: [SCH-13: OfRelation.validate covers link, property and uniqueness problems](mbse:mbse-schemas/python3/tests/01_Schemas.ipynb#SCH-13) · TypeScript: [SCH-13: OfRelation.validate covers link, property and uniqueness problems](mbse:mbse-schemas/typescript5/tests/01_Schemas.ipynb#SCH-13)
  - Python: [EMB-09: Value objects hold containers of their own](mbse:mbse-schemas/python3/tests/14_Embedded.ipynb#EMB-09) · TypeScript: [EMB-09: Value objects hold containers of their own](mbse:mbse-schemas/typescript5/tests/14_Embedded.ipynb#EMB-09)
  - Python: [BLD-06: Property shorthands](mbse:mbse-schemas/python3/tests/25_Builders.ipynb#BLD-06) · TypeScript: [BLD-06: Property shorthands](mbse:mbse-schemas/typescript5/tests/25_Builders.ipynb#BLD-06)
- **Adapters.** Python's `Adapters.Dataclasses` writes an install from a program's dataclasses
  (`FromDataclass.install`) and dataclasses from schemas (`ToDataclass`); TypeScript has none, since an adapter
  translates its own language's type declarations
  ([CAP-162: Python dataclasses translated to and from schemas](mbse:mbse-basis/docs/capabilities/CAP-162.md)).
  - Python: [DC-09: A program's dataclasses as its schemas, end to end](mbse:mbse-schemas/python3/tests/16_Dataclasses.ipynb#DC-09)
  - Python: [DC-08: An install: its module found by its name or made, described](mbse:mbse-schemas/python3/tests/16_Dataclasses.ipynb#DC-08)

## Learn it by example
<!-- no case: points to the tutorials and the test plan as a whole -->

The tutorials teach it in twelve case studies, from a contact card to keeping a store's history, each a notebook
committed with its outputs and run as a test: [Python](mbse:mbse-schemas/python3/tutorials/README.md) and
[TypeScript](mbse:mbse-schemas/typescript5/tutorials/README.md). The test plan,
[Test plan — python3](mbse:mbse-schemas/python3/tests/TestPlan.md), lists every case.

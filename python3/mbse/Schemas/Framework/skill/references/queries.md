# Querying with transactions

To find, filter, traverse and write data, give `store.transduce` an expression, and call what it gives on the frames
to start from, or on none (`store.transaction`, which collects it, is deprecated): a transaction whose `mutations` are
its terms. Its terms pass on a stream of *frames*: each frame binds the symbols that the terms before it declared,
each symbol to one object. A pattern's *spec* says what must be true of a frame. A map keeps the frames where it
holds, and an upsert or an update writes it where it does not. The transaction gives back the frames at the end of its
chain, and, like every transaction, writes all or nothing. Frames, terms and their design are
[FEA-027: mutations as queries](mbse:mbse-basis/docs/features/FEA-027.md) and
[CAP-138: mutation expressions over frame streams](mbse:mbse-basis/docs/capabilities/CAP-138.md).

## The terms

*Why*: a query written as terms over frames is data, run the same by every store, and a map works on each frame alone,
so a transaction can be sharded and run in parallel
([CAP-144: transactions sharded and run in parallel](mbse:mbse-basis/docs/capabilities/CAP-144.md)). *How*: a
transaction starts from one empty frame. `mutations` takes its first term, and each term's `then` takes the next, each
a list of one entry callback whose call chooses the term (`map`, `upsert`, `update`, `reduce`, `partition`,
`include`, `exclude`). Any term
may come first, except that a term may refer only to symbols that a term before it binds; a symbol a frame already
binds keeps its object.

- **`map`** (`symbols([pattern])`, `then`) binds each symbol the frame lacks, in the order declared, to every object of
  the symbol's schema that the store reaches from its singletons, one frame for each match where the spec holds. A map
  with no spec gives the cross product.
  - Python: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.2) · TypeScript: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.2)
  - Python: [TXN-07: Map and update](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-07) · TypeScript: [TXN-07: Map and update](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-07)
- **`upsert`** (`key`, `exists([pattern])`, `then`) binds symbols as a map does; where it finds nothing, it creates the
  object, and then writes the spec wherever it does not hold. Installs are upserts, and so is every document. A
  counted object it creates is found again only by the same frame, `key` and symbol; an upsert given no `key` is keyed
  by its transaction's uid, so that only a replay of that transaction finds it.
  [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md).
  - Python: [T10.1: A transaction as an expression](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.1) · TypeScript: [T10.1: A transaction as an expression](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.1)
  - Python: [T10.6: Writing from frames](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.6) · TypeScript: [T10.6: Writing from frames](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.6)
- **An upsert writes each owned object's owning entry in the same clause.** A symbol whose schema is owned, which the
  upsert may create, is written with its one owning entry: an entry of its owner's owning adjacency that links it and
  gives every key, written in the owner's spec or in its own, its owner a singleton, a symbol given a reference, an
  object reference, a symbol a term before the upsert binds, or a symbol written with its own owning entry. A symbol a
  term before the upsert binds, such as a map's, is found and never created, so it needs none; nor does a symbol given a
  reference, a singleton, a counted object or a schema object. A symbol that only an input frame binds is checked: give
  it a reference instead. The store refuses a clause that leaves an owning entry out, gives a symbol two, leaves a key
  open, or whose owners own each other, before anything runs. The upsert binds each
  owner before what it owns, so that the order of the symbols decides nothing
  ([CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md)).
  - Python: [TXN-25: Ownership checked in upsert clauses](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-25) · TypeScript: [TXN-25: Ownership checked in upsert clauses](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-25)
  - Python: [T10.6: Writing from frames](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.6) · TypeScript: [T10.6: Writing from frames](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.6)
- **`update`** (`apply([pattern])`, `then`) writes its spec over each frame where it does not hold; every symbol it
  names must already be bound.
  - Python: [T10.6: Writing from frames](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.6) · TypeScript: [T10.6: Writing from frames](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.6)
- **`reduce`** (`symbols([collector])`, `then`) drops the collector's symbols and keeps each remaining frame once.
  **`partition`** (`branches`, `first`, `last`, `none`, `then`) runs every branch, or only the first or the last
  (`first`, `last`), or `none` where it has no branches, and joins the frames they end with.
  - Python: [T10.5: Reduce and partition](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.5) · TypeScript: [T10.5: Reduce and partition](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.5)
  - Python: [TXN-08: Reduce and partition](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-08) · TypeScript: [TXN-08: Reduce and partition](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-08)
- **`include`** and **`exclude`** (`properties([...])`, `adjacencies([...])`, `then`) read only. *Why*: a frame carries
  only what its path's clauses name, and code that reads frames rather than the store, decoupled from it, needs to say
  what else each frame carries. *How*: an include adds to each frame's journal, of each object a symbol binds, each
  listed property its schema declares, set to the value it holds or cleared, and each entry of each listed adjacency
  it declares, its links by their objects' references and those of the relation's properties the include also lists;
  it does not recurse into the objects an entry links. An exclude filters the listed properties' values, an entry's as
  an object's, and the listed adjacencies' entries out of it. Each lists property schemas and adjacencies by reference
  to the schema that declares them, never by name and never a relation: `Person.properties["age"]`,
  `Knows.properties["since"]`, `Person.adjacencies["knows"]`. A frame passes through the terms in order, and where two
  name the same property, the later decides. Neither writes; in a cache layer, a frame halts at an include that names
  what the layer does not hold all of an object it binds, and goes below with the rest of the expression.
  [CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md).
  - Python: [T10.8: Carrying more, or less: include and exclude](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.8) · TypeScript: [T10.8: Carrying more, or less: include and exclude](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.8)
  - Python: [INC-02: Include](mbse:mbse-schemas/python3/tests/42_Includes.ipynb#INC-02) · TypeScript: [INC-02: Include](mbse:mbse-schemas/typescript5/tests/42_Includes.ipynb#INC-02)
  - Python: [INC-03: Exclude, and the later term deciding](mbse:mbse-schemas/python3/tests/42_Includes.ipynb#INC-03) · TypeScript: [INC-03: Exclude, and the later term deciding](mbse:mbse-schemas/typescript5/tests/42_Includes.ipynb#INC-03)
  - Python: [INC-05: A cache layer halts a frame at an include naming what it does not hold](mbse:mbse-schemas/python3/tests/42_Includes.ipynb#INC-05) · TypeScript: [INC-05: A cache layer halts a frame at an include naming what it does not hold](mbse:mbse-schemas/typescript5/tests/42_Includes.ipynb#INC-05)

`store.transduce`'s stream gives the frames its chain ends with, and the deprecated `store.transaction` gives them
back, each a mapping from symbol to object: with no terms,
one empty frame; where nothing matches, none. A frame given back holds no object itself, since what reads one lives
only within its transaction ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md)): a frame is its
`journal`, a `Changes.Transaction` in the journal language, a value that outlives the transaction
([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)). Its symbols are the frame's bindings, each object by its reference, a
schema object by its `References.OfSchema`, which the frame gives by symbol; its changes are what its path's clauses
referenced or changed, those of the term that made it and of the terms before it, not a sibling branch's, in
`Changes`' verbs: each property a clause names set to the value it holds, or cleared where it holds none, each relation
entry it names that is held inserted with its properties, and each one it removes, or a map finds absent, removed,
read or written alike; then what an include on its path adds, less what an exclude takes out (above). The schema
is not consulted for more. The interpreter reads the state that a journal holds when it gives the frame back, and
builds the journal only when code reads it ([CAP-334: a frame's journal built only when it is read](mbse:mbse-basis/docs/capabilities/README.md#CAP-334)). A caller that reads only a stream's outcome
therefore builds no journal, and a journal read later holds the state as it was when the frame was given back. A frame's journal is not what
commits: a transaction's writes accumulate in its layer's own transaction, which commits them. A symbol that binds a
counted object is refused (`LookupError`) and left out of the journal, though the frame still lists it. To read more
of an object, name it in an include, or read the store within a transaction: from a singleton, or by giving its
reference to a symbol. A
transaction can be built first, with `store.Mutations.OfTransaction(...)`, then run, or written out as a journal's entry
([Saving, loading and exchanging data](serialization.md)).

- Python: [EXE-09: A frame is its journal](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-09) · TypeScript: [EXE-09: A frame is its journal](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-09)
- Python: [TRD-10: A frame's journal built only where it is read](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-10) · TypeScript: [TRD-10: A frame's journal built only where it is read](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-10)

## Patterns

A pattern's `symbols` maps each symbol name to one of these
([CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md)):

- **A schema**: the symbol ranges over that schema's objects, every object of a reference object schema that the store
  reaches, or every named schema of a meta-schema's kind (as installs do).
  - Python: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.2) · TypeScript: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.2)
- **A singleton's schema**: the symbol binds the singleton itself, with no spec needed.
  - Python: [T10.3: Following an adjacency](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.3) · TypeScript: [T10.3: Following an adjacency](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.3)
- **A reference**, made by `References.of(store, x)`, held by a frame given back, or read from a request: the symbol
  binds the one object the reference designates, or none, and its spec writes that object's schema's members. Where
  the store holds nothing there, a map gives no frame and an upsert creates nothing; the spec is still written, by the
  schema the reference's path implies, so that a store holding only the schemas (a client's) writes it and the store
  holding the data runs it. A path the schemas cannot follow is refused when the spec is written.
  [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md).
  - Python: [T10.3: Following an adjacency](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.3) · TypeScript: [T10.3: Following an adjacency](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.3)
  - Python: [REF-09: A pattern's symbol given a reference in place of a schema](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-09) · TypeScript: [REF-09: A pattern's symbol given a reference in place of a schema](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-09)

A symbol has exactly one of a schema and a reference.

## The spec

`spec([...])` takes callbacks, one per item, each given the frame, whose symbols take the builders' calls for the
objects they bind. In a map the spec filters; in an upsert or an update it is written. Either way it means the same,
and its items apply in order ([CAP-143: specs declarative, no read-modify-write](mbse:mbse-basis/docs/capabilities/CAP-143.md)):

- **Property values**: a property given a value holds where it has that value; given none (`None`, `null`), where it
  is absent, and writing it clears the property.
  - Python: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.2) · TypeScript: [T10.2: Map: symbols ranging over a schema's objects](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.2)
  - Python: [T10.4: Absence as a filter](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.4) · TypeScript: [T10.4: Absence as a filter](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.4)
- **Entries, only through an object's named adjacency**: a list of linked symbols (the peer shorthand), or entry
  callbacks setting links and properties; for a keyed adjacency, a mapping from key to entry. A linked object may be
  defined in place, and in a map that matches *through* one. A counted object is linked through a symbol that binds
  it, never as the object itself.
  - Python: [T10.3: Following an adjacency](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.3) · TypeScript: [T10.3: Following an adjacency](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.3)
  - Python: [TXN-02: Mappings for keyed adjacencies](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-02) · TypeScript: [TXN-02: Mappings for keyed adjacencies](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-02)
- **Absence**: an adjacency's `remove`, given an entry, removes every entry agreeing with it, and `clear` removes
  every entry. Either holds where what it removes is already absent: a map binds the objects that lack the entry, and
  run again it writes nothing. Removing an owning entry deletes what it owns. An entry's property may be cleared, but
  not its link. [CAP-140: entries removed through a spec](mbse:mbse-basis/docs/capabilities/CAP-140.md).
  - Python: [T10.4: Absence as a filter](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.4) · TypeScript: [T10.4: Absence as a filter](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.4)
  - Python: [TXN-14: Removing entries through a spec](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-14) · TypeScript: [TXN-14: Removing entries through a spec](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-14)

## Handing frames on

- `References.of(store, frame)` gives a frame's reference, its journal, the reference of each object it binds among
  it, which a response can carry. The program it is handed to resolves it within a transaction, as every read of a store's data is: a map
  whose symbols are given the references it binds gives the frame again, and each reference can start a query of its
  own, as a symbol's reference ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md)). A relation entry has a reference too, matched by a
  pattern over the objects it links, and every reference is written and read as any value is.
  - Python: [T10.7: Handing frames on](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.7) · TypeScript: [T10.7: Handing frames on](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.7)
  - Python: [REF-05: A frame a transaction gave back: each symbol's object; a map whose symbols are given its references gives the frame again](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-05) · TypeScript: [REF-05: A frame a transaction gave back: each symbol's object; a map whose symbols are given its references gives the frame again](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-05)
  - Python: [REF-04: A relation entry by its relation's path and all its links and properties](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-04) · TypeScript: [REF-04: A relation entry by its relation's path and all its links and properties](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-04)
  - Python: [REF-07: A reference written and read back as a value](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-07) · TypeScript: [REF-07: A reference written and read back as a value](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-07)
- A frame's reference carries the errors annotated on it (`References.OfError`), so that a response reports what
  failed with the frames; resolved, the frame has them again.
  - Python: [REF-10: A frame annotated with errors](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-10) · TypeScript: [REF-10: A frame annotated with errors](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-10)
- **A frame stream is schema data**, so that the built-in serialization carries it to another process, a layer of a
  stack below another, with no format of its own ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)). `txn.exec` gives each frame as its
  `References.OfFrame` value, as `References.of(store, frame)` writes a frame `store.transaction` gave: its `journal`,
  its `scope`, and its `remainder` where it halted, written as an error's subterm is, a position in the expression the
  receiver already holds, and `terminal` where it is one; and each completion marker as a `References.OfEnd` value,
  its scope unset where it ends the whole stream; the whole stream's end `store.transduce` gives carries its outcome,
  `committed` and, where refused, its `refusal`, and every other marks an end and carries nothing else.
  `References.OfItem` holds either one. A `References.OfFrame` written before a frame was its journal, with `binds`
  and `assigns`, is refused where it is read.
  - Python: [REF-21: A frame's scope, remainder, journal and terminal mark](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-21) · TypeScript: [REF-21: A frame's scope, remainder, journal and terminal mark](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-21)
  - Python: [REF-23: End markers, and `References.OfItem`](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-23) · TypeScript: [REF-23: End markers, and `References.OfItem`](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-23)
  - Python: [REF-24: A `References.OfFrame` written before a frame was its journal is refused](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-24) · TypeScript: [REF-24: A `References.OfFrame` written before a frame was its journal is refused](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-24)
- A frame's journal is a *witness*, carrying the property values its objects hold and the relation entries that make it
  hold, by its symbols, an object bound to no symbol by its reference; a service may write one by hand, as plain data
  ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318), which revises [CAP-131: frames witness values and entries](mbse:mbse-basis/docs/capabilities/CAP-131.md)).
  - Python: [REF-08: A frame's journal as a witness](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-08) · TypeScript: [REF-08: A frame's journal as a witness](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-08)
- **A counted object has no reference**, an upsert's included, nor an entry that links one: a frame given back refuses
  its symbol and leaves it out of its journal, and the frame's reference carries an error annotated in its place. A map finds only what the store reaches from its singletons. To designate an object, make it a singleton's or an owner's
  ([CAP-133: no durable references to counted objects](mbse:mbse-basis/docs/capabilities/CAP-133.md)).
  - Python: [REF-03: A counted object has no reference; a frame that binds one leaves it out of its journal](mbse:mbse-schemas/python3/tests/33_References.ipynb#REF-03) · TypeScript: [REF-03: A counted object has no reference; a frame that binds one leaves it out of its journal](mbse:mbse-schemas/typescript5/tests/33_References.ipynb#REF-03)

## A transaction as a transducer: `store.transduce`

- **Run a transaction's expression with `store.transduce(spec)`**, which gives a callable and executes nothing until
  it is called and its stream consumed, as the user decided ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). Called on a stream of
  `References.OfFrame` values (an iterable, an observable in TypeScript, one frame, or none: one empty frame), it gives
  a stream of `References.OfItem` values, a generator in Python, an observable in TypeScript: each frame as it is made,
  its errors annotated on it, each input frame's end marker, and last the whole stream's end, a `References.OfEnd` of
  no scope carrying the outcome, `committed`, and where it was refused, its `refusal`, a `References.OfError`: the
  error a frame's annotation, or an error raised as it ran or at its commit, stands for. Nothing is raised for a
  refusal, and no frame is held. Each call is one transaction, opened as its stream starts, committed as it ends,
  dropped where it is abandoned, its input stream closed with it. End markers in the input pass through.
  - Python: [TRD-01: A transducer is lazy](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-01) · TypeScript: [TRD-01: A transducer is lazy](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-01)
  - Python: [TRD-02: Over input frames](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-02) · TypeScript: [TRD-02: Over input frames](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-02)
  - Python: [TRD-03: Refused, an error annotated on a frame](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-03) · TypeScript: [TRD-03: Refused, an error annotated on a frame](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-03)
  - Python: [TRD-04: Refused, an error after a write](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-04) · TypeScript: [TRD-04: Refused, an error after a write](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-04)
  - Python: [TRD-05: Abandoned](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-05) · TypeScript: [TRD-05: Abandoned](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-05)
  - Python: [TRD-07: End markers in the input pass through](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-07) · TypeScript: [TRD-07: End markers in the input pass through](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-07)
- **Cascade transducers by composition**, `second(first(inputs))`: two transactions, each with its outcome, the first's
  items passed through the second's stream, its outcome among them. A store has one transaction open at a time, so each
  is over a store of its own, with a stream function between them as you like, such as one reading each item into the
  other store through its plain form. A cache layer under `transduce` reports the whole stack's outcome.
  - Python: [TRD-06: Composition, `second(first(inputs))`](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-06) · TypeScript: [TRD-06: Composition, `second(first(inputs))`](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-06)
  - Python: [TRD-08: A cache layer under `transduce`](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-08) · TypeScript: [TRD-08: A cache layer under `transduce`](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-08)
- **`store.transaction` is deprecated**, to be removed: `store.transaction(spec)` collects `store.transduce(spec)` over
  one empty frame, raising the error that refused it as it did; the imperative scope, `with store.transaction() as
  txn:` (TypeScript `store.transaction((txn: any = null) => { ... })`), is deprecated likewise. Within a transaction
  open, `txn.refusal` says what refuses it, a `Transactions.FrameError`, what a layer's commit reads; a layer gives its
  transaction by its interpreter's `transaction()`, which `store.transduce` opens.
  - Python: [TRD-09: What a layer reads, and what is deprecated](mbse:mbse-schemas/python3/tests/41_Transduce.ipynb#TRD-09) · TypeScript: [TRD-09: What a layer reads, and what is deprecated](mbse:mbse-schemas/typescript5/tests/41_Transduce.ipynb#TRD-09)

## A transaction's stream of frames: `txn.exec`

- Within a transaction, the transaction open executes what is left of a transaction's expression over input frames,
  `txn.exec(frame, remainder, allow_write)`, and gives a stream: a generator in Python, an observable in TypeScript
  (`subscribe`, as RxJS takes one). What it takes and gives is visitors ([PRI-004: one visitor protocol per kind](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-004)), read through the
  visitor protocol or the built-in serialization like any value. Python's scope gives it, `with store.transaction() as txn:`;
  TypeScript's gives it to the scope's function, named with a default so that the function declares no parameter,
  `store.transaction((txn: any = null) => { ... })`. `exec` opens and commits no transaction of its own: what it writes
  commits with the scope, or is dropped where the scope raises. `frame` is a `References.OfFrame` value, its journal's
  symbols the symbols bound so far, by their references, built fluently (`store.References.OfFrame(...)`, or the callback
  that builds one), read from the wire (`JSON.FromJSON`), or given by an `exec` before; or a stream of such frames, each
  executed as it arrives, a `References.OfEnd` among them passed through. `remainder` is the visitor of the term of a `Mutations.OfTransaction` where execution starts;
  the expression itself, or a callback building one, as `store.transaction` takes it, from its root; or None (null),
  nothing, each frame given back as it is. Each frame given is a `References.OfFrame` value carrying `scope`, the id of
  the input frame it descends from, and each input frame's frames end with its completion marker, a
  `References.OfEnd` value of that scope. `exec` is what a layer's interpreter uses within a transaction open, and what
  stacking composes; `store.transduce(spec)` runs it over its input frames, writing, within a transaction of its own,
  and the deprecated `store.transaction(spec)` collects that over one empty frame, its terminal frames left out
  ([CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308)).
  - Python: [EXE-01: The transaction open, `txn`, its `exec` writing over one empty input frame, is `store.transaction`](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-01) · TypeScript: [EXE-01: The transaction open, `txn`, its `exec` writing over one empty input frame, is `store.transaction`](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-01)
  - Python: [EXE-07: An input stream consumed as it arrives](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-07) · TypeScript: [EXE-07: An input stream consumed as it arrives](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-07)
- With `allow_write` false, it reads what the store holds and writes nothing: a frame halts where a term would write,
  or where nothing the store holds binds a symbol, and is given as bound so far with its `remainder`, the subterm where
  the rest begins. `Transactions.remainder(expression, subterm)` resolves it to the term there, in whatever copy of the
  expression a layer holds, so that no one reads a subterm's text, and `Transactions.subterm(term)` and
  `Transactions.expression(term)` say where a term is; the halted frame and that term given back,
  `txn.exec(halted, Transactions.remainder(expression, subterm), allow_write)`, with `allow_write` true, in the same
  transaction, complete it, as a full run would. A partition keeps its join: a frame that halts within a branch has the rest of that
  branch executed, writing, within the transaction, and joined. This is how a cache layer, a store given a layer below,
  reads what it holds and sends the rest below, with `allow_write` true there
  ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)).
  - Python: [EXE-02: Read-only: a frame halts where a term would write, or nothing held binds a symbol](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-02) · TypeScript: [EXE-02: Read-only: a frame halts where a term would write, or nothing held binds a symbol](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-02)
  - Python: [EXE-04: Split-join through the loopback](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-04) · TypeScript: [EXE-04: Split-join through the loopback](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-04)
- **A completion marker marks an end, and nothing else**: what an input frame changed is in the transaction open, which
  commits it, and what a transaction commits is gathered there, as a journal (`Changes.observe`, the follow). A
  frame's journal has the id of its position in the stream (`uid#n`).
  - Python: [EXE-08: A completion marker marks an end](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-08) · TypeScript: [EXE-08: A completion marker marks an end](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-08)
- **A frame a term drops whose path changed something is terminal** (its value's `terminal`), a routing mark: every
  later term and every layer below passes it through, uninterpreted, down to the layer that commits. `txn.exec` gives
  it, as it gives every frame: the outermost caller leaves it out, as `store.transaction` does, which does not return
  it, and a layer above passes it down. Its writes are in the committing layer's transaction already. A frame dropped
  whose path changed nothing is dropped.
  - Python: [EXE-10: A terminal frame](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-10) · TypeScript: [EXE-10: A terminal frame](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-10)
  - Python: [BLW-09: The completeness rule](mbse:mbse-schemas/python3/tests/36_Below.ipynb#BLW-09) · TypeScript: [BLW-09: The completeness rule](mbse:mbse-schemas/typescript5/tests/36_Below.ipynb#BLW-09)
- **A layer of your own interprets with a class of its own.** A store kept elsewhere than in memory, a database's, is
  a layer whose interpreter derives from `Transactions.Interpreter`, the base class that holds what every layer
  interprets alike: the walk of the terms, binding symbols, frames and their errors, unique clauses checked at the
  layer's commit (`check_uniques`), and the stream `txn.exec` gives. The class gives what only its layer knows, which
  the interpreter drives, reading and writing the layer directly, not through the Store interface: its reads
  (`candidates`, `named`, `designated`, `schema_of`, `key`, `value`, `entries`, `link`, `linking`, `part`, `shown`,
  `given`, an object's reference or a `Transactions.Refused`), its writes (`assign`, `insert`, `remove`, `create`, `upserted`), its transaction's `uid`,
  its transaction itself, `transaction()` (a context manager in Python, a function given the scope's body in
  TypeScript), which gives the `Transactions.Transaction` and commits at its end, or commits nothing where
  `txn.refusal` is set or a write failed having written,
  and, where it is a cache layer, `cache` and `knows`. Its store gives it by overriding `store.interpreter()`. Every write is made in the layer's one transaction, which no
  other is made within: a frame's writes are visible to the frames after it; where a frame `txn.exec` gives is
  annotated with an error, or it raises having written, the transaction is refused, `txn.refusal`, a
  `Transactions.FrameError`, the error itself its `error`, which the layer's commit reads, committing nothing
  ([LAY-06](mbse:mbse-schemas/python3/tests/40_Layers.ipynb#LAY-06) ·
  [LAY-06](mbse:mbse-schemas/typescript5/tests/40_Layers.ipynb#LAY-06)). `Transactions.Transaction(interpreter, life)` is its
  transaction open, whose `exec` the interpreter runs. `store.transduce`, and the deprecated `store.transaction`, open
  their transaction by the store's interpreter's `transaction()`: a layer gives its transaction there, never by
  overriding the store's methods. A store in memory's is `Transactions.InMemory`
  ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#stacking-by-mutation-transactions)).
  - Python: [LAY-01: The base class and a layer's](mbse:mbse-schemas/python3/tests/40_Layers.ipynb#LAY-01) · TypeScript: [LAY-01: The base class and a layer's](mbse:mbse-schemas/typescript5/tests/40_Layers.ipynb#LAY-01)
  - Python: [LAY-02: A layer not built on proxies interprets as a store in memory does](mbse:mbse-schemas/python3/tests/40_Layers.ipynb#LAY-02) · TypeScript: [LAY-02: A layer not built on proxies interprets as a store in memory does](mbse:mbse-schemas/typescript5/tests/40_Layers.ipynb#LAY-02)
  - Python: [LAY-07: A layer gives its transaction by its interpreter's `Interpreter.transaction()`](mbse:mbse-schemas/python3/tests/40_Layers.ipynb#LAY-07) · TypeScript: [LAY-07: A layer gives its transaction by its interpreter's `Interpreter.transaction()`](mbse:mbse-schemas/typescript5/tests/40_Layers.ipynb#LAY-07)
- **What your layer needs is public, one copy every layer shares**, each taking what the layer gives through its
  hooks: its `given` refuses an object with no reference with `Transactions.Refused(message, target, life)`; its
  `insert` replaces the one entry held where `Transactions.single(relation, me)`; its commit checks each relation it
  inserted into with `check_uniques(relation, inserted)`, records the transaction with
  `Provenance.record(interpreter, expression, created, written)`, and gathers what it commits, net, from its own
  transaction, as `Changes.gather(interpreter, uid, made, deleted, removed, inserted, changed, held)`; the schema a
  path implies is `References.implied(store, path)`; and a callback is built into an expression by `store.expressed(spec)`,
  as `txn.exec` builds one, so that `Changes.apply` works within it in any layer.
  - Python: [LAY-05: What every layer shares, public](mbse:mbse-schemas/python3/tests/40_Layers.ipynb#LAY-05) · TypeScript: [LAY-05: What every layer shares, public](mbse:mbse-schemas/typescript5/tests/40_Layers.ipynb#LAY-05)
- **An error is annotated on its frame, in the stream**, not raised by `exec`; the transaction is then refused
  (`txn.refusal`) and commits nothing: `store.transduce` reports it as its outcome, and the deprecated scope raises
  the first error annotated, as the deprecated `store.transaction` does. An error no one frame made, in the expression,
  ends the stream with it, carrying the frames made of its input frame and not given.
  - Python: [EXE-06: Errors annotated in the stream](mbse:mbse-schemas/python3/tests/38_Exec.ipynb#EXE-06) · TypeScript: [EXE-06: Errors annotated in the stream](mbse:mbse-schemas/typescript5/tests/38_Exec.ipynb#EXE-06)

## Limits and traps

- **Entries change only through an object's named adjacency.** There is no relation-level verb; an anonymous adjacency
  is not a member, so a spec cannot write it.
  - Python: [VAL-15: An anonymous adjacency lets an object fill a link, with no member and nothing held](mbse:mbse-schemas/python3/tests/08_Validators.ipynb#VAL-15) · TypeScript: [VAL-15: An anonymous adjacency lets an object fill a link, with no member and nothing held](mbse:mbse-schemas/typescript5/tests/08_Validators.ipynb#VAL-15)
- **No expressions yet.** Until mbse-expressions evaluates them
  ([CAP-142: expressions evaluated in queries](mbse:mbse-basis/docs/capabilities/CAP-142.md)), the executor refuses
  `requires`, variables, a reduce that collects and a partition both `first` and `last`, before writing anything.
  Filter by spec, or in your own code over the frames given back.
  - Python: [T10.9: What it does not do yet](mbse:mbse-schemas/python3/tutorials/10_Asking_The_Store.ipynb#T10.9) · TypeScript: [T10.9: What it does not do yet](mbse:mbse-schemas/typescript5/tutorials/10_Asking_The_Store.ipynb#T10.9)
  - Python: [TXN-09: What a transaction refuses before it runs (a symbol no term before binds](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-09) · TypeScript: [TXN-09: What a transaction refuses before it runs (a symbol no term before binds](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-09)
- **A change to an existing schema is seen only at commit.** A transaction that adds a property to a schema writes no
  object with that property: write the data in a second transaction
  ([CAP-124: writes all-or-nothing in transactions](mbse:mbse-basis/docs/capabilities/CAP-124.md)).
  - Python: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/python3/tutorials/02_An_Address_Book.ipynb#T02.7) · TypeScript: [T02.7: Phones: a list for one contact, or objects to share](mbse:mbse-schemas/typescript5/tutorials/02_An_Address_Book.ipynb#T02.7)
  - Python: [TXN-05: A transaction's proposals](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-05) · TypeScript: [TXN-05: A transaction's proposals](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-05)
- **A spec that clears and then inserts does not hold afterward**, so it writes again on every run, and the store ends
  the same ([CAP-174: a spec that clears then inserts holds when re-run](mbse:mbse-basis/docs/capabilities/CAP-174.md)).
  - Python: [TXN-14: Removing entries through a spec](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-14) · TypeScript: [TXN-14: Removing entries through a spec](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-14)
- **An upsert finds an object by its identity, never by a property that may change.** Its identity is its path ([CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md),
  [CAP-119: owned objects found by path](mbse:mbse-basis/docs/capabilities/CAP-119.md)). Name what it must find again
  as a singleton, or as an owned object by its owner and key (its owner's symbol, and a spec inserting the owner's
  entry under that key, linking the object's symbol), or by its reference, and write the rest. An upsert that finds an
  object by a property a later transaction changes finds nothing when a journal is replayed again, and makes a second
  one. A counted object has no identity: give what a journal must find again an owner or a singleton, and replay a
  journal in its order ([CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md)).
  - Python: [T12.3: A journal, replayed in another store](mbse:mbse-schemas/python3/tutorials/12_Keeping_History.ipynb#T12.3) · TypeScript: [T12.3: A journal, replayed in another store](mbse:mbse-schemas/typescript5/tutorials/12_Keeping_History.ipynb#T12.3)
  - Python: [PRV-06: Replaying the same expression writes nothing twice](mbse:mbse-schemas/python3/tests/34_Provenance.ipynb#PRV-06) · TypeScript: [PRV-06: Replaying the same expression writes nothing twice](mbse:mbse-schemas/typescript5/tests/34_Provenance.ipynb#PRV-06)
  - Python: [TXN-06: store.transaction](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-06) · TypeScript: [TXN-06: store.transaction](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-06)
- **No partial writes.** A transaction that raises, or that is refused when it ends (an owned object with no owner),
  writes nothing. Transactions on one store do not nest.
  - Python: [TXN-11: A transaction's imperative scope](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-11) · TypeScript: [TXN-11: A transaction's imperative scope](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-11)
- **Every error is reported, on the frame it concerns.** An error a term meets on a frame (a path that resolves to
  nothing, ...) does not stop the others: that frame is annotated with it (`frame.errors`, each its `subterm`, the
  failing term's path in the expression's wire form, its `kind` and its `message`) and kept as bound as it was. Then
  nothing is written: `store.transduce`'s stream has given every frame, and its end reports the first such error as
  its `refusal`; the deprecated `store.transaction` raises it, of its own class, with every frame in `error.frames`:
  read them to report all that failed, not only the first. An error in the expression itself is
  raised before any frame is made (`frames` empty); one at the commit carries the frames unannotated
  ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)).
  - Python: [TXN-18: A transaction whose frames partly fail is uncommitted, whole](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-18) · TypeScript: [TXN-18: A transaction whose frames partly fail is uncommitted, whole](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-18)
  - Python: [TXN-19: Every error is reported](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-19) · TypeScript: [TXN-19: Every error is reported](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-19)
  - Python: [TXN-20: Errors of no one frame](mbse:mbse-schemas/python3/tests/31_Transactions.ipynb#TXN-20) · TypeScript: [TXN-20: Errors of no one frame](mbse:mbse-schemas/typescript5/tests/31_Transactions.ipynb#TXN-20)

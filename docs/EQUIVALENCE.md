<!-- nav -->
[← 12 · Keeping history: provenance, journals and snapshots (TypeScript)](../typescript5/tutorials/12_Keeping_History.ipynb) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

# Equivalence of the implementations

`python3/` and `typescript5/` implement the same framework ([the schema-driven data features](https://github.com/pitaman71/mbse-basis/blob/main/docs/features/README.md#schema-driven-data)). This document defines what
"equivalent" means for them, how it is checked, where they deliberately differ, and how to keep them equivalent.

## What equivalent means

1. **Same API.** The same modules, classes, methods and argument order, with the same names (snake_case included):
   `store.Schemas.OfObject(lambda o: o.properties([...]))` and `store.crm.Contact(callback)` of a `Builders.Store`,
   `Plain.ToPlain(store).Reachable(schema, value)`, `JSON.FromJSON(store)(schema, text)`, `Validators.Validate(store)`.
   Only the unavoidable language mechanics differ (see below).
2. **Same behavior.** The same results, the same error classes, and byte-identical error and validation messages.
3. **Same data on the wire.** For the same objects built the same way, JSON output is byte-identical: the same keys
   (paths, their keys given by naming patterns, and counted objects' numbers, in either language), key order, float
   formatting, escapes and whitespace. YAML output may be formatted differently but reads
   back to the same values, in either implementation and under a YAML 1.1 reader.
4. **Interchangeable data.** Each implementation reads the other's JSON and YAML back into the same graphs, which
   validate.
5. **Same tests.** The same test suites and cases, with the same IDs in the same order and the same assertions.
6. **Same coverage.** Each suite covers all of its implementation's framework code: every statement and branch in
   Python, every statement, branch and function in TypeScript.

## How it is checked

| Check | Where |
|---|---|
| Every test case exists in both implementations, same ID, same order, except the adapters' suites (below) | `python3/tests/*.ipynb`, `typescript5/tests/*.ipynb` |
| Messages are byte-identical | cases that assert exact messages, e.g. SCH-12, SCH-13, PLN-11 (26 malformed snapshots), VAL-03, VAL-06 |
| Decoding errors: same class, reason and location | shared tables embedded verbatim in both suites: JSN-09 (62 JSON inputs), YML-06 (48 YAML inputs); PLN-11, PLN-12 (paths) |
| JSON is byte-identical; YAML and JSON are interchangeable | the CONF suite over the shared corpus in `conformance/` |
| Each corpus is current | CONF-01 |
| API conformance to the visitor protocols, on classes and on live instances | VIS-01, VIS-02 |
| The text inside messages (`repr`, float `repr`, type names, sort order) is Python's | TXT-01..04 |
| Full code coverage in both | the coverage gates below |
| The TypeScript core runs without Node (browsers, Deno) and still produces the identical corpus | `tsconfig.core.json`, `npm run portability` (see the TypeScript test plan) |

The corpus (`python3/mbse/Schemas/Conformance/Corpus.py`, `typescript5/src/Conformance/Corpus.ts`) builds eight cases
statement for statement: an address book, scalar edge values, a family with a cycle and a self-loop, a three-link
relation, strings that YAML readers misread, value objects with union and intersection values, lists, and a module of
the corpus's own schemas. See `conformance/README.md`.

Run everything:

```sh
(cd python3 && uv sync --all-extras && uv run pytest)
(cd typescript5 && npm install && npm test)
```

## Coverage

| | Python | TypeScript |
|---|---|---|
| Tool | coverage.py, branch mode, subprocesses measured (`[tool.coverage]` in `pyproject.toml`) | c8 (`.c8rc.json`, all files under `src/Framework`) |
| Command | `uv run coverage run -m pytest && uv run coverage combine && uv run coverage report` | `npm run coverage` |
| Gate | `fail_under = 100` | `--check-coverage --100` |
| Required | 100% of statements and branches | 100% of statements, branches, functions and lines |

The commands print the counts. They differ between the languages because the tools count differently (V8 counts
`??`, `?.` and each `case` as branches), not because the code differs. Coverage was made equal by the same means in
both:

- A gap in one implementation was closed by an assertion in the shared case, added to both suites (VIS-07, SCH-17,
  PRX-16, PRX-17, PRX-21, PLN-14, PLN-15, VAL-13, EMB-02, EMB-03, EMB-09, JSN-09..11, YML-13, TXT-01..04, CHG-13).
  A gap never became a one-language test, except for rows about JavaScript-only mechanics (probes, `in`, `inspect`,
  assigning to a visitor, a prototype-less object), which are listed below.
- Code that no input could reach was removed from both implementations: branches in `Plain` that `_check` already
  excludes, a YAML key check the loader already makes, and in TypeScript helper methods, exports and emitter paths
  nothing used.
- No code is excluded with pragmas or ignore comments.

Examples and the conformance writer are run by EX-01 and CONF-01 but are not part of the framework and not measured.

## Deliberate differences

These were agreed before the TypeScript port. Each is asserted by the cases listed, so a change in either direction is
noticed.

| Area | Python | TypeScript | Why | Cases |
|---|---|---|---|---|
| Import path | `mbse.Schemas.Framework`, in the `mbse` namespace package that related packages share | `@mbse/schemas/Framework`, in the `@mbse` scope | a module specifier is a path, not a dotted name; a scope is the nearest equivalent | all |
| Scalar host types | `int`, `float`, `str`, `bool`, `bytes` | `BigInt`, `Number`, `String`, `Boolean`, `Uint8Array` | JavaScript's constructors are its runtime type objects | SCH-01..05 |
| Integers | `int` | `bigint` | `number` cannot tell `1` from `1.0` and rounds above 2^53 | SCH-03, JSN-05, JSN-07 |
| Plain mappings | `dict` | `Map<string, PlainData>` | object literals reorder integer-like keys and mishandle `__proto__` | SCH-11, PLN-02 |
| Schema data equality | `==` | `.equals()` | no operator overloading | SCH-01, SCH-15 |
| A transaction's frames, as `store.transaction` gives them (a class private to the interpreters), and the errors annotated on them (`Transactions.FrameError`) | a frame a `dict` subclass with `errors`, its `journal`, a `Changes.Transaction`, its bindings read from it, and `terminal`; the terms that made it, and whether they changed anything, kept in `_trail` and `_changed`, which `repr` does not show, being a `dict`'s; an error a frozen dataclass, compared with `==`, its `error` None where annotated otherwise; one read from a frame's value stands for an error of its kind, `ValueError`, `TypeError` or `LookupError`, else `RuntimeError` | a frame a `Map` subclass with `errors`, its `journal`, its bindings read from it, and `terminal`; the terms that made it, and whether they changed anything, kept in `_trail` and `_changed`, not enumerable, so that inspecting a frame does not show them; an error a class, compared by `.equals()`, its `error` `null` where annotated otherwise; one read from a frame's value stands for an error of its kind, `ValueError`, `TypeError` or `LookupError`, else `Error` | each language's mapping, as plain mappings are; no operator overloading; JavaScript has no `RuntimeError` | TXN-18, REF-10, EXE-06, EXE-09, EXE-10 |
| Adjacencies in proxies (`Proxies.OfAdjacency.Data`) | a `tuple` subclass; `at(key)` takes a tuple for a key of several values | a callable `Proxy` over a frozen `Array` subclass, so `instanceof Array` but not `Array.isArray`; its `at(key)` replaces the array's `at(index)`, and its `map` and `filter` make plain arrays; `at(key)` takes an array for a key of several values | each language's read-only sequence, and a member is callable | PRX-18, PRX-19 |
| A module's schemas by name (`Builders.Store.module(path).schemas`) | a `dict` | a `Map` | only a `Map` keeps every key's order | SNP-01 |
| A global schema's pending specs ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](https://github.com/pitaman71/mbse-basis/blob/main/docs/capabilities/CAP-348.md#decided)) | held in the schema data's `__dict__` under `_specs`, which no dataclass field is; `Plain`'s and `Validators`' entry methods each call `Schemas._ready(schema)` | held under a module-private `Symbol`, a property that is not enumerable; `Plain`'s and `Validators`' entry functions are wrapped by `Proxies._readied`, which derefs a path and calls `Schemas._ready` | each language's way to keep state on an object that its fields, equality, printing and copying do not see; TypeScript's entry points are functions that one wrapper already wraps | GLB-01..17 |
| Outcomes (`Validators.Check`) | an `Outcome` is a dataclass, compared with `==` | an `Outcome` is a class, compared by its fields | no operator overloading | VAL-16 |
| A context's entries by name (`Contexts.entries(store, context, container)`) | a `dict` | a `Map` | each language's mapping, as plain mappings are; the context itself is a `Contexts.OfContext` value in both | CTX-02 |
| Errors | built-in exceptions | built-in `TypeError`; `ValueError`, `AttributeError`, `KeyError`, `LookupError`, `NotImplementedError` from `Errors` | JavaScript lacks the others | throughout |
| Callable entry points | objects with `__call__` | functions with the per-kind forms attached | no callable instances | PLN-01 |
| Callable visitors (data instances, members) | `__call__` | a `Proxy` with a function target, its `name` and `length` hidden, so that members of those names are the schema's; `typeof` says `"function"`, and `instanceof` names the visitor's class | one member is both getter and setter ([CAP-107: one visitor protocol reads and writes data](https://github.com/pitaman71/mbse-basis/blob/main/docs/capabilities/CAP-107.md#seams), Seams) | VIS-03, PRX-02 |
| Scalar comparison | a scalar visitor compares (`==`), orders (`<`) and hashes as its value (`card.name == "Ada"`), a read-only one hashable | read first: `card.name.get() === "Ada"`; `==` converts through `[Symbol.toPrimitive]`, but is not the idiom; a member is never `===` a scalar | `===` cannot be overloaded | VIS-06 |
| Scalar sugar | the dunders `int`, `float`, `str`, `bool`, `bytes`, each needing its own type | `[Symbol.toPrimitive]`: a string for the `"string"` hint (template strings, `String()`), an int or a float for `"number"` (`+`, `Number()`, `BigInt()`), any scalar but bytes for `"default"` (`+ ""`, `==`); `valueOf()` any scalar, bytes included; never `===` on a member, and no truthiness | JavaScript converts through these two hooks only | VIS-06, BLD-12 |
| `name in visitor` | not defined (`hasattr` is always true: a name the schema lacks reads as empty) | whether the schema declares the name, or the visitor has it | the `has` trap | PRX-02, PRX-21, VIS-05, EMB-02 |
| Reading callbacks (`Readers.Read`) | `Callable[[V], V]` | `(reader: V) => any`, so that every `Visitors.OfX`, whose callbacks return the writable visitor, is a `Readers.OfX` to the type checker | TypeScript checks callback return types covariantly | VIS-01 |
| Keyword arguments | `indent=2` | `{ indent: 2 }` | no keyword arguments | JSN-04 |
| A visitor's lifetime ([CAP-315: every read within a transaction or through a follow](https://github.com/pitaman71/mbse-basis/blob/main/docs/capabilities/CAP-315.md#decided)) | the durable object and a transaction's proxy are the same class used twice (`_ObjectData`, `_RecordData`, `_Entry`, `_ContainerData`), the proxy sharing the durable one's state and wrapping it (`_durable`); every visitor checks its `_life` in `__getattribute__`; a visitor made from another is given that one's life where it is made | a transaction's proxy is a second shell (`Proxy`) over the durable object's state, the first shell being the durable one; each shell checks its life in its traps, and sets the life of the shell whose member or method runs while it runs, so that a visitor made meanwhile, or handed to a callback, lives by it | TypeScript already holds each visitor's state apart from its shell, so a second shell over the same state is the smallest way to wrap it; Python's proxies are their own state. The same visitors are refused in both, with the same message | LIF-01..06 |
| A container's index of several ints | a tuple, `(1, 2)` | an array, `[1n, 2n]` | no tuples in JavaScript; messages show either as a list, `[1, 2]` | CNT-01, CNT-06 |
| A value of any schema's schemas (`Schemas.OfAny.Value`) | a tuple, `OfAny.Value((Int,), description=...)`; `plain_forms` a `frozenset` | an array, `new OfAny.Value([Int], { description })`; `plain_forms` a `Set` | each language's sequence and set | ANY-01, ANY-05 |
| A container's size | `len(container)` | `container.length` | each language's own | CNT-01, BLD-06 |
| Finalizer arguments | extra arguments raise `TypeError` | checked explicitly | JavaScript ignores extra arguments | SCH-09, PRX-04, BLD-12 |
| Subclasses of scalars | rejected | boxed primitives and `Buffer` rejected | the nearest analogues | SCH-03 |
| What a snapshot's reader ignores (`Snapshot(snapshot, ignored)`) | each a dict, `{"path": ..., "reason": ...}` | each an object, `{ path, reason }` (`Plain.Ignored`) | the language's own record | EXT-05 |
| A member named by a Python keyword (`Mutations.OfLink.Set`'s `def`) | reached through `getattr(builder, "def")` | `builder.def(...)` | `def` is a keyword in Python alone | MUT-02 |
| A name a visitor's schema lacks | reads as empty; a name starting with `_` raises `AttributeError`, as does, on a property or a container's element, a name its value's kind lacks | reads as empty; a name starting with `_`, or a JavaScript protocol probe (`then`, `toJSON`, ...) the schema does not declare, reads as `undefined`, as does, on a property or a container's element, a name its value's kind lacks | awaiting or printing a visitor must not throw | VIS-05, PRX-02, PRX-18, EMB-12 |
| A store's builders by name (`store.<Name>()`) | `__getattr__`; an unknown name raises `AttributeError` | the store is a `Proxy`; an unknown name throws `AttributeError`, except the protocol probes; `Proxies.OfStore.builder` returns `any`, as proxy builders are typed loosely | as for proxies | STO-01, STO-04 |
| Schema builders (`Builders.OfX.Builder`) and their visitors | classes whose members are descriptors, a member for each property and adjacency of the meta-schema; `B.OfObject.Builder(...)` | `new B.OfObject.Builder(...)` gives a `Proxy` (as proxies are, `Proxies._shell`): its own methods first, then its members by name, typed loosely (`any` by name), so callbacks are annotated `(t: any)`; a name starting with `_` reads as `undefined` | a member is both getter and setter, and the names come from the meta-schemas | BLD-01..13 |
| An object's data through its store (`Visitors.OfStore.values`, `.entries`; `Proposals.OfStore`) | the holder is the object's data itself; its tables are keyed by the relation's `id` | the holder is the state behind the proxy (`Proxies._innerOf`); its tables are keyed by the relation schema | a TypeScript proxy is a `Proxy` over its state, and a `Map` keys by object; likewise the objects a transaction's builders created and wrote (`Proposals.OfStore.created`, `.written`), by `id` in Python, a `Set` of them in TypeScript | TXN-12, PRV-05 |
| Building in a store (`store.moduleName.[...].schemaName(...)`, `Builders.Store`) | `__getattr__` gives a path, one part per attribute; a name starting with `_` raises `AttributeError` | the store is a `Proxy`, and so is each path: a name the store lacks starts a path; one starting with `_` throws `AttributeError`, and JavaScript's protocol probes (`then`, ...) and symbols read as `undefined` | awaiting or printing a store or a path must not throw | BLD-02 |
| What an install is given (`store.transaction(install)`) | an object whose `__getattr__` gives the transaction's members and the store's schemas by name; a name starting with `_` raises `AttributeError` | a `Proxy` doing the same; JavaScript's protocol probes (`then`, ...) and symbols read as `undefined` | awaiting or printing it must not throw | INS-03 |
| A store's plain schemas of schemas and basic scalars, by name | registered in the store when it is made, each reached by its path (`store.Schemas.OfObject`, `store.Schemas.OfInt.as_schema()`) | the same; a path is a `Proxy`, whose `as_schema()` gives the schema | both read a path as the schema it names | BLD-01 |
| The mutation schemas (`Mutations`), which every store holds | `Builders.Store()` imports `Mutations` when it is called, which imports `Builders`; `Mutations.SCHEMAS` a tuple | `Builders` and `Mutations` import each other, and `Builders` builds the schemas at its end through `Mutations._build`, handing it the builders, so they exist whichever module is imported first; `Mutations.SCHEMAS` an array | an ES module's imports are evaluated before its body, so a cycle is broken by building late; each language's sequence | MUT-01 |
| A map given whole (a container property's value in proxies, a form's `attributes` and other container properties in `Builders`) | a `Mapping` (`{"math": 3}`) | a `Map` or a record (`{ math: 3n }`) | as for `Modules`, a record is the literal by name | BLD-06, BLD-13 |
| A schema object named in a message (`Builders`: `a builder of ... is given X`, `link ... cannot link X`) | the data class's `repr()`, every field | `<ScalarData object>`, its class's name | JavaScript has no dataclass `repr`; messages match up to the object | BLD-04, BLD-08 |
| A visitor's default `repr()` (one that gives none of its own, such as the peer shorthand's `OfThem` visitor) | `<mbse.Schemas.Framework.Proxies._Them object at 0x...>` | `<_Them object>` | no module path or address to show | BLD-13 |
| A random source | `Stores.PCG32(42)`; `next_u32()` gives an `int` | `new Stores.PCG32(42n)`; `next_u32()` gives a `bigint` | integers are `bigint`s | RND-01..03 |
| Objects no singleton reaches (Stores) | STO-02 checks, once garbage is collected, that its schema still holds an object the program dropped | checked without collecting | JavaScript has no deterministic collection to observe; its schema holds it in both | STO-02 |
| Name collisions (F2) | names starting with `_` and a builder's own methods (`create`, `clone`, `update`) are never members | the same, and a declared name wins over JavaScript's own members (`toString`, ...) | `Object.prototype` names every object | PRX-04 |
| Lookup by keys | `adjacency({"name": ...})` takes any mapping | an object literal, `{ name: ... }` | an object literal is JavaScript's mapping literal | IDN-06 |
| Lone surrogate encoded as UTF-8 | raises | replaced with U+FFFD | `TextEncoder` behavior | JSN-06 |
| YAML formatting | PyYAML's layout | own block emitter; no line folding, no `...` after a top-level scalar | values are what must match | YML-04, YML-08, CONF-03 |
| YAML dependency | optional extra, imported on first use | regular dependency | npm has no optional extras in the same sense | YML-11 |
| Randomized tests | Hypothesis | fast-check, fixed seed | the respective standard tools | PROP-01..05 |
| YAML syntax errors | PyYAML's reason and position | the `yaml` package's reason and position | two parsers; the framework's own YAML profile is identical (YML-06) | YML-06b |
| YAML the parsers disagree on | e.g. a document after `...` without `---` is a syntax error | the same input is two documents | YAML 1.1 and 1.2 parsers; both reject it, differently | YML-06b |
| Reading JSON | `json` reads valid input; the reference parser (`JSON._Parser`) reads input `json` rejects, to report the problem | the reference parser reads all input | speed in Python; JSN-09 checks the reference parser reads valid input exactly as `json` | JSN-09 |
| Byte-like subclass named in errors | `bytearray` | `Buffer` | the nearest analogues | PRX-17 |
| `Proxies.OfObject.Builder` | a class, taking the store first | a function returning the builder, taking the store first; `Proxies.OfObject.Data` is the class, and the builders' classes are in `Proxies._internals` | builders are `Proxy` objects | PRX-16, VIS-02 |
| Objects without a class | none | `Object.create(null)` is named `object` | JavaScript-only | TXT-03 |
| Incomparable (`Comparison`) | `None` | `null` | the respective "no value" | CMP-01..13 |
| Message text helpers | none: `repr()` and `type(v).__name__` are built in | `Repr` (`repr`, `typeName`, `tokenName`, ...) exported, for packages that must word messages as Python does | JavaScript has no `repr` | TXT-01..04 |
| Typing of the proxy DSL | untyped, like all Python | proxy builders, instances and their members are typed loosely (`any` by name), so callbacks given to them are annotated `(x: any)`; the old schema builders (`Schemas.OfX.Builder`) are fully typed, while `Builders`' are typed as proxy builders are (below) | the names come from schemas at runtime; per-schema types are the job of generated code | all proxy cases |
| Test runner | pytest + nbmake | `tests/run-notebooks.ts` | no maintained TypeScript kernel is required to run headless | all |
| A cache layer's transaction and the layer below's (`_Lower`), in the same order in both: the cache layer's writes, its owners settled and its unique clauses checked, then the layer below's commit, then the cache layer's | `Transactions._Lower` enters the layer below's scope, a context manager, as the cache layer's transaction begins, and exits it in `Builders.Store._settled`, after the cache layer's checks; where the cache layer's raises, it exits it with the error; `forward` is a generator | `Proxies.OfStore._proposing` runs a transaction's writes and checks through `_checking`, which `Builders.Store` runs within the layer below's scope, a function, by `_Lower.within`, so that the layer below commits as they end, before `_settled`; `forward` collects the layer below's observable, produced synchronously | the TypeScript scope is a function, not a context manager: the layer below's transaction is held open by running the cache layer's writes and checks within it | BLW-04, BLW-10, BLW-13 |
| A layer's interpreter (`Transactions.Interpreter`, its hooks, and `Transactions.InMemory`) | an `abc.ABC` whose hooks are abstract methods, so that it, or a class that leaves one out, cannot be made (`TypeError`); its transaction, `transaction()`, a context manager giving the transaction open; `cache` and `life` properties; the walk's own methods snake_case (`_given_back`, `_from_below`) | an abstract class, its constructor refusing being called for it (`TypeError`), its hooks abstract members the type checker requires of a layer's class; its transaction, `transaction(body)`, a function giving `body` the transaction open and giving back what it returns; `cache` and `life` getters; the walk's own methods camelCase (`_givenBack`, `_fromBelow`), as its functions were | TypeScript checks a class's abstract members when it is compiled, not when it is made, and its scopes are functions; the hooks are named alike in both | LAY-01..04, LAY-07 |
| How a store gets its interpreter (`store.interpreter()`) | `Proxies.OfStore.interpreter` imports `Transactions` when first called, and makes `InMemory(store)` | `Transactions` gives `Proxies` its maker as it loads (`Proxies._interpreters`), so that `Proxies`, which it imports, imports it not | an ES module's imports are evaluated before its body, so a cycle is broken by registering late | LAY-01 |
| A cache layer's own write through (`_writing`, `_forward`) | `Builders.Store._writing` a context manager, around the outermost builder write in the transaction, after which what the transaction has changed is sent below | `Builders.Store._writing(write)` a function, the same | the languages' write scopes | BLW-10 |
| The transaction open, and its stream of frames (`Transactions.Transaction`, `txn.exec`) | `with store.transaction() as txn:`; a generator, its items each a `References.OfFrame` value or a `References.OfEnd` value, as in TypeScript; an input stream any iterable, a generator's, a `dict` iterating its keys, each refused; an error of no one frame raised from it | the imperative scope's function given it, named with a default so that the function declares no parameter, `store.transaction((txn: any = null) => { ... })`; an observable of the framework's own (`Transactions.Observable`: `subscribe` with an observer, or its `next`, `error` and `complete`, giving back a `Subscription`, given first to the observer's `start`; `"@@observable"`, for RxJS and the ECMAScript Observable proposal), produced synchronously as it is subscribed to; an input stream an iterable, a generator's, or an observable, `store.transduce`'s among them, a `Map` iterating its entries, each refused; an error of no one frame its `error`, thrown from `subscribe` where the observer gives none | TypeScript has no context manager, and a function declaring a parameter is one building an expression; the user's choice, "Python generator and Typescript observable" (CAP-310), the core depending on no package | EXE-01..07 |
| A transaction as a transducer (`store.transduce`) | `store.transduce(spec)` a function; called, a generator, nothing executed until it is iterated; its input any iterable `txn.exec` takes, or None, one empty frame; abandoned by closing the generator (`close()`, or its being collected), its transaction dropped and an input generator closed; its transaction opened by the store's interpreter's `transaction()`, a context manager | `store.transduce(spec)` a function; called, an observable (`Transactions.Observable`), nothing executed until it is subscribed to, each subscription one transaction; its input an observable, an iterable `txn.exec` takes, or null, one empty frame, an input observable subscribed to as it is executed and unsubscribed from where it is left; abandoned by unsubscribing within `next`, its transaction dropped; its transaction opened by the store's interpreter's `transaction(body)`, a function | a generator is pulled, an observable pushes; TypeScript's scope is a function, not a context manager; the same items, outcome and order in both | TRD-01..09 |
| Adapters | `Adapters.Dataclasses`, between dataclasses and object schemas | none yet | an adapter translates its language's own type declarations, so each language has its own adapters and its own suite for them | DC-01..09 |

The framework design's "Language bindings" summarized the same mapping; this document is now its one home.

## Tutorials

`python3/tutorials/` and `typescript5/tutorials/` are the same twelve case studies: the same problems, the same
reasoning, in the same order, with the same outputs wherever the bindings agree (every error and validation message
does). They differ only where the table above does, and the TypeScript notebooks point each difference out. Both are
run as tests (`uv run pytest`, `npm test`), and both are committed with outputs: Python's from its kernel, TypeScript's
from Deno's Jupyter kernel.

Two conventions are specific to the TypeScript notebooks, not to the binding:

- The framework's `JSON` module is imported as `Json`. In a notebook, a top-level `JSON` import shadows the global
  `JSON`, which Deno's kernel itself uses.
- Examples build through a store (`store.Contact((c: any) => ...)`, the store declared `any`) and annotate DSL callbacks `(x: any)`, per the table above.

Both languages' steps carry the same IDs, `## NN.k · title`, in the same order, and each step's markdown cell starts
with the same anchor, `<a id="Tnn.k"></a>`, which the skill links. Two case studies differ in their cells: in case
study 2, Python prints `toolkit.entries` from its source in a code cell, and TypeScript pastes `toolkit.ts`'s
`entries` into a markdown cell, so its notebook has one cell fewer (28 to Python's 29); in case study 4, TypeScript
notes that a year is a `BigInt` in a cell of its own before step 04.2, so its notebook has one cell more (24 to
Python's 23). The step IDs are the same.

When a case study changes, change both, and rerun both notebooks to refresh their outputs.

## Cases in one language only

Every case, a tutorial step's or a test's, has a twin in the other language with the same ID and anchor, except these,
which test what only one language has. The skill may link them in that language alone; SKL-03 accepts each listed here
as having no twin, and no other, and SKL-04 counts each for that language alone.

| Cases | Language | Why |
|---|---|---|
| `DC-01`, `DC-02`, `DC-03`, `DC-04`, `DC-05`, `DC-06`, `DC-07`, `DC-08`, `DC-09` | Python | the dataclasses adapter (`Adapters.Dataclasses`, the Adapters row above) is Python's own |

## What the port found

Porting and cross-checking found two bugs in the Python implementation, both fixed and now tested in both:

- **F14:** Python's YAML dumper left `y`, `Y`, `n`, `N` unquoted; the YAML 1.1 specification makes them booleans.
  Found by CONF-03 reading Python's YAML with a spec-compliant 1.1 reader; tested by YML-02b.
- **F15:** in Python `Validators`, an instance attribute shadowed the recorder's `adjacencies()` method. Found while
  porting; the recorder went with the visitor protocol's rewrite, which reads through the visitors themselves.

Normalizing decoding errors (see [CAP-159: error handling during deserialization is consistent across Python3 and Typescript5 bindings](https://github.com/pitaman71/mbse-basis/blob/main/docs/capabilities/CAP-159.md)) found more, all fixed and tested in both:

- Python decoded JSON bytes with `surrogatepass`, accepting encoded lone surrogates that TypeScript's decoder
  rejected, and TypeScript's UTF-32 decoder accepted surrogate code points. Both now decode strictly (JSN-09).
- TypeScript's YAML parser accepted control characters that PyYAML rejects; both now reject them with PyYAML's
  message (YML-06).
- `FromPlain` converted scalar values while building, so a bad value in a later object left earlier objects built.
  Values are now decoded while checking, before any builder is called (PLN-14).
- A duplicate key written as an alias was located at the anchor in Python and at the alias in TypeScript; both now
  locate keys where they are written (YML-06).

Equalizing coverage found more differences, all fixed in the direction noted and tested in both:

- Python's `JSON.dumps` and `YAML.dumps` accepted non-plain data (JSON turned `1` keys into `"1"`; YAML wrote tags);
  both now refuse it with TypeScript's messages (JSN-10, YML-13).
- Entry properties that are not scalar values were accepted by TypeScript, and by Python unless unhashable (then a bare
  `unhashable type` error); both now raise `an entry property must be a scalar value or a value object, got X` (PRX-17).
- Proxies accepted a non-proxy as a builder's source in Python; now refused in both (PRX-16).
- Parse-error messages and positions differed in TypeScript for bad escapes, trailing commas, oversized integers and
  UTF-32 input; they now match Python's `json` (JSN-09). Python's advice about `sys.set_int_max_str_digits()` is
  dropped from its message, as it does not apply to TypeScript.
- Classes named in TypeScript messages appeared as `Array`, `Map`, `Object`; they now appear as Python's `list`,
  `dict`, `object`, e.g. `unsupported scalar type <class 'list'>` (SCH-12, TXT-01, TXT-03).

## Keeping them equivalent

When changing behavior:

1. Change both implementations in the same commit, with the same names and the same messages.
2. Add or change the test case in both suites under the same ID and position.
3. If the change affects serialized data, update both `Corpus` modules identically and regenerate both corpora:
   `uv run python -m mbse.Schemas.Conformance.write` and `npm run conformance`. CONF-02 fails until the JSON matches.
4. If a language forces a difference, add it to the table above and to both test plans, with the cases that assert
   it. Differences not listed here are bugs.
5. Run both suites under their coverage gates, the TypeScript one on every supported Node version (`nvm use 22`,
   `24`, `26`), and `npm run portability`. A new gap is closed in both suites under the same ID, or by removing the
   unreachable code from both.

---

<!-- nav -->
[← 12 · Keeping history: provenance, journals and snapshots (TypeScript)](../typescript5/tutorials/12_Keeping_History.ipynb) · [Home](../README.md) · [Conformance corpus →](../conformance/README.md)

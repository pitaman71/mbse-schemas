<!-- nav -->
[← TypeScript package](../README.md) · [Home](../../README.md)

# Test plan — typescript5

Scope: everything under `typescript5/src/Framework` (Errors, Repr, Visitors, Schemas, Proxies, Reachable, Plain, JSON,
YAML, Validators, Comparison), the examples under `typescript5/src/Examples`, and cross-implementation conformance
with `python3`. The design reference is [the schema-driven data features](https://github.com/pitaman71/mbse-basis/blob/main/docs/features/README.md#schema-driven-data). This plan mirrors `python3/tests/TestPlan.md` case
for case: the same suites, the same case IDs in the same order, the same assertions, except for the language
differences listed below.

## Running

```sh
cd typescript5
nvm use                                   # Node 24 from ../.nvmrc; package.json requires >= 22
npm install
npm test                                  # type-checks everything, then runs every notebook under tests/ and tutorials/ headless
npx tsx tests/run-notebooks.ts tests/05_Plain.ipynb
npm run coverage                          # npm test under c8; fails below 100% statements, branches, functions, lines
npm run portability                       # the core without Node: browser bundle, then a smoke test under Deno
npm run conformance                       # regenerate ../conformance/typescript5 after a deliberate change
npx tsx src/Examples/AddressBook.ts       # an example
```

Notebooks are committed without outputs. `tests/run-notebooks.ts` is the counterpart of pytest + nbmake: each
notebook's code cells run in order as one module in a fresh process (state carries between cells as in a kernel, and
each notebook makes its own stores), and a failure names the case, the error and its position. With `--typecheck` the
notebooks are also type-checked under the project's strict `tsconfig.json`. Opening them interactively needs a
TypeScript kernel (e.g. tslab or `deno jupyter`), which the test run does not.

## Conventions

As in Python: one suite per notebook, which fails when it throws, rejects a promise unhandled, or prints a stack
trace (`run-notebooks.ts`); a heading `XXX-NN · title` starts a case; *specified* cases state what
the design requires and *pinned* cases (headings say *Finding Fn (pinned)*) record current behavior on open
questions. `tests/support.ts` mirrors `tests/support.py` (`raises`, `entries`, `value_of`, `same_graph`,
conformance checks) plus `equal` (Python's `==` on plain data) and `map` (a `Map` literal from an object literal). Randomized cases
use fast-check with a fixed seed and 200 runs per property (Hypothesis in Python).

## Suites

| Notebook | Suite | Cases | Focus |
|---|---|---|---|
| `01_Schemas.ipynb` | SCH | 28 | as in Python; host types are `BigInt`, `Number`, `String`, `Boolean`, `Uint8Array`; SCH-17 rebuilds `A` in its own block, so names it `Again.A` (a name is registered once); SCH-14 reads a one-branch flat union's int as `BigInt(card.code)` where Python reads `int(card.code)`, and compares snapshots with `equal` where Python uses `==` |
| `02_Visitors.ipynb` | VIS | 7 | as in Python; conformance is checked at runtime by method presence and `Function.length`, the read-only views by the type checker; data instances are callable as a `Proxy` with a function target (`typeof` is `"function"`); the scalar sugar is `[Symbol.toPrimitive]` and `valueOf`; JavaScript's probes and `in` on a builder |
| `03_Proxies.ipynb` | PRX | 21 | as in Python, plus JavaScript protocol probes (`then`, `toString`, symbols, `in`) on instances, adjacencies, entry builders, link members and stores, `util.inspect` of instances, builders and members, the Jupyter display hook (`Symbol.for("Jupyter.display")`, used by Deno's kernel), and the reprs of builders of value objects and adjacencies |
| `04_Reachable.ipynb` | RCH | 8 | as in Python |
| `05_Plain.ipynb` | PLN | 20 | as in Python; the same malformed documents with byte-identical `DecodeError` paths and reasons |
| `06_JSON.ipynb` | JSN | 11 | as in Python, including Python's exact output format; the 62-row JSN-09 table of `DecodeError`s is shared verbatim and matches exactly |
| `07_YAML.ipynb` | YML | 14 | as in Python; the `yaml` package in YAML 1.1 mode is the "stock 1.1 reader"; the shared YML-06 table matches exactly, syntax errors (YML-06b) carry the `yaml` package's reasons |
| `08_Validators.ipynb` | VAL | 16 | as in Python, with byte-identical problem messages |
| `09_Properties.ipynb` | PROP | 5 | as in Python, with fast-check |
| `10_Examples.ipynb` | EX | 1 | every example exits cleanly in its own process |
| `11_Conformance.ipynb` | CONF | 4 | as in Python, from this side |
| `12_Text.ipynb` | TXT | 4 | `Repr` produces Python's text: `repr`, float `repr`, type names (plus one row for a prototype-less object), code-point order |
| `13_Comparison.ipynb` | CMP | 14 | as in Python; incomparable is `null`, and strings compare by code point, not by UTF-16 code unit |
| `14_Embedded.ipynb` | EMB | 13 | as in Python; the runtime's own probes (`then`, symbols) are not members, and `in` on a value object says what its schema declares, and on a property whose value has one kind its members |
| `15_Skill.ipynb` | SKL | 3 | as in Python, SKL-02 retired |
| `20_Stores.ipynb` | STO | 8 | as in Python; the store protocol's arities are checked from `STORE_PROTOCOLS` (interfaces vanish at runtime), and STO-05 builds its unplaced value object through `Proxies._internals` |
| `21_Random.ipynb` | RND | 3 | as in Python; PCG32 computes on `bigint`s, and the UTF-8 bytes of keys are encoded without `TextEncoder` |
| `22_Parametrics.ipynb` | PAR | 12 | as in Python |
| `23_Containers.ipynb` | CNT | 7 | as in Python; an index of several ints is an array, `[1n, 2n]`, not a tuple; a container's size is `length`, not `len()`; the writer's option is `ToPlain(store, { flat: true })` |
| `24_Any.ipynb` | ANY | 9 | as in Python; `OfAny.Value` is constructed with an array of schemas, `new S.OfAny.Value([Int], { description })` |
| `25_Builders.ipynb` | BLD | 13 | as in Python; builders, their members and the store's paths are `Proxy` objects typed loosely, so callbacks are annotated `(t: any)`; a name starting with `_` reads as `undefined` on a visitor, and throws `AttributeError` on the store and its paths, whose protocol probes read as `undefined`; a path's `as_schema()` gives the schema it names; a map is given as a `Map` or a record; a schema object in a message is `<ScalarData object>`; a few assertions cover TypeScript's branches (a clause of one name beside a clause of several, removing by a template of container properties, a meta-schema missing, a link given a link, a term of a dialect, a refinement's own index, an argument for an undeclared parameter, an unnamed relation of three links, a visitor's default `repr`) |
| `26_Mutations.ipynb` | MUT | 6 | as in Python; a link's `def` is spelt `.def`, which Python reaches through `getattr`; plain mappings are `Map`s, ints `bigint`s, and `Mutations.SCHEMAS` is an array |
| `27_Snapshots.ipynb` | SNP | 5 | as in Python; builders and the store's paths are `Proxy` objects typed loosely, so callbacks are annotated `(t: any)`; plain mappings are `Map`s, ints `bigint`s; a snapshot written again is compared as its JSON text, `unique` clauses as sorted lists |
| `28_Extensions.ipynb` | EXT | 6 | as in Python |
| `29_Identity.ipynb` | IDN | 8 | as in Python |
| `30_Patterns.ipynb` | PAT | 5 | as in Python; schema data compares by `.equals()` |
| `31_Transactions.ipynb` | TXN | 25 | as in Python; a mapping is a `Map` or a record, ints `bigint`s; a frame `store.transaction` gives a `Map`, its error raised carrying it in `frames`; TXN-03 checks that the store holds a term's pattern, but not that it goes with its transaction, since a test cannot force a collection (the store holds such objects in a `WeakSet`); TXN-15 cannot force a collection either, nor reuse an object's memory: it checks that every schema object the transaction made is changed at once, which this store has always done, numbering what it holds |
| `32_Installs.ipynb` | INS | 6 | as in Python; the transaction an install is given is a `Proxy`, and JavaScript's protocol probes (`then`) read as `undefined` |
| `33_References.ipynb` | REF | 24 | as in Python; a frame `store.transaction` gives is a `Map`, and a map's frames are `Map`s; `txn.exec`'s stream an observable, collected by `streamed`; a name declared in an earlier cell taken, the module's own |
| `34_Provenance.ipynb` | PRV | 11 | as in Python; a frame is a `Map`, and an unset property reads as `null` or `undefined` where Python reads None |
| `35_Changes.ipynb` | CHG | 16 | as in Python; a journal's plain form is read by `JSON.loads`, as a `Map`, its ints `bigint`s |
| `36_Below.ipynb` | BLW | 17 | as in Python; a store given a layer below is `new B.Store(below)`, and the store given none has `_below` `null`; the cache layer's transaction is the imperative scope's, `store.transaction((txn: any = null) => { ... })`, and its writes, owner settlement and unique checks run within the layer below's scope, which commits as they end, before the cache layer's proposals do; a test double of a layer below (BLW-06) gives its transaction by its interpreter (`Interpreter.transaction(body)`), a function; BLW-13 watches the layer below's commit through `_settled`, set on the store, its `exec` an observable of the framework's own; a term's `then` is written within the term's callback, as EXE writes it |
| `37_Lifetimes.ipynb` | LIF | 6 | as in Python; the imperative transaction is `store.transaction(() => { ... })`, a frame's journal read as plain data, a `Map` of `Map`s, a transaction's visitor a second shell over the durable object's state (docs/EQUIVALENCE.md) |
| `38_Exec.ipynb` | EXE | 10 | as in Python; the imperative scope's function is given the transaction open, and names it with a default, so that it declares no parameter: `store.transaction((txn: any = null) => { ... })`; the stream is an observable of the framework's own (`Transactions.Observable`: `subscribe` with an observer, or `next`, `error` and `complete`, giving back a `Subscription`, given first to the observer's `start`; `"@@observable"`, for RxJS and the ECMAScript Observable proposal), produced synchronously as it is subscribed to; unsubscribed from within `next`, it is given nothing more, what it wrote kept by the transaction; an error of no one frame is its `error`, thrown from `subscribe` where the observer has none, as Python raises it to whoever reads the stream; the completion marker a `References.OfEnd` value, as in Python; an input stream an iterable, a generator's; a `Map` given as frames iterates its entries, each refused |
| `39_Contexts.ipynb` | CTX | 5 | as in Python |
| `40_Layers.ipynb` | LAY | 8 | as in Python; the base class is an abstract class whose constructor refuses being called for it, and its hooks are absent from its prototype and present on `InMemory`'s (LAY-01), where Python's is an `abc.ABC` whose `__abstractmethods__` are the hooks; the test layer's transaction `layer.transaction((txn) => ...)` |
| `41_Transduce.ipynb` | TRD | 9 | as in Python; `store.transduce(spec)(inputs)` an observable (`Transactions.Observable`), executing nothing until subscribed to, each subscription one transaction, consumed by `subscribe`, abandoned by unsubscribing within `next`; an input stream an observable, logged as it is subscribed to (`arriving`), and the stream function between two transducers an observable of its own (`carried`), which unsubscribes from the one it reads where it is left; a frame's ints `bigint`s |
| `42_Includes.ipynb` | INC | 5 | as in Python; a schema's members by name are `Map`s, so a listed member is reached as `Person.properties.get("age")`; a term's `then` is given within its builder's callback, as every suite gives it; the imperative scope's function names the transaction open with a default, `store.transaction((txn: any = null) => { ... })`, and `txn.exec`'s stream is an observable, collected by `items` |
| `43_Globals.ipynb` | GLB | 17 | as in Python; a spec is an arrow function, `(o: any) => ...`, and one that records its call before it writes is a comma expression, `(o: any) => (calls.push("A"), o.properties(...))`; a schema's members by name are `Map`s; scalar schemas compare by `.equals()`; a store-free builder is `new S.OfContainer.Builder()`; a schema the spec reads may be a `const` declared below in the same block, read when the spec runs |

Total: 404 cases, the sum of the rows above, with the same IDs in the same order as the Python suites, SKL-02 retired. Python's DC suite tests its dataclasses
adapter, which has no TypeScript counterpart (see `docs/EQUIVALENCE.md`).

## Language differences

Each of these was agreed before the port. Tests assert the TypeScript behavior and say so in the case.

| Area | Python | TypeScript | Cases |
|---|---|---|---|
| int / float | `int` / `float` | `bigint` / `number` (keeps int and float distinct, unbounded ints) | SCH-03, JSN-05, JSN-07 |
| Scalar host types | `str`, `int`, ... | `String`, `BigInt`, `Number`, `Boolean`, `Uint8Array` | SCH-01..05 |
| Plain mappings | `dict` | `Map<string, PlainData>` (keeps order for every key, incl. `"2"` and `"__proto__"`) | SCH-11, PLN-02 |
| Schema equality | `==` on data | `.equals()` (no operator overloading) | SCH-01, SCH-15 |
| Subclasses of scalars | `int` subclasses rejected | boxed primitives and `Buffer` rejected | SCH-03 |
| A name a visitor's schema lacks | reads as empty; a name starting with `_` raises `AttributeError` | reads as empty; a name starting with `_`, or a JavaScript protocol probe the schema does not declare, reads as `undefined` | VIS-05, PRX-02, PRX-18 |
| Callable visitors | `__call__` | a `Proxy` with a function target, its `name` and `length` hidden | VIS-03 |
| Scalar sugar | the dunders, each of its own type | `[Symbol.toPrimitive]` and `valueOf`; never `===` on a member | VIS-06 |
| Scalar comparison | a scalar visitor compares, orders and hashes as its value (`card.name == "Ada"`) | compared once read (`card.name.get() === "Ada"`) | VIS-06 |
| Name collisions (F2) | names starting with `_` and a builder's own methods are never members | the same, and declared names win over JavaScript's own members | PRX-04 |
| Lookup by keys | any mapping | an object literal, `{ name: ... }` | IDN-06 |
| Finalizer arguments | extra arguments raise `TypeError` | the same, checked explicitly (JavaScript ignores extra arguments) | SCH-09, PRX-04 |
| Lone surrogate to UTF-8 | raises `UnicodeEncodeError` | `TextEncoder` substitutes U+FFFD | JSN-06 |
| YAML text | PyYAML's layout (folds long lines, `...` after a top-level scalar) | own block emitter (no folding, no end marker); values are identical | YML-04, YML-08, CONF-03 |
| YAML dependency | optional extra, imported on first use | regular dependency | YML-11 |
| Recursion | Python's recursion limit | no fixed limit; the traversal is iterative in both | RCH-07 |
| YAML syntax errors | PyYAML's reason and position | the `yaml` package's reason and position; the framework's own profile matches exactly (YML-06) | YML-06b |
| Reading JSON | `json` for valid input, the reference parser to report problems | the reference parser for all input | JSN-09 |
| Byte-like subclasses | `bytearray` is not scalar (`got bytearray`) | `Buffer` is not scalar (`got Buffer`) | SCH-03, PRX-17 |
| `Proxies.OfObject.Builder` | a class | a function returning the builder (`Proxies.OfObject.Data` is the class, so `instanceof` works) | PRX-16 |
| Objects without a class | none | `Object.create(null)` is named `object` | TXT-03 |
| Schema builders (`Builders`) and building in a store | descriptors and `__getattr__`; a name starting with `_` raises `AttributeError` | `Proxy` objects, members typed loosely; a name starting with `_` reads as `undefined` on a visitor, throws `AttributeError` on the store and its paths | BLD-01..13 |
| A store's plain schemas of schemas, by name | registered in the store, reached by its paths (`store.Schemas.OfObject`) | the same, a path a `Proxy` | BLD-01 |
| A map given whole | a `Mapping` | a `Map` or a record | BLD-06, BLD-13 |
| A context's entries by name (`Contexts.entries`) | a `dict` | a `Map` | CTX-02 |
| A schema object in a message | its dataclass `repr()` | `<ScalarData object>` | BLD-04, BLD-08 |
| A visitor's default `repr()` | `<...Proxies._Them object at 0x...>` | `<_Them object>` | BLD-13 |
| Incomparable | `None` | `null` | CMP-01..13 |
| Message text helpers | built in | `Repr` exported | TXT-01..04 |
| An error a frame's value annotates, of a kind the framework does not raise, raised where its scope commits nothing | `RuntimeError` | `Error` | EXE-06 |
| A mapping given to `txn.exec` as its frames | a `dict` iterates its keys, each refused | a `Map` iterates its entries, each refused | EXE-01 |
| A transducer's stream (`store.transduce(spec)(inputs)`), consumed and abandoned | a generator, iterated; abandoned by `close()`, an input generator closed | an observable, subscribed to; abandoned by unsubscribing, an input observable unsubscribed from | TRD-01..09 |

## Findings

The findings F1–F17 and F19 are shared with Python (see `python3/tests/TestPlan.md`). F1 (NEL) and F14 (single-letter YAML
1.1 booleans) never occurred here: the TypeScript YAML emitter was written with both in place. F15 (a shadowed recorder
method) was the Python bug found while porting; the recorder went with the visitor protocol's rewrite. F16 (a
transaction deferring updates of schema objects it made, where one held before had gone and its `id()` was
reused) was Python's alone: this store numbers the schema objects it holds, and JavaScript has no `id()`.

The supported Node versions (22, 24, 26 at the time of writing) are each run through `npm run coverage`: tests and
coverage must pass on every one, since coverage that happens incidentally can differ between versions. Doing so found
one TypeScript-only bug:

| ID | Finding | Status | Cases |
|---|---|---|---|
| F16 | Inspecting an instance (`console.log`, `util.inspect`) threw `AttributeError: values` on Node 22, which calls the inspect hook with the proxy as `this`; later versions only reached the hook incidentally | Fixed: the hook reads the target's state | PRX-02 |
| F18 | An observable's subscriber that gave no `error` handler was given no error: a stream's error of no one frame was dropped silently | Fixed in 0.44.0: thrown from `subscribe`, as Python raises it to whoever reads the stream | EXE-07 |

## Not testable yet

The same as in Python: deletion,
meta-schemas and schema serialization, an "any value" kind,
mixing implementations (generated bindings will live in separate repositories, one per target language).

## Code coverage

`npm run coverage` runs the suites under c8 (`.c8rc.json`: `src/Framework`, all files) and fails below 100% statements,
branches, functions and lines; the suites currently reach 100% on all four, as the Python suites do under coverage.py.
Every gap was closed in the shared case in both languages, or by removing code no test could reach from both. See
`../../docs/EQUIVALENCE.md`.

## Portability

`src/Framework` (and the conformance corpus) is platform-neutral: it runs in Node, browsers and Deno. Three checks
keep it so:

- `tsconfig.core.json` compiles it with no Node types and only the ES library, plus the few Web APIs every runtime has
  (`types/web.d.ts`: `TextDecoder`). Using `Buffer` or a `node:` module fails to compile. `npm test` runs this first.
- `npm run portability` bundles `tests/portability/smoke.ts` for the browser with esbuild, which fails on any Node
  built-in, and runs the bundle under Deno with Node's globals removed. The smoke test renders the conformance corpus
  (byte-identical to the committed files, JSON also to Python's) and loads and validates every implementation's JSON
  and YAML: 30 checks. It needs Deno on the PATH.
- The notebooks, the test runner, the examples and `src/Conformance/write.ts` stay Node-only.

---

<!-- nav -->
[← TypeScript package](../README.md) · [Home](../../README.md)

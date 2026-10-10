# mbse-schemas in TypeScript

Import from `@mbse/schemas/Framework`, and error classes from `@mbse/schemas/Framework/Errors`. The API mirrors
Python name for name, snake_case included (`as_native`, `properties_of`). It runs on Node 22+, in browsers and in
Deno.

## A complete program

Components own ports, wires connect ports and carry a label, and each port describes its signal as a value object.
It writes the same JSON as the Python version, byte for byte.

```typescript
import { JSON, Proxies, Schemas as S, Validators } from "@mbse/schemas/Framework";

const native = (name: string, type: S.OfNative.Spec) => (p: S.OfProperty.Builder) => p.name(name).of(new S.OfNative.Data(type));

// A value with no identity: a value object.
const Signal = new S.OfObject.Builder().properties(native("width", BigInt), native("unit", String)).create();

// Things with identity: object schemas.
const Component = new S.OfObject.Builder().name("Component").ref().properties(native("name", String)).create();
const Port = new S.OfObject.Builder().name("Port").ref().properties(native("name", String), (p) => p.name("signal").of(Signal)).create();

// Every collection is a relation. unique("owner"): entries that agree on the port agree on the owner.
const Ownership = new S.OfRelation.Builder().name("Ownership").links("owner", "port").unique("owner").create();
const Wire = new S.OfRelation.Builder().name("Wire").links("source", "target").properties(native("label", String)).create();

// Each object sees a relation through one of its links (an adjacency).
new S.OfObject.Builder(Component).relations((r) => r.name("ports").of(Ownership).me("owner")).update();
new S.OfObject.Builder(Port).relations((r) => r.name("owner").of(Ownership).me("port"),
  (r) => r.name("fanout").of(Wire).me("source"),
  (r) => r.name("fanin").of(Wire).me("target")).update();
// A store holds named schemas, each under its own name; the objects built with them belong to it.
const store = new Proxies.OfStore();
for (const schema of [Component, Port, Ownership, Wire]) store.register(schema);
const B = store;

const irq = B.Port().name("irq").signal((s: any) => s.width(1n).unit("bit")).create();
const picIn = B.Port().name("pic_in").create();
const cpu = B.Component().name("cpu").ports((e: any) => e.port(irq)).create();
B.Port(irq).fanout((e: any) => e.target(picIn).label("interrupt")).update();
if (irq.signal.width !== 1n) throw new Error("unexpected width");

const text = JSON.ToJSON(store).Reachable(Component, cpu);
const copy = JSON.FromJSON(B).Reachable(Component, text) as Proxies.Instance; // decoders return unknown
if (Validators.Validate(B).Reachable(Component, copy).length > 0) throw new Error("invalid");
```

## Differences from Python

| Python | TypeScript |
|---|---|
| `int`, `float`, `str`, `bool`, `bytes` | `BigInt`, `Number`, `String`, `Boolean`, `Uint8Array` as native types. An `int` value is a `bigint` (`7n`); `7` is a float |
| `None` (absent, unknown, incomparable) | `null` |
| `dict` plain data | `Map<string, PlainData>` (`Plain.ToPlain` returns Maps) |
| `Schemas.OfObject.Builder()` | `new S.OfObject.Builder()` (schema builders are classes) |
| proxy builders and instances | typed loosely by name (`any`): annotate their callbacks `(x: any) =>` |
| decoders return the object | `FromPlain`/`FromJSON`/`FromYAML` return `unknown`: cast to `Proxies.Instance` |
| `AttributeError`, `ValueError`, `KeyError`, `NotImplementedError` | classes of the same names in `@mbse/schemas/Framework/Errors`; `TypeError` is JavaScript's |

## Cheat sheet

```typescript fragment
new S.OfObject.Builder().ref().properties(spec, ...).relations(spec, ...).create(); // .ref(): a reference object schema
new S.OfObject.Builder().properties(spec, ...).create();  // a value object schema, for a property's type
new S.OfObject.Builder(existing).relations(...).update();   // add adjacencies once the relations exist
new S.OfRelation.Builder().links("a", "b").properties(spec, ...).unique("a").create();
S.OfNative.resolve((n) => n.token("ccpp", "int32_t").bits(32n));   // any format's token; a width in bits or bytes
new S.OfName.Builder().name("Reach").create();                   // a name; what specializes it gives it shape
new S.OfObject.Builder().name("Email").specializes((e) => e.general(Reach)); // every Email is a Reach
S.supertypes(t); S.subtypes(t); S.properties(t);                  // through Specializes; a type's properties, its supertypes' too
r.name("tags").me("owner").of((rel) => rel.links("owner").properties(text("value")));   // a list: a one-link relation inline
rel.links("owner").properties(text("key"), text("value")).unique("value");   // a dict, keyed by `key`; several keys: a matrix
new S.OfObject.Builder().name("crm.Contact");                     // a name, identifiers separated by dots, on any kind
new S.OfObject.Builder().description("A person we know");         // documentation, on any element: schema, property,
schema.properties.get("home")?.type;                              // adjacency; a property is an element
new S.OfObject.Builder().parameters((p) => p.name("n").of(spec)); // parameters, on any kind of schema
new S.OfApply.Builder().of(Matrix).arguments({ rows: 2n, cols: 3n }); // a type: a parametric schema applied, by name; .argument("n", 3n)
n.bits(new S.Form.Data("variable", { name: "n" }));               // a term where a width stands
Validators.Check(store)(schema, obj).holds;                       // true, false, or null where unknown
S.equivalent(a, b, evaluate);                                     // the same after substitution: Square(4n) is Matrix(4n, 4n)
const store = new Proxies.OfStore(); store.register(schema); const B = store;   // under schema.name; stores are isolated
store.extent("Name"); store.singleton("Global");           // a schema's objects its singletons reach; a singleton
new Stores.PCG32(42n).split("key").next_u32();             // a random source, given to whatever draws from it
Proxies.store_of(obj);                                     // the store a proxy belongs to
B.Name().prop(value).adjacencyName((e: any) => e.link(obj).entryProp(v)).create();
B.Name(obj).prop(v).update();                              // .clone() makes a changed copy instead
B.Name().adjacencyName((e: any) => e.link.of(Other, (o: any) => o.prop(v)));   // a link builds an object: name its schema
irq.fanout.map((e: any) => [e.target, e.label]);             // an adjacency: an Iterable of full entries (Proxies.OfEntry.Data),
                                                              // every link the owner's own included; links and properties as attributes
B.Name().reach.of(Email, (e: any) => e.address("a@b"));   // a value of a type that specializes the property's, given as itself
B.Name().tags((e: any) => e.value("a")).create();          // a list's entries; obj.tags.project("value")
B.Name().attrs((e: any) => e.key("gain").value(1.5)).create(); // a keyed list; obj.attrs.at("gain").value; obj.cells.at([1n, 2n])
JSON.ToJSON(store).Reachable(schema, root); JSON.FromJSON(store).Reachable(schema, text);
Validators.Validate(store)(schema, obj); Validators.Validate(store).Reachable(schema, root);
new Comparison.OfObject(schema, a, { store }).compare(new Comparison.OfObject(schema, b, { store }));   // -1, 0, 1 or null
Modules.read(store, Modules.write(store, [Contact]));         // named schemas to a module's snapshot, and back (a Map, by name)
Reflection.of(store).extent("Schemas.OfObject");                     // a store's schemas as objects, to match
Paths.of(store).of(obj); Paths.of(store).find(path);         // names that survive changes elsewhere: "book.Directory/contacts[0]"
new Stores.Combined(schemas, trees);                              // stores of different implementations, as one
```

## Go deeper

| Topic | Read |
|---|---|
| The same nine case studies as the Python tutorial | [typescript5/tutorials/](https://github.com/pitaman71/mbse-schemas/blob/main/typescript5/tutorials/README.md) |
| Where the languages deliberately differ, and why | [EQUIVALENCE.md](https://github.com/pitaman71/mbse-schemas/blob/main/docs/EQUIVALENCE.md) |
| Self-checking example programs | [src/Examples/](https://github.com/pitaman71/mbse-schemas/blob/main/typescript5/src/Examples) |

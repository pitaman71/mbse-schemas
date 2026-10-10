// Schema builders example: builder semantics, Spec forms, and on-demand validation.
//
// Nothing here builds instances; it exercises Schemas.OfX.Builder and Schemas.OfX.Data.validate().

import { ValueError } from "@mbse/schemas/Framework/Errors";
import { Schemas } from "@mbse/schemas/Framework";
import { assert, raises } from "./_support.js";

// --- Spec forms ---

// A type is given as itself: a schema, reused as is (not copied), or an inline one built by its kind's builder.
const Text = new Schemas.OfNative.Data(String);
assert(new Schemas.OfNative.Builder().type(String).create().equals(Text));
const Named = new Schemas.OfObject.Builder()
  .properties(
    (prop) => prop.name("first").of(Text),
    (prop) => prop.name("last").of(Text),
  )
  .create();
assert(Named.properties.get("first")?.type === Text && Named.properties.get("last")?.type === Text);

// A type is never inferred from a callable.
raises(TypeError, () => new Schemas.OfObject.Builder().properties((prop) => prop.name("x").of(((t: unknown) => t) as never)).create()); // deliberate misuse

// A Spec callable must return its builder.
raises(TypeError, () => new Schemas.OfObject.Builder().properties((() => undefined) as never).create()); // deliberate misuse

// --- Builder finalization ---

raises(ValueError, () => new Schemas.OfObject.Builder(Named).create()); // create() is only valid without a source
raises(ValueError, () => new Schemas.OfObject.Builder().clone()); // clone() needs a source
raises(ValueError, () => new Schemas.OfObject.Builder().update()); // update() needs a source

// clone() leaves the source untouched; update() changes it in place and returns it.
const Extended = new Schemas.OfObject.Builder(Named).properties((prop) => prop.name("middle").of(Text)).clone();
assert(Extended !== Named && Extended.properties.has("middle") && !Named.properties.has("middle"));

const updated = new Schemas.OfObject.Builder(Named).properties((prop) => prop.name("nickname").of(Text)).update();
assert(updated === Named && Named.properties.has("nickname"));

// A builder keeps its own copies: finalizing twice gives independent schemas, and later edits do not leak.
const builder = new Schemas.OfObject.Builder().properties((prop) => prop.name("a").of(Text));
const first = builder.create();
builder.properties((prop) => prop.name("b").of(Text));
const second = builder.create();
assert([...first.properties.keys()].join() === "a" && [...second.properties.keys()].join() === "a,b");

// Redefining a property replaces it.
const Retyped = new Schemas.OfObject.Builder(first)
  .properties((prop) => prop.name("a").of(new Schemas.OfNative.Data(BigInt)))
  .clone();
assert((Retyped.properties.get("a")?.type as Schemas.OfNative.Data).equals(new Schemas.OfNative.Data(BigInt)) && first.properties.get("a")?.type === Text);

// --- Relations and cardinality ---

// A map a -> [key] -> b: a relation with links a, b and property key. ISO 4217 currency codes as keys.
const Product = new Schemas.OfObject.Builder().properties((prop) => prop.name("sku").of(Text)).create();
const Money = new Schemas.OfObject.Builder()
  .properties((prop) => prop.name("minor_units").of(new Schemas.OfNative.Data(BigInt))) // e.g. cents
  .create();
const Prices = new Schemas.OfRelation.Builder()
  .links("product", "price")
  .properties((prop) => prop.name("currency").of(Text)) // ISO 4217 alpha code, e.g. 'EUR'
  .unique("price") // (product, currency) determine the price
  .unique("product", "currency") // each price belongs to one product under one currency
  .create();
new Schemas.OfObject.Builder(Product).relations((adj) => adj.name("prices").of(Prices).me("product")).update();
new Schemas.OfObject.Builder(Money).relations((adj) => adj.name("priced").of(Prices).me("price")).update();
for (const schema of [Product, Money, Prices]) assert(schema.validate().length === 0, String(schema.validate()));

// Pure ownership and a directory keyed within its parent, written as in FRAMEWORK.md.
const Ownership = new Schemas.OfRelation.Builder().links("parent", "child").unique("parent").create();
const Directory = new Schemas.OfRelation.Builder()
  .links("parent", "child")
  .properties((prop) => prop.name("key").of(Text))
  .unique("parent", "key")
  .unique("child")
  .create();
assert(Ownership.validate().length === 0 && Directory.validate().length === 0);

// --- Validation catches problems, but only when asked ---

// Building an invalid schema succeeds; validate() reports the problems.
const NoLinks = new Schemas.OfRelation.Builder().create();
assert(NoLinks.validate().some((p) => p.includes("at least one link")));
assert(new Schemas.OfRelation.Builder().links("contact").create().validate().length === 0); // one link: its entries hold values

const Clash = new Schemas.OfRelation.Builder()
  .links("owner", "item")
  .properties((prop) => prop.name("item").of(Text))
  .create();
assert(Clash.validate().some((p) => p.includes("both link and property")));

const DuplicateLinks = new Schemas.OfRelation.Builder().links("node", "node").create();
assert(DuplicateLinks.validate().some((p) => p.includes("duplicate link")));

const UnknownUnique = new Schemas.OfRelation.Builder().links("a", "b").unique("c").create();
assert(UnknownUnique.validate().some((p) => p.includes("unknown")));

const WrongSide = new Schemas.OfObject.Builder()
  .relations((adj) => adj.name("things").of(Ownership).me("owner")) // Ownership's links are parent, child
  .create();
assert(WrongSide.validate().some((p) => p.includes("not a link")));

const NameClash = new Schemas.OfObject.Builder()
  .properties((prop) => prop.name("children").of(Text))
  .relations((adj) => adj.name("children").of(Ownership).me("parent"))
  .create();
assert(NameClash.validate().some((p) => p.includes("both property and adjacency")));

for (const unsupported of [Array, Map, Uint16Array]) { // the JavaScript counterparts of complex, list, bytearray
  assert(new Schemas.OfNative.Data(unsupported).validate().length > 0);
  const bad = new Schemas.OfObject.Builder().properties((prop) => prop.name("x").of(new Schemas.OfNative.Data(unsupported as never))).create();
  assert(bad.validate().length > 0, unsupported.name);
}

// --- Singletons ---

const Registry = new Schemas.OfObject.Builder().singleton("iso3166.Registry").create();
assert(Registry.singleton === "iso3166.Registry" && Registry.validate().length === 0);

// --- Names and specializations (schema level) ---
//
// A name is a type and nothing else; what specializes it gives it shape. A type's properties are its own and those of
// the types it specializes, and a property stated twice is of both types.

const ContactMethod = new Schemas.OfName.Builder().name("ContactMethod").create();
const Email = new Schemas.OfObject.Builder().name("Email")
  .specializes((e) => e.general(ContactMethod))
  .properties((prop) => prop.name("address").of(Text))
  .create();
assert(ContactMethod.validate().length === 0 && Email.validate().length === 0
  && Schemas.subtypes(ContactMethod).length === 1 && Schemas.subtypes(ContactMethod)[0] === Email);

const Timestamped = new Schemas.OfObject.Builder().properties((prop) => prop.name("updated").of(Text)).create();
const EpochStamped = new Schemas.OfObject.Builder()
  .specializes((e) => e.general(Timestamped))
  .properties((prop) => prop.name("updated").of(new Schemas.OfNative.Data(BigInt)))
  .create();
assert(EpochStamped.validate().some((p) => p.includes("can never be present"))); // no value is both text and an int

console.log("SchemaBuilders: all checks passed");

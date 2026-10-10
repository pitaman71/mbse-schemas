/**
 * Reflection: schemas as reference objects.
 *
 * A schema is a reference object of its kind's meta-schema (`Schemas.OfObject.Schema`, named 'Schemas.OfObject', and the
 * like for every kind, parameters included): it is identified by itself, and writes itself through `accept`, each schema
 * it refers to a link to that schema's object (`Schemas.Properties`, `Schemas.Specializes`, ...). A named schema's
 * symbol, in a snapshot, is its name. What refers to a schema is held by the schema that refers to it, so the ends at
 * which a schema is referred to are implied: nothing writes them, and a builder ignores entries added to them.
 *
 * `of(store)` is a store whose objects are schemas: it registers the meta-schemas and meta-relations, builds schema data
 * by their bindings (so that snapshots of schemas are read back as schemas, a term as its neutral form), and resolves a
 * reference that a snapshot does not hold by name among the schemas `store` registers (`outside`). The extent of each
 * meta-schema is the schemas of its kind that `store` registers, and the named schemas they refer to, in name order, read
 * from the registry when asked. Predicates (mbse-patterns) read schemas there with `get` and quantify over their entries.
 *
 * A module (`Schemas.OfModule`) is a reference object too, a named set of schemas; a snapshot of one holds the schemas
 * it defines and the unnamed schemas they refer to, and refers to any other by name.
 */

import * as Bindings from "./Bindings.js";
import { Entry, State } from "./Bindings.js";
import { ValueError } from "./Errors.js";
import type { PlainData, PlainMap } from "./Plain.js";
import { compareStrings, repr, sortedStrings } from "./Repr.js";
import * as Schemas from "./Schemas.js";
import type * as Stores from "./Stores.js";
import * as Validators from "./Validators.js";
import type { Native, OfObject, Visitable } from "./Visitors.js";

export { Entry, State };

type Schema = Schemas.Type | Schemas.OfRelation.Data | Schemas.OfParameter.Data;

/** The meta-schemas of the kinds of named schemas. */
export const META: readonly Schemas.OfObject.Data[] = [
  Schemas.OfNative.Schema, Schemas.OfObject.Schema, Schemas.OfName.Schema, Schemas.OfUnion.Schema, Schemas.OfIntersection.Schema,
  Schemas.OfApply.Schema, Schemas.OfRelation.Schema];

// --- Terms and native values, in their plain form ---

/** A native value's plain form, as a `Schemas.Form.Value`: its basic type's branch, e.g. `{"int": 3}`. */
export function native_plain(value: unknown, what: string): PlainMap {
  const host = Schemas.NATIVE_TYPES.find((token) => Schemas.isNativeOf(token, value));
  if (host === undefined) throw new TypeError(`${what} is not a native value: ${repr(value)}`);
  const schema = new Schemas.OfNative.Data(host);
  return new Map([[(schema.token as Schemas.OfNative.Token).name, schema.to_plain(value)]]);
}

/** The native value of a `Schemas.Form.Value`'s plain form, e.g. `{"int": 3}`. */
export function native_of(plain: PlainMap): Native {
  const [[name, value]] = [...plain] as [[string, PlainData]];
  return new Schemas.OfNative.Data(new Schemas.OfNative.Token(Schemas.BASIC, name)).from_plain(value);
}

/** A term's plain form: its neutral form, `Schemas.Form.Schema`'s. */
export function form_plain(term: unknown): PlainMap {
  const neutral = Schemas.Form.of(term);
  return present([["dialect", neutral.dialect], ["kind", neutral.kind],
    ["attributes", [...neutral.attributes].map(([name, value]) => new Map<string, PlainData>([["name", name],
      ["value", native_plain(value, `attribute ${repr(name)} of a term`)]]))],
    ["arguments", neutral.arguments.map((argument) => new Map([["term", form_plain(argument)]]))]]);
}

/** The form a plain form describes. */
export function form_of(plain: PlainMap): Schemas.Form.Data {
  const attributes = (plain.get("attributes") as PlainMap[] | undefined) ?? [];
  once(attributes, "attribute");
  return new Schemas.Form.Data(plain.get("kind") as string,
    new Map(attributes.map((a) => [a.get("name") as string, native_of(a.get("value") as PlainMap)])),
    ((plain.get("arguments") as PlainMap[] | undefined) ?? []).map((argument) => form_of(argument.get("term") as PlainMap)),
    (plain.get("dialect") as string | undefined) ?? null);
}

/** `contents` without what is absent or empty. */
function present(contents: [string, PlainData][]): PlainMap {
  return new Map(contents.filter(([, value]) => value !== null && value !== undefined && !(Array.isArray(value) && value.length === 0)));
}

/** Refuses a list of a schema's members that names one twice: a schema's lists are in declaration order, so nothing
 * but this keeps their names distinct. */
function once(members: readonly ReadonlyMap<string, unknown>[], what: string): void {
  const names = members.map((member) => member.get("name"));
  for (const name of names) {
    if (names.indexOf(name) !== names.lastIndexOf(name)) throw new ValueError(`${what} ${repr(name)} is listed twice`);
  }
}

// --- Schemas as states: what each kind writes, and how it is built from what is read ---

/** A schema a link targets: one of any kind, a relation included. */
function linked(schema: unknown): unknown {
  const kinds = [Schemas.OfNative.Data, Schemas.OfObject.Data, Schemas.OfName.Data, Schemas.OfUnion.Data, Schemas.OfIntersection.Data,
    Schemas.OfApply.Data, Schemas.OfRelation.Data];
  if (!kinds.some((kind) => schema instanceof kind)) throw new TypeError(`not a schema: ${repr(schema)}`);
  return schema;
}

function entry(links: [string, unknown][], properties: [string, unknown][] = []): Entry {
  return new Entry(new Map(links), new Map(properties));
}

/** Properties, branches or parts, as entries linking their types. */
function typed(members: Iterable<{ name: string; type: unknown; description: string | null }>): Entry[] {
  return [...members].map((m) => entry([["type", linked(m.type)]], [["name", m.name], ["description", m.description]]));
}

/** A schema's state: its properties in its meta-schema's terms, and its lists as entries. */
function read(schema: Schema): State {
  const values = new Map<string, unknown>([["name", schema.name], ["description", schema.description]]);
  const entries = new Map<string, Entry[]>();
  const state = () => new State(new Map([...values].filter(([, v]) => v !== null && v !== undefined)), entries);
  if (schema instanceof Schemas.OfParameter.Data) {
    entries.set("typing", schema.type === null ? [] : [entry([["type", linked(schema.type)]])]);
    return state();
  }
  entries.set("parameters", [...schema.parameters.values()].map((p) => entry([["parameter", p]])));
  if (!(schema instanceof Schemas.OfRelation.Data)) {
    entries.set("specializes", schema.specializes.map((e) => entry([["general", linked(e.general)]], [["description", e.description]])));
  }
  if (schema instanceof Schemas.OfNative.Data) {
    if (!(schema.token instanceof Schemas.OfNative.Token)) throw new TypeError(`unsupported native type ${repr(schema.token)}`);
    const widths: [string, unknown][] = [["bits", schema.bits], ["bytes", schema.bytes]];
    const terms = widths.filter(([, width]) => Schemas.Form.is_term(width));
    values.set("format", schema.token.format).set("token", schema.token.name)
      .set("terms", terms.length === 0 ? null : new Map(terms.map(([slot, width]) => [slot, form_plain(width)])));
    for (const [slot, width] of widths) values.set(slot, Schemas.Form.is_term(width) ? null : width);
  } else if (schema instanceof Schemas.OfObject.Data) {
    values.set("singleton", schema.singleton).set("ref", schema.ref || null);
    entries.set("properties", typed(schema.properties.values()));
    entries.set("adjacencies", [...schema.adjacencies].map(([name, a]) => entry([["relation", linked(a.relation)]],
      [["name", name], ["me", a.me], ["description", a.description]])));
  } else if (schema instanceof Schemas.OfRelation.Data) {
    entries.set("links", schema.links.map((link) => entry([], [["name", link]])));
    entries.set("properties", typed(schema.properties.values()));
    entries.set("uniques", schema.uniques.map((unique) => entry([], [["clause", present([["names",
      sortedStrings(unique).map((name) => new Map([["name", name]]))]])]])));
  } else if (schema instanceof Schemas.OfUnion.Data) {
    values.set("flat", schema.flat || null);
    entries.set("branches", typed(schema.branches));
  } else if (schema instanceof Schemas.OfIntersection.Data) {
    values.set("flat", schema.flat || null);
    entries.set("parts", typed(schema.parts));
  } else if (schema instanceof Schemas.OfApply.Data) {
    entries.set("of", schema.of === null ? [] : [entry([["of", linked(schema.of)]])]);
    entries.set("arguments", [...schema.arguments].map(([name, value]) => entry([], Schemas.Form.is_term(value)
      ? [["name", name], ["term", form_plain(value)]] : [["name", name], ["value", native_plain(value, `argument ${repr(name)}`)]])));
  }
  return state();
}

function members<M>(entries: readonly Entry[], what: string,
  make: (fields: { name: string; type: Schemas.Type; description: string | null }) => M): M[] {
  once(entries.map((e) => e.properties), what);
  return entries.map((e) => make({ name: e.properties.get("name") as string, type: e.links.get("type") as Schemas.Type,
    description: (e.properties.get("description") as string | undefined) ?? null }));
}

/** A type's `Specializes` entries from what is read: one it holds already is kept, so that rewriting a type leaves each
 * entry once at the general end, and one no longer read leaves the general end too. */
function specializations(schema: Schemas.Type, entries: readonly Entry[]): Schemas.Specializes.Data[] {
  const held = [...schema.specializes];
  const kept = entries.map((e) => {
    const general = e.links.get("general") as Schemas.Type;
    const description = (e.properties.get("description") as string | undefined) ?? null;
    const same = held.find((x) => x.general === general && x.description === description);
    if (same !== undefined) held.splice(held.indexOf(same), 1);
    return same ?? new Schemas.Specializes.Data({ specific: schema, general, description });
  });
  for (const gone of held) {
    const general = gone.general as Schemas.Type;
    general.specialized_by = general.specialized_by.filter((x) => x !== gone);
  }
  return kept;
}

/** Writes `state` into `schema`, a schema of its kind, and returns it. What specializes it is kept: the specific types
 * hold it. */
function assign(schema: Schema, state: State): Schema {
  const values = state.values;
  const list = (name: string) => state.entries.get(name) ?? [];
  const text = (name: string) => (values.get(name) as string | undefined) ?? null;
  schema.name = text("name") as string;
  schema.description = text("description");
  if (schema instanceof Schemas.OfParameter.Data) {
    schema.type = (list("typing")[0]?.links.get("type") as Schemas.Type | undefined) ?? null;
    return schema;
  }
  const parameters = list("parameters").map((e) => e.links.get("parameter") as Schemas.OfParameter.Data);
  once(parameters.map((p) => new Map([["name", p.name]])), "parameter");
  schema.parameters = new Map(parameters.map((p) => [p.name, p]));
  if (schema instanceof Schemas.OfRelation.Data) {
    once(list("links").map((e) => e.properties), "link");
    schema.links = list("links").map((e) => e.properties.get("name") as string);
    schema.properties = new Map(members(list("properties"), "property", (f) => new Schemas.OfProperty.Data(f)).map((p) => [p.name, p]));
    schema.uniques = list("uniques").map((e) => new Set((((e.properties.get("clause") as PlainMap).get("names") as PlainMap[] | undefined)
      ?? []).map((name) => name.get("name") as string)));
    return schema;
  }
  schema.specializes = specializations(schema, list("specializes"));
  if (schema instanceof Schemas.OfNative.Data) {
    schema.token = new Schemas.OfNative.Token(values.get("format") as string, values.get("token") as string);
    const terms = (values.get("terms") as PlainMap | undefined) ?? new Map();
    schema.bits = terms.has("bits") ? form_of(terms.get("bits") as PlainMap) : values.get("bits") ?? null;
    schema.bytes = terms.has("bytes") ? form_of(terms.get("bytes") as PlainMap) : values.get("bytes") ?? null;
  } else if (schema instanceof Schemas.OfObject.Data) {
    schema.singleton = text("singleton");
    schema.ref = (values.get("ref") as boolean | undefined) ?? false;
    schema.properties = new Map(members(list("properties"), "property", (f) => new Schemas.OfProperty.Data(f)).map((p) => [p.name, p]));
    once(list("adjacencies").map((e) => e.properties), "adjacency");
    schema.adjacencies = new Map(list("adjacencies").map((e) => [e.properties.get("name") as string, new Schemas.OfAdjacency.Data({
      name: e.properties.get("name") as string, relation: e.links.get("relation") as Schemas.OfRelation.Data,
      me: e.properties.get("me") as string, description: (e.properties.get("description") as string | undefined) ?? null })]));
  } else if (schema instanceof Schemas.OfUnion.Data) {
    schema.flat = (values.get("flat") as boolean | undefined) ?? false;
    schema.branches = members(list("branches"), "branch", (f) => new Schemas.OfUnion.Branch(f));
  } else if (schema instanceof Schemas.OfIntersection.Data) {
    schema.flat = (values.get("flat") as boolean | undefined) ?? false;
    schema.parts = members(list("parts"), "part", (f) => new Schemas.OfIntersection.Part(f));
  } else if (schema instanceof Schemas.OfApply.Data) {
    schema.of = (list("of")[0]?.links.get("of") as Schemas.Type | undefined) ?? null;
    once(list("arguments").map((e) => e.properties), "argument");
    schema.arguments = new Map(list("arguments").map((e) => [e.properties.get("name") as string, e.properties.has("term")
      ? form_of(e.properties.get("term") as PlainMap) : native_of(e.properties.get("value") as PlainMap)]));
  }
  return Schemas._join(schema);
}

const BLANK: readonly [Schemas.OfObject.Data, () => Schema][] = [
  [Schemas.OfNative.Schema, () => new Schemas.OfNative.Data()], [Schemas.OfObject.Schema, () => new Schemas.OfObject.Data()],
  [Schemas.OfName.Schema, () => new Schemas.OfName.Data()], [Schemas.OfUnion.Schema, () => new Schemas.OfUnion.Data()],
  [Schemas.OfIntersection.Schema, () => new Schemas.OfIntersection.Data()], [Schemas.OfApply.Schema, () => new Schemas.OfApply.Data()],
  [Schemas.OfRelation.Schema, () => new Schemas.OfRelation.Data()], [Schemas.OfParameter.Schema, () => new Schemas.OfParameter.Data()]];

/** A module's state: its definitions, in name order, as they are written. */
function moduleState(module: Schemas.OfModule.Data): State {
  return new State(new Map([["name", module.name], ["description", module.description]].filter(([, v]) => v !== null) as [string, unknown][]),
    new Map([["defines", [...module.definitions].sort((a, b) => compareStrings(a.name, b.name))
      .map((d) => entry([["schema", linked(d.schema)]], [["name", d.name]]))]]));
}

/** A module from what is read, refusing a name defined twice or a schema defined under a name not its own. */
function moduleOf(state: State, module: Schemas.OfModule.Data = new Schemas.OfModule.Data()): Schemas.OfModule.Data {
  module.name = (state.values.get("name") as string | undefined) ?? null;
  module.description = (state.values.get("description") as string | undefined) ?? null;
  module.definitions = (state.entries.get("defines") ?? []).map((e) => new Schemas.OfModule.Definition({ module,
    name: e.properties.get("name") as string, schema: e.links.get("schema") as Schemas.Type }));
  const problems = module.validate();
  if (problems.length > 0) throw new ValueError(`the module ${problems[0]}`);
  return module;
}

function byName(a: Schema, b: Schema): number {
  return (a.name as string) < (b.name as string) ? -1 : (a.name as string) > (b.name as string) ? 1 : 0;
}

const BINDINGS = new Map<string, Bindings.Binding>([
  ...BLANK.map(([meta, blank]) => [meta.name as string, new Bindings.Binding(meta, read, (state) => assign(blank(), state), assign,
    { implied: Schemas._IMPLIED.get(meta.name as string) as readonly string[] })] as const),
  [Schemas.OfModule.Schema.name as string, new Bindings.Binding(Schemas.OfModule.Schema, moduleState, (state) => moduleOf(state),
    (module: Schemas.OfModule.Data, state) => moduleOf(state, module))]]);

/** Writes a schema into `visitor`, as a reference object of its kind's meta-schema. */
function accept(schema: unknown, visitor: unknown): void {
  Bindings.accept(BINDINGS.get((schema as Visitable).schema_name()) as Bindings.Binding, schema, visitor as OfObject);
}

Schemas._REFLECTION.accept = accept;

// --- The store of schemas ---

/** @internal The types and relations a schema refers to directly. */
export function _referred(schema: Schema): unknown[] {
  const types: unknown[] = [...(schema as Schemas.Type).parameters.values()].map((p) => p.type).filter((t) => t !== null);
  if (!(schema instanceof Schemas.OfRelation.Data)) types.push(...(schema as Schemas.Type).specializes.map((entry) => entry.general));
  if (schema instanceof Schemas.OfObject.Data || schema instanceof Schemas.OfRelation.Data) {
    types.push(...[...schema.properties.values()].map((p) => p.type));
  }
  if (schema instanceof Schemas.OfObject.Data) types.push(...[...schema.adjacencies.values()].map((a) => a.relation));
  else if (schema instanceof Schemas.OfUnion.Data) types.push(...schema.branches.map((b) => b.type));
  else if (schema instanceof Schemas.OfIntersection.Data) types.push(...schema.parts.map((p) => p.type));
  else if (schema instanceof Schemas.OfApply.Data) types.push(schema.of);
  return types;
}

/** The named schemas reachable from `roots`, through the types and relations they refer to, in name order. */
function named(roots: readonly Schema[]): Schema[] {
  const seen = new Set<unknown>();
  const found: Schema[] = [];
  const pending: unknown[] = [...roots];
  while (pending.length > 0) {
    const schema = pending.shift() as Schema;
    if (seen.has(schema)) continue;
    seen.add(schema);
    if (schema.name !== null) found.push(schema);
    pending.push(..._referred(schema));
  }
  return found.sort(byName);
}

/** A store whose objects are schemas: the meta-schemas and meta-relations, schema data built by their bindings, the
 * schemas `store` registers as extents, and references a snapshot does not hold resolved by name in `store`. */
export class OfStore extends Bindings.OfStore {
  readonly store!: Stores.Store;

  constructor(store: Stores.Store) {
    super([...BINDINGS.values()].map((binding) => [binding.schema, (instance?: unknown) => new Bindings.Builder(binding, instance)] as const),
      Schemas.META_RELATIONS);
    Object.defineProperty(this, "store", { value: store });
  }

  /** The schemas, read from the store's registry when asked, so that a schema registered later is among them. */
  get schemas(): readonly Schema[] {
    return named([...this.store.names()].map((name) => this.store.registered(name) as Schema));
  }

  override extent(name: string): readonly Visitable[] {
    this.schema(name);
    return this.schemas.filter((schema) => (schema as unknown as Visitable).schema_name() === name) as unknown as Visitable[];
  }

  override member(instance: unknown, name: string): unknown {
    return Validators.properties_of(instance as Visitable).get(name) ?? null;
  }

  /** The schema `store` registers under the name `symbol`, which a snapshot refers to without holding it; null when it
   * registers none. */
  outside(symbol: string): Visitable | null {
    return [...this.store.names()].includes(symbol) ? this.store.registered(symbol) as unknown as Visitable : null;
  }

  /** Whether a snapshot of `root` holds `value`: a module holds its schemas and the unnamed schemas and parameters they
   * refer to, and a schema itself and those; another named schema is referred to by name. */
  within(root: unknown, value: unknown): boolean {
    const held: unknown[] = root instanceof Schemas.OfModule.Data ? root.definitions.map((d) => d.schema) : [root];
    return (value as { symbol(): string | null }).symbol() === null || held.includes(value);
  }
}

/** A store whose objects are schemas, resolving names among those `store` registers. */
export function of(store: Stores.Store): OfStore {
  return new OfStore(store);
}

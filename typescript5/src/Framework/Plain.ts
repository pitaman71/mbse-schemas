/**
 * Plain: conversion between values and plain data (maps, lists, strings, numbers, booleans, null).
 *
 * `ToPlain(store)(schema, value)` and `FromPlain(store)(schema, plain)` dispatch on the schema's kind;
 * `ToPlain(store).OfObject(...)` etc. are the per-kind forms. The store (see `Stores`) names the schemas of the objects
 * written, and builds the objects read. JSON and YAML are thin text encodings of plain data.
 *
 * Plain data keeps Python's distinctions: an int is a `bigint` and a float is a `number`, and a mapping is a
 * `Map<string, PlainData>` (which keeps insertion order for every key, unlike object literals).
 *
 * An object snapshot has the shape `{"root": symbol, "objects": {symbol: object}}`. Each object maps property names
 * to plain values and adjacency names to lists of entries. An entry maps the other links to references and the entry
 * properties to plain values; the object's own link is implied. A reference is `{"$ref": symbol, "$schema": name}`:
 * object content carries no schema, so references carry the schema name, and the root schema is passed in.
 *
 * `ToPlain(store).OfObject` includes only the root object, so its references are unresolved and `FromPlain` rejects
 * them. `ToPlain(store).Reachable` also includes every object reachable through adjacencies (see `Reachable`).
 *
 * The serializers are visitors: a value writes itself into them through `Visitable.accept`.
 *
 * A value object (a property whose schema is an `OfObject`) is written nested, as a mapping of its properties.
 * Union and intersection values are written the same way, with the union's branches or the intersection's parts as
 * the properties: a union value `{"phone": {"number": "+44"}}` holds exactly one branch, and an intersection value
 * `{"stamp": {...}, "audit": {...}}` each of its parts. A positional list is written as an array of its items; a keyed
 * list as a mapping from its keys' text when its key is a native, otherwise as an array of `{"key": ..., "value": ...}`.
 *
 * Properties that no schema declares are kept, by default: read as their plain data and written back after the
 * declared ones, in the order read (see `Visitors.OfObject.undeclared`). Reading with `{ closed: true }` refuses them,
 * throwing `DecodeError`. A key that starts with `$` is never an undeclared property, and an undeclared property cannot
 * hold a reference. JSON and YAML read a number that is not an integer as a `Plain.Number` (`PlainNumber`), which keeps
 * its text.
 */

import { AttributeError, DecodeError, item, KeyError, LookupError, NotImplementedError, path, ValueError } from "./Errors.js";
import * as Proxies from "./Proxies.js";
import * as Reachable from "./Reachable.js";
import { compareStrings, repr, sortedStrings, typeName } from "./Repr.js";
import * as Schemas from "./Schemas.js";
import type * as Stores from "./Stores.js";
import { _copyPlain, PlainNumber, wireKey } from "./Visitors.js";
import type { Callback, Native, OfAdjacency, OfAny, OfEntry, OfIndexed, OfIntersection, OfItem, OfLink, OfNative, OfObject,
  OfProperty, OfUnion, Visitable } from "./Visitors.js";

export { PlainNumber as Number };

export type PlainData = null | boolean | bigint | number | PlainNumber | string | PlainData[] | PlainMap;

/** How a reading call reads: `closed` refuses properties no schema declares, which are kept otherwise. */
export interface ReadOptions {
  closed?: boolean;
}
export type PlainMap = Map<string, PlainData>;

export const REF = "$ref";
export const SCHEMA = "$schema";
export const ID = "$id";

/** The Python class name of a schema's data (`_ObjectData`, ...), so messages match the Python implementation. */
export function schemaTypeName(schema: unknown): string {
  const kinds = [Schemas.OfNative.Data, Schemas.OfObject.Data, Schemas.OfRelation.Data, Schemas.OfAdjacency.Data,
    Schemas.OfUnion.Data, Schemas.OfIntersection.Data, Schemas.OfIndexed.Data] as const;
  for (const kind of kinds) if (schema instanceof kind) return "_" + kind.name;
  return typeName(schema);
}

// --- Writers: Visitors that write plain data ---

/** `Visitors.OfNative` writing one key of a plain map. */
export class _NativeWriter implements OfNative {
  constructor(private readonly out: PlainMap, private readonly slotName: string, private readonly schema: Schemas.OfNative.Data) {}

  has(): boolean {
    return this.out.has(this.slotName);
  }

  get(): Native {
    return this.schema.from_plain(this.out.get(this.slotName));
  }

  set(value: Native): _NativeWriter {
    this.out.set(this.slotName, this.schema.to_plain(value));
    return this;
  }

  clear(): _NativeWriter {
    this.out.delete(this.slotName);
    return this;
  }
}

type Ref = (target: Visitable) => PlainMap;
type Symbol = (value: Visitable) => string | null;

function unlinked(_value: Visitable): string | null {
  return null;
}

/** `Visitors.OfAny` writing one key of a plain map: a native, or a value object (an object's, a union value or an
 * intersection value), nested. `ref` writes references to linked objects, and `symbol` gives a value object's symbol
 * when something links to it. */
export class _AnyWriter implements OfAny {
  private readonly schema: Schemas.OfAny.Data;

  constructor(private readonly out: PlainMap, private readonly slotName: string, schema: Schemas.OfAny.Data,
    private readonly ref: Ref, private readonly symbol: Symbol) {
    this.schema = Schemas.structure(schema) as Schemas.OfAny.Data;
  }

  as_native(callback: Callback<OfNative>): _AnyWriter {
    if (!(this.schema instanceof Schemas.OfNative.Data)) throw new TypeError(`property ${repr(this.slotName)} is not native`);
    callback(new _NativeWriter(this.out, this.slotName, this.schema));
    return this;
  }

  as_object(callback: Callback<OfObject>): _AnyWriter {
    return this.record(Schemas.OfObject.Data, "an object", callback);
  }

  as_union(callback: Callback<OfUnion>): _AnyWriter {
    return this.record(Schemas.OfUnion.Data, "a union", callback as unknown as Callback<OfObject>);
  }

  as_intersection(callback: Callback<OfIntersection>): _AnyWriter {
    return this.record(Schemas.OfIntersection.Data, "an intersection", callback as unknown as Callback<OfObject>);
  }

  as_indexed(callback: Callback<OfIndexed>): _AnyWriter {
    if (!(this.schema instanceof Schemas.OfIndexed.Data)) throw new TypeError(`property ${repr(this.slotName)} is not a list`);
    const textKeyed = isTextKeyed(this.schema);
    let items = this.out.get(this.slotName);
    if (!(textKeyed ? items instanceof Map : Array.isArray(items))) this.out.set(this.slotName, (items = textKeyed ? new Map() : []));
    callback(this.schema.positional ? new _ListWriter(items as PlainData[], this.slotName, this.schema, this.ref, this.symbol)
      : new _KeyedWriter(items as PlainMap | PlainData[], this.slotName, this.schema, this.ref, this.symbol));
    return this;
  }

  /** Writes a value object, a union value or an intersection value, nested as a mapping. */
  private record(kind: abstract new (...args: never[]) => RecordSchema, what: string, callback: Callback<OfObject>): _AnyWriter {
    if (!(this.schema instanceof kind)) throw new TypeError(`property ${repr(this.slotName)} is not ${what}`);
    let nested = this.out.get(this.slotName);
    if (!(nested instanceof Map)) this.out.set(this.slotName, (nested = new Map()));
    callback(this.schema instanceof Schemas.OfObject.Data ? new _ObjectWriter(nested, this.schema, this.ref, this.symbol)
      : new _RecordWriter(nested, this.schema, this.ref, this.symbol) as unknown as OfObject);
    if (this.schema instanceof Schemas.OfUnion.Data && nested.size === 0) {
      this.out.delete(this.slotName); // a union value without a branch is no value
    }
    return this;
  }
}

/** The schema of a record: a value object's, or a union's or intersection's, whose properties are its branches or
 * parts. */
type RecordSchema = Schemas.OfObject.Data | Schemas.OfUnion.Data | Schemas.OfIntersection.Data;

/** `Visitors.OfIndexed` writing a plain list, the value of the property `name`; an item written with no value is left
 * out. */
export class _ListWriter implements OfIndexed {
  constructor(private readonly out: PlainData[], readonly slotName: string,
    private readonly schema: Schemas.OfIndexed.Data, readonly ref: Ref, private readonly symbol: Symbol) {}

  items(callback: Callback<OfAny>): _ListWriter {
    for (let index = 0, count = this.out.length; index < count; index++) this.item(index, callback);
    return this;
  }

  item(index: number, callback: Callback<OfAny>): _ListWriter {
    const held: PlainMap = new Map([[this.slotName, item(this.out, index)]]);
    callback(new _AnyWriter(held, this.slotName, this.schema.item as Schemas.OfAny.Data, this.ref, this.symbol));
    this.out.splice(index, 1, ...held.values());
    return this;
  }

  append(callback: Callback<OfAny>): _ListWriter {
    const held: PlainMap = new Map();
    callback(new _AnyWriter(held, this.slotName, this.schema.item as Schemas.OfAny.Data, this.ref, this.symbol));
    this.out.push(...held.values());
    return this;
  }

  remove(index: number): _ListWriter {
    item(this.out, index);
    this.out.splice(index, 1);
    return this;
  }

  clear(): _ListWriter {
    this.out.length = 0;
    return this;
  }

  pairs(callback: Callback<OfItem>): _ListWriter {
    for (let index = 0, count = this.out.length; index < count; index++) {
      callback(new _ItemWriter(this, index, this.schema.minimum + BigInt(index), INT));
    }
    return this;
  }

  /** The position of the item at the key `key` writes; `appending` admits the next key. */
  private position(key: Callback<OfAny>, appending = false): number {
    const written = writtenKey(this, INT, key) as bigint; // an int: the key is written as a native int
    const position = Number(written - this.schema.minimum);
    if (!(position >= 0 && position < this.out.length + Number(appending))) throw new LookupError(`the list has no item ${written}`);
    return position;
  }

  at(key: Callback<OfAny>, callback: Callback<OfAny>): _ListWriter {
    return this.item(this.position(key), callback);
  }

  put(key: Callback<OfAny>, value: Callback<OfAny>): _ListWriter {
    const position = this.position(key, true);
    return position === this.out.length ? this.append(value) : this.item(position, value);
  }

  discard(key: Callback<OfAny>): _ListWriter {
    return this.remove(this.position(key));
  }
}

/** The keys of a positional list. */
const INT = new Schemas.OfNative.Data(BigInt);

/** Whether a list is written as a mapping from its keys' text: a keyed list whose key is a native whose text never
 * starts with `$` (a float, a bool, bytes), so that no key reads as one of the wire format's markers. */
function isTextKeyed(schema: Schemas.OfIndexed.Data): boolean {
  const key = Schemas.structure(schema.key);
  return !schema.positional && key instanceof Schemas.OfNative.Data &&
    (key.type === Number || key.type === Boolean || key.type === Uint8Array);
}

interface KeyWriter {
  readonly slotName: string;
  readonly ref: Ref;
  item(index: number, callback: Callback<OfAny>): unknown;
}

/** The plain form of the key that `key` writes, as a value of `schema`. */
function writtenKey(writer: KeyWriter, schema: unknown, key: Callback<OfAny>): PlainData {
  const held: PlainMap = new Map();
  key(new _AnyWriter(held, writer.slotName, schema as Schemas.OfAny.Data, writer.ref, unlinked));
  if (!held.has(writer.slotName)) throw new ValueError("a key needs a value");
  return held.get(writer.slotName) as PlainData;
}

/** `Visitors.OfItem` over one item of a plain list writer: its key, read from a copy, and its value. */
export class _ItemWriter implements OfItem {
  constructor(private readonly writer: KeyWriter, private readonly index: number, private readonly heldKey: PlainData,
    private readonly schema: unknown) {}

  key(callback: Callback<OfAny>): _ItemWriter {
    const name = this.writer.slotName;
    callback(new _AnyWriter(new Map([[name, this.heldKey]]), name, this.schema as Schemas.OfAny.Data, this.writer.ref, unlinked));
    return this;
  }

  value(callback: Callback<OfAny>): _ItemWriter {
    this.writer.item(this.index, callback);
    return this;
  }
}

/** `Visitors.OfIndexed` writing a keyed list: a mapping from each key's text to its value when the key is a native,
 * otherwise a list of `{"key": key, "value": value}` mappings. Keys are compared by their plain forms. */
export class _KeyedWriter implements OfIndexed {
  private readonly held: [PlainData, PlainData][];

  constructor(private readonly out: PlainMap | PlainData[], readonly slotName: string, private readonly schema: Schemas.OfIndexed.Data,
    readonly ref: Ref, private readonly symbol: Symbol) {
    const key = Schemas.structure(schema.key) as Schemas.OfNative.Data;
    this.held = out instanceof Map ? [...out].map(([text, value]) => [key.to_plain(key.from_key(text)), value])
      : (out as PlainMap[]).map((entry) => [entry.get("key") as PlainData, entry.get("value") as PlainData]);
  }

  private flush(): _KeyedWriter {
    if (this.out instanceof Map) {
      const key = Schemas.structure(this.schema.key) as Schemas.OfNative.Data;
      this.out.clear();
      for (const [k, v] of this.held) this.out.set(key.to_key(key.from_plain(k)), v);
    } else {
      this.out.splice(0, this.out.length, ...this.held.map(([k, v]) => new Map<string, PlainData>([["key", k], ["value", v]])));
    }
    return this;
  }

  private find(key: PlainData): number | null {
    const wanted = wireKey(key);
    const index = this.held.findIndex(([k]) => wireKey(k) === wanted);
    return index < 0 ? null : index;
  }

  private position(key: Callback<OfAny>): number {
    const index = this.find(writtenKey(this, this.schema.key, key));
    if (index === null) throw new LookupError("the list has no item with this key");
    return index;
  }

  items(callback: Callback<OfAny>): _KeyedWriter {
    for (let index = 0, count = this.held.length; index < count; index++) this.item(index, callback);
    return this;
  }

  item(index: number, callback: Callback<OfAny>): _KeyedWriter {
    const pair = item(this.held, index);
    const slot: PlainMap = new Map([[this.slotName, pair[1]]]);
    callback(new _AnyWriter(slot, this.slotName, this.schema.item as Schemas.OfAny.Data, this.ref, this.symbol));
    this.held.splice(index, 1, ...[...slot.values()].map((value) => [pair[0], value] as [PlainData, PlainData]));
    return this.flush();
  }

  append(_callback: Callback<OfAny>): _KeyedWriter {
    throw new TypeError("a keyed list takes put, not append");
  }

  remove(index: number): _KeyedWriter {
    item(this.held, index);
    this.held.splice(index, 1);
    return this.flush();
  }

  clear(): _KeyedWriter {
    this.held.length = 0;
    return this.flush();
  }

  pairs(callback: Callback<OfItem>): _KeyedWriter {
    for (let index = 0, count = this.held.length; index < count; index++) {
      callback(new _ItemWriter(this, index, (this.held[index] as [PlainData, PlainData])[0], this.schema.key));
    }
    return this;
  }

  at(key: Callback<OfAny>, callback: Callback<OfAny>): _KeyedWriter {
    return this.item(this.position(key), callback);
  }

  put(key: Callback<OfAny>, value: Callback<OfAny>): _KeyedWriter {
    const written = writtenKey(this, this.schema.key, key);
    const index = this.find(written);
    if (index !== null) return this.item(index, value);
    const slot: PlainMap = new Map();
    value(new _AnyWriter(slot, this.slotName, this.schema.item as Schemas.OfAny.Data, this.ref, this.symbol));
    this.held.push(...[...slot.values()].map((v) => [written, v] as [PlainData, PlainData]));
    return this.flush();
  }

  discard(key: Callback<OfAny>): _KeyedWriter {
    return this.remove(this.position(key));
  }
}

/** `Visitors.OfProperty` writing one key of a plain map. */
export class _PropertyWriter implements OfProperty {
  constructor(private readonly out: PlainMap, private readonly slotName: string, private readonly schema: Schemas.OfAny.Data,
    private readonly ref: Ref, private readonly symbol: Symbol) {}

  name(): string {
    return this.slotName;
  }

  has(): boolean {
    return this.out.has(this.slotName);
  }

  value(callback: Callback<OfAny>): _PropertyWriter {
    callback(new _AnyWriter(this.out, this.slotName, this.schema, this.ref, this.symbol));
    return this;
  }

  clear(): _PropertyWriter {
    this.out.delete(this.slotName);
    return this;
  }
}

/** The type of the property `name` (an `OfProperty`, or a union's or intersection's member). */
function propertySchema(properties: Map<string, { type: Schemas.OfAny.Data | null }>, name: string): Schemas.OfAny.Data {
  const found = properties.get(name);
  if (found === undefined) throw new KeyError(`unknown property ${repr(name)}`);
  return found.type as Schemas.OfAny.Data;
}

/** `Visitors.OfLink` writing a reference into a plain entry. */
export class _LinkWriter implements OfLink {
  constructor(private readonly entry: PlainMap, private readonly linkName: string, private readonly ref: Ref) {}

  name(): string {
    return this.linkName;
  }

  target(_callback: Callback<Visitable>): _LinkWriter {
    throw new NotImplementedError("a plain writer cannot read link targets back");
  }

  set(target: Visitable): _LinkWriter {
    this.entry.set(this.linkName, this.ref(target));
    return this;
  }
}

/** `Visitors.OfEntry` writing one plain entry. */
export class _EntryWriter implements OfEntry {
  private readonly symbol: Symbol;

  constructor(
    private readonly entry: PlainMap,
    private readonly relation: Schemas.OfRelation.Data,
    private readonly me: string,
    private readonly ref: Ref,
    symbol: Symbol = unlinked,
  ) {
    // A one-link relation's entries are written once, so their value objects can be linked by their symbols.
    this.symbol = relation.links.length === 1 ? symbol : unlinked;
  }

  links(callback: Callback<OfLink>): _EntryWriter {
    for (const name of this.relation.links) if (name !== this.me) callback(new _LinkWriter(this.entry, name, this.ref));
    return this;
  }

  link(name: string, callback: Callback<OfLink>): _EntryWriter {
    if (name === this.me || !this.relation.links.includes(name)) throw new KeyError(`${repr(name)} is not a link this entry can set`);
    callback(new _LinkWriter(this.entry, name, this.ref));
    return this;
  }

  properties(callback: Callback<OfProperty>): _EntryWriter {
    for (const [name, prop] of this.relation.properties) {
      const schema = prop.type as Schemas.OfAny.Data;
      if (this.entry.has(name)) callback(new _PropertyWriter(this.entry, name, schema, this.ref, this.symbol));
    }
    return this;
  }

  has(name: string): boolean {
    return this.entry.has(name);
  }

  property(name: string, callback: Callback<OfProperty>): _EntryWriter {
    callback(new _PropertyWriter(this.entry, name, propertySchema(this.relation.properties, name), this.ref, this.symbol));
    return this;
  }

  clear(name: string): _EntryWriter {
    this.entry.delete(name);
    return this;
  }

  undeclared(callback: (held: Map<string, unknown>) => unknown): _EntryWriter {
    const relation = this.relation;
    writeUndeclared(this.entry, (name) => relation.links.includes(name) || relation.properties.has(name), callback);
    return this;
  }
}

/** Writes the undeclared properties of `out` through `callback`, after its declared ones. */
function writeUndeclared(out: PlainMap, declared: (name: string) => boolean, callback: (held: Map<string, unknown>) => unknown): void {
  const held = new Map([...out].filter(([name]) => !declared(name)));
  callback(held);
  for (const name of [...out.keys()]) if (!declared(name)) out.delete(name);
  for (const [name, value] of held) out.set(name, _copyPlain(value as PlainData));
}

/** `Visitors.OfAdjacency` writing a list of plain entries. */
export class _AdjacencyWriter implements OfAdjacency {
  constructor(
    private readonly list: PlainMap[],
    private readonly adjacencyName: string,
    private readonly schema: Schemas.OfAdjacency.Data,
    private readonly ref: Ref,
    private readonly symbol: Symbol = unlinked,
  ) {}

  name(): string {
    return this.adjacencyName;
  }

  me(): string {
    return this.schema.me;
  }

  entries(callback: Callback<OfEntry>): _AdjacencyWriter {
    for (const entry of this.list) {
      callback(new _EntryWriter(entry, this.schema.relation as Schemas.OfRelation.Data, this.schema.me, this.ref, this.symbol));
    }
    return this;
  }

  add(callback: Callback<OfEntry>): _AdjacencyWriter {
    const entry: PlainMap = new Map();
    callback(new _EntryWriter(entry, this.schema.relation as Schemas.OfRelation.Data, this.schema.me, this.ref, this.symbol));
    this.list.push(entry);
    return this;
  }

  remove(_entry: OfEntry): _AdjacencyWriter {
    throw new NotImplementedError("a plain writer does not remove entries");
  }
}

/** `Visitors.OfUnion` and `Visitors.OfIntersection` writing a union or intersection value, whose properties are the
 * branches or parts; the base of `_ObjectWriter`. Writing a union's branch clears any other. */
export class _RecordWriter implements OfUnion, OfIntersection {
  constructor(protected readonly out: PlainMap, protected readonly schema: RecordSchema, protected readonly ref: Ref,
    protected readonly symbol: Symbol) {}

  properties(callback: Callback<OfProperty>): this {
    for (const [name, prop] of this.schema.properties) {
      const schema = prop.type as Schemas.OfAny.Data;
      if (this.out.has(name)) callback(new _PropertyWriter(this.out, name, schema, this.ref, this.symbol));
    }
    return this;
  }

  has(name: string): boolean {
    return this.out.has(name);
  }

  property(name: string, callback: Callback<OfProperty>): this {
    const schema = propertySchema(this.schema.properties, name);
    if (this.schema instanceof Schemas.OfUnion.Data) {
      for (const other of [...this.out.keys()]) if (other !== name && this.schema.properties.has(other)) this.out.delete(other);
    }
    callback(new _PropertyWriter(this.out, name, schema, this.ref, this.symbol));
    return this;
  }

  clear(name: string): this {
    this.out.delete(name);
    return this;
  }

  protected declared(name: string): boolean {
    return this.schema.properties.has(name) || name.startsWith("$");
  }

  undeclared(callback: (held: Map<string, unknown>) => unknown): this {
    writeUndeclared(this.out, (name) => this.declared(name), callback);
    return this;
  }
}

/** `Visitors.OfObject` writing one plain object, a reference object or a value object nested in its owner. A value
 * object that something links to is written with its symbol, `$id`. */
export class _ObjectWriter extends _RecordWriter implements OfObject {
  constructor(out: PlainMap, protected override readonly schema: Schemas.OfObject.Data, ref: Ref, symbol: Symbol = unlinked) {
    super(out, schema, ref, symbol);
  }

  identify(value: Visitable): _ObjectWriter {
    const symbol = this.symbol(value);
    if (symbol !== null) this.out.set(ID, symbol);
    return this;
  }

  adjacencies(callback: Callback<OfAdjacency>): _ObjectWriter {
    for (const name of this.schema.adjacencies.keys()) this.adjacency(name, callback);
    return this;
  }

  protected override declared(name: string): boolean {
    return super.declared(name) || this.schema.adjacencies.has(name);
  }

  adjacency(name: string, callback: Callback<OfAdjacency>): _ObjectWriter {
    const adjacency = this.schema.adjacencies.get(name);
    if (adjacency === undefined) throw new KeyError(`unknown adjacency ${repr(name)}`);
    let list = this.out.get(name) as PlainMap[] | undefined;
    if (list === undefined) this.out.set(name, (list = []));
    callback(new _AdjacencyWriter(list, name, adjacency, this.ref, this.symbol));
    return this;
  }
}

// --- Snapshots ---

/** Assigns symbols 1:1 to object identities, in first-reference order, and writes the included objects. */
class Snapshot {
  private readonly symbols = new Map<unknown, string>();

  constructor(private readonly store: Stores.Store) {}

  private symbol(value: Visitable): string {
    let symbol = this.symbols.get(value.identity());
    if (symbol === undefined) this.symbols.set(value.identity(), (symbol = `s${this.symbols.size}`));
    return symbol;
  }

  /** The reference objects some reference names the schema of. */
  private readonly typed = new Set<string>();

  /** A reference to a linked object; one to a value object has no schema, which its owner's gives. */
  private readonly ref = (target: Visitable): PlainMap => {
    if (target.owner() !== null) return new Map<string, PlainData>([[REF, this.symbol(target)]]);
    this.typed.add(this.symbol(target));
    return new Map<string, PlainData>([[REF, this.symbol(target)], [SCHEMA, target.schema_name()]]);
  };

  run(schema: Schemas.OfObject.Data, root: Visitable, include: Visitable[]): PlainMap {
    if (this.store.schema(root.schema_name()) !== schema) {
      throw new TypeError(`value is a ${repr(root.schema_name())}, not an instance of the given schema`);
    }
    if (!schema.ref) {
      throw new TypeError(`a snapshot's root must be a reference object; ${repr(root.schema_name())} is a value object schema`);
    }
    for (const value of include) this.symbol(value);
    const linked = Reachable.targets(include);
    const symbol = (value: Visitable): string | null => (linked.has(value.identity()) ? this.symbol(value) : null);
    const objects: PlainMap = new Map();
    for (const value of include) {
      const out: PlainMap = new Map();
      const schema = this.store.schema(value.schema_name());
      value.accept(new _ObjectWriter(out, schema, this.ref, symbol));
      sortEntries(schema, out);
      objects.set(this.symbol(value), out);
    }
    for (const value of include) { // an object whose schema nothing else gives carries it: one linked only by value objects
      const key = this.symbol(value);
      if (value !== root && !this.typed.has(key)) {
        objects.set(key, new Map<string, PlainData>([[SCHEMA, value.schema_name()], ...(objects.get(key) as PlainMap)]));
      }
    }
    return new Map<string, PlainData>([["root", this.symbol(root)], ["objects", objects]]);
  }
}

const ORDERED = new Set(["boolean", "bigint", "number", "string"]);

/** The order of two values of one ordered type: booleans false first, numbers by value, strings by code point. */
function compareOrdered(a: unknown, b: unknown): number {
  if (typeof a === "string") return compareStrings(a, b as string);
  return (a as number) < (b as number) ? -1 : (a as number) > (b as number) ? 1 : 0;
}

/** Sorts the entries of each adjacency written in `plain`, a value of `type`, nested value objects' too (those its
 * entries hold among them), by the key their relation declares from the adjacency's end (`Schemas.OfRelation.Data.key`): where every entry has each of its
 * values, and each holds values of one ordered type (booleans false first, numbers by value, strings by code point).
 * Otherwise, as where a key holds a link, entries keep the order they were written in. */
function sortEntries(type: unknown, plain: PlainData | undefined): void {
  const schema = Schemas.structure(type);
  if (schema instanceof Schemas.OfIndexed.Data) {
    if (plain instanceof Map) { // keyed by text
      for (const item of plain.values()) sortEntries(schema.item, item);
    } else if (schema.positional) {
      for (const item of plain as PlainData[]) sortEntries(schema.item, item);
    } else {
      for (const pair of plain as PlainMap[]) { // {key, value}, as written
        sortEntries(schema.key, pair.get("key"));
        sortEntries(schema.item, pair.get("value"));
      }
    }
    return;
  }
  if (!(schema instanceof Schemas.OfObject.Data || schema instanceof Schemas.OfUnion.Data || schema instanceof Schemas.OfIntersection.Data)) {
    return;
  }
  const record = plain as PlainMap;
  for (const [name, prop] of schema.properties) if (record.has(name)) sortEntries(prop.type, record.get(name));
  if (!(schema instanceof Schemas.OfObject.Data)) return;
  for (const [name, adjacency] of schema.adjacencies) {
    const relation = adjacency.relation as Schemas.OfRelation.Data;
    const [entries, names] = [record.get(name), relation.key(adjacency.me)];
    if (!Array.isArray(entries)) continue;
    for (const entry of entries as PlainMap[]) { // an entry's value objects, held by its properties
      for (const [held, prop] of relation.properties) if (entry.has(held)) sortEntries(prop.type, entry.get(held));
    }
    if (names === null) continue;
    const keys = (entries as PlainMap[]).map((entry) => names.map((n) => entry.get(n)));
    const ordered = names.every((_, i) => {
      const kinds = new Set(keys.map((key) => typeof key[i]));
      return kinds.size === 1 && ORDERED.has([...kinds][0] as string);
    });
    if (ordered) {
      (entries as PlainMap[]).sort((a, b) => {
        for (const n of names) {
          const order = compareOrdered(a.get(n), b.get(n));
          if (order !== 0) return order;
        }
        return 0;
      });
    }
  }
}

/** A reference: `{'$ref': symbol, '$schema': name}` to a reference object, or `{'$ref': symbol}` to a value object. */
function isRef(value: unknown): value is PlainMap {
  return value instanceof Map && value.has(REF) && (value.size === 1 || (value.size === 2 && value.has(SCHEMA))) &&
    [...value.values()].every((v) => typeof v === "string");
}

/** A decoded link: the symbol of the target object. */
class Link {
  constructor(readonly symbol: string) {}
}

/** A decoded value object (an object's, a union value or an intersection value); `accept` writes its properties into a
 * builder, and those no schema declares. Its entries are added once every object is built. */
class DecodedRecord {
  /** `rows`: entries decoded where no snapshot holds the value. */
  constructor(readonly schema: RecordSchema, readonly values: Map<string, unknown>,
    readonly undeclared: Map<string, PlainData> = new Map(), readonly rows: Rows = new Map()) {}

  accept(visitor: OfObject): void {
    for (const [name, value] of this.values) set(visitor, name, value);
    for (const [name, rows] of this.rows) {
      for (const row of rows) visitor.adjacency(name, (a) => a.add((x) => fill(x, row, unresolved)));
    }
    if (this.undeclared.size > 0) visitor.undeclared((held) => { for (const [k, v] of this.undeclared) held.set(k, v); });
  }
}

function unresolved(symbol: string): never {
  throw new DecodeError(`unresolved reference ${repr(symbol)}: no snapshot holds the value`);
}

type Where = (string | number)[];
/** Per adjacency, its decoded entries: each maps links to `Link`s and properties to decoded values, and `UNDECLARED` to
 * the properties its relation does not declare. */
type Rows = Map<string, Map<string, unknown>[]>;

/** The key under which a decoded entry holds the properties its relation does not declare. */
const UNDECLARED = "$undeclared";
/** A step to a value object: a property name, an index in a list, or an entry of a one-link relation's adjacency (its
 * name, its position and the property holding the value). */
type Step = string | number | readonly [string, number, string];
/** The way from a reference object to a value object in it, each step with the kind of the value found there. */
type Steps = readonly (readonly [Step, ValueKind])[];
type ValueKind = typeof Schemas.OfObject.Data | typeof Schemas.OfUnion.Data | typeof Schemas.OfIntersection.Data |
  typeof Schemas.OfIndexed.Data;

/** Where decoding found a value object: its reference object's symbol, and the steps from it. */
class Found {
  constructor(readonly owner: string, readonly steps: Steps) {}
}

/** What decoding a reference object's values collects: the symbols of the value objects in it, and their entries. */
class Context {
  constructor(readonly owner: string, readonly ids: Map<string, Found>, readonly entries: [Found, Rows, Schemas.OfObject.Data][]) {}
}

/** The kind of a type's values: its structure's (see `Schemas.structure`). */
function kindOf(schema: Schemas.OfAny.Data): ValueKind {
  return (Schemas.structure(schema) as Schemas.OfAny.Data).constructor as ValueKind;
}

/** The value `plain` holds under `schema`, located at the path `where`: a native, a `DecodedRecord`, or an array of the
 * items' values. `closed` refuses properties no schema declares, which are kept otherwise. */
function decode(type: Schemas.OfAny.Data, plain: unknown, where: Where, context: Context | null = null,
  steps: Steps = [], closed = false): unknown {
  const schema = Schemas.structure(type) as Schemas.OfAny.Data;
  if (schema instanceof Schemas.OfNative.Data) {
    try {
      return schema.from_plain(plain);
    } catch (error) {
      throw (error as DecodeError).at(path(...where)); // from_plain throws only DecodeError
    }
  }
  if (schema instanceof Schemas.OfIndexed.Data && !schema.positional) return decodeKeyed(schema, plain, where, context, steps, closed);
  if (schema instanceof Schemas.OfIndexed.Data) {
    if (!Array.isArray(plain)) throw new DecodeError(`a list must be an array, got ${typeName(plain)}`, { path: path(...where) });
    const itemSchema = schema.item as Schemas.OfAny.Data;
    return plain.map((value, i) => decode(itemSchema, value, [...where, i], context, [...steps, [i, kindOf(itemSchema)]], closed));
  }
  const [what, owner, member] = recordNames(schema as RecordSchema);
  if (!(plain instanceof Map)) throw new DecodeError(`${what} must be a mapping, got ${typeName(plain)}`, { path: path(...where) });
  const record = schema as RecordSchema;
  const adjacencies = record instanceof Schemas.OfObject.Data ? record.adjacencies : new Map<string, Schemas.OfAdjacency.Data>();
  const values = new Map<string, unknown>();
  const undeclared = new Map<string, PlainData>();
  const rows: Rows = new Map();
  const held: Rows = new Map(); // entries where no snapshot holds the value, so none of their links resolves
  for (const [key, item] of plain as PlainMap) {
    const type = record.properties.get(key)?.type as Schemas.OfAny.Data | undefined;
    const adjacency = adjacencies.get(key);
    if (key === ID && record instanceof Schemas.OfObject.Data && context !== null) {
      identify(item, context, steps, [...where, key]);
    } else if (adjacency !== undefined && context !== null) {
      rows.set(key, decodeRows(adjacency, item, where, key, closed, context, steps));
    } else if (adjacency !== undefined) {
      held.set(key, decodeRows(adjacency, item, where, key, closed));
    } else if (type !== undefined) {
      values.set(key, decode(type, item, [...where, key], context, [...steps, [key, kindOf(type)]], closed));
    } else {
      undeclared.set(key, undeclaredValue(key, item, closed, `${owner} has no ${member} ${repr(key)}`, where));
    }
  }
  if (record instanceof Schemas.OfUnion.Data && (values.size > 1 || (values.size === 0 && undeclared.size === 0))) {
    throw new DecodeError(`a union value holds exactly one branch, got ${values.size}`, { path: path(...where) });
  }
  if (rows.size > 0) (context as Context).entries.push([new Found((context as Context).owner, steps), rows, record as Schemas.OfObject.Data]);
  return new DecodedRecord(record, values, undeclared, held);
}

/** The plain value of a property no schema declares, kept unless `closed`. A key starting with `$` is refused as the
 * wire format's own, and so is a reference held in the value. */
function undeclaredValue(key: string, item: PlainData, closed: boolean, refused: string, where: Where): PlainData {
  if (closed || key.startsWith("$")) throw new DecodeError(refused, { path: path(...where, key) });
  references(item, [...where, key], (_ref, at) => {
    throw new DecodeError("an undeclared property cannot hold a reference", { path: path(...at) });
  });
  return item;
}

/** A decoded keyed list: its keys and values, in order. */
class DecodedKeyed {
  constructor(readonly pairs: [unknown, unknown][]) {}
}

/** A keyed list: a mapping from its keys' text when its key is a native, else an array of `{key, value}` items, whose
 * keys are decoded without a context (a key holds no symbols) and appear once. */
function decodeKeyed(schema: Schemas.OfIndexed.Data, plain: unknown, where: Where, context: Context | null,
  steps: Steps, closed: boolean): DecodedKeyed {
  const itemSchema = schema.item as Schemas.OfAny.Data;
  if (isTextKeyed(schema)) {
    if (!(plain instanceof Map)) throw new DecodeError(`a keyed list must be a mapping, got ${typeName(plain)}`, { path: path(...where) });
    return new DecodedKeyed([...(plain as PlainMap)].map(([text, value], i) => {
      let key: unknown;
      try {
        key = (Schemas.structure(schema.key) as Schemas.OfNative.Data).from_key(text);
      } catch (error) {
        throw (error as DecodeError).at(path(...where, text)); // from_key throws only DecodeError
      }
      return [key, decode(itemSchema, value, [...where, text], context, [...steps, [i, kindOf(itemSchema)]], closed)];
    }));
  }
  if (!Array.isArray(plain)) throw new DecodeError(`a keyed list must be an array, got ${typeName(plain)}`, { path: path(...where) });
  const seen = new Map<string, number>();
  return new DecodedKeyed(plain.map((entry, i) => {
    if (!(entry instanceof Map && entry.size === 2 && entry.has("key") && entry.has("value"))) {
      throw new DecodeError("an item of a keyed list is {'key': key, 'value': value}", { path: path(...where, i) });
    }
    const key = decode(schema.key as Schemas.OfAny.Data, entry.get("key"), [...where, i, "key"], null, [], closed);
    const equality = decodedKey(key);
    if (seen.has(equality)) throw new DecodeError(`the same key as item ${seen.get(equality)}`, { path: path(...where, i, "key") });
    seen.set(equality, i);
    return [key, decode(itemSchema, entry.get("value"), [...where, i, "value"], context, [...steps, [i, kindOf(itemSchema)]],
      closed)];
  }));
}

/** Equality key of a decoded value, per EQUALITY.md. */
function decodedKey(value: unknown): string {
  if (value instanceof DecodedKeyed) {
    return `map:${JSON.stringify(sortedStrings(value.pairs.map(([k, v]) => JSON.stringify([decodedKey(k), decodedKey(v)]))))}`;
  }
  if (value instanceof DecodedRecord) {
    const rows = sortedStrings(value.rows.keys()).map((name) => [name, (value.rows.get(name) as Map<string, unknown>[]).map(
      (row) => sortedStrings([...row.keys()].filter((key) => key !== UNDECLARED)).map((key) => [key, decodedKey(row.get(key))]))]);
    return `record:${JSON.stringify(sortedStrings(value.values.keys()).map((name) => [name, decodedKey(value.values.get(name))]))}`
      + `:${JSON.stringify(rows)}:${wireKey(value.undeclared)}`;
  }
  if (Array.isArray(value)) return `list:${JSON.stringify(value.map(decodedKey))}`;
  return wireKey(value);
}

function identify(symbol: unknown, context: Context, steps: Steps, where: Where): void {
  if (typeof symbol !== "string") {
    throw new DecodeError(`a symbol must be a string, got ${typeName(symbol)}`, { path: path(...where) });
  }
  if (context.ids.has(symbol)) throw new DecodeError(`${repr(symbol)} is the symbol of two objects`, { path: path(...where) });
  context.ids.set(symbol, new Found(context.owner, steps));
}

/** For messages, per record kind: a value of it, its schema, and what its properties are. */
function recordNames(schema: RecordSchema): [string, string, string] {
  if (schema instanceof Schemas.OfUnion.Data) return ["a union value", "the union", "branch"];
  if (schema instanceof Schemas.OfIntersection.Data) return ["an intersection value", "the intersection", "part"];
  return ["a value object", "the value object", "property"];
}

/** An entry property's value: a native or a value object, which has no symbol or adjacencies of its own. */
function decodeEntryProperty(schema: Schemas.OfAny.Data, plain: unknown, where: Where, closed: boolean): Native {
  return decode(schema, plain, where, null, [], closed) as Native;
}

/** The entries of one adjacency, at `where` + `key`. The value objects a one-link relation's entries hold, which are
 * written only with their one owner, may have symbols and entries of their own: `context` collects them, at `steps`
 * from the owner through the entry. */
function decodeRows(adjacency: Schemas.OfAdjacency.Data, value: unknown, where: Where, key: string,
  closed: boolean, context: Context | null = null, steps: Steps = []): Map<string, unknown>[] {
  if (!Array.isArray(value)) throw new DecodeError("an adjacency must be a list of entries", { path: path(...where, key) });
  const relation = adjacency.relation as Schemas.OfRelation.Data;
  return value.map((entry, i) => {
    if (!(entry instanceof Map)) {
      throw new DecodeError(`an entry must be a mapping, got ${typeName(entry)}`, { path: path(...where, key, i) });
    }
    const row = new Map<string, unknown>();
    for (const [name, item] of entry as PlainMap) {
      const at = path(...where, key, i, name);
      const entryType = relation.properties.get(name)?.type as Schemas.OfAny.Data | undefined;
      if (name === adjacency.me) throw new DecodeError(`${repr(name)} is this object's own link, which is implied`, { path: at });
      if (relation.links.includes(name)) {
        if (!isRef(item)) throw new DecodeError("a link must be a reference", { path: at });
        row.set(name, new Link(item.get(REF) as string));
      } else if (entryType !== undefined && relation.links.length === 1 && context !== null) {
        row.set(name, decode(entryType, item, [...where, key, i, name], context, [...steps, [[key, i, name], kindOf(entryType)]], closed));
      } else if (entryType !== undefined) {
        row.set(name, decodeEntryProperty(entryType, item, [...where, key, i, name], closed));
      } else {
        if (!row.has(UNDECLARED)) row.set(UNDECLARED, new Map<string, PlainData>());
        (row.get(UNDECLARED) as PlainMap).set(name, undeclaredValue(name, item, closed,
          `the relation has no link or property ${repr(name)}`, [...where, key, i]));
      }
    }
    const missing = relation.links.filter((n) => n !== adjacency.me && !(entry as PlainMap).has(n));
    if (missing.length > 0) throw new DecodeError(`links ${repr(missing)} are not set`, { path: path(...where, key, i) });
    return row;
  });
}

/** Finds the references among the values of an object, at any depth: in its entries, and in the value objects and
 * lists nested in it. A mapping with a `$ref` key is a reference; nothing else is. */
function references(value: unknown, where: Where, found: (ref: PlainMap, where: Where) => void): void {
  if (value instanceof Map && value.has(REF)) {
    if (!isRef(value)) {
      throw new DecodeError("a reference is {'$ref': symbol, '$schema': name}, or {'$ref': symbol} to a value object",
        { path: path(...where) });
    }
    found(value, where);
  } else if (value instanceof Map) {
    for (const [key, item] of value) references(item, [...where, key], found);
  } else if (Array.isArray(value)) {
    value.forEach((item, i) => references(item, [...where, i], found));
  }
}

/** Per reference object symbol: its decoded property values, its entries, and its undeclared properties. */
type Decoded = Map<string, [Map<string, unknown>, Rows, PlainMap]>;

/** Checks a snapshot against the schemas and decodes its values before anything is built. Returns the root symbol,
 * each reference object's schema name, the decoded reference objects, where each value object with a symbol is, and
 * the entries of value objects. Problems in the snapshot throw `DecodeError`. */
function check(store: Stores.Store, schema: unknown, plain: unknown,
  closed: boolean): [string, Map<string, string>, Decoded, Map<string, Found>, [Found, Rows, Schemas.OfObject.Data][]] {
  if (!(schema instanceof Schemas.OfObject.Data)) {
    throw new TypeError(`the root schema must be an object schema, got ${schemaTypeName(schema)}`);
  }
  if (!schema.ref) throw new TypeError("the root schema must be a reference object schema");
  if (!(plain instanceof Map) || plain.size !== 2 || !plain.has("root") || !(plain.get("objects") instanceof Map)) {
    throw new DecodeError("expected an object snapshot: {'root': symbol, 'objects': {symbol: object}}", { path: "$" });
  }
  const root: unknown = plain.get("root");
  const objects = plain.get("objects") as Map<string, unknown>;
  if (typeof root !== "string" || !objects.has(root)) {
    throw new DecodeError(`root ${repr(root)} is not in the snapshot's objects`, { path: "$.root" });
  }
  for (const [symbol, obj] of objects) {
    if (!(obj instanceof Map)) {
      throw new DecodeError(`an object must be a mapping, got ${typeName(obj)}`, { path: path("objects", symbol) });
    }
  }

  // Pass 1: infer each reference object's schema from the references to it.
  const names = new Map<string, string>([[root, store.name_of(schema)]]);
  const values: [string, Where][] = []; // references to value objects, checked once their symbols are known
  const found = (ref: PlainMap, where: Where): void => {
    const target = ref.get(REF) as string;
    if (!ref.has(SCHEMA)) {
      values.push([target, where]);
      return;
    }
    const targetSchema = ref.get(SCHEMA) as string;
    if (!objects.has(target)) {
      throw new DecodeError(`unresolved reference ${repr(target)}: the snapshot does not contain it`, { path: path(...where) });
    }
    if (!names.has(target)) names.set(target, targetSchema);
    if (names.get(target) !== targetSchema) {
      throw new DecodeError(`${repr(target)} is referenced as both ${repr(names.get(target))} and ${repr(targetSchema)}`,
        { path: path(...where) });
    }
  };
  for (const [symbol, obj] of objects as Map<string, PlainMap>) {
    const own = obj.get(SCHEMA);
    if (own !== undefined) { // an object carries its schema when nothing else gives it
      if (typeof own !== "string") {
        throw new DecodeError(`a schema name must be a string, got ${typeName(own)}`, { path: path("objects", symbol, SCHEMA) });
      }
      found(new Map([[REF, symbol], [SCHEMA, own]]), ["objects", symbol, SCHEMA]);
    }
    for (const [key, value] of obj) if (key !== SCHEMA) references(value, ["objects", symbol, key], found);
  }

  // Pass 2: check every key against the schemas and decode the values.
  const decoded: Decoded = new Map();
  const ids = new Map<string, Found>([...objects.keys()].map((symbol) => [symbol, new Found(symbol, [])]));
  const entries: [Found, Rows, Schemas.OfObject.Data][] = [];
  for (const [symbol, obj] of objects as Map<string, PlainMap>) {
    const name = names.get(symbol);
    if (name === undefined) continue;
    let objectSchema: Schemas.OfObject.Data;
    try {
      objectSchema = store.schema(name);
    } catch (error) {
      if (error instanceof AttributeError || error instanceof LookupError || error instanceof TypeError) {
        throw new DecodeError(`no object schema registered as ${repr(name)}`, { path: path("objects", symbol) });
      }
      throw error;
    }
    if (!objectSchema.ref) throw new DecodeError(`${repr(name)} is not a reference object schema`, { path: path("objects", symbol) });
    const context = new Context(symbol, ids, entries);
    const properties = new Map<string, unknown>();
    const adjacencies: Rows = new Map();
    const undeclared: PlainMap = new Map();
    for (const [key, value] of obj) {
      if (key === SCHEMA) continue;
      const where: Where = ["objects", symbol];
      const adjacency = objectSchema.adjacencies.get(key);
      const propertyType = objectSchema.properties.get(key)?.type as Schemas.OfAny.Data | undefined;
      if (adjacency !== undefined) {
        adjacencies.set(key, decodeRows(adjacency, value, where, key, closed, context));
      } else if (propertyType !== undefined) {
        properties.set(key, decode(propertyType, value, [...where, key], context, [[key, kindOf(propertyType)]], closed));
      } else {
        undeclared.set(key, undeclaredValue(key, value, closed, `${repr(name)} has no property or adjacency ${repr(key)}`, where));
      }
    }
    decoded.set(symbol, [properties, adjacencies, undeclared]);
  }
  const unreached = sortedStrings([...objects.keys()].filter((symbol) => !names.has(symbol)));
  if (unreached.length > 0) {
    throw new DecodeError("nothing references this object, so its schema is unknown", { path: path("objects", unreached[0] as string) });
  }
  for (const [target, where] of values) {
    if (!ids.has(target) || (ids.get(target) as Found).steps.length === 0) {
      throw new DecodeError(`unresolved reference ${repr(target)}: no value object in the snapshot has this symbol`,
        { path: path(...where) });
    }
  }
  return [root, names, decoded, new Map([...ids].filter(([, f]) => f.steps.length > 0)), entries];
}

type BuilderLike = {
  create(): unknown;
  update(): unknown;
  property(name: string, callback: Callback<OfProperty>): unknown;
  adjacency(name: string, callback: Callback<OfAdjacency>): unknown;
  undeclared(callback: (held: Map<string, unknown>) => unknown): unknown;
};

function builderFor(store: Stores.Store, name: string, instance?: unknown): BuilderLike {
  return (instance === undefined ? store.builder(name) : store.builder(name, instance)) as BuilderLike;
}

/** Rebuilds objects from an object snapshot in `store`. Every reference must resolve within the snapshot:
 * reference objects are built first, with the value objects they hold, then the entries are added. */
function restore(store: Stores.Store, schema: Schemas.OfObject.Data, plain: unknown, closed: boolean): unknown {
  const [root, names, decoded, ids, entries] = check(store, schema, plain, closed);
  const seen = new Map<string, number>();

  /** The entries of an adjacency not already added through another: entries written under each object they link are
   * one, by value where the relation has a `unique` clause, and, in an open relation, the k-th equal entry in one list
   * is the k-th in another. */
  const kept = (schema: Schemas.OfObject.Data, owner: string, key: string, rows: Map<string, unknown>[]): Map<string, unknown>[] => {
    const adjacency = schema.adjacencies.get(key) as Schemas.OfAdjacency.Data;
    const relation = adjacency.relation as Schemas.OfRelation.Data;
    const counts = new Map<string, number>();
    return rows.filter((row) => {
      const rowKey = keyOfRow(relation, adjacency.me, owner, row);
      const occurrence = (counts.get(rowKey) ?? -1) + 1;
      counts.set(rowKey, occurrence);
      const index = relation.open ? occurrence : 0;
      if (index < (seen.get(rowKey) ?? 0)) return false;
      seen.set(rowKey, index + 1);
      return true;
    });
  };
  const oneLink = (schema: Schemas.OfObject.Data, key: string): boolean =>
    ((schema.adjacencies.get(key) as Schemas.OfAdjacency.Data).relation as Schemas.OfRelation.Data).links.length === 1;

  const created = new Map<string, unknown>();
  for (const [symbol, [properties, adjacencies, undeclared]] of decoded) {
    const name = names.get(symbol) as string;
    const objectSchema = store.schema(name);
    const globalName = objectSchema.singleton; // a singleton is the store's own instance, updated
    const builder = builderFor(store, name, globalName === null ? undefined : store.singleton(globalName));
    for (const [key, value] of properties) set(builder, key, value);
    if (undeclared.size > 0) builder.undeclared((held) => { for (const [k, v] of undeclared) held.set(k, v); });
    for (const [key, rows] of adjacencies) { // a one-link relation's entries are its owner's, as its properties are
      if (!oneLink(objectSchema, key)) continue;
      for (const row of kept(objectSchema, symbol, key, rows)) builder.adjacency(key, (a) => a.add((x) => fill(x, row, () => null)));
    }
    created.set(symbol, globalName === null ? builder.create() : builder.update());
  }

  /** The object a symbol names: a reference object, or the value object found at its steps. */
  const resolve = (symbol: string): unknown => {
    if (created.has(symbol)) return created.get(symbol);
    const found = ids.get(symbol) as Found;
    let target = created.get(found.owner);
    for (const [key] of found.steps) { // a step into a keyed list is by position, as into any list
      if (Array.isArray(key)) { // an entry's value
        const [adjacency, position, name] = key as readonly [string, number, string];
        target = ((store.member(target, adjacency) as readonly Record<string, unknown>[])[position] as Record<string, unknown>)[name];
      } else if (typeof key === "number") {
        target = target instanceof Proxies.OfIndexed.Map ? target.values()[key] : (target as readonly unknown[])[key];
      } else {
        target = store.member(target, key as string);
      }
    }
    return target;
  };

  const symbols = new Map([...ids].map(([symbol, found]) => [`${found.owner}:${JSON.stringify(found.steps.map(([k]) => k))}`, symbol]));
  const nested = new Map<string, [Found, Rows, Schemas.OfObject.Data][]>();
  for (const [found, rows, valueSchema] of entries) {
    nested.set(found.owner, [...(nested.get(found.owner) ?? []), [found, rows, valueSchema]]);
  }
  for (const [symbol, [, adjacencies]] of decoded) {
    const objectSchema = store.schema(names.get(symbol) as string);
    const builder = builderFor(store, names.get(symbol) as string, created.get(symbol));
    for (const [key, rows] of adjacencies) {
      if (oneLink(objectSchema, key)) continue;
      for (const row of kept(objectSchema, symbol, key, rows)) builder.adjacency(key, (a) => a.add((x) => fill(x, row, resolve)));
    }
    // outer value objects first: decoding found the inner ones first, and an inner one may be held by an outer one's entry
    const outerFirst = [...(nested.get(symbol) ?? [])].sort((a, b) => a[0].steps.length - b[0].steps.length);
    for (const [found, rows, valueSchema] of outerFirst) {
      const at = `${found.owner}:${JSON.stringify(found.steps.map(([k]) => k))}`;
      const owner = symbols.get(at) ?? `found:${at}`;
      const listed = new Map([...rows].map(([key, list]) => [key, kept(valueSchema, owner, key, list)] as const));
      // an edit with nothing to add would drop what another just added
      if ([...listed.values()].some((list) => list.length > 0)) within(builder, found.steps, (v) => addRows(v, listed, resolve));
    }
    builder.update();
  }
  return created.get(root);
}

/** An entry's value, read from one end: its links' symbols, the owner's included, and its properties' values. */
function keyOfRow(relation: Schemas.OfRelation.Data, me: string, owner: string, row: Map<string, unknown>): string {
  const links = [[me, owner], ...[...row].filter(([, v]) => v instanceof Link).map(([name, v]) => [name, (v as Link).symbol])]
    .sort((a, b) => ((a[0] as string) < (b[0] as string) ? -1 : 1));
  const values = [...row].filter(([name, v]) => !(v instanceof Link) && name !== UNDECLARED).map(([name, v]) => [name, decodedKey(v)])
    .sort((a, b) => ((a[0] as string) < (b[0] as string) ? -1 : 1));
  return JSON.stringify([schemaNumber(relation), links, values, wireKey(row.get(UNDECLARED) ?? new Map())]);
}

const relationNumbers = new WeakMap<object, number>();
let nextRelation = 0;

/** A number for each relation, as Python's `id()` of it. */
function schemaNumber(relation: object): number {
  if (!relationNumbers.has(relation)) relationNumbers.set(relation, ++nextRelation);
  return relationNumbers.get(relation) as number;
}

function addRows(visitor: OfObject, rows: Rows, resolve: (symbol: string) => unknown): void {
  for (const [key, list] of rows) {
    for (const row of list) visitor.adjacency(key, (a) => a.add((x) => fill(x, row, resolve)));
  }
}

/** Calls `then` with the builder of the value object at `steps` from `visitor`, editing each value on the way. */
function within(visitor: BuilderLike | OfObject, steps: Steps, then: (visitor: OfObject) => void): void {
  if (steps.length === 0) {
    then(visitor as OfObject);
    return;
  }
  const [[key, kind], ...rest] = steps as [readonly [Step, ValueKind], ...Steps];
  const into = (a: OfAny): void => {
    const inner = (v: unknown) => within(v as OfObject, rest, then);
    if (kind === Schemas.OfUnion.Data) a.as_union(inner);
    else if (kind === Schemas.OfIntersection.Data) a.as_intersection(inner);
    else if (kind === Schemas.OfIndexed.Data) a.as_indexed(inner);
    else a.as_object(inner);
  };
  if (Array.isArray(key)) { // an entry's value: the entry at its position, then its property
    const [adjacency, position, name] = key as readonly [string, number, string];
    const found: OfEntry[] = [];
    visitor.adjacency(adjacency, (a) => a.entries((e) => found.push(e)));
    (found[position] as OfEntry).property(name, (p) => p.value(into));
  } else if (typeof key === "number") {
    (visitor as unknown as OfIndexed).item(key, into);
  } else {
    visitor.property(key as string, (p) => p.value(into));
  }
}

function set(visitor: { property(name: string, callback: Callback<OfProperty>): unknown }, name: string, value: unknown): void {
  visitor.property(name, (p) => p.value((a) => write(a, value)));
}

/** Writes a decoded value: a native, a value object, union value or intersection value, or a list. */
function write(visitor: OfAny, value: unknown): void {
  if (Array.isArray(value)) {
    visitor.as_indexed((items) => writeItems(items, value));
  } else if (value instanceof DecodedKeyed) {
    visitor.as_indexed((items) => writePairs(items, value.pairs));
  } else if (value instanceof DecodedRecord && value.schema instanceof Schemas.OfUnion.Data) {
    visitor.as_union((u) => value.accept(u as unknown as OfObject));
  } else if (value instanceof DecodedRecord && value.schema instanceof Schemas.OfIntersection.Data) {
    visitor.as_intersection((i) => value.accept(i as unknown as OfObject));
  } else if (value instanceof DecodedRecord) {
    visitor.as_object((o) => value.accept(o));
  } else {
    visitor.as_native((n) => n.set(value as Native));
  }
}

function writeItems(visitor: OfIndexed, items: readonly unknown[]): void {
  for (const value of items) visitor.append((a) => write(a, value));
}

function writePairs(visitor: OfIndexed, pairs: readonly [unknown, unknown][]): void {
  for (const [key, value] of pairs) visitor.put((a) => write(a, key), (a) => write(a, value));
}

function fill(visitor: OfEntry, row: Map<string, unknown>, resolve: (symbol: string) => unknown): void {
  for (const [key, value] of row) { // links map to target symbols; properties to decoded values
    if (key === UNDECLARED) {
      visitor.undeclared((held) => { for (const [k, v] of value as PlainMap) held.set(k, v); });
    } else if (value instanceof Link) {
      const target = resolve(value.symbol) as Visitable;
      visitor.link(key, (k) => k.set(target));
    } else {
      set(visitor, key, value);
    }
  }
}

// --- Entry points ---

function toPlainOfNative(schema: Schemas.OfNative.Data, value: Native): PlainData {
  return schema.to_plain(value);
}

export interface ToPlainCall {
  (schema: unknown, value: unknown): PlainData;
  OfNative(schema: Schemas.OfNative.Data, value: Native): PlainData;
  /** Snapshot of `value` alone; its references to other objects are left unresolved. */
  OfObject(schema: Schemas.OfObject.Data, value: Visitable): PlainMap;
  /** Snapshot of `value` and every object reachable from it through adjacencies (see `Reachable`). */
  Reachable(schema: Schemas.OfObject.Data, value: Visitable): PlainMap;
}

/** Serializes values to plain data, naming the schemas of objects in `store`: `ToPlain(store)(schema, value)`
 * dispatches on the schema's kind. */
export function ToPlain(store: Stores.Store): ToPlainCall {
  const OfObject = (schema: Schemas.OfObject.Data, value: Visitable): PlainMap => new Snapshot(store).run(schema, value, [value]);
  const call = (schema: unknown, value: unknown): PlainData => {
    if (schema instanceof Schemas.OfNative.Data) return toPlainOfNative(schema, value as Native);
    if (schema instanceof Schemas.OfObject.Data) return OfObject(schema, value as Visitable);
    throw new NotImplementedError(`${schemaTypeName(schema)} is not supported by Plain yet`);
  };
  return Object.assign(call, {
    OfNative: toPlainOfNative,
    OfObject,
    Reachable: (schema: Schemas.OfObject.Data, value: Visitable): PlainMap => new Snapshot(store).run(schema, value, Reachable.of(value)),
  });
}

export interface FromPlainCall {
  (schema: unknown, plain: unknown, options?: ReadOptions): unknown;
  OfNative(schema: Schemas.OfNative.Data, plain: unknown): Native;
  /** Rebuilds the object snapshot `plain`; `{ closed: true }` refuses properties no schema declares. */
  OfObject(schema: Schemas.OfObject.Data, plain: unknown, options?: ReadOptions): unknown;
  Reachable(schema: Schemas.OfObject.Data, plain: unknown, options?: ReadOptions): unknown;
}

/** Deserializes plain data, building objects in `store`: `FromPlain(store)(schema, plain)` dispatches on the schema's
 * kind. */
export function FromPlain(store: Stores.Store): FromPlainCall {
  const OfNative = (schema: Schemas.OfNative.Data, plain: unknown): Native => {
    try {
      return schema.from_plain(plain);
    } catch (error) {
      throw (error as DecodeError).at("$"); // from_plain throws only DecodeError
    }
  };
  const OfObject = (schema: Schemas.OfObject.Data, plain: unknown, options: ReadOptions = {}): unknown =>
    restore(store, schema, plain, options.closed ?? false);
  const call = (schema: unknown, plain: unknown, options: ReadOptions = {}): unknown => {
    if (schema instanceof Schemas.OfNative.Data) return OfNative(schema, plain);
    if (schema instanceof Schemas.OfObject.Data) return OfObject(schema, plain, options);
    throw new NotImplementedError(`${schemaTypeName(schema)} is not supported by Plain yet`);
  };
  return Object.assign(call, { OfNative, OfObject, Reachable: OfObject });
}

/** For `Bindings`: a value's decoded form from its plain form, writing a decoded value, and a symbol for none. */
export { decode as _decode, unlinked as _unlinked, write as _write };

/**
 * Comparison: compares values under their schema, as EQUALITY.md defines.
 *
 * For each schema element `OfX`, `Comparison.OfX` implements `Visitors.OfX` and records the value written into it.
 * `a.compare(b)` compares two recordings and returns -1, 0 or 1 when `a` is less than, equal to or greater than `b`,
 * and `null` when they are incomparable. `new Comparison.OfNative(schema, value)` and
 * `new Comparison.OfObject(schema, instance)` record a value when constructed; an instance writes itself in through
 * `Visitable.accept`.
 *
 * - Absent compares equal to absent; absent and present are incomparable. So do values under different schemas.
 * - Properties no schema declares (`undeclared`) compare by wire value: equal when both hold the same names with equal
 *   plain values, otherwise incomparable.
 * - `OfNative`: a value must have exactly the schema's native type; one of a type this implementation cannot read is
 *   plain data, equal by wire value or incomparable. `int`, `float`, `str` and `bytes` are ordered:
 *   strings by code point, bytes lexicographically, floats by value with `-0.0` before `0.0`. NaNs equal each other
 *   and are incomparable with other floats. Booleans are equal or incomparable.
 * - `OfObject`: equal when every property its schema declares is absent in both or equal in both; otherwise
 *   incomparable. A value object compares deeply: its adjacencies participate too, and so do those of the value
 *   objects it holds; a recorded object's own adjacencies do not.
 * - `OfProperty` and `OfAny` compare their values; values of different kinds are incomparable.
 * - `OfUnion`: equal when both hold the same branch with equal values; otherwise incomparable.
 * - `OfIntersection`: equal when every part is absent in both or equal in both; otherwise incomparable.
 * - `OfIndexed`: positional, item by item, under the item schema: the first pair that is not equal decides, and a list
 *   that is a prefix of the other is less, so lists of ordered natives order lexicographically. Keyed, equal when both
 *   hold the same keys with equal values, in any order; otherwise incomparable.
 * - `OfLink`: equal when both link the same object (by identity), or, within two recordings, value objects at the same
 *   path from their roots (`home`, `reach.phone`); otherwise incomparable.
 * - `OfEntry`: equal when every link and property is equal; otherwise incomparable.
 * - `OfAdjacency`: seen from one object (whose own link is implied), the entries of a relation with a `unique` clause
 *   form a set, so adding an entry equal to one already there is elided, and two adjacencies are equal when both hold
 *   equal entries; an open relation's are a list, equal entries kept, and two are equal when their entries are, in
 *   order. Otherwise incomparable.
 *
 * `Visitors.OfRelation` has no implementation: it declares no way to write entries into it.
 */

import { AttributeError, item, KeyError, LookupError, ValueError } from "./Errors.js";
import { compareStrings, repr, tokenName, typeName } from "./Repr.js";
import * as Schemas from "./Schemas.js";
import type * as Visitors from "./Visitors.js";
import { wireKey } from "./Visitors.js";
import type { Callback, Native } from "./Visitors.js";

/** -1, 0 or 1 when ordered or equal; `null` when incomparable. */
export type Result = -1 | 0 | 1 | null;

function sign(difference: number | bigint): Result {
  return difference > 0 ? 1 : difference < 0 ? -1 : 0;
}

/** Unordered composites: equal when every part is equal, otherwise incomparable. */
function allEqual(results: Result[]): Result {
  return results.every((result) => result === 0) ? 0 : null;
}

function compareBytes(a: Uint8Array, b: Uint8Array): number {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (a[i] !== b[i]) return (a[i] as number) - (b[i] as number);
  }
  return a.length - b.length;
}

/** Compares two values of the same native type. */
function compareNatives(a: Native, b: Native): Result {
  if (typeof a === "boolean") return a === b ? 0 : null;
  if (typeof a === "number") {
    const y = b as number;
    if (Number.isNaN(a) || Number.isNaN(y)) return Number.isNaN(a) && Number.isNaN(y) ? 0 : null;
    return a !== y ? sign(a - y) : sign(Number(!Object.is(a, -0)) - Number(!Object.is(y, -0)));
  }
  if (typeof a === "bigint") return sign(a - (b as bigint));
  if (typeof a === "string") return sign(compareStrings(a, b as string));
  return sign(compareBytes(a, b as Uint8Array));
}

/** `Visitors.OfNative` recording one native value, which must have exactly the schema's native type. */
export class OfNative implements Visitors.OfNative {
  private value: Native[] = [];

  constructor(private readonly schema: Schemas.OfNative.Data, value?: Native) {
    if (value !== undefined) this.set(value);
  }

  has(): boolean {
    return this.value.length > 0;
  }

  get(): Native {
    if (this.value.length === 0) throw new AttributeError("the value is not set");
    return this.value[0] as Native;
  }

  set(value: Native): OfNative {
    if (this.schema.type === null) { // plain data, of a type this implementation cannot read
      this.schema.to_plain(value);
      this.value = [value];
      return this;
    }
    const host = this.schema.type;
    if (!Schemas.isNativeOf(host, value)) throw new TypeError(`expected ${tokenName(host)}, got ${typeName(value)}`);
    this.value = [value];
    return this;
  }

  clear(): OfNative {
    this.value = [];
    return this;
  }

  compare(other: OfNative): Result {
    if (!this.has() || !other.has()) return !this.has() && !other.has() ? 0 : null;
    if (this.schema.type !== other.schema.type) return null;
    if (this.schema.type === null) return undeclaredEqual(this.value[0], other.value[0]);
    return compareNatives(this.value[0] as Native, other.value[0] as Native);
  }
}

/** Plain data compares by wire value: equal, or incomparable. */
function undeclaredEqual(a: unknown, b: unknown): Result {
  return wireKey(a) === wireKey(b) ? 0 : null;
}

/** The way from a recorded root to a value in it: property names, and indexes in lists. */
type Path = readonly (string | number)[];

/** Where the value objects recorded under one root are: the path from the root to each, by identity, so that links to
 * them compare by where they are rather than by which object they are. */
class Paths {
  readonly paths = new Map<unknown, string>();
}

/** `Visitors.OfAny` recording a value of the kind its schema declares. */
export class OfAny implements Visitors.OfAny {
  private value: OfNative | OfObject | OfUnion | OfIntersection | OfIndexed | null = null;
  private readonly schema: Schemas.OfAny.Data;

  constructor(schema: Schemas.OfAny.Data, private readonly paths: Paths | null = null, private readonly path: Path = []) {
    this.schema = Schemas.structure(schema) as Schemas.OfAny.Data;
  }

  /** @internal The native value recorded; a positional list reads its keys with it. */
  native(): Native {
    return (this.value as OfNative).get();
  }

  /** @internal */
  absent(): boolean {
    if (this.value instanceof OfNative) return !this.value.has();
    return this.value === null
      || ((this.value instanceof OfUnion || this.value instanceof OfIntersection) && this.value.absent());
  }

  as_native(callback: Callback<Visitors.OfNative>): OfAny {
    if (!(this.schema instanceof Schemas.OfNative.Data)) throw new TypeError("the schema is not a native schema");
    if (!(this.value instanceof OfNative)) this.value = new OfNative(this.schema);
    callback(this.value);
    return this;
  }

  as_object(callback: Callback<Visitors.OfObject>): OfAny {
    if (!(this.schema instanceof Schemas.OfObject.Data)) throw new TypeError("the schema is not an object schema");
    if (!(this.value instanceof OfObject)) {
      this.value = new OfObject(this.schema, undefined, { paths: this.paths, path: this.path, value: true });
    }
    callback(this.value);
    return this;
  }

  as_union(callback: Callback<Visitors.OfUnion>): OfAny {
    if (!(this.schema instanceof Schemas.OfUnion.Data)) throw new TypeError("the schema is not a union schema");
    if (!(this.value instanceof OfUnion)) this.value = new OfUnion(this.schema, this.paths, this.path);
    callback(this.value);
    return this;
  }

  as_intersection(callback: Callback<Visitors.OfIntersection>): OfAny {
    if (!(this.schema instanceof Schemas.OfIntersection.Data)) throw new TypeError("the schema is not an intersection schema");
    if (!(this.value instanceof OfIntersection)) this.value = new OfIntersection(this.schema, this.paths, this.path);
    callback(this.value);
    return this;
  }

  as_indexed(callback: Callback<Visitors.OfIndexed>): OfAny {
    if (!(this.schema instanceof Schemas.OfIndexed.Data)) throw new TypeError("the schema is not a list schema");
    if (!(this.value instanceof OfIndexed)) this.value = new OfIndexed(this.schema, this.paths, this.path);
    callback(this.value);
    return this;
  }

  compare(other: OfAny): Result {
    if (this.absent() || other.absent()) return this.absent() && other.absent() ? 0 : null;
    if (this.value instanceof OfNative) return other.value instanceof OfNative ? this.value.compare(other.value) : null;
    if (this.value instanceof OfUnion) return other.value instanceof OfUnion ? this.value.compare(other.value) : null;
    if (this.value instanceof OfIntersection) {
      return other.value instanceof OfIntersection ? this.value.compare(other.value) : null;
    }
    if (this.value instanceof OfIndexed) return other.value instanceof OfIndexed ? this.value.compare(other.value) : null;
    return other.value instanceof OfObject ? (this.value as OfObject).compare(other.value) : null;
  }
}

/** A union or intersection value, recorded as the `OfProperty`s of its branches or parts. */
abstract class Members {
  protected readonly recorded: Properties;

  constructor(protected readonly schema: Schemas.OfUnion.Data | Schemas.OfIntersection.Data, paths: Paths | null = null,
    path: Path = []) {
    this.recorded = new Properties(schema.properties, paths, path);
  }

  /** @internal */
  readonly held = new Map<string, unknown>();

  properties(callback: Callback<Visitors.OfProperty>): this {
    this.recorded.each(callback);
    return this;
  }

  undeclared(callback: (held: Map<string, unknown>) => unknown): this {
    callback(this.held);
    return this;
  }

  has(name: string): boolean {
    return this.recorded.has(name);
  }

  property(name: string, callback: Callback<Visitors.OfProperty>): this {
    this.recorded.one(name, callback);
    return this;
  }

  clear(name: string): this {
    this.recorded.clear(name);
    return this;
  }

  /** @internal */
  absent(): boolean {
    return ![...this.schema.properties.keys()].some((name) => this.recorded.has(name)) && this.held.size === 0;
  }

  compare(other: Members): Result {
    if (this.schema !== other.schema) return null;
    return allEqual([...this.recorded.compare(other.recorded), undeclaredEqual(this.held, other.held)]);
  }
}

/** `Visitors.OfUnion` recording a union value: the branch it holds, and its value. Writing a branch clears any other. */
export class OfUnion extends Members implements Visitors.OfUnion {
  constructor(schema: Schemas.OfUnion.Data, paths: Paths | null = null, path: Path = []) {
    super(schema, paths, path);
  }

  override property(name: string, callback: Callback<Visitors.OfProperty>): this {
    const names = [...this.schema.properties.keys()];
    if (names.includes(name)) for (const other of names) if (other !== name) this.recorded.clear(other);
    this.recorded.one(name, callback);
    return this;
  }
}

/** `Visitors.OfIntersection` recording an intersection value: its parts, and their values. */
export class OfIntersection extends Members implements Visitors.OfIntersection {
  constructor(schema: Schemas.OfIntersection.Data, paths: Paths | null = null, path: Path = []) {
    super(schema, paths, path);
  }
}

/** `Visitors.OfProperty` recording one named property's value. */
/** `Visitors.OfIndexed` recording a list: its items, in order, each an `OfAny` of the item schema, and in a keyed list
 * each one's key, an `OfAny` of the key schema. An item written with no value is left out. Positional lists compare
 * item by item; keyed lists are equal when they hold equal values under equal keys, in any order. */
export class OfIndexed implements Visitors.OfIndexed {
  private recorded: OfAny[] = [];
  private keys: OfAny[] = []; // a keyed list's

  constructor(private readonly schema: Schemas.OfIndexed.Data, private readonly paths: Paths | null = null,
    private readonly path: Path = []) {}

  items(callback: Callback<Visitors.OfAny>): OfIndexed {
    for (const recorded of [...this.recorded]) callback(recorded);
    return this;
  }

  item(index: number, callback: Callback<Visitors.OfAny>): OfIndexed {
    callback(item(this.recorded, index));
    return this;
  }

  append(callback: Callback<Visitors.OfAny>): OfIndexed {
    if (!this.schema.positional) throw new TypeError("a keyed list takes put, not append");
    return this.add(null, callback);
  }

  private add(key: OfAny | null, callback: Callback<Visitors.OfAny>): OfIndexed {
    const recorded = new OfAny(this.schema.item as Schemas.OfAny.Data, this.paths, [...this.path, this.recorded.length]);
    callback(recorded);
    const added = recorded.absent() ? [] : [recorded];
    this.recorded.push(...added);
    if (key !== null) this.keys.push(...added.map(() => key));
    return this;
  }

  remove(index: number): OfIndexed {
    item(this.recorded, index);
    this.recorded.splice(index, 1);
    this.keys.splice(index, 1);
    return this;
  }

  clear(): OfIndexed {
    this.recorded = [];
    this.keys = [];
    return this;
  }

  /** The key of the item at `position`: a keyed list's own, or a positional list's index from its minimum. */
  private keyAt(position: number): OfAny {
    if (!this.schema.positional) return this.keys[position] as OfAny;
    const key = new OfAny(INT);
    key.as_native((n) => n.set(this.schema.minimum + BigInt(position)));
    return key;
  }

  pairs(callback: Callback<Visitors.OfItem>): OfIndexed {
    [...this.recorded].forEach((recorded, position) => callback(new OfItem(this.keyAt(position), recorded)));
    return this;
  }

  private written(key: Callback<Visitors.OfAny>): OfAny {
    const written = new OfAny(this.schema.positional ? INT : this.schema.key as Schemas.OfAny.Data);
    key(written);
    if (written.absent()) throw new ValueError("a key needs a value");
    return written;
  }

  /** The position of the item at `key`; `appending` admits a positional list's next key. */
  private position(key: OfAny, appending = false): number {
    if (this.schema.positional) {
      const written = key.native() as bigint;
      const index = Number(written - this.schema.minimum);
      if (!(index >= 0 && index < this.recorded.length + Number(appending))) throw new LookupError(`the list has no item ${written}`);
      return index;
    }
    const found = this.keys.findIndex((k) => k.compare(key) === 0);
    if (found < 0) throw new LookupError("the list has no item with this key");
    return found;
  }

  at(key: Callback<Visitors.OfAny>, callback: Callback<Visitors.OfAny>): OfIndexed {
    return this.item(this.position(this.written(key)), callback);
  }

  put(key: Callback<Visitors.OfAny>, value: Callback<Visitors.OfAny>): OfIndexed {
    const written = this.written(key);
    if (this.schema.positional) {
      const index = this.position(written, true);
      return index === this.recorded.length ? this.add(null, value) : this.item(index, value);
    }
    if (this.keys.some((k) => k.compare(written) === 0)) return this.item(this.position(written), value);
    return this.add(written, value);
  }

  discard(key: Callback<Visitors.OfAny>): OfIndexed {
    return this.remove(this.position(this.written(key)));
  }

  compare(other: OfIndexed): Result {
    if (this.schema !== other.schema) return null;
    if (!this.schema.positional) return this.compareKeyed(other);
    const count = Math.min(this.recorded.length, other.recorded.length);
    for (let i = 0; i < count; i++) {
      const result = (this.recorded[i] as OfAny).compare(other.recorded[i] as OfAny);
      if (result !== 0) return result;
    }
    return sign(this.recorded.length - other.recorded.length);
  }

  /** Equal when both hold the same keys, each with equal values, in any order; otherwise incomparable. */
  private compareKeyed(other: OfIndexed): Result {
    if (this.recorded.length !== other.recorded.length) return null;
    return allEqual(this.recorded.map((recorded, i) => other.recorded.some((theirs, j) =>
      (this.keys[i] as OfAny).compare(other.keys[j] as OfAny) === 0 && recorded.compare(theirs) === 0) ? 0 : null));
  }
}

/** The keys of a positional list. */
const INT = new Schemas.OfNative.Data(BigInt);

/** `Visitors.OfItem` over one recorded item: its key and its value. */
export class OfItem implements Visitors.OfItem {
  constructor(private readonly recordedKey: OfAny, private readonly recordedValue: OfAny) {}

  key(callback: Callback<Visitors.OfAny>): OfItem {
    callback(this.recordedKey);
    return this;
  }

  value(callback: Callback<Visitors.OfAny>): OfItem {
    callback(this.recordedValue);
    return this;
  }
}

export class OfProperty implements Visitors.OfProperty {
  private recorded: OfAny;

  constructor(private readonly propertyName: string, private readonly schema: Schemas.OfAny.Data,
    private readonly paths: Paths | null = null, private readonly path: Path = []) {
    this.recorded = new OfAny(schema, paths, path);
  }

  name(): string {
    return this.propertyName;
  }

  has(): boolean {
    return !this.recorded.absent();
  }

  value(callback: Callback<Visitors.OfAny>): OfProperty {
    callback(this.recorded);
    return this;
  }

  clear(): OfProperty {
    this.recorded = new OfAny(this.schema, this.paths, this.path);
    return this;
  }

  compare(other: OfProperty): Result {
    return this.recorded.compare(other.recorded);
  }
}

/** Named properties declared by a schema, recorded as `OfProperty`s. */
class Properties {
  private readonly slots = new Map<string, OfProperty>();

  private readonly schemas: Map<string, Schemas.OfAny.Data>; // each property's type, by name

  constructor(properties: Map<string, { type: Schemas.OfAny.Data | null }>, private readonly paths: Paths | null = null,
    private readonly path: Path = []) {
    this.schemas = new Map([...properties].map(([name, prop]) => [name, prop.type as Schemas.OfAny.Data]));
  }

  each(callback: Callback<Visitors.OfProperty>): void {
    for (const name of this.schemas.keys()) {
      if (this.has(name)) callback(this.slots.get(name) as OfProperty);
    }
  }

  has(name: string): boolean {
    return this.slots.get(name)?.has() ?? false;
  }

  one(name: string, callback: Callback<Visitors.OfProperty>): void {
    const schema = this.schemas.get(name);
    if (schema === undefined) throw new KeyError(`unknown property ${repr(name)}`);
    let slot = this.slots.get(name);
    if (slot === undefined) this.slots.set(name, (slot = new OfProperty(name, schema, this.paths, [...this.path, name])));
    callback(slot);
  }

  clear(name: string): void {
    this.slots.delete(name);
  }

  /** The recorded property, or an absent one if it was never written. */
  private slot(name: string): OfProperty {
    return this.slots.get(name) ?? new OfProperty(name, this.schemas.get(name) as Schemas.OfAny.Data, this.paths, [...this.path, name]);
  }

  compare(other: Properties): Result[] {
    return [...this.schemas.keys()].map((name) => this.slot(name).compare(other.slot(name)));
  }
}

/** `Visitors.OfObject` recording an object's properties and adjacency entries. With `instance`, the instance writes
 * itself in through `accept`. */
export class OfObject implements Visitors.OfObject {
  private readonly recorded: Properties;
  private readonly slots = new Map<string, OfAdjacency>();
  private readonly held = new Map<string, unknown>();
  private readonly paths: Paths;
  private readonly path: Path;
  private readonly isValue: boolean;

  /** With `instance`, the instance writes itself in through `accept`. A value object (`value`) compares its
   * adjacencies too. */
  constructor(private readonly schema: Schemas.OfObject.Data, instance?: Visitors.Visitable,
    options: { paths?: Paths | null; path?: Path; value?: boolean } = {}) {
    this.paths = options.paths ?? new Paths();
    this.path = options.path ?? [];
    this.isValue = options.value ?? false;
    this.recorded = new Properties(schema.properties, this.paths, this.path);
    if (instance !== undefined) instance.accept(this);
  }

  properties(callback: Callback<Visitors.OfProperty>): OfObject {
    this.recorded.each(callback);
    return this;
  }

  has(name: string): boolean {
    return this.recorded.has(name);
  }

  property(name: string, callback: Callback<Visitors.OfProperty>): OfObject {
    this.recorded.one(name, callback);
    return this;
  }

  clear(name: string): OfObject {
    this.recorded.clear(name);
    return this;
  }

  adjacencies(callback: Callback<Visitors.OfAdjacency>): OfObject {
    for (const name of this.schema.adjacencies.keys()) this.adjacency(name, callback);
    return this;
  }

  adjacency(name: string, callback: Callback<Visitors.OfAdjacency>): OfObject {
    const schema = this.schema.adjacencies.get(name);
    if (schema === undefined) throw new KeyError(`unknown adjacency ${repr(name)}`);
    callback(this.adjacencyOf(name, schema));
    return this;
  }

  private adjacencyOf(name: string, schema: Schemas.OfAdjacency.Data): OfAdjacency {
    let slot = this.slots.get(name);
    if (slot === undefined) this.slots.set(name, (slot = new OfAdjacency(name, schema, this.paths)));
    return slot;
  }

  identify(value: Visitors.Visitable): OfObject {
    this.paths.paths.set(value.identity(), JSON.stringify(this.path));
    return this;
  }

  undeclared(callback: (held: Map<string, unknown>) => unknown): OfObject {
    callback(this.held);
    return this;
  }

  compare(other: OfObject): Result {
    if (this.schema !== other.schema) return null;
    const results = [...this.recorded.compare(other.recorded), undeclaredEqual(this.held, other.held)];
    if (this.isValue) {
      for (const [name, schema] of this.schema.adjacencies) {
        results.push(this.adjacencyOf(name, schema).compare(other.adjacencyOf(name, schema)));
      }
    }
    return allEqual(results);
  }
}

/** `Visitors.OfAdjacency` recording the entries of one relation seen from one object. Adding an entry equal to one
 * already recorded is elided. */
export class OfAdjacency implements Visitors.OfAdjacency {
  private list: OfEntry[] = [];

  constructor(private readonly adjacencyName: string, private readonly schema: Schemas.OfAdjacency.Data,
    private readonly paths: Paths | null = null) {}

  name(): string {
    return this.adjacencyName;
  }

  me(): string {
    return this.schema.me;
  }

  entries(callback: Callback<Visitors.OfEntry>): OfAdjacency {
    for (const entry of [...this.list]) callback(entry);
    return this;
  }

  add(callback: Callback<Visitors.OfEntry>): OfAdjacency {
    const entry = new OfEntry(this.schema.relation as Schemas.OfRelation.Data, this.schema.me, this.paths);
    callback(entry);
    const relation = this.schema.relation as Schemas.OfRelation.Data;
    if (relation.open || !this.list.some((existing) => entry.compare(existing) === 0)) this.list.push(entry);
    return this;
  }

  remove(entry: Visitors.OfEntry): OfAdjacency {
    this.list = this.list.filter((e) => e !== entry);
    return this;
  }

  compare(other: OfAdjacency): Result {
    if (this.schema.relation !== other.schema.relation || this.schema.me !== other.schema.me) return null;
    if (this.list.length !== other.list.length) return null;
    if ((this.schema.relation as Schemas.OfRelation.Data).open) return allEqual(this.list.map((e, i) => e.compare(other.list[i] as OfEntry)));
    return allEqual(this.list.map((e) => (other.list.some((o) => e.compare(o) === 0) ? 0 : null)));
  }
}

/** `Visitors.OfEntry` recording one relation entry's links and properties. The link named `me`, if any, is the
 * owning object's own link: it is implied and cannot be set. */
export class OfEntry implements Visitors.OfEntry {
  private readonly slots = new Map<string, OfLink>();
  private readonly recorded: Properties;
  private readonly held = new Map<string, unknown>();

  constructor(private readonly relation: Schemas.OfRelation.Data, private readonly own: string | null = null,
    private readonly paths: Paths | null = null) {
    this.recorded = new Properties(relation.properties);
  }

  private names(): string[] {
    return this.relation.links.filter((name) => name !== this.own);
  }

  links(callback: Callback<Visitors.OfLink>): OfEntry {
    for (const name of this.names()) this.link(name, callback);
    return this;
  }

  link(name: string, callback: Callback<Visitors.OfLink>): OfEntry {
    if (!this.names().includes(name)) throw new KeyError(`${repr(name)} is not a link this entry can set`);
    let slot = this.slots.get(name);
    if (slot === undefined) this.slots.set(name, (slot = new OfLink(name, this.paths)));
    callback(slot);
    return this;
  }

  properties(callback: Callback<Visitors.OfProperty>): OfEntry {
    this.recorded.each(callback);
    return this;
  }

  has(name: string): boolean {
    return this.recorded.has(name);
  }

  property(name: string, callback: Callback<Visitors.OfProperty>): OfEntry {
    this.recorded.one(name, callback);
    return this;
  }

  clear(name: string): OfEntry {
    this.recorded.clear(name);
    return this;
  }

  undeclared(callback: (held: Map<string, unknown>) => unknown): OfEntry {
    callback(this.held);
    return this;
  }

  compare(other: OfEntry): Result {
    if (this.relation !== other.relation || this.own !== other.own) return null;
    const slot = (entry: OfEntry, name: string) => entry.slots.get(name) ?? new OfLink(name, this.paths);
    const links = this.names().map((name) => slot(this, name).compare(slot(other, name)));
    return allEqual([...links, ...this.recorded.compare(other.recorded), undeclaredEqual(this.held, other.held)]);
  }
}

/** `Visitors.OfLink` recording the object one link targets. */
export class OfLink implements Visitors.OfLink {
  private recorded: Visitors.Visitable[] = [];

  constructor(private readonly linkName: string, private readonly paths: Paths | null = null) {}

  name(): string {
    return this.linkName;
  }

  target(callback: Callback<Visitors.Visitable>): OfLink {
    if (this.recorded.length === 0) throw new ValueError(`link ${repr(this.linkName)} is not set`);
    callback(this.recorded[0] as Visitors.Visitable);
    return this;
  }

  set(target: Visitors.Visitable): OfLink {
    this.recorded = [target];
    return this;
  }

  /** The path to the linked value object within its recording, if it is one recorded there. */
  private where(target: Visitors.Visitable): string | undefined {
    return this.paths?.paths.get(target.identity());
  }

  compare(other: OfLink): Result {
    const [mine, theirs] = [this.recorded[0], other.recorded[0]];
    if (mine === undefined || theirs === undefined) return mine === theirs ? 0 : null;
    const [here, there] = [this.where(mine), other.where(theirs)];
    if (here !== undefined || there !== undefined) return here === there ? 0 : null;
    return mine.identity() === theirs.identity() ? 0 : null;
  }
}

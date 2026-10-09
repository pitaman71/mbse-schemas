/**
 * Visitors: schema-agnostic handles for traversing, analyzing, and modifying data.
 *
 * For each schema element `OfX`, `Visitors.OfX` is a handle positioned at a value of that kind. A handle can read the
 * value, visit its parts, and modify it. Client code obtains handles from a store's builders and the serializers,
 * never by instantiating them. Builders and serializers implement these protocols; proxies do not (a proxy is
 * `Visitable`).
 *
 * Child handles (properties, adjacencies, entries, links, kind-specific values) are never returned: they are passed
 * to a callback. Every method that is not a query returns `this`, so calls chain.
 *
 * The value builders used in the DSL are handles: in `.street1(v => v.set('foo'))`, `v` is a `Visitors.OfNative`.
 */

import { ValueError } from "./Errors.js";

/** A native value: int is `bigint`, float is `number`, str is `string`, bool is `boolean`, bytes is `Uint8Array`. */
export type Native = bigint | number | string | boolean | Uint8Array;

/** The DSL's markers for native types: `BigInt` (int), `Number` (float), `String`, `Boolean`, `Uint8Array` (bytes). */
export type NativeToken =
  | BigIntConstructor
  | NumberConstructor
  | StringConstructor
  | BooleanConstructor
  | Uint8ArrayConstructor;

/** The value type a native token stands for. */
export type NativeOf<T> = T extends BigIntConstructor
  ? bigint
  : T extends NumberConstructor
    ? number
    : T extends StringConstructor
      ? string
      : T extends BooleanConstructor
        ? boolean
        : T extends Uint8ArrayConstructor
          ? Uint8Array
          : never;

export type Callback<V> = (visitor: V) => unknown;

const JSON_NUMBER = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?$/;
const NON_FINITE: ReadonlyMap<string, number> = new Map([[".inf", Infinity], ["+.inf", Infinity], ["-.inf", -Infinity], [".nan", NaN]]);

/** A number that is not an integer, as JSON or YAML wrote it: its `text`, kept as read, so that a value no schema
 * types (`1.10`, `1E2`, more digits than a float holds) is written back as read and compared by it. A declared float
 * converts it (`Number(number)`); YAML's spellings of the non-finite numbers (`.inf`, `-.Inf`, `.nan`) convert too.
 * `Plain.Number`, as Python names it. */
export class PlainNumber {
  constructor(readonly text: string) {
    Object.freeze(this);
  }

  /** The float its text reads as. */
  valueOf(): number {
    const lowered = this.text.toLowerCase();
    return NON_FINITE.get(lowered) ?? globalThis.Number(this.text);
  }

  /** The number's JSON text: its text, when that is a JSON number; otherwise `ValueError`. */
  json(): string {
    if (!JSON_NUMBER.test(this.text)) throw new ValueError(`the number ${this.text} has no JSON form`);
    return this.text;
  }
}
Object.defineProperty(PlainNumber, "name", { value: "Number" }); // Python's name for it, in messages

/** A copy of plain data, so that what one holder edits no other sees (a `PlainNumber` is immutable, so shared). */
export function _copyPlain<T>(value: T): T {
  if (value instanceof Map) return new Map([...value].map(([k, v]) => [k, _copyPlain(v)])) as T;
  if (Array.isArray(value)) return value.map(_copyPlain) as T;
  return value;
}

const floatView = new DataView(new ArrayBuffer(8));

/** The equality key of plain data, by wire value: `1n` and `1.0` differ, a `PlainNumber` compares by its text, a map by
 * its keys and values in any order, a list item by item. */
export function wireKey(value: unknown): string {
  if (value instanceof Map) {
    return `mapping:${JSON.stringify([...value].map(([k, v]) => JSON.stringify([k, wireKey(v)])).sort())}`;
  }
  if (Array.isArray(value)) return `list:${JSON.stringify(value.map(wireKey))}`;
  if (value instanceof PlainNumber) return `Number:${value.text}`;
  if (typeof value === "number") {
    if (globalThis.Number.isNaN(value)) return "float:nan";
    floatView.setFloat64(0, value);
    return `float:${floatView.getBigUint64(0).toString(16)}`;
  }
  if (typeof value === "bigint") return `int:${value}`;
  if (typeof value === "string") return `str:${value}`;
  if (typeof value === "boolean") return `bool:${value}`;
  if (value instanceof Uint8Array) return `bytes:${[...value].map((byte) => byte.toString(16).padStart(2, "0")).join("")}`;
  return "NoneType";
}

/**
 * A value of any kind.
 *
 * Each `as_<kind>` method passes the visitor for that kind to its callback. When reading, only the callback matching
 * the value's actual kind is called, so chaining several `as_<kind>` calls dispatches on kind. When writing, the call
 * selects the kind.
 */
export interface OfAny {
  as_native(callback: Callback<OfNative>): OfAny;
  as_object(callback: Callback<OfObject>): OfAny;
  as_union(callback: Callback<OfUnion>): OfAny;
  as_intersection(callback: Callback<OfIntersection>): OfAny;
  as_indexed(callback: Callback<OfIndexed>): OfAny;
}

/** A native value. Reading an absent value raises. */
export interface OfNative {
  has(): boolean;
  get(): Native;
  set(value: Native): OfNative;
  clear(): OfNative;
}

/** One named property of an object or entry. Reading the value of an absent property raises. */
export interface OfProperty {
  name(): string;
  has(): boolean;
  value(callback: Callback<OfAny>): OfProperty;
  clear(): OfProperty;
}

/** An object: named properties plus adjacencies to relations. */
export interface OfObject {
  /** Calls `callback` once for each property that is present. */
  properties(callback: Callback<OfProperty>): OfObject;
  has(name: string): boolean;
  /** Calls `callback` with the named property, present or not. */
  property(name: string, callback: Callback<OfProperty>): OfObject;
  clear(name: string): OfObject;
  /** Calls `callback` once for each adjacency declared by the object's schema. */
  adjacencies(callback: Callback<OfAdjacency>): OfObject;
  adjacency(name: string, callback: Callback<OfAdjacency>): OfObject;
  /** Called by a value object's `accept`, before anything else, with the value object itself, so that a visitor can
   * tell which object it is given (to write its symbol, or to link to it). */
  identify(value: Visitable): OfObject;
  /** Calls `callback` with the properties no schema declares, a mutable map from name to plain value: a reader adds
   * those it holds, and a builder's are those it builds with. */
  undeclared(callback: (held: Map<string, unknown>) => unknown): OfObject;
}

/** The entries of one relation seen from one object, which fills its own link (`me`). */
export interface OfAdjacency {
  /** Name of the adjacency on the object, e.g. 'addresses'. */
  name(): string;
  /** Name of the link this object fills. */
  me(): string;
  entries(callback: Callback<OfEntry>): OfAdjacency;
  /** Adds a new entry with this object's own link already filled, after `callback` fills in the rest. Adding an
   * entry equal to an existing one is elided. */
  add(callback: Callback<OfEntry>): OfAdjacency;
  remove(entry: OfEntry): OfAdjacency;
}

/** One relation entry: its links and properties. */
export interface OfEntry {
  links(callback: Callback<OfLink>): OfEntry;
  link(name: string, callback: Callback<OfLink>): OfEntry;
  /** Calls `callback` once for each property that is present. */
  properties(callback: Callback<OfProperty>): OfEntry;
  has(name: string): boolean;
  /** Calls `callback` with the named property, present or not. */
  property(name: string, callback: Callback<OfProperty>): OfEntry;
  clear(name: string): OfEntry;
  /** Calls `callback` with the properties no schema declares, a mutable map from name to plain value: a reader adds
   * those it holds, and a builder's are those it builds with. */
  undeclared(callback: (held: Map<string, unknown>) => unknown): OfEntry;
}

/** One named link of an entry. */
export interface OfLink {
  name(): string;
  /** Calls `callback` with the linked object. */
  target(callback: Callback<Visitable>): OfLink;
  set(target: Visitable): OfLink;
}

/** All entries of a relation. Internal to implementations; no relation builder is exposed to callers. */
export interface OfRelation {
  /** Calls `callback` once with each link name. */
  links(callback: (name: string) => unknown): OfRelation;
  entries(callback: Callback<OfEntry>): OfRelation;
}

/** A union value: an object whose properties are the union's branches, by name, and which holds exactly one of them.
 * Writing a branch clears any other. */
export interface OfUnion {
  /** Calls `callback` for the branch that is present, if any. */
  properties(callback: Callback<OfProperty>): OfUnion;
  has(name: string): boolean;
  /** Calls `callback` with the named branch, present or not. */
  property(name: string, callback: Callback<OfProperty>): OfUnion;
  clear(name: string): OfUnion;
  /** Calls `callback` with the properties no schema declares, a mutable map from name to plain value: a reader adds
   * those it holds, and a builder's are those it builds with. */
  undeclared(callback: (held: Map<string, unknown>) => unknown): OfUnion;
}

/** An intersection value: an object whose properties are the intersection's parts, by name, and which holds every one
 * of them. */
export interface OfIntersection {
  /** Calls `callback` once for each part that is present. */
  properties(callback: Callback<OfProperty>): OfIntersection;
  has(name: string): boolean;
  /** Calls `callback` with the named part, present or not. */
  property(name: string, callback: Callback<OfProperty>): OfIntersection;
  clear(name: string): OfIntersection;
  /** Calls `callback` with the properties no schema declares, a mutable map from name to plain value: a reader adds
   * those it holds, and a builder's are those it builds with. */
  undeclared(callback: (held: Map<string, unknown>) => unknown): OfIntersection;
}

/** A list: its items, in order, each a value of the list's item schema. An item written with no value is left out.
 * Items are addressed by position (`item`, `remove`) and by key (`pairs`, `at`, `put`, `discard`): a positional list's
 * keys are its positions from its extent's minimum, and a keyed list's are values of its key schema, each written
 * through a `Visitors.OfAny` callback. */
export interface OfIndexed {
  /** Calls `callback` once for each item, in order. */
  items(callback: Callback<OfAny>): OfIndexed;
  /** Calls `callback` with the item at `index`; raises LookupError for an index the list does not have. */
  item(index: number, callback: Callback<OfAny>): OfIndexed;
  /** Appends the item `callback` writes. */
  append(callback: Callback<OfAny>): OfIndexed;
  /** Removes the item at `index`; raises LookupError for an index the list does not have. */
  remove(index: number): OfIndexed;
  /** Removes every item. */
  clear(): OfIndexed;
  /** Calls `callback` once for each item, in order, with its key and value. */
  pairs(callback: Callback<OfItem>): OfIndexed;
  /** Calls `callback` with the value of the item whose key `key` writes; throws LookupError when there is none. */
  at(key: Callback<OfAny>, callback: Callback<OfAny>): OfIndexed;
  /** Writes, through `value`, the value of the item whose key `key` writes, adding the item when there is none: a
   * positional list appends at its next key. A keyed list takes `put`, and throws TypeError on `append`. */
  put(key: Callback<OfAny>, value: Callback<OfAny>): OfIndexed;
  /** Removes the item whose key `key` writes; throws LookupError when there is none. */
  discard(key: Callback<OfAny>): OfIndexed;
}

/** One item of a list, seen through `OfIndexed.pairs`: its key, read-only, and its value. */
export interface OfItem {
  key(callback: Callback<OfAny>): OfItem;
  value(callback: Callback<OfAny>): OfItem;
}

/** An in-memory object that can be visited, e.g. a proxy. It is not a visitor itself. */
export interface Visitable {
  /** In-memory identity, stable for the object's lifetime. Serializers map it 1:1 to a transaction symbol. */
  identity(): unknown;
  /** Registered name of the object's schema, carried by serialized references to a reference object; '' for a value
   * object whose schema is not registered. */
  schema_name(): string;
  /** The object that owns this value object, or null for a reference object. */
  owner(): Visitable | null;
  /** Writes this object's properties and adjacency entries into `visitor`, then, if it holds any, the properties no
   * schema declares (`OfObject.undeclared`). */
  accept(visitor: OfObject): void;
}

/** Method names each protocol declares, for runtime conformance checks (TypeScript interfaces vanish at runtime). */
export const PROTOCOL_METHODS = {
  OfAny: ["as_native", "as_object", "as_union", "as_intersection", "as_indexed"],
  OfNative: ["has", "get", "set", "clear"],
  OfProperty: ["name", "has", "value", "clear"],
  OfObject: ["properties", "has", "property", "clear", "adjacencies", "adjacency", "identify", "undeclared"],
  OfAdjacency: ["name", "me", "entries", "add", "remove"],
  OfEntry: ["links", "link", "properties", "has", "property", "clear", "undeclared"],
  OfLink: ["name", "target", "set"],
  OfRelation: ["links", "entries"],
  OfUnion: ["properties", "has", "property", "clear", "undeclared"],
  OfIntersection: ["properties", "has", "property", "clear", "undeclared"],
  OfIndexed: ["items", "item", "append", "remove", "clear", "pairs", "at", "put", "discard"],
  OfItem: ["key", "value"],
  Visitable: ["identity", "schema_name", "owner", "accept"],
} as const satisfies Record<string, readonly string[]>;

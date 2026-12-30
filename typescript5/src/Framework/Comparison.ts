/**
 * Comparison: compares values under their schema, as [CAP-111: equality and ordering defined by the schema](mbse:mbse-basis/docs/capabilities/CAP-111.md) defines.
 *
 * For each schema element `OfX`, `new Comparison.OfX(schema, value)` holds a value read through the visitor protocol
 * (`Readers.OfX`), or a scalar. `a.compare(b)` compares two and returns -1, 0 or 1 when `a` is less than, equal to or
 * greater than `b`, and `null` when they are incomparable.
 *
 * - Absent compares equal to absent; absent and present are incomparable. So do values under different schemas.
 * - `OfScalar`: a value must have exactly the schema's host type. `int`, `float`, `str` and `bytes` are ordered:
 *   strings by code point, bytes lexicographically, floats by value with `-0.0` before `0.0`. NaNs equal each other
 *   and are incomparable with other floats. Booleans are equal or incomparable.
 * - `OfObject`: equal when every property its schema declares is absent in both or equal in both; otherwise
 *   incomparable. A value object held is compared by its own schema, which may refine the one declared: two of
 *   different schemas are incomparable. A value object compares deeply: its adjacencies participate too, and so do
 *   those of the value objects it holds; a reference object's own adjacencies do not.
 * - `OfProperty` and `OfAny` compare their values; values of different kinds are incomparable.
 * - `OfUnion`: equal when both hold the same branch with equal values; otherwise incomparable.
 * - `OfIntersection`: equal when every part is absent in both or equal in both; otherwise incomparable.
 * - `OfContainer`: equal when both hold elements at the same indices, each equal; otherwise incomparable. Containers
 *   with different index schemas, or different element schemas, are incomparable.
 * - `OfLink`: equal when both link the same object, by identity: a link targets a reference object; otherwise
 *   incomparable.
 * - `OfEntry`: equal when every link and property is equal; otherwise incomparable.
 * - `OfAdjacency`: seen from one object (whose own link is implied), the entries of a relation with a `unique` clause
 *   form a set, and two adjacencies are equal when both hold equal entries; an open relation's are a list, and two are
 *   equal when their entries are, in order. Otherwise incomparable.
 *
 * A comparison halts on a parameter reference standing in the place of a value, on either side, and gives `null`: it
 * does not decide what the parameter's value would give ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided)). A
 * value of `References.OfParameter` held where that schema is declared is a value like any other, and compares as one.
 */

/* eslint-disable @typescript-eslint/no-explicit-any */

import { _admits, _innerOf, _internals, _key_of, _parameter_in } from "./Proxies.js";
import type * as Readers from "./Readers.js";
import { compareStrings, tokenName, TYPE_NAME, typeName } from "./Repr.js";
import * as Schemas from "./Schemas.js";
import type { Scalar } from "./Visitors.js";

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

/** Compares two values of the same scalar. */
function compareScalars(a: Scalar, b: Scalar): Result {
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

// --- Reading values through their visitors ---

/** What a read gives where a parameter reference stands in the place of the value: the comparison halts (CAP-312). */
const HALTED = Symbol("halted");

/** Whether a `Visitors.OfAny` holds a parameter reference in the place of a value of `schema`. */
function parameter(read: any, schema: unknown): boolean {
  const found: any[] = [];
  read.as_parameter((p: any) => {
    if (p.as_schema() !== null) found.push(p);
    return p;
  });
  return found.length > 0 && !_admits(schema, found[0].as_schema());
}

/** The scalar a property's visitor holds, or null. */
function readScalar(read: any): any {
  const found: unknown[] = [];
  read.as_scalar((s: any) => found.push(s.get())); // a callback is always called
  return found[0];
}

/** The `Visitors.OfAny` method that reads a value of `schema`, a value object, union, intersection or container. */
function selecting(schema: unknown): string {
  return schema instanceof Schemas.OfUnion.Data ? "as_union" : schema instanceof Schemas.OfIntersection.Data ? "as_intersection"
    : schema instanceof Schemas.OfContainer.Data ? "as_container" : "as_object";
}

/** The value of any schema a `Visitors.OfAny` holds: a scalar, a visitor of its own kind, or null. */
function anyOf(read: any): any {
  const found: any[] = [];
  read.as_scalar((s: any) => {
    if (s.get() !== null) found.push(s.get());
    return s;
  });
  for (const select of ["as_object", "as_union", "as_intersection", "as_container"]) {
    read[select]((v: any) => {
      if (v.as_schema() !== null) found.push(v);
      return v;
    });
  }
  return found.length > 0 ? found[0] : null;
}

/** The schema a value of any schema has: a scalar's, or its visitor's schema. */
function own(value: any): any {
  const host = Schemas.hostOf(value);
  return host !== null ? new Schemas.OfScalar.Data(host) : value.as_schema();
}

/** The value object, union value or intersection value a property's visitor holds, as its own visitor; null when
 * absent. An empty visitor has no identity. */
function readHeld(read: any, schema: unknown): any {
  const found: any[] = [];
  if (schema instanceof Schemas.OfAny.Value) {
    read.as_value((a: any) => found.push(anyOf(a)));
    return found[0];
  }
  read.as_value((a: any) => a[selecting(schema)]((v: any) => found.push(v)));
  return found.length > 0 && found[0].as_schema() !== null ? found[0] : null; // a visitor of nothing has no schema
}

/** A property's value, read through its visitor: a scalar, a visitor, or null; `HALTED` for a parameter reference in
 * its place. */
function readProperty(read: any, schema: unknown): any {
  const standing: boolean[] = [];
  read.as_value((a: any) => standing.push(parameter(a, schema)));
  if (standing[0]) return HALTED;
  const held = schema;
  return held instanceof Schemas.OfScalar.Data || held === null ? readScalar(read) : readHeld(read, held);
}

/** A union's branch's or an intersection's part's value, read through its visitor of its schema's kind; `HALTED` where
 * a parameter reference stands in its place, whose visitor is an empty one holding it. */
function readMember(read: any, schema: unknown): any {
  if (_innerOf(read) instanceof _internals._Empty && parameter(read, schema)) return HALTED;
  if (schema instanceof Schemas.OfScalar.Data) return read.get();
  return read.as_schema() !== null ? read : null;
}

/** A container's element, read through its `Visitors.OfAny`: a scalar or a visitor; an element present holds one.
 * `HALTED` for a parameter reference in its place. */
function readElement(read: any, schema: unknown): any {
  if (parameter(read, schema)) return HALTED;
  const held = schema;
  const found: unknown[] = [];
  if (held instanceof Schemas.OfScalar.Data || held === null) read.as_scalar((s: any) => found.push(s.get()));
  else if (held instanceof Schemas.OfAny.Value) return anyOf(read);
  else read[selecting(held)]((v: any) => found.push(v));
  return found[0];
}

// --- Comparing ---

/** Whether two schemas are one: scalars by value, other schemas by identity, through applications. */
function sameType(a: unknown, b: unknown): boolean {
  const x = a;
  const y = b;
  return x instanceof Schemas.OfScalar.Data ? x.equals(y) : x === y;
}

/** Compares two values of `schema`, each a scalar, a visitor, or null for absent. */
function compareValues(schema: unknown, a: any, b: any): Result {
  if (a === HALTED || b === HALTED) return null; // a parameter reference on either side (CAP-312)
  if (a === null || a === undefined || b === null || b === undefined) {
    return (a === null || a === undefined) && (b === null || b === undefined) ? 0 : null;
  }
  const held = schema;
  if (held instanceof Schemas.OfScalar.Data) return typeName(a) !== typeName(b) ? null : compareScalars(a, b);
  if (held instanceof Schemas.OfObject.Data) { // each by its own schema, a refinement's value too
    return a.as_schema() === b.as_schema() ? objects(a.as_schema(), a, b, true) : null;
  }
  if (held instanceof Schemas.OfContainer.Data) return containers(held, a, b);
  if (held instanceof Schemas.OfAny.Value) return sameType(own(a), own(b)) ? compareValues(own(a), a, b) : null; // under one schema only
  const record = held as Schemas.OfUnion.Data | Schemas.OfIntersection.Data;
  return allEqual([...record.properties].map(([name, m]) => compareValues(m.schema, readMember(a[name], m.schema), readMember(b[name], m.schema))));
}

/** Whether two indices of one index schema are one: scalars, or arrays of them, equal; value objects equal. */
function sameIndex(schema: unknown, a: any, b: any): boolean {
  if (Array.isArray(a)) return a.every((x, i) => compareScalars(x, b[i]) === 0);
  if (schema instanceof Schemas.OfScalar.Data) return compareScalars(a, b) === 0;
  return compareValues(schema, a, b) === 0;
}

/** Two containers of `schema`: equal when they hold elements at the same indices, each equal. */
function containers(schema: Schemas.OfContainer.Data, a: any, b: any): Result {
  const mine: [unknown, any][] = [];
  const theirs: [unknown, any][] = [];
  a.as_entries((it: Iterator<[unknown, any]>) => mine.push(...{ [Symbol.iterator]: () => it }));
  b.as_entries((it: Iterator<[unknown, any]>) => theirs.push(...{ [Symbol.iterator]: () => it }));
  if (mine.length !== theirs.length) return null;
  return allEqual(mine.map(([index, e]) => {
    const other = theirs.find(([i]) => sameIndex(schema.index, index, i));
    return other === undefined ? null
      : compareValues(schema.element, readElement(e, schema.element), readElement(other[1], schema.element));
  }));
}

/** Two objects of `schema`: their properties, and with `deep`, their entries. */
function objects(schema: Schemas.OfObject.Data, a: any, b: any, deep: boolean): Result {
  const results = [...schema.properties].map(([name, prop]) =>
    compareValues(prop.schema, readProperty(a[name], prop.schema), readProperty(b[name], prop.schema)));
  if (deep) {
    for (const [name, adjacency] of schema.adjacencies) results.push(adjacencies(adjacency, [...a[name]], [...b[name]]));
  }
  return allEqual(results);
}

function adjacencies(adjacency: Schemas.OfAdjacency.Data, a: any[], b: any[]): Result {
  if (a.length !== b.length) return null;
  if ((adjacency.relation as Schemas.OfRelation.Data).open) return allEqual(a.map((e, i) => entries(adjacency, e, b[i])));
  return allEqual(a.map((e) => (b.some((o) => entries(adjacency, e, o) === 0) ? 0 : null)));
}

function entries(adjacency: Schemas.OfAdjacency.Data, a: any, b: any): Result {
  const relation = adjacency.relation as Schemas.OfRelation.Data;
  const links = [...relation.entry.links.keys()].filter((name) => name !== adjacency.me).map((name) => compareLinks(a[name], b[name]));
  const values = [...relation.entry.properties].map(([name, prop]) =>
    compareValues(prop.schema, readProperty(a[name], prop.schema), readProperty(b[name], prop.schema)));
  return allEqual([...links, ...values]);
}

/** What a link read through a builder's entry links, a schema builder's (`Builders`' `_Link`), which an extension's
 * relation's entries have ([CAP-117: extension adjacencies to any relation](mbse:mbse-basis/docs/capabilities/CAP-117.md)): its target; any other, as it is. */
function linked(link: any): any {
  const inner = link === null || link === undefined ? null : _innerOf(link);
  return inner !== null && inner[TYPE_NAME] === "_Link" ? inner._target() : link;
}

/** Links compare by their targets' identities, each unique within its schema: a link targets a reference object, never
 * a value object. A parameter reference in the place of either halts the comparison (CAP-312). */
function compareLinks(a: any, b: any): Result {
  if (_parameter_in(a) !== null || _parameter_in(b) !== null) return null;
  [a, b] = [linked(a), linked(b)];
  const x = a === null || a === undefined ? null : _key_of(a);
  const y = b === null || b === undefined ? null : _key_of(b);
  if (x === null || y === null) return x === null && y === null ? 0 : null;
  return x === y && a.as_schema() === b.as_schema() ? 0 : null;
}

/** A scalar value, which must have exactly the schema's host type; null for absent. */
/** The schema of what `read` reads, before `compare` reads it; null for absent. */
function schemaOf(read: { as_schema(): unknown } | null): unknown {
  return read === null ? null : read.as_schema();
}

export class OfScalar {
  readonly #value: Scalar | null;

  constructor(private readonly schema: Schemas.OfScalar.Data, value: Scalar | null = null) {
    const host = schema.host();
    if (value !== null && !Schemas.isScalarOf(host, value)) throw new TypeError(`expected ${tokenName(host)}, got ${typeName(value)}`);
    this.#value = value;
  }

  compare(other: OfScalar): Result {
    Schemas._ready(this.schema, other.schema); // their schemas' specs run first
    if (this.#value === null || other.#value === null) return this.#value === null && other.#value === null ? 0 : null;
    if (this.schema.type !== other.schema.type) return null;
    return compareScalars(this.#value, other.#value);
  }
}

/** A value of any kind: a scalar, a value's visitor, or null for absent. */
export class OfAny {
  constructor(private readonly schema: Schemas.OfAny.Data, private readonly value: unknown = null) {}

  compare(other: OfAny): Result {
    Schemas._ready(this.schema, other.schema); // their schemas' specs run first
    if (!sameType(this.schema, other.schema)) return null;
    return compareValues(this.schema, this.value, other.value);
  }
}

/** One property's value, read through its visitor (`Readers.OfProperty`); null for absent. */
export class OfProperty {
  constructor(private readonly read: Readers.OfProperty | null = null) {}

  compare(other: OfProperty): Result {
    Schemas._ready(schemaOf(this.read), schemaOf(other.read)); // their schemas' specs run first
    if (this.read === null || other.read === null) return this.read === null && other.read === null ? 0 : null;
    const schema = this.read.as_schema().schema;
    if (!sameType(schema, other.read.as_schema().schema)) return null;
    return compareValues(schema, readProperty(this.read, schema), readProperty(other.read, schema));
  }
}

/** An object read through its visitor (`Readers.OfObject`). A value object (`{ value: true }`) compares its adjacencies
 * too; a reference object's own adjacencies do not. Without an instance, an object with nothing set. */
export class OfObject {
  private readonly value: boolean;

  constructor(private readonly schema: Schemas.OfObject.Data, private readonly instance: Readers.OfObject | null = null,
    options: { value?: boolean } = {}) {
    this.value = options.value ?? false;
  }

  compare(other: OfObject): Result {
    Schemas._ready(this.schema, other.schema); // their schemas' specs run first
    if (this.schema !== other.schema) return null;
    if (this.instance === null || other.instance === null) return this.instance === null && other.instance === null ? 0 : null;
    return objects(this.schema, this.instance, other.instance, this.value);
  }
}

/** A union value read through its visitor; null for absent. */
export class OfUnion {
  constructor(private readonly schema: Schemas.OfUnion.Data | Schemas.OfIntersection.Data,
    private readonly value: Readers.OfUnion | Readers.OfIntersection | null = null) {}

  compare(other: OfUnion): Result {
    Schemas._ready(this.schema, other.schema); // their schemas' specs run first
    if (this.schema !== other.schema) return null;
    return compareValues(this.schema, this.value, other.value);
  }
}

/** An intersection value read through its visitor; null for absent. */
export class OfIntersection extends OfUnion {}

/** A container read through its visitor (`Readers.OfContainer`); null for absent. Containers of different index schemas,
 * or of different element schemas, are incomparable. */
export class OfContainer {
  constructor(private readonly schema: Schemas.OfContainer.Data, private readonly value: Readers.OfContainer | null = null) {}

  compare(other: OfContainer): Result {
    Schemas._ready(this.schema, other.schema); // their schemas' specs run first
    if (!sameType(this.schema.index, other.schema.index) || !sameType(this.schema.element, other.schema.element)) return null;
    return compareValues(this.schema, this.value, other.value);
  }
}

/** An adjacency's entries, read through its visitor (`Readers.OfAdjacency`). */
export class OfAdjacency {
  constructor(private readonly read: Readers.OfAdjacency) {}

  compare(other: OfAdjacency): Result {
    Schemas._ready(this.read.as_schema(), other.read.as_schema()); // their schemas' specs run first
    const mine = this.read.as_schema();
    const theirs = other.read.as_schema();
    if (mine.relation !== theirs.relation || mine.me !== theirs.me) return null;
    return adjacencies(mine, [...this.read], [...other.read]);
  }
}

/** One entry of an adjacency, read through its visitor (`Readers.OfEntry`), seen from the adjacency's end. */
export class OfEntry {
  constructor(private readonly adjacency: Schemas.OfAdjacency.Data, private readonly read: Readers.OfEntry) {}

  compare(other: OfEntry): Result {
    Schemas._ready(this.adjacency, other.adjacency); // their schemas' specs run first
    if (this.adjacency.relation !== other.adjacency.relation || this.adjacency.me !== other.adjacency.me) return null;
    return entries(this.adjacency, this.read, other.read);
  }
}

/** The object a link targets, read through its visitor; null when not set. */
export class OfLink {
  constructor(private readonly target: Readers.OfObject | null = null) {}

  compare(other: OfLink): Result {
    return compareLinks(this.target, other.target);
  }
}

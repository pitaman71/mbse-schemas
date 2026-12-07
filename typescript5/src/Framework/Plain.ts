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
 * A reference object is written as a document (`ToPlain(store).OfObject`, `.Reachable`): one transaction, whose upsert's
 * symbols are the objects the document holds, numbered in the order it meets them, the root `"0"`; what it does not hold
 * is referred to by its path. Reading one executes it, within the open transaction, and gives its root. A
 * store is written as its snapshot (`ToPlain(store).Snapshot()`): two transactions, its schemas, then its data, which
 * `FromPlain(store).Snapshot` executes in order. A transaction's expression is written nested
 * (`ToPlain(store).Transaction`). See [CAP-129: journals replayed by execution](mbse:mbse-basis/docs/capabilities/CAP-129.md), [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md) and [CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md).
 *
 * The serializers read values through the visitor protocol (`Readers.OfObject`), and decoding writes them through a
 * store's builders (`Visitors.OfObject`).
 *
 * A standalone value, of a value object, union, intersection, container or `OfAny` schema, is written by
 * `ToPlain(store)(schema, value)` as a property holding it writes it, and read back by `FromPlain(store)(schema, plain)`
 * through the store's builder of its schema, which the store registers (`.Value` is the per-kind form).
 *
 * A value object (a property whose schema is an `OfObject`) is written nested, as a mapping of its properties.
 * Union and intersection values are written the same way, with the union's branches or the intersection's parts as
 * the properties: a union value `{"phone": {"number": "+44"}}` holds exactly one branch, and an intersection value
 * `{"stamp": {...}, "audit": {...}}` each of its parts.
 *
 * A parameter reference (`References.OfParameter`) held in the place of a value of a schema that does not admit one as
 * such is written marked with its schema, `{"$schema": "References.OfParameter", "name": n}`, and read back the same,
 * wherever it stands: a property, a container's element, a union's branch or an intersection's part
 * ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided)). In the place of an object a link links, a link set refers to it so, beside a symbol or
 * a path: `{"reference": {"$schema": "References.OfParameter", "name": n}}`.
 *
 * A schema object's reference (`References.OfSchema`) is written and read as the `References.OfObject` it refines, and
 * its path is a schema object's, from the root module, `"."`: writing one whose path is not refuses it, a `ValueError`,
 * and reading one refuses it, a `DecodeError` ([CAP-320: schema and value references](mbse:mbse-basis/docs/capabilities/README.md#CAP-320)).
 */

/* eslint-disable @typescript-eslint/no-explicit-any */

import * as Builders from "./Builders.js";
import * as Changes from "./Changes.js";
import { DecodeError, NotImplementedError, path, ValueError } from "./Errors.js";
import * as Json from "./JSON.js";
import * as Paths from "./Paths.js";
import * as Proxies from "./Proxies.js";
import type * as Readers from "./Readers.js";
import { compareStrings, repr, sortedStrings, typeName } from "./Repr.js";
import * as Schemas from "./Schemas.js";
import * as Transactions from "./Transactions.js";
import type * as Visitors from "./Visitors.js";
import type { Scalar } from "./Visitors.js";

export type PlainData = null | boolean | bigint | number | string | PlainData[] | PlainMap;
export type PlainMap = Map<string, PlainData>;

export const SCHEMA = "$schema";
export const REFERENCE = "References.OfObject";
export const SCHEMA_REFERENCE = "References.OfSchema";
/** The singleton a schema object's path starts from, the root module: the path that a schema object's reference, a
 * `References.OfSchema`, holds starts from it, and its writing and reading refuse any other ([CAP-320: schema and value
 * references](mbse:mbse-basis/docs/capabilities/README.md#CAP-320)). */
export const ROOT = ".";
export const ID = "$id";
export const PAYLOAD = "Mutations.Payload";

/** What the value being written or read is within, where a schema around it says what a payload in it is
 * (`Changes._within`): a value of `Mutations.Payload`, a value of any schema, is then written bare by the schema it is
 * interpreted by, the property's whose value it is, as a recorded spec writes it, and read back by that schema; null
 * elsewhere, where a payload is written tagged with its schema, as any value of an unrestricted `OfAny` is. */
let AT: any = null;

/** Writes or reads what is within `at` (`AT`). */
function within<T>(at: any, run: () => T): T {
  const outer = AT;
  AT = at;
  try {
    return run();
  } finally {
    AT = outer;
  }
}

/** What a member of a value of `schema` is within (`AT`), given those written or read before it. */
function memberAt(store: any, schema: any, member: string, siblings: PlainMap): any {
  return Changes._within(store, schema, AT, member, siblings);
}

/** What an element of the container being written or read, at `index`, is within (`AT`). */
function elementAt(index: unknown): any {
  return AT === null ? null : AT.element(index);
}

/** The schema a payload being written or read here is interpreted by (`AT`); null where none says. */
function payload(): any {
  return AT === null ? null : AT.payload;
}

// --- A pattern's spec, read and written within its symbols' schemas (`AT`) ---

/** What a part of a pattern's spec is within ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)): a reader and a writer track, as
 * context, the schema of the object each clause is of, and so the schema of the property each payload is given to
 * ([PRI-025: never guess the schema](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-025), [PRI-026: serialization through the visitor protocol](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-026)). Where it says nothing, a payload is tagged with its schema. */
class InSpec {
  payload: any = null;

  element(_index: unknown): any {
    return this;
  }
}

/** A pattern's spec: its items, each by symbol, each symbol's clauses of the object it binds, of `schemas`' schema by
 * symbol; none where the symbol's schema is not known. */
class Spec extends InSpec {
  constructor(readonly store: any, readonly schemas: Map<string, any>) {
    super();
  }

  override element(_index: unknown): any {
    return new Item(this.store, this.schemas);
  }
}

class Item extends Spec {
  override element(index: unknown): any {
    const schema = this.schemas.get(index as string);
    return schema === undefined ? null : new Clauses(this.store, schema);
  }
}

/** The clauses of an object of `schema`, `Mutations.OfObject`s: a property's verbs within its schema, an adjacency's
 * within its relation's entries. */
class Clauses extends InSpec {
  constructor(readonly store: any, readonly schema: any) {
    super();
  }

  member(schema: string, member: string, siblings: PlainMap): any {
    if (schema === "Mutations.OfObject") return this;
    if (schema === "Mutations.OfObject.AsProperty" && member === "mutations") {
      return new Verbs(this.schema.properties.get(siblings.get("name")).schema);
    }
    if (schema === "Mutations.OfObject.AsAdjacency" && member === "mutations") {
      return new Entries(this.store, this.schema.adjacencies.get(siblings.get("name")).relation);
    }
    return null;
  }
}

/** A property's verbs: the value a `set` gives, a payload of the property's schema. */
class Verbs extends InSpec {
  constructor(readonly schema: any) {
    super();
  }

  member(schema: string, member: string, _siblings: PlainMap): any {
    if (schema === "Mutations.OfProperty") return this;
    if (schema === "Mutations.OfProperty.Set" && member === "value") return new Payload(this.schema);
    return null;
  }
}

class Payload extends InSpec {
  constructor(schema: any) {
    super();
    this.payload = Proxies._deref(schema);
  }
}

const ENTRY_PARTS = new Set(["Mutations.OfAdjacency", "Mutations.OfAdjacency.Insert", "Mutations.OfAdjacency.Remove",
  "Mutations.OfEntry", "Mutations.OfEntry.Member"]);

/** An adjacency's verbs, within its relation's entries: an entry's properties' verbs within their schemas, and the
 * objects its links define within theirs. */
class Entries extends InSpec {
  constructor(readonly store: any, readonly relation: any) {
    super();
  }

  member(schema: string, member: string, siblings: PlainMap): any {
    if (ENTRY_PARTS.has(schema)) return this;
    if (schema === "Mutations.OfEntry.AsProperty" && member === "mutations") {
      return new Verbs(this.relation.entry.properties.get(siblings.get("name")).schema);
    }
    if (schema === "Mutations.OfEntry.AsLink" && member === "mutations") return new Defined(this.store);
    return null;
  }
}

/** A link's verbs: the object a `set` defines where it links it, within its schema, which its `schema` names. */
class Defined extends InSpec {
  constructor(readonly store: any) {
    super();
  }

  member(schema: string, member: string, siblings: PlainMap): any {
    if (schema === "Mutations.OfLink" || schema === "Mutations.OfLink.Set") return this;
    if (schema === "Mutations.OfObject.Def" && member === "mutations") {
      return new Clauses(this.store, this.store.registered(siblings.get("schema")));
    }
    return null;
  }
}

// --- A spec's clauses, written through the `Mutations` builders ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)) ---
// Each writer is given the visitor of the element it writes, a value of the union or the object it is of, and writes it
// through its builder: a clause, a `Mutations.OfObject`; an entry, a `Mutations.OfEntry`; a link set, a
// `Mutations.OfLink.Set`.

export type Writer = (visitor: any) => unknown;

/** Writes, through a container's visitor, each writer's element after those it holds. */
function fill(writers: Writer[]): Writer {
  return (container: any) => {
    for (const writer of writers) writer(container.at(BigInt(container.length)));
    return container;
  };
}

/** Writes each writer's element after those a container member, a property's visitor, holds. */
export function _append(member: any, writers: Writer[]): unknown {
  return member.as_value((a: any) => a.as_container(fill(writers)));
}

/** A list of one verb, the union value `writer` writes, given to a clause's `mutations`. */
function verbsOf(writer: Writer): Writer {
  return (m: any) => _append(m, [(e: any) => e.as_union(writer)]);
}

/** A verb setting a property to `value` as a payload; null, clearing it. */
function setOrClear(value: unknown): Writer {
  return value !== null ? (v: any) => v.set((s: any) => s.value(value)) : (v: any) => v.clear((c: any) => c);
}

/** A clause setting an object's property `name` to `value`, a value carrying its schema or a scalar, as a payload; null,
 * clearing it. */
export function _clause_property(name: string, value: unknown): Writer {
  return (e: any) => e.as_union((u: any) => u.as_property((p: any) => p.name(name).mutations(verbsOf(setOrClear(value)))));
}

/** A clause inserting into an object's adjacency `name` the entries `entries` write, or removing those that agree with
 * them, or clearing it (`verb`). */
export function _clause_adjacency(name: string, verb: string, entries: Writer[]): Writer {
  const given = (v: any): unknown => verb === "clear" ? v.clear((c: any) => c) : v[verb]((g: any) => _append(g.entries, entries));
  return (e: any) => e.as_union((u: any) => u.as_adjacency((a: any) => a.name(name).mutations(verbsOf(given))));
}

/** An entry a clause inserts or removes, its links' and its properties' mutations each a part's. */
export function _entry_of(parts: Writer[]): Writer {
  return (e: any) => e.as_object((o: any) => _append(o.mutations, parts));
}

/** An entry's link `name` set to what `target` writes in a `Mutations.OfLink.Set`. */
export function _part_link(name: string, target: Writer): Writer {
  return (e: any) => e.as_union((u: any) => u.as_link((l: any) => l.name(name).mutations(verbsOf((v: any) => v.set(target)))));
}

/** An entry's property `name` set to `value`, as a payload; null, cleared. */
export function _part_property(name: string, value: unknown): Writer {
  return (e: any) => e.as_union((u: any) => u.as_property((p: any) => p.name(name).mutations(verbsOf(setOrClear(value)))));
}

/** A link set to the object a symbol binds. */
export function _to_symbol(symbol: string): Writer {
  return (s: any) => s.reference((r: any) => r.symbol(symbol));
}

/** A link set to the object at a path, a `Paths.OfRoot` value. */
export function _to_path(path: unknown): Writer {
  return (s: any) => s.reference((r: any) => r.path(path));
}

/** A link set to a parameter reference standing in an object's place (CAP-312). */
export function _to_parameter(parameter: unknown): Writer {
  return (s: any) => s.reference(parameter);
}

/** A link set to an object defined where it is linked: its schema's registered name and its own clauses. */
export function _to_definition(schema: string, clauses: Writer[]): Writer {
  return (s: any) => s.def((d: any) => _append(d.schema(schema).mutations, clauses));
}

/** An item of a pattern's spec, a `Mutations.OfPattern`: for each symbol, the clauses of the object it binds. */
export function _spec_item(clauses: [string, Writer[]][]): Writer {
  return (element: any) => element.as_container((by: any) => {
    for (const [symbol, writers] of clauses) by.at(symbol).as_container(fill(writers));
  });
}

/** A pattern's spec, a value built through its builders, its items those `items` write. */
export function _spec_of(store: any, items: Writer[]): any {
  const builder = Proxies._standalone(specSchema(store), null, store);
  for (const item of items) item(builder.at(BigInt(builder.length)));
  return builder.create();
}

/** The value `read`, a `Visitors.OfAny`, holds as a value of `schema`, as a payload is given: a scalar, or a value
 * carrying its schema, a parameter reference standing in its place among them; a container a schema object holds, which
 * is host data, built through a builder of its schema, each element so. Null where it holds none. */
export function _held(store: any, read: any, schema: any): unknown {
  const found: any[] = [];
  read.as_parameter((p: any) => {
    if (present(p)) found.push(p);
  });
  if (found.length > 0) return Proxies._durable(found[0]);
  schema = Proxies._deref(schema);
  if (schema instanceof Schemas.OfScalar.Data) {
    read.as_scalar((v: any) => {
      found.push(v.get());
    });
    return found[0] ?? null;
  }
  const kinds: [Function, string][] = [[Schemas.OfContainer.Data, "as_container"], [Schemas.OfObject.Data, "as_object"],
    [Schemas.OfUnion.Data, "as_union"], [Schemas.OfIntersection.Data, "as_intersection"]];
  let selects: string[];
  if (schema instanceof Schemas.OfAny.Value) {
    read.as_scalar((v: any) => {
      if (v.get() !== null) found.push(v.get());
    });
    selects = kinds.map(([, select]) => select);
  } else selects = kinds.filter(([kind]) => schema instanceof kind).map(([, select]) => select);
  for (const select of selects) {
    read[select]((v: any) => {
      if (present(v)) found.push(v);
    });
  }
  if (found.length === 0) return null;
  const held = Proxies._durable(found[0]);
  if (!(schema instanceof Schemas.OfContainer.Data) || Proxies._isContaining(held)) return held;
  const builder = Proxies._standalone(schema, null, store); // a schema object's container: host data
  const pairs: [unknown, any][] = [];
  found[0].as_entries((entries: Iterable<[unknown, any]>) => {
    pairs.push(...entries);
  });
  for (const [index, element] of pairs) builder.at(index).write(_held(store, element, schema.element)); // each present: a schema object's containers hold no absent element
  return builder.create();
}

/** A value as plain data, as a property of `schema` holding it writes it: a scalar, a value carrying its schema, or a
 * parameter reference standing in its place, marked where `schema` does not admit one. */
export function _plain_of(store: any, schema: unknown, value: unknown): PlainData {
  return anyValue(new Held(value), schema, _names(store))[1];
}

/** The value a property holds, read through its visitor, as a payload is given (`_held`). */
export function _held_by(store: any, read: any, schema: any): unknown {
  const found: unknown[] = [];
  read.as_value((a: any) => {
    found.push(_held(store, a, schema));
  });
  return found[0];
}

/** The schema of the object each of a pattern's symbols binds, by which its clauses are read and written: its own, or
 * that of the object its reference designates; a symbol whose schema cannot be known is left out. */
export function _spec_schemas(store: any, symbols: Map<string, any>): Map<string, any> {
  const schemas = new Map<string, any>();
  for (const [name, symbol] of symbols) {
    try {
      schemas.set(name, Transactions._recordedSchema(store, name, symbol));
    } catch { // a TypeError or a LookupError
      continue;
    }
  }
  return schemas;
}

/** The schema of a pattern's spec: the property `spec` that `Mutations.install` adds to `Schemas.OfPattern`. */
function specSchema(store: any): any {
  return store.registered("Schemas.OfPattern").properties.get("spec").schema;
}

/** A pattern's spec, or items of it, read from plain data within its symbols' schemas (`Spec`): decoded, for its
 * builder to write. */
export function _spec_read(store: any, symbols: Map<string, any>, plain: unknown, where: Where = []): any {
  return within(new Spec(store, _spec_schemas(store, symbols)), () => decode(specSchema(store), plain, where, store));
}

/** A pattern's spec, read through its visitor, as plain data within its symbols' schemas (`Spec`), written as `ref`
 * writes values. */
export function _spec_plain(store: any, symbols: Map<string, any>, read: Readers.OfProperty, ref: Ref | null = null): PlainData {
  return within(new Spec(store, _spec_schemas(store, symbols)), () => value(read, specSchema(store), ref ?? _names(store))[1]);
}

/** A pattern's spec as a value, from what `_spec_read` decoded. */
export function _spec_value(store: any, decoded: unknown): any {
  return new Assigned(specSchema(store), decoded, store).make();
}

/** The Python class name of a schema's data (`_ObjectData`, ...), so messages match the Python implementation. */
export function schemaTypeName(schema: unknown): string {
  const kinds = [Schemas.OfScalar.Data, Schemas.OfObject.Data, Schemas.OfRelation.Data, Schemas.OfAdjacency.Data,
    Schemas.OfUnion.Data, Schemas.OfIntersection.Data] as const;
  for (const kind of kinds) if (schema instanceof kind) return "_" + kind.name;
  return typeName(schema);
}

// --- Writing: plain data read through the visitor protocol ---

/** How the writers reference a linked object; `flat` says how a dense container of several int indices is written. */
type Ref = ((target: Readers.OfObject) => PlainMap) & { flat?: boolean; store?: Visitors.OfStore };

/** The schema of a record: a value object's, or a union's or intersection's, whose properties are its branches or
 * parts. */
type RecordSchema = Schemas.OfObject.Data | Schemas.OfUnion.Data | Schemas.OfIntersection.Data;

/** Whether a value object's visitor visits one: a visitor of nothing has no schema. */
function present(visitor: any): boolean {
  return visitor.as_schema() !== null;
}

/** A property's value as plain data, read through its visitor, and whether it has one. */
/** What `value` needs to write a value, for a store: the names of the schemas of the values it holds. */
export function _names(store: Visitors.OfStore): Ref {
  return new Document(store, false).ref; // a document's, holding no object: values hold no references
}

export function _value(read: Readers.OfProperty, schema: unknown, ref: Ref): [boolean, PlainData] {
  return value(read, schema, ref);
}

function value(read: Readers.OfProperty, schema: unknown, ref: Ref): [boolean, PlainData] {
  const found: [boolean, PlainData][] = [];
  read.as_value((a) => found.push(anyValue(a, schema, ref)));
  return found[0] as [boolean, PlainData];
}

/** A parameter reference held in the place of a value of `schema`, which does not admit one as such, as plain data:
 * marked with its schema, `{"$schema": "References.OfParameter", "name": n}`, since a reader could take it for a value
 * of `schema` ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided), [PRI-025: never guess the schema](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-025)); null where none stands in. */
function parameter(read: any, schema: unknown, ref: Ref): PlainData {
  const found: any[] = [];
  read.as_parameter((p: any) => {
    if (present(p)) found.push(p);
    return p;
  });
  if (found.length === 0 || Proxies._admits(schema, found[0].as_schema())) return null;
  return new Map([[SCHEMA, Proxies.PARAMETER], ...object(found[0], found[0].as_schema(), ref)]);
}

/** A parameter reference in the place of an object a link links, as a link set refers to it: marked with its schema,
 * `{"$schema": "References.OfParameter", "name": n}`, beside a symbol or a path ([CAP-312: a parameter reference in place of anything with a schema](mbse:mbse-basis/docs/capabilities/CAP-312.md#decided)). */
export function _marked(store: any, reference: unknown): PlainMap {
  const held: any = Proxies._durable(reference);
  return new Map([[SCHEMA, Proxies.PARAMETER], ...(ToPlain(store)(held.as_schema(), held) as PlainMap)]);
}

/** Whether what a link set refers to is a parameter reference, marked. */
export function _is_marked(plain: unknown): boolean {
  return plain instanceof Map && plain.get(SCHEMA) === Proxies.PARAMETER;
}

/** The parameter reference a link set refers to, marked, read as a standalone value. */
export function _unmarked(store: any, plain: PlainMap, where: Where = []): any {
  const schema = store.registered(Proxies.PARAMETER);
  const decoded = decode(schema, new Map([...plain].filter(([key]) => key !== SCHEMA)), where, store);
  return new Assigned(Proxies.PARAMETER, decoded, store).make();
}

/** A value of any kind as plain data, read through its `Visitors.OfAny`, and whether it has one; a parameter reference
 * in its place, marked (`parameter`). */
function anyValue(read: any, schema: unknown, ref: Ref): [boolean, PlainData] {
  const marked = parameter(read, schema, ref);
  if (marked !== null) return [true, marked];
  const held = schema;
  const found: PlainData[] = [];
  if (held instanceof Schemas.OfScalar.Data) {
    read.as_scalar((s: any) => {
      const got = s.get();
      if (got !== null) found.push(held.to_plain(got));
      return s;
    });
  } else if (held instanceof Schemas.OfObject.Data) {
    read.as_object((o: any) => {
      if (present(o)) found.push(refined(o, held, ref));
      return o;
    });
  } else if (held instanceof Schemas.OfContainer.Data) {
    read.as_container((c: any) => {
      if (present(c)) found.push(container(c, held, ref));
      return c;
    });
  } else if (held instanceof Schemas.OfAny.Value) {
    return anyOfAny(read, held, ref);
  } else {
    const pick = (r: any): any => {
      if (present(r)) found.push(record(r, held as RecordSchema, ref));
      return r;
    };
    if (held instanceof Schemas.OfUnion.Data) read.as_union(pick);
    else read.as_intersection(pick);
  }
  return found.length > 0 ? [true, found[0] as PlainData] : [false, null];
}

/** The kinds a restricted `OfAny`'s value is wrapped by, `{kind: {schema: value}}`, each by its name on the wire. */
const WRAPPERS: [Function, string][] = [[Schemas.OfScalar.Data, "scalar"], [Schemas.OfObject.Data, "object"],
  [Schemas.OfUnion.Data, "union"], [Schemas.OfIntersection.Data, "intersection"], [Schemas.OfContainer.Data, "container"]];
const KIND_NAMES = sortedStrings(WRAPPERS.map(([, name]) => name));

/** The name of the kind a restricted `OfAny`'s value is wrapped by. */
function kindOf(schema: unknown): string {
  return (WRAPPERS.find(([kind]) => schema instanceof kind) as [Function, string])[1];
}

/** Whether plain data reads as a restricted `OfAny`'s wrapper: a mapping of one key, a kind's name. */
function isWrapper(plain: unknown): boolean {
  return plain instanceof Map && plain.size === 1 && KIND_NAMES.includes([...plain.keys()][0] as string);
}

/** The schemas of a restricted `OfAny` that take the plain form of `plain`, written bare. */
function fitting(schema: Schemas.OfAny.Value, plain: unknown): unknown[] {
  const form = formOf(plain);
  return schema.schemas.filter((t) => form !== null && Schemas.plain_forms(t).has(form));
}

/** The registered name of a value's schema, which a value of any schema is tagged or wrapped by. */
function registeredName(ref: Ref, own: any): string {
  try {
    return (ref.store as Visitors.OfStore).name_of(own);
  } catch { // a store's name_of refuses an unregistered schema
    throw new TypeError(`a value of any schema is of a registered schema; ${repr(own.name)} is not registered`);
  }
}

/** A restricted `OfAny`'s value, of its schema `own`, written as `plain`: bare where that is the shorthand, exactly one
 * of its schemas taking that plain form, and it does not read as a wrapper; else wrapped by its kind and schema, a
 * scalar by its tag (`{"scalar": {"str": "x"}}`), a container by its kind only where it is the one container schema
 * (`{"container": [...]}`), any other by its registered name (`{"object": {"crm.Phone": {...}}}`). */
function wrapped(schema: Schemas.OfAny.Value, own: any, plain: PlainData, ref: Ref): PlainData {
  if (fitting(schema, plain).length === 1 && !isWrapper(plain) && schema.schemas.some((t) => t === own)) {
    return plain; // a refinement of one of its schemas is not one of them: wrapped by its own name
  }
  const kind = kindOf(own);
  if (kind === "scalar") return new Map([[kind, new Map([[own.tag as string, plain]])]]);
  if (kind === "container" && schema.schemas.filter((t) => t instanceof Schemas.OfContainer.Data).length === 1) {
    return new Map([[kind, plain]]);
  }
  return new Map([[kind, new Map([[registeredName(ref, own), plain]])]]);
}

/** A value of any schema as plain data, and whether there is one: restricted, as the schema it holds, bare or wrapped
 * (`wrapped`); unrestricted, tagged with its schema, a basic scalar's tag or its schema's registered name. */
function anyOfAny(read: any, schema: Schemas.OfAny.Value, ref: Ref): [boolean, PlainData] {
  const interpreted = schema.name === PAYLOAD ? payload() : null; // a payload whose schema what it is within says
  if (interpreted !== null) return within(null, () => anyValue(read, interpreted, ref));
  const found: any[] = [];
  read.as_scalar((s: any) => {
    if (s.get() !== null) found.push(s.get());
    return s;
  });
  for (const select of ["as_object", "as_union", "as_intersection", "as_container"]) {
    read[select]((v: any) => {
      if (present(v)) found.push(v);
      return v;
    });
  }
  if (found.length === 0) return [false, null];
  const [value] = found;
  const restricted = [...schema.schemas];
  const host = Schemas.hostOf(value);
  if (host !== null) {
    const scalar = new Schemas.OfScalar.Data(host);
    if (restricted.length === 0) return [true, new Map([[scalar.tag as string, scalar.to_plain(value)]])];
    const own = restricted.find((t) => t instanceof Schemas.OfScalar.Data && t.type === scalar.type);
    if (own === undefined) { // builders do not check scalars' values; proxies refuse a value of another schema
      throw new TypeError(`a value of any schema holds one of its schemas; ${typeName(value)} is not one`);
    }
    return [true, wrapped(schema, own, anyValue(read, own, ref)[1], ref)];
  }
  const own = value.as_schema();
  if (restricted.length > 0) return [true, wrapped(schema, own, anyValue(read, own, ref)[1], ref)];
  return [true, new Map([[registeredName(ref, own), anyValue(read, own, ref)[1]]])];
}

/** The names of a container's int indices, where its index is a value object of ints; null otherwise. */
function tensor(schema: Schemas.OfContainer.Data): string[] | null {
  const index = schema.index;
  if (!(index instanceof Schemas.OfObject.Data)) return null;
  const all = [...index.properties.values()].every((prop) => {
    const held = prop.schema;
    return held instanceof Schemas.OfScalar.Data && held.type === BigInt;
  });
  return all ? [...index.properties.keys()] : null;
}

/** Whether a container's index is an int. */
function ints(schema: Schemas.OfContainer.Data): boolean {
  const index = schema.index;
  return index instanceof Schemas.OfScalar.Data && index.type === BigInt;
}

/** An index as plain data: a scalar's plain form, or a value object index as a mapping of its properties. */
function plainIndex(schema: Schemas.OfContainer.Data, index: unknown, ref: Ref): PlainData {
  const held = schema.index;
  if (held instanceof Schemas.OfScalar.Data) return held.to_plain(index as Scalar);
  const object_ = held as Schemas.OfObject.Data;
  if (Array.isArray(index)) {
    return new Map([...object_.properties].map(([name, prop], i) =>
      [name, (prop.schema as Schemas.OfScalar.Data).to_plain(index[i] as Scalar)] as const));
  }
  return object(index as Readers.OfObject, object_, ref);
}

/** A container as plain data, as its arrangement writes it: a dense one of int indices as an array of its elements
 * (null where one is absent), of several int indices as nested arrays, or flat with its shape where the writer is
 * configured so (`ToPlain(store, { flat: true })`); a sparse one of int indices as its blocks, each the index it starts
 * at and its run of elements; a dict by a str index as a mapping; any other as an array of entry-like elements, each
 * its index and its element. */
function container(read: any, schema: Schemas.OfContainer.Data, ref: Ref): PlainData {
  const pairs: [unknown, unknown][] = [];
  read.as_entries((entries: Iterable<[unknown, unknown]>) => pairs.push(...entries));
  const element = (index: unknown, visitor: unknown): PlainData =>
    within(elementAt(index), () => anyValue(visitor, schema.element, ref)[1]);
  const names = tensor(schema);
  const arrangement = schema.arrangement;
  if (arrangement === "dense" && ints(schema)) {
    const dense: PlainData[] = Array.from({ length: read.length }, () => null);
    for (const [index, visitor] of pairs) dense[Number(index)] = element(index, visitor);
    return dense;
  }
  if (arrangement === "dense" && names !== null && pairs.length > 0) {
    const shape = names.map((_, d) => Number(pairs.reduce((m: bigint, [index]) =>
      ((index as bigint[])[d] as bigint > m ? (index as bigint[])[d] as bigint : m), 0n)) + 1);
    const cells = new Map(pairs.map(([index, visitor]) =>
      [JSON.stringify((index as bigint[]).map(String)), element(index, visitor)]));
    let all: string[][] = [[]];
    for (const size of shape) all = all.flatMap((cell) => Array.from({ length: size }, (_, i) => [...cell, String(i)]));
    let flat: PlainData[] = all.map((cell) => cells.get(JSON.stringify(cell)) ?? null);
    if (ref.flat === true) return new Map<string, PlainData>([["shape", shape.map(BigInt)], ["items", flat]]);
    for (const n of shape.slice(1).reverse()) {
      const chunked: PlainData[] = [];
      for (let i = 0; i < flat.length; i += n) chunked.push(flat.slice(i, i + n));
      flat = chunked;
    }
    return flat;
  }
  if (arrangement === "sparse" && (ints(schema) || names !== null)) {
    const blocks: PlainMap[] = [];
    let last: unknown = null;
    for (const [index, visitor] of pairs) {
      const follows = last !== null && (ints(schema) ? index === (last as bigint) + 1n
        : (index as bigint[]).slice(0, -1).every((i, d) => i === (last as bigint[])[d])
          && (index as bigint[]).at(-1) === ((last as bigint[]).at(-1) as bigint) + 1n);
      if (follows) ((blocks.at(-1) as PlainMap).get("items") as PlainData[]).push(element(index, visitor));
      else {
        blocks.push(new Map<string, PlainData>([["at", plainIndex(schema, index, ref)], ["items", [element(index, visitor)]]]));
      }
      last = index;
    }
    return blocks;
  }
  const held = schema.index;
  if (arrangement === "dict" && held instanceof Schemas.OfScalar.Data && held.type === String) {
    return new Map(pairs.map(([index, visitor]) => [index as string, element(index, visitor)]));
  }
  return pairs.map(([index, visitor]) =>
    new Map<string, PlainData>([["index", plainIndex(schema, index, ref)], ["element", element(index, visitor)]]));
}

/** A union's branch or an intersection's part as plain data: its visitor is of its schema's kind. */
function memberValue(read: any, schema: unknown, ref: Ref): [boolean, PlainData] {
  const marked = Proxies._innerOf(read) instanceof Proxies._internals._Empty ? parameter(read, schema, ref) : null;
  if (marked !== null) return [true, marked];
  const held = schema;
  if (held instanceof Schemas.OfScalar.Data) {
    const got = read.get();
    return got === null ? [false, null] : [true, held.to_plain(got)];
  }
  if (!present(read)) return [false, null];
  if (held instanceof Schemas.OfContainer.Data) return [true, container(read, held, ref)];
  return [true, held instanceof Schemas.OfObject.Data ? refined(read, held, ref) : record(read, held as RecordSchema, ref)];
}

/** A union value or an intersection value, nested as a mapping of its branch or its parts. */
function record(read: any, schema: RecordSchema, ref: Ref): PlainMap {
  const out: PlainMap = new Map();
  for (const [name, member] of schema.properties) {
    const [found, plain] = within(memberAt(ref.store, schema, name, out), () => memberValue(read[name], member.schema, ref));
    if (found) out.set(name, plain);
  }
  return out;
}

/** A value object held where `schema` is declared, as `object` writes it; a refinement's value marked with its schema's
 * registered name, `{"$schema": "P.Term2", ...}`, so that a reader never guesses it ([CAP-251: values of a refinement held where what it refines is declared](mbse:mbse-basis/docs/capabilities/CAP-251.md)). */
function refined(read: Readers.OfObject, schema: Schemas.OfObject.Data, ref: Ref): PlainMap {
  const own = read.as_schema();
  if (own === schema) return object(read, schema, ref);
  let name: string;
  try {
    name = (ref.store as Visitors.OfStore).name_of(own);
  } catch { // a store's name_of refuses an unregistered schema
    throw new TypeError("a refinement's value is marked with its schema's registered name; its schema has none");
  }
  return new Map([[SCHEMA, name], ...object(read, own, ref)]);
}

/** A value object, nested in what holds it, as a mapping of its properties that are set, in the schema's order; it has
 * no adjacencies, and nothing links it. */
function object(read: Readers.OfObject, schema: Schemas.OfObject.Data, ref: Ref): PlainMap {
  const out: PlainMap = new Map();
  for (const prop of read.as_properties) {
    const name = prop.as_schema().name;
    out.set(name, within(memberAt(ref.store, schema, name, out), () => value(prop, prop.as_schema().schema, ref)[1]));
  }
  if (schema.name === SCHEMA_REFERENCE && out.has("path")) { // a schema object's reference: its path from the root (CAP-320)
    try {
      _schemaSteps(out.get("path"), []);
    } catch (error) {
      throw new ValueError(`a schema object's reference (${SCHEMA_REFERENCE}): ${(error as DecodeError).reason}`);
    }
  }
  return out;
}

/** What an entry links through `link`, as it holds it. What the writer reads is a proxy's entry. */
function linkedAsHeld(read: any, link: string): any {
  return Proxies._innerOf(read)._links.get(link);
}

/** An entry as a mapping: the links other than the object's own, as references, then its properties. */
function entry(read: Readers.OfEntry, adjacency: Schemas.OfAdjacency.Data, ref: Ref): PlainMap {
  const out: PlainMap = new Map();
  const relation = adjacency.relation as Schemas.OfRelation.Data;
  for (const name of relation.entry.links.keys()) {
    if (name !== adjacency.me) out.set(name, ref(linkedAsHeld(read, name)));
  }
  for (const [name, prop] of relation.entry.properties) {
    const [found, plain] = value(read[name] as Readers.OfProperty, prop.schema, ref);
    if (found) out.set(name, plain);
  }
  return out;
}

/** The schemas of the values `ToPlain(store).Value` and `FromPlain(store).Value` take. */
const VALUES = [Schemas.OfObject.Data, Schemas.OfUnion.Data, Schemas.OfIntersection.Data, Schemas.OfContainer.Data,
  Schemas.OfAny.Value] as const;

/** The visitor of no value: no schema, and nothing to read. */
const NOTHING = { as_schema: (): null => null, get: (): null => null };

/** A standalone value, read as the `Readers.OfAny` that holds it: its own kind's visitor, or nothing for another; a
 * scalar given as itself. */
class Held {
  constructor(private readonly value: any) {}

  private hand(cb: (visitor: any) => unknown, kind: unknown): this {
    const scalar = Schemas.hostOf(this.value) !== null;
    if (kind === Schemas.OfScalar.Data) cb(scalar ? this : NOTHING);
    else cb(!scalar && this.value.as_schema() instanceof (kind as Function) ? this.value : NOTHING);
    return this;
  }

  get(): unknown {
    return this.value;
  }

  as_scalar(cb: (visitor: any) => unknown): this {
    return this.hand(cb, Schemas.OfScalar.Data);
  }

  as_object(cb: (visitor: any) => unknown): this {
    return this.hand(cb, Schemas.OfObject.Data);
  }

  as_union(cb: (visitor: any) => unknown): this {
    return this.hand(cb, Schemas.OfUnion.Data);
  }

  as_intersection(cb: (visitor: any) => unknown): this {
    return this.hand(cb, Schemas.OfIntersection.Data);
  }

  as_container(cb: (visitor: any) => unknown): this {
    return this.hand(cb, Schemas.OfContainer.Data);
  }

  as_parameter(cb: (visitor: any) => unknown): this {
    cb(Proxies._is_parameter(this.value) ? this.value : NOTHING);
    return this;
  }
}

// --- Documents ---

/** A Reachable document, or an object's: one transaction (object identity 51, 55 in [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md#decided); Store overhaul, 4f),
 * one upsert whose symbols are the objects the document holds, named by their number in the order it meets them, the root
 * `"0"`: the root, and, for Reachable, the counted objects reachable from it through the objects the document holds. Its
 * spec gives each object's properties and its named adjacencies' entries, each entry once, from the first object that
 * holds it; an object it does not hold, an owned object, a singleton or a schema object, is referred to by its path. Under
 * the caller's uid, which keys its upsert, so that reading it again while its counted objects are held finds them
 * (102). Its `ref` is the values' too, which hold no references. */
class Document {
  readonly ref: Ref;
  /** Each object the document holds: its number. */
  private readonly numbers = new Map<unknown, number>();
  private readonly order: any[] = [];

  constructor(private readonly store: any, flat: boolean) {
    // reading entries' keys: what they link is not referred to
    this.ref = Object.assign((_target: any): PlainMap => new Map(), { flat, store });
  }

  /** What an entry links, as a link set refers to it: a symbol, or the path of an object the document does not hold, a
   * parameter reference standing in its place (CAP-312) as itself. */
  private linkTo(target: any): Writer {
    const number = this.numbers.get(target);
    if (number !== undefined) return _to_symbol(String(number));
    if (Proxies._is_parameter(target)) return _to_parameter(target);
    if (Proxies._is_data(target) && Proxies._counted(target)) {
      throw new ValueError(`a document refers to a counted ${repr(this.store.name_of(target.as_schema()))} it does not `
        + "hold: a counted object has no identity beyond the document that writes it");
    }
    return _to_path(Paths.of(target)); // an object's, or a schema object's, which an extension's relation links
  }

  /** An entry as a spec inserts it, written through the `Mutations` builders: its links set to what they refer to, then
   * its properties, each read through its visitor. */
  private written(e: any, adjacency: Schemas.OfAdjacency.Data): Writer {
    const relation = adjacency.relation as Schemas.OfRelation.Data;
    const parts = [...relation.entry.links.keys()].filter((link) => link !== adjacency.me)
      .map((link) => _part_link(link, this.linkTo(linkedAsHeld(e, link))));
    for (const [name, prop] of relation.entry.properties) {
      const held = _held_by(this.store, e[name], prop.schema);
      if (held !== null) parts.push(_part_property(name, held));
    }
    return _entry_of(parts);
  }

  private hold(value: unknown): void {
    if (!this.numbers.has(value)) {
      this.numbers.set(value, this.order.length);
      this.order.push(value);
    }
  }

  /** Each named adjacency of `value` that holds entries, with them, in the order they are written. */
  private entries(value: any): [string, Schemas.OfAdjacency.Data, any[]][] {
    const out: [string, Schemas.OfAdjacency.Data, any[]][] = [];
    for (const [name, adjacency] of value.as_schema().adjacencies as Map<string, Schemas.OfAdjacency.Data>) {
      const held = [...(value[name] as Readers.OfAdjacency)];
      if (held.length === 0) continue;
      const rows = held.map((e) => entry(e, adjacency, this.ref));
      out.push([name, adjacency, sorted(adjacency, held, rows)]);
    }
    return out;
  }

  run(schema: Schemas.OfObject.Data, root: Readers.OfObject, reachable: boolean, uid: string | undefined): PlainMap {
    root = Proxies._durable(root); // what it links is read as the store holds it
    if (root.as_schema() !== schema) {
      throw new TypeError(`value is a ${repr(root.as_schema().name)}, not an instance of the given schema`);
    }
    if (!schema.ref) {
      throw new TypeError(`a snapshot's root must be a reference object; ${repr(schema.name)} is a value object schema`);
    }
    if (schema.anonymous.some((adjacency) => adjacency.owner) && ![...schema.adjacencies.values()].some((a) => a.owner)) {
      throw new ValueError(`a ${repr(this.store.name_of(schema))} is owned through an adjacency with no name: a document `
        + "cannot give the entry that owns it; name the adjacency");
    }
    this.hold(root);
    for (let position = 0; reachable && position < this.order.length; position++) { // what it holds, in the order it meets them
      for (const [, adjacency, held] of this.entries(this.order[position])) {
        for (const e of held) {
          for (const link of (adjacency.relation as Schemas.OfRelation.Data).entry.links.keys()) {
            const target = linkedAsHeld(e, link);
            if (link !== adjacency.me && Proxies._is_data(target) && Proxies._counted(target)) this.hold(target);
          }
        }
      }
    }
    const written = new Set<unknown>();
    const items: Writer[] = [];
    this.order.forEach((value, number) => {
      const clauses: Writer[] = [...value.as_properties].map((prop: any) => _clause_property(prop.as_schema().name,
        _held_by(this.store, prop, prop.as_schema().schema)));
      for (const [name, adjacency, held] of this.entries(value)) {
        const fresh = held.filter((e) => !written.has(Proxies._innerOf(e)));
        for (const e of fresh) written.add(Proxies._innerOf(e));
        if (fresh.length > 0) clauses.push(_clause_adjacency(name, "insert", fresh.map((e) => this.written(e, adjacency))));
      }
      if (clauses.length > 0) items.push(_spec_item([[String(number), clauses]]));
    });
    const symbols = Object.fromEntries(this.order.map((value, number) => [String(number), value.as_schema()]));
    for (const held of Object.values(symbols)) {
      if (!this.store.holds(held)) {
        throw new ValueError(`a document refers to its objects' schemas by their paths; ${repr(held.name)} is a schema the `
          + "store does not hold");
      }
    }
    const spec = items.length > 0 ? _spec_of(this.store, items) : null;
    const transaction = this.store.Mutations.OfTransaction((t: any) => (uid === undefined ? t : t.uid(uid)).mutations([
      (mu: any) => mu.upsert((u: any) => (uid === undefined ? u : u.key(uid)).exists([(p: any) => spec === null
        ? p.symbols(symbols) : p.symbols(symbols).spec(spec)]))]));
    return new Expression(this.store, this.ref.flat === true).object(transaction);
  }
}

const ORDERED = new Set(["boolean", "bigint", "number", "string"]);

/** The order of two values of one ordered scalar: booleans false first, numbers by value, strings by code point. */
function compareOrdered(a: unknown, b: unknown): number {
  if (typeof a === "string") return compareStrings(a, b as string);
  return (a as number) < (b as number) ? -1 : (a as number) > (b as number) ? 1 : 0;
}

/** The order of two keys, value by value. */
function compareKeys(a: readonly unknown[], b: readonly unknown[]): number {
  for (let i = 0; i < a.length; i++) {
    const order = compareOrdered(a[i], b[i]);
    if (order !== 0) return order;
  }
  return 0;
}

/** An adjacency's entries in the order they are written: sorted by the key its relation declares from its end, read from
 * their `rows` as `entry` writes them, where every entry has each of its values and each holds values of one ordered
 * scalar (booleans false first, numbers by value, strings by code point); else as they are. */
function sorted<T>(adjacency: Schemas.OfAdjacency.Data, entries: T[], rows: PlainMap[]): T[] {
  const names = (adjacency.relation as Schemas.OfRelation.Data).key(adjacency.me);
  if (names === null) return entries;
  const keys = rows.map((row) => names.map((n) => row.get(n)));
  const ordered = names.every((_, i) => {
    const kinds = new Set(keys.map((key) => typeof key[i]));
    return kinds.size === 1 && ORDERED.has([...kinds][0] as string);
  });
  if (!ordered) return entries;
  return keys.map((key, i) => [key, i] as const).sort((a, b) => compareKeys(a[0], b[0])).map(([, i]) => entries[i]!);
}

/** Documents read with no uid of their own, each keyed afresh. */
let reads = 0;

/** Reads a document (`Document`): executes its transaction, within the store's open one, else as a transaction of its
 * own, and gives its root, the object its symbol `"0"` binds. A document with no uid is keyed afresh by
 * each read, so that reading it gives new counted objects (object identity 55 in [CAP-118: singletons, owned and counted objects](mbse:mbse-basis/docs/capabilities/CAP-118.md#decided)). */
function readDocument(store: any, schema: unknown, plain: unknown): unknown {
  if (!(schema instanceof Schemas.OfObject.Data)) {
    throw new TypeError(`the root schema must be an object schema, got ${schemaTypeName(schema)}`);
  }
  if (!schema.ref) throw new TypeError("the root schema must be a reference object schema");
  if (!(plain instanceof Map)) throw new DecodeError("expected a document, a transaction's expression", { path: "$" });
  const terms = plain.get("mutations");
  const upsert = Array.isArray(terms) && terms.length === 1 && terms[0] instanceof Map ? terms[0].get("upsert") : undefined;
  if (!plain.has("uid") && upsert instanceof Map) {
    plain = new Map([...plain, ["mutations", [new Map([["upsert", new Map([...upsert, ["key", `\0${++reads}`]])]])]]]);
  }
  const transaction = FromPlain(store).Transaction(plain);
  return store._joined(() => { // what it writes, kept only where its root is what is asked for: else, the transaction aborts
    const frames = Transactions._execute(store, transaction);
    if (frames.length !== 1 || !frames[0]!.has("0")) {
      throw new DecodeError("a document binds its root, the symbol '0', in one frame", { path: "$" });
    }
    const root: any = frames[0]!.get("0");
    if (!Schemas.is_a(root.as_schema(), schema)) {
      throw new TypeError(`the document's root is a ${repr(store.name_of(root.as_schema()))}, not an instance of the given `
        + "schema");
    }
    return root;
  });
}


/** Plain data's text, which tells values apart: its canonical JSON, keys sorted. */
export function _symbol(plain: unknown): string {
  if (!(plain instanceof Map)) return Json.dumps(plain as PlainData);
  const keys = sortedStrings([...plain.keys()] as string[]);
  return `{${keys.map((key) => `${JSON.stringify(key)}:${_symbol(plain.get(key))}`).join(",")}}`;
}

type Step = [string, string, PlainMap];

/** A path as plain data: the singleton it starts from, and each entry transited (`i`, `o`, keys). `DecodeError` where
 * it is not a `Paths.OfRoot` value. */
function stepsOf(plain: unknown, where: Where): [string, Step[]] {
  const malformed = (why: string): DecodeError =>
    new DecodeError(`a path is {'singleton': name, 'next': {'entry': ...} or {'target': {}}}: ${why}`, { path: path(...where) });
  const only = (value: unknown, ...names: string[]): value is PlainMap =>
    value instanceof Map && value.size === names.length && names.every((name) => value.has(name));
  if (!only(plain, "singleton", "next")) throw malformed("a mapping of 'singleton' and 'next'");
  const singleton = plain.get("singleton");
  if (typeof singleton !== "string") throw malformed("its singleton is text");
  const steps: Step[] = [];
  let step = plain.get("next");
  while (!only(step, "target")) {
    const entry = only(step, "entry") ? step.get("entry") : null;
    if (!only(entry, "i", "o", "properties", "next") || typeof entry.get("i") !== "string" || typeof entry.get("o") !== "string"
      || !(entry.get("properties") instanceof Map)) {
      throw malformed("each step an entry of 'i', 'o', 'properties' and 'next'");
    }
    steps.push([entry.get("i") as string, entry.get("o") as string, new Map(entry.get("properties") as PlainMap)]);
    step = entry.get("next");
  }
  return [singleton, steps];
}

/** The path of the steps given, as plain data. */
function pathFrom(singleton: string, steps: Step[]): PlainMap {
  let nested: PlainMap = new Map([["target", new Map()]]);
  for (const [i, o, keys] of [...steps].reverse()) {
    nested = new Map([["entry", new Map<string, PlainData>([["i", i], ["o", o], ["properties", keys], ["next", nested]])]]);
  }
  return new Map<string, PlainData>([["singleton", singleton], ["next", nested]]);
}

/** A decoded value object (an object's, a union value or an intersection value), which `build` writes into its
 * builder. */
class DecodedRecord {
  constructor(readonly schema: RecordSchema, readonly values: Map<string, unknown>) {}
}

/** A decoded value of an `OfAny`'s registered schema, `name`, unrestricted or restricted to others of its kind, or a
 * payload's, of the schema it is interpreted by (`AT`), given as `name` itself: built standalone, through the store's
 * builder, and assigned as a value. */
class Assigned {
  constructor(readonly name: any, readonly value: unknown, readonly store: Visitors.OfStore) {}

  make(): any {
    const builder = typeof this.name === "string" ? this.store.builder(this.name) // a payload's, of the schema it is
      : Proxies._standalone(this.name, null, this.store as any); // interpreted by, which may have no name
    if (this.value instanceof DecodedElements) fillElements(builder, this.value);
    else build(builder, this.value as DecodedRecord);
    return builder.create();
  }
}

/** A decoded container: its elements, each with its index, which `fillElements` writes into its builder. */
class DecodedElements {
  constructor(readonly schema: Schemas.OfContainer.Data, readonly items: [unknown, unknown][]) {}
}

/** Writes a decoded value object, union value or intersection value through its builder. */
function build(visitor: any, record: DecodedRecord): any {
  for (const [name, value] of record.values) set(visitor, name, value);
  return visitor;
}

type Where = (string | number)[];
/** The value `plain` holds under `schema`, located at the path `where`: a scalar, a `DecodedRecord` or
 * `DecodedElements`; a parameter reference, marked, in the place of a value of a schema that does not admit one as
 * such, `Assigned`. */
function decode(schema: Schemas.OfAny.Data, plain: unknown, where: Where, store: Visitors.OfStore | null = null): unknown {
  if (store !== null && plain instanceof Map && plain.get(SCHEMA) === Proxies.PARAMETER) {
    const own = store.registered(Proxies.PARAMETER);
    if (!Proxies._admits(schema, own)) {
      return new Assigned(Proxies.PARAMETER, decode(own as Schemas.OfAny.Data,
        new Map([...plain].filter(([key]) => key !== SCHEMA)), where, store), store);
    }
  }
  const held = schema as Schemas.OfAny.Data;
  if (held instanceof Schemas.OfAny.Value) return decodeAny(held, plain, where, store);
  if (held instanceof Schemas.OfScalar.Data) {
    try {
      return held.from_plain(plain);
    } catch (error) {
      throw (error as DecodeError).at(path(...where)); // from_plain throws only DecodeError
    }
  }
  if (held instanceof Schemas.OfContainer.Data) return decodeContainer(held, plain, where, store);
  const [what, owner, member] = recordNames(held as RecordSchema);
  if (!(plain instanceof Map)) throw new DecodeError(`${what} must be a mapping, got ${typeName(plain)}`, { path: path(...where) });
  if (held instanceof Schemas.OfObject.Data && plain.has(SCHEMA)) return decodeRefinement(held, plain as PlainMap, where, store);
  const record = held as RecordSchema;
  const values = new Map<string, unknown>();
  for (const [key, item] of plain as PlainMap) {
    const memberSchema = record.properties.get(key)?.schema as Schemas.OfAny.Data | undefined;
    if (memberSchema === undefined) throw new DecodeError(`${owner} has no ${member} ${repr(key)}`, { path: path(...where, key) });
    values.set(key, within(memberAt(store, record, key, plain as PlainMap),
      () => decode(memberSchema, item, [...where, key], store)));
  }
  if (record instanceof Schemas.OfUnion.Data && values.size !== 1) {
    throw new DecodeError(`a union value holds exactly one branch, got ${values.size}`, { path: path(...where) });
  }
  if (record.name === SCHEMA_REFERENCE && (plain as PlainMap).has("path")) { // a schema object's reference: its path from the root (CAP-320)
    _schemaSteps((plain as PlainMap).get("path"), [...where, "path"]);
  }
  return new DecodedRecord(record, values);
}

/** The plain form a plain value takes, as `Schemas.plain_forms` names them. */
function formOf(plain: unknown): string | null {
  if (typeof plain === "boolean") return "bool";
  if (typeof plain === "bigint") return "int";
  if (typeof plain === "number") return "float";
  if (typeof plain === "string") return "text";
  if (plain instanceof Map) return "mapping";
  return Array.isArray(plain) ? "list" : null;
}

/** A value object marked with its schema, `{"$schema": name, ...}`: of `schema` itself, or of a refinement of it, built
 * standalone through the store's builder of that name and assigned as a value; any other is refused, never guessed
 * ([CAP-251: values of a refinement held where what it refines is declared](mbse:mbse-basis/docs/capabilities/CAP-251.md)). */
function decodeRefinement(schema: Schemas.OfObject.Data, plain: PlainMap, where: Where, store: Visitors.OfStore | null): unknown {
  const name = plain.get(SCHEMA);
  const at = [...where, SCHEMA];
  if (typeof name !== "string") {
    throw new DecodeError(`a value object's ${SCHEMA} is its schema's registered name, got ${typeName(name)}`, { path: path(...at) });
  }
  let own: unknown;
  try {
    own = (store as Visitors.OfStore).registered(name);
  } catch { // a store's registered refuses a name it does not hold
    throw new DecodeError(`no schema registered as ${repr(name)}`, { path: path(...at) });
  }
  if (!Proxies._refines(own, schema)) {
    throw new DecodeError(`${repr(name)} is not ${shown(schema)} or a refinement of it`, { path: path(...at) });
  }
  const record = decode(own as Schemas.OfAny.Data, new Map([...plain].filter(([key]) => key !== SCHEMA)), where, store);
  return own === schema ? record : new Assigned(name, record, store as Visitors.OfStore);
}

/** A declared schema in a message: its name, quoted, or what it is. */
function shown(schema: Schemas.OfObject.Data): string {
  return schema.name !== null ? repr(schema.name) : "the value object's schema";
}

/** The name a restricted `OfAny`'s wrapper names one of its schemas by: a scalar's tag, else its registered name; null
 * where it has none. */
function named(schema: unknown, store: Visitors.OfStore | null): string | null {
  if (schema instanceof Schemas.OfScalar.Data) return schema.tag;
  try {
    return (store as Visitors.OfStore).name_of(schema);
  } catch { // a store's name_of refuses an unregistered schema
    return null;
  }
}

/** A restricted `OfAny`'s value, decoded as its schema `held`: where the restriction holds other schemas of its kind,
 * which a Spec would not tell apart, built standalone through the store's builder of its registered name and assigned as
 * a value. */
function restricted(schema: Schemas.OfAny.Value, held: unknown, decoded: unknown, store: Visitors.OfStore | null): unknown {
  if (held instanceof Schemas.OfScalar.Data || decoded instanceof Assigned
    || schema.schemas.filter((t) => kindOf(t) === kindOf(held)).length === 1) {
    return decoded;
  }
  const name = named(held, store);
  return name === null ? decoded : new Assigned(name, decoded, store as Visitors.OfStore);
}

/** A restricted `OfAny`'s value, never guessed: wrapped, of the schema its kind and name give, which must be one of its
 * schemas; bare, the shorthand, only where exactly one of its schemas takes its plain form. */
function decodeRestricted(schema: Schemas.OfAny.Value, plain: unknown, where: Where, store: Visitors.OfStore | null): unknown {
  if (isWrapper(plain)) {
    const [kind, body] = [...(plain as PlainMap)][0] as [string, unknown];
    const ofKind = schema.schemas.filter((t) => kindOf(t) === kind);
    if (ofKind.length === 0) {
      throw new DecodeError(`no ${kind} schema is one of this value's schemas`, { path: path(...where, kind) });
    }
    if (kind === "container" && ofKind.length === 1) return decode(ofKind[0] as Schemas.OfAny.Data, body, [...where, kind], store);
    if (!(body instanceof Map) || body.size !== 1) {
      throw new DecodeError(`a value wrapped as ${repr(kind)} is {schema: value}`, { path: path(...where, kind) });
    }
    const [name, value] = [...body][0] as [string, unknown];
    const held = ofKind.find((t) => named(t, store) === name);
    if (held === undefined) {
      const refinement = refinementOf(ofKind, name, store);
      if (refinement === null) {
        throw new DecodeError(`${repr(name)} is not one of this value's ${kind} schemas`, { path: path(...where, kind, name) });
      }
      return new Assigned(name, decode(refinement as Schemas.OfAny.Data, value, [...where, kind, name], store), store as Visitors.OfStore);
    }
    return restricted(schema, held, decode(held as Schemas.OfAny.Data, value, [...where, kind, name], store), store);
  }
  const fits = fitting(schema, plain);
  if (plain instanceof Map && plain.size === 1 && fits.length === 0) {
    throw new DecodeError(`a value of any schema is wrapped by its kind, one of ${repr(KIND_NAMES)}, got ${repr([...plain.keys()][0])}`,
      { path: path(...where) });
  }
  if (fits.length > 1) {
    throw new DecodeError(`several of this value's schemas take a bare ${typeName(plain)}: it is wrapped by its kind and schema, never guessed`,
      { path: path(...where) });
  }
  if (fits.length === 0) {
    throw new DecodeError(`a value of any schema takes the plain form of one of its schemas, got ${typeName(plain)}`,
      { path: path(...where) });
  }
  return restricted(schema, fits[0], decode(fits[0] as Schemas.OfAny.Data, plain, where, store), store);
}

/** The value object schema registered as `name`, where it refines one of `schemas`; else null. */
function refinementOf(schemas: unknown[], name: string, store: Visitors.OfStore | null): unknown {
  let own: unknown;
  try {
    own = (store as Visitors.OfStore).registered(name);
  } catch { // a store's registered refuses a name it does not hold
    return null;
  }
  return schemas.some((t) => t instanceof Schemas.OfObject.Data && Proxies._refines(own, t)) ? own : null;
}

/** A value of any schema: restricted, wrapped by its kind and schema or bare where that is unambiguous
 * (`decodeRestricted`); unrestricted, a mapping of its schema, a basic scalar's tag or a schema's registered name, to its
 * value; a payload whose schema what it is within says, as a value of that schema (`AT`). */
function decodeAny(schema: Schemas.OfAny.Value, plain: unknown, where: Where, store: Visitors.OfStore | null): unknown {
  const interpreted = schema.name === PAYLOAD ? payload() : null;
  if (interpreted !== null) {
    const decoded = within(null, () => decode(interpreted, plain, where, store));
    return decoded instanceof DecodedRecord || decoded instanceof DecodedElements
      ? new Assigned(decoded.schema, decoded, store as Visitors.OfStore) : decoded;
  }
  if (schema.schemas.length > 0) return decodeRestricted(schema, plain, where, store);
  if (!(plain instanceof Map) || plain.size !== 1) {
    throw new DecodeError("a value of any schema is {schema: value}, its schema a basic scalar's tag or a registered schema's name",
      { path: path(...where) });
  }
  const [tag, value] = [...plain][0] as [string, unknown];
  const scalar = Schemas.SCALAR_TYPES.find((t) => new Schemas.OfScalar.Data(t).tag === tag);
  if (scalar !== undefined) return decode(new Schemas.OfScalar.Data(scalar), value, [...where, tag as string], store);
  let registered: unknown;
  try {
    registered = (store as Visitors.OfStore).registered(tag as string);
  } catch { // a store's registered refuses a name it does not hold
    throw new DecodeError(`no schema registered as ${repr(tag)}`, { path: path(...where, tag as string) });
  }
  const valueKind = (registered instanceof Schemas.OfObject.Data && !registered.ref) || registered instanceof Schemas.OfUnion.Data
    || registered instanceof Schemas.OfIntersection.Data || registered instanceof Schemas.OfContainer.Data;
  if (!valueKind) throw new DecodeError(`${repr(tag)} is not a value's schema`, { path: path(...where, tag as string) });
  return new Assigned(tag as string, decode(registered as Schemas.OfAny.Data, value, [...where, tag as string], store), store as Visitors.OfStore);
}

/** An index read from its plain form: a scalar, or a value object index as the array of its properties. */
function decodeIndex(schema: Schemas.OfContainer.Data, plain: unknown, where: Where): unknown {
  const held = schema.index;
  if (held instanceof Schemas.OfScalar.Data) return decode(held, plain, where);
  if (schema.arrangement === "entries") {
    throw new DecodeError("a container whose index is neither ordered nor hashable is not read from snapshots yet", { path: path(...where) });
  }
  if (plain instanceof Map && plain.has(SCHEMA)) { // a container's index is held by its own schema only
    throw new DecodeError(`an index is a value of its container's index schema, never marked with ${SCHEMA}`,
      { path: path(...where, SCHEMA) });
  }
  const record = decode(held as Schemas.OfAny.Data, plain, where) as DecodedRecord;
  const names = [...(held as Schemas.OfObject.Data).properties.keys()];
  const missing = names.filter((name) => !record.values.has(name));
  if (missing.length > 0) {
    throw new DecodeError(`an index has every property of its value object; ${repr(missing)} are not set`, { path: path(...where) });
  }
  return names.map((name) => record.values.get(name));
}

/** A container read from the plain form its arrangement writes (see `container`); a dense one of several int indices
 * nested or flat, whichever it is. */
function decodeContainer(schema: Schemas.OfContainer.Data, plain: unknown, where: Where,
  store: Visitors.OfStore | null = null): DecodedElements {
  const items: [unknown, unknown][] = [];
  const element = (index: unknown, value: unknown, at: Where): void => {
    if (value !== null) {
      items.push([index, within(elementAt(index), () => decode(schema.element as Schemas.OfAny.Data, value, at, store))]);
    }
  };
  const names = tensor(schema);
  const arrangement = schema.arrangement;
  const held = schema.index;
  if (arrangement === "dense" && ints(schema)) {
    if (!Array.isArray(plain)) throw new DecodeError(`a dense container must be a list, got ${typeName(plain)}`, { path: path(...where) });
    plain.forEach((value, i) => element(BigInt(i), value, [...where, i]));
  } else if (arrangement === "dense" && names !== null) {
    if (plain instanceof Map && plain.size === 2 && plain.has("shape") && plain.has("items")) { // flat, with its shape
      const shape = plain.get("shape");
      const flat = plain.get("items");
      const sizes = Array.isArray(shape) ? shape : [];
      const product = sizes.reduce((p: number, n) => p * Number(n), 1);
      if (!(Array.isArray(shape) && shape.length === names.length && shape.every((n) => typeof n === "bigint" && n >= 0n)
        && Array.isArray(flat) && flat.length === product)) {
        throw new DecodeError(`a flat container's shape is ${names.length} sizes, and its items as many as they make`, { path: path(...where) });
      }
      let cells: bigint[][] = [[]];
      for (const size of shape as bigint[]) cells = cells.flatMap((cell) => Array.from({ length: Number(size) }, (_, i) => [...cell, BigInt(i)]));
      cells.forEach((cell, i) => element(cell, (flat as unknown[])[i], [...where, "items", i]));
    } else {
      const nested = (value: unknown, prefix: bigint[], at: Where): void => {
        if (prefix.length === names.length) element(prefix, value, at);
        else if (!Array.isArray(value)) {
          throw new DecodeError(`a container of ${names.length} indices nests ${names.length} lists`, { path: path(...at) });
        } else value.forEach((inner, i) => nested(inner, [...prefix, BigInt(i)], [...at, i]));
      };
      nested(plain, [], where);
    }
  } else if (arrangement === "sparse" && (ints(schema) || names !== null)) {
    if (!Array.isArray(plain)) {
      throw new DecodeError(`a sparse container must be a list of blocks, got ${typeName(plain)}`, { path: path(...where) });
    }
    plain.forEach((block, b) => {
      if (!(block instanceof Map) || block.size !== 2 || !block.has("at") || !Array.isArray(block.get("items"))) {
        throw new DecodeError("a block is {'at': index, 'items': [element, ...]}", { path: path(...where, b) });
      }
      const start = decodeIndex(schema, block.get("at"), [...where, b, "at"]);
      (block.get("items") as unknown[]).forEach((value, i) => {
        const index = ints(schema) ? (start as bigint) + BigInt(i)
          : [...(start as bigint[]).slice(0, -1), ((start as bigint[]).at(-1) as bigint) + BigInt(i)];
        element(index, value, [...where, b, "items", i]);
      });
    });
  } else if (arrangement === "dict" && held instanceof Schemas.OfScalar.Data && held.type === String) {
    if (!(plain instanceof Map)) {
      throw new DecodeError(`a container keyed by text must be a mapping, got ${typeName(plain)}`, { path: path(...where) });
    }
    for (const [key, value] of plain as PlainMap) element(key, value, [...where, key]);
  } else {
    if (!Array.isArray(plain)) throw new DecodeError(`a container must be a list, got ${typeName(plain)}`, { path: path(...where) });
    plain.forEach((entry, i) => {
      if (!(entry instanceof Map) || [...entry.keys()].some((k) => k !== "index" && k !== "element") || !entry.has("index")) {
        throw new DecodeError("an entry of a container is {'index': index, 'element': element}", { path: path(...where, i) });
      }
      element(decodeIndex(schema, entry.get("index"), [...where, i, "index"]), entry.get("element") ?? null, [...where, i, "element"]);
    });
  }
  return new DecodedElements(schema, items);
}

/** For messages, per record kind: a value of it, its schema, and what its properties are. */
function recordNames(schema: RecordSchema): [string, string, string] {
  if (schema instanceof Schemas.OfUnion.Data) return ["a union value", "the union", "branch"];
  if (schema instanceof Schemas.OfIntersection.Data) return ["an intersection value", "the intersection", "part"];
  return ["a value object", "the value object", "property"];
}

/** Whether an entry's keys are those a path's step gives, equal as plain data. */
function sameKeys(properties: Map<string, unknown>, keys: PlainMap): boolean {
  return properties.size === keys.size && [...keys].every(([name, value]) => properties.has(name)
    && Proxies.scalarKey(properties.get(name)) === Proxies.scalarKey(value));
}

/** A schema object's path as plain data: each step's adjacency and the name its entry gives (object
 * identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided)). `DecodeError` where it is not one. */
export function _schemaSteps(plain: unknown, where: Where): [string, string][] {
  const [singleton, steps] = stepsOf(plain, where);
  if (singleton !== ROOT || steps.some(([, o, keys]) => o !== "" || keys.size !== 1 || typeof keys.get("name") !== "string")) {
    throw new DecodeError("a schema object's path starts from the root module, '.', and each step names an entry, "
      + "{'i': adjacency, 'o': '', 'properties': {'name': name}}", { path: path(...where) });
  }
  return steps.map(([i, , keys]) => [i, keys.get("name") as string]);
}

/** The object a path names in `store`, or null: a schema object from the root module (`Builders.Store.held`), a
 * singleton, or through its owner's entries, the one whose keys the path's last step gives and whose other end's owner
 * adjacency is `o`: one the store holds, a cache layer's among them, which loads nothing. */
function byPath(store: any, plain: unknown, where: Where): unknown {
  const [singleton, steps] = stepsOf(plain, where);
  if (singleton === ROOT) return store._at(_schemaSteps(plain, where));
  if (steps.length === 0) return store._singletons.get(singleton) ?? null;
  const owner = byPath(store, ownerPath(singleton, steps), where);
  return owner === null ? null : ownedBy(owner, steps[steps.length - 1]!);
}

/** The path of the owner of the object at the path of `singleton` and `steps`. */
function ownerPath(singleton: string, steps: Step[]): PlainMap {
  return pathFrom(singleton, steps.slice(0, -1));
}

/** The object `owner` owns by the path's last step, among the objects present: through the relation of the owner's
 * adjacency `i`, where it has one by that name, by the step's keys and the owned object's owner adjacency `o`; else
 * null. Keys are compared first, so that no other object is read to be told apart. */
function ownedBy(owner: unknown, step: Step): unknown {
  const [i, o, keys] = step;
  const tables = Proxies._entries_of(owner);
  const adjacency = (Proxies._innerOf(owner)._schema as Schemas.OfObject.Data).adjacencies.get(i);
  for (const table of adjacency === undefined ? tables.values() : [tables.get(adjacency.relation!) ?? new Map()]) {
    for (const entry of table.values()) {
      const state = Proxies._innerOf(entry);
      if (!sameKeys(state._properties, keys)) continue;
      for (const [link, target] of state._links) {
        if (target === owner || !(Proxies._innerOf(target) instanceof Proxies._internals._ObjectData)) continue;
        const schema = Proxies._innerOf(target)._schema as Schemas.OfObject.Data;
        const owned = [...schema.adjacencies.values(), ...schema.anonymous]
          .some((a) => a.owner && a.name === o && a.relation === state._relation && a.me === link);
        if (owned) return target;
      }
    }
  }
  return null;
}

/** The `Visitors.OfAny` method that selects a record kind. */
function selectOf(kind: unknown): "as_object" | "as_union" | "as_intersection" {
  return kind === Schemas.OfUnion.Data ? "as_union" : kind === Schemas.OfIntersection.Data ? "as_intersection" : "as_object";
}

/** Whether a visitor's members are a union's branches or an intersection's parts, each of its own schema's kind, rather
 * than properties. */
function holdsMembers(visitor: any): boolean {
  const schema = visitor.as_schema();
  return schema instanceof Schemas.OfUnion.Data || schema instanceof Schemas.OfIntersection.Data;
}

/** Writes a decoded value into the member `name`: a scalar, a value object, union value or intersection value. */
function set(visitor: any, name: string, value: unknown): void {
  const member = visitor[name];
  if (value instanceof Assigned && holdsMembers(visitor)) member(value.make());
  else if (value instanceof Assigned) member.as_value(value.make());
  else if (value instanceof DecodedElements) {
    if (holdsMembers(visitor)) member((held: any) => fillElements(held, value));
    else member.as_value((a: any) => a.as_container((held: any) => fillElements(held, value)));
  } else if (!(value instanceof DecodedRecord)) member(value);
  else if (holdsMembers(visitor)) member((held: any) => build(held, value));
  else member.as_value((a: any) => a[selectOf(value.schema.constructor)]((held: any) => build(held, value)));
}

/** Writes a decoded container through its builder, each element at its index, over what it held there. */
function fillElements(held: any, elements: DecodedElements): any {
  for (const [index, value] of elements.items) put(held.at(index), value);
  return held;
}

/** Writes a decoded value through a `Visitors.OfAny`: a scalar, a value object, union value or intersection value, or a
 * container. */
function put(element: any, value: unknown): void {
  if (value instanceof Assigned) {
    const made = value.make();
    const schema = made.as_schema();
    if (Proxies._is_parameter(made)) element.as_parameter(made); // in the element's place (CAP-312)
    else element[schema instanceof Schemas.OfContainer.Data ? "as_container" : selectOf(schema.constructor)](made);
  } else if (value instanceof DecodedElements) element.as_container((held: any) => fillElements(held, value));
  else if (value instanceof DecodedRecord) element[selectOf(value.schema.constructor)]((held: any) => build(held, value));
  else element.as_scalar(value);
}

// --- Snapshots: a store as two transactions ([CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md)) ---

/** A member of a snapshot a store ignored on reading it: where it is, and why (`FromPlain(store).Snapshot`). */
export interface Ignored {
  path: string;
  reason: string;
}

/** Which of a symbol's entries a snapshot's spec writes, by what they link; all where null. */
type Wanted = ((target: any) => boolean) | null;

/** A store's snapshot: two transactions (object identity 45, 101 in [CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md#decided); Store overhaul, 4f-4), each one
 * upsert, the first of its schemas, the second of its data, so that a schema the store held before is extended when the
 * first commits, before the second's data uses it. The first's symbols are its schemas with a name of their own, each a
 * symbol of its meta-schema, found by its name (86); the second's, every object its singletons reach, and what the
 * entries of an extension's relations linking its schemas reach. A schema the store was made holding is a symbol only to
 * write the entries of an extension's relations it holds. Each symbol's spec gives its properties and its named
 * adjacencies' entries, each entry once, from the first symbol that holds it; a schema object with no name of its own is
 * defined where it is linked; an object neither transaction holds is referred to by its path. */
class StoreSnapshot {
  private readonly store: Builders.Store;
  private readonly names: Ref;
  /** Each object the transaction being written holds: its symbol. */
  private numbers = new Map<unknown, number>();
  /** Each entry written, by what tells it apart: how often. */
  private readonly written = new Map<string, number>();
  /** Each object and relation an entry's key names: its number. */
  private readonly ids = new Map<unknown, number>();

  constructor(store: Visitors.OfStore) {
    if (!(store instanceof Builders.Store)) {
      throw new TypeError("a snapshot is of a Builders.Store, which holds its schemas and its modules");
    }
    this.store = store;
    this.names = _names(store);
  }

  /** A visitor of a schema object: its builder, read-only. */
  private reader(value: any): any {
    const builder = Builders._builder_for(value) as new (...args: unknown[]) => unknown;
    return new builder(value, false, this.store);
  }

  /** The object a visitor visits: a schema object's data, or data's proxy. */
  private original(visitor: any): any {
    return Builders._linked(visitor) ?? visitor;
  }

  private isSchema(visitor: any): boolean {
    return !Proxies._is_data(visitor);
  }

  private id(value: unknown): number {
    if (!this.ids.has(value)) this.ids.set(value, this.ids.size);
    return this.ids.get(value)!;
  }

  /** The object an entry links at `link`, as a visitor; a schema object the store does not hold is refused: there are no
   * foreign schemas. */
  private target(entry: any, link: string, where: string): any {
    let target = entry[link];
    if (Builders._builder_for(target) !== null) {
      target = this.reader(target); // a schema object a proxy's entry links (an extension's)
    } else {
      const linked = Builders._linked(target); // a schema object's entry: what it links, read
      target = linked !== null ? this.reader(linked) : Builders._linked_data(target) ?? target;
    }
    const held: any = Builders._linked(target);
    if (held !== null && !this.store.holds(held)) {
      const shown = held.name || `_${held.constructor.name}`;
      throw new ValueError(`${where} links ${shown}, a schema the store does not hold: there are no foreign schemas`);
    }
    return target;
  }

  /** Where an entry is, in a message: the object whose adjacency holds it, and its relation. */
  private where(visitor: any, adjacency: any): string {
    const steps: [string, string][] | null = this.isSchema(visitor) ? this.store._path(this.original(visitor)) : null;
    const shown = steps !== null && steps.length > 0 ? steps.map(([, name]) => name).join(".")
      : this.store.name_of(visitor.as_schema());
    return `${shown}, ${adjacency.relation.name},`;
  }

  /** Each named adjacency of an object that holds entries, with them: data's in the order written (`sorted`), a schema
   * object's as held. */
  private entries(visitor: any): [string, Schemas.OfAdjacency.Data, any[]][] {
    const out: [string, Schemas.OfAdjacency.Data, any[]][] = [];
    for (const [name, adjacency] of visitor.as_schema().adjacencies as Map<string, Schemas.OfAdjacency.Data>) {
      let entries = [...visitor[name]];
      if (entries.length > 0 && !this.isSchema(visitor)) {
        const properties = (adjacency.relation as Schemas.OfRelation.Data).entry.properties;
        const rows = entries.map((e) => new Map([...properties].map(([n, p]) => [n, value(e[n], p.schema, this.names)[1]])));
        entries = sorted(adjacency, entries, rows);
      }
      if (entries.length > 0) out.push([name, adjacency, entries]);
    }
    return out;
  }

  /** What tells an entry apart, whichever end it is read from: its relation, what it links, its properties. */
  private key(visitor: any, adjacency: any, entry: any): string {
    const relation: Schemas.OfRelation.Data = adjacency.relation;
    const where = this.where(visitor, adjacency);
    const links = sortedStrings([...relation.entry.links.keys()]).map((link) => [link, this.identity(link === adjacency.me
      ? visitor : this.target(entry, link, where))]);
    const values = [...relation.entry.properties].map(([n, p]) => [n, _symbol(value(entry[n], p.schema, this.names)[1])]);
    return JSON.stringify([this.id(relation), links, values]);
  }

  /** What tells apart what an entry links: the object, or the parameter a parameter reference in its place designates
   * (CAP-312). */
  private identity(target: any): unknown {
    const parameter = Proxies._parameter_in(target);
    return parameter === null ? this.id(this.original(target)) : Proxies._link_key(parameter);
  }

  /** The entries not written yet from another end, each counted written. */
  private fresh(visitor: any, adjacency: any, entries: any[]): any[] {
    const fresh: any[] = [];
    const seen = new Map<string, number>();
    for (const entry of entries) {
      const key = this.key(visitor, adjacency, entry);
      seen.set(key, (seen.get(key) ?? 0) + 1);
      if (seen.get(key)! > (this.written.get(key) ?? 0)) fresh.push(entry);
    }
    for (const [key, count] of seen) this.written.set(key, Math.max(this.written.get(key) ?? 0, count));
    return fresh;
  }

  /** What an entry links, as a link set refers to it: a symbol, a path, or, a schema object with no name of its own,
   * its definition where it is linked. */
  private refer(target: any): Writer {
    const parameter = Proxies._parameter_in(target);
    if (parameter !== null) return _to_parameter(Proxies._durable(parameter)); // in the object's place (CAP-312)
    const number = this.numbers.get(this.original(target));
    if (number !== undefined) return _to_symbol(String(number));
    const original = this.original(target); // not a symbol: a schema object, as every object the snapshot reaches is one
    if (Builders._named(original) || this.store.framework(original)) return _to_path(Paths.of(original));
    return _to_definition(this.store.name_of(target.as_schema()), this.members(target, null));
  }

  /** What a spec gives of an object, as clauses written through the `Mutations` builders: its properties set, a
   * pattern's spec among them, each read through its visitor, then its named adjacencies' entries not yet written;
   * `wanted` chooses the entries an extension's relations add (a schema the store was made holding). */
  private members(visitor: any, wanted: Wanted): Writer[] {
    const store = this.store;
    const framework = this.isSchema(visitor) && store.framework(this.original(visitor));
    const clauses: Writer[] = [...visitor.as_properties]
      .filter((prop: any) => !framework || prop.as_schema().name === "name")
      .map((prop: any) => _clause_property(prop.as_schema().name, _held_by(store, prop, prop.as_schema().schema)));
    const held: any = this.isSchema(visitor) ? this.original(visitor) : null;
    if (held instanceof Builders._ModuleData && held.name === null) clauses.unshift(_clause_property("name", null)); // the root module: no name
    for (const [name, adjacency, entries] of this.entries(visitor)) {
      const relation = adjacency.relation as Schemas.OfRelation.Data;
      if (framework && store.framework(relation)) continue; // the store's own, between its own schemas: never written
      const others = [...relation.entry.links.keys()].filter((link) => link !== adjacency.me);
      const where = this.where(visitor, adjacency);
      const kept = entries.filter((entry) => wanted === null || wanted(this.target(entry, others[0]!, where)));
      const written: Writer[] = this.fresh(visitor, adjacency, kept).map((entry) => {
        const parts = others.map((link) => _part_link(link, this.refer(this.target(entry, link, where))));
        for (const [n, prop] of relation.entry.properties) {
          const value = _held_by(store, entry[n], prop.schema);
          if (value !== null) parts.push(_part_property(n, value));
        }
        return _entry_of(parts);
      });
      if (written.length > 0) clauses.push(_clause_adjacency(name, "insert", written));
    }
    return clauses;
  }

  /** One transaction of one upsert over `symbols`, each an object and which of its entries the spec writes. */
  private transaction(symbols: [any, Wanted][]): PlainMap {
    this.numbers = new Map(symbols.map(([visitor], number) => [this.original(visitor), number]));
    const items: Writer[] = [];
    symbols.forEach(([visitor, wanted], number) => {
      const clauses = this.members(visitor, wanted);
      if (clauses.length > 0) items.push(_spec_item([[String(number), clauses]]));
    });
    const held = Object.fromEntries(symbols.map(([visitor], number) => [String(number), visitor.as_schema()]));
    const spec = items.length > 0 ? _spec_of(this.store, items) : null;
    const transaction = (this.store as any).Mutations.OfTransaction((t: any) => t.mutations([(mu: any) => mu.upsert((u: any) =>
      u.exists([(p: any) => spec === null ? p.symbols(held) : p.symbols(held).spec(spec)]))]));
    return new Expression(this.store).object(transaction);
  }

  run(): PlainData[] {
    const store: any = this.store;
    const heldIn: any[] = [store.module()]; // the root module, then what each module holds, in order, nested
    const placed = new Set<unknown>([store.module()]);
    const visit = (module: any): void => {
      for (const held of module.schemas.values()) {
        if (placed.has(held) || store.framework(held)) continue;
        placed.add(held);
        heldIn.push(held);
        if (held instanceof Builders._ModuleData) visit(held);
      }
    };
    visit(store.module());
    heldIn.push(...(store.names() as string[]).map((name) => store.registered(name)) // a schema no module holds: none, as built
      .filter((held: unknown) => !placed.has(held) && !store.framework(held)));
    const schemas = heldIn.map((held) => this.reader(held));
    const framework = [...store._objects].filter((held) => store.framework(held) && Builders._named(held))
      .map((held) => this.reader(held));
    const isData = (target: any): boolean => !this.isSchema(target);
    const ours = (target: any): boolean => !isData(target) && !store.framework(this.original(target));
    const extending: [any, Wanted][] = framework.filter((v) => this.linked(v, false).length > 0)
      .map((v) => [v, (t: any) => !isData(t)]);
    const first = this.transaction([...schemas.map((v: any): [any, Wanted] =>
      [v, this.original(v) instanceof Builders._ModuleData ? ours : (t: any) => !isData(t)]), ...extending]);
    const reached: any[] = [];
    const met = new Set<unknown>();
    const reach = (value: unknown): void => {
      if (!met.has(value)) {
        met.add(value);
        reached.push(value);
      }
    };
    for (const singleton of store._singletons.values()) reach(singleton);
    const holders = [...schemas, ...framework].filter((v) => this.linked(v, true).length > 0);
    for (const visitor of holders) for (const target of this.linked(visitor, true)) reach(target);
    for (let position = 0; position < reached.length; position++) {
      for (const [, adjacency, entries] of this.entries(reached[position])) {
        for (const entry of entries) {
          for (const link of (adjacency.relation as Schemas.OfRelation.Data).entry.links.keys()) {
            if (link === adjacency.me) continue;
            const target = this.target(entry, link, this.where(reached[position], adjacency));
            if (isData(target)) reach(target);
          }
        }
      }
    }
    const second = this.transaction([...reached.map((v): [any, Wanted] => [v, null]),
      ...holders.map((v): [any, Wanted] => [v, isData])]);
    return [first, second];
  }

  /** What a schema object's entries of an extension's relations link: data (`data`), or schema objects. */
  private linked(visitor: any, data: boolean): any[] {
    const found: any[] = [];
    for (const [, adjacency, entries] of this.entries(visitor)) {
      const relation = adjacency.relation as Schemas.OfRelation.Data;
      if (this.store.framework(relation)) continue;
      for (const entry of entries) {
        for (const link of relation.entry.links.keys()) {
          if (link === adjacency.me) continue;
          const target = this.target(entry, link, this.where(visitor, adjacency));
          if (this.isSchema(target) !== data) found.push(target);
        }
      }
    }
    return found;
  }
}

/** A schema object's path as plain data (object identity 81 in [CAP-123: schema objects identified by path](mbse:mbse-basis/docs/capabilities/CAP-123.md#decided)): from the root module, the singleton
 * `"."`, each step through a keyed adjacency, by name. */
function schemaPath(steps: [string, string][]): PlainMap {
  return pathFrom(ROOT, steps.map(([i, name]): Step => [i, "", new Map([["name", name]])]));
}

/** Snapshots read, each keyed afresh. */
let snapshots = 0;

/** Plain data copied, so that what is dropped from it leaves what the caller holds as it is. */
function copied(plain: unknown): unknown {
  if (plain instanceof Map) return new Map([...plain].map(([key, item]) => [key, copied(item)]));
  return Array.isArray(plain) ? plain.map(copied) : plain;
}

/** Reads a store's snapshot (`StoreSnapshot`): executes each transaction in order, each a transaction of its own, or
 * within the one open, and gives the objects the last binds, its data, which the caller holds. What needs an
 * extension the store lacks, a member of a schema it was made holding, is ignored, and added to `ignored`, where given
 * (Store overhaul, Decided, 19). */
function readSnapshot(store: any, transactions: unknown, ignored: Ignored[] | null): unknown[] {
  if (!(store instanceof Builders.Store)) {
    throw new TypeError("a snapshot is read into a Builders.Store, which holds its schemas and its modules");
  }
  if (!Array.isArray(transactions)) throw new DecodeError("expected a snapshot, a list of transactions", { path: "$" });
  const kept = ignored ?? []; // ignored, kept or not
  let bound: unknown[] = [];
  store._restoring += 1; // it restores what the store held, its records included: no write of its own (Provenance)
  try {
    transactions.forEach((given, i) => {
      const plain = copied(given); // what an extension the store lacks needs is dropped from a copy
      const terms = plain instanceof Map ? plain.get("mutations") : undefined;
      const upsert = Array.isArray(terms) && terms.length === 1 && terms[0] instanceof Map ? terms[0].get("upsert")
        : undefined;
      if (upsert instanceof Map) upsert.set("key", `\0snapshot ${++snapshots}`);
      const schema = store.registered("Mutations.OfTransaction");
      const transaction = (store as any).Mutations.OfTransaction((t: any) => built(store, t, schema, plain, [i], kept));
      const frames = store._joined(() => Transactions._execute(store, transaction));
      bound = [...frames[0]!.values()].filter((target) => Proxies._is_data(target));
    });
  } finally {
    store._restoring -= 1;
  }
  return bound;
}

/** A transaction's expression as the wire carries it, nested (object identity 56 in [CAP-129: journals replayed by execution](mbse:mbse-basis/docs/capabilities/CAP-129.md#decided); Store overhaul,
 * 4f): an object as a mapping of its properties and its named adjacencies' entries. An entry of a relation of one other
 * link and no properties is written as what it links, the peer shorthand; of one other link and one property (a name),
 * its adjacency as a mapping of that property to what it links; any other as a mapping of its other links and its
 * properties. What it links is nested where it has no path (a term, linked from one place; a schema object with no name
 * of its own), tagged with its kind where its link is a kind union, or with its schema's name where several schemas
 * fill its link; else referred to by its path, as a `References.OfObject` marked with its schema's name,
 * `{"$schema": "References.OfObject", "path": path}`, since a reader cannot tell a reference written bare from an object
 * nested in its place. A pattern's spec is written within its symbols' schemas (`_spec_plain`). */
class Expression {
  private readonly names: Ref;
  /** What it nested, each once. */
  private readonly met = new Set<unknown>();

  constructor(private readonly store: any, flat = false) {
    this.names = new Document(store, flat).ref;
  }

  private reader(value: any): any {
    const builder = Builders._builder_for(value) as new (...args: unknown[]) => unknown;
    return new builder(value, false, this.store);
  }

  object(visitor: any): PlainMap {
    const schema = visitor.as_schema();
    const out: PlainMap = new Map();
    const pattern = Builders._linked(visitor) instanceof Schemas.OfPattern.Data;
    for (const prop of visitor.as_properties) {
      const name = prop.as_schema().name;
      out.set(name, pattern && name === "spec" ? _spec_plain(this.store, visitor._working.symbols, prop, this.names)
        : value(prop, prop.as_schema().schema, this.names)[1]);
    }
    for (const [name, adjacency] of schema.adjacencies as Map<string, Schemas.OfAdjacency.Data>) {
      const entries = [...visitor[name]];
      if (entries.length > 0) out.set(name, this.entries(entries, adjacency));
    }
    return out;
  }

  private entries(entries: any[], adjacency: Schemas.OfAdjacency.Data): PlainData {
    const relation = adjacency.relation as Schemas.OfRelation.Data;
    const others = [...relation.entry.links.keys()].filter((link) => link !== adjacency.me);
    const props = [...relation.entry.properties];
    if (others.length === 1 && props.length === 0) return entries.map((entry) => this.linked(entry, relation, others[0]!));
    if (others.length === 1 && props.length === 1) { // keyed by a name: no relation the expressions link has another key
      return new Map(entries.map((entry) => [entry[props[0]![0]].get(), this.linked(entry, relation, others[0]!)]));
    }
    return entries.map((entry) => {
      const out: PlainMap = new Map(others.map((link) => [link, this.linked(entry, relation, link)]));
      for (const [name, prop] of props) {
        const [present, plain] = value(entry[name], prop.schema, this.names);
        if (present) out.set(name, plain);
      }
      return out;
    });
  }

  private linked(entry: any, relation: Schemas.OfRelation.Data, link: string): PlainData {
    let target = entry[link];
    const parameter = Proxies._parameter_in(target);
    if (parameter !== null) return _marked(this.store, parameter); // in the place of the object it links (CAP-312)
    if (Builders._builder_for(target) !== null) {
      target = this.reader(target);
    } else {
      const linked = Builders._linked(target);
      target = linked !== null ? this.reader(linked) : Builders._linked_data(target) ?? target;
    }
    if (!Proxies._is_data(target)) { // data an expression links is its terms, each nested
      const steps = this.store._path(Builders._linked(target));
      if (steps !== null) return new Map<string, PlainData>([[SCHEMA, REFERENCE], ["path", schemaPath(steps)]]);
    }
    const held = Builders._linked(target) ?? target;
    if (this.met.has(held)) throw new ValueError("an expression links one of its terms from two places: it is written as a tree");
    this.met.add(held);
    const body = this.object(target);
    const own = target.as_schema();
    const kinds = Proxies._linkKinds(relation, link);
    if (kinds !== null) return new Map([[[...kinds].find(([, kind]) => Schemas.is_a(own, kind))![0], body]]);
    return fillers(this.store, relation, link).length === 1 ? body : new Map([[this.store.name_of(own), body]]);
  }
}

/** Builds, through `visitor`, the object an expression's nested form gives (`Expression`). */
function built(store: any, visitor: any, schema: any, body: unknown, where: Where, ignored: Ignored[] | null = null): any {
  if (!(body instanceof Map)) {
    throw new DecodeError(`expected an object of ${schema.name}, a mapping of its members`, { path: path(...where) });
  }
  const pattern = schema === store.registered("Schemas.OfPattern");
  for (const [name, plain] of body as PlainMap) {
    const at = [...where, name];
    if (name === "spec" && pattern) continue; // read within its symbols' schemas, once they are read
    if (schema.properties.has(name)) set(visitor, name, decode(schema.properties.get(name).schema, plain, at, store));
    else if (schema.adjacencies.has(name)) visitor[name](given(store, schema.adjacencies.get(name), plain, at, ignored));
    else throw new DecodeError(`${repr(name)} is not a member of ${schema.name}`, { path: path(...at) });
  }
  if (body.has("spec") && pattern) {
    checkedSpec(store, visitor._working.symbols, body.get("spec"), [...where, "spec"], ignored);
    visitor.spec(_spec_value(store, _spec_read(store, visitor._working.symbols, body.get("spec"), [...where, "spec"])));
  }
  return visitor;
}

const SPEC = "expected a spec's mutations: as_property {name, mutations}, as_adjacency {name, mutations}, an entry {mutations}";

/** Checks a spec read from the wire before anything is written, so that a document refused writes nothing and says where:
 * each symbol the pattern's, each member its object's schema's, each value decoded against its schema. */
function checkedSpec(store: any, symbols: Map<string, any>, spec: unknown, where: Where, ignored: Ignored[] | null = null): void {
  if (!Array.isArray(spec)) throw new DecodeError("expected a list of what holds of a frame, by symbol", { path: path(...where) });
  spec.forEach((item, i) => {
    if (!(item instanceof Map)) {
      throw new DecodeError("expected a mapping of symbols to their objects' mutations", { path: path(...where, i) });
    }
    for (const [symbol, members] of item as PlainMap) {
      const held = symbols.get(symbol);
      if (held === undefined) throw new DecodeError(`${repr(symbol)} is not a symbol of the pattern`, { path: path(...where, i, symbol) });
      let schema: any; // its own schema, or that of the object its reference designates (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))
      try {
        schema = Transactions._recordedSchema(store, symbol, held);
      } catch (error) { // a TypeError or a LookupError
        throw new DecodeError((error as Error).message, { path: path(...where, i, symbol) });
      }
      checkedMembers(store, schema, members, [...where, i, symbol], symbols, ignored);
    }
  });
}

/** Checks what a spec gives of an object of `schema` (`checkedSpec`): a fault in its shape is reported where it is
 * found, as what a spec's mutations are. A member a schema the store was made holding lacks, which an extension the store
 * lacks gives, is dropped and added to `ignored`, where given (Store overhaul, Decided, 19). */
function checkedMembers(store: any, schema: any, members: unknown, where: Where, symbols: Map<string, any>,
  ignored: Ignored[] | null = null): void {
  const dropped: number[] = [];
  (Array.isArray(members) ? members : [null]).forEach((member, j) => {
    const at = [...where, j];
    if (!(member instanceof Map) || member.size !== 1) throw new DecodeError(SPEC, { path: path(...at) });
    const [kind, body] = [...(member as Map<string, any>)][0]!;
    try {
      const [name, verbs] = [body.get("name"), body.get("mutations")];
      if (verbs === undefined) throw new TypeError(SPEC);
      if (kind === "as_property" && schema.properties.has(name)) {
        checkedValues(store, schema.properties.get(name).schema, verbs, [...at, kind, "mutations"]);
      } else if (kind === "as_adjacency" && schema.adjacencies.has(name)) {
        const relation = schema.adjacencies.get(name).relation;
        verbs.forEach((verb: Map<string, any>, k: number) => {
          const [verbKind, verbBody] = [...verb][0]!;
          if (!["insert", "remove", "clear"].includes(verbKind)) throw new TypeError(SPEC);
          (verbKind === "clear" ? [] : verbBody.get("entries")).forEach((e: Map<string, any>, n: number) => { // clear: none
            e.set("mutations", e.get("mutations").filter((item: Map<string, any>, i: number) => checkedEntry(store, name,
              relation, item, [...at, kind, "mutations", k, verbKind, "entries", n, "mutations", i], symbols, ignored)));
          });
        });
      } else if (ignored !== null && store.framework(schema)) {
        ignored.push({ path: path(...at, kind), reason: `${schema.name} has no ${kind.slice(3)} ${repr(name)}` });
        dropped.push(j);
      } else {
        throw new DecodeError(`${schema.name} has no ${kind.slice(3)} ${repr(name)}`, { path: path(...at, kind) });
      }
    } catch (error) {
      if (error instanceof DecodeError) throw error;
      throw new DecodeError(SPEC, { path: path(...at) });
    }
  });
  for (const j of dropped.reverse()) (members as unknown[]).splice(j, 1);
}

function checkedValues(store: any, schema: any, verbs: Map<string, any>[], where: Where): void {
  verbs.forEach((verb, k) => {
    if (verb.has("set")) decode(schema, verb.get("set").get("value"), [...where, k, "set", "value"], store);
  });
}

/** Checks one of an entry's mutations: its property's value, or what its link refers to or defines; whether it is kept,
 * a property a relation the store was made holding lacks dropped where `ignored` is given. */
function checkedEntry(store: any, adjacency: string, relation: any, member: Map<string, any>, where: Where,
  symbols: Map<string, any>, ignored: Ignored[] | null = null): boolean {
  const [kind, body] = [...member][0]!;
  const at = [...where, kind];
  if (kind === "as_property" && relation.entry.properties.has(body.get("name"))) {
    checkedValues(store, relation.entry.properties.get(body.get("name")).schema, body.get("mutations"), [...at, "mutations"]);
  } else if (kind === "as_link" && relation.entry.links.has(body.get("name"))) {
    const given: Map<string, any> = body.get("mutations")[0].get("set") ?? new Map();
    const ref: Map<string, any> = given.get("reference") ?? new Map();
    if (given.has("def")) {
      const definition = given.get("def");
      checkedMembers(store, store.registered(definition.get("schema")), definition.get("mutations"),
        [...at, "mutations", 0, "set", "def", "mutations"], symbols, ignored);
    } else if (ref.has("symbol") && !symbols.has(ref.get("symbol"))) {
      throw new DecodeError(`${repr(ref.get("symbol"))} is not a symbol of the pattern`,
        { path: path(...at, "mutations", 0, "set", "reference", "symbol") });
    } else if (_is_marked(ref)) {
      _unmarked(store, ref, [...at, "mutations", 0, "set", "reference"]);
    } else if (ref.has("path")) {
      stepsOf(ref.get("path"), [...at, "mutations", 0, "set", "reference", "path"]);
    }
  } else if (ignored !== null && kind === "as_property" && store.framework(relation)) {
    ignored.push({ path: path(...at), reason: `an entry of ${repr(adjacency)} has no property ${repr(body.get("name"))}` });
    return false;
  } else {
    throw new DecodeError(`an entry of ${repr(adjacency)} has no ${kind.slice(3)} ${repr(body.get("name"))}`, { path: path(...at) });
  }
  return true;
}

/** An adjacency's entries in an expression's nested form, as its builder takes them: what each links, the peer
 * shorthand; a mapping by the entry's one property; or each entry's links and properties. */
function given(store: any, adjacency: Schemas.OfAdjacency.Data, plain: unknown, where: Where,
  ignored: Ignored[] | null = null): unknown {
  const relation = adjacency.relation as Schemas.OfRelation.Data;
  const others = [...relation.entry.links.keys()].filter((link) => link !== adjacency.me);
  const props = [...relation.entry.properties];
  if (others.length === 1 && props.length === 0) {
    if (!Array.isArray(plain)) throw new DecodeError("expected a list of what the entries link", { path: path(...where) });
    return plain.map((item, i) => itemOf(store, relation, others[0]!, item, [...where, i], ignored));
  }
  if (others.length === 1 && props.length === 1) {
    if (!(plain instanceof Map)) {
      throw new DecodeError(`expected a mapping of each entry's ${props[0]![0]} to what it links`, { path: path(...where) });
    }
    return new Map([...(plain as PlainMap)].map(([key, item]) => [key, itemOf(store, relation, others[0]!, item, [...where, key], ignored)]));
  }
  if (!Array.isArray(plain)) throw new DecodeError("expected a list of entries", { path: path(...where) });
  return plain.map((item, i) => {
    const at = [...where, i];
    if (!(item instanceof Map)) throw new DecodeError("expected an entry, a mapping of its links and properties", { path: path(...at) });
    return (e: any) => {
      for (const [name, value] of item as PlainMap) {
        if (others.includes(name)) e[name](itemOf(store, relation, name, value, [...at, name], ignored));
        else if (relation.entry.properties.has(name)) {
          set(e, name, decode(relation.entry.properties.get(name)!.schema as Schemas.OfAny.Data, value, [...at, name], store));
        } else {
          throw new DecodeError(`${repr(name)} is not a link or property of the entry`, { path: path(...at, name) });
        }
      }
      return e;
    };
  });
}

/** The names of the schemas of what `link` may link: the reference object schema it declares, else each object schema
 * that declares an adjacency to `relation` through it. */
function fillers(store: any, relation: Schemas.OfRelation.Data, link: string): string[] {
  const declared = relation.entry.links.get(link)!.schema;
  if (declared instanceof Schemas.OfObject.Data && declared.ref) return [store.name_of(declared)];
  return store._filling(relation, link);
}

/** What an entry links, in an expression's nested form: the object a path names, or a callback defining one where it is
 * linked, through its kind where the link is a kind union; where several schemas fill the link, the schema object its
 * tag names, built. */
function itemOf(store: any, relation: Schemas.OfRelation.Data, link: string, plain: unknown, where: Where,
  ignored: Ignored[] | null = null): unknown {
  if (_is_marked(plain)) return _unmarked(store, plain as PlainMap, where); // in the place of the object it links (CAP-312)
  if (plain instanceof Map && plain.get(SCHEMA) === REFERENCE && plain.size === 2 && plain.has("path")) {
    const found = byPath(store, plain.get("path"), [...where, "path"]); // a reference, marked: an object nested has no `$schema`
    if (found === null) throw new DecodeError("no object at this path", { path: path(...where, "path") });
    return found;
  }
  const kinds = Proxies._linkKinds(relation, link);
  if (kinds === null) {
    const names = fillers(store, relation, link);
    if (names.length === 1) {
      const linked = store.registered(names[0]);
      return (e: any) => e[link]((x: any) => built(store, x, linked, plain, where, ignored));
    }
    if (!(plain instanceof Map) || plain.size !== 1 || !names.includes([...plain.keys()][0])) {
      throw new DecodeError(`expected an object of one of ${names.join(", ")}, as {schema: object}`, { path: path(...where) });
    }
    const [name, body] = [...(plain as PlainMap)][0]!;
    // several schemas fill the link: schema objects', which it links built
    return built(store, store._meta_builder(name), store.registered(name), body, [...where, name], ignored).create();
  }
  if (!(plain instanceof Map) || plain.size !== 1 || !kinds.has([...plain.keys()][0])) {
    throw new DecodeError(`expected one of the kinds ${[...kinds.keys()].join(", ")}, as {kind: object}`, { path: path(...where) });
  }
  const [kind, body] = [...(plain as PlainMap)][0]!;
  return (e: any) => e[kind]((x: any) => built(store, x, kinds.get(kind), body, [...where, kind], ignored));
}

// --- Entry points ---

function toPlainOfScalar(schema: Schemas.OfScalar.Data, value: Scalar): PlainData {
  return schema.to_plain(value);
}

export interface ToPlainCall {
  (schema: unknown, value: unknown): PlainData;
  OfScalar(schema: Schemas.OfScalar.Data, value: Scalar): PlainData;
  /** A document of `value` alone (`Document`): what it links, by path; a counted object it links is refused. */
  OfObject(schema: Schemas.OfObject.Data, value: Readers.OfObject, uid?: string): PlainMap;
  /** A document of `value` and the counted objects reachable from it (`Document`; object identity 51 in [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md#decided)): one
   * transaction, under `uid` where given. */
  Reachable(schema: Schemas.OfObject.Data, value: Readers.OfObject, uid?: string): PlainMap;
  /** A standalone value as plain data, written as a property holding it writes it: a value object, union value,
   * intersection value or container of `schema`, read through its visitor, or a value of any schema (`OfAny`), of a
   * registered schema or a scalar. */
  Value(schema: unknown, value: unknown): PlainData;
  /** The store's snapshot (`StoreSnapshot`): two transactions, its schemas, then its data ([CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md))
   * . */
  Snapshot(): PlainData[];
  /** A transaction's expression, as the wire carries it (`Expression`): a journal is a list of them. */
  Transaction(transaction: unknown): PlainMap;
}

/** Serializes values to plain data, naming the schemas of objects in `store`: `ToPlain(store)(schema, value)`
 * dispatches on the schema's kind. `{ flat: true }` writes a dense container of several int indices flat, with its
 * shape, rather than as nested arrays; reading takes either. */
export function ToPlain(store: Visitors.OfStore, options: { flat?: boolean } = {}): ToPlainCall {
  const flat = options.flat ?? false;
  const OfObject = (schema: Schemas.OfObject.Data, value: Readers.OfObject, uid?: string): PlainMap =>
    new Document(store, flat).run(schema, value, false, uid);
  const Value = (schema: unknown, value: any): PlainData => {
    const held = schema;
    if (!(held instanceof Schemas.OfAny.Value)) {
      const own = value.as_schema();
      if (!Proxies._refines(own, held)) throw new TypeError(`value is a ${repr(own.name)}, not an instance of the given schema`);
    }
    return anyValue(new Held(value), schema, new Document(store, flat).ref)[1];
  };
  const call = (schema: unknown, value: unknown): PlainData => {
    if (schema instanceof Schemas.OfScalar.Data) return toPlainOfScalar(schema, value as Scalar);
    if (schema instanceof Schemas.OfObject.Data && schema.ref) return OfObject(schema, value as Readers.OfObject);
    if (VALUES.some((kind) => schema instanceof kind)) return Value(schema, value);
    throw new NotImplementedError(`${schemaTypeName(schema)} is not supported by Plain yet`);
  };
  const named = Proxies._derefFirst; // a path names its schema
  return Object.assign(named(call), {
    OfScalar: named(toPlainOfScalar),
    OfObject: named(OfObject),
    Reachable: named((schema: Schemas.OfObject.Data, value: Readers.OfObject, uid?: string): PlainMap =>
      new Document(store, flat).run(schema, value, true, uid)),
    Snapshot: (): PlainData[] => new StoreSnapshot(store).run(),
    Transaction: (transaction: unknown): PlainMap => new Expression(store).object(transaction),
    Value: named(Value),
  });
}

export interface FromPlainCall {
  (schema: unknown, plain: unknown): unknown;
  OfScalar(schema: Schemas.OfScalar.Data, plain: unknown): Scalar;
  OfObject(schema: Schemas.OfObject.Data, plain: unknown): unknown;
  Reachable(schema: Schemas.OfObject.Data, plain: unknown): unknown;
  /** A standalone value, read from the plain form `ToPlain(store).Value` writes and built through the store's builder
   * of its schema, which the store registers; a scalar as itself. */
  Value(schema: unknown, plain: unknown): unknown;
  /** Reads a store's snapshot, executing its transactions (`readSnapshot`); returns its data, the objects its last
   * transaction binds, in order, which the caller holds (a store holds its data objects weakly). A member whose meaning
   * needs an extension the store lacks is ignored, and added to `ignored`, where given: its path and why. */
  Snapshot(snapshot: unknown, ignored?: Ignored[]): unknown[];
  /** A transaction's expression, read from the form `ToPlain(store).Transaction` writes and built through the store's
   * builders, as a program builds one; `store.transaction(...)` executes it. */
  Transaction(plain: unknown): unknown;
}

/** Deserializes plain data, building objects in `store`: `FromPlain(store)(schema, plain)` dispatches on the schema's
 * kind. */
export function FromPlain(store: Visitors.OfStore): FromPlainCall {
  const OfScalar = (schema: Schemas.OfScalar.Data, plain: unknown): Scalar => {
    try {
      return schema.from_plain(plain);
    } catch (error) {
      throw (error as DecodeError).at("$"); // from_plain throws only DecodeError
    }
  };
  /** Reads a document, executing its transaction, and gives its root (`readDocument`). */
  const OfObject = (schema: Schemas.OfObject.Data, plain: unknown): unknown =>
    Proxies._given_out(store, readDocument(store, schema, plain));
  const Value = (schema: unknown, plain: unknown): unknown => {
    let decoded = decode(schema as Schemas.OfAny.Data, plain, [], store);
    if (decoded instanceof DecodedRecord || decoded instanceof DecodedElements) {
      let name: string;
      try {
        name = store.name_of(decoded.schema);
      } catch { // name_of throws only LookupError
        throw new TypeError("a standalone value is built through the store's builder of its schema, which the store "
          + "registers; this one is not registered");
      }
      decoded = new Assigned(name, decoded, store);
    }
    return decoded instanceof Assigned ? decoded.make() : decoded;
  };
  const call = (schema: unknown, plain: unknown): unknown => {
    if (schema instanceof Schemas.OfScalar.Data) return OfScalar(schema, plain);
    if (schema instanceof Schemas.OfObject.Data && schema.ref) return OfObject(schema, plain);
    if (VALUES.some((kind) => schema instanceof kind)) return Value(schema, plain);
    throw new NotImplementedError(`${schemaTypeName(schema)} is not supported by Plain yet`);
  };
  const named = Proxies._derefFirst; // a path names its schema
  return Object.assign(named(call), { OfScalar: named(OfScalar), OfObject: named(OfObject), Reachable: named(OfObject),
    Value: named(Value), Snapshot: (snapshot: unknown, ignored?: Ignored[]): unknown[] =>
      readSnapshot(store, snapshot, ignored ?? null).map((read) => Proxies._given_out(store, read)),
    Transaction: (plain: unknown): unknown => {
      const schema = store.registered("Mutations.OfTransaction");
      return (store as any).Mutations.OfTransaction((t: any) => built(store, t, schema, plain, []));
    } });
}

export { decode as _decode, set as _set, put as _put, within as _within, anyValue as _any, Clauses as _Clauses, byPath as _by_path, stepsOf as _steps, ownerPath as _owner_path,
  ownedBy as _owned_by, schemaPath as _schema_path, built as _built };

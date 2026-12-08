/**
 * Transactions: the writes to a store, as mutation expressions over streams of frames ([FEA-027: mutations as queries](mbse:mbse-basis/docs/features/FEA-027.md);
 * object identity 38 to 97 in [FEA-030: clean mutation-based transactional API](mbse:mbse-basis/docs/features/FEA-030.md)).
 *
 * A pattern's `spec` says what must hold of a frame: the property values the objects its symbols bind have, and the
 * relation entries that link them (object identity 76 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided)). It is written in the builders' own notation, over the frame, whose
 * members are the pattern's symbols, each a visitor of the object it binds that records mutations rather than writing
 * objects (58, 95):
 *
 *     (_: any) => _.bob.name("Bob").knows([_.ada])
 *
 * Each item of a spec is written through the `Mutations` builders as a `Mutations.OfPattern`, held, as schema data, in
 * the pattern's property `spec`
 * ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)): for each symbol, the mutations of the object it binds, in order. A property written is `{"as_property": {"name": ..., "mutations": [{"set": {"value": ...}}]}}`, its value as
 * `Plain` writes a property's; an adjacency's entries are `{"as_adjacency": {"name": ..., "mutations": [{"insert":
 * {"entries": [...]}}]}}`, each entry `{"mutations": [...]}` of its links (`as_link`) and properties (`as_property`), as
 * a snapshot writes an entry, leaving out the object's own link. A link's `reference` names the object another symbol
 * binds, `{"reference": {"symbol": "ada"}}`, or an object by its path, `{"reference": {"path": ...}}` (a schema object, a
 * singleton or an owned object), as `References.OfObject` writes one; or the link defines a new object where it is linked, `{"def": {"schema": ..., "mutations": [...]}}`. An adjacency's
 * entries are removed as a builder's adjacency removes them, `knows((a) => a.remove((e) => e.known(_.bob)))`, recorded
 * `{"remove": {"entries": [...]}}`, and all of them by `clear()`, recorded `{"clear": {}}`.
 *
 * `store.transduce(spec)` gives a transaction as a transducer ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below), as the user decided, 2026-11-29): a callable
 * that, called on a stream of frames, executes the transaction over them within a transaction of its own, streaming each
 * frame as it is made and last the whole stream's end, which carries its outcome; `store.transaction(spec)`, deprecated,
 * collects it over one empty frame. A transaction is executed sequentially: its stream starts as one frame, empty, and each term
 * makes the frames it passes on through `then`. A map binds each symbol its frame lacks to every object of its schema,
 * reachable from the store's singletons, whose spec holds; an upsert binds what it finds the same way and creates what
 * it does not, writing its spec where it does not hold; an update writes its spec; a reduce drops symbols; a partition
 * runs its branches and joins what they end with; an include and an exclude write nothing, passing each frame on, what
 * they list fetched into its journal or filtered out of it ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md)). It gives the frames its
 * chain ends with, each the objects its symbols bind, by symbol. A spec holds where the entries it inserts are held and
 * those it removes are absent: an entry is removed where every link and property the removal gives agrees with it, so
 * that run again, a spec that removes writes nothing.
 *
 * Within a transaction, a layer's scope (`store.transaction((txn: any = null) => { ... })`, the imperative scope,
 * deprecated), the transaction open (`Transaction`, a first
 * piece of [the transaction-object proposal](mbse:mbse-schemas/docs/proposals/transaction-object/README.md)) executes the suffix of a transaction's expression over input frames with
 * `txn.exec(frame, remainder, allow_write)`, giving a stream, an observable of the framework's own (`Observable`), and
 * opening and committing no transaction of its own ([CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308); [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). What passes
 * is visitors, as [PRI-004: one visitor protocol per kind](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-004) has it: `frame` a `References.OfFrame` value, built fluently or read
 * from the wire alike, or a stream of them; `remainder` the term of a `Mutations.OfTransaction` where execution
 * starts, the suffix of the expression whose root is yet to be executed, the expression itself from its root, or null,
 * nothing. The stream gives `References.OfFrame` values, each carrying the id of its input frame, `scope`, and each
 * input frame's end with its completion marker, a `References.OfEnd` value of that scope, which marks the end and
 * nothing else; one in the input is passed through. Each frame given is its journal, a `Changes.Transaction`: its bindings, each object by its reference,
 * and what its path's clauses referenced or changed, read or written ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318)). Writing,
 * it interprets the expression fully; `store.transduce(spec)` runs it over its input frames, and the deprecated
 * `store.transaction(spec)` collects that over one empty frame, leaving out the terminal ones. Read-only, it interprets over what the store holds, writing nothing: where it holds nothing to
 * bind a symbol, or a term would write, the frame halts, given as bound so far, its `remainder` the subterm where the
 * rest begins, which `remainder(transaction, subterm)` resolves to the term there; the same transaction completes it,
 * given it and that term, writing, as the loopback of a store with no layer below. A partition keeps its join: the rest
 * of a branch a frame halted in is executed by the loopback, within the transaction. All of it commits, or is dropped,
 * with the scope: a frame annotated with an error, or an error thrown having written, refuses the transaction
 * (`Transaction.refusal`), which its layer's commit reads. `subterm(term)` and `expression(term)` say where a term is, as the wire writes it, and in what
 * expression.
 *
 * A symbol of a meta-schema (`store.Schemas.OfObject`, ...) binds schema objects: a module's `install(txn)` upserts its
 * schemas, each found by its name, so that a transaction defines and extends schemas (object identity 86 in [CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md#decided)).
 *
 * An upsert's symbol of an owned schema, unless a term before it binds it, is written with its one owning entry in the
 * same clause, giving every key, its owner a singleton, a symbol given a reference, an object reference, a symbol a term
 * before it binds, or a symbol so written and listed before it, so that the upsert, binding a clause's symbols in the
 * order the clause lists them, finds or creates the object through that entry ([CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md)):
 *
 *     (_: any) => _.book.contacts({ ada: (e: any) => e.contact(_.ada) })
 *
 * `validate(store, transaction, context)` reports, on request and from the expression alone, each clause that breaks
 * that rule; interpreting an expression does not check it, and a clause that breaks it runs as written.
 *
 * Each layer of a stack interprets with an interpreter of its own, coupled with it ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#stacking-by-mutation-transactions)):
 * `Interpreter`, the base class, holds what every layer interprets alike, the walk of the terms, binding symbols, frames
 * and their errors, unique clauses checked at commit and the stream, and drives the layer's reads and writes of its own
 * storage through the hooks a layer's class gives; `InMemory` is a store in memory's, `Builders.Store`'s, which reads
 * its proxies and writes through its builders, and keeps a cache layer's forwarding to the layer below.
 */

/* eslint-disable @typescript-eslint/no-explicit-any */

import * as Builders from "./Builders.js";
import * as Changes from "./Changes.js";
import * as Contexts from "./Contexts.js";
import { LookupError, path as plainPath, ValueError } from "./Errors.js";
import * as Paths from "./Paths.js";
import * as Plain from "./Plain.js";
import * as Proposals from "./Proposals.js";
import * as Provenance from "./Provenance.js";
import * as Proxies from "./Proxies.js";
import * as References from "./References.js";
import { repr, sortedStrings, TYPE_NAME } from "./Repr.js";
import * as S from "./Schemas.js";

const { _Shelled: Shelled, _shell: shell, _innerOf: innerOf } = Proxies;

type PlainMap = Map<string, unknown>;

const m = (entries: [string, unknown][]): PlainMap => new Map(entries);

/** The item a spec's callback records over a frame of `symbols`, a `Mutations.OfPattern`, written through the
 * `Mutations` builders: for each symbol, the clauses of the object it binds ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)). */
export function _recorded(store: any, symbols: Map<string, any>, spec: unknown): Plain.Writer {
  const frame = new SpecFrame(store, symbols);
  store._recording += 1;
  try {
    Proxies._visit(spec, shell(frame));
  } finally {
    store._recording -= 1;
  }
  return Plain._spec_item([...frame._states].filter(([, state]) => state.written.length > 0)
    .map(([name, state]): [string, Plain.Writer[]] => [name, state.clauses()]));
}

/** A schema object a spec defines where it is linked, `store.Schemas.OfContainer(cb)` within one: its members as `spec`
 * writes them, recorded; linked, it is written as a definition (`Mutations.OfObject.Def`). */
export function _definition(store: any, schema: unknown, spec: unknown): any {
  const recorder = makeRecorder(new State(store, schema));
  innerOf(recorder)._state.loose = true;
  Proxies._visit(spec, recorder);
  return recorder;
}

/** The frame a spec is written over: its members are the pattern's symbols, each the recording visitor of the object it
 * binds. */
class SpecFrame extends Shelled {
  readonly [TYPE_NAME] = "Frame";
  readonly _states = new Map<string, State>();

  constructor(readonly _store: any, readonly _symbols: Map<string, any>) {
    super();
  }

  override _member(name: string): unknown {
    const symbol = this._symbols.get(name);
    if (symbol === undefined) return Proxies._makeEmpty(`${repr(name)} is not a symbol of the pattern`);
    let state = this._states.get(name);
    if (state === undefined) {
      state = new State(this._store, _recordedSchema(this._store, name, symbol), name);
      this._states.set(name, state);
    }
    return makeRecorder(state);
  }

  override _repr(): string {
    return "<frame>";
  }
}

/** The `References.OfObject` a pattern's symbol is given in place of a schema (`Schemas.OfSymbol`'s `reference`, which
 * `References.install` adds); null where it is given none. */
export function _givenReference(symbol: any): any {
  return Proxies._built(symbol._extended?.get("reference") ?? null);
}

/** A symbol's reference, refused where it has both a schema and a reference, or neither (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)). */
export function _exactlyOne(name: string, symbol: any, error: new (message: string) => Error): any {
  const reference = _givenReference(symbol);
  if ((reference === null) === (symbol.schema === null)) {
    const given = reference === null ? "neither a schema nor a reference" : "both a schema and a reference";
    throw new error(`symbol ${repr(name)} has ${given}: a symbol has exactly one`);
  }
  return reference;
}

/** The schema of the object a symbol binds, by which its spec items are written (its mutation builder's, Object
 * identity, Decided, 58 and 76): its own, or, given a reference, that of the object the reference designates where the
 * store holds it, else, or where it is not present, the schema its path implies, through the store's schemas alone
 * (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)); refused where the path
 * cannot be followed. */
export function _recordedSchema(store: any, name: string, symbol: any): any {
  const reference = _exactlyOne(name, symbol, TypeError);
  if (reference === null) return symbol.schema;
  const path = (Plain.ToPlain(store)(reference.as_schema(), reference) as Map<string, unknown>).get("path") as Map<string, unknown>;
  const designated = References._designated_schema(store, reference); // as the store's interpreter reads it
  if (designated !== null) return designated;
  try {
    return References.implied(store, path);
  } catch (error) {
    throw new LookupError(`symbol ${repr(name)} is given a reference whose path ${(error as Error).message}: a spec writes `
      + "what its object's schema declares");
  }
}

/** What a spec writes of one object: its properties' values, and the entries of its adjacencies, in order. */
class State {
  readonly values = new Map<string, unknown>();
  /** ["property", name] or ["adjacency", [name, entries, verb]], in order. */
  readonly written: [string, unknown][] = [];
  /** Defined by `_definition`, and not linked yet. */
  loose = false;

  constructor(readonly store: any, readonly schema: any, readonly symbol: string | null = null) {}

  /** What it records, as clauses written through the `Mutations` builders, in order: a property's value, a value's
   * builder finished as a builder's is, or cleared; an adjacency's entries. */
  clauses(): Plain.Writer[] {
    return this.written.map(([kind, what]) => {
      if (kind === "property") return Plain._clause_property(what as string, Proxies._built(this.values.get(what as string) ?? null));
      const [name, entries, verb] = what as [string, RecordedEntry[], string];
      return Plain._clause_adjacency(name, verb, entries.map((entry) => entry.written()));
    });
  }
}

/** `Visitors.OfObject` over the object a symbol binds, or one a spec defines where it is linked: its properties and
 * adjacencies are members, which record what they are given. */
class Recorder extends Shelled {
  readonly [TYPE_NAME] = "_Recorder";

  constructor(readonly _state: State) {
    super();
  }

  as_schema(): any {
    return this._state.schema;
  }

  /** The schema of the object it records, which a link may link (`Proxies._schemaOf`). */
  get _linkedSchema(): any {
    return this._state.schema;
  }

  override _member(name: string): unknown {
    const state = this._state;
    if (name === "spec" && state.schema === state.store.registered("Schemas.OfPattern")) return makeRecordedSpec(this);
    if (state.schema.properties.has(name)) return makeRecordedProperty(this, name);
    if (state.schema.adjacencies.has(name)) return makeRecordedAdjacency(this, name);
    return Proxies._makeEmpty(`${repr(name)} is not a property or adjacency of ${Proxies._withArticle(Proxies._noun(state.schema))}`);
  }

  override _repr(): string {
    return `<spec of ${this._state.symbol ?? "an object"}>`;
  }
}

function makeRecorder(state: State): any {
  return shell(new Recorder(state));
}

/** A property of a recorded object: written as a builder's is (`Visitors.OfProperty`), and recorded. */
class RecordedProperty extends Shelled {
  readonly [TYPE_NAME] = "_RecordedProperty";

  constructor(readonly _recorder: Recorder, readonly _name: string) {
    super();
  }

  _visitor(): any {
    const state = this._recorder._state;
    return Proxies._makeProperty(state.values, this._name, state.schema.properties.get(this._name), state.store,
      this._recorder._proxy, true, () => this._note());
  }

  _note(): void {
    const written = this._recorder._state.written;
    if (!written.some(([kind, what]) => kind === "property" && what === this._name)) written.push(["property", this._name]);
  }

  _call(spec: unknown): unknown {
    if (!Proxies._isFunction(spec)) spec = shorthand(this._recorder._state, this._name)(spec);
    this._visitor()(spec);
    this._note();
    return this._recorder._proxy;
  }

  override _member(name: string): unknown {
    return this._visitor()[name];
  }
}

/** A pattern's spec, written in a spec: its property `spec` ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)), each callback recorded over the
 * symbols the pattern declares before it in the spec, as a pattern's builder records its own (`Builders.SpecProp`), and
 * read within their schemas. */
function makeRecordedSpec(recorder: Recorder): any {
  return (specs: unknown): unknown => {
    const state = recorder._state;
    const symbols = declared(state);
    const items = Proxies._isFunction(specs) ? [specs] : [...(specs as Iterable<unknown>)];
    const written = items.map((item) => _recorded(state.store, symbols, item));
    return makeRecordedProperty(recorder, "spec")((p: any) => Plain._append(p, written));
  };
}

/** The symbols a recorded pattern declares, by name, each with the schema its entry links: one the store holds, since a
 * spec is recorded before its transaction runs. */
function declared(state: State): Map<string, any> {
  const symbols = new Map<string, any>();
  for (const [kind, what] of state.written) {
    const [name, , verb] = what as unknown[];
    if (kind !== "adjacency" || name !== "symbols" || verb !== "insert") continue;
    for (const entry of (what as [string, RecordedEntry[]])[1]) {
      const held = entry._links.get("symbol") as State;
      const typed = held.written.filter(([k, w]) => k === "adjacency" && (w as [string, unknown])[0] === "schema"
      && (w as unknown[])[2] === "insert");
      const ref: any = typed.length > 0 ? ((typed[0]![1] as [string, RecordedEntry[]])[1][0]!)._links.get("schema") : null;
      if (!(ref instanceof Ref) || ref.target === null) {
        throw new ValueError(`symbol ${repr(entry._values.get("name"))} of a pattern whose spec a spec records names no `
          + "schema the store holds: name it by its path, an earlier install's");
      }
      symbols.set(entry._values.get("name") as string, { schema: ref.target });
    }
  }
  return symbols;
}

/** What a schema object's builder makes of a value given whole to its property `name` (`Prop.shorthand`), so that a spec
 * takes what the builder does (`uniques("schema")`); a value as it is, for data's. */
function shorthand(state: State, name: string): (value: unknown) => unknown {
  const builder = state.store._meta_builder_class_of(state.schema);
  const member = builder !== null ? builder._table.get(name) : undefined;
  return member instanceof Builders._Prop ? member.shorthand : (value: unknown) => value;
}

function makeRecordedProperty(recorder: Recorder, name: string): any {
  const state = new RecordedProperty(recorder, name);
  return shell(state, (spec) => state._call(spec));
}

/** An adjacency of a recorded object: its entries inserted, removed or cleared, recorded, as a builder's adjacency takes
 * them (`insert(cb)`, `remove(cb)`, `clear()`). Called with a callback, it visits through it; with an iterable, the peer
 * shorthand, each item an entry's callback or the object to link; with a mapping, where its relation has two links and
 * one property, each item an entry keyed by that property (mappings for keyed adjacencies, [CAP-107: one visitor protocol reads and writes data](mbse:mbse-basis/docs/capabilities/CAP-107.md#decided)). */
class RecordedAdjacency extends Shelled {
  readonly [TYPE_NAME] = "_RecordedAdjacency";
  readonly _schema: any;

  constructor(readonly _recorder: Recorder, readonly _name: string) {
    super();
    this._schema = _recorder._state.schema.adjacencies.get(_name);
  }

  as_schema(): any {
    return this._schema;
  }

  _other(): string {
    const others = [...this._schema.relation.entry.links.keys()].filter((link: string) => link !== this._schema.me);
    if (others.length !== 1) {
      throw new TypeError(`adjacency ${repr(this._name)}: entries of ${this._schema.relation.name || "its relation"} have `
        + "more than two links; give each entry's links");
    }
    return others[0] as string;
  }

  _record(entries: RecordedEntry[], verb = "insert"): void {
    this._recorder._state.written.push(["adjacency", [this._name, entries, verb]]);
  }

  insert(spec: unknown): any {
    const entry = new RecordedEntry(this._recorder._state.store, this._schema.relation, this._schema.me);
    Proxies._visit(spec, shell(entry));
    this._record([entry]);
    return this._proxy;
  }

  /** Removes every entry that agrees with the one `spec` gives: each link and property it gives equal to the entry's; a
   * keyed adjacency's entry by its name. */
  remove(spec: unknown): any {
    const entry = new RecordedEntry(this._recorder._state.store, this._schema.relation, this._schema.me);
    Proxies._visit(spec, shell(entry));
    this._record([entry], "remove");
    return this._proxy;
  }

  /** Removes every entry the adjacency holds. */
  clear(): any {
    this._record([], "clear");
    return this._proxy;
  }

  _call(spec: unknown): unknown {
    if (Proxies._isFunction(spec)) {
      Proxies._visit(spec, this._proxy);
      return this._recorder._proxy;
    }
    const store = this._recorder._state.store;
    const relation = this._schema.relation;
    const entries: RecordedEntry[] = [];
    const items = Proxies._mapping(spec);
    if (items !== null) {
      const keys = [...relation.entry.properties.keys()];
      if (relation.entry.links.size !== 2 || keys.length !== 1) {
        throw new TypeError(`adjacency ${repr(this._name)} takes a mapping only where its relation has two links and one `
          + "property");
      }
      for (const [key, value] of items) {
        const entry = new RecordedEntry(store, relation, this._schema.me);
        entry._values.set(keys[0] as string, key);
        entry._give(this._other(), value);
        entries.push(entry);
      }
    } else if (typeof spec === "string" || spec instanceof Uint8Array || !Proxies._iterable(spec)) {
      throw new TypeError(`adjacency ${repr(this._name)} takes an iterable of entries or of what it links, a mapping, or a `
        + `callback taking the adjacency; got ${repr(spec)}`);
    } else {
      for (const item of spec) {
        const entry = new RecordedEntry(store, relation, this._schema.me);
        if (Proxies._isFunction(item)) {
          entry._other = this._other();
          Proxies._visit(item, shell(entry));
          if (!entry._links.has(entry._other)) entry._defined(entry._other); // given no link, it defines what it links
        } else {
          entry._link(this._other(), item);
        }
        entries.push(entry);
      }
    }
    this._record(entries);
    return this._recorder._proxy;
  }
}

function makeRecordedAdjacency(recorder: Recorder, name: string): any {
  const state = new RecordedAdjacency(recorder, name);
  return shell(state, (spec) => state._call(spec));
}

/** One entry a spec inserts, as the peer shorthand gives it (`OfThem.Visitor`): its properties, its link, and, through
 * the link, the members of a new object it defines where the link is not given; a kind union's kinds too. */
class RecordedEntry extends Shelled {
  readonly [TYPE_NAME] = "_RecordedEntry";
  readonly _values = new Map<string, unknown>();
  readonly _links = new Map<string, unknown>();
  _other: string | null = null;

  constructor(readonly _store: any, readonly _relation: any, readonly _me: string) {
    super();
  }

  as_schema(): any {
    return this._relation.entry;
  }

  override _member(name: string): unknown {
    if (this._relation.entry.properties.has(name)) return makeEntryProperty(this, name);
    if (this._relation.entry.links.has(name) && name !== this._me) return (target: unknown) => this._link(name, target);
    for (const link of this._relation.entry.links.keys()) {
      const kind = link !== this._me ? Proxies._linkKinds(this._relation, link)?.get(name) : undefined;
      if (kind !== undefined) return (spec: unknown) => this._define(link, kind, spec);
    }
    if (this._other !== null) return makeChained(makeRecorder(this._defined(this._other))[name], this);
    return Proxies._makeEmpty(`${repr(name)} is not a link or property of the relation`);
  }

  /** Links what `target` gives: an object another symbol binds, one a path names, or a new one a callback defines; in a
   * list of one, as a link's builder takes it. */
  _link(link: string, target: unknown): any {
    if (Array.isArray(target)) {
      if (target.length !== 1) throw new TypeError(`link ${repr(link)} links one schema, got ${target.length}`);
      target = target[0];
    }
    if (Proxies._isFunction(target)) {
      const store = this._store;
      const kinds = Proxies._linkKinds(this._relation, link);
      if (kinds !== null) {
        throw new TypeError(`link ${repr(link)} is a kind union: define through one of its kinds, ${[...kinds.keys()].join(", ")}`);
      }
      return this._define(link, store.registered(store._filled(this._relation, link)), target);
    }
    const defined = innerOf(target);
    if (defined instanceof Recorder && defined._state.loose) {
      defined._state.loose = false; // defined where it is linked (`_definition`), once
      this._links.set(link, defined._state);
      return this._proxy;
    }
    this._links.set(link, reference(this._store, target));
    return this._proxy;
  }

  _define(link: string, schema: any, spec: unknown): any {
    Proxies._visit(spec, makeRecorder(this._defined(link, schema)));
    return this._proxy;
  }

  /** The new object the entry defines through `link`, made the first time it is written. */
  _defined(link: string, schema: any = null): State {
    const held = this._links.get(link);
    if (held instanceof State) return held;
    if (held !== undefined) {
      throw new ValueError(`link ${repr(link)} links an object a spec does not define: write its members in its own spec`);
    }
    if (schema === null) {
      const kinds = Proxies._linkKinds(this._relation, link);
      if (kinds !== null) {
        throw new TypeError(`link ${repr(link)} is a kind union: define through one of its kinds, ${[...kinds.keys()].join(", ")}`);
      }
      schema = this._store.registered(this._store._filled(this._relation, link));
    }
    const state = new State(this._store, schema);
    this._links.set(link, state);
    return state;
  }

  /** A mapping's value: a callback given the entry, the key already written, or a value given to the one member that
   * accepts it, the entry's link or one of the linked object's properties and adjacencies. */
  _give(link: string, value: unknown): void {
    if (Proxies._isFunction(value)) {
      this._other = link;
      Proxies._visit(value, shell(this));
      if (!this._links.has(link)) this._defined(link); // given no link, it defines the object it links, as a builder's
      return;
    }
    if (Proxies._is_parameter(Proxies._durable(value))) { // in the place of the object the entry links (CAP-312)
      this._link(link, value);
      return;
    }
    let schema: any = null;
    const takers: [string, string][] = Proxies._links(this._store, this._relation, link, value) ? [["link", link]] : [];
    const declared = this._relation.entry.links.get(link)?.schema;
    const known = declared instanceof S.OfObject.Data && declared.ref || this._store._filling(this._relation, link).length === 1;
    if (known || takers.length === 0) { // where no one schema fills the link, the object it links has no members known
      schema = this._store.registered(this._store._filled(this._relation, link));
      for (const [name, prop] of schema.properties) if (Proxies._holds((prop as any).schema, value)) takers.push(["property", name]);
      for (const [name, adjacency] of schema.adjacencies) {
        if (Proxies._linksThrough(this._store, adjacency, value)) takers.push(["adjacency", name]);
      }
    }
    if (takers.length !== 1) {
      throw new TypeError(`${takers.length === 0 ? "no member" : "more than one member"} of the entry takes ${repr(value)}: `
        + "give a callback");
    }
    const [kind, name] = takers[0] as [string, string];
    if (kind === "link") this._link(link, value);
    else if (kind === "property") makeRecordedProperty(new Recorder(this._defined(link, schema)), name)(value);
    else makeRecordedAdjacency(new Recorder(this._defined(link, schema)), name)([value]);
  }

  /** The entry as a clause gives it, written through the `Mutations` builders: its links set, each to what it refers to
   * or defines, then the properties it gives values. */
  written(): Plain.Writer {
    const parts = [...this._links].map(([link, held]) => Plain._part_link(link, held instanceof State
      ? Plain._to_definition(this._store.name_of(held.schema), held.clauses()) : (held as Ref).writer));
    for (const name of this._relation.entry.properties.keys()) {
      const value = Proxies._built(this._values.get(name) ?? null);
      if (value !== null) parts.push(Plain._part_property(name, value));
    }
    return Plain._entry_of(parts);
  }
}

/** A property of an entry a spec inserts. */
class EntryProperty extends Shelled {
  readonly [TYPE_NAME] = "_EntryProperty";

  constructor(readonly _entry: RecordedEntry, readonly _name: string) {
    super();
  }

  _call(spec: unknown): unknown {
    const entry = this._entry;
    Proxies._makeProperty(entry._values, this._name, entry._relation.entry.properties.get(this._name), entry._store,
      entry._proxy, true)(spec);
    return entry._proxy;
  }
}

function makeEntryProperty(entry: RecordedEntry, name: string): any {
  const state = new EntryProperty(entry, name);
  return shell(state, (spec) => state._call(spec));
}

/** A member of the object an entry defines, read through the entry: called, it writes, and gives back the entry, so that
 * an item's clauses chain. */
class Chained extends Shelled {
  readonly [TYPE_NAME] = "_Chained";

  constructor(readonly _wrapped: any, readonly _entry: RecordedEntry) {
    super();
  }

  _call(spec: unknown): unknown {
    this._wrapped(spec);
    return this._entry._proxy;
  }
}

function makeChained(member: unknown, entry: RecordedEntry): any {
  const state = new Chained(member, entry);
  return shell(state, (spec) => state._call(spec));
}

/** How a spec refers to an object it does not define: the symbol that binds it, or its path. A counted object has no
 * path: a spec reaches it through a symbol. */
/** How a spec refers to an object it does not define, as a link set's writer; `target`, the object at the path it refers
 * to, or null where it refers otherwise. */
class Ref {
  constructor(readonly writer: Plain.Writer, readonly target: unknown = null) {}
}

function reference(_store: any, target: unknown): Ref {
  if (Proxies._is_parameter(Proxies._durable(target)) || Proxies._parameter_in(target) !== null) {
    return new Ref(Plain._to_parameter(Proxies._durable(Proxies._parameter_in(target) ?? target))); // in the object's place (CAP-312)
  }
  const recorder = innerOf(target);
  if (recorder instanceof Recorder) {
    if (recorder._state.symbol === null) throw new ValueError("an object a spec defines is linked where it is defined");
    return new Ref(Plain._to_symbol(recorder._state.symbol));
  }
  target = Proxies._deref(target);
  if (Proxies._isObjectData(target) && Proxies._counted(target)) {
    throw new ValueError(`a counted ${repr(innerOf(target)._schemaName)} has no path: a spec refers to it through a symbol`);
  }
  return new Ref(Plain._to_path(Paths.of(target)), target);
}

// --- The executor ---

/** An error annotated on a frame ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)): where in the expression it arose,
 * `subterm`, the term that was processing the frame, by its path in the transaction's expression on the wire
 * (`Plain.ToPlain(store).Transaction`), as a decoding error locates what it reads there
 * (`$.mutations[0].map.then[0].update`); its `kind`, the name of the error's class (`ValueError`); and its `message`.
 * `error` is the error itself, where it arose here, null where the annotation was made otherwise. */
export class FrameError {
  constructor(readonly subterm: string, readonly kind: string, readonly message: string,
    readonly error: unknown = null) {}

  /** Whether `other` is the same annotation: its subterm, kind and message, the error itself not compared. */
  equals(other: unknown): boolean {
    return other instanceof FrameError && other.subterm === this.subterm && other.kind === this.kind
      && other.message === this.message;
  }
}

/** Private to the interpreters: the suffix of a transaction's expression yet to be executed over a frame ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)),
 * what `txn.exec` resolves the term it is given to (`located`): the term at `at`, its path in the expression's wire form
 * (`["mutations", 0, "map", "then", 0, "update"]`, which `subterm` writes `$.mutations[0].map.then[0].update`), and the
 * terms after it in its chain, through `then`, to the end of the transaction, or of the branch it is in; at `[]`,
 * nothing. A position in `transaction`, the original expression, not a copy of it: as it is a suffix, no rewrite is
 * required. Where a frame halts within a term, a map that bound some of its symbols and not the rest, the term is the
 * remainder's first, and the frame binds those symbols: executed again over it, the term binds the rest, as a term
 * binds only the symbols its frame does not. */
export class _Remainder {
  readonly at: readonly (string | number)[];

  constructor(readonly transaction: any, at: readonly (string | number)[]) {
    this.at = [...at];
  }

  /** Where the remainder starts, as `FrameError.subterm` writes it; `$` for nothing. */
  get subterm(): string {
    return plainPath(...this.at);
  }
}

const STEP = /^(?:\.([A-Za-z_$][A-Za-z0-9_$]*)|\[(\d+)\])/; // a term's steps: adjacencies, kinds and indexes

/** The position a subterm names, `$.mutations[0].map.then[0].update`, the inverse of `Errors.path`; refused
 * (`ValueError`) where it is no subterm. */
function at(subterm: string): (string | number)[] {
  const steps: (string | number)[] = [];
  let rest: string | null = subterm.startsWith("$") ? subterm.slice(1) : null;
  while (rest) {
    const match = STEP.exec(rest);
    if (match === null) break;
    const [whole, name, index] = match;
    steps.push(name ?? Number(index));
    rest = rest.slice(whole.length);
  }
  if (rest === null || rest || plainPath(...steps) !== subterm) throw new ValueError(`not a subterm: ${repr(subterm)}`);
  return steps;
}

/** The remainder a subterm names in `transaction`, a `Mutations.OfTransaction`: the visitor of the term it starts at,
 * what `txn.exec` takes. `subterm` is where a frame halted, as `References.OfFrame`'s `remainder` writes it
 * (`$.mutations[0].map.then[0].update`), so that a layer given a frame resolves it in its own copy of the expression,
 * whose positions are the same, and no one reads a subterm's text; `$` is the expression itself, executed from its
 * root; null, where a frame is complete, is null, nothing to execute. Refused (`ValueError`) where it names no term of
 * the expression. */
export function remainder(transaction: unknown, subterm: string | null): any {
  if (subterm === null) return null;
  const steps = at(subterm);
  const target = Proxies._durable(transaction);
  if (steps.length === 0) return target;
  let where: [any, (string | number)[]] | null = null;
  let term: any = null;
  try {
    term = termAt(target, steps);
    where = located(Proxies._store_of(target), term);
  } catch {
    where = null;
  }
  if (where === null || where[0] !== target || plainPath(...where[1]) !== subterm) {
    throw new ValueError(`${subterm} names no term of the transaction's expression`);
  }
  return term;
}

/** Where a term is: the `Mutations.OfTransaction` it is of, and its path in that expression's wire form, found by the
 * entries that link it, each relation of the expression to the term before it; a whole transaction is at its root term,
 * `[]` where it has none. Refused where it is no term, or of no transaction. */
function located(store: any, term: unknown): [any, (string | number)[]] {
  let target: any = Proxies._durable(term);
  const name = Proxies._isObjectData(target) ? store.name_of(target.as_schema()) as string : null;
  if (name === "Mutations.OfTransaction") {
    const root = next(target, "mutations");
    return [target, root === null ? [] : ["mutations", 0, kindOf(store, root)]];
  }
  if (name === null || kindOf(store, target) === "") {
    throw new TypeError("txn.exec takes a remainder: a term of a transaction's expression, the expression, a callback "
      + `building one, or null, not ${repr(term)}`);
  }
  const steps: (string | number)[] = [];
  const links: [string, string, string, string][] = [["Mutations.HasRoot", "term", "transaction", "mutations"],
    ["Mutations.Then", "next", "term", "then"], ["Mutations.Otherwise", "next", "partition", "none"],
    ["Mutations.Branching", "branch", "partition", "branches"]];
  for (;;) {
    const found = links.flatMap(([relation, me, before, adjacency]) =>
      Proxies._linking(store.registered(relation), me, target, store)
        .map((entry: any) => [adjacency, Proxies._durable(innerOf(entry)._links.get(before))] as [string, any]));
    if (found.length === 0) throw new ValueError("a remainder is a term of a transaction's expression, and this one is of none");
    const [adjacency, parent] = found[0]!;
    steps.unshift(...(adjacency === "branches"
      ? ["branches", [...parent.branches].map((e: any) => Proxies._durable(e.branch)).indexOf(target)]
      : [adjacency, 0, kindOf(store, target)]));
    if (adjacency === "mutations") return [parent, steps];
    target = parent;
  }
}

/** Where a term is in the transaction's expression it is of, as the wire writes it and `remainder` reads it,
 * `$.mutations[0].map.then[0].update`; `$` for the expression itself. */
export function subterm(term: unknown): string {
  const target = Proxies._durable(term);
  const [transaction, steps] = located(Proxies._store_of(target), target);
  return transaction === target ? "$" : plainPath(...steps);
}

/** The transaction's expression, a `Mutations.OfTransaction`, that a term is of; the expression itself for one. */
export function expression(term: unknown): any {
  const target = Proxies._durable(term);
  return located(Proxies._store_of(target), target)[0];
}

/** A frame, as the interpreters keep it, private to them ([PRI-044: schema-governed data, else private bespoke structures](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-044)): what `txn.exec` takes and gives is
 * `References.OfFrame` values, and what it keeps of each it gave is this, so that one given back to it within the
 * transaction is resumed as it was, a counted object it binds among it (`Transaction._made`). The objects its symbols
 * bind, by symbol, a `Map`; and its `errors`, each what failed as a term processed it ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)), none
 * where none did. `store.transaction` gives these, each a map of its symbols to their objects' references.
 *
 * One `store.transaction` or `txn.exec` gives back is its `journal` ([CAP-318: support for decoupled code](mbse:mbse-basis/docs/capabilities/README.md#CAP-318), as the
 * user decided: "frames contained journals which contained changes"): a `Changes.Transaction`, a value that outlives
 * the transaction, whose `symbols` are the frame's bindings, each a `Changes.Symbol`, an object by its reference, a
 * schema object by its reference from the root module (`References.OfSchema`'s path), and whose `changes` are what its
 * path's clauses referenced or changed, read or written alike: each property a clause of the term that made it, or of an
 * ancestor of that term, names of an object a symbol binds, set to the value it holds, or cleared where it holds none;
 * each relation entry such a clause names that is held, inserted, with its properties; and each one it removes, or a
 * map finds absent, that is not, removed (`Changes.OfEntry.Remove`). Nothing else: the schema is
 * not consulted for more, and a sibling branch's clauses are not on its path. Its id is the transaction's uid and the
 * frame's position in the stream (`uid#n`). Its bindings, by symbol, are read from its journal, each symbol's
 * reference, as data (`frame.get("ada")`), holding no visitor ([CAP-315: every read within a transaction or through a
 * follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#decided)). A counted object, or one the transaction deleted, has no reference: it is left out of the journal,
 * and the frame refuses it, its symbol read throwing `LookupError`, `References.of` writing it as an error annotated
 * on the frame.
 *
 * One `txn.exec` gives also carries `scope`, the id of the input frame it descends from, and, where it halted
 * unfinished, its `remainder`, the suffix of the expression yet to be executed over it (`_Remainder`); null where it is
 * complete. Given to `txn.exec`, a frame's `scope` is its id, where it has one. A frame the interpreter makes as it
 * walks the terms binds the objects themselves, and carries no journal.
 *
 * A frame a term drops (a map whose spec fails, a reduce or a partition discarding it) whose path changed anything is
 * `terminal`, a routing mark: every later term and every layer below passes it through, uninterpreted, down to the
 * layer that commits. `txn.exec` gives it, as it gives every frame; the outermost caller, `store.transaction`, leaves it
 * out, and a layer above passes it down. Its writes are in the committing layer's transaction already, which commits
 * them; its journal is not what commits. A frame dropped whose path changed nothing is dropped. */
export class _Frame extends Map<string, any> {
  readonly errors: FrameError[];
  remainder: _Remainder | null;
  scope: string | null;
  journal: any;
  terminal: boolean;
  /** The terms that made it, in order, within the layer that walks them: not shown, nor carried. */
  declare _trail: readonly any[];
  /** Whether its path changed anything, within the layer that walks it: not shown, nor carried. */
  declare _changed: boolean;

  constructor(bound: Iterable<readonly [string, any]> | null = null, errors: Iterable<FrameError> = [],
    remainder: _Remainder | null = null, scope: string | null = null, journal: any = null, terminal = false) {
    super(bound);
    Object.defineProperty(this, "_trail", { value: [], writable: true, enumerable: false });
    Object.defineProperty(this, "_changed", { value: false, writable: true, enumerable: false });
    this.errors = [...errors];
    this.remainder = remainder;
    this.scope = scope;
    this.journal = journal;
    this.terminal = terminal;
  }

  override get(name: string): any {
    const found = super.get(name);
    if (found instanceof Refused) throw new LookupError(`symbol ${repr(name)} of the frame: ${found.message}`);
    return found;
  }
}

/** What a frame given back holds for a symbol that binds an object that has no reference, a counted object or one the
 * transaction deleted: its every use is refused, saying why, `message`. A layer's `Interpreter.given` gives one for
 * such an object, `new Refused(message, target, interpreter.life)`, or with no `target` where nothing is to be
 * resumed. */
export class Refused {
  /** `target`, the object it binds: where it has one, a frame given back that binds it is kept by the transaction that
   * gave it (`Transaction._counted`), so that given again to `exec` within it, `target` is resumed there; `life`, the
   * transaction's life, is kept as it is given, the transaction keeping the frame deciding where it is resumed. */
  constructor(readonly message: string, readonly target: unknown = null, readonly life: unknown = null) {}

  toString(): string {
    return "<refused: a counted object>";
  }
}

/** An item the interpreters' own stream gives, the loopback's: a frame, or the completion marker of the input frame or
 * branch whose id is its `end`, `{"end": scope}`, a `Map`. */
type Item = _Frame | Map<string, any>;

const REFUSALS: Record<string, new (message: string) => Error> = { ValueError, TypeError, LookupError };

/** The error an annotation read from a frame's value stands for, thrown where the scope commits nothing: of the kind it
 * names, where it is one the framework throws (`ValueError`, `TypeError`, `LookupError`), else `Error`. */
function refusal(kind: string, message: string): Error {
  return new (REFUSALS[kind] ?? Error)(message);
}

/** The frame a `References.OfFrame` value is, from its plain form, as `store`'s: its bindings, its journal's symbols,
 * each by its reference; its errors, each standing for an error of its kind (`refusal`); its scope; whether it is
 * terminal; its journal; and, where `transaction` is the expression it was executed over, its remainder in it. */
export function _frameOf(store: any, plain: Map<string, any>, transaction: unknown = null): _Frame {
  const held = plain.get("journal");
  const journal = held === undefined ? null : Plain.FromPlain(store)(store.registered("Changes.Transaction"), held);
  const errors = ((plain.get("errors") ?? []) as Map<string, any>[]).map((e) => new FrameError(e.get("subterm") ?? "$",
    e.get("kind") ?? "", e.get("message") ?? "", refusal(e.get("kind") ?? "", e.get("message") ?? "")));
  const rest = plain.get("remainder") as string | undefined;
  return new _Frame(journal === null ? null : Changes._bindings(journal), errors,
    rest === undefined || transaction === null ? null : new _Remainder(transaction, at(rest)),
    (plain.get("scope") as string | undefined) ?? null, journal, plain.get("terminal") === true);
}

/** Who is given a stream's items: its subscription by `start`, before any item, then each item by `next`, then
 * `complete`, or `error` where it ends with one. */
export interface Observer<T> {
  start?(subscription: Subscription): void;
  next?(value: T): void;
  error?(error: unknown): void;
  complete?(): void;
}

/** What `subscribe` gives back: `unsubscribe` ends the subscription, and `closed` says whether it has ended. */
export interface Subscription {
  unsubscribe(): void;
  readonly closed: boolean;
}

/** A stream of items, given to each subscriber as it subscribes: the framework's own, its core depending on no package
 * ([CAP-310: a cache layer's partial-aware interpretation](mbse:mbse-basis/docs/capabilities/CAP-310.md#decided-by-an-agent-for-review)), shaped as the ECMAScript Observable proposal and RxJS have it,
 * so that either takes it (`from(observable)`, through its `"@@observable"` member). `subscribe` takes an observer, or
 * its `next`, `error` and `complete`, and gives back a `Subscription`, which it gives the observer's `start` first, as
 * the proposal does. A store's stream is produced synchronously, within `subscribe`; unsubscribed from within `next`, it
 * is given nothing more. Its error, where the observer gives no `error`, is thrown from `subscribe`, as Python raises it
 * to whoever reads the stream: never dropped. */
export class Observable<T> {
  constructor(private readonly produce: (observer: Observer<T> & { readonly closed: boolean }) => void) {}

  subscribe(observer: Observer<T> | ((value: T) => void) = {}, error?: (error: unknown) => void,
    complete?: () => void): Subscription {
    const given: Observer<T> = typeof observer === "function" ? { next: observer, error, complete } : observer;
    let closed = false;
    const subscription: Subscription = {
      unsubscribe: () => { closed = true; },
      get closed() { return closed; },
    };
    given.start?.(subscription);
    this.produce({
      next: (value) => given.next?.(value),
      error: (thrown) => {
        closed = true;
        if (given.error === undefined) throw thrown; // given no handler, thrown to the subscriber, as Python raises it to who iterates
        given.error(thrown);
      },
      complete: () => {
        closed = true;
        given.complete?.();
      },
      get closed() { return closed; },
    });
    return subscription;
  }

  /** Itself, as the ECMAScript Observable proposal and RxJS ask of what they take. */
  ["@@observable"](): Observable<T> {
    return this;
  }
}

/** A stream unsubscribed from: given nothing more. */
class Unsubscribed extends Error {}

/** A term that would write, interpreted read-only: its frame halts at it, writing nothing (`Interpreter._written`); no
 * error, the interpreter catches it. */
class Halt {}

/** What a frame's reference binds where it designates nothing the layer holds. */
const ABSENT = Symbol("absent");

/** The objects a frame binds, by symbol, as the interpreter binds them. */
type Bound = Map<string, any>;

/** `frames`, where none is annotated with an error; else the first error annotated is thrown, the one that arose
 * first, as it arose, its `frames` all the frames, those annotated among them ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)). */
export function _raised(frames: _Frame[]): _Frame[] {
  const failed = frames.find((frame) => frame.errors.length > 0);
  if (failed !== undefined) {
    const error = failed.errors[0]!.error as any; // annotated here
    error.frames = frames;
    throw error;
  }
  return frames;
}

/** Executes a transaction's expression over the store, sequentially, by its interpreter (`Interpreter._execute`): the
 * library's own (a decoder's, a cache layer's applying what the layer below changed). A store standing in for another,
 * which reads and writes through it, as a test's recorder does, is interpreted as itself. */
export function _execute(store: any, transaction: any): _Frame[] {
  let interpreter: Interpreter = store.interpreter();
  if (interpreter.store !== store) interpreter = new InMemory(store);
  return interpreter._execute(transaction);
}

/** What `txn.exec` is given to execute, as an expression or a term: a callback building one, built as an expression is,
 * outside the transaction (94), given the store's schemas by name (`Builders.Store.expressed`); else as it is. */
function expressionOf(store: any, given: unknown): any {
  return Proxies._isFunction(given) ? store.expressed(given) : Proxies._durable(given);
}

/** What `txn.exec` is given to execute, as the interpreters keep it: the term a visitor is of, where it is in its
 * expression (`located`); a whole transaction's expression from its root term, at `[]` where it has none; null,
 * nothing, at `[]`. */
export function _remainder(store: any, given: unknown): _Remainder {
  return given === null || given === undefined ? new _Remainder(null, []) : new _Remainder(...located(store, given));
}

/** The term at `at` in a transaction's expression, its path in the wire form: each step an adjacency of one entry
 * (`mutations`, `then`, `none`), its index and the kind of the term it links, or `branches` and a branch's index. */
function termAt(transaction: any, at: readonly (string | number)[]): any {
  let term = transaction;
  let step = 0;
  while (step < at.length) {
    if (at[step] === "branches") {
      term = [...term.branches][at[step + 1] as number].branch;
      step += 2;
    } else {
      term = next(term, at[step] as string);
      step += 3;
    }
  }
  return term;
}

/** The terms before the term at `at` on its path in a transaction's expression, from its root: what a frame given with
 * a remainder at `at` went through, derived from the expression and the remainder's position alone, so that nothing
 * more is carried with a frame (CAP-318). */
function ancestors(transaction: any, at: readonly (string | number)[]): any[] {
  const terms: any[] = [];
  let term = transaction;
  let step = 0;
  while (step < at.length) {
    if (at[step] === "branches") {
      term = [...term.branches][at[step + 1] as number].branch;
      step += 2;
    } else {
      term = next(term, at[step] as string);
      step += 3;
    }
    terms.push(term);
  }
  return terms.slice(0, -1);
}

/** A term and those after it through `then`, to the end of its chain: what the rest of a branch executed below went
 * through, a partition within it as itself. */
function chain(term: any): any[] {
  const terms: any[] = [];
  while (term !== null) {
    terms.push(term);
    term = next(term, "then");
  }
  return terms;
}

/** `frames`, made of `origin` by `term`, each with `origin`'s path and, where given, `term` after it; each having
 * changed something where `origin` had, or `term` changed something making them (`changed`). */
function on(frames: _Frame[], origin: _Frame, term: any = null, changed = false): _Frame[] {
  const trail = term === null ? origin._trail : [...origin._trail, term];
  for (const frame of frames) {
    frame._trail = trail;
    frame._changed = origin._changed || changed;
  }
  return frames;
}

/** Of `frames`, which a term drops, those whose path changed anything, or that the term changed something processing
 * (`changed`), marked terminal: passed through by every later term and layer, down to the layer that commits, and given
 * to no caller. The rest are dropped. */
function terminal(frames: _Frame[], changed = false): _Frame[] {
  const kept = frames.filter((frame) => frame._changed || changed);
  for (const frame of kept) frame.terminal = true;
  return kept;
}

/** Whether a value is an object's reference of `store`'s: a `References.OfObject`, or a schema object's,
 * `References.OfSchema`, which refines it. */
export function _isReference(store: any, value: unknown): boolean {
  const inner = Proxies._innerOf(Proxies._deref(value));
  return inner instanceof Proxies._internals._RecordData && S.is_a(inner._schema, store.registered("References.OfObject"));
}

/** A frame's journal, a `Changes.Transaction`, with its id `uid`. */
function identified(store: any, journal: any, uid: string): any {
  const schema = store.registered("Changes.Transaction");
  const plain = Plain.ToPlain(store)(schema, journal) as Plain.PlainMap;
  return Plain.FromPlain(store)(schema, new Map([...plain, ["id", uid]]));
}

/** The transaction open on a layer, an object of its own, which a layer's scope gives (`store.transduce` opens one for
 * each stream it gives; the imperative scope, `store.transaction((txn: any = null) => { ... })`, deprecated, another): a
 * first piece of [the transaction-object proposal](mbse:mbse-schemas/docs/proposals/transaction-object/README.md), holding the transaction, and executing expressions within it
 * (`exec`) by its layer's interpreter (`Interpreter`). Its writes commit, or are dropped, with it: where a frame its
 * `exec` gave is annotated with an error, or its `exec` threw having written, it is refused, `refusal` (CAP-309), and
 * its layer's commit commits nothing. It holds none of the frames its `exec` gave. It lives within its transaction,
 * `life`, whose `ended` says it has ended: used after, it is refused. */
export class Transaction {
  /** How many items its `exec` gave, frames and markers: the next one's position. */
  _count = 0;
  _refusal: FrameError | null = null;
  /** Whether its refusal is an error its `exec` threw having written, not an annotation. */
  _thrown = false;
  /** Each value its `exec` gave that binds a counted object, and its frame, which is resumed given back within the
   * transaction, as no value names a counted object (a private optimization, PRI-044). */
  readonly _counted = new Map<unknown, _Frame>();
  /** The deprecated `store.transaction(spec)`'s, collecting its frames. */
  _kept: _Frame[] | null = null;

  constructor(readonly _interpreter: Interpreter, readonly _life: { readonly ended: boolean }) {}

  /** What refuses the transaction, null while nothing does: the first error its `exec` threw having written, which a
   * caller may have caught, else the first error annotated on a frame its `exec` gave (CAP-309), each as a
   * `FrameError`, the error itself its `error`. A layer's commit reads it: where it is set, the layer commits nothing,
   * and reports it as the outcome (`store.transduce`). */
  get refusal(): FrameError | null {
    return this._refusal;
  }

  /** Executes the suffix of a transaction's expression over input frames, within this transaction, giving a stream, an
   * observable, produced as each subscriber subscribes ([CAP-308: stacking by mutation transactions, in one round trip](mbse:mbse-basis/docs/capabilities/README.md#CAP-308), [the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). It
   * opens and commits no transaction of its own: what a layer's interpreter uses within a transaction open, and what
   * stacking composes. What it takes and gives is visitors ([PRI-004: one visitor protocol per kind](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-004)).
   *
   * `frame` is the current execution frame, a `References.OfFrame` value: its journal's symbols the symbols bound so
   * far, each by its reference, a schema object's a `References.OfSchema`, built fluently
   * (`store.References.OfFrame((f: any) => f.journal(...))`, or the callback itself), read from the wire
   * (`Plain.FromPlain`, `JSON.FromJSON`), or given by an `exec` before; or a stream of them, an iterable or an
   * observable each item of which is taken as it arrives, a `References.OfEnd` value among them passed through as it
   * is. `remainder` is the visitor of the term where execution starts, of a
   * `Mutations.OfTransaction`: the suffix of the expression whose root is yet to be executed, which `remainder` resolves
   * from where a frame halted; the expression itself, from its root, or a callback building one, as `store.transduce`
   * takes it; or null, nothing, each frame given back as it is. Where `allow_write` is true, the expression is
   * interpreted fully, writing; where false, read-only, over what the store holds: where it holds nothing to bind a
   * symbol, or a term would write, the frame halts, and is given as bound so far, carrying its `remainder`, which
   * `txn.exec(halted, Transactions.remainder(expression, ...), true)` completes, in the same transaction, a counted
   * object it binds among it. A partition keeps its join: a frame that halts within one of its branches, the rest of
   * that branch alone is executed below it, by the loopback, this store having no layer below, writing within this
   * transaction, and what each branch ends with is joined.
   *
   * Each input frame gives the frames made of it, each a `References.OfFrame` value, its journal (CAP-318), carrying
   * its `scope`, the input frame's id (its own `scope`, else its position among the input frames, `"0"`, `"1"`, ...),
   * then its completion marker, a `References.OfEnd` value of that scope; the stream ends where the observable
   * completes. Every frame is given, a terminal one among them, dropped where its path changed something: the outermost
   * caller leaves it out, and a layer above passes it down; one given is passed through, uninterpreted. An error a term
   * meets is annotated on the frame it processed (CAP-309), which refuses the transaction (`refusal`); an error of no
   * one frame is the observable's error, its `frames` those made of the input frame it arose processing and not given.
   * Unsubscribed from before it completes, it is given nothing more, and what it wrote is the transaction's; it
   * unsubscribes from an observable it was given. */
  exec(frame: unknown, remainder: unknown, allow_write: boolean): Observable<any> {
    return this._interpreter.exec(this, frame, remainder, allow_write);
  }

  /** Refuses a transaction that has ended. */
  _open(): void {
    if (this._life.ended) throw new ValueError("a transaction's exec runs within it: this one has ended (store.transaction)");
  }

  /** A frame its `exec` gives, as its `References.OfFrame` value (`References.of`); one annotated with an error refuses
   * the transaction; one that binds a counted object kept, so that given back to it, it is resumed as it was. */
  _give(store: any, frame: _Frame): any {
    const value = References.of(store, frame);
    if (frame.errors.length > 0) this._refuse(frame.errors[0]!);
    if ([...Map.prototype.values.call(frame) as IterableIterator<unknown>].some((held) => held instanceof Refused
      && held.target !== null)) this._counted.set(value, frame);
    this._kept?.push(frame);
    return value;
  }

  /** An input frame, a `References.OfFrame` value, or a callback building one: one its `exec` gave that binds a counted
   * object, as it was; else as its plain form reads (`_frameOf`). */
  _taken(store: any, given: unknown): _Frame {
    const value = Proxies._isFunction(given) ? store.References.OfFrame(given) : given;
    const held = this._counted.get(value);
    if (held !== undefined) return held;
    const target = Proxies._durable(value);
    const inner = innerOf(target);
    if (!(inner instanceof Proxies._internals._RecordData && inner._schema === store.registered("References.OfFrame"))) {
      throw new TypeError(`txn.exec takes frames, each a References.OfFrame value or a callback building one, not ${repr(given)}`);
    }
    return _frameOf(store, Plain.ToPlain(store)(inner._schema, target) as Map<string, any>);
  }

  /** Notes what refuses the transaction: the first error its `exec` threw having written (`thrown`), else the first
   * error annotated on a frame it gave. */
  _refuse(refusal: FrameError, thrown = false): void {
    if (this._refusal === null || (thrown && !this._thrown)) {
      this._refusal = refusal;
      this._thrown = thrown;
    }
  }
}

/** Whether an input item is a completion marker, a `References.OfEnd` value of `store`'s: passed through. */
function marker(store: any, value: unknown): boolean {
  const inner = innerOf(Proxies._durable(value));
  return inner instanceof Proxies._internals._RecordData && inner._schema === store.registered("References.OfEnd");
}

/** What executing a transaction over one input frame keeps: whether it writes (`write`), else interprets read-only,
 * halting; the frames a term failed to process (`failed`) and those that halted (`halted`), each carrying its
 * remainder; the input frame's id (`scope`); and how many branches it sent below (`sent`), each a scope of its own. */
class Run {
  failed: _Frame[] = [];
  readonly halted: _Frame[] = [];

  constructor(readonly transaction: any, readonly write: boolean, readonly scope: string | null,
    readonly sent: { count: number } = { count: 0 }) {}

  /** The run of a branch of a partition: its own halted frames, which the partition joins; the rest shared. */
  arm(): Run {
    const branch = new Run(this.transaction, this.write, this.scope, this.sent);
    branch.failed = this.failed;
    return branch;
  }

  halt(frame: _Frame, at: (string | number)[]): void {
    frame.remainder = new _Remainder(this.transaction, at);
    this.halted.push(frame);
  }
}

// --- What an expression says, read through the store's schemas alone ---

/** The term a term's adjacency of one entry links (91): a transaction's root, a term's next; null where it holds none. */
function next(term: any, name: string): any {
  const entries = [...term[name]];
  if (entries.length === 0) return null;
  const me = term.as_schema().adjacencies.get(name).me;
  return entries[0][[...entries[0].as_schema().links.keys()].find((link: string) => link !== me) as string];
}

/** A term's kind, the branch of `Mutations.OfTerm` whose schema is its own, as the union declares its branches: `map`,
 * `reduce`, `partition`, `update`, `upsert`, `include` or `exclude`; `branch` for a partition's arm, a
 * `Mutations.OfBranch`; `""` for an object of any other schema ([CAP-327: mutation expressions read with no bespoke
 * schema-aware code](mbse:mbse-basis/docs/capabilities/README.md#CAP-327)). */
function kindOf(store: any, term: any): string {
  const schema = term.as_schema();
  if (schema === store.registered("Mutations.OfBranch")) return "branch";
  return ([...store.registered("Mutations.OfTerm").properties].find(([, branch]: [string, any]) => branch.schema === schema)
    ?.[0] ?? "") as string;
}

/** The pattern a term's adjacency links, refused where it is an expression (87). */
function patternOf(term: any, adjacency: string, kind: string): any {
  const entries = [...term[adjacency]];
  if (entries.length !== 1) throw new ValueError(`${a(kind)} takes one pattern in ${repr(adjacency)}, not ${entries.length}`);
  const pattern = entries[0].pattern;
  if (pattern.variables.size > 0) {
    throw new ValueError(`${a(kind)}'s pattern has variables: transactions bind no variables until expressions are evaluated`);
  }
  if (pattern.requires.length > 0) {
    throw new ValueError(`${a(kind)}'s pattern requires constraints: transactions evaluate no expressions yet`);
  }
  return pattern;
}

/** What an include or an exclude lists ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md#design)): its property schemas and its adjacencies, each the
 * schema object of the schema that declares it, read through the term's visitor. */
function listedOf(term: any): [any[], any[]] {
  return [[...term.properties].map((entry: any) => Proxies._durable(entry.property)),
    [...term.adjacencies].map((entry: any) => Proxies._durable(entry.adjacency))];
}

/** The names under which an object's or an entry's schema declares, by its members by name, those of `listed`: a listed
 * member applies only where the schema declares it, matched by identity, never by name (CAP-324). */
function declaring(members: Map<string, any>, listed: any[]): string[] {
  return [...members].filter(([, member]) => listed.some((given) => member === given)).map(([name]) => name);
}

function a(kind: string): string {
  return "aeiou".includes(kind[0] as string) ? `an ${kind}` : `a ${kind}`;
}

/** The union value an element of a spec's container holds, read through its visitor: a clause, a `Mutations.OfObject`;
 * a verb; an entry's part, a `Mutations.OfEntry.Member`. */
function unionOf(element: any): any {
  let found: any = null;
  element.as_union((u: any) => {
    found = u;
  });
  return found;
}

/** The branch the union value an element holds holds, read through its visitor ([CAP-327: mutation expressions read with no
 * bespoke schema-aware code](mbse:mbse-basis/docs/capabilities/README.md#CAP-327)): its name, as the union's schema declares its branches, and its visitor; a branch not held reads as
 * empty. */
function branchOf(element: any): [string, any] {
  const union = unionOf(element);
  return [...union.as_schema().properties.keys()].map((name: string) => [name, union[name]] as [string, any])
    .find(([, held]) => held.as_schema() !== null) as [string, any];
}

/** The elements of the container a property holds, read through its visitor, in order, without their indices. */
function elementsHeld(property: any): any[] {
  return heldBy(property).map(([, element]) => element);
}

/** The union value of a clause's or an entry's member that says what is done to it, its one verb, read through its
 * visitor: a property's `Mutations.OfProperty`, a link's `Mutations.OfLink`. */
function verbOf(member: any): any {
  return unionOf((heldBy(member.mutations)[0] as [unknown, any])[1]);
}

/** The value object a property holds, its visitor; null where it holds none, or a parameter reference in its place. */
function heldObject(property: any): any {
  let found: any = null;
  property.as_object((o: any) => {
    if (o.as_schema() !== null) found = o;
  });
  return found;
}

/** The parameter reference a property holds in its value's place, its visitor; null where it holds none (CAP-312). */
function parameterOf(property: any): any {
  let found: any = null;
  property.as_value((a: any) => a.as_parameter((p: any) => {
    if (p.as_schema() !== null) found = p;
  }));
  return found;
}

/** The value a property holds as plain data, as `Plain` writes it, read through its visitor by the schema it declares: a
 * reference's path, as the layer's `designated` and a `Changes.OfLink` take it. */
function plainOf(store: any, property: any): unknown {
  return Plain._value(property, property.as_schema().schema, Plain._names(store))[1];
}

/** An adjacency's clause's verbs, in order, each the branch it holds by name with the entries it gives, read through
 * their visitors: `insert` and `remove` theirs, `clear` none (`Mutations.OfAdjacency`). */
function verbsOf(clause: any): [string, any[]][] {
  return elementsHeld(clause.mutations).map((given) => {
    const [kind, verb] = branchOf(given);
    return [kind, elementsHeld(verb.entries)];
  });
}

/** Refuses a spec whose entry, inserted or removed, clears a link, which a spec read from the wire may give: every link
 * of an entry but its object's own is set; `spec` its clauses by symbol (`clausesOf`). An entry's property cleared is
 * left out of the entry inserted. */
function linksSet(spec: Map<string, any[]>): void {
  for (const clauses of spec.values()) {
    for (const clause of clauses) {
      const [kind, body] = branchOf(clause);
      if (kind !== "as_adjacency") continue;
      for (const [, entries] of verbsOf(body)) {
        for (const entry of entries) {
          for (const part of elementsHeld(entry.mutations)) {
            const [partKind, partBody] = branchOf(part);
            if (partKind !== "as_link") continue;
            const given = verbOf(partBody).set;
            if (given.as_schema() === null) {
              throw new ValueError("a spec's entry clears a link: every link of an entry but its object's own is set");
            }
            const defined = heldObject(given.def);
            if (defined !== null) linksSet(new Map([["", elementsHeld(defined.mutations)]]));
          }
        }
      }
    }
  }
}

/** Checks a term and those after it, given the symbols bound before it: that each refers only to symbols a term before
 * it binds (85), and binds no variable and evaluates no expression (87). Gives the symbols bound after the chain.
 * Whether an upsert places each owned object it may create is validation's, on request (`validate`,
 * [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design)). */
function check(store: any, term: any, bound: Set<string>): Set<string> {
  const kind = kindOf(store, term);
  if (kind === "branch") {
    if ([...term.requires].length > 0) {
      throw new ValueError("a branch requires constraints: transactions evaluate no expressions yet");
    }
  } else if ((kind === "map" || kind === "reduce") && [...term.variables].length > 0) {
    throw new ValueError(`${a(kind)} of variables: transactions bind no variables until expressions are evaluated`);
  }
  if (kind === "map" || kind === "upsert") {
    const pattern = patternOf(term, kind === "map" ? "symbols" : "exists", kind);
    symbols(store, pattern);
    linksSet(clausesOf(store, pattern));
    bound = new Set([...bound, ...pattern.symbols.keys()]);
  } else if (kind === "update") {
    const pattern = patternOf(term, "apply", kind);
    linksSet(clausesOf(store, pattern));
    unbound(pattern.symbols.keys(), bound, kind);
  } else if (kind === "reduce") {
    const entries = [...term.symbols];
    if (entries.length !== 1) throw new ValueError(`a reduce takes one collector in 'symbols', not ${entries.length}`);
    const collector = entries[0].collector;
    if (collector.suffixes !== null || collector.computes !== null || collector.variables.length > 0) {
      throw new ValueError("a reduce that collects (`suffixes`, `computes`, `variables`): transactions evaluate no "
        + "expressions yet; a reduce drops symbols");
    }
    unbound(collector.symbols, bound, kind);
    bound = new Set([...bound].filter((name) => !collector.symbols.includes(name)));
  } else if (kind === "include" || kind === "exclude") {
    const [properties, adjacencies] = listedOf(term);
    if (!properties.every((listed) => listed instanceof S.OfProperty.Data)
      || !adjacencies.every((listed) => listed instanceof S.OfAdjacency.Data)) {
      throw new ValueError(`${a(kind)} lists property schemas in 'properties' and adjacencies in 'adjacencies', each `
        + "by reference to the schema that declares it: no relation, nor another schema object");
    }
  } else if (kind === "partition") {
    if (store.member(term, "first") && store.member(term, "last")) {
      throw new ValueError("a partition dispatches to its first matching branch or its last, not both");
    }
    const arms = [...term.branches].map((entry: any) => entry.branch);
    const otherwise = next(term, "none");
    const joined = (otherwise === null ? arms : [...arms, otherwise]).map((arm) => check(store, arm, bound));
    if (joined.length > 0) {
      bound = new Set([...(joined[0] as Set<string>)].filter((name) => joined.every((held) => held.has(name))));
    }
  }
  const after = next(term, "then");
  return after === null ? bound : check(store, after, bound);
}

function unbound(names: Iterable<string>, bound: Set<string>, kind: string): void {
  for (const name of names) {
    if (!bound.has(name)) throw new ValueError(`symbol ${repr(name)} of ${a(kind)} is bound by no term before it`);
  }
}

/** Refuses a symbol a transaction cannot bind: one given both a schema and a reference, or neither; one of a kind
 * union, or of no reference object schema. */
function symbols(store: any, pattern: any): void {
  for (const [name, symbol] of pattern.symbols) {
    if (_exactlyOne(name, symbol, ValueError) !== null) continue; // it binds what its reference designates
    const schema = symbol.schema;
    if (!(schema instanceof S.OfObject.Data) || !schema.ref) {
      throw new ValueError(`symbol ${repr(name)} binds no reference object of one schema: transactions bind objects of an `
        + "object schema");
    }
  }
}

/** The owning entries a pattern's spec writes for each of its symbols given an owned schema ([CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design)),
 * each as the owner it links, the owner's symbol, or null where the entry gives the owner otherwise, by an object
 * reference, which places it as a symbol given a reference is placed; and the keys it leaves open, those of the
 * relation's keys (`Proxies._key_names`) it gives no value. An owning entry is an `as_adjacency` clause's entry
 * inserted, in the symbol's own clauses through an adjacency of its schema marked `owner()`, or in another symbol's,
 * linking it through the link such an adjacency fills. A symbol given a reference, a singleton's, a counted object's
 * (until [INI-082: eliminate counted objects](mbse:mbse-basis/proposals/PRIORITIES.md#ini-082--eliminate-counted-objects)) and a meta-schema's, placed by its name (object identity 86), are left out: the rule leaves
 * them alone. Read through the visitors of the spec's clauses, each the branch its union holds
 * ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)). */
function owning(store: any, pattern: any): Map<string, [string | null, string[]][]> {
  const clauses = clausesOf(store, pattern);
  const schemas = new Map<string, any>([...pattern.symbols].map(([name, symbol]: [string, any]) =>
    [name, _recordedSchema(store, name, symbol)]));
  const found = new Map<string, [string | null, string[]][]>();
  let read: [string, any, Map<string, string | null>, Set<string>][] | null = null; // the entries, once read
  for (const [name, symbol] of pattern.symbols as Map<string, any>) {
    const schema = symbol.schema;
    if (schema === null || Proxies._counted_schema(schema) || schema.singleton !== null || meta(store, schema)) continue;
    const owners = Proxies._owner_adjacencies(schema) as any[];
    const owned: [string | null, string[]][] = [];
    found.set(name, owned);
    let walk: Iterable<[string, any, Map<string, string | null>, Set<string>]>;
    if (read === null) { // the first symbol's walk reads them, in order; the others walk what it read
      read = [];
      walk = insertedEntries(clauses, schemas, read);
    } else {
      walk = read;
    }
    for (const [other, adjacency, links, values] of walk) {
      const relation = adjacency.relation;
      if (other === name && adjacency.owner) { // its own: the entry links its owner
        const link = [...relation.entry.links.keys()].find((held: string) => held !== adjacency.me) as string;
        const keys = Proxies._key_names(relation, link, adjacency.me) as string[];
        owned.push([links.get(link) ?? null, keys.filter((key) => !values.has(key))]);
        continue;
      }
      for (const [link, linked] of links) { // its owner's: the entry links it
        if (linked === name && owners.some((a: any) => a.relation === relation && a.me === link)) {
          const keys = Proxies._key_names(relation, adjacency.me, link) as string[];
          owned.push([other, keys.filter((key) => !values.has(key))]);
        }
      }
    }
  }
  return found;
}

/** Each entry a pattern's `as_adjacency` clauses insert, in spec order, as the symbol whose clause inserts it, the
 * adjacency of that symbol's schema it is inserted through, and what it gives (`entryGiven`), each appended to `read`
 * as it is yielded, so that `owning` reads the entries once, however many symbols it walks them for. */
function* insertedEntries(clauses: Map<string, any[]>, schemas: Map<string, any>,
  read: [string, any, Map<string, string | null>, Set<string>][]): Generator<[string, any, Map<string, string | null>, Set<string>]> {
  for (const [other, given] of clauses) {
    for (const clause of given) {
      const written = clause.as_adjacency; // the branch its union holds; empty where it holds another
      if (written.as_schema() === null) continue;
      const adjacency = schemas.get(other).adjacencies.get(written.name.get());
      for (const [, verb] of heldBy(written.mutations)) {
        const inserted = verb.insert;
        if (inserted.as_schema() === null) continue;
        for (const [, entry] of heldBy(inserted.entries)) {
          const [links, values] = entryGiven(entry);
          read.push([other, adjacency, links, values]);
          yield [other, adjacency, links, values];
        }
      }
    }
  }
}

/** What an entry's clause gives, read through its visitors, each part the branch its union holds: the links it sets,
 * each the symbol whose object it links, or null where it links an object otherwise, by an object reference, a
 * parameter reference, or one it defines; and the properties it gives a value. */
function entryGiven(entry: any): [Map<string, string | null>, Set<string>] {
  const links = new Map<string, string | null>();
  const values = new Set<string>();
  for (const [, part] of heldBy(entry.mutations)) {
    const [link, value] = [part.as_link, part.as_property];
    if (link.as_schema() !== null) {
      for (const [, verb] of heldBy(link.mutations)) links.set(link.name.get(), verb.set.reference.symbol.get() ?? null);
      continue;
    }
    for (const [, verb] of heldBy(value.mutations)) if (verb.set.as_schema() !== null) values.add(value.name.get());
  }
  return [links, values];
}

/** The problems of an upsert's pattern by the rule of [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design), read from the expression alone: each symbol
 * given an owned schema that its clause writes without its owning entry, with more than one, or with one that leaves a
 * key open; each listed before its owner, which the upsert binds in the order the clause lists them; and symbols whose
 * owners own each other, none placed by a singleton or a reference. A symbol `shown` bound by a term before it, which
 * the upsert finds and never creates, is not checked, and places what it owns. */
function ownership(store: any, pattern: any, shown: Set<string>): string[] {
  const found = new Map([...owning(store, pattern)].filter(([name]) => !shown.has(name)));
  const listed = [...pattern.symbols.keys()] as string[];
  const problems: string[] = [];
  for (const [name, owners] of found) {
    const schema = store.name_of(pattern.symbols.get(name).schema);
    if (owners.length !== 1) {
      const written = owners.length === 0 ? "without its owning entry" : `with ${owners.length} owning entries`;
      problems.push(`symbol ${repr(name)} of an upsert, a ${repr(schema)}, is written ${written}: an upsert finds or `
        + "creates an owned object through its one owning entry, written in the same clause");
      continue;
    }
    const [[owner, open]] = owners as [[string | null, string[]]];
    if (open.length > 0) {
      const keys = open.map((key) => repr(key)).join(", ");
      problems.push(`symbol ${repr(name)} of an upsert, a ${repr(schema)}, is written with its owning entry leaving `
        + `${keys} open: an owning entry gives every key, so that the upsert finds what it created`);
    }
    if (owner !== null && pattern.symbols.has(owner) && !shown.has(owner) && listed.indexOf(owner) > listed.indexOf(name)) {
      problems.push(`symbol ${repr(name)} of an upsert, a ${repr(schema)}, is listed before its owner ${repr(owner)}: an `
        + "upsert binds a clause's symbols in the order it lists them, an owner before what it owns");
    }
  }
  const placed = new Map([...found].filter(([, owners]) => owners.length === 1)
    .map(([name, owners]) => [name, (owners[0] as [string | null, string[]])[0]]));
  const cycles: Set<string>[] = [];
  for (const name of placed.keys()) {
    const chain = [name];
    let owner = placed.get(name) as string | null;
    while (owner !== null && placed.has(owner)) { // an owner placed by a singleton, a reference or an object reference ends it
      if (chain.includes(owner)) {
        const cycle = chain.slice(chain.indexOf(owner));
        if (!cycles.some((seen) => seen.size === cycle.length && cycle.every((symbol) => seen.has(symbol)))) {
          cycles.push(new Set(cycle));
          problems.push(`symbols ${cycle.map((symbol) => repr(symbol)).join(", ")} of an upsert own each other: an owned `
            + "object's chain of owners starts from a singleton, a symbol given a reference or an object reference");
        }
        break;
      }
      chain.push(owner);
      owner = placed.get(owner) as string | null;
    }
  }
  return problems;
}

/** The problems of a transaction's expression (a `Mutations.OfTransaction`), on request ([PRI-007: three-valued checking on request](mbse:mbse-basis/docs/PRINCIPLES.md#PRI-007)), read from the
 * expression alone, statically, reading no data and running nothing: each upsert clause that breaks the rule of
 * [CAP-326: ownership checked in upsert clauses](mbse:mbse-basis/docs/capabilities/CAP-326.md#design) (`ownership`). It takes a context, a `Contexts.OfContext`, as every validator does
 * ([CAP-319: contexts as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-319)), null for an empty one: the symbols its `symbols` names are bound before the expression runs, such as
 * by its input frames. Traversing the expression, it keeps a context by its scoping rules
 * ([CAP-313: parameter references valid where their parameters are assigned or bound](mbse:mbse-basis/docs/capabilities/CAP-313.md#decided)): a map's and an upsert's symbols are bound in the sub-context their term
 * passes on through `then`, a reduce drops its collector's, and a partition passes on those that every branch binds; a
 * symbol the context binds when an upsert is reached is found, never created, and not checked. */
export function validate(store: any, transaction: any, context: unknown = null): string[] {
  const root = next(transaction, "mutations");
  const scope = context ?? store.Contexts.OfContext((c: any) => c);
  return root === null ? [] : validated(store, root, scope)[0];
}

/** The problems of a term and those after it (`validate`), given the context it is reached in; and the context its
 * chain ends with. */
function validated(store: any, term: any, context: unknown): [string[], unknown] {
  const problems: string[] = [];
  const kind = kindOf(store, term);
  if (kind === "map" || kind === "upsert") {
    for (const entry of term[kind === "map" ? "symbols" : "exists"]) {
      const pattern = entry.pattern;
      if (kind === "upsert") problems.push(...ownership(store, pattern, new Set(Contexts.entries(store, context, "symbols").keys())));
      const own = store.Contexts.OfContext((c: any) => c.symbols(Object.fromEntries([...pattern.symbols.keys()].map((name: string) =>
        [name, (s: any) => s.name(name)]))));
      context = Contexts.within(store, context, own);
    }
  } else if (kind === "reduce") {
    for (const entry of term.symbols) {
      const dropped = new Set<string>(entry.collector.symbols);
      context = keeping(store, context,
        new Set([...Contexts.entries(store, context, "symbols").keys()].filter((name) => !dropped.has(name))));
    }
  } else if (kind === "partition") {
    const arms = [...term.branches].map((entry: any) => entry.branch);
    const otherwise = next(term, "none");
    const joined = (otherwise === null ? arms : [...arms, otherwise]).map((arm) => validated(store, arm, context));
    for (const [found] of joined) problems.push(...found);
    if (joined.length > 0) {
      const held = joined.map(([, scope]) => new Set(Contexts.entries(store, scope, "symbols").keys()));
      const [first] = joined as [[string[], unknown]];
      context = keeping(store, first[1], new Set([...(held[0] as Set<string>)].filter((name) => held.every((names) => names.has(name)))));
    }
  }
  const after = next(term, "then");
  if (after === null) return [problems, context];
  const [found, scope] = validated(store, after, context);
  return [[...problems, ...found], scope];
}

/** A context as `context`, but binding only the symbols `names` names: as a reduce leaves it, dropping symbols, or a
 * partition's join, keeping those every branch binds. A copy, as `Contexts.within` makes one. */
function keeping(store: any, context: unknown, names: Set<string>): unknown {
  const schema = store.registered(Contexts.CONTEXT);
  const written = Plain.ToPlain(store)(schema, context) as Plain.PlainMap;
  const symbols = new Map([...((written.get("symbols") as Plain.PlainMap | undefined) ?? [])].filter(([name]) => names.has(name)));
  written.set("symbols", symbols);
  return Plain.FromPlain(store)(schema, new Map([...written].filter(([, entries]) => (entries as Plain.PlainMap).size > 0)));
}

/** Whether `schema` is a meta-schema: its objects are schema objects (`Schemas.OfObject`, ...), written by their builders
 * (object identity 86 in [CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md#decided)). */
function meta(store: any, schema: any): boolean {
  return store._meta_builder(store.name_of(schema)) !== null;
}

/** Whether an expression writes schemas: an upsert or an update of it binds a symbol of a meta-schema. A cache layer
 * runs such a transaction, an install, itself, after the layer below has, as a store with no layer below does. */
export function _writesSchemas(store: any, transaction: any): boolean {
  const terms: any[] = transaction === null ? [] : [next(transaction, "mutations")];
  while (terms.length > 0) {
    const term = terms.pop();
    if (term === null) continue;
    const kind = kindOf(store, term);
    if (kind === "upsert" || kind === "update") {
      for (const entry of term[kind === "upsert" ? "exists" : "apply"]) {
        if ([...entry.pattern.symbols.values()].some((symbol: any) => symbol.schema !== null && meta(store, symbol.schema))) {
          return true;
        }
      }
    } else if (kind === "partition") {
      terms.push(...[...term.branches].map((entry: any) => entry.branch), next(term, "none"));
    }
    terms.push(next(term, "then"));
  }
  return false;
}

/** The elements of a container, read through its visitor, in order. */
function elementsOf(container: any): [unknown, any][] {
  const found: [unknown, any][] = [];
  container.as_container((c: any) => c.as_entries((pairs: Iterable<[unknown, any]>) => {
    found.push(...pairs);
  }));
  return found;
}

/** The elements of the container a property holds, read through its visitor, in order. */
function heldBy(property: any): [unknown, any][] {
  let found: [unknown, any][] = [];
  property.as_value((a: any) => {
    found = elementsOf(a);
  });
  return found;
}

/** An entry a spec's clause inserts, as `insertions` reads it: the links it sets, each with the symbol whose object it
 * links, null where it links one otherwise, in order; and its properties' clauses, each its visitor, in order. */
type Inserted = [[string, unknown][], any[]];

/** A spec's adjacency clauses, by symbol (`clauses`, as `clausesOf` gives them): each as the adjacency's name and the
 * entries it inserts, read through their visitors once, so that `Interpreter._located` reads none again for each symbol
 * it places (object identity 60 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided)). */
function insertions(clauses: Map<string, any[]>): Map<string, [string, Inserted[]][]> {
  const found = new Map<string, [string, Inserted[]][]>();
  for (const [other, given] of clauses) {
    const written: [string, Inserted[]][] = [];
    found.set(other, written);
    for (const clause of given) {
      const [kind, body] = branchOf(clause);
      if (kind !== "as_adjacency") continue;
      const entries: Inserted[] = [];
      for (const entry of verbsOf(body).filter(([verb]) => verb === "insert").flatMap(([, held]) => held)) {
        const parts = elementsHeld(entry.mutations).map(branchOf);
        entries.push([
          parts.filter(([partKind]) => partKind === "as_link")
            .map(([, part]) => [part.name.get(), verbOf(part).set.reference.symbol.get()] as [string, unknown]),
          parts.filter(([partKind]) => partKind === "as_property").map(([, part]) => part),
        ]);
      }
      written.push([body.name.get(), entries]);
    }
  }
  return found;
}

/** A pattern's spec, by symbol: the clauses of the object each binds, each a `Mutations.OfObject` union's visitor, its
 * items in order, read through the visitors of its spec, a container of `Mutations.OfPattern`s ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)). */
function clausesOf(store: any, pattern: any): Map<string, any[]> {
  const builder = Builders._builder_for(pattern) as new (...args: unknown[]) => any;
  const read = new builder(pattern, false, store);
  const clauses = new Map<string, any[]>();
  for (const [, item] of heldBy(read.spec)) {
    for (const [name, given] of elementsOf(item)) {
      if (!clauses.has(name as string)) clauses.set(name as string, []);
      (clauses.get(name as string) as any[]).push(...elementsOf(given).map(([, written]) => written));
    }
  }
  return clauses;
}

/** Whether a spec's clause gives its object's identity, by which an upsert finds it: a schema object's name (86), an
 * owned object's owning entry (60). */
function identifies(store: any, schema: any, clause: any): boolean {
  const [kind, body] = branchOf(clause);
  if (kind === "as_property") return body.name.get() === "name" && meta(store, schema);
  return schema.adjacencies.get(body.name.get()).owner && verbsOf(body).some(([verb]) => verb === "insert");
}

/** An entry a spec removes, as a `Changes.OfEntry.Remove` names it: its links, each a `Changes.OfLink` as plain data, by
 * the symbol or the path the spec gives, and the properties it gives values, as plain data; null where it defines an
 * object where it links it, or stands a parameter in one's place, which a removal cannot name. Read through the entry's
 * visitors. */
function removal(store: any, relation: any, entry: any): [Plain.PlainMap, Plain.PlainMap] | null {
  const links: Plain.PlainMap = new Map();
  const values: Plain.PlainMap = new Map();
  for (const part of elementsHeld(entry.mutations)) {
    const [kind, body] = branchOf(part);
    const name = body.name.get();
    if (kind === "as_property") {
      const [present, plain] = given(store, body, relation.entry.properties);
      if (present) values.set(name, plain as Plain.PlainData);
      continue;
    }
    const reference = heldObject(verbOf(body).set.reference);
    if (reference === null) return null;
    const symbol = reference.symbol.get();
    links.set(name, symbol !== null ? new Map([["symbol", symbol]])
      : new Map([["reference", new Map([["path", plainOf(store, reference.path) as Plain.PlainData]])]]));
  }
  return [links, values];
}

/** The symbols whose objects an entry links, read through its visitors, its own and those of the objects it defines. */
function symbolRefs(entry: any): string[] {
  const found: string[] = [];
  for (const part of elementsHeld(entry.mutations)) {
    const [kind, body] = branchOf(part);
    if (kind === "as_link") {
      const held = verbOf(body).set;
      const symbol = held.reference.symbol.get();
      const defined = heldObject(held.def);
      if (symbol !== null) {
        found.push(symbol);
      } else if (defined !== null) {
        for (const clause of elementsHeld(defined.mutations)) {
          const [clauseKind, clauseBody] = branchOf(clause);
          if (clauseKind === "as_adjacency") {
            for (const [, nested] of verbsOf(clauseBody)) for (const each of nested) found.push(...symbolRefs(each));
          }
        }
      }
    }
  }
  return found;
}

/** The value a spec's property clause, or an entry's, gives, read through its visitor, as schema data: the value its
 * verb's `set` holds as a value of the property's schema, `properties` its holder's (a scalar, or a value carrying its
 * schema, a parameter reference standing in its place among them); null where it clears the property. */
function payloadOf(store: any, member: any, properties: Map<string, any>): unknown {
  const held = verbOf(member).set;
  if (held.as_schema() === null) return null;
  return Plain._held_by(store, held.value, properties.get(member.name.get()).schema);
}

/** What a spec's property clause, or an entry's, gives, as `[present, plain]`, read through its visitor: the value its
 * verb's `set` gives, as `Plain` writes a value of the property's schema, `properties` its holder's; absent where it
 * clears the property. A layer's `value` gives a property's value the same way, so that the two compare. */
function given(store: any, member: any, properties: Map<string, any>): [boolean, unknown] {
  const held = verbOf(member).set;
  if (held.as_schema() === null) return [false, null];
  return [true, Plain._value(held.value, properties.get(member.name.get()).schema, Plain._names(store))[1]];
}

/** Whether two `[present, plain]` agree: both absent, or both present with the same plain value. */
function agree([present, plain]: [boolean, unknown], [wanted, value]: [boolean, unknown]): boolean {
  return present === wanted && (!present || Plain._symbol(plain) === Plain._symbol(value));
}

// --- The interpreter: what every layer interprets alike ---

/** Whether an object holds one entry of `relation` at most from its link `me`: a `unique` clause makes `me` determine
 * every other link and property. What a layer's `Interpreter.insert` checks before it inserts an entry through an
 * adjacency of link `me`, to replace the one held, but where a removal from the relation removed nothing (CAP-293). */
export function single(relation: any, me: string): boolean {
  return Proxies._single(relation, me);
}

/** A layer's transaction interpreter, the base class of each kind of layer's: what every layer interprets alike
 * ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#stacking-by-mutation-transactions)), so that each refuses what every layer refuses. It drives the
 * walk of a transaction's terms (map, upsert, update, reduce, partition, include, exclude, then), binding symbols;
 * the frames, each annotated with what failed as a term processed it ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)); unique clauses, which a layer checks at its
 * commit (`check_uniques`); and the stream `txn.exec` gives, each frame carrying its scope and, where it halted, its
 * remainder, each input frame's frames ending with its completion marker, the first carrying its journal.
 *
 * Each kind of layer's class, coupled with the layer, gives what only that layer knows, as the hooks below: its reads of
 * its own storage, which the interpreter drives as the walk needs them, not through the Store interface; its writes;
 * and its transaction's uid. `store` is the store whose schemas the expressions are read by. Every write is made in the
 * layer's transaction open, its one proposals: a frame's writes are visible to the frames interpreted after it, and an
 * error annotated on any frame aborts the transaction, whole (CAP-124). An object the layer
 * holds is, to the interpreter, what its hooks give for it, compared by identity
 * ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#design)): a store in memory's are its proxies' durable objects (`InMemory`). */
export abstract class Interpreter {
  /** How deep in interpreting a term read-only: a write halts the frame (`_written`). */
  _reading = 0;
  /** How many writes it made: whether a term changed anything processing a frame. */
  _writes = 0;

  constructor(readonly store: any) {
    if (new.target === Interpreter) throw new TypeError("Interpreter is abstract: a layer's class gives its hooks");
  }

  // --- What a layer gives: reads of its own storage ---

  /** The objects a symbol of `schema` ranges over, among those the layer holds: a singleton schema's, its singleton; a
   * meta-schema's, the named schema objects of its kind, the framework's left out; data's, every object of it. */
  abstract candidates(schema: any): any[];

  /** The schema object of the meta-schema `schema` named `name`, the layer's own included, a module by its path, the
   * root module where `name` is null; none where it holds none (86). */
  abstract named(schema: any, name: string | null): any[];

  /** The object an object reference designates among what the layer holds, given the reference's path as plain data
   * (`References.OfObject`'s `path`); null where it holds none (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)). */
  abstract designated(path: unknown): any;

  /** The schema of an object the layer holds. */
  abstract schema_of(target: any): any;

  /** What tells an object the layer holds apart from every other: frames that bind the same objects are one, where a
   * reduce drops symbols, and a counted object an upsert made is found again by it (63). */
  abstract key(target: any): unknown;

  /** A property's value, `[present, plain]`, as a spec gives it: the property `name` of `holder`, an object of `schema`
   * or an entry of the relation whose entry schema is `schema`, its value as `Plain` writes it. Of a pattern
   * (`Schemas.OfPattern`), `name` "spec" gives its spec, read through its visitors ([CAP-331: a pattern's spec held as schema data](mbse:mbse-basis/docs/capabilities/README.md#CAP-331)). */
  abstract value(holder: any, schema: any, name: string): [boolean, unknown];

  /** The entries of an object's adjacency `name`, `schema` the object's, in the order they were added: those of its
   * relation that link it through the adjacency's link. */
  abstract entries(target: any, schema: any, name: string): any[];

  /** The object an entry links through its link `name`, a parameter reference in its place (CAP-312); null where the
   * link is not set. */
  abstract link(entry: any, name: string): any;

  /** Every entry of `relation` that links `target`, through any of its links: those a unique clause is checked
   * against. */
  abstract linking(target: any, relation: any): any[];

  /** An entry's property `name`, as its relation's unique clauses compare it; null where it is not set
   * ([CAP-111: equality and ordering defined by the schema](mbse:mbse-basis/docs/capabilities/CAP-111.md)). */
  abstract part(entry: any, name: string): unknown;

  /** An entry's links and properties `names`, as a message shows them. */
  abstract shown(entry: any, names: string[]): string;

  /** What a frame given back binds for an object ([CAP-315: every read within a transaction or through a follow](mbse:mbse-basis/docs/capabilities/CAP-315.md#decided)): its reference, a
   * `References.OfObject`, a value that outlives the transaction (a schema object as itself), or a `Refused` where it
   * has none. Its journal's state is read through the hooks that read (`value`, `entries`, `link`, `schema_of`), and
   * written in the journal language (`Changes.state`). */
  abstract given(target: any): any;

  // --- What a layer gives: its writes, which the interpreter makes only writing (`_written`) ---

  /** Writes a property of an object of `schema`, as a spec gives it: set to `value`, a scalar or a value carrying its
   * schema (a parameter reference standing in its place among them), or cleared where it is null; of a pattern, `name`
   * "spec", its spec, in place of what it held. */
  abstract assign(target: any, schema: any, name: string, value: unknown): void;

  /** Adds an entry to an object's adjacency `name`: linking it and `links`, each an object by its link, its properties
   * `values` by name, each a scalar or a value carrying its schema; replacing the one it holds where its relation lets it hold one at most, but where a
   * removal from the relation removed nothing (CAP-293). */
  abstract insert(target: any, schema: any, name: string, links: Map<string, any>, values: Map<string, unknown>): void;

  /** Removes the entries of an object's adjacency `name` at `positions`, as `entries` gives them, deleting what an
   * owning entry owned (object identity 48 in [CAP-121: owned objects deleted in cascade](mbse:mbse-basis/docs/capabilities/CAP-121.md#decided)); none, a removal that removed nothing, is noted
   * (CAP-293). */
  abstract remove(target: any, schema: any, name: string, positions: number[]): void;

  /** A new object of `schema`, its properties `values` set by name, each a scalar or a value carrying its schema;
   * `within`, where it is defined where an adjacency links it, the schema of the object that holds the adjacency and its
   * name. */
  abstract create(schema: any, values: Map<string, unknown>, within?: [any, string] | null): any;

  /** The counted object an upsert made for `index`, as long as the layer holds it, null where none (63); given `made`,
   * remembers it. */
  abstract upserted(index: string, made?: any): any;

  // --- What a layer gives: its transaction ---

  /** The uid of the transaction open, as its record and its journal give it: an upsert that gives no key is keyed by it
   * (102 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided)). */
  abstract uid(): string;

  /** The layer's transaction, `body` given the transaction open (`Transaction`), whose `exec` this interpreter runs,
   * giving what `body` returns: what `store.transduce` opens for each stream, and the deprecated `store.transaction`
   * too, so that a layer gives its transaction here, not by the store's methods. As `body` returns, it commits; it
   * commits nothing where the transaction is refused (`Transaction.refusal`, CAP-309) or a write within it failed having
   * written, throwing that error, nor where `body` throws; it checks the unique clauses of what it inserted
   * (`check_uniques`) at its commit. A store in memory's is `InMemory`'s. */
  abstract transaction<T>(body: (txn: Transaction) => T): T;

  // --- What a layer gives: what it does where it holds no such object ---

  /** Whether the layer is a cache layer, a store over another, which interprets read-only over what it can know it
   * holds all of, halting a frame elsewhere for the layer below (a cache layer's completeness rule). */
  get cache(): boolean {
    return false;
  }

  /** The life of the layer's transaction open, which a layer may give a frame's `Refused` (`given`); a store in
   * memory's gives its store's own. */
  get life(): unknown {
    return null;
  }

  /** Whether the layer holds all of an object, so that its interpreter may read it: a layer with no layer below holds
   * all it holds. */
  knows(_target: any): boolean {
    return true;
  }

  // --- The stream ---

  /** `txn.exec`: the stream of the frames `remainder`, the visitor of a term, a whole transaction's expression, a
   * callback building one (`Builders.Store.expressed`) or null, makes of `frame`, a `References.OfFrame` value or a
   * stream of them, within `txn`. */
  exec(txn: Transaction, frame: unknown, remainder: unknown, allow_write: boolean): Observable<any> {
    return this._exec(txn, frame, _remainder(this.store, expressionOf(this.store, remainder)), allow_write);
  }

  /** `txn.exec`'s stream ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)), within the transaction `txn` holds, produced as each subscriber
   * subscribes: each input frame, as it arrives, taken as the interpreter binds (`Transaction._taken`), extended through
   * `remainder`, its frames given as they are made of it, each a `References.OfFrame` value (`Transaction._give`), then
   * a `References.OfEnd` value of its scope, its id, which marks the end and carries nothing else. Each given back is
   * its journal (CAP-318, `_givenBack`), whose id is the transaction's uid and the frame's position in the stream,
   * carries its input frame's id, `scope`, and, where it halted read-only, its `remainder`. A terminal frame is given
   * too; an input frame that is terminal is passed through, uninterpreted. What a frame changed is in the layer's
   * transaction, which commits it. An error a term meets processing a frame is annotated on it (CAP-309). An error of no
   * one frame is the stream's error, its `frames` every frame the transaction gave, and those made of the input frame
   * it arose processing; where that input frame's interpretation had written, what it wrote stays until the transaction
   * aborts, and the transaction commits nothing, throwing the error at the end of its scope (`Transaction._raise`). */
  _exec(txn: Transaction, given: unknown, remainder: _Remainder, write: boolean): Observable<any> {
    return new Observable<any>((observer) => {
      const store = this.store;
      let made: _Frame[] = [];
      let writes = this._writes;
      const emit = (item: unknown): void => {
        observer.next!(item);
        if (observer.closed) throw new Unsubscribed();
      };
      let index = 0; // the input frames' positions
      const step = (value: unknown): void => { // one item of the input, as it arrives
        writes = this._writes;
        txn._open();
        if (marker(store, value)) { // an end in the input: passed through
          txn._count += 1;
          emit(value);
          return;
        }
        const frame = txn._taken(store, value);
        const scope = frame.scope ?? String(index);
        index += 1;
        const ahead: _Frame[] = frame.terminal // a routing mark, passed through
          ? [new _Frame(Map.prototype.entries.call(frame) as IterableIterator<[string, any]>, frame.errors,
            frame.remainder, scope, frame.journal, true)]
          : this._extended(remainder, frame, write, scope, made);
        made = [];
        for (const item of ahead) {
          if (item.journal !== null) item.journal = identified(store, item.journal, `${this.uid()}#${txn._count}`);
          txn._count += 1;
          emit(txn._give(store, item));
        }
        txn._count += 1;
        emit(store.References.OfEnd((e: any) => e.scope(scope)));
      };
      try {
        if (given instanceof Observable) { // a stream of its own, each item taken as it is given
          let failure: { error: unknown } | null = null;
          let upstream: Subscription | null = null;
          given.subscribe({
            start: (subscription) => { upstream = subscription; },
            next: (value) => { // given nothing more once it is left
              try {
                step(value);
              } catch (error) {
                failure = { error };
                upstream!.unsubscribe(); // left
              }
            },
            error: (error) => { failure = { error }; }, // a stream that fails: its error, as one of no one frame
          });
          if (failure !== null) throw (failure as { error: unknown }).error;
        } else {
          const one = Proxies._isFunction(given) || innerOf(given) instanceof Proxies._internals._RecordData;
          for (const value of (one ? [given] : given as Iterable<unknown>)) step(value); // taken as it arrives
        }
      } catch (error) {
        if (error instanceof Unsubscribed) return;
        (error as any).frames = made;
        if (this._writes !== writes) { // a frame's partial writes: the transaction commits nothing
          txn._refuse(new FrameError("$", (error as Error).name, (error as Error).message, error), true);
        }
        observer.error!(error);
        return;
      }
      observer.complete!();
    });
  }

  /** The frames given back of one input frame, extended through `remainder`; `made` gathers them as made, for an error
   * thrown after. */
  _extended(remainder: _Remainder, frame: _Frame, write: boolean, scope: string, made: _Frame[]): _Frame[] {
    made.push(...this._one(remainder, frame, write, scope));
    return this._givenBack(made, scope);
  }

  /** Executes a transaction's expression over the layer, sequentially (object identity 85 to 89 in [FEA-030: clean mutation-based transactional API](mbse:mbse-basis/docs/features/FEA-030.md)): its stream
   * starts as one frame, empty, which its root term transforms and passes on through `then`, within the transaction
   * open. Gives the frames its chain ends with, as bound. Where a frame is annotated with an error, it throws the first
   * error annotated (`_raised`), what it wrote staying until the transaction aborts. */
  _execute(transaction: any): _Frame[] {
    return _raised(this._frames(transaction));
  }

  /** The frames a transaction's expression gives, throwing nothing for an error a term meets processing a frame: that
   * frame is annotated with it, as bound as it was, and the others go on ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)). Gives the frames its chain
   * ends with, then those annotated, in the order their errors arose; what it wrote is the transaction open's, which an
   * annotated frame's error aborts, whole (CAP-124). An error in the expression itself, found before it runs, is
   * thrown, its `frames` none; one thrown at the commit, which no frame made, is thrown as it is, its `frames` all the
   * frames, none annotated. What `txn.exec` gives, as a stream, is `_exec`'s. */
  _frames(transaction: any): _Frame[] {
    const root = next(transaction, "mutations");
    let made: _Frame[] = [];
    try {
      if (root !== null) check(this.store, root, new Set());
      const state = new Run(transaction, true, null);
      made = root === null ? [new _Frame()]
        : this._run(root, [new _Frame()], ["mutations", 0, kindOf(this.store, root)], state);
      made = [...made.filter((frame) => !frame.terminal), ...state.failed];
    } catch (error) {
      (error as any).frames = made;
      throw error;
    }
    return made;
  }

  /** The frames a transaction gives back, made within it, each its journal (CAP-318, `_Frame`): its symbols, each bound
   * object by its reference (CAP-315, `given`), a counted one left out and refused; and the state its path's clauses
   * reference (`_referenced`), read through the layer's hooks and written in the journal language (`Changes.state`).
   * Its bindings are read from its journal; each carries `scope`, and its remainder where it halted. */
  _givenBack(frames: _Frame[], scope: string | null = null): _Frame[] {
    return frames.map((frame) => {
      const entries = [...Map.prototype.entries.call(frame) as IterableIterator<[string, any]>];
      const references = new Map(entries.map(([symbol, target]) => [symbol, this.given(target)]));
      const [properties, held, removed] = this._referenced(frame, references);
      const journal = Changes.state(this, new Map(entries.map(([symbol, target]) => [symbol, [target,
        references.get(symbol)]] as [string, [any, any]])), properties, held, removed);
      const bound = Changes._bindings(journal);
      return new _Frame([...references].map(([symbol, reference]) => [symbol, bound.has(symbol) ? bound.get(symbol)
        : reference] as [string, any]), frame.errors, frame.remainder, scope, journal, frame.terminal);
    });
  }

  /** The state a frame's path's clauses reference or change (CAP-318): of each term that made it, and each ancestor of
   * that term (`_trail`), each a map, an upsert or an update, the properties each clause names of an object a symbol
   * binds that has a reference, `[symbol, name]`; the relation entries it names on an adjacency of one that are held,
   * `[symbol, adjacency, entry, names]`, `names` the entry's properties it carries, all of them; and those it removes,
   * or a map finds absent, that are not, `[symbol, adjacency, links, properties]`, its links each a `Changes.OfLink` as
   * plain data, by the symbol or the path the clause gives, all of an adjacency it clears none and no properties. An
   * entry's that links a symbol the frame does not bind, or one refused, is left out, and a removal's that defines an
   * object where it links it or stands a parameter in one's place. The schema is not consulted for more.
   *
   * An include on the path adds, of each such object, each property it lists that the object's schema declares, and
   * each entry held of each adjacency it lists that the schema declares, carrying those of its relation's properties the
   * include lists; an exclude takes out each property it lists, from objects and from the entries held alike, and each
   * entry, held or removed, of each adjacency it lists. The terms apply in the path's order, so that the later decides
   * ([CAP-324: include and exclude terms](mbse:mbse-basis/docs/capabilities/CAP-324.md#design)). */
  _referenced(frame: _Frame, references: Map<string, any>):
    [[string, string][], [string, string, any, string[]][], [string, string, Plain.PlainMap, Plain.PlainMap][]] {
    const properties = new Map<string, [string, string]>();
    const entries: [string, string, any, string[]][] = [];
    const removed: [string, string, Plain.PlainMap, Plain.PlainMap][] = [];
    const bound = (symbol: string): any => Map.prototype.get.call(frame, symbol);
    const data = new Set([...references].filter(([symbol, reference]) => _isReference(this.store, reference)
      && reference !== bound(symbol)).map(([symbol]) => symbol));
    for (const term of frame._trail) {
      const kind = kindOf(this.store, term);
      if (kind === "include" || kind === "exclude") {
        this._listing(kind, listedOf(term), frame, data, properties, entries, removed);
        continue;
      }
      if (kind !== "map" && kind !== "upsert" && kind !== "update") continue;
      const pattern = patternOf(term, kind === "map" ? "symbols" : kind === "upsert" ? "exists" : "apply", kind);
      for (const [symbol, clauses] of clausesOf(this.store, pattern)) {
        if (!data.has(symbol)) continue;
        const target = bound(symbol);
        const schema = this.schema_of(target);
        const written = clauses.map((clause) => {
          const [kind_, body] = branchOf(clause);
          return [kind_, body, body.name.get()] as [string, any, string];
        });
        for (const [, , name] of written.filter(([kind_]) => kind_ === "as_property")) {
          const key = JSON.stringify([symbol, name]);
          if (!properties.has(key)) properties.set(key, [symbol, name]);
        }
        for (const [, body, name] of written.filter(([kind_]) => kind_ === "as_adjacency")) {
          const relation = schema.adjacencies.get(name).relation;
          const held = this.entries(target, schema, name);
          for (const [verb, specs] of verbsOf(body)) {
            if (verb === "clear" && held.length === 0) removed.push([symbol, name, new Map(), new Map()]);
            for (const spec of specs) {
              if (symbolRefs(spec).some((symbol_) => !data.has(symbol_))) continue;
              const found = held.filter((entry) => this._matches(relation, entry, spec, frame))
                .map((entry) => [symbol, name, entry, [...relation.entry.properties.keys()]] as
                  [string, string, any, string[]]);
              entries.push(...found);
              const removing = found.length > 0 || verb !== "remove" ? null : removal(this.store, relation, spec);
              if (removing !== null) removed.push([symbol, name, ...removing]);
            }
          }
        }
      }
    }
    return [[...properties.values()], entries, removed];
  }

  /** What an include adds to the state a frame's path references, or an exclude takes out of it, of each object a symbol
   * binds that has a reference, in place (`_referenced`, CAP-324): never a relation entry a symbol binds, and never the
   * objects an entry links, which are not bound. */
  _listing(kind: string, listed: [any[], any[]], frame: _Frame, data: Set<string>,
    properties: Map<string, [string, string]>, entries: [string, string, any, string[]][],
    removed: [string, string, Plain.PlainMap, Plain.PlainMap][]): void {
    const [listedProperties, listedAdjacencies] = listed;
    const bound = (symbol: string): any => Map.prototype.get.call(frame, symbol);
    const schemas = new Map([...Map.prototype.keys.call(frame) as IterableIterator<string>].filter((symbol) =>
      data.has(symbol)).map((symbol) => [symbol, this.schema_of(bound(symbol))] as [string, any]));
    if (kind === "include") {
      for (const [symbol, schema] of schemas) {
        for (const name of declaring(schema.properties, listedProperties)) {
          const key = JSON.stringify([symbol, name]);
          if (!properties.has(key)) properties.set(key, [symbol, name]);
        }
        for (const adjacency of declaring(schema.adjacencies, listedAdjacencies)) {
          const carried = declaring(schema.adjacencies.get(adjacency).relation.entry.properties, listedProperties);
          entries.push(...this.entries(bound(symbol), schema, adjacency).map((entry) =>
            [symbol, adjacency, entry, carried] as [string, string, any, string[]]));
        }
      }
      return;
    }
    for (const [symbol, schema] of schemas) {
      for (const name of declaring(schema.properties, listedProperties)) properties.delete(JSON.stringify([symbol, name]));
    }
    const excluded = new Map([...schemas].map(([symbol, schema]) =>
      [symbol, declaring(schema.adjacencies, listedAdjacencies)] as [string, string[]]));
    removed.splice(0, removed.length, ...removed.filter(([symbol, adjacency]) => !excluded.get(symbol)!.includes(adjacency)));
    entries.splice(0, entries.length, ...entries.filter(([symbol, adjacency]) => !excluded.get(symbol)!.includes(adjacency))
      .map(([symbol, adjacency, entry, carried]) => {
        const dropped = declaring(schemas.get(symbol).adjacencies.get(adjacency).relation.entry.properties, listedProperties);
        return [symbol, adjacency, entry, carried.filter((name) => !dropped.includes(name))] as [string, string, any, string[]];
      }));
  }

  // --- The walk of the terms ---

  /** The frames one input frame gives, within the transaction open: those the remainder's chain ends with, then those
   * that halted read-only, then those annotated with an error. A frame given annotated is given back as it is, executed
   * no further; one whose reference designates nothing is annotated so, but where a cache layer interprets read-only,
   * where it holds the reference, unresolved, and halts. An error in the expression, as the frame's symbols leave it, is
   * thrown. */
  _one(remainder: _Remainder, given: _Frame, write: boolean, scope: string): _Frame[] {
    const frame = this._taken(given, remainder, !write && this.cache);
    if (frame.errors.length > 0 || remainder.at.length === 0) return [frame];
    const term = termAt(remainder.transaction, remainder.at);
    check(this.store, term, new Set(frame.keys()));
    const state = new Run(remainder.transaction, write, scope);
    const made = this._run(term, [frame], [...remainder.at], state);
    return [...made, ...state.halted, ...state.failed];
  }

  /** An input frame, as the interpreter binds: each symbol's object by what its reference designates, a schema object or
   * a layer's object as itself; annotated where one designates nothing, or is refused (CAP-309); `keep`, a reference that
   * designates nothing the layer holds kept as it is, unresolved (`_unresolved`). Its path, the terms before the
   * remainder's, is derived from the expression and the remainder's position (`ancestors`). */
  _taken(given: _Frame, remainder: _Remainder, keep = false): _Frame {
    const frame = new _Frame(null, given.errors);
    frame._trail = ancestors(remainder.transaction, remainder.at);
    // a frame's as it holds them, a counted object resumed among them
    for (const [name, value] of Map.prototype.entries.call(given) as IterableIterator<[string, any]>) {
      const bound = this._bound(value);
      if (bound !== ABSENT) {
        frame.set(name, bound);
      } else if (keep) {
        frame.set(name, Proxies._durable(value));
      } else {
        const error = new LookupError(`symbol ${repr(name)} of the frame: no object of the store has its reference's path`);
        frame.errors.push(new FrameError(remainder.subterm, error.name, error.message, error));
      }
    }
    return frame;
  }

  /** What a symbol of an input frame binds: the object its reference designates, `ABSENT` where it designates nothing
   * the layer holds; a counted object, which a frame given back within the transaction binds (`Transaction._counted`),
   * itself; else what it holds. */
  _bound(value: unknown): any {
    if (value instanceof Refused) return value.target;
    const target = Proxies._deref(value);
    if (_isReference(this.store, target)) {
      const found = this.designated((Plain.ToPlain(this.store)(Proxies._innerOf(target)._schema, target) as
        Map<string, unknown>).get("path"));
      return found === null || found === undefined ? ABSENT : Proxies._durable(found);
    }
    return Proxies._durable(value);
  }

  /** Whether a frame holds a reference that designates nothing the layer holds, which a cache layer's interpretation
   * read-only kept (`_taken`): it halts at the next term, for the layer below to resolve. */
  _unresolved(frame: Map<string, any>): boolean {
    return [...Map.prototype.values.call(frame) as IterableIterator<unknown>].some((value) => _isReference(this.store, value));
  }

  /** A read-only interpretation of a term over a frame (`txn.exec`, `allow_write` false): a write it would make halts
   * the frame (`_written`). */
  _readOnly<T>(read: () => T): T {
    this._reading += 1;
    try {
      return read();
    } finally {
      this._reading -= 1;
    }
  }

  /** Before each write the interpreter makes: within a read-only interpretation, the frame halts (`Halt`), writing
   * nothing. */
  _written(): void {
    if (this._reading > 0) throw new Halt();
    this._writes += 1;
  }

  /** The frames a term, `at` its path in the expression's wire form, and those after it, make of `frames`: those its
   * chain ends with. A frame a term fails to process is annotated with the error, as bound as it was, and added to
   * `state.failed`, the others going on ([CAP-309: errors annotated on frames](mbse:mbse-basis/docs/capabilities/README.md#CAP-309)). Each frame a term makes has that term on its
   * path (`_Frame._trail`), after the terms of the frame it was made of: what its journal's state is read for.
   *
   * Read-only (`state.write` false), a term is interpreted over each frame, and where it would write, before it writes
   * anything, or a map finds nothing the layer holds to bind a symbol, the frame halts, added to `state.halted` with its
   * remainder: as it was given to the term, or, where a map bound some of its symbols, binding those. A partition keeps
   * its join: a frame halted within a branch is sent below with the rest of the branch alone, and what comes back is
   * joined (`_below`). */
  _run(term: any, frames: _Frame[], at: (string | number)[], state: Run): _Frame[] {
    const store = this.store;
    const kind = kindOf(store, term);
    if (kind === "map" || kind === "upsert" || kind === "update") {
      const pattern = patternOf(term, kind === "map" ? "symbols" : kind === "upsert" ? "exists" : "apply", kind);
      const key = kind === "upsert" ? (store.member(term, "key") || this.uid()) : null;
      const made: _Frame[] = [];
      for (const frame of frames) {
        if (frame.terminal) { // a routing mark: passed through, not interpreted
          made.push(frame);
          continue;
        }
        try {
          if (state.write) {
            const before = this._writes;
            const found = this._term(kind, pattern, frame, key, null);
            const changed = this._writes > before;
            made.push(...(found.length > 0 ? on(found, frame, term, changed) : terminal([frame], changed)));
            continue;
          }
          if (this.cache && (kind !== "map" || this._unresolved(frame))) {
            state.halt(frame, at); // a cache layer's: what writes, or what it cannot resolve, the layer below
            continue;
          }
          const halted: Bound[] = [];
          try { // it halts before its first write: nothing to drop
            made.push(...on(this._readOnly(() => this._term(kind, pattern, frame, key, halted)), frame, term));
          } catch (error) {
            if (!(error instanceof Halt)) throw error;
            state.halt(frame, at); // it would write: the frame halts at the term, as it was given to it
            continue;
          }
          for (const partial of halted) state.halt(on([new _Frame(partial)], frame)[0]!, at); // a symbol nothing binds
        } catch (error) {
          frame.errors.push(new FrameError(plainPath(...at), (error as Error).name, (error as Error).message, error));
          state.failed.push(frame);
        }
      }
      frames = made;
    } else if (kind === "reduce") {
      const dropped: string[] = [...term.symbols][0].collector.symbols;
      const unique = new Map<string, _Frame>();
      const passing = frames.filter((frame) => frame.terminal);
      frames = frames.filter((frame) => !frame.terminal);
      if (!state.write && this.cache) {
        for (const frame of frames.filter((each) => this._unresolved(each))) {
          state.halt(frame, at); // a cache layer's: it cannot tell what it does not hold apart
        }
        frames = frames.filter((frame) => frame.remainder === null);
      }
      for (const frame of frames) {
        const [kept] = on([new _Frame([...frame].filter(([name]) => !dropped.includes(name)))], frame, term) as [_Frame];
        const identity = JSON.stringify([...kept].map(([name, target]) => [name, this.key(target)]));
        if (unique.has(identity)) passing.push(...terminal([frame])); // the same as one kept: terminal, where it changed
        else unique.set(identity, kept);
      }
      frames = [...unique.values(), ...passing];
    } else if (kind === "include" || kind === "exclude") { // reading only: each frame passes on, the term on its path (CAP-324)
      const listed = listedOf(term);
      const made: _Frame[] = [];
      for (const frame of frames) {
        if (frame.terminal) { // a routing mark: passed through, not interpreted
          made.push(frame);
        } else if (kind === "include" && !state.write && this.cache && this._unknown(frame, ...listed)) {
          state.halt(frame, at); // a cache layer's: what it does not know of an object, the layer below
        } else {
          made.push(...on([new _Frame(frame)], frame, term));
        }
      }
      frames = made;
    } else if (kind === "partition") {
      let arms: [(string | number)[], any][] = [...term.branches].map((entry: any, index: number) =>
        [[...at, "branches", index], entry.branch]);
      const first = store.member(term, "first");
      if (arms.length > 0 && (first || store.member(term, "last"))) { // every branch matches, none requiring constraints (87)
        arms = [first ? arms[0]! : arms[arms.length - 1]!];
      }
      const otherwise = next(term, "none");
      if (arms.length === 0 && otherwise !== null) arms = [[[...at, "none", 0, kindOf(store, otherwise)], otherwise]];
      const joined = frames.filter((frame) => frame.terminal);
      frames = frames.filter((frame) => !frame.terminal);
      if (arms.length === 0) joined.push(...terminal(frames)); // no branch: its frames end, a changed one terminal
      for (const [armAt, arm] of arms) {
        const branch = state.arm();
        joined.push(...this._run(arm, frames.map((frame) => on([new _Frame(frame)], frame, term)[0]!), armAt, branch));
        for (const partial of branch.halted) joined.push(...this._below(state, partial)); // the layer that split keeps the join
      }
      frames = joined;
    }
    const after = next(term, "then");
    return after === null ? frames : this._run(after, frames, [...at, "then", 0, kindOf(store, after)], state);
  }

  /** Whether a cache layer, interpreting an include read-only over a frame, does not know what it lists of an object the
   * frame binds: the frame holds a reference it cannot resolve, or binds an object whose schema declares a listed
   * property or adjacency and that it does not hold all of (`knows`), so that the frame halts at the term for the layer
   * below (CAP-324). */
  _unknown(frame: _Frame, properties: any[], adjacencies: any[]): boolean {
    if (this._unresolved(frame)) return true;
    for (const target of Map.prototype.values.call(frame) as IterableIterator<any>) {
      if (!this.knows(target)) {
        const schema = this.schema_of(target);
        if (declaring(schema.properties, properties).length > 0 || declaring(schema.adjacencies, adjacencies).length > 0) {
          return true;
        }
      }
    }
    return false;
  }

  /** The frames a map, an upsert or an update makes of one frame; `halted`, where it interprets read-only, gathers the
   * frames a map halts within it. */
  _term(kind: string, pattern: any, frame: _Frame, key: unknown, halted: Bound[] | null): _Frame[] {
    if (kind === "update") {
      this._writeSpec(pattern, frame);
      return [frame];
    }
    return this._bind(pattern, frame, kind === "upsert", key, halted).map((found) => new _Frame(found));
  }

  /** The frames a branch ends with where a frame halted within it, the rest of the branch alone executed below,
   * collected until the completion marker of the scope it was sent with, a branch's own: here by the loopback, the layer
   * having no layer below ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). Those annotated with an error go on to `state.failed`, as
   * they came. */
  _below(state: Run, partial: _Frame): _Frame[] {
    partial.scope = `${state.scope}/${state.sent.count}`;
    state.sent.count += 1;
    const joined: _Frame[] = [];
    const stream = this._loopback(state, partial);
    let item = stream.next().value as Item;
    while (item instanceof _Frame) { // until the completion marker, `{"end": scope}`
      (item.errors.length > 0 ? state.failed : joined).push(item);
      item = stream.next().value as Item;
    }
    return joined;
  }

  /** What a layer with no layer below gives back for a frame sent below with its remainder: the frame executed again by
   * the same layer, writing, within the transaction open; its frames, each carrying the frame's scope, then the
   * completion marker, `{"end": scope}`. */
  *_loopback(state: Run, frame: _Frame): Generator<Item> {
    for (const made of this._one(frame.remainder!, frame, true, frame.scope!)) {
      made.scope = frame.scope;
      yield made;
    }
    yield new Map([["end", frame.scope]]);
  }

  /** The frames binding a pattern's symbols that `frame` does not, each to every object of its schema whose members its
   * spec gives hold: a singleton's to the singleton (77). A symbol given a reference binds what it designates, and no
   * frame where the layer holds none (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided)). An upsert creates, where none is found, the object of a
   * symbol, and writes its spec where it does not hold; a counted object it created before from the same frame, for the
   * same symbol and key, it finds again (63), and finds none otherwise (102). Read-only, a map gives to `halted`, rather
   * than dropping, each frame as bound so far where nothing the layer holds binds a symbol; a cache layer's, each whose
   * spec does not hold, or reads what it does not hold all of, so that the layer below decides. */
  _bind(pattern: any, frame: Bound, upsert: boolean, key: unknown = null, halted: Bound[] | null = null): Bound[] {
    const store = this.store;
    const clauses = clausesOf(this.store, pattern);
    let inserted: Map<string, [string, Inserted[]][]> | null = null; // the entries it inserts, once read
    let frames: Bound[] = [new Map(frame)];
    const cache = halted !== null && this.cache; // a cache layer's, read-only: what it can know alone
    for (const name of [...pattern.symbols.keys()].filter((symbol: string) => !frame.has(symbol))) { // in the order the clause lists them
      const symbol = pattern.symbols.get(name);
      const reference = _givenReference(symbol);
      if (reference !== null) { // what it designates, or no frame where the layer holds none (references 8 in [CAP-141: queries start from a referenced object](mbse:mbse-basis/docs/capabilities/CAP-141.md#decided))
        const path = (Plain.ToPlain(store)(reference.as_schema(), reference) as Map<string, unknown>).get("path");
        const target = Proxies._durable(this.designated(path) ?? null);
        if (target === null && halted !== null) halted.push(...frames);
        frames = target === null ? [] : frames.map((partial) => new Map([...partial, [name, target]]));
        continue;
      }
      const schema = symbol.schema;
      if (cache && schema.singleton === null) { // it cannot know it holds every object of a schema: below
        halted!.push(...frames);
        return [];
      }
      const grown: Bound[] = [];
      for (const partial of frames) {
        if (schema.singleton !== null) {
          for (const target of this.candidates(schema)) grown.push(new Map([...partial, [name, target]]));
          continue;
        }
        if (upsert && Proxies._counted_schema(schema) && !meta(store, schema)) { // found only by what made it (102)
          const index = this._upsertIndex(key, name, frame);
          let made = this.upserted(index);
          if (made === null) {
            this._written();
            made = this.create(schema, new Map());
            this.upserted(index, made);
          }
          grown.push(new Map([...partial, [name, made]]));
          continue;
        }
        const own = clauses.get(name) ?? [];
        const identifying = own.filter((clause) => identifies(store, schema, clause));
        let located: unknown[] | null = null;
        if (identifying.length === 0) { // the entries read once, where a symbol is first placed by its owner's
          inserted ??= insertions(clauses);
          located = this._located(pattern, inserted, name, schema, partial);
        }
        let found: any[];
        if (located !== null) { // placed by its owner's entries, which a symbol bound before it gives (60)
          found = located;
        } else if (identifying.length > 0 && meta(store, schema)) { // a schema object by its name, the store's own included (86)
          found = this.named(schema, given(store, branchOf(identifying[0])[1], schema.properties)[1] as string | null);
        } else {
          const finding = identifying.length > 0 ? identifying : own;
          found = this.candidates(schema).filter((target: unknown) => this._holds(target, schema, finding, partial, partial));
        }
        if (found.length === 0 && halted !== null && !upsert) halted.push(partial);
        if (found.length > 0 || !upsert) {
          for (const target of found) grown.push(new Map([...partial, [name, target]]));
          continue;
        }
        grown.push(new Map([...partial, [name, this._created(schema, identifying)]]));
      }
      frames = grown;
    }
    if (upsert) {
      const declared = [...frame.keys(), ...[...pattern.symbols.keys()].filter((name: string) => !frame.has(name))];
      frames = frames.map((bound) => new Map(declared.map((name) => [name, bound.get(name)]))); // as the pattern declares them
      for (const bound of frames) this._writeSpec(pattern, bound);
      return frames;
    }
    const kept: Bound[] = [];
    for (const bound of frames) {
      if (cache && ![...clauses.keys()].every((name) => this.knows(bound.get(name)))) {
        halted!.push(bound); // what its spec reads, it does not hold all of: below
      } else if ([...clauses].every(([name, written]) =>
        this._holds(bound.get(name), this._schema(pattern, name, bound), written, bound, null))) {
        kept.push(bound);
      } else if (cache) {
        halted!.push(bound); // a cache layer drops no frame of its own judgment: what does not hold here, below decides
      }
    }
    return kept;
  }

  /** The schema of the object a pattern's symbol binds in `frame`: its own, or, given a reference, the bound object's. */
  _schema(pattern: any, name: string, frame: Bound): any {
    const schema = pattern.symbols.get(name).schema;
    return schema === null ? this.schema_of(frame.get(name)) : schema;
  }

  /** What tells apart a counted object an upsert makes (63): the upsert's key, the symbol, and the objects of the frame
   * that reached it, each as the layer tells it apart. */
  _upsertIndex(key: unknown, name: string, frame: Bound): string {
    return JSON.stringify([key, name, sortedStrings([...frame.keys()]).map((bound) => [bound, this.key(frame.get(bound))])]);
  }

  /** An object an upsert makes where it finds none: a schema object made with the name it was looked up by, so that what
   * links it before its spec is written links a named schema (86). */
  _created(schema: any, identifying: any[]): any {
    const values = new Map<string, unknown>();
    for (const clause of identifying) {
      const [kind, body] = branchOf(clause);
      if (kind === "as_property") values.set(body.name.get(), payloadOf(this.store, body, schema.properties));
    }
    this._written();
    return this.create(schema, values);
  }

  /** Where a symbol's object is owned through an adjacency it has no name for, the entry that places it in a symbol's
   * spec bound before it (object identity 60 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided)): the objects linked by each of the owner's entries agreeing with the
   * properties it gives, one where they give its keys, every one where they leave them open, none where none agrees;
   * null where no spec gives such an entry. `inserted` is the spec's entries, as `insertions` reads them, once for every
   * symbol a pattern binds. */
  _located(pattern: any, inserted: Map<string, [string, Inserted[]][]>, name: string, schema: any, frame: Bound): unknown[] | null {
    const owning = [...schema.adjacencies.values(), ...schema.anonymous].filter((a: any) => a.owner);
    for (const [other, written] of inserted) {
      if (!frame.has(other) || owning.length === 0) continue;
      for (const [adjacency, entries] of written) {
        const otherSchema = this._schema(pattern, other, frame);
        const relation = otherSchema.adjacencies.get(adjacency).relation;
        for (const [links, properties] of entries) {
          const link = links.find(([, symbol]) => symbol === name)?.[0];
          if (link === undefined || !owning.some((a: any) => a.relation === relation && a.me === link)) continue;
          return this.entries(frame.get(other), otherSchema, adjacency)
            .filter((held: any) => properties.every((p) => agree(this.value(held, relation.entry, p.name.get()),
              given(this.store, p, relation.entry.properties))))
            .map((held: any) => this.link(held, link));
        }
      }
    }
    return null;
  }

  /** Whether what a spec gives of an object holds of `target`: its properties' values, the entries it inserts held, and
   * those it removes absent, none where it clears the adjacency. Finding the object of a symbol (`partial`, the frame as
   * bound so far), an entry linking a symbol not yet bound is left out. */
  _holds(target: any, schema: any, clauses: any[], frame: Bound, partial: Bound | null): boolean {
    for (const clause of clauses) {
      const [kind, body] = branchOf(clause);
      const name = body.name.get();
      if (kind === "as_property") {
        if (!agree(this.value(target, schema, name), given(this.store, body, schema.properties))) return false;
        continue;
      }
      const relation = schema.adjacencies.get(name).relation;
      const held = this.entries(target, schema, name);
      const unmatched = [...held];
      for (const [verb, entries] of verbsOf(body)) {
        if (verb === "clear" && held.length > 0) return false;
        for (const entry of entries) {
          if (partial !== null && symbolRefs(entry).some((symbol) => !partial.has(symbol))) continue;
          if (verb === "insert" && this._match(relation, unmatched, entry, frame) === null) return false;
          if (verb === "remove" && this._removed(relation, held, [entry], frame).length > 0) return false;
        }
      }
    }
    return true;
  }

  /** Whether an entry held is one a spec gives: the objects it links, and its properties' values. */
  _matches(relation: any, held: any, entry: any, frame: Bound): boolean {
    for (const part of elementsHeld(entry.mutations)) {
      const [kind, body] = branchOf(part);
      const name = body.name.get();
      if (kind === "as_property") {
        if (!agree(this.value(held, relation.entry, name), given(this.store, body, relation.entry.properties))) return false;
        continue;
      }
      const wanted = verbOf(body).set;
      const linked = this.link(held, name);
      const defined = heldObject(wanted.def);
      if (Proxies._is_parameter(linked) || parameterOf(wanted.reference) !== null) { // by the parameter's name (CAP-312)
        if (defined !== null || !Proxies._is_parameter(linked) || JSON.stringify(Proxies._link_key(linked))
          !== JSON.stringify(Proxies._link_key(this._resolve(wanted, frame)))) return false;
        continue;
      }
      if (defined !== null) {
        const schema = this.store.registered(defined.schema.get());
        if (this.schema_of(linked) !== schema || !this._holds(linked, schema, elementsHeld(defined.mutations), frame, null)) {
          return false;
        }
      } else if (linked !== this._resolve(wanted, frame)) {
        return false;
      }
    }
    return true;
  }

  /** The object a spec's link set refers to, read through its visitor: the one a symbol binds, or the one at a path; or
   * the parameter reference standing in its place (CAP-312), a value of its own. */
  _resolve(wanted: any, frame: Bound): any {
    const parameter = parameterOf(wanted.reference);
    if (parameter !== null) {
      return Proxies._durable(Proxies._standalone(parameter.as_schema(), Proxies._durable(parameter), this.store).create());
    }
    const reference = heldObject(wanted.reference);
    const symbol = reference.symbol.get();
    if (symbol !== null) return Proxies._durable(frame.get(symbol));
    const found = Proxies._durable(this.designated(plainOf(this.store, reference.path)));
    if (found === null || found === undefined) throw new LookupError("no object of the store has the path a spec refers to");
    return found;
  }

  /** Writes a pattern's spec over a frame where it does not hold (object identity 76 in [CAP-137: patterns of symbols, variables and specs](mbse:mbse-basis/docs/capabilities/CAP-137.md#decided)). */
  _writeSpec(pattern: any, frame: Bound): void {
    for (const [name, clauses] of clausesOf(this.store, pattern)) {
      this._write(frame.get(name), this._schema(pattern, name, frame), clauses, frame);
    }
  }

  /** Writes what a spec gives of an object where it does not hold: a property's value, a pattern's spec among them, and
   * an entry, its links resolved and the objects it defines made. */
  _write(target: any, schema: any, clauses: any[], frame: Bound): void {
    for (const clause of clauses) {
      const [kind, body] = branchOf(clause);
      const name = body.name.get();
      if (kind === "as_property") {
        if (agree(this.value(target, schema, name), given(this.store, body, schema.properties))) continue;
        this._written();
        this.assign(target, schema, name, payloadOf(this.store, body, schema.properties));
        continue;
      }
      const adjacency = schema.adjacencies.get(name);
      for (const [verb, entries] of verbsOf(body)) {
        const held = this.entries(target, schema, name);
        if (verb !== "insert") {
          this._remove(target, schema, name, verb === "clear" ? null : entries, held, frame);
          continue;
        }
        for (const entry of entries) {
          if (this._match(adjacency.relation, held, entry, frame) === null) this._insert(target, schema, name, entry, frame);
        }
      }
    }
  }

  /** The positions of the entries `held` that agree with one of the entries a spec removes. */
  _removed(relation: any, held: any[], entries: any[], frame: Bound): number[] {
    return held.flatMap((candidate, index) =>
      (entries.some((entry) => this._matches(relation, candidate, entry, frame)) ? [index] : []));
  }

  /** Removes from an object's adjacency, `held` as read, each entry that agrees with one of `entries`, a spec's removal,
   * or every entry where it gives null (`clear`); a removal that removed nothing is given the layer too, which notes it
   * (CAP-293). */
  _remove(target: any, schema: any, name: string, entries: any[] | null, held: any[], frame: Bound): void {
    const relation = schema.adjacencies.get(name).relation;
    const removed = entries === null ? held.map((_, index) => index) : this._removed(relation, held, entries, frame);
    if (removed.length > 0) this._written();
    if (removed.length > 0 || entries !== null) this.remove(target, schema, name, removed);
  }

  /** The first of the entries `held` that agrees with an entry a spec gives, taken from them, so that the k-th equal
   * entry a spec gives is the k-th such entry held; null where none agrees. */
  _match(relation: any, held: any[], entry: any, frame: Bound): unknown {
    const index = held.findIndex((candidate) => this._matches(relation, candidate, entry, frame));
    return index < 0 ? null : held.splice(index, 1)[0];
  }

  /** Adds an entry a spec gives to an object's adjacency: its links resolved, the objects it defines made, its
   * properties as given, but one cleared, with which it is inserted without it. */
  _insert(target: any, schema: any, name: string, entry: any, frame: Bound): void {
    const properties = schema.adjacencies.get(name).relation.entry.properties;
    const links = new Map<string, any>();
    const values = new Map<string, unknown>();
    for (const part of elementsHeld(entry.mutations)) {
      const [kind, body] = branchOf(part);
      if (kind === "as_property") {
        const value = payloadOf(this.store, body, properties);
        if (value !== null) values.set(body.name.get(), value); // a property cleared: left out
        continue;
      }
      const wanted = verbOf(body).set;
      const defined = heldObject(wanted.def);
      if (defined !== null) {
        const madeOf = this.store.registered(defined.schema.get());
        this._written();
        const made = this.create(madeOf, new Map(), [schema, name]);
        this._write(made, madeOf, elementsHeld(defined.mutations), frame);
        links.set(body.name.get(), made);
      } else {
        links.set(body.name.get(), this._resolve(wanted, frame));
      }
    }
    this._written();
    this.insert(target, schema, name, links, values);
  }

  // --- Unique clauses, which a layer checks at its commit ---

  /** Throws `ValueError` where an entry `inserted` agrees with another entry of `relation` on the key of one of its
   * `unique` clauses, the clause's complement, every link and property outside it, and so differs on the clause
   * ([CAP-155: `unique` clauses on relation schemas govern relation cardinality](mbse:mbse-basis/docs/capabilities/CAP-155.md)): what a layer checks at its commit, once a transaction's writes are all
   * made (CAP-124), each entry it inserted, as its hooks give it, and still holds, against those its result holds, a
   * layer calling it once for each relation with a unique clause. The entries that could agree with one are
   * those held by the object it links through a link of the key, all of them (`linking`), and the others inserted. Where
   * the key holds no link that links an object present, those are the ones held by every object it links and the others
   * inserted. */
  check_uniques(relation: any, inserted: any[]): void {
    const names: string[] = [...relation.entry.links.keys(), ...relation.entry.properties.keys()];
    const part = (entry: any, name: string): unknown => {
      const target = this.link(entry, name);
      if (target !== null && target !== undefined) return ["link", Proxies._link_key(target)];
      return ["value", this.part(entry, name) ?? null];
    };
    // what an entry is held by: its value, its relation having a unique clause and so not open
    const identity = (entry: any): string => JSON.stringify(names.map((name) => part(entry, name)));
    const objects = (entry: any, among: string[]): unknown[] => among.map((name) => this.link(entry, name))
      .filter((target) => target !== null && !Proxies._is_parameter(target));
    for (const clause of relation.uniques as Set<string>[]) {
      const key = names.filter((name) => !clause.has(name));
      const of = (entry: any): string => JSON.stringify(key.map((name) => part(entry, name)));
      const held = new Map<string, Map<string, any>>(); // the entries that could agree, by their key's values
      const hold = (entry: any): void => {
        let agreeing = held.get(of(entry));
        if (agreeing === undefined) held.set(of(entry), (agreeing = new Map()));
        if (!agreeing.has(identity(entry))) agreeing.set(identity(entry), entry);
      };
      const scanned = new Set<unknown>();
      for (const entry of inserted) {
        hold(entry);
        const anchors = objects(entry, key);
        for (const target of anchors.length > 0 ? anchors.slice(0, 1) : objects(entry, [...relation.entry.links.keys()])) {
          if (scanned.has(target)) continue;
          scanned.add(target);
          for (const other of this.linking(target, relation)) hold(other);
        }
      }
      for (const entry of inserted) {
        const agreeing = held.get(of(entry))!;
        const other = [...agreeing].find(([k]) => k !== identity(entry))?.[1];
        if (other !== undefined) {
          const own = sortedStrings([...clause]);
          throw new ValueError(`an entry of ${repr(relation.name)} breaks unique(${own.join(", ")}): two entries agree on `
            + `its key, the links and properties outside it, ${this.shown(entry, key)}, and differ on it, `
            + `${this.shown(other, own)} and ${this.shown(entry, own)}; an entry is refused, not replaced: remove the `
            + "one held to write the other");
        }
      }
    }
  }
}

// --- A store in memory: the layer-coupled interpreter of `Builders.Store` ---

/** The uid of the transaction open, as `Provenance` records it and its journal gives it: an upsert that gives no key is
 * keyed by it, so that a counted object it makes is found again where the same transaction is replayed, and by no other
 * transaction (102 in [CAP-139: upserts find before they create](mbse:mbse-basis/docs/capabilities/CAP-139.md#decided)). */
export function _transaction_uid(store: any): string {
  return Provenance._uid(store, store._proposals);
}

/** A visitor of an object, to read: a schema object's builder, read-only, which sees what the transaction open has made
 * of it, or data's proxy. */
function reader(store: any, target: any): any {
  const kind = store._meta_builder_class(target);
  return kind === null ? target : new kind(target, false, store);
}

/** A builder of an object of `schema`, new or `target`: a schema object's by its meta-schema, data's by its schema. */
function writer(store: any, schema: any, target: unknown = null): any {
  const name = store.name_of(schema);
  return meta(store, schema) ? store._meta_builder(name, target) : store.builder(name, target);
}

/** The object an entry links, as read: a schema object's entry gives a link, read through its builder. */
function linked(value: unknown): any {
  return Builders._linked_data(value) ?? Proxies._durable(value); // compared by identity with what frames bind
}

/** A builder of an object a spec defines where an adjacency `name` of an object of `schema` links it: the one that
 * adjacency's member declares, where it builds `defined`'s kind (a pattern's `requires`, a constraint, whose result is
 * the store's `Schemas.OfBool`), as a builder's member does; else `defined`'s own. */
function defining(store: any, schema: any, name: string, defined: any): any {
  const owner = store._meta_builder_class_of(schema);
  const member = owner !== null ? owner._table.get(name) : undefined;
  const builder: any = member instanceof Builders._Members && member.build !== null ? member._builderClass() : null;
  if (builder !== null && store._meta[builder._meta] === defined) return new builder(null, true, store);
  return writer(store, defined);
}

/** A data object's entry, as the store holds it, whether given as it is or as a visitor of it; for a schema object's
 * entry, which a builder gives, the builder's state. */
function entryOf(entry: any): any {
  return entry instanceof Proxies._internals._Entry ? entry : Proxies._innerOf(entry);
}

/** The items of a stream, as it gives them, synchronously; its error thrown. */
function collected(stream: Observable<any>): any[] {
  const given: any[] = [];
  let failure: { error: unknown } | null = null;
  stream.subscribe({ next: (item) => given.push(item), error: (error) => { failure = { error }; } });
  if (failure !== null) throw (failure as { error: unknown }).error;
  return given;
}

/** The interpreter of a store in memory, `Builders.Store`, coupled with it: it reads the store's objects, its proxies'
 * durable objects, as the store's own visitors and builders do, within the transaction open, and writes them through its
 * builders, a schema object's through its meta-schema's. A store given a layer below, a cache layer, interprets
 * read-only over what it holds all of, halting a frame elsewhere, and sends each frame and the rest of the expression to
 * the layer below's transaction, writing (`_cached`); an install it runs the layer below's first, then its own
 * ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)). */
/** A value a spec gives, as a store in memory writes it through a builder: decoded from its plain form, as `Plain` writes a
 * property of `schema` holding it, so that a container is written over what the builder holds at each index, as a
 * property read from plain data is (CAP-327, a private detail of `InMemory`). */
function writtenAs(store: any, schema: any, value: unknown): unknown {
  return Plain._decode(schema, Plain._plain_of(store, schema, value), [], store);
}

export class InMemory extends Interpreter {
  // --- Its reads ---

  candidates(schema: any): any[] {
    const store = this.store;
    if (schema.singleton !== null) return [store._singleton_of(schema.singleton)];
    if (!meta(store, schema)) return [...store.extent(store.name_of(schema))].map((found) => Proxies._durable(found));
    return [...store._objects].filter((held) => !store.framework(held) && reader(store, held).as_schema() === schema);
  }

  named(schema: any, name: string | null): any[] {
    const store = this.store;
    if (schema === store.registered("Schemas.OfModule")) {
      const module = store._modules.get(name ?? "");
      return module === undefined ? [] : [module];
    }
    let held: any;
    try {
      held = store.registered(name);
    } catch { // registered throws only LookupError
      return [];
    }
    return reader(store, held).as_schema() === schema ? [held] : [];
  }

  designated(path: unknown): any {
    try {
      return Plain._by_path(this.store, path as Plain.PlainData, []) ?? null;
    } catch { // a schema object's path whose steps name no entries: nothing has it (only DecodeError is thrown)
      return null;
    }
  }

  schema_of(target: any): any {
    return reader(this.store, target).as_schema();
  }

  key(target: any): unknown {
    return Proxies._key_of(reader(this.store, target));
  }

  value(holder: any, schema: any, name: string): [boolean, unknown] {
    const visitor = reader(this.store, holder);
    return Plain._value(visitor[name], schema.properties.get(name).schema, Plain._names(this.store));
  }

  entries(target: any, schema: any, name: string): any[] {
    return [...reader(this.store, target)[name]];
  }

  link(entry: any, name: string): any {
    const state = entryOf(entry);
    return state instanceof Proxies._internals._Entry ? linked(state._links.get(name) ?? null) : linked(entry[name]);
  }

  linking(target: any, relation: any): any[] {
    return [...Proxies._table(target, relation, this.store).values()].map(entryOf);
  }

  part(entry: any, name: string): unknown {
    const value = entryOf(entry)!._properties.get(name);
    return value === undefined || value === null ? null : Proxies.scalarKey(value);
  }

  shown(entry: any, names: string[]): string {
    return Proxies._shown_parts(entryOf(entry), names);
  }

  given(target: any): any {
    const store = this.store;
    if (!Proxies._isObjectData(target)) return target; // a schema object, as itself
    const state = Proxies._stateOf(target);
    if (Proxies._counted(target)) {
      return new Refused(`a counted ${repr(state._schemaName)} has no reference: nothing names it (make it a `
        + "singleton's or an owner's)", target, store._life);
    }
    if (Proxies._deleted(target)) {
      return new Refused(`a ${repr(state._schemaName)} the transaction deleted has no reference: nothing designates `
        + "it");
    }
    return References.of(store, target);
  }

  // --- Its writes, through its builders ---

  assign(target: any, schema: any, name: string, value: unknown): void {
    const store = this.store;
    const builder = writer(store, schema, target);
    const prop = schema.properties.get(name);
    const decoded = value === null ? null : writtenAs(store, prop.schema, value);
    if (name === "spec" && schema === store.registered("Schemas.OfPattern")) { // in place of what it held (CAP-331)
      if (decoded === null) builder.spec.as_value((a: any) => a.clear());
      else builder.spec(Plain._spec_value(store, decoded));
    } else Plain._set(builder, name, decoded);
    builder.update();
  }

  insert(target: any, schema: any, name: string, links: Map<string, any>, values: Map<string, unknown>): void {
    const store = this.store;
    const adjacency = schema.adjacencies.get(name);
    const properties = adjacency.relation.entry.properties;
    const decoded = new Map([...values].map(([prop, value]) =>
      [prop, writtenAs(store, properties.get(prop).schema, value)] as const));
    const fill = (added: any): any => {
      for (const [link, held] of links) added[link](held);
      for (const [prop, value] of decoded) Plain._set(added, prop, value);
      return added;
    };
    const builder = writer(store, schema, target);
    const member = builder[name];
    // one entry at most: the one held is replaced, but where a removal from the relation removed nothing, so that the
    // entry inserted beside it is refused at the commit (CAP-293)
    if (single(adjacency.relation, adjacency.me) && !Proxies._missed(store, adjacency.relation)) {
      member((held: any) => held.remove((old: any) => old));
    }
    member((held: any) => held.insert(fill));
    builder.update();
  }

  remove(target: any, schema: any, name: string, positions: number[]): void {
    const store = this.store;
    if (positions.length === 0) { // a removal that removed nothing: what a writer whose view was stale sends (CAP-293)
      Proxies._note_missed(store, schema.adjacencies.get(name).relation);
      return;
    }
    const builder = writer(store, schema, target); // its builder removes the entries it holds at those positions
    const member = builder[name];
    const written = [...member];
    for (const index of positions) member.remove(written[index]);
    builder.update();
  }

  create(schema: any, values: Map<string, unknown>, within: [any, string] | null = null): any {
    const store = this.store;
    const builder = within === null ? writer(store, schema) : defining(store, within[0], within[1], schema);
    for (const [name, value] of values) Plain._set(builder, name, writtenAs(store, schema.properties.get(name).schema, value));
    return Proxies._durable(builder.create());
  }

  upserted(index: string, made: any = null): any {
    if (made !== null) {
      this.store._upserted.set(index, new WeakRef(made));
      return made;
    }
    return this.store._upserted.get(index)?.deref() ?? null;
  }

  // --- Its transaction ---

  uid(): string {
    return _transaction_uid(this.store);
  }

  /** The store's transaction (`Interpreter.transaction`): its proposals (`Proxies.OfStore._transacting`), committed as
   * `body` returns; where the transaction is refused (`Transaction.refusal`), or a write within it failed having written
   * and was caught (`Proposals.OfStore.refused`), it throws that error, what it wrote dropped. */
  transaction<T>(body: (txn: Transaction) => T): T {
    const store = this.store;
    return store._transacting(() => {
      const txn = new Transaction(this, store._life);
      const result = body(txn);
      const refused = store._proposals.refused;
      if (refused !== null) throw refused;
      if (txn.refusal !== null) throw txn.refusal.error;
      return result;
    });
  }

  override get cache(): boolean {
    return this.store._below !== null;
  }

  override knows(target: any): boolean {
    return this.store._knows(target);
  }

  // --- Its stream, and a cache layer's ---

  /** `txn.exec` (`Interpreter.exec`); `remainder` may be a callback building a transaction, built as an expression is,
   * outside the transaction (94). A scope's transaction takes the first expression its `exec` is given as its own: its
   * record's, and its uid (`Provenance`). */
  override exec(txn: Transaction, frame: unknown, remainder: unknown, allow_write: boolean): Observable<any> {
    const store = this.store;
    const given = _remainder(store, expressionOf(store, remainder));
    const proposals = store._proposals;
    if (proposals !== null && proposals.expression === null && proposals.uid === null) {
      proposals.expression = given.transaction; // a scope's: its record's, and its uid (Provenance)
    }
    return this._exec(txn, frame, given, allow_write);
  }

  /** A cache layer's, writing: an install, the layer below's first, executed there as it reaches this layer, then this
   * layer's, as one with no layer below; else its frames, interpreted here as far as it can know, each sent below
   * (`_cached`). */
  override _extended(remainder: _Remainder, frame: _Frame, write: boolean, scope: string, made: _Frame[]): _Frame[] {
    const store = this.store;
    if (!write || store._lower === null || store._installing > 0) return super._extended(remainder, frame, write, scope, made);
    if (!_writesSchemas(store, remainder.transaction)) return this._cached(remainder, frame, scope);
    store._lower.run(store._lower.term(remainder), frame);
    store._installing += 1;
    try {
      return super._extended(remainder, frame, write, scope, made);
    } finally {
      store._installing -= 1;
    }
  }

  /** The frames given back (`Interpreter._givenBack`), once the owners the store gives are settled, so that each object
   * has its path. */
  override _givenBack(frames: _Frame[], scope: string | null = null): _Frame[] {
    if (this.store._unowned.length > 0) this.store._settle_owners();
    return super._givenBack(frames, scope);
  }

  /** A cache layer's: the rest of the branch executed by the layer below's transaction, what comes back taken here, its
   * path the partial frame's and the rest of the branch's chain; else the loopback (`Interpreter._below`). */
  override _below(state: Run, partial: _Frame): _Frame[] {
    const store = this.store;
    if (store._lower === null || store._installing > 0) return super._below(state, partial);
    const scope = partial.scope = `${state.scope}/${state.sent.count}`;
    state.sent.count += 1;
    const rest = partial.remainder!;
    const trail = [...partial._trail, ...chain(termAt(rest.transaction, rest.at))];
    const joined: _Frame[] = [];
    const [given] = this._givenBack([partial], scope);
    for (const item of this._fromBelow(given!, rest, scope)) {
      if (item.errors.length > 0) {
        state.failed.push(item);
        continue;
      }
      if (item.terminal) { // dropped below, its path having changed something: passed through the join
        joined.push(item);
        continue;
      }
      const taken = this._taken(item, rest, true);
      taken._trail = trail;
      joined.push(taken);
    }
    return joined;
  }

  /** The frames a cache layer gives of one input frame, writing ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): it interprets it read-only
   * over what it holds, as far as it can know (`_bind`, `knows`); each frame that halts, with its remainder, and each it
   * completes, with nothing left to execute, goes to the layer below's transaction, which executes it, writing; and each
   * that comes back is given (`_fromBelow`). A frame annotated with an error here is given as it is. One it completed is
   * given with its own journal, the layer below having executed nothing of it. */
  _cached(remainder: _Remainder, given: _Frame, scope: string): _Frame[] {
    const made = this._one(remainder, given, false, scope);
    const frames: _Frame[] = [];
    for (const local of this._givenBack(made, scope)) {
      if (local.errors.length > 0) {
        frames.push(local);
        continue;
      }
      const complete = local.remainder === null;
      const rest = local.remainder ?? new _Remainder(remainder.transaction, []); // complete: down too, for the layer below
      local.remainder = null;
      for (const item of this._fromBelow(local, rest, scope)) {
        if (complete && item.errors.length === 0) item.journal = local.journal;
        frames.push(item);
      }
    }
    return frames;
  }

  /** What the layer below's transaction gives back of a frame a cache layer sends it with the rest of the expression to
   * execute, writing: each frame annotated with an error, as it is; each complete, its journal, the state its path
   * referenced or changed, applied to what the cache layer holds, and given as it is; each terminal, its journal
   * applied, and given as it is, for the outermost caller to leave out; each partial, executed again by the cache layer,
   * writing, its writes sent below as it makes them (`Builders.Store._forward`), a frame of it that a term drops
   * terminal, sent straight down, and given as it comes back. Applying a journal the cache layer holds already changes
   * nothing; what the layer below commits reaches the cache layer by its follow, as it commits. */
  _fromBelow(local: _Frame, rest: _Remainder, scope: string): _Frame[] {
    const store = this.store;
    const frames: _Frame[] = [];
    for (const item of store._lower.forward(local, rest) as _Frame[]) {
      if (item.errors.length > 0) {
        frames.push(item);
        continue;
      }
      this._applyJournal(item.journal);
      if (item.terminal || item.remainder === null) { // complete, or terminal: applied, and given as it is
        frames.push(item);
        continue;
      }
      const made = Proxies.OfStore.prototype._writing.call(store, // partial: executed again here, writing, as one write
        () => this._one(item.remainder!, item, true, scope)) as _Frame[];
      store._forward(store._proposals); // what it wrote, sent below
      for (const given of this._givenBack(made, scope)) {
        if (given.terminal) { // sent straight down, a routing mark, to the layer that commits, and given back
          frames.push(...store._lower.forward(given, new _Remainder(null, [])));
        } else {
          frames.push(given);
        }
      }
    }
    return frames;
  }

  /** Applies a journal a layer below gave back, a `Changes.Transaction` of the cache layer's, to what the cache layer
   * holds, as it applies what the layer below's follow gives it (`Builders.Store._apply`). */
  _applyJournal(journal: unknown): void {
    this.store._apply(journal, true);
  }
}

/** The layer below's transaction, which a cache layer's transaction holds for its whole duration
 * ([the stacked stores proposal](mbse:mbse-basis/proposals/STACKED-STORES.md#a-cache-layer-and-the-layer-below)): the cache layer's writes run within it, and its ownership is settled and its unique
 * clauses checked there (`within`, `Builders.Store._checking`); then it commits, before the cache layer's proposals do,
 * what it reports of it, as it commits (`closing`), taken into the cache layer's; and where the cache layer's throws, its
 * checks among it, it is dropped. What passes between them is `exec`, its frames,
 * remainders and journals each made a value of the store it goes to, through their plain forms: an object by its
 * reference, a schema object by its path, an expression by its wire form, whose positions are the same in both. */
export class _Lower {
  readonly below: any;
  closing = false;
  txn: any = null;
  /** By an expression of the cache layer's: its copy below. */
  readonly copies = new Map<unknown, unknown>();

  constructor(readonly store: any) {
    this.below = store._below;
  }

  /** Runs `body`, the cache layer's transaction's writes, its ownership settled and its unique clauses checked, within
   * the layer below's transaction, which commits as it ends, a refusal in it dropping that, and before the cache layer's
   * commits; throws where the layer below's is refused. */
  within<T>(body: () => T): T {
    try {
      return this.below.interpreter().transaction((txn: Transaction) => { // the layer below's own
        this.txn = txn;
        const result = body();
        this.closing = true; // what the layer below reports from here, it reports of this transaction
        return result;
      });
    } finally {
      this.closing = false;
    }
  }

  /** The layer below's copy of an expression of the cache layer's, under the cache layer's transaction's uid, so that the
   * layer below's transaction takes it as its own, and records it so (`Provenance`). */
  copy(transaction: unknown): unknown {
    let copied = this.copies.get(transaction);
    if (copied === undefined) {
      const plain = Plain.ToPlain(this.store).Transaction(transaction) as Map<string, unknown>; // as the transaction sees it
      plain.set("uid", _transaction_uid(this.store));
      copied = Changes._as_committed(this.below, () => Plain.FromPlain(this.below).Transaction(plain));
      this.copies.set(transaction, copied);
    }
    return copied;
  }

  /** The visitor of the term where `rest`, a remainder of the cache layer's, starts, in the layer below's copy of its
   * expression, whose positions are the same; null, nothing. */
  term(rest: _Remainder): unknown {
    return rest.at.length === 0 ? null : termAt(this.copy(rest.transaction), rest.at);
  }

  /** The frames the layer below's transaction's `exec` gives of `frame`, a frame of the cache layer's given back, and
   * `rest`, writing: the frame as the layer below's `References.OfFrame` value, and the term where the rest starts in
   * its copy of the expression, as any layer below takes them (`exec`), each frame it gives as the cache layer's, its
   * remainder in the cache layer's expression; its completion markers left out. */
  forward(frame: _Frame, rest: _Remainder): _Frame[] {
    const OfFrame = this.below.registered("References.OfFrame");
    return collected(this.txn.exec(this.down(frame), this.term(rest), true))
      .filter((item: any) => item.as_schema() === OfFrame).map((item) => this.up(item, rest.transaction));
  }

  /** Executes a cache layer's own write, what it changed, a `Changes.Transaction` of the cache layer's whose id is its
   * transaction's uid, in the layer below's transaction, as the mutation transaction that makes those changes there
   * (`Changes._expression`); throws the first error a frame of it is annotated with. */
  write(transaction: unknown): void {
    const plain = Plain.ToPlain(this.store)(this.store.registered("Changes.Transaction"), transaction);
    const copied = Plain.FromPlain(this.below)(this.below.registered("Changes.Transaction"), plain);
    this.run(Changes._expression(this.below, copied));
  }

  /** Executes a transaction of the layer below's in its transaction, writing, from `remainder`, a term of the layer
   * below's or its expression, over `frame`, one of the cache layer's, else one empty: an install, the layer below's
   * before the cache layer's, or a cache layer's own write; throws the first error a frame of it is annotated with, as
   * the layer below's interpreter annotated it. */
  run(remainder: unknown, frame: Map<string, any> | null = null): void {
    const OfFrame = this.below.registered("References.OfFrame");
    const given = this.down(frame instanceof _Frame ? frame : new _Frame(frame));
    _raised(collected(this.txn.exec(given, remainder, true)).filter((item: any) => item.as_schema() === OfFrame)
      .map((item) => this.up(item)));
  }

  /** A frame of the cache layer's as the layer below's `References.OfFrame` value: each object by its reference, a
   * schema object by its path. What it binds is what the cache layer's interpretation bound, or was given: an object it
   * holds, by its reference, or a schema object the layer below holds, every install having run there first. A terminal
   * one is a routing mark, its scope alone: what it binds, the layer below does not interpret. */
  down(frame: _Frame): unknown {
    if (frame.terminal) return References.of(this.below, new _Frame(null, [], null, frame.scope, null, true));
    const bound = [...Map.prototype.entries.call(frame) as IterableIterator<[string, any]>]
      .map(([name, value]) => [name, carried(this.store, this.below, value)] as [string, any]);
    return References.of(this.below, new _Frame(bound, frame.errors, null, frame.scope));
  }

  /** A `References.OfFrame` value the layer below gave back, as the cache layer's frame, read through its plain form
   * (`_frameOf`): its journal, its bindings read from it, its errors, and its remainder in `transaction`, the cache
   * layer's expression. A symbol bound to an object that has no reference, which the value leaves out of its journal, it
   * annotates as an error, as any frame's value does (`References.of`). */
  up(value: any, transaction: unknown = null): _Frame {
    return _frameOf(this.store, Plain.ToPlain(this.below)(this.below.registered("References.OfFrame"), value) as
      Map<string, any>, transaction);
  }
}

/** What a frame binds, of `source`'s, as `target`'s: an object's reference, by its path, a schema object's among them;
 * refused, `LookupError`, where it has none: a counted object. */
function carried(source: any, target: any, value: any): any {
  const reference = References.of(source, value);
  return Plain.FromPlain(target)(target.registered("References.OfObject"),
    Plain.ToPlain(source)(reference.as_schema(), reference) as Plain.PlainData);
}

Proxies._interpreters((store) => new InMemory(store)); // a store in memory's interpreter, made as it is first asked for

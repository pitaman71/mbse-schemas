/**
 * Schemas: schema elements and their builders.
 *
 * For each schema element `OfX`, `Schemas.OfX.Data` captures a schema and `Schemas.OfX.Builder` builds one. Builders
 * take an optional source instance, keep shallow copies of its data, are fluent, and are finalized by `create()`,
 * `clone()` or `update()`; none validate. Arguments describing a sub-structure are `Spec`s: a direct value, or a
 * callable that takes and returns the corresponding builder.
 *
 * `validate()` on each `Data` returns a list of problems and runs only when the caller asks. `equals()` stands in for
 * Python's `==`: by value for `OfNative.Data`, by identity for the other kinds.
 *
 * Every kind of schema may have a `name`, set by its builder's `.name("crm.Contact")`: identifiers separated by dots,
 * the part before the last dot its namespace. A named schema is referred to by its name wherever it is written (a
 * module, a predicate's symbols), and a store registers it under that name; an unnamed one is written inline.
 *
 * Every kind of schema may declare `parameters` (`OfParameter`), variables determined where the schema is referred to:
 * `OfApply` applies a parametric schema to arguments. Where a literal width stands, a term may stand instead:
 * an expression term, such as mbse-expressions', or its neutral `Form`, which may refer to parameters.
 */

import { fromBase64, toBase64 } from "./Bytes.js";
import { DecodeError, KeyError, ValueError } from "./Errors.js";
import type { PlainData } from "./Plain.js";
import { isClassLike, NATIVE_NAMES, repr, sortedStrings, tokenName, Tuple, typeName } from "./Repr.js";
import { PlainNumber } from "./Visitors.js";
import type { Native, NativeToken } from "./Visitors.js";

/** Problems with names that start with `$`, which the wire format keeps for its own markers (`$ref`, `$schema`,
 * `$id`). */
function reserved(names: readonly unknown[]): string[] {
  return names.filter((name): name is string => typeof name === "string" && name.startsWith("$"))
    .map((name) => `name ${repr(name)} is reserved: names starting with '$' belong to the wire format`);
}

export const NATIVE_TYPES: readonly NativeToken[] = [BigInt, Number, String, Boolean, Uint8Array];

const DOTTED = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/;

/** A schema's name, when it has one, is identifiers separated by dots. */
function nameProblems(name: unknown): string[] {
  if (name === null || name === undefined || (typeof name === "string" && DOTTED.test(name))) return [];
  return [`name ${repr(name)} is not identifiers separated by dots, e.g. 'crm.Contact'`];
}

/** An element's description, when it has one, is text. */
function descriptionProblems(description: unknown, where = ""): string[] {
  if (description === null || description === undefined || typeof description === "string") return [];
  return [`${where}a description is text, got ${typeName(description)}`];
}

/** Shallow-copies the builder's own containers; references to other schemas are kept, never copied. */
function copyContainer<T>(value: T): T {
  if (value instanceof Map) return new Map(value) as T;
  if (Array.isArray(value)) return [...value] as T;
  return value;
}

function noArguments(method: string, args: unknown[]): void {
  if (args.length > 0) throw new TypeError(`${method}() takes no arguments (${args.length} given)`);
}

/** Schema data classes: their own enumerable properties are their fields, like a Python dataclass's. */
type HasFields = object;

/** Shared builder mechanics. Subclasses add fluent accessors that edit `this.state`. */
abstract class Builder<D extends HasFields> {
  protected readonly source: D | undefined;
  protected state: Record<string, unknown>;

  constructor(instance?: D) {
    this.source = instance;
    this.state = {};
    if (instance !== undefined) {
      for (const [name, value] of Object.entries(instance)) this.state[name] = copyContainer(value);
    }
  }

  protected abstract make(fields: Record<string, unknown>): D;

  private final(): Record<string, unknown> {
    return Object.fromEntries(Object.entries(this.state).map(([name, value]) => [name, copyContainer(value)]));
  }

  /** Returns a new `Data`. Only valid without a source instance. */
  create(...args: unknown[]): D {
    noArguments("create", args);
    if (this.source !== undefined) {
      throw new ValueError("create() is only valid without a source instance; use clone() or update()");
    }
    return this.make(this.final());
  }

  /** Returns a new `Data`, leaving the source instance untouched. Only valid with a source instance. */
  clone(...args: unknown[]): D {
    noArguments("clone", args);
    if (this.source === undefined) throw new ValueError("clone() is only valid with a source instance");
    return this.make(this.final());
  }

  /** Writes the builder state back into the source instance and returns it. Only valid with a source instance. */
  update(...args: unknown[]): D {
    noArguments("update", args);
    if (this.source === undefined) throw new ValueError("update() is only valid with a source instance");
    Object.assign(this.source, this.final());
    return this.source;
  }

  /** What the element is for, in prose: documentation, which no validation or comparison of data reads. */
  description(text: string): this {
    this.state["description"] = text;
    return this;
  }
}

/** A builder of a kind of schema, which may be named. */
abstract class NamedBuilder<D extends HasFields> extends Builder<D> {
  /** The schema's name: identifiers separated by dots, e.g. `"crm.Contact"`. */
  name(name: string): this {
    this.state["name"] = name;
    return this;
  }

  /** Parameters the schema declares, in order, e.g. `.parameters((p) => p.name("n").of(...))`. */
  parameters(...specs: OfParameter.Spec[]): this {
    const parameters = (this.state["parameters"] ??= new Map()) as Map<string, ParameterData>;
    for (const spec of specs) {
      const parameter = resolveSpec(spec, isParameterData, () => new ParameterBuilder());
      parameters.set(parameter.name, parameter);
    }
    return this;
  }
}

/** A builder of a type, which may state what it specializes and what specializes it: entries of `Specializes`, held by
 * both types they link once the builder is finalized. */
abstract class TypeBuilder<D extends HasFields> extends NamedBuilder<D> {
  /** Every value of this type is of each `general`: `.specializes((e) => e.general(Shape))`. */
  specializes(...specs: ((builder: SpecializationBuilder) => SpecializationBuilder)[]): this {
    this.state["specializes"] = [...(this.state["specializes"] as SpecializationData[] | undefined ?? []),
      ...specs.map((spec) => resolveSpec(spec, isSpecializationData, () => new SpecializationBuilder()))];
    return this;
  }

  /** Every value of each `specific` is of this type: `.specialized_by((e) => e.specific(Circle))`. */
  specialized_by(...specs: ((builder: SpecializationBuilder) => SpecializationBuilder)[]): this {
    this.state["specialized_by"] = [...(this.state["specialized_by"] as SpecializationData[] | undefined ?? []),
      ...specs.map((spec) => resolveSpec(spec, isSpecializationData, () => new SpecializationBuilder()))];
    return this;
  }

  override create(...args: unknown[]): D {
    return _join(super.create(...args) as Type) as D;
  }

  override clone(...args: unknown[]): D {
    return _join(super.clone(...args) as Type) as D;
  }

  override update(...args: unknown[]): D {
    return _join(super.update(...args) as Type) as D;
  }
}

/** Filled by `Reflection`, which writes a schema in its module form, so that this module need not import `Modules`. */
export const _REFLECTION: { accept: ((schema: unknown, visitor: unknown) => void) | null } = { accept: null };

const IDENTITIES = new WeakMap<object, string>();
let identities = 0;

/** A schema as an object predicates match (see `Reflection`): a reference object, identified by a string unique to it
 * (`"schema 3"`), as mbse-schemas keys identities by their text, whose schema is its kind's meta-schema. */
class Reflected {
  identity(): string {
    let identity = IDENTITIES.get(this);
    if (identity === undefined) IDENTITIES.set(this, (identity = `schema ${++identities}`));
    return identity;
  }

  /** A named schema's symbol, in a snapshot, is its name; an unnamed one is given a symbol. */
  symbol(): string | null {
    return (this as unknown as { name: string | null }).name;
  }

  schema_name(): string {
    return KIND_NAMES.get(this.constructor) as string;
  }

  owner(): null {
    return null;
  }

  accept(visitor: unknown): void {
    (_REFLECTION.accept as (schema: unknown, visitor: unknown) => void)(this, visitor);
  }
}

/** Resolves a `Spec`: data is used as is; a callable is given a new builder and must return it. */
function resolveSpec<D>(spec: unknown, isData: (value: unknown) => value is D, builder: () => { create(): unknown }): D {
  if (isData(spec)) return spec;
  if (isClassLike(spec)) {
    const name = (spec as { name: string }).name;
    throw new TypeError(`a class is not a Spec here; for a native type use OfNative.Data(${name})`);
  }
  if (typeof spec === "function") {
    const built = (spec as (b: unknown) => unknown)(builder());
    if (built === null || built === undefined || typeof (built as { create?: unknown }).create !== "function") {
      throw new TypeError(`a Spec callable must return its builder, got ${repr(built)}`);
    }
    return (built as { create(): D }).create();
  }
  throw new TypeError(`expected a schema or a callable taking its builder, got ${repr(spec)}`);
}

// --- Terms: expressions where a literal may stand ---

/** A term's structure, in the neutral form mbse-expressions' terms give (`term.form()`): its `kind`, its native
 * `attributes` by name, its ordered `arguments`, each a form, and the `dialect` it is read in, given at its root. A form
 * is itself a term, which a module writes and reads back without knowing its dialect. */
class FormData {
  readonly kind: string;
  readonly attributes: ReadonlyMap<string, Native>;
  readonly arguments: readonly unknown[];
  readonly dialect: string | null;

  constructor(kind = "", attributes: ReadonlyMap<string, Native> | Record<string, Native> = new Map(),
    args: readonly unknown[] = [], dialect: string | null = null) {
    this.kind = kind;
    this.attributes = attributes instanceof Map ? attributes : new Map(Object.entries(attributes));
    this.arguments = args;
    this.dialect = dialect;
  }

  /** The form of a term: a form as it is, or the form of a term of a dialect (`term.form()`, whose arguments are
   * terms, and `term.dialect().name()`), its arguments' forms within it. */
  static of(term: unknown): FormData {
    if (term instanceof FormData) return term;
    if (!isTerm(term)) throw new TypeError(`not a term: ${repr(term)}`);
    const form = (term as ForeignTerm).form();
    return new FormData(form.kind, new Map(form.attributes), form.arguments.map((a) => FormData.ofArgument(a)),
      (term as ForeignTerm).dialect().name());
  }

  private static ofArgument(term: unknown): FormData {
    const form = FormData.of(term);
    return term instanceof FormData ? form : new FormData(form.kind, form.attributes, form.arguments, null);
  }

  equals(other: unknown): boolean {
    return other instanceof FormData && other.kind === this.kind && other.dialect === this.dialect
      && other.attributes.size === this.attributes.size
      && [...this.attributes].every(([name, value]) => other.attributes.has(name) && sameNative(value, other.attributes.get(name)))
      && other.arguments.length === this.arguments.length
      && this.arguments.every((argument, i) => sameValue(argument, other.arguments[i]));
  }

  validate(): string[] {
    const problems = typeof this.kind === "string" && this.kind !== "" ? [] : [`a term needs a kind, got ${repr(this.kind)}`];
    if (this.dialect !== null && typeof this.dialect !== "string") problems.push(`a term's dialect is a name, got ${repr(this.dialect)}`);
    for (const [name, value] of this.attributes) {
      if (!isNative(value)) problems.push(`attribute ${repr(name)} is not a native value: ${repr(value)}`);
    }
    this.arguments.forEach((argument, i) => {
      if (argument instanceof FormData) problems.push(...argument.validate().map((p) => `argument ${i}: ${p}`));
      else problems.push(`argument ${i} is not a term: ${repr(argument)}`);
    });
    return problems;
  }
}

/** A term of a dialect, as mbse-expressions' terms are: its form, whose arguments are terms, and its dialect. */
interface ForeignTerm {
  form(): { kind: string; attributes: ReadonlyMap<string, Native>; arguments: readonly unknown[] };
  dialect(): { name(): string };
}

/** Whether `value` is a term: a form, or anything with a `form()` and a `dialect()`, as mbse-expressions' terms. */
function isTerm(value: unknown): boolean {
  if (value instanceof FormData) return true;
  const term = value as { form?: unknown; dialect?: unknown } | null | undefined;
  return term !== null && term !== undefined && typeof term === "object" && typeof term.form === "function"
    && typeof term.dialect === "function";
}

function isNative(value: unknown): value is Native {
  return NATIVE_TYPES.some((token) => isNativeOf(token, value));
}

/** Native values equal as Python's `==` finds them: the same type and value, bytes by content. */
function sameNative(a: unknown, b: unknown): boolean {
  if (a instanceof Uint8Array && b instanceof Uint8Array) return a.length === b.length && a.every((byte, i) => byte === b[i]);
  return typeof a === typeof b && a === b;
}

/** A width, a bound or an argument equal to another: a form by structure, anything else as itself. */
function sameValue(a: unknown, b: unknown): boolean {
  return a instanceof FormData ? a.equals(b) : a === b;
}

/** Problems with a form standing for `what`; a term of a dialect is that dialect's to check. */
function termProblems(value: unknown, what: string): string[] {
  return value instanceof FormData ? value.validate().map((p) => `${what}: ${p}`) : [];
}

/** The neutral form of a term. `new Form.Data(kind, attributes, arguments, dialect)`; `Form.of(term)` gives a term's. */
export namespace Form {
  /** The meta-schema of a form: its `dialect`, `kind`, `attributes` and `arguments`. */
  export let Schema: ObjectData;
  /** A native value, by its basic type's name: `{"int": 3}`. */
  export let Value: UnionData;
  export const Data = FormData;
  export type Data = FormData;
  export function of(term: unknown): FormData {
    return FormData.of(term);
  }
  export function is_term(value: unknown): boolean {
    return isTerm(value);
  }
}

// --- OfParameter: a variable a schema declares ---

/** A parameter of the schema that declares it: a variable, named, of a type (null for any), determined where the
 * schema is referred to (`OfApply`) and referred to within it by name, as a variable is. */
/** A parameter of the schema that declares it: a variable, named, of a type (null for any), determined where the schema
 * is referred to (`OfApply`) and referred to within it by name, as a variable is. It is a reference object of
 * `OfParameter.Schema`, as KerML's Feature is, so that its type is a link where it has one. */
class ParameterData extends Reflected {
  name: string;
  type: AnyData | null;
  description: string | null;

  constructor(fields: { name?: string; type?: AnyData | null; description?: string | null } = {}) {
    super();
    this.name = fields.name ?? "";
    this.type = fields.type ?? null;
    this.description = fields.description ?? null;
  }

  /** A parameter's name is not a schema's: a snapshot gives it a symbol. */
  override symbol(): null {
    return null;
  }

  equals(other: unknown): boolean {
    return other instanceof ParameterData && other.name === this.name && other.description === this.description
      && (this.type instanceof NativeData ? this.type.equals(other.type) : other.type === this.type);
  }
}

class ParameterBuilder extends Builder<ParameterData> {
  protected make(fields: Record<string, unknown>): ParameterData {
    return new ParameterData(fields as ConstructorParameters<typeof ParameterData>[0]);
  }

  name(name: string): ParameterBuilder {
    this.state["name"] = name;
    return this;
  }

  /** The type, given as itself: a named schema, or an inline one built by its kind's builder. */
  of(type: Type): ParameterBuilder {
    this.state["type"] = asType(type);
    return this;
  }
}

function isParameterData(value: unknown): value is ParameterData {
  return value instanceof ParameterData;
}

export namespace OfParameter {
  export const Data = ParameterData;
  export type Data = ParameterData;
  export const Builder = ParameterBuilder;
  export type Builder = ParameterBuilder;
  export type Spec = ParameterData | ((builder: ParameterBuilder) => ParameterBuilder);
  export let Schema: ObjectData;
}

function parameterProblems(parameters: ReadonlyMap<string, ParameterData>): string[] {
  const problems = reserved([...parameters.keys()]);
  for (const [name, parameter] of parameters) {
    const typed = parameter.type === null ? [] : validateSchema(parameter.type);
    problems.push(...[...typed, ...descriptionProblems(parameter.description)].map((p) => `parameter ${repr(name)}: ${p}`));
  }
  return problems;
}

/** Parameters equal as Python's dict equality finds them: the same names, each parameter equal. */
function sameParameters(a: ReadonlyMap<string, ParameterData>, b: ReadonlyMap<string, ParameterData>): boolean {
  return a.size === b.size && [...a].every(([name, parameter]) => parameter.equals(b.get(name)));
}

/** Two natives' tokens are the same: a token by value, anything else by identity. */
function sameToken(a: unknown, b: unknown): boolean {
  return a instanceof TokenClass ? a.equals(b) : a === b;
}

/** Two lists of the same items, by identity, in order. */
function sameItems(a: readonly unknown[], b: readonly unknown[]): boolean {
  return a.length === b.length && a.every((item, i) => item === b[i]);
}

// --- OfNative ---

const NON_FINITE: ReadonlyMap<string, number> = new Map([
  ["NaN", NaN],
  ["Infinity", Infinity],
  ["-Infinity", -Infinity],
]);

/** Whether `value` is plain data: null, a boolean, a bigint, a number, a `PlainNumber`, a string, or an array or
 * string-keyed `Map` of plain data. */
export function isPlain(value: unknown): value is PlainData {
  if (Array.isArray(value)) return value.every(isPlain);
  if (value instanceof Map) return [...value].every(([key, item]) => typeof key === "string" && isPlain(item));
  return value === null || value instanceof PlainNumber || ["boolean", "bigint", "number", "string"].includes(typeof value);
}

const BASE64 = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/;

/** True when `value` has exactly the native type `token` (subclasses and boxed primitives are not the same type). */
export function isNativeOf(token: unknown, value: unknown): boolean {
  switch (token) {
    case BigInt:
      return typeof value === "bigint";
    case Number:
      return typeof value === "number";
    case String:
      return typeof value === "string";
    case Boolean:
      return typeof value === "boolean";
    case Uint8Array:
      return value instanceof Uint8Array && Object.getPrototypeOf(value) === Uint8Array.prototype;
  }
  return value !== null && value !== undefined && (value as { constructor?: unknown }).constructor === token;
}

export const BASIC = "basic";
export const TYPESCRIPT5 = "typescript5";
export const PYTHON3 = "python3";
const OWN_TYPES: ReadonlyMap<string, NativeToken> = new Map<string, NativeToken>(
  NATIVE_TYPES.map((host) => [(host as { name: string }).name, host]));
const BASIC_TYPES: ReadonlyMap<string, NativeToken> = new Map(NATIVE_TYPES.map((host) => [tokenName(host), host]));

/** A native type, named in a format: `basic`, the neutral vocabulary (`bool`, `int`, `float`, `str`, `bytes`), a
 * language's (`python3`, `typescript5`, `ccpp`, ...), or any other. */
class TokenClass {
  constructor(readonly format: string = BASIC, readonly name: string = "") {}

  equals(other: unknown): boolean {
    return other instanceof TokenClass && other.constructor === this.constructor && other.format === this.format
      && other.name === this.name;
  }

  toString(): string {
    return `the ${this.format} type ${repr(this.name)}`;
  }
}

/** The token of a name's values, held as plain data: a name gives them no type of its own. */
class PlainToken extends TokenClass {
  override toString(): string {
    return `the name ${repr(this.name)}`;
  }
}

/** The widths a native may have, in bits or in bytes (each a bigint or a term), its name, description and parameters. */
export interface Widths {
  bits?: unknown;
  bytes?: unknown;
  name?: string | null;
  description?: string | null;
  parameters?: Map<string, ParameterData>;
  specializes?: readonly SpecializationData[];
  specialized_by?: readonly SpecializationData[];
}

/** A native type: a token, and optionally a width in bits or in bytes, an int or a term. A host type given in place of
 * the token (`new OfNative.Data(BigInt)`) is shorthand for the `basic` token of the same name. */
class NativeData extends Reflected {
  token: unknown;
  bits: unknown;
  bytes: unknown;
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;
  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(token: unknown = null, widths: Widths = {}) {
    super();
    this.token = NATIVE_NAMES.has(token) ? new TokenClass(BASIC, NATIVE_NAMES.get(token) as string) : token;
    this.bits = widths.bits ?? null;
    this.bytes = widths.bytes ?? null;
    this.name = widths.name ?? null;
    this.description = widths.description ?? null;
    this.parameters = widths.parameters ?? new Map();
    this.specializes = widths.specializes ?? [];
    this.specialized_by = widths.specialized_by ?? [];
  }

  /** The host type the token maps to, or null when this implementation cannot read the token. */
  get type(): NativeToken | null {
    if (!(this.token instanceof TokenClass)) return null;
    const hosts = this.token.format === BASIC ? BASIC_TYPES : this.token.format === TYPESCRIPT5 ? OWN_TYPES : null;
    return hosts?.get(this.token.name) ?? null;
  }

  /** The host type the token maps to; throws TypeError when this implementation cannot read the token. */
  host(): NativeToken {
    const host = this.type;
    if (host === null) throw new TypeError(`${String(this.token)} has no type in this implementation`);
    return host;
  }

  equals(other: unknown): boolean {
    return other instanceof NativeData && sameValue(this.bits, other.bits) && sameValue(this.bytes, other.bytes)
      && other.name === this.name && other.description === this.description && sameParameters(this.parameters, other.parameters)
      && sameToken(this.token, other.token) && sameItems(this.specializes, other.specializes) && sameItems(this.specialized_by, other.specialized_by);
  }

  validate(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description), ...parameterProblems(this.parameters)];
    const token = this.token;
    if (!(token instanceof TokenClass)) problems.push(`unsupported native type ${repr(token)}`);
    else if (typeof token.format !== "string" || token.format === "" || typeof token.name !== "string" || token.name === "") {
      problems.push("a token needs a format and a name");
    } else if ((token.format === BASIC && this.type === null) || (token.format === PYTHON3 && !BASIC_TYPES.has(token.name))) {
      problems.push(`${token.format} has no type ${repr(token.name)}`); // python3: the basic types, by Python's names
    }
    for (const [unit, width] of [["bits", this.bits], ["bytes", this.bytes]] as const) {
      if (isTerm(width)) problems.push(...termProblems(width, `a width in ${unit}`));
      else if (width !== null && (typeof width !== "bigint" || width < 1n)) {
        problems.push(`a width in ${unit} must be a positive int or a term, got ${repr(width)}`);
      }
    }
    if (this.bits !== null && this.bytes !== null) problems.push("a width is in bits or in bytes, not both");
    return [...problems, ...typeProblems(this)];
  }

  /** Converts a native value to plain data that every text encoding can hold: `bytes` become base64 text, and
   * non-finite floats become the strings 'NaN', 'Infinity' and '-Infinity'. A value of a token this implementation
   * cannot read is plain data already, written as it is. */
  to_plain(value: unknown): PlainData {
    const host = this.type;
    if (host === null) {
      if (!isPlain(value)) {
        throw new TypeError(`${String(this.token)} has no type in this implementation, so its value is plain data, got ${typeName(value)}`);
      }
      return value;
    }
    if (!isNativeOf(host, value)) throw new TypeError(`expected ${tokenName(host)}, got ${typeName(value)}`);
    if (value instanceof Uint8Array) return toBase64(value);
    if (typeof value === "number" && !Number.isFinite(value)) {
      return Number.isNaN(value) ? "NaN" : value > 0 ? "Infinity" : "-Infinity";
    }
    return value as PlainData;
  }

  /** Converts plain data back to a native value. Distinct native types are never coerced into each other; a float is
   * read from a `PlainNumber` too. Plain data that does not hold such a value throws `Errors.DecodeError`. A token
   * this implementation cannot read holds its plain data as it is. */
  from_plain(plain: unknown): Native {
    const host = this.type;
    if (host === null) return plain as Native;
    if (host === Number && plain instanceof PlainNumber) return Number(plain);
    if (host === Uint8Array) {
      if (typeof plain !== "string") throw new DecodeError(`expected base64 text for bytes, got ${typeName(plain)}`);
      if (!BASE64.test(plain)) throw new DecodeError("invalid base64 text");
      return fromBase64(plain);
    }
    if (host === Number && typeof plain === "string") {
      const value = NON_FINITE.get(plain);
      if (value === undefined) {
        throw new DecodeError(`expected a float or one of ${repr(sortedStrings(NON_FINITE.keys()))}, got ${repr(plain)}`);
      }
      return value;
    }
    if (!isNativeOf(host, plain)) throw new DecodeError(`expected ${tokenName(host)}, got ${typeName(plain)}`);
    return plain as Native;
  }
}

class NativeBuilder extends TypeBuilder<NativeData> {
  protected make(fields: Record<string, unknown>): NativeData {
    return new NativeData(fields["token"] ?? null, { bits: fields["bits"], bytes: fields["bytes"],
      name: fields["name"] as string | null, description: fields["description"] as string | null,
      parameters: fields["parameters"] as Map<string, ParameterData> | undefined,
      specializes: fields["specializes"] as SpecializationData[] | undefined,
      specialized_by: fields["specialized_by"] as SpecializationData[] | undefined });
  }

  /** A host type: shorthand for the `basic` token of the same name. */
  type(native: unknown): NativeBuilder {
    this.state["token"] = new NativeData(native).token;
    return this;
  }

  /** A token in any format, e.g. `.token("ccpp", "int32_t")`. */
  token(format: string, name: string): NativeBuilder {
    this.state["token"] = new TokenClass(format, name);
    return this;
  }

  /** A width in bits: a bigint, or a term. */
  bits(width: unknown): NativeBuilder {
    this.state["bits"] = width;
    return this;
  }

  bytes(width: unknown): NativeBuilder {
    this.state["bytes"] = width;
    return this;
  }
}

function isNativeData(value: unknown): value is NativeData {
  return value instanceof NativeData;
}

export namespace OfNative {
  /** The meta-schema of native schemas: a token's `format` and `name`, and a width in `bits` or `bytes`. */
  export let Schema: ObjectData;
  /** A native value. Conversion to and from the wire format is the responsibility of this element. */
  export const Data = NativeData;
  export type Data = NativeData;
  export const Builder = NativeBuilder;
  export type Builder = NativeBuilder;
  export const Token = TokenClass;
  export type Token = TokenClass;
  export type Spec = NativeToken | NativeData | ((builder: NativeBuilder) => NativeBuilder);

  export function resolve(spec: (builder: NativeBuilder) => NativeBuilder): NativeData;
  export function resolve(spec: Spec | unknown): NativeData;
  export function resolve(spec: Spec | unknown): NativeData {
    if (isClassLike(spec) || NATIVE_NAMES.has(spec)) return new NativeData(spec);
    return resolveSpec(spec, isNativeData, () => new NativeBuilder());
  }
}

// --- OfProperty: a named property of an object or relation ---

class PropertyData {
  name: string;
  type: AnyData | null;
  description: string | null;

  constructor(fields: { name?: string; type?: AnyData | null; description?: string | null } = {}) {
    this.name = fields.name ?? "";
    this.type = fields.type ?? null;
    this.description = fields.description ?? null;
  }


  equals(other: unknown): boolean {
    return other === this;
  }
}

class PropertyBuilder extends Builder<PropertyData> {
  protected make(fields: Record<string, unknown>): PropertyData {
    return new PropertyData(fields as ConstructorParameters<typeof PropertyData>[0]);
  }

  name(name: string): PropertyBuilder {
    this.state["name"] = name;
    return this;
  }

  /** The type, given as itself: a named schema, or an inline one built by its kind's builder. */
  of(type: Type): PropertyBuilder {
    this.state["type"] = asType(type);
    return this;
  }
}

function isPropertyData(value: unknown): value is PropertyData {
  return value instanceof PropertyData;
}

export namespace OfProperty {
  export const Data = PropertyData;
  export type Data = PropertyData;
  export const Builder = PropertyBuilder;
  export type Builder = PropertyBuilder;
  export type Spec = (builder: PropertyBuilder) => PropertyBuilder;
}

function addProperties(state: Record<string, unknown>, specs: readonly unknown[]): void {
  const properties = (state["properties"] ??= new Map()) as Map<string, PropertyData>;
  for (const spec of specs) {
    const prop = resolveSpec(spec, isPropertyData, () => new PropertyBuilder());
    properties.set(prop.name, prop);
  }
}

// --- OfRelation ---

class RelationData extends Reflected {
  links: readonly string[];
  properties: Map<string, PropertyData>;
  uniques: readonly ReadonlySet<string>[];
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;

  constructor(fields: { links?: readonly string[]; properties?: Map<string, PropertyData>; uniques?: readonly ReadonlySet<string>[];
    name?: string | null; description?: string | null; parameters?: Map<string, ParameterData> } = {}) {
    super();
    this.links = fields.links ?? [];
    this.properties = fields.properties ?? new Map();
    this.uniques = fields.uniques ?? [];
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
  }


  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description),
      ...parameterProblems(this.parameters), ...reserved([...this.links, ...this.properties.keys()])];
    if (this.links.length === 0) problems.push("a relation needs at least one link");
    if (new Set(this.links).size !== this.links.length) {
      problems.push(`duplicate link names in ${repr(new Tuple(this.links))}`);
    }
    const clashes = this.links.filter((link) => this.properties.has(link));
    if (clashes.length > 0) problems.push(`names used as both link and property: ${repr(sortedStrings(new Set(clashes)))}`);
    for (const unique of this.uniques) {
      const unknown = [...unique].filter((name) => !this.links.includes(name) && !this.properties.has(name));
      if (unknown.length > 0) {
        problems.push(`unique(${sortedStrings(unique).join(", ")}) names unknown links or properties ${repr(sortedStrings(unknown))}`);
      }
    }
    for (const [name, prop] of this.properties) {
      const held = this.links.length > 1 ? entryValueProblems(prop.type) : []; // one owner: written once
      problems.push(...[...validateSchema(prop.type), ...embeddedProblems(prop.type), ...held,
        ...descriptionProblems(prop.description)].map((p) => `property ${repr(name)}: ${p}`));
    }
    return problems;
  }

  /** Whether the relation is open: it has no `unique` clause, so from each end its entries are a list, in the order
   * added, equal entries kept; with one, they are a set. */
  get open(): boolean {
    return this.uniques.length === 0;
  }

  /** The keys of the entries seen from the link `me`, one per `unique(S)` clause in declaration order whose complement
   * holds `me` and something else: that complement less `me`, in declaration order. `unique(S)` makes the links and
   * properties outside `S` determine `S`, so from `me`'s end each key picks out one entry. */
  keys(me: string): string[][] {
    const names = [...this.links, ...this.properties.keys()];
    return this.uniques.map((unique) => names.filter((name) => !unique.has(name)))
      .filter((rest) => rest.includes(me) && rest.length > 1).map((rest) => rest.filter((name) => name !== me));
  }

  /** The first of `keys(me)`, which an adjacency from `me` is indexed by (`at`); null when there is none. */
  key(me: string): string[] | null {
    return this.keys(me)[0] ?? null;
  }
}

/** An entry property's value object has no adjacencies, where the entry links two objects or more: it is written
 * under each, so its value objects would be too, and nothing could link them once. `seen` holds the schemas on the way,
 * so that a schema that holds itself is checked once. */
function entryValueProblems(schema: unknown, seen: ReadonlySet<unknown> = new Set()): string[] {
  if (seen.has(schema)) return [];
  if (schema instanceof ObjectData && schema.adjacencies.size > 0) return ["a value object held by an entry cannot have adjacencies"];
  const inner = new Set([...seen, schema]);
  return sortedStrings(new Set(membersOf(schema).flatMap((member) => entryValueProblems(member, inner))));
}

class RelationBuilder extends NamedBuilder<RelationData> {
  protected make(fields: Record<string, unknown>): RelationData {
    return new RelationData(fields as ConstructorParameters<typeof RelationData>[0]);
  }

  links(...names: string[]): RelationBuilder {
    this.state["links"] = names;
    return this;
  }

  properties(...specs: OfProperty.Spec[]): RelationBuilder {
    addProperties(this.state, specs);
    return this;
  }

  /** Adds a `unique(S)` clause: the links and properties outside `S` determine `S`. */
  unique(...names: string[]): RelationBuilder {
    this.state["uniques"] = [...((this.state["uniques"] as ReadonlySet<string>[] | undefined) ?? []), new Set(names)];
    return this;
  }
}

function isRelationData(value: unknown): value is RelationData {
  return value instanceof RelationData;
}

export namespace OfRelation {
  /** The meta-schema of relation schemas. */
  export let Schema: ObjectData;
  /** A relationship between objects, with a named link per linked object. Relations have no caller-facing instance
   * builder; entries are added through the adjacencies of the objects they link. */
  export const Data = RelationData;
  export type Data = RelationData;
  export const Builder = RelationBuilder;
  export type Builder = RelationBuilder;
  export type Spec = RelationData | ((builder: RelationBuilder) => RelationBuilder);

  export function resolve(spec: Spec | unknown): RelationData {
    return resolveSpec(spec, isRelationData, () => new RelationBuilder());
  }
}

// --- OfAdjacency ---

class AdjacencyData {
  name: string;
  relation: RelationData | null;
  me: string;
  description: string | null;

  constructor(fields: { name?: string; relation?: RelationData | null; me?: string; description?: string | null } = {}) {
    this.name = fields.name ?? "";
    this.relation = fields.relation ?? null;
    this.me = fields.me ?? "";
    this.description = fields.description ?? null;
  }


  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    const problems = descriptionProblems(this.description, `adjacency ${repr(this.name)}: `);
    if (problems.length > 0) return problems;
    if (this.relation === null) return [`adjacency ${repr(this.name)} has no relation`];
    if (!this.relation.links.includes(this.me)) {
      return [`adjacency ${repr(this.name)}: ${repr(this.me)} is not a link of its relation ${repr(new Tuple(this.relation.links))}`];
    }
    return [];
  }
}

class AdjacencyBuilder extends Builder<AdjacencyData> {
  protected make(fields: Record<string, unknown>): AdjacencyData {
    return new AdjacencyData(fields as ConstructorParameters<typeof AdjacencyData>[0]);
  }

  /** Name of the accessor on the object, e.g. 'addresses'. */
  name(name: string): AdjacencyBuilder {
    this.state["name"] = name;
    return this;
  }

  of(spec: OfRelation.Spec): AdjacencyBuilder {
    this.state["relation"] = OfRelation.resolve(spec);
    return this;
  }

  /** The link this object fills. */
  me(link: string): AdjacencyBuilder {
    this.state["me"] = link;
    return this;
  }
}

function isAdjacencyData(value: unknown): value is AdjacencyData {
  return value instanceof AdjacencyData;
}

export namespace OfAdjacency {
  /** Declares that an `OfObject` is adjacent to an `OfRelation` via a particular link. */
  export const Data = AdjacencyData;
  export type Data = AdjacencyData;
  export const Builder = AdjacencyBuilder;
  export type Builder = AdjacencyBuilder;
  export type Spec = (builder: AdjacencyBuilder) => AdjacencyBuilder;
}

// --- OfObject ---

/** The object schemas being validated, so that one that holds itself is validated once. */
const VALIDATING = new Set<unknown>();

class ObjectData extends Reflected {
  properties: Map<string, PropertyData>;
  adjacencies: Map<string, AdjacencyData>;
  singleton: string | null;
  /** A reference object schema; otherwise a value object schema. */
  ref: boolean;
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;
  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(fields: { properties?: Map<string, PropertyData>; adjacencies?: Map<string, AdjacencyData>; singleton?: string | null;
    ref?: boolean; name?: string | null; description?: string | null; parameters?: Map<string, ParameterData>;
    specializes?: readonly SpecializationData[]; specialized_by?: readonly SpecializationData[] } = {}) {
    super();
    this.properties = fields.properties ?? new Map();
    this.adjacencies = fields.adjacencies ?? new Map();
    this.singleton = fields.singleton ?? null;
    this.ref = fields.ref ?? false;
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
    this.specializes = fields.specializes ?? [];
    this.specialized_by = fields.specialized_by ?? [];
  }


  equals(other: unknown): boolean {
    return other === this;
  }

  /** The schema's problems. A value object schema may hold itself, through a list: its problems are reported once,
   * where it is first reached. */
  validate(): string[] {
    if (VALIDATING.has(this)) return [];
    VALIDATING.add(this);
    try {
      return this.problems();
    } finally {
      VALIDATING.delete(this);
    }
  }

  private problems(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description),
      ...parameterProblems(this.parameters), ...reserved([...this.properties.keys(), ...this.adjacencies.keys()])];
    if (this.singleton !== null && !this.ref) problems.push("a singleton's schema must be a reference object schema");
    const clashes = [...this.properties.keys()].filter((name) => this.adjacencies.has(name));
    if (clashes.length > 0) {
      problems.push(`names used as both property and adjacency: ${repr(sortedStrings(clashes))}`);
    }
    for (const [name, prop] of this.properties) {
      problems.push(...[...validateSchema(prop.type), ...embeddedProblems(prop.type), ...descriptionProblems(prop.description)]
        .map((p) => `property ${repr(name)}: ${p}`));
    }
    for (const adjacency of this.adjacencies.values()) problems.push(...adjacency.validate());
    return [...problems, ...typeProblems(this)];
  }
}

class ObjectBuilder extends TypeBuilder<ObjectData> {
  protected make(fields: Record<string, unknown>): ObjectData {
    return new ObjectData(fields as ConstructorParameters<typeof ObjectData>[0]);
  }

  properties(...specs: OfProperty.Spec[]): ObjectBuilder {
    addProperties(this.state, specs);
    return this;
  }

  relations(...specs: OfAdjacency.Spec[]): ObjectBuilder {
    const adjacencies = (this.state["adjacencies"] ??= new Map()) as Map<string, AdjacencyData>;
    for (const spec of specs) {
      const adjacency = resolveSpec(spec, isAdjacencyData, () => new AdjacencyBuilder());
      adjacencies.set(adjacency.name, adjacency);
    }
    return this;
  }

  /** Declares a singleton global name: the one instance exists implicitly and is referenced by this name. A
   * singleton is a reference object. */
  singleton(name: string): ObjectBuilder {
    this.state["singleton"] = name;
    this.state["ref"] = true;
    return this;
  }

  /** Marks a reference object schema: its objects stand on their own, reached through relations, and no property holds
   * one. Without it, the schema describes value objects, which properties hold. */
  ref(): ObjectBuilder {
    this.state["ref"] = true;
    return this;
  }
}

function isObjectData(value: unknown): value is ObjectData {
  return value instanceof ObjectData;
}

export namespace OfObject {
  /** The meta-schema of object schemas. */
  export let Schema: ObjectData;
  export const Data = ObjectData;
  export type Data = ObjectData;
  export const Builder = ObjectBuilder;
  export type Builder = ObjectBuilder;
  export type Spec = ObjectData | ((builder: ObjectBuilder) => ObjectBuilder);

  export function resolve(spec: Spec | unknown): ObjectData {
    return resolveSpec(spec, isObjectData, () => new ObjectBuilder());
  }
}

// --- OfName, and Specializes: a name for a type, and what is stated about it ---

/** An entry of the relation `Specializes`: every value of `specific` is of `general`. KerML's Specialization, it is a
 * statement about `specific`; one entry is held by both types, as `specializes` and `specialized_by`. */
class SpecializationData {
  specific: AnyData | null;
  general: AnyData | null;
  description: string | null;

  constructor(fields: { specific?: AnyData | null; general?: AnyData | null; description?: string | null } = {}) {
    this.specific = fields.specific ?? null;
    this.general = fields.general ?? null;
    this.description = fields.description ?? null;
  }

  equals(other: unknown): boolean {
    return other === this;
  }
}

class SpecializationBuilder extends Builder<SpecializationData> {
  protected make(fields: Record<string, unknown>): SpecializationData {
    return new SpecializationData(fields as ConstructorParameters<typeof SpecializationData>[0]);
  }

  /** The type specialized by the other, given as itself. */
  specific(type: Type): SpecializationBuilder {
    this.state["specific"] = asType(type);
    return this;
  }

  /** The type that specializes, given as itself. */
  general(type: Type): SpecializationBuilder {
    this.state["general"] = asType(type);
    return this;
  }
}

function isSpecializationData(value: unknown): value is SpecializationData {
  return value instanceof SpecializationData;
}

type Ends = "specializes" | "specialized_by";

/** Makes a finalized type's `Specializes` entries its own and held at their far end too. An entry its builder added
 * links it; one copied from the schema it was cloned from is restated for it where it is the specific type, which the
 * statement is about, and dropped where it is the general one, a statement about another type. */
export function _join(schema: Type): Type {
  const directions: [Ends, "specific" | "general", "specific" | "general", Ends, boolean][] = [
    ["specializes", "specific", "general", "specialized_by", true], ["specialized_by", "general", "specific", "specializes", false]];
  for (const [own, near, far, theirs, restate] of directions) {
    const entries: SpecializationData[] = [];
    for (let entry of schema[own]) {
      if (entry[near] !== schema) {
        if (entry[near] !== null && !restate) continue;
        entry = new SpecializationData({ [near]: schema, [far]: entry[far], description: entry.description });
      }
      const other = entry[far];
      if (isAnyData(other) && !other[theirs].includes(entry)) other[theirs] = [...other[theirs], entry];
      entries.push(entry);
    }
    schema[own] = entries;
  }
  return schema;
}

/** An entry given as its links, each a type given as itself. */
function entryOf(links: Readonly<Record<string, unknown>>): SpecializationData {
  const unknown = Object.keys(links).filter((name) => name !== "specific" && name !== "general").sort();
  if (unknown.length > 0) {
    throw new KeyError(`Specializes has no link ${repr(unknown[0])}; its links are ['specific', 'general']`);
  }
  if (!("specific" in links) || !("general" in links)) {
    throw new KeyError("an entry of Specializes links both 'specific' and 'general'");
  }
  return new SpecializationData({ specific: asType(links["specific"]), general: asType(links["general"]) });
}

/** Adds and removes entries of `Specializes`, each given as its links, `{ specific: Circle, general: Shape }`, updating
 * both types. */
class SpecializesMutator {
  insert(...entries: Readonly<Record<string, unknown>>[]): SpecializesMutator {
    for (const links of entries) {
      const entry = entryOf(links);
      const specific = entry.specific as Type;
      if (!specific.specializes.some((e) => e.general === entry.general)) {
        specific.specializes = [...specific.specializes, entry];
        _join(specific);
      }
    }
    return this;
  }

  remove(...entries: Readonly<Record<string, unknown>>[]): SpecializesMutator {
    for (const links of entries) {
      const entry = entryOf(links);
      const [specific, general] = [entry.specific as Type, entry.general as Type];
      specific.specializes = specific.specializes.filter((e) => e.general !== general);
      general.specialized_by = general.specialized_by.filter((e) => e.specific !== specific);
    }
    return this;
  }
}

/** The relation `Specializes(specific, general)`: every value of `specific` is of `general`. Its entries are added
 * through either type's builder, `.specializes((e) => e.general(Shape))` or `.specialized_by((e) => e.specific(Circle))`,
 * or through the relation, `new Specializes.Mutator()`, with the same effect. */
export namespace Specializes {
  export const Data = SpecializationData;
  export type Data = SpecializationData;
  export const Builder = SpecializationBuilder;
  export type Builder = SpecializationBuilder;
  export const Mutator = SpecializesMutator;
  export type Mutator = SpecializesMutator;
}

/** A name for a type, and nothing else: its values have no structure of their own. What is stated about it
 * (`Specializes`) gives it one; until then a value of it is held as its plain data. */
class NameData extends Reflected {
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;
  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(fields: { name?: string | null; description?: string | null; parameters?: Map<string, ParameterData>;
    specializes?: readonly SpecializationData[]; specialized_by?: readonly SpecializationData[] } = {}) {
    super();
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
    this.specializes = fields.specializes ?? [];
    this.specialized_by = fields.specialized_by ?? [];
  }

  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description), ...parameterProblems(this.parameters)];
    if (this.name === null) problems.push("an OfName is a name, so it needs one");
    return [...problems, ...typeProblems(this)];
  }
}

class NameBuilder extends TypeBuilder<NameData> {
  protected make(fields: Record<string, unknown>): NameData {
    return new NameData(fields as ConstructorParameters<typeof NameData>[0]);
  }
}

function isNameData(value: unknown): value is NameData {
  return value instanceof NameData;
}

/** A name for a type, and nothing else: `new OfName.Builder().name("Shape").create()`. */
export namespace OfName {
  export const Data = NameData;
  export type Data = NameData;
  export const Builder = NameBuilder;
  export type Builder = NameBuilder;
  export type Spec = NameData | ((builder: NameBuilder) => NameBuilder);
  export const Plain = PlainToken;
  export type Plain = PlainToken;
  export let Schema: ObjectData;

  export function resolve(spec: Spec): NameData {
    return resolveSpec(spec, isNameData, () => new NameBuilder());
  }
}

/** The types `schema` specializes, directly or through others, nearest first, each once; not `schema` itself. */
export function supertypes(schema: Type): Type[] {
  return closure(schema, "specializes", "general");
}

/** The types that specialize `schema`, directly or through others, nearest first, each once; not `schema` itself. */
export function subtypes(schema: Type): Type[] {
  return closure(schema, "specialized_by", "specific");
}

function closure(schema: Type, own: Ends, far: "specific" | "general"): Type[] {
  const seen = new Set<unknown>([schema]);
  const found: Type[] = [];
  const pending: Type[] = [schema];
  while (pending.length > 0) {
    for (const entry of (pending.shift() as Type)[own]) {
      const other = entry[far];
      if (isAnyData(other) && !seen.has(other)) {
        seen.add(other);
        found.push(other);
        pending.push(other);
      }
    }
  }
  return found;
}

/** The properties stated for values of `schema`: its own, then each supertype's, nearest first. A property stated more
 * than once has each statement, and a value's property is of every type stated for it. */
export function properties(schema: Type): Map<string, PropertyData[]> {
  const stated = new Map<string, PropertyData[]>();
  for (const type of [schema, ...supertypes(schema)]) {
    if (type instanceof ObjectData) {
      for (const [name, prop] of type.properties) stated.set(name, [...stated.get(name) ?? [], prop]);
    }
  }
  return stated;
}

/** A type, as a finding names it. */
function label(schema: unknown): string {
  const name = (schema as { name?: string | null }).name;
  if (name !== null && name !== undefined) return repr(name);
  return schema instanceof NativeData ? String(schema.token) : "an unnamed type";
}

/** Whether no value is of both types, as far as their kinds tell: two natives of different tokens, or a native and an
 * object. A name, an application or a union may hold anything, as far as this knows. */
function disjoint(a: unknown, b: unknown): boolean {
  const [x, y] = [followed(a), followed(b)];
  if (x instanceof NativeData && y instanceof NativeData) {
    return !sameToken(x.token, y.token);
  }
  return (x instanceof NativeData && y instanceof ObjectData) || (x instanceof ObjectData && y instanceof NativeData);
}

/** A type's `Specializes` entries link types, and its properties, stated more than once, can be present: a property
 * whose stated types share no value never is, which is a finding, not a refusal. */
function typeProblems(schema: Type): string[] {
  const problems = [
    ...schema.specializes.filter((e) => !isAnyData(e.general)).map((e) => `specializes: not a type: ${repr(e.general)}`),
    ...schema.specialized_by.filter((e) => !isAnyData(e.specific)).map((e) => `specialized by: not a type: ${repr(e.specific)}`)];
  for (const entry of [...schema.specializes, ...schema.specialized_by]) {
    problems.push(...descriptionProblems(entry.description, "a specialization: "));
  }
  for (const [name, stated] of properties(schema)) {
    const types = stated.map((prop) => prop.type);
    const pairs = types.flatMap((a, i) => types.slice(i + 1).filter((b) => disjoint(a, b)).map((b) => [a, b] as const));
    if (pairs.length > 0) {
      const [a, b] = pairs[0] as readonly [unknown, unknown];
      problems.push(`property ${repr(name)} can never be present: no value is both ${label(a)} and ${label(b)}`);
    }
  }
  return problems;
}

// --- OfUnion / OfIntersection ---

/** A named member of a union (a branch) or of an intersection (a part). */
class MemberData {
  name: string;
  type: AnyData | null;
  description: string | null;

  constructor(fields: { name?: string; type?: AnyData | null; description?: string | null } = {}) {
    this.name = fields.name ?? "";
    this.type = fields.type ?? null;
    this.description = fields.description ?? null;
  }


  equals(other: unknown): boolean {
    return other === this;
  }
}

class MemberBuilder extends Builder<MemberData> {
  protected make(fields: Record<string, unknown>): MemberData {
    return new MemberData(fields as ConstructorParameters<typeof MemberData>[0]);
  }

  name(name: string): MemberBuilder {
    this.state["name"] = name;
    return this;
  }

  /** The type, given as itself: a named schema, or an inline one built by its kind's builder. */
  of(type: Type): MemberBuilder {
    this.state["type"] = asType(type);
    return this;
  }
}

function isMemberData(value: unknown): value is MemberData {
  return value instanceof MemberData;
}

/** Problems with a union's branches (`aKind` 'a union', `member` 'branch') or an intersection's parts. */
function memberProblems(aKind: string, member: string, plural: string, members: readonly MemberData[]): string[] {
  const kind = aKind.split(" ")[1];
  const problems = reserved(members.map((m) => m.name));
  if (members.length < 2) problems.push(`${aKind} needs at least two ${plural}`);
  if (new Set(members.map((m) => kindOf(followed(m.type)))).size > 1) problems.push(`${kind} ${plural} must all be the same kind`);
  const seen = new Set<string>();
  members.forEach((m, i) => {
    if (typeof m.name !== "string" || m.name === "") problems.push(`${member} ${i} has no name`);
    else if (seen.has(m.name)) problems.push(`${member} name ${repr(m.name)} is used more than once`);
    seen.add(m.name);
    problems.push(...descriptionProblems(m.description, `${member} ${repr(m.name)}: `));
  });
  return problems;
}

/** What tells a value of `schema` apart at run time: a native's host type, or any other schema itself. */
export function _runtime(schema: unknown): unknown {
  const found = followed(schema);
  if (found instanceof NativeData) {
    const token = found.token as { format?: unknown; name?: unknown };
    return found.type ?? `token ${String(token.format)}:${String(token.name)}`;
  }
  return found;
}

/** A flat union's branches are told apart by their values' types. */
function flatUnionProblems(branches: readonly MemberData[]): string[] {
  const problems: string[] = [];
  const seen = new Map<unknown, string>();
  for (const branch of branches) {
    const key = _runtime(branch.type);
    if (seen.has(key)) problems.push(`flat union: branches ${repr(seen.get(key))} and ${repr(branch.name)} are not told apart by type`);
    else seen.set(key, branch.name);
  }
  return problems;
}

/** A flat intersection's parts are object schemas whose properties have distinct names: its own properties. */
function flatIntersectionProblems(parts: readonly MemberData[]): string[] {
  const problems: string[] = [];
  const seen = new Map<string, string>();
  for (const part of parts) {
    const schema = followed(part.type);
    if (!(schema instanceof ObjectData)) {
      problems.push(`flat intersection: part ${repr(part.name)} is not an object schema`);
      continue;
    }
    for (const named of schema.properties.keys()) {
      if (seen.has(named)) problems.push(`flat intersection: parts ${repr(seen.get(named))} and ${repr(part.name)} both declare ${repr(named)}`);
      else seen.set(named, part.name);
    }
  }
  return problems;
}

function members(specs: readonly ((builder: MemberBuilder) => MemberBuilder)[]): MemberData[] {
  return specs.map((spec) => resolveSpec(spec, isMemberData, () => new MemberBuilder()));
}

function byName(members: readonly MemberData[]): Map<string, MemberData> {
  return new Map(members.map((m) => [m.name, m]));
}

class UnionData extends Reflected {
  branches: readonly MemberData[];
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;
  /** Whether a value reads as its branch's value, told apart by type, rather than as an object of one branch. */
  flat: boolean;

  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(fields: { branches?: readonly MemberData[]; name?: string | null; description?: string | null;
    parameters?: Map<string, ParameterData>; flat?: boolean; specializes?: readonly SpecializationData[];
    specialized_by?: readonly SpecializationData[] } = {}) {
    super();
    this.branches = fields.branches ?? [];
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
    this.flat = fields.flat ?? false;
    this.specializes = fields.specializes ?? [];
    this.specialized_by = fields.specialized_by ?? [];
  }

  /** The branches by name: a union value is an object holding exactly one of them. */
  get properties(): Map<string, MemberData> {
    return byName(this.branches);
  }

  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    return [...nameProblems(this.name), ...descriptionProblems(this.description), ...parameterProblems(this.parameters),
      ...memberProblems("a union", "branch", "branches", this.branches), ...(this.flat ? flatUnionProblems(this.branches) : []),
      ...typeProblems(this)];
  }
}

class UnionBuilder extends TypeBuilder<UnionData> {
  protected make(fields: Record<string, unknown>): UnionData {
    return new UnionData(fields as ConstructorParameters<typeof UnionData>[0]);
  }

  /** Named branches, e.g. `.branches((b) => b.name("phone").of(Phone), ...)`. */
  branches(...specs: ((builder: MemberBuilder) => MemberBuilder)[]): UnionBuilder {
    this.state["branches"] = [...((this.state["branches"] as MemberData[] | undefined) ?? []), ...members(specs)];
    return this;
  }

  /** A value reads as its branch's value, told apart by type (`Phone | Email`), not as an object of one branch. */
  flat(flat = true): UnionBuilder {
    this.state["flat"] = flat;
    return this;
  }
}

function isUnionData(value: unknown): value is UnionData {
  return value instanceof UnionData;
}

export namespace OfUnion {
  /** The meta-schema of union schemas. */
  export let Schema: ObjectData;
  export const Data = UnionData;
  export type Data = UnionData;
  export const Builder = UnionBuilder;
  export type Builder = UnionBuilder;
  export type Spec = UnionData | ((builder: UnionBuilder) => UnionBuilder);
  export const Branch = MemberData;
  export type Branch = MemberData;

  export function resolve(spec: Spec | unknown): UnionData {
    return resolveSpec(spec, isUnionData, () => new UnionBuilder());
  }
}

class IntersectionData extends Reflected {
  parts: readonly MemberData[];
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;
  /** Whether a value reads its parts' properties as its own, rather than as an object of its parts. */
  flat: boolean;

  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(fields: { parts?: readonly MemberData[]; name?: string | null; description?: string | null;
    parameters?: Map<string, ParameterData>; flat?: boolean; specializes?: readonly SpecializationData[];
    specialized_by?: readonly SpecializationData[] } = {}) {
    super();
    this.parts = fields.parts ?? [];
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
    this.flat = fields.flat ?? false;
    this.specializes = fields.specializes ?? [];
    this.specialized_by = fields.specialized_by ?? [];
  }

  /** The parts by name: an intersection value is an object holding every one of them. */
  get properties(): Map<string, MemberData> {
    return byName(this.parts);
  }

  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    return [...nameProblems(this.name), ...descriptionProblems(this.description), ...parameterProblems(this.parameters),
      ...memberProblems("an intersection", "part", "parts", this.parts), ...(this.flat ? flatIntersectionProblems(this.parts) : []),
      ...typeProblems(this)];
  }
}

class IntersectionBuilder extends TypeBuilder<IntersectionData> {
  protected make(fields: Record<string, unknown>): IntersectionData {
    return new IntersectionData(fields as ConstructorParameters<typeof IntersectionData>[0]);
  }

  /** Named parts, e.g. `.parts((p) => p.name("stamp").of(Stamp), ...)`. */
  parts(...specs: ((builder: MemberBuilder) => MemberBuilder)[]): IntersectionBuilder {
    this.state["parts"] = [...((this.state["parts"] as MemberData[] | undefined) ?? []), ...members(specs)];
    return this;
  }

  /** A value reads its parts' properties as its own (`x.name`), not as an object of its parts (`x.Named.name`). */
  flat(flat = true): IntersectionBuilder {
    this.state["flat"] = flat;
    return this;
  }
}

function isIntersectionData(value: unknown): value is IntersectionData {
  return value instanceof IntersectionData;
}

export namespace OfIntersection {
  /** The meta-schema of intersection schemas. */
  export let Schema: ObjectData;
  export const Data = IntersectionData;
  export type Data = IntersectionData;
  export const Builder = IntersectionBuilder;
  export type Builder = IntersectionBuilder;
  export type Spec = IntersectionData | ((builder: IntersectionBuilder) => IntersectionBuilder);
  export const Part = MemberData;
  export type Part = MemberData;

  export function resolve(spec: Spec | unknown): IntersectionData {
    return resolveSpec(spec, isIntersectionData, () => new IntersectionBuilder());
  }
}

// --- OfApply: a parametric schema applied to arguments ---

/** A parametric schema applied to arguments: a type whose values are the applied schema's (`of`), with arguments for
 * its parameters by name, each a native value or a term. Parameters given no argument stay unbound. */
class ApplyData extends Reflected {
  of: AnyData | null;
  arguments: Map<string, unknown>;
  name: string | null;
  description: string | null;
  parameters: Map<string, ParameterData>;

  specializes: readonly SpecializationData[];
  specialized_by: readonly SpecializationData[];

  constructor(fields: { of?: AnyData | null; arguments?: Map<string, unknown>; name?: string | null; description?: string | null;
    parameters?: Map<string, ParameterData>; specializes?: readonly SpecializationData[];
    specialized_by?: readonly SpecializationData[] } = {}) {
    super();
    this.of = fields.of ?? null;
    this.arguments = fields.arguments ?? new Map();
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.parameters = fields.parameters ?? new Map();
    this.specializes = fields.specializes ?? [];
    this.specialized_by = fields.specialized_by ?? [];
  }

  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description), ...parameterProblems(this.parameters)];
    if (!isAnyData(this.of)) return [...problems, `an application applies a schema, got ${repr(this.of)}`];
    if (followed(this) === null) return [...problems, "an application cannot apply itself"];
    for (const [name, value] of this.arguments) {
      const parameter = this.of.parameters.get(name);
      if (parameter === undefined) problems.push(`the applied schema has no parameter ${repr(name)}`);
      else problems.push(...argumentProblems(parameter, value).map((p) => `argument ${repr(name)}: ${p}`));
    }
    return [...problems, ...validateSchema(this.of).map((problem) => `of: ${problem}`), ...typeProblems(this)];
  }
}

/** An argument is a term, or a native value, of the parameter's type where that is a native type. */
function argumentProblems(parameter: ParameterData, value: unknown): string[] {
  if (isTerm(value)) return termProblems(value, "a term");
  if (!isNative(value)) return [`an argument is a native value or a term, got ${repr(value)}`];
  const host = parameter.type instanceof NativeData ? parameter.type.type : null;
  return host !== null && !isNativeOf(host, value) ? [`expected ${tokenName(host)}, got ${typeName(value)}`] : [];
}

/** The schema that gives a type its structure: an application's applied schema (followed through applications), else
 * the schema itself; null for an application that applies itself. Data of an application is data of its applied
 * schema. A name gives its values none: they are held as plain data, as a native's of a token this implementation
 * cannot read, so its structure is such a native, whose token is the name (`OfName.Plain`). */
export function structure<T>(schema: T): T | AnyData | null {
  const found = followed(schema);
  if (!(found instanceof NameData)) return found;
  let plain = PLAIN.get(found);
  if (plain === undefined) {
    plain = new NativeData(new PlainToken("name", found.name as string));
    PLAIN.set(found, plain);
  }
  return plain;
}

const PLAIN = new WeakMap<NameData, NativeData>();

/** `structure`, leaving a name as it is. */
function followed<T>(schema: T): T | AnyData | null {
  const seen = new Set<unknown>();
  let current: unknown = schema;
  while (current instanceof ApplyData) {
    if (seen.has(current)) return null;
    seen.add(current);
    current = current.of;
  }
  return current as T | AnyData | null;
}

/** An evaluator the caller gives: the value of a term with parameters' values by name (`evaluate(term, scope)`), or
 * null (or undefined) where it is unknown, e.g. a parameter it refers to has no value. This package evaluates nothing
 * itself. */
export type Evaluate = (term: unknown, scope: ReadonlyMap<string, unknown>) => unknown;

const UNKNOWN = Symbol("unknown");

/** The schema a type applies, followed through applications, and the values its parameters take: each application's
 * arguments, evaluated with the values the application around it gives its own parameters (an unknown one as
 * `UNKNOWN`). A parameter given no argument is left out. */
function applied(schema: unknown, evaluate: Evaluate | null): [unknown, Map<string, unknown>] {
  let values = new Map<string, unknown>();
  const seen = new Set<unknown>();
  let current = schema;
  while (current instanceof ApplyData && !seen.has(current)) {
    seen.add(current);
    const scope = new Map([...values].filter(([, value]) => value !== UNKNOWN));
    values = new Map([...current.arguments].map(([name, value]) => [name, evaluated(value, scope, evaluate)]));
    current = current.of;
  }
  return [current, values];
}

/** An argument's value: a native as it is, a term's as `evaluate` gives it, or `UNKNOWN`. */
function evaluated(value: unknown, scope: ReadonlyMap<string, unknown>, evaluate: Evaluate | null): unknown {
  if (!isTerm(value)) return value;
  return (evaluate === null ? null : evaluate(value, scope)) ?? UNKNOWN;
}

/** Whether two types are the same after substitution: they apply the same schema (natives by value, other schemas by
 * identity), and give its parameters the same values, a parameter unbound in both alike. `Square(4)` and
 * `Matrix(4, 4)` are, where `Square[n]` applies `Matrix(n, n)`. null when that depends on a value that is unknown: a
 * term with no evaluator, or one `evaluate` cannot evaluate. */
export function equivalent(a: unknown, b: unknown, evaluate: Evaluate | null = null): boolean | null {
  const [[base, values], [other, others]] = [applied(a, evaluate), applied(b, evaluate)];
  const same = base instanceof NativeData ? base.equals(other) : base === other;
  if (!same || values.size !== others.size || [...values.keys()].some((name) => !others.has(name))) return false;
  const pairs = [...values].map(([name, value]) => [value, others.get(name)]);
  if (pairs.some(([x, y]) => x !== UNKNOWN && y !== UNKNOWN && !sameNative(x, y))) return false;
  return pairs.some((pair) => pair.includes(UNKNOWN)) ? null : true;
}

class ApplyBuilder extends TypeBuilder<ApplyData> {
  protected make(fields: Record<string, unknown>): ApplyData {
    return new ApplyData(fields as ConstructorParameters<typeof ApplyData>[0]);
  }

  /** The parametric schema applied, given as itself. */
  of(type: Type): ApplyBuilder {
    this.state["of"] = asType(type);
    return this;
  }

  /** The argument for the parameter `name`: a native value or a term. */
  argument(name: string, value: unknown): ApplyBuilder {
    ((this.state["arguments"] ??= new Map()) as Map<string, unknown>).set(name, value);
    return this;
  }

  /** Arguments by the names of the applied schema's parameters: `.arguments({ rows: 2n, cols: 3n })`. */
  arguments(values: Record<string, unknown> | ReadonlyMap<string, unknown>): ApplyBuilder {
    for (const [name, value] of values instanceof Map ? values : Object.entries(values)) this.argument(name, value);
    return this;
  }
}

function isApplyData(value: unknown): value is ApplyData {
  return value instanceof ApplyData;
}

export namespace OfApply {
  /** The meta-schema of applications. */
  export let Schema: ObjectData;
  /** A parametric schema applied to arguments, where a type is expected. */
  export const Data = ApplyData;
  export type Data = ApplyData;
  export const Builder = ApplyBuilder;
  export type Builder = ApplyBuilder;
  export type Spec = ApplyData | ((builder: ApplyBuilder) => ApplyBuilder);

  export function resolve(spec: Spec | unknown): ApplyData {
    return resolveSpec(spec, isApplyData, () => new ApplyBuilder());
  }
}

// --- Types ---

type AnyData = NativeData | ObjectData | NameData | UnionData | IntersectionData | ApplyData;

function isAnyData(value: unknown): value is AnyData {
  return value instanceof NativeData || value instanceof ObjectData || value instanceof NameData || value instanceof UnionData ||
    value instanceof IntersectionData || value instanceof ApplyData;
}

function kindOf(value: unknown): unknown {
  return value === null || value === undefined ? null : (value as object).constructor;
}

function validateSchema(schema: unknown): string[] {
  if (!isAnyData(schema)) return [`not a schema: ${repr(schema)}`];
  return schema.validate();
}

/** The schemas of the values a value of `schema` holds: a value object's properties, a union's branches, an
 * intersection's parts, through applications. */
function membersOf(type: unknown): unknown[] {
  const schema = followed(type);
  return schema instanceof ObjectData || schema instanceof UnionData || schema instanceof IntersectionData
    ? [...schema.properties.values()].map((member) => member.type) : [];
}

/** Problems with a property's schema as a value: an object held by a property is a value object, so its schema is
 * not a reference object schema; nor are the schemas of the objects a union or an intersection holds. `seen` holds the
 * schemas on the way, so that one that holds itself is checked once. */
function embeddedProblems(type: unknown, seen: ReadonlySet<unknown> = new Set()): string[] {
  const schema = followed(type);
  if (schema instanceof ObjectData) return schema.ref ? ["a reference object schema cannot be a property's type"] : [];
  if (seen.has(schema)) return [];
  const inner = new Set([...seen, schema]);
  return sortedStrings(new Set(membersOf(schema).flatMap((member) => embeddedProblems(member, inner))));
}

/** A type: the data of a schema of any kind but a relation. */
export type Type = AnyData;

/** A type given as itself; a builder's callable is refused, since what kind it builds is never inferred. */
function asType(value: unknown): Type {
  if (isAnyData(value)) return value;
  if (isClassLike(value)) {
    throw new TypeError(`a class is not a type; for a native type use OfNative.Data(${tokenName(value)})`);
  }
  if (typeof value === "function") {
    throw new TypeError("a type is given as itself: a schema, or one built by its kind's builder");
  }
  throw new TypeError(`not a schema: ${repr(value)}`);
}

// --- OfModule: a named set of schemas, and Defines ---

/** An entry of the relation `Defines(module, name, schema)`: `module` defines `schema` under `name`, which is the
 * schema's own name. */
class DefinitionData {
  module: ModuleData | null;
  name: string;
  schema: AnyData | RelationData | null;

  constructor(fields: { module?: ModuleData | null; name?: string; schema?: AnyData | RelationData | null } = {}) {
    this.module = fields.module ?? null;
    this.name = fields.name ?? "";
    this.schema = fields.schema ?? null;
  }
}

class DefinitionBuilder extends Builder<DefinitionData> {
  protected make(fields: Record<string, unknown>): DefinitionData {
    return new DefinitionData(fields as ConstructorParameters<typeof DefinitionData>[0]);
  }

  name(name: string): DefinitionBuilder {
    this.state["name"] = name;
    return this;
  }

  /** The schema defined, given as itself: a type or a relation. */
  schema(schema: Type | RelationData): DefinitionBuilder {
    this.state["schema"] = schema instanceof RelationData ? schema : asType(schema);
    return this;
  }
}

function isDefinitionData(value: unknown): value is DefinitionData {
  return value instanceof DefinitionData;
}

/** A named set of schemas: what it defines (`Defines`), each schema under its own name. */
class ModuleData extends Reflected {
  name: string | null;
  description: string | null;
  definitions: readonly DefinitionData[];

  constructor(fields: { name?: string | null; description?: string | null; definitions?: readonly DefinitionData[] } = {}) {
    super();
    this.name = fields.name ?? null;
    this.description = fields.description ?? null;
    this.definitions = fields.definitions ?? [];
  }

  /** A module's name is not a schema's: a snapshot gives it a symbol. */
  override symbol(): null {
    return null;
  }

  equals(other: unknown): boolean {
    return other === this;
  }

  validate(): string[] {
    const problems = [...nameProblems(this.name), ...descriptionProblems(this.description)];
    for (const d of this.definitions) {
      if (!isAnyData(d.schema) && !(d.schema instanceof RelationData)) problems.push(`defines ${repr(d.name)}: not a schema: ${repr(d.schema)}`);
      else if (d.schema.name !== d.name) problems.push(`defines ${repr(d.name)} as a schema named ${repr(d.schema.name)}`);
    }
    const names = this.definitions.map((d) => d.name);
    problems.push(...names.filter((name, i) => names.indexOf(name) < i).map((name) => `defines ${repr(name)} twice`));
    return problems;
  }
}

class ModuleBuilder extends Builder<ModuleData> {
  protected make(fields: Record<string, unknown>): ModuleData {
    return new ModuleData(fields as ConstructorParameters<typeof ModuleData>[0]);
  }

  name(name: string): ModuleBuilder {
    this.state["name"] = name;
    return this;
  }

  /** Schemas the module defines, each under its name: `.defines((d) => d.name("Contact").schema(Contact))`. */
  defines(...specs: (DefinitionData | ((builder: DefinitionBuilder) => DefinitionBuilder))[]): ModuleBuilder {
    this.state["definitions"] = [...(this.state["definitions"] as DefinitionData[] | undefined ?? []),
      ...specs.map((spec) => resolveSpec(spec, isDefinitionData, () => new DefinitionBuilder()))];
    return this;
  }

  private own(module: ModuleData): ModuleData {
    module.definitions = module.definitions.map((d) => d.module === module ? d
      : new DefinitionData({ module, name: d.name, schema: d.schema }));
    return module;
  }

  override create(...args: unknown[]): ModuleData {
    return this.own(super.create(...args));
  }

  override clone(...args: unknown[]): ModuleData {
    return this.own(super.clone(...args));
  }

  override update(...args: unknown[]): ModuleData {
    return this.own(super.update(...args));
  }
}

const DefinitionBuilderClass = DefinitionBuilder;

function isModuleData(value: unknown): value is ModuleData {
  return value instanceof ModuleData;
}

/** A named set of schemas, each defined under its own name: `new OfModule.Builder().name("crm").defines((d) =>
 * d.name("crm.Contact").schema(Contact)).create()`. See `Modules`. */
export namespace OfModule {
  export const Data = ModuleData;
  export type Data = ModuleData;
  export const Builder = ModuleBuilder;
  export type Builder = ModuleBuilder;
  export const Definition = DefinitionData;
  export type Definition = DefinitionData;
  export type DefinitionBuilder = InstanceType<typeof DefinitionBuilderClass>;
  export type Spec = ModuleData | ((builder: ModuleBuilder) => ModuleBuilder);
  export let Schema: ObjectData;

  export function resolve(spec: Spec): ModuleData {
    return resolveSpec(spec, isModuleData, () => new ModuleBuilder());
  }
}

// --- Meta-schemas: the schemas of schema data, so that schemas are written, read, validated and compared as objects ---

const Text = new NativeData(String);
const Int = new NativeData(BigInt);
const Bool = new NativeData(Boolean);

function namedText(name: string) {
  return (p: PropertyBuilder) => p.name(name).of(Text);
}

/** An adjacency listing values a schema holds: a one-link relation of its own (`owner`), each entry holding `fields`, a
 * list, in declaration order, which a schema read back keeps. */
function listing(adjacency: string, fields: [string, Type][]) {
  return (r: AdjacencyBuilder) => r.name(adjacency).me("owner").of((rel: RelationBuilder) =>
    rel.links("owner").properties(...fields.map(([name, spec]) => (p: PropertyBuilder) => p.name(name).of(spec))));
}

/** A meta-relation linking two schema objects, its entries holding text `fields`: an open relation, so that from either
 * end its entries are a list, in declaration order. */
function metaRelation(name: string, links: readonly [string, string], ...fields: string[]): RelationData {
  return new RelationBuilder().name(name).links(...links).properties(...fields.map(namedText)).create();
}

const Properties = metaRelation("Schemas.Properties", ["owner", "type"], "name", "description");
const Specializations = metaRelation("Schemas.Specializes", ["specific", "general"], "description");
const Adjacencies = metaRelation("Schemas.Adjacencies", ["owner", "relation"], "name", "me", "description");
const Applies = metaRelation("Schemas.Applies", ["application", "of"]);
const ParametersRelation = metaRelation("Schemas.Parameters", ["owner", "parameter"]);
const Typing = metaRelation("Schemas.Typing", ["parameter", "type"]);
// a module's names determine its schemas, so its definitions are keyed and written sorted by name
const Defines = new RelationBuilder().name("Schemas.Defines").links("module", "schema").properties(namedText("name"))
  .unique("schema").create();
/** The meta-relations: what links one schema object to another. */
export const META_RELATIONS: readonly RelationData[] = [Properties, Specializations, Adjacencies, Applies, ParametersRelation,
  Typing, Defines];

/** Per meta-schema, the adjacencies at a type's own end of what refers to it, which nothing writes: KerML keeps no inverse
 * of a typing, an application or a specialization, and a reference is held by the schema that makes it. */
export const _IMPLIED = new Map<string, readonly string[]>();

type End = readonly [string, RelationData, string];
type ListSpec = End | ((builder: AdjacencyBuilder) => AdjacencyBuilder);

function adjacency([name, relation, me]: End) {
  return (a: AdjacencyBuilder) => a.name(name).of(relation).me(me);
}

/** The ends at which a type is referred to. */
const TYPE_ENDS: readonly End[] = [["typed", Properties, "type"], ["applied", Applies, "of"],
  ["typed_parameters", Typing, "type"], ["modules", Defines, "schema"], ["specialized_by", Specializations, "general"]];
const OWN_LISTS: readonly End[] = [["parameters", ParametersRelation, "owner"], ["specializes", Specializations, "specific"]];

/** The meta-schema of a kind of schema: a reference object schema, its own properties, then its lists, then the ends at
 * which it is referred to, which are implied. */
function kind(name: string, properties: readonly ((p: PropertyBuilder) => PropertyBuilder)[], lists: readonly ListSpec[],
  ends: readonly End[] = TYPE_ENDS): ObjectData {
  _IMPLIED.set(name, ends.map(([end]) => end));
  return new ObjectBuilder().name(name).ref().properties(...properties).relations(
    ...[...lists, ...ends].map((list) => typeof list === "function" ? list : adjacency(list))).create();
}

const NativeValue = new UnionBuilder().branches(
  ...NATIVE_TYPES.map((host) => (b: MemberBuilder) => b.name(tokenName(host)).of(new NativeData(host)))).create();
const FormSchema = new ObjectBuilder().properties(namedText("dialect"), namedText("kind")).relations(
  listing("attributes", [["name", Text], ["value", NativeValue]])).create();
new ObjectBuilder(FormSchema).relations(listing("arguments", [["term", FormSchema]])).update();
const WidthTerms = new ObjectBuilder().properties((p) => p.name("bits").of(FormSchema), (p) => p.name("bytes").of(FormSchema))
  .create();
const ParameterSchema = kind("Schemas.OfParameter", [namedText("name"), namedText("description")],
  [["typing", Typing, "parameter"]], [["owners", ParametersRelation, "parameter"]]);
const NativeSchema = kind("Schemas.OfNative", [namedText("name"), namedText("format"), namedText("token"),
  (p) => p.name("bits").of(Int), (p) => p.name("bytes").of(Int), (p) => p.name("terms").of(WidthTerms), namedText("description")],
  OWN_LISTS);
const NameSchema = kind("Schemas.OfName", [namedText("name"), namedText("description")], OWN_LISTS);
const ClauseSchema = new ObjectBuilder().relations(listing("names", [["name", Text]])).create();
const RelationSchema = kind("Schemas.OfRelation", [namedText("name"), namedText("description")],
  [["parameters", ParametersRelation, "owner"], listing("links", [["name", Text]]), ["properties", Properties, "owner"],
    listing("uniques", [["clause", ClauseSchema]])], [["adjacent", Adjacencies, "relation"], ["modules", Defines, "schema"]]);
const ObjectSchema = kind("Schemas.OfObject", [namedText("name"), namedText("singleton"), (p) => p.name("ref").of(Bool),
  namedText("description")], [...OWN_LISTS, ["properties", Properties, "owner"], ["adjacencies", Adjacencies, "owner"]]);
const Flat = (p: PropertyBuilder) => p.name("flat").of(Bool);
const UnionSchema = kind("Schemas.OfUnion", [namedText("name"), Flat, namedText("description")],
  [...OWN_LISTS, ["branches", Properties, "owner"]]);
const IntersectionSchema = kind("Schemas.OfIntersection", [namedText("name"), Flat, namedText("description")],
  [...OWN_LISTS, ["parts", Properties, "owner"]]);
const ApplySchema = kind("Schemas.OfApply", [namedText("name"), namedText("description")],
  [...OWN_LISTS, ["of", Applies, "application"], listing("arguments", [["name", Text], ["value", NativeValue], ["term", FormSchema]])]);

const ModuleSchema = kind("Schemas.OfModule", [namedText("name"), namedText("description")], [["defines", Defines, "module"]], []);

OfParameter.Schema = ParameterSchema;
OfModule.Schema = ModuleSchema;
OfNative.Schema = NativeSchema;
OfRelation.Schema = RelationSchema;
OfObject.Schema = ObjectSchema;
OfName.Schema = NameSchema;
OfUnion.Schema = UnionSchema;
OfIntersection.Schema = IntersectionSchema;
OfApply.Schema = ApplySchema;
Form.Schema = FormSchema;
Form.Value = NativeValue;
const KIND_NAMES = new Map<unknown, string>([[NativeData, "Schemas.OfNative"], [ObjectData, "Schemas.OfObject"],
  [NameData, "Schemas.OfName"], [UnionData, "Schemas.OfUnion"], [IntersectionData, "Schemas.OfIntersection"],
  [ApplyData, "Schemas.OfApply"], [RelationData, "Schemas.OfRelation"], [ParameterData, "Schemas.OfParameter"],
  [ModuleData, "Schemas.OfModule"]]);

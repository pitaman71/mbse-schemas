/**
 * Modules: named sets of schemas, written and read as snapshots.
 *
 * A module is a `Schemas.OfModule`, a reference object that defines schemas, each under its own name
 * (`Schemas.Defines(module, name, schema)`). Every schema is a reference object of its kind's meta-schema, and every
 * reference to a schema is a link, so a module is written as an object snapshot in a store of schemas
 * (`Reflection.of(store)`): it holds the schemas the module defines, each under its name, and the unnamed schemas and
 * parameters they refer to, under symbols of their own; a named schema the module does not define is referred to by
 * name, and read back from `store`:
 *
 *     const text = JSON.ToJSON(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, Modules.module([Contact, Phone]));
 *     const schemas = Modules.schemas(JSON.FromJSON(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, text));
 *
 * `write(store, schemas)` and `read(store, plain)` do the same through plain data. A term (where a width or an argument
 * stands) is written as its neutral form, `Schemas.Form`, and read back as one; `make`, given to `read`, makes a
 * dialect's term of each form instead.
 */

import { ValueError } from "./Errors.js";
import * as Plain from "./Plain.js";
import type { PlainData } from "./Plain.js";
import * as Reflection from "./Reflection.js";
import * as Schemas from "./Schemas.js";
import type * as Stores from "./Stores.js";

type Schema = Schemas.Type | Schemas.OfRelation.Data;

/** A module defining `schemas`, each under its own name. */
export function module(schemas: Iterable<Schema>, name: string | null = null): Schemas.OfModule.Data {
  const held = [...schemas];
  if (held.some((schema) => ((schema as { name?: string | null }).name ?? null) === null)) {
    throw new ValueError("a module holds named schemas; name each with its builder's .name()");
  }
  const builder = new Schemas.OfModule.Builder().defines(...held.map((s) => (d: Schemas.OfModule.DefinitionBuilder) =>
    d.name(s.name as string).schema(s)));
  return (name === null ? builder : builder.name(name)).create();
}

/** The schemas `module` defines, by name. */
export function schemas(module: Schemas.OfModule.Data): Map<string, Schema> {
  return new Map(module.definitions.map((d) => [d.name, d.schema as Schema]));
}

/** The snapshot of a module holding `schemas`, referring by name to the named schemas it does not hold. */
export function write(store: Stores.Store, held: Iterable<Schema>): PlainData {
  return Plain.ToPlain(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, module(held));
}

/** Makes a dialect's term of a form read back. */
export type Make = (form: Schemas.Form.Data) => unknown;

/** The schemas a module's snapshot holds, by name, a name it does not hold resolved among those `store` registers; terms
 * read as forms, or made by `make`. */
export function read(store: Stores.Store, plain: PlainData, make: Make | null = null): Map<string, Schema> {
  const module = Plain.FromPlain(Reflection.of(store)).Reachable(Schemas.OfModule.Schema, plain) as Schemas.OfModule.Data;
  if (make !== null) made(module, make);
  return schemas(module);
}

/** Makes a term of each form the module's schemas, and the unnamed ones they refer to, hold. */
function made(module: Schemas.OfModule.Data, make: Make): void {
  const seen = new Set<unknown>();
  const defined = module.definitions.map((d) => d.schema);
  const pending: unknown[] = [...defined];
  const form = (value: unknown) => value instanceof Schemas.Form.Data ? make(value) : value;
  while (pending.length > 0) {
    const schema = pending.shift() as Schema;
    if (seen.has(schema) || (schema.name !== null && !defined.includes(schema))) continue;
    seen.add(schema);
    if (schema instanceof Schemas.OfNative.Data) {
      schema.bits = form(schema.bits);
      schema.bytes = form(schema.bytes);
    } else if (schema instanceof Schemas.OfApply.Data) {
      schema.arguments = new Map([...schema.arguments].map(([name, value]) => [name, form(value)]));
    }
    pending.push(...Reflection._referred(schema));
  }
}

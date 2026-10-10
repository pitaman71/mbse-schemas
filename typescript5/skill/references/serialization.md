# Saving, loading and exchanging data

Snapshots are plain data (mappings, lists, strings, numbers, booleans), so they can be written as JSON or YAML. Python
and TypeScript write byte-identical JSON, and each reads the other's.

## The snapshot format

```json
{"root": "s0", "objects": {
  "s0": {"name": "cpu", "ports": [{"port": {"$ref": "s1", "$schema": "Port"}}]},
  "s1": {"name": "irq", "signal": {"width": 1, "unit": "bit"},
         "reach": {"phone": {"number": "1"}},
         "owner": [{"owner": {"$ref": "s0", "$schema": "Component"}}]}}}
```

- Objects are keyed by *symbols* (`s0`, `s1`, ...), local to one snapshot. Each object appears once, however many
  objects link to it, and cycles need no special handling.
- An object maps property names to values, and adjacency names to lists of entries. An entry holds the other links
  as references `{"$ref": symbol, "$schema": name}` and its own properties. The object's own link is implied.
- A value object is a nested mapping, with its own adjacencies nested in it. One that something
  links to carries its symbol, `"home": {"$id": "s3", ...}`, and links to it are `{"$ref": "s3"}`, without a schema.
  A value object of a type that specializes the one expected names its schema, `{"$schema": "Email", "address":
  "..."}`, which the store resolves; its properties are its own and its supertypes', in one mapping. A list, a dict or a map is an adjacency's entries like any other,
  `"tags": [{"value": "a"}, {"value": "b"}]`, sorted by the key its relation declares where that key's values are
  ordered, and in the order added otherwise; there are no compact forms. Names starting with `$` are reserved for the
  format.
- Object content carries no schema, except where nothing else gives it. The root schema is passed to the decoder, and
  references to reference objects carry schema names, so a linked reference object's schema must be registered. An
  object reached only through links to its value objects carries its own `"$schema"`.

## Schemas as data

Every schema is a reference object of its kind's meta-schema, and every reference to a schema is a link, so a module
of schemas is an object snapshot, written and read in a store of schemas (two modules are equal when their wire forms
are):

```python fragment
schemas = Reflection.of(store)   # a store of schemas, resolving names among those `store` registers
text = JSON.ToJSON(schemas).Reachable(S.OfModule.Schema, Modules.module([Contact, Phone]))
read = Modules.schemas(JSON.FromJSON(schemas).Reachable(S.OfModule.Schema, text))   # {"Contact": ..., "Phone": ...}
Modules.read(store, Modules.write(store, [Contact, Phone]))                      # the same, through plain data
```

A module (`S.OfModule`) defines each schema under its own name (`Schemas.Defines`, written sorted by name), and the
snapshot holds each under that name, `"Contact": {"name": "Contact", "properties":
[{"type": {"$ref": "Phone", "$schema": "Schemas.OfObject"}, "name": "phone"}]}`, and the unnamed schemas they reach
under generated symbols (`s1`). A property's type, an adjacency's relation, an application's `of`, a parameter's type
and what a type specializes are links; a named schema the module does not hold is linked by name alone, and reading
resolves it in the store.

## Calls

| Call | Writes or reads |
|---|---|
| `ToPlain(store).OfObject`, and the JSON and YAML forms | the root only; its references stay unresolved, and decoding rejects them |
| `ToPlain(store).Reachable`, and the JSON and YAML forms | the root and everything reachable through adjacencies |
| `FromPlain(store)(schema, data)`, and the JSON and YAML forms | builds in the store given; a snapshot is how objects move between stores |

## Strictness

- JSON is strict. YAML is read with the 1.2 core schema, so `no` is a string (no "Norway problem").
- Nothing is coerced: `1`, `1.0` and `true` are different values, and a wrong type is an error. A number that is not
  an integer is read as a `Plain.Number`, which keeps its text, so plain data no schema types is written back as read.
- An adjacency's entries are written sorted by the key its relation declares from that end, where the key's values
  are ordered (numbers, strings, booleans); otherwise in the order they were added.
- Reading is open-world by default: a property no schema declares is kept, written back after the declared ones, and
  read with `Proxies.undeclared(obj)`; validation's `Check` reports it as unknown. Reading with `closed=True`
  (`{ closed: true }` in TypeScript) refuses it with `DecodeError`.
- Every problem in the input raises `DecodeError` (a `ValueError`) with a one-line reason and a location: a line and
  column for text, or a path such as `$.objects.s0.signal.width`. The reasons are identical in both languages, except
  for YAML syntax errors.
- Decoding checks everything before building anything, so a rejected snapshot builds nothing.
- Decoding does not validate. Call `Validators.Validate(builders).Reachable(schema, root)` afterwards if you need to.

## Go deeper

| Topic | Read |
|---|---|
| Symbols, references, why the schema isn't stored, injected builders | [tutorial 6, Saving and loading](https://github.com/pitaman71/mbse-schemas/blob/main/python3/tutorials/06_Saving_And_Loading.ipynb) |
| JSON and YAML details, the Norway problem | [tutorial 7, JSON and YAML](https://github.com/pitaman71/mbse-schemas/blob/main/python3/tutorials/07_JSON_And_YAML.ipynb) |
| What decoding accepts, and every decoding error | [FRAMEWORK.md, Serialization](https://github.com/pitaman71/mbse-schemas/blob/main/docs/FRAMEWORK.md#serialization) |
| Snapshots both languages must read identically | [conformance/](https://github.com/pitaman71/mbse-schemas/blob/main/conformance/README.md) |

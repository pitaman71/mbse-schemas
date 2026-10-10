# Schema builders example: builder semantics, Spec forms, and on-demand validation.
#
# Nothing here builds instances; it exercises Schemas.OfX.Builder and Schemas.OfX.Data.validate().

from mbse.Schemas.Framework import Schemas
from mbse.Schemas.Examples._support import raises

# --- Spec forms ---

# A type is given as itself: a schema, reused as is (not copied), or an inline one built by its kind's builder.
Text = Schemas.OfNative.Data(str)
assert Schemas.OfNative.Builder().type(str).create() == Text
Named = (
    Schemas.OfObject.Builder()
    .properties(
        lambda prop: prop.name('first').of(Text),
        lambda prop: prop.name('last').of(Text),
    )
    .create()
)
assert Named.properties['first'].type is Text and Named.properties['last'].type is Text

# A type is never inferred from a callable.
with raises(TypeError):
    Schemas.OfObject.Builder().properties(lambda prop: prop.name('x').of(lambda t: t)).create()  # type: ignore  # deliberate misuse

# A Spec callable must return its builder.
with raises(TypeError):
    Schemas.OfObject.Builder().properties(lambda prop: None).create()  # type: ignore  # deliberate misuse

# --- Builder finalization ---

with raises(ValueError):
    Schemas.OfObject.Builder(Named).create()  # create() is only valid without a source
with raises(ValueError):
    Schemas.OfObject.Builder().clone()  # clone() needs a source
with raises(ValueError):
    Schemas.OfObject.Builder().update()  # update() needs a source

# clone() leaves the source untouched; update() changes it in place and returns it.
Extended = (
    Schemas.OfObject.Builder(Named)
    .properties(lambda prop: prop.name('middle').of(Text))
    .clone()
)
assert Extended is not Named and 'middle' in Extended.properties and 'middle' not in Named.properties

updated = (
    Schemas.OfObject.Builder(Named)
    .properties(lambda prop: prop.name('nickname').of(Text))
    .update()
)
assert updated is Named and 'nickname' in Named.properties

# A builder keeps its own copies: finalizing twice gives independent schemas, and later edits do not leak.
builder = Schemas.OfObject.Builder().properties(lambda prop: prop.name('a').of(Text))
first = builder.create()
builder.properties(lambda prop: prop.name('b').of(Text))
second = builder.create()
assert list(first.properties) == ['a'] and list(second.properties) == ['a', 'b']

# Redefining a property replaces it.
Retyped = (
    Schemas.OfObject.Builder(first)
    .properties(lambda prop: prop.name('a').of(Schemas.OfNative.Data(int)))
    .clone()
)
assert Retyped.properties['a'].type == Schemas.OfNative.Data(int) and first.properties['a'].type is Text

# --- Relations and cardinality ---

# A map a -> [key] -> b: a relation with links a, b and property key. ISO 4217 currency codes as keys.
Product = Schemas.OfObject.Builder().properties(lambda prop: prop.name('sku').of(Text)).create()
Money = (
    Schemas.OfObject.Builder()
    .properties(lambda prop: prop.name('minor_units').of(Schemas.OfNative.Data(int)))  # e.g. cents
    .create()
)
Prices = (
    Schemas.OfRelation.Builder()
    .links('product', 'price')
    .properties(lambda prop: prop.name('currency').of(Text))  # ISO 4217 alpha code, e.g. 'EUR'
    .unique('price')  # (product, currency) determine the price
    .unique('product', 'currency')  # each price belongs to one product under one currency
    .create()
)
Schemas.OfObject.Builder(Product).relations(lambda adj: adj.name('prices').of(Prices).me('product')).update()
Schemas.OfObject.Builder(Money).relations(lambda adj: adj.name('priced').of(Prices).me('price')).update()
for schema in (Product, Money, Prices):
    assert schema.validate() == [], schema.validate()

# Pure ownership and a directory keyed within its parent, written as in FRAMEWORK.md.
Ownership = Schemas.OfRelation.Builder().links('parent', 'child').unique('parent').create()
Directory = (
    Schemas.OfRelation.Builder()
    .links('parent', 'child')
    .properties(lambda prop: prop.name('key').of(Text))
    .unique('parent', 'key')
    .unique('child')
    .create()
)
assert Ownership.validate() == [] and Directory.validate() == []

# --- Validation catches problems, but only when asked ---

# Building an invalid schema succeeds; validate() reports the problems.
NoLinks = Schemas.OfRelation.Builder().create()
assert any('at least one link' in p for p in NoLinks.validate())
assert Schemas.OfRelation.Builder().links('contact').create().validate() == []  # one link: its entries hold values

Clash = (
    Schemas.OfRelation.Builder()
    .links('owner', 'item')
    .properties(lambda prop: prop.name('item').of(Text))
    .create()
)
assert any('both link and property' in p for p in Clash.validate())

DuplicateLinks = Schemas.OfRelation.Builder().links('node', 'node').create()
assert any('duplicate link' in p for p in DuplicateLinks.validate())

UnknownUnique = Schemas.OfRelation.Builder().links('a', 'b').unique('c').create()
assert any('unknown' in p for p in UnknownUnique.validate())

WrongSide = (
    Schemas.OfObject.Builder()
    .relations(lambda adj: adj.name('things').of(Ownership).me('owner'))  # Ownership's links are parent, child
    .create()
)
assert any('not a link' in p for p in WrongSide.validate())

NameClash = (
    Schemas.OfObject.Builder()
    .properties(lambda prop: prop.name('children').of(Text))
    .relations(lambda adj: adj.name('children').of(Ownership).me('parent'))
    .create()
)
assert any('both property and adjacency' in p for p in NameClash.validate())

for unsupported in (complex, list, bytearray):
    assert Schemas.OfNative.Data(unsupported).validate()  # type: ignore  # deliberate misuse
    bad = Schemas.OfObject.Builder().properties(lambda prop: prop.name('x').of(Schemas.OfNative.Data(unsupported))).create()
    assert bad.validate(), unsupported

# --- Singletons ---

Registry = Schemas.OfObject.Builder().singleton('iso3166.Registry').create()
assert Registry.singleton == 'iso3166.Registry' and Registry.validate() == []

# --- Names and specializations (schema level) ---
#
# A name is a type and nothing else; what specializes it gives it shape. A type's properties are its own and those of
# the types it specializes, and a property stated twice is of both types.

ContactMethod = Schemas.OfName.Builder().name('ContactMethod').create()
Email = (
    Schemas.OfObject.Builder().name('Email')
    .specializes(lambda e: e.general(ContactMethod))
    .properties(lambda prop: prop.name('address').of(Text))
    .create()
)
assert ContactMethod.validate() == [] and Email.validate() == [] and Schemas.subtypes(ContactMethod) == [Email]

Timestamped = Schemas.OfObject.Builder().properties(lambda prop: prop.name('updated').of(Text)).create()
EpochStamped = (
    Schemas.OfObject.Builder()
    .specializes(lambda e: e.general(Timestamped))
    .properties(lambda prop: prop.name('updated').of(Schemas.OfNative.Data(int)))
    .create()
)
assert any('can never be present' in p for p in EpochStamped.validate())  # no value is both text and an int

print('SchemaBuilders: all checks passed')

// Address book example

import { Builders, JSON, Plain, Proxies, Schemas as S } from "@mbse/schemas/Framework";
import { ValueError } from "@mbse/schemas/Framework/Errors";
import { assert, equal, raises } from "./_support.js";


// --- Schemas ---

// The address book's schemas, each a global that this module declares with no store: `S.OfObject.Create(name, spec)`
// names it at once, and its spec runs on its first use, so that a spec may link a schema declared after it.
// Collections are relations: links are untyped, and each object declares its adjacencies.
const IntlAddress: any = S.OfObject.Create("IntlAddress", (o: any) => o.ref(true).properties({
  street1: S.OfStr,
  street2: S.OfStr,
  street3: S.OfStr,
  dependent_locality: S.OfStr, // neighborhood, district
  locality: S.OfStr, // city, town, post town
  administrative_area: S.OfStr, // state, province, prefecture
  postal_code: S.OfStr,
  sorting_code: S.OfStr, // e.g. French CEDEX
  country_code: S.OfStr, // ISO 3166-1 alpha-2
}).adjacencies({ contacts: (a: any) => a.relation([ContactAddresses]).me("address") }));
const Contact: any = S.OfObject.Create("Contact", (o: any) => o.ref(true).properties({
  given_name: S.OfStr,
  family_name: S.OfStr,
  birth_date: S.OfStr, // ISO 8601 calendar date, YYYY-MM-DD
  preferred_language: S.OfStr, // BCP 47 tag, e.g. 'fr-CA'
}).adjacencies({
  addresses: (a: any) => a.relation([ContactAddresses]).me("contact"),
  phones: (a: any) => a.relation([ContactPhones]).me("contact"),
  emails: (a: any) => a.relation([ContactEmails]).me("contact"),
}));
const PhoneNumber: any = S.OfObject.Create("PhoneNumber", (o: any) => o.ref(true).properties({
  number: S.OfStr, // ITU-T E.164, e.g. '+14155550100'
}).adjacencies({ contacts: (a: any) => a.relation([ContactPhones]).me("phone") }));
const EmailAddress: any = S.OfObject.Create("EmailAddress", (o: any) => o.ref(true).properties({
  address: S.OfStr, // RFC 5322 addr-spec
}).adjacencies({ contacts: (a: any) => a.relation([ContactEmails]).me("email") }));
const ContactAddresses: any = S.OfRelation.Create("ContactAddresses", (r: any) => r.links([
  (t: any) => t.name("contact"),
  (t: any) => t.name("address"),
]).properties({ label: S.OfStr })); // e.g. 'home', 'work'
const ContactPhones: any = S.OfRelation.Create("ContactPhones", (r: any) => r.links([
  (t: any) => t.name("contact"),
  (t: any) => t.name("phone"),
]).properties({ label: S.OfStr })); // e.g. 'mobile', 'work'
const ContactEmails: any = S.OfRelation.Create("ContactEmails", (r: any) => r.links([
  (t: any) => t.name("contact"),
  (t: any) => t.name("email"),
]).properties({ label: S.OfStr })); // e.g. 'personal', 'work'
const ADDRESS_BOOK = [IntlAddress, Contact, PhoneNumber, EmailAddress, ContactAddresses, ContactPhones, ContactEmails];

// Objects are built in a store, `store.<schema name>(...)`; the store holds the global schemas that code registers
// with it, and the schemas they link, with no transaction open.
const store: any = new Builders.Store();
store.register(...ADDRESS_BOOK);

// --- Building forms ---

store.transaction(() => { // the data, as the schemas: written within a transaction, all or nothing
  // "create": a callback builds a new object
  const addr1 = store.IntlAddress((a: any) => (
    a
      .street1("10 Downing Street")
      .street2("bar")
      .street3("Whitehall")
      .locality("London")
      .postal_code("SW1A 2AA")
      .country_code("GB")
  ));

  // "update": the object and a callback write into the object, and return it
  const updated = store.IntlAddress(addr1, (a: any) => a.street2((p: any) => p.as_scalar((v: any) => v.set("baz")))); // .street2('baz')
  assert(updated === addr1);
  assert(String(addr1.street2) === "baz");

  // "clone": the object alone returns a new object, and leaves the source untouched
  const cloned = store.IntlAddress(store.IntlAddress(addr1), (a: any) => a.street2("shoe"));
  assert(cloned !== addr1);
  assert(String(cloned.street2) === "shoe");
  assert(String(addr1.street2) === "baz");

  // clearing a property makes it absent; an absent property's value reads as null
  store.IntlAddress(addr1, (a: any) => a.street3((p: any) => p.as_value((v: any) => v.clear())));
  assert(addr1.street3.get() === null);

  // a property that was never set reads as null too
  assert(addr1.sorting_code.get() === null);

  // traditional property access (read only)
  console.log(`${addr1.street1}, ${addr1.locality} ${addr1.postal_code}, ${addr1.country_code}`);

  // --- Relations ---

  // Entries are inserted through the object builder's adjacencies, `insert` taking a Spec for the entry: the object
  // fills its own link ('contact'); the entry builder sets the other links and the entry properties. A link takes an
  // existing object or a Spec that builds a new one.
  const alice = store.Contact((c: any) => (
    c
      .given_name("Alice")
      .family_name("Liddell")
      .birth_date("1852-05-04")
      .preferred_language("en-GB")
      .addresses((a: any) => a.insert((x: any) => x.address(addr1).label("work")))
      .phones((a: any) => a.insert((x: any) => x.phone((y: any) => y.number("+447700900123")).label("mobile")))
      .emails((a: any) => a.insert((x: any) => x.email((y: any) => y.address("alice@example.org")).label("personal")))
  ));
  void alice;

  // --- Serialization ---

  // Every read is within a transaction, and addr1 and alice are counted: nothing names them after this one ends, so
  // their documents are taken within it.
  // A document is one transaction (object identity 51 in [CAP-128: graphs sent as one-transaction documents](mbse:mbse-basis/docs/capabilities/CAP-128.md#decided)): the objects it holds are the symbols of one
  // upsert, numbered in the order it meets them, the root's "0", and its spec gives each one's properties and entries.
  // An object's document holds it alone, so addr1's is refused: alice, whom it links, is counted (neither a singleton
  // nor owned), and has no identity beyond the document that writes her.
  raises(ValueError, () => Plain.ToPlain(store)(IntlAddress, addr1)); // equivalent to Plain.ToPlain(store).OfObject(IntlAddress, addr1)

  // A document of addr1 and every counted object reachable from it (alice, her phone and email), so that every
  // reference is to a symbol of the document.
  const graph: any = Plain.ToPlain(store).Reachable(IntlAddress, addr1);
  assert([...graph.get("mutations")[0].get("upsert").get("exists")[0].get("symbols").keys()][0] === "0"); // the root

  // Read into another store, the document builds new objects of the same graph there.
  const backup: any = new Builders.Store();
  // The same schemas, its own: a store's snapshot writes them.
  Plain.FromPlain(backup).Snapshot(Plain.ToPlain(store).Snapshot());
  backup.transaction(() => { // what a document builds is read within a transaction of its store
    const roundtrip = Plain.FromPlain(backup).Reachable(backup.IntlAddress, graph) as Proxies.Instance;
    assert(roundtrip !== addr1);
    assert(equal(Plain.ToPlain(backup).Reachable(backup.IntlAddress, roundtrip), graph));

    // Read into the store that holds them, it builds new ones too: a counted object has no identity beyond the
    // document.
    assert(Plain.FromPlain(store).Reachable(IntlAddress, graph) !== addr1);

    // The same document as JSON text, and back.
    const text = JSON.ToJSON(store).Reachable(IntlAddress, addr1, { indent: 2 });
    const fromJson = JSON.FromJSON(backup).Reachable(backup.IntlAddress, text) as Proxies.Instance;
    assert(fromJson !== roundtrip && String(fromJson.street1) === String(addr1.street1)); // another copy
    assert(equal(JSON.loads(text), graph));
  });
});
export { IntlAddress };

/**
 * The conformance corpus: the same cases, built statement for statement in every implementation.
 *
 * `build()` returns `{case: [store, objects]}`: each case built in a store of its own, its schemas and its data, written
 * as the store's snapshot, two transactions ([CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md)); `objects` holds the case's data, as
 * visitors of the transaction that built it, refused once it ends (CAP-315). Each implementation writes its snapshots to `conformance/<implementation>/<case>.json` and `.yaml`, and
 * checks them against every other implementation's files (see the CONF test suite). Keep this module and
 * `python3/mbse/Schemas/Conformance/Corpus.py` in lockstep: same schemas, same names, same values, same order of
 * statements.
 */

/* eslint-disable @typescript-eslint/no-explicit-any */

import { Builders as B, Parametrics, Schemas as S } from "../Framework/index.js";

export const CASES = ["address_book", "scalars", "family", "enrollment", "yaml_strings", "embedded", "lists", "module"] as const;

/** The case's root, `Corpus.Root`'s singleton `corpus`, holding its data: a store's snapshot holds what
 * its singletons reach. */
function hold(s: any, objects: unknown[]): void {
  const holding = (adjacency: any): any => {
    for (const item of objects) adjacency.insert((e: any) => e.item(item));
    return adjacency;
  };
  s.Corpus.Root(s.singleton("corpus"), (r: any) => r.holds(holding));
}

// --- Schemas, each group the globals that this module declares and a case's store registers ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md)), but the
// module case's own, each a module-scope install ([CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md)) ---

// Corpus.Root, the case's root, a singleton holding its data: a store's snapshot holds what its singletons reach. Every
// case registers it, and each case's store holds an instance of its own. The schema declares its singleton, `corpus`,
// rather than `Create`: the CONF suite and the portability check tell the root from the case's data by its schema's
// `singleton`, which a singleton that `Create` declares leaves unset ([CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md)).
const CorpusHolds: any = S.OfRelation.Create("Corpus.Holds", (r: any) => r.links([(t: any) => t.name("corpus"), (t: any) => t.name("item")]));
const CorpusRoot: any = S.OfObject.Create("Corpus.Root", (o: any) => o.ref(true).singleton("corpus").adjacencies({
  holds: (a: any) => a.relation([CorpusHolds]).me("corpus")}));
const ROOTED = [CorpusHolds, CorpusRoot];

const Contact: any = S.OfObject.Create("Contact", (o: any) => o.ref(true).properties({
  given_name: S.OfStr, family_name: S.OfStr, birth_date: S.OfStr,
}).adjacencies({
  addresses: (a: any) => a.relation([ContactAddresses]).me("contact"),
  phones: (a: any) => a.relation([ContactPhones]).me("contact"),
}));
const Address: any = S.OfObject.Create("Address", (o: any) => o.ref(true).properties({
  street1: S.OfStr, locality: S.OfStr, postal_code: S.OfStr, country_code: S.OfStr,
}).adjacencies({contacts: (a: any) => a.relation([ContactAddresses]).me("address")}));
const Phone: any = S.OfObject.Create("Phone", (o: any) => o.ref(true).properties({number: S.OfStr}).adjacencies({
  contacts: (a: any) => a.relation([ContactPhones]).me("phone")}));
const ContactAddresses: any = S.OfRelation.Create("ContactAddresses", (r: any) => r.links([
  (t: any) => t.name("contact"), (t: any) => t.name("address")]).properties({label: S.OfStr}));
const ContactPhones: any = S.OfRelation.Create("ContactPhones", (r: any) => r.links([
  (t: any) => t.name("contact"), (t: any) => t.name("phone")]).properties({label: S.OfStr}));
const ADDRESS_BOOK = [Contact, Address, Phone, ContactAddresses, ContactPhones];

const Bag: any = S.OfObject.Create("Bag", (o: any) => o.ref(true).properties({name: S.OfStr}).adjacencies({
  items: (a: any) => a.relation([Holds]).me("bag")}));
const Sample: any = S.OfObject.Create("Sample", (o: any) => o.ref(true).properties({
  label: S.OfStr, payload: S.OfBytes, count: S.OfInt, ratio: S.OfFloat, flag: S.OfBool,
}).adjacencies({bags: (a: any) => a.relation([Holds]).me("item")}));
const Holds: any = S.OfRelation.Create("Holds", (r: any) => r.links([(t: any) => t.name("bag"), (t: any) => t.name("item")]).properties({
  slot: S.OfInt}).uniques(["bag", "slot"]));
const SCALARS = [Bag, Sample, Holds];

const Person: any = S.OfObject.Create("Person", (o: any) => o.ref(true).properties({given_name: S.OfStr, birth_date: S.OfStr}).adjacencies({
  children: (a: any) => a.relation([Parentage]).me("parent"),
  parents: (a: any) => a.relation([Parentage]).me("child"),
  mentees: (a: any) => a.relation([Mentorship]).me("mentor"),
  mentors: (a: any) => a.relation([Mentorship]).me("mentee"),
}));
const Parentage: any = S.OfRelation.Create("Parentage", (r: any) => r.links([(t: any) => t.name("parent"), (t: any) => t.name("child")]).properties({
  kind: S.OfStr}));
const Mentorship: any = S.OfRelation.Create("Mentorship", (r: any) => r.links([(t: any) => t.name("mentor"), (t: any) => t.name("mentee")]));
const FAMILY = [Person, Parentage, Mentorship];

const Student: any = S.OfObject.Create("Student", (o: any) => o.ref(true).properties({name: S.OfStr}).adjacencies({
  enrollments: (a: any) => a.relation([Enrollment]).me("student")}));
const Course: any = S.OfObject.Create("Course", (o: any) => o.ref(true).properties({code: S.OfStr}).adjacencies({
  enrollments: (a: any) => a.relation([Enrollment]).me("course")}));
const Term: any = S.OfObject.Create("Term", (o: any) => o.ref(true).properties({code: S.OfStr, starts: S.OfStr}).adjacencies({
  enrollments: (a: any) => a.relation([Enrollment]).me("term")}));
const Enrollment: any = S.OfRelation.Create("Enrollment", (r: any) => r.links([
  (t: any) => t.name("student"), (t: any) => t.name("course"), (t: any) => t.name("term"),
]).properties({credits: S.OfInt, score: S.OfFloat, audit: S.OfBool}));
const ENROLLMENT = [Student, Course, Term, Enrollment];

const Notebook: any = S.OfObject.Create("Notebook", (o: any) => o.ref(true).properties({title: S.OfStr}).adjacencies({
  notes: (a: any) => a.relation([Pages]).me("notebook")}));
const Note: any = S.OfObject.Create("Note", (o: any) => o.ref(true).properties({text: S.OfStr}).adjacencies({
  notebooks: (a: any) => a.relation([Pages]).me("note")}));
const Pages: any = S.OfRelation.Create("Pages", (r: any) => r.links([(t: any) => t.name("notebook"), (t: any) => t.name("note")]).properties({
  page: S.OfInt}));
const YAML_STRINGS = [Notebook, Note, Pages];

// Value objects (one with a container of its own), union values of objects and of scalars, and an intersection value;
// a schema with no name of its own is built by its builder, with no store.
const CardPhone: any = S.OfObject.Create("CardPhone", (o: any) => o.properties({
  number: S.OfStr, label: S.OfStr,
  extensions: new B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create(),
}));
const Card: any = S.OfObject.Create("Card", (o: any) => o.ref(true).properties({
  name: S.OfStr,
  home: CardPhone,
  reach: new B.OfUnion.Builder().branches([
    (t: any) => t.name("phone").schema([CardPhone]),
    (t: any) => t.name("email").schema([new B.OfObject.Builder().properties({address: S.OfStr}).create()]),
  ]).create(),
  ident: new B.OfUnion.Builder().branches([
    (t: any) => t.name("number").schema([S.OfInt]),
    (t: any) => t.name("code").schema([S.OfStr]),
  ]).create(),
  meta: new B.OfIntersection.Builder().parts([
    (t: any) => t.name("stamp").schema([new B.OfObject.Builder().properties({updated: S.OfStr}).create()]),
    (t: any) => t.name("audit").schema([new B.OfObject.Builder().properties({by: S.OfStr, updated: S.OfStr}).create()]),
  ]).create(),
}).adjacencies({decks: (a: any) => a.relation([Holding]).me("card")}));
const Holding: any = S.OfRelation.Create("Holding", (r: any) => r.links([(t: any) => t.name("deck"), (t: any) => t.name("card")]));
const Deck: any = S.OfObject.Create("Deck", (o: any) => o.ref(true).properties({title: S.OfStr}).adjacencies({
  cards: (a: any) => a.relation([Holding]).me("deck")}));
const EMBEDDED = [CardPhone, Card, Holding, Deck];

// Containers, dense by position: of scalars, of containers, of union values and of value objects, which hold containers
// of their own; a tensor by a pair of ints, sparse by an int, a dict by text, and entries by a float.
const Socket: any = S.OfObject.Create("Socket", (o: any) => o.properties({
  name: S.OfStr, pins: new B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create()}));
const Board: any = S.OfObject.Create("Board", (o: any) => o.ref(true).properties({
  name: S.OfStr,
  tags: new B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create(),
  blobs: new B.OfContainer.Builder().index([S.OfInt]).element([S.OfBytes]).create(),
  grid: new B.OfContainer.Builder().index([S.OfInt]).element([
    new B.OfContainer.Builder().index([S.OfInt]).element([S.OfInt]).create()]).create(),
  readings: new B.OfContainer.Builder().index([S.OfInt]).element([new B.OfUnion.Builder().branches([
    (t: any) => t.name("value").schema([S.OfFloat]), (t: any) => t.name("note").schema([S.OfStr])]).create()]).create(),
  sockets: new B.OfContainer.Builder().index([S.OfInt]).element([Socket]).create(),
  banks: new B.OfContainer.Builder().index([S.OfInt]).element([new B.OfObject.Builder().properties({
    sockets: new B.OfContainer.Builder().index([S.OfInt]).element([Socket]).create()}).create()]).create(),
  matrix: new B.OfContainer.Builder().index([new B.OfObject.Builder().properties({
    r: S.OfInt, c: S.OfInt}).create()]).element([S.OfInt]).create(),
  cells: new B.OfContainer.Builder().index([S.OfInt]).element([S.OfInt]).layout("sparse").create(),
  attrs: new B.OfContainer.Builder().index([S.OfStr]).element([S.OfFloat]).create(),
  weights: new B.OfContainer.Builder().index([S.OfFloat]).element([S.OfStr]).create(),
}));
const LISTS = [Socket, Board];

/** The corpus's own schemas as data, beside the address book's, the family's, the embedded values' and the lists':
 * parametric schemas, each declaring its set of parameters (Parametrics, installed before), a flat union and a flat
 * intersection. It is an install, not globals: a schema's set of parameters is an object of the store's
 * `Parametrics.OfParameters`, which a global's spec, run with no store, cannot build. */
function module(txn: any): any {
  const S = txn.Schemas;
  return txn.uid("corpus.module/1").mutations([(mu: any) => mu.upsert((u: any) => u.exists([(p: any) => p
    .symbols({Grid: S.OfObject, Tricky: S.OfObject, Choice: S.OfUnion, Marked: S.OfIntersection})
    .spec([
      (_: any) => _.Grid.name("Grid").parameters([txn.Parametrics.OfParameters((ps: any) => ps.parameters({
        n: (d: any) => d.parameter((p: any) => p.description("Its side").for_value([S.OfInt])),
        x: (d: any) => d.parameter((p: any) => p.for_value([S.OfInt])),
      }))]).properties({mask: S.OfInt, cells: S.OfContainer((c: any) => c.index([S.OfInt]).element([S.OfInt]))}),
      (_: any) => _.Tricky.name("Tricky").parameters([txn.Parametrics.OfParameters((ps: any) => ps.parameters({
        a: (d: any) => d.parameter((p: any) => p.for_value([S.OfInt])),
        b: (d: any) => d.parameter((p: any) => p.for_value([S.OfStr])),
        c: (d: any) => d.parameter((p: any) => p.for_object([_.Grid])),
        d: (d: any) => d.parameter((p: any) => p.for_object([_.Tricky])),
      }))]),
      (_: any) => _.Choice.name("Choice").flat(true).branches([
        (t: any) => t.name("n").schema([S.OfInt]), (t: any) => t.name("s").schema([S.OfStr])]),
      (_: any) => _.Marked.name("Marked").flat(true).parts([
        (t: any) => t.name("when").schema([S.OfObject((o: any) => o.properties({at: S.OfInt}))]),
        (t: any) => t.name("who").schema([S.OfObject((o: any) => o.properties({by: S.OfStr}))]),
      ]),
    ])]))]);
}

/** A pattern over the address book's schemas, with a variable, a constraint and a spec, and a collector of it with an
 * expression: recorded once the schemas it names are registered. It is an install, not globals: a pattern and a
 * collector have no `Create`, and the pattern's set of parameters is an object of the store's
 * `Parametrics.OfParameters`. */
function patterns(txn: any): any {
  const S = txn.Schemas;
  return txn.uid("corpus.patterns/1").mutations([(mu: any) => mu.upsert((u: any) => u.exists([(p: any) => p
    .symbols({Lives: S.OfPattern, Homes: S.OfCollector})
    .spec([
      (_: any) => _.Lives.name("Lives").description("Who lives where").symbols([
        (t: any) => t.name("who").schema([txn.Contact]),
        (t: any) => t.name("where").schema([txn.Address]).description("A home"),
      ]).variables([
        (t: any) => t.name("since").schema([S.OfStr]),
      ]).requires([
        (c: any) => c.description("lived there since").result([S.OfBool]),
      ]).parameters([txn.Parametrics.OfParameters((ps: any) => ps.parameters({
        era: (d: any) => d.parameter((p: any) => p.for_value([S.OfStr])),
      }))]).spec([
        (_: any) => _.who.addresses({home: _.where}),
        (_: any) => _.where.locality("London"),
      ]),
      (_: any) => _.Homes.name("Homes").pattern([_.Lives]).symbols(["where"]).commutative(true).associative(true)
      .suffixes({current: "_here", next: "_there"})
      .computes([S.OfExpression((e: any) => e.pattern([_.Lives]).result([S.OfInt]))]),
    ])]))]);
}


// --- The cases ---

/** The corpus: each case's store, and the data built in it. */
export function build(): Map<string, [B.Store, unknown[]]> {
  const cases = new Map<string, [B.Store, unknown[]]>();

  let s: any = new B.Store();
  s.register(...ADDRESS_BOOK, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const home = s.Address((a: any) => a.street1("10 Downing Street").locality("London").postal_code("SW1A 2AA").country_code("GB"));
    const alice = s.Contact((c: any) => (
      c.given_name("Alice").family_name("Liddell").birth_date("1852-05-04")
        .addresses((a: any) => a.insert((x: any) => x.address(home).label("home")))
        .phones((a: any) => a.insert((x: any) => x.phone((p: any) => p.number("+447700900123")).label("mobile")))
        .phones((a: any) => a.insert((x: any) => x.phone((p: any) => p.number("+14155550100")).label("work")))));
    const bob = s.Contact((c: any) => c.given_name("Bob").addresses((a: any) => a.insert((x: any) => x.address(home).label("home"))));
    hold(s, [home, alice, bob]);
    cases.set("address_book", [s, [home, alice, bob]]);
  });

  s = new B.Store();
  s.register(...SCALARS, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const all = new Uint8Array(Array.from({ length: 256 }, (_, i) => i));
    const samples: Record<string, unknown>[] = [
      { label: "", payload: new Uint8Array(), count: 0n, ratio: 0.0, flag: false },
      { label: "日本語 🚀", payload: all, count: 2n ** 100n, ratio: -0.0, flag: true },
      { label: '\x00\x1f\x7f "q" \\ \n\t\r', payload: new Uint8Array([0]), count: -(2n ** 70n), ratio: 5e-324 },
      { label: "non-finite", ratio: NaN },
      { label: "+inf", ratio: Infinity },
      { label: "-inf", ratio: -Infinity },
      { label: "big", ratio: 1e16, count: 2n ** 63n },
      { label: "small", ratio: 0.1 },
      { label: "max", ratio: 1e308 },
      { label: "two", ratio: 2.0 },
    ];
    const bag = s.Bag((b: any) => b.name("edges"));
    const items: unknown[] = [];
    samples.forEach((values, slot) => {
      const item = s.Sample((b: any) => Object.entries(values).map(([name, value]) => b[name](value)));
      items.push(item);
      s.Bag(bag, (b: any) => b.items((a: any) => a.insert((x: any) => x.item(item).slot(BigInt(slot)))));
    });
    hold(s, [bag, ...items]);
    cases.set("scalars", [s, [bag, ...items]]);
  });

  s = new B.Store();
  s.register(...FAMILY, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const ada = s.Person((p: any) => p.given_name("Ada").birth_date("1815-12-10"));
    const bob = s.Person((p: any) => p.given_name("Bob").parents((a: any) => a.insert((x: any) => x.parent(ada).kind("biological"))));
    const carol = s.Person((p: any) => p.given_name("Carol").children((a: any) => a.insert(
      (x: any) => x.child((y: any) => y.given_name("Dan").birth_date("2001-02-03")).kind("adoptive"))));
    s.Person(ada, (p: any) => p.mentees((a: any) => a.insert((x: any) => x.mentee(bob))));
    s.Person(carol, (p: any) => p.mentees((a: any) => a.insert((x: any) => x.mentee(carol))));
    s.Person(bob, (p: any) => p.mentees((a: any) => a.insert((x: any) => x.mentee(ada))));
    hold(s, [ada, bob, carol]);
    cases.set("family", [s, [ada, bob, carol]]);
  });

  s = new B.Store();
  s.register(...ENROLLMENT, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const fall = s.Term((t: any) => t.code("2026-FA").starts("2026-09-01"));
    const cs101 = s.Course((c: any) => c.code("CS101"));
    const mia = s.Student((st: any) => (
      st.name("Mia")
        .enrollments((a: any) => a.insert((x: any) => x.course(cs101).term(fall).credits(4n).score(3.75).audit(false)))
        .enrollments((a: any) => a.insert((x: any) => x.course((c: any) => c.code("MA201")).term(fall).credits(3n).score(-0.0)))));
    const noah = s.Student((st: any) => st.name("Noah").enrollments((a: any) => a.insert((x: any) => x.course(cs101).term(fall).audit(true))));
    hold(s, [fall, cs101, mia, noah]);
    cases.set("enrollment", [s, [fall, cs101, mia, noah]]);
  });

  s = new B.Store();
  s.register(...YAML_STRINGS, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const tricky = ["yes", "No", "on", "OFF", "y", "true", "null", "~", "", "010", "0o17", "0x1F", "1e3", "1_000", "1:30",
      "2026-09-01", ".inf", ".nan", "NaN", "Infinity", "-0.0", "+1", " lead", "trail ", "a: b", "- dash",
      "#hash", "x #y", '"dq"', "'sq'", "@at", "`tick", "%pct", "!bang", "&amp", "*star", "|", ">", "{}", "[]",
      ",", "?", "<<", "---", "...", "a\nb", "\t", "\x00", "\x07\x7f\x9b", "﻿bom", "a\x85b", "a b",
      "日本語 🚀", "word ".repeat(30)];
    const notebook = s.Notebook((n: any) => n.title("tricky"));
    const notes: unknown[] = [];
    tricky.forEach((value, page) => {
      const note = s.Note((n: any) => n.text(value));
      notes.push(note);
      s.Notebook(notebook, (n: any) => n.notes((a: any) => a.insert((x: any) => x.note(note).page(BigInt(page)))));
    });
    hold(s, [notebook, ...notes]);
    cases.set("yaml_strings", [s, [notebook, ...notes]]);
  });

  s = new B.Store();
  s.register(...EMBEDDED, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const deck = s.Deck((d: any) => d.title("contacts"));
    const cards = [
      s.Card((c: any) => c.name("Ann").home((p: any) => p.as_object((r: any) => r.number("+1 555 0100").label("home").extensions(
        [(x: any) => x.as_scalar("12")]))).reach((p: any) => p.as_value((a: any) => a.as_union((u: any) => u.email(
        (r: any) => r.address("ann@example.com"))))).ident((p: any) => p.as_value((a: any) => a.as_union((u: any) => u.number(7n))))),
      s.Card((c: any) => c.name("Bo").reach((p: any) => p.as_value((a: any) => a.as_union((u: any) => u.phone(
        (r: any) => r.number("+44 20 7946 0000"))))).ident((p: any) => p.as_value((a: any) => a.as_union((u: any) => u.code("B-2"))))
        .meta((p: any) => p.as_value((a: any) => a.as_intersection((i: any) => i.stamp((r: any) => r.updated("2026-09-29")).audit(
          (r: any) => r.updated("2026-09-29").by("ann")))))),
      s.Card((c: any) => c.name("Cy")),
    ];
    for (const card of cards) s.Deck(deck, (d: any) => d.cards((a: any) => a.insert((x: any) => x.card(card))));
    hold(s, [deck, ...cards]);
    cases.set("embedded", [s, [deck, ...cards]]);
  });

  s = new B.Store();
  s.register(...LISTS, ...ROOTED);
  s.transaction(() => { // the case's data, one transaction
    const board = s.Board((r: any) => r
      .name("rack")
      .tags([(x: any) => x.as_scalar(""), (x: any) => x.as_scalar("日本語 🚀"), (x: any) => x.as_scalar("a")])
      .blobs([(x: any) => x.as_scalar(new Uint8Array()), (x: any) => x.as_scalar(new Uint8Array([0, 255]))])
      .grid([
        (x: any) => x.as_container([(y: any) => y.as_scalar(1n), (y: any) => y.as_scalar(-(2n ** 70n))]),
        (x: any) => x.as_container([]),
        (x: any) => x.as_container([(y: any) => y.as_scalar(0n)]),
      ])
      .readings([
        (x: any) => x.as_union((u: any) => u.value(-0.0)),
        (x: any) => x.as_union((u: any) => u.note("off")),
        (x: any) => x.as_union((u: any) => u.value(Infinity)),
      ])
      .sockets([
        (x: any) => x.as_object((o: any) => o.name("in").pins([(y: any) => y.as_scalar("1"), (y: any) => y.as_scalar("2")])),
        (x: any) => x.as_object((o: any) => o.name("out")),
      ])
      .banks([
        (x: any) => x.as_object((b: any) => b),
        (x: any) => x.as_object((b: any) => b.sockets([
          (y: any) => y.as_object((o: any) => o.name("spare").pins([(z: any) => z.as_scalar("9")]))])),
      ])
      .matrix(new Map<unknown, unknown>([[[2n, 1n], (x: any) => x.as_scalar(0n)], [[1n, 1n], (x: any) => x.as_scalar(1n)],
        [[1n, 2n], (x: any) => x.as_scalar(0n)], [[2n, 2n], (x: any) => x.as_scalar(1n)]]))
      .cells(new Map<unknown, unknown>([[5n, (x: any) => x.as_scalar(6n)], [6n, (x: any) => x.as_scalar(7n)],
        [0n, (x: any) => x.as_scalar(0n)]]))
      .attrs(new Map<unknown, unknown>([["gain", (x: any) => x.as_scalar(1.5)], ["", (x: any) => x.as_scalar(-0.0)]]))
      .weights(new Map<unknown, unknown>([[0.5, (x: any) => x.as_scalar("half")], [-2.5, (x: any) => x.as_scalar("neg")]])));
    hold(s, [board]);
    cases.set("lists", [s, [board]]);
  });

  s = new B.Store();
  s.transaction(Parametrics.install);
  s.register(...ADDRESS_BOOK, ...FAMILY, ...EMBEDDED, ...LISTS);
  s.transaction(module);
  s.transaction(patterns);
  s.register(...ROOTED);
  s.transaction(() => { // the case's data, none but its root's
    hold(s, []);
  });
  cases.set("module", [s, []]);
  return cases;
}

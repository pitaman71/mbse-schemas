"""The conformance corpus: the same cases, built statement for statement in every implementation.

`build()` returns `{case: (store, objects)}`: each case built in a store of its own, its schemas and its data, written as
the store's snapshot, two transactions ([CAP-127: snapshots made of transactions](mbse:mbse-basis/docs/capabilities/CAP-127.md)); `objects` holds the case's data, as
visitors of the transaction that built it, refused once it ends (CAP-315). Each implementation writes its snapshots to `conformance/<implementation>/<case>.json` and `.yaml`, and checks
them against every other implementation's files (see the CONF test suite). Keep this module and
`typescript5/src/Conformance/Corpus.ts` in lockstep: same schemas, same names, same values, same order of statements.
"""

from __future__ import annotations

import math

from mbse.Schemas.Framework import Builders as B, Parametrics, Schemas as S

CASES = ["address_book", "scalars", "family", "enrollment", "yaml_strings", "embedded", "lists", "module"]

def _hold(s, objects):
    """The case's root, `Corpus.Root`'s singleton `corpus`, holding its data: a store's snapshot holds what
    its singletons reach."""

    def hold(adjacency):
        for item in objects:
            adjacency.insert(lambda e, item=item: e.item(item))
        return adjacency

    s.Corpus.Root(s.singleton("corpus"), lambda r: r.holds(hold))


# --- Schemas, each group the globals that this module declares and a case's store registers ([CAP-348: schemas and other singletons built by fluent callbacks in global constructors](mbse:mbse-basis/docs/capabilities/CAP-348.md)), but the
# module case's own, each a module-scope install ([CAP-115: schemas defined by idempotent installs](mbse:mbse-basis/docs/capabilities/CAP-115.md)) ---

# Corpus.Root, the case's root, a singleton holding its data: a store's snapshot holds what its singletons reach. Every
# case registers it, and each case's store holds an instance of its own. The schema declares its singleton, `corpus`,
# rather than `Create`: the CONF suite and the portability check tell the root from the case's data by its schema's
# `singleton`, which a singleton that `Create` declares leaves unset ([CAP-349: a schema or another singleton named on the wire by its creator](mbse:mbse-basis/docs/capabilities/CAP-349.md)).
CorpusHolds = S.OfRelation.Create("Corpus.Holds", lambda r: r.links([lambda t: t.name("corpus"), lambda t: t.name("item")]))
CorpusRoot = S.OfObject.Create("Corpus.Root", lambda o: o.ref(True).singleton("corpus").adjacencies({
    "holds": lambda a: a.relation([CorpusHolds]).me("corpus")}))
ROOTED = (CorpusHolds, CorpusRoot)

Contact = S.OfObject.Create("Contact", lambda o: o.ref(True).properties({
    "given_name": S.OfStr, "family_name": S.OfStr, "birth_date": S.OfStr,
}).adjacencies({
    "addresses": lambda a: a.relation([ContactAddresses]).me("contact"),
    "phones": lambda a: a.relation([ContactPhones]).me("contact"),
}))
Address = S.OfObject.Create("Address", lambda o: o.ref(True).properties({
    "street1": S.OfStr, "locality": S.OfStr, "postal_code": S.OfStr, "country_code": S.OfStr,
}).adjacencies({"contacts": lambda a: a.relation([ContactAddresses]).me("address")}))
Phone = S.OfObject.Create("Phone", lambda o: o.ref(True).properties({"number": S.OfStr}).adjacencies({
    "contacts": lambda a: a.relation([ContactPhones]).me("phone")}))
ContactAddresses = S.OfRelation.Create("ContactAddresses", lambda r: r.links([
    lambda t: t.name("contact"), lambda t: t.name("address")]).properties({"label": S.OfStr}))
ContactPhones = S.OfRelation.Create("ContactPhones", lambda r: r.links([
    lambda t: t.name("contact"), lambda t: t.name("phone")]).properties({"label": S.OfStr}))
ADDRESS_BOOK = (Contact, Address, Phone, ContactAddresses, ContactPhones)

Bag = S.OfObject.Create("Bag", lambda o: o.ref(True).properties({"name": S.OfStr}).adjacencies({
    "items": lambda a: a.relation([Holds]).me("bag")}))
Sample = S.OfObject.Create("Sample", lambda o: o.ref(True).properties({
    "label": S.OfStr, "payload": S.OfBytes, "count": S.OfInt, "ratio": S.OfFloat, "flag": S.OfBool,
}).adjacencies({"bags": lambda a: a.relation([Holds]).me("item")}))
Holds = S.OfRelation.Create("Holds", lambda r: r.links([lambda t: t.name("bag"), lambda t: t.name("item")]).properties({
    "slot": S.OfInt}).uniques(["bag", "slot"]))
SCALARS = (Bag, Sample, Holds)

Person = S.OfObject.Create("Person", lambda o: o.ref(True).properties({"given_name": S.OfStr, "birth_date": S.OfStr}).adjacencies({
    "children": lambda a: a.relation([Parentage]).me("parent"),
    "parents": lambda a: a.relation([Parentage]).me("child"),
    "mentees": lambda a: a.relation([Mentorship]).me("mentor"),
    "mentors": lambda a: a.relation([Mentorship]).me("mentee"),
}))
Parentage = S.OfRelation.Create("Parentage", lambda r: r.links([lambda t: t.name("parent"), lambda t: t.name("child")]).properties({
    "kind": S.OfStr}))
Mentorship = S.OfRelation.Create("Mentorship", lambda r: r.links([lambda t: t.name("mentor"), lambda t: t.name("mentee")]))
FAMILY = (Person, Parentage, Mentorship)

Student = S.OfObject.Create("Student", lambda o: o.ref(True).properties({"name": S.OfStr}).adjacencies({
    "enrollments": lambda a: a.relation([Enrollment]).me("student")}))
Course = S.OfObject.Create("Course", lambda o: o.ref(True).properties({"code": S.OfStr}).adjacencies({
    "enrollments": lambda a: a.relation([Enrollment]).me("course")}))
Term = S.OfObject.Create("Term", lambda o: o.ref(True).properties({"code": S.OfStr, "starts": S.OfStr}).adjacencies({
    "enrollments": lambda a: a.relation([Enrollment]).me("term")}))
Enrollment = S.OfRelation.Create("Enrollment", lambda r: r.links([
    lambda t: t.name("student"), lambda t: t.name("course"), lambda t: t.name("term"),
]).properties({"credits": S.OfInt, "score": S.OfFloat, "audit": S.OfBool}))
ENROLLMENT = (Student, Course, Term, Enrollment)

Notebook = S.OfObject.Create("Notebook", lambda o: o.ref(True).properties({"title": S.OfStr}).adjacencies({
    "notes": lambda a: a.relation([Pages]).me("notebook")}))
Note = S.OfObject.Create("Note", lambda o: o.ref(True).properties({"text": S.OfStr}).adjacencies({
    "notebooks": lambda a: a.relation([Pages]).me("note")}))
Pages = S.OfRelation.Create("Pages", lambda r: r.links([lambda t: t.name("notebook"), lambda t: t.name("note")]).properties({
    "page": S.OfInt}))
YAML_STRINGS = (Notebook, Note, Pages)

# Value objects (one with a container of its own), union values of objects and of scalars, and an intersection value;
# a schema with no name of its own is built by its builder, with no store.
CardPhone = S.OfObject.Create("CardPhone", lambda o: o.properties({
    "number": S.OfStr, "label": S.OfStr,
    "extensions": B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create(),
}))
Card = S.OfObject.Create("Card", lambda o: o.ref(True).properties({
    "name": S.OfStr,
    "home": CardPhone,
    "reach": B.OfUnion.Builder().branches([
        lambda t: t.name("phone").schema([CardPhone]),
        lambda t: t.name("email").schema([B.OfObject.Builder().properties({"address": S.OfStr}).create()]),
    ]).create(),
    "ident": B.OfUnion.Builder().branches([
        lambda t: t.name("number").schema([S.OfInt]),
        lambda t: t.name("code").schema([S.OfStr]),
    ]).create(),
    "meta": B.OfIntersection.Builder().parts([
        lambda t: t.name("stamp").schema([B.OfObject.Builder().properties({"updated": S.OfStr}).create()]),
        lambda t: t.name("audit").schema([B.OfObject.Builder().properties({"by": S.OfStr, "updated": S.OfStr}).create()]),
    ]).create(),
}).adjacencies({"decks": lambda a: a.relation([Holding]).me("card")}))
Holding = S.OfRelation.Create("Holding", lambda r: r.links([lambda t: t.name("deck"), lambda t: t.name("card")]))
Deck = S.OfObject.Create("Deck", lambda o: o.ref(True).properties({"title": S.OfStr}).adjacencies({
    "cards": lambda a: a.relation([Holding]).me("deck")}))
EMBEDDED = (CardPhone, Card, Holding, Deck)


# Containers, dense by position: of scalars, of containers, of union values and of value objects, which hold containers
# of their own; a tensor by a pair of ints, sparse by an int, a dict by text, and entries by a float.
Socket = S.OfObject.Create("Socket", lambda o: o.properties({
    "name": S.OfStr, "pins": B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create()}))
Board = S.OfObject.Create("Board", lambda o: o.ref(True).properties({
    "name": S.OfStr,
    "tags": B.OfContainer.Builder().index([S.OfInt]).element([S.OfStr]).create(),
    "blobs": B.OfContainer.Builder().index([S.OfInt]).element([S.OfBytes]).create(),
    "grid": B.OfContainer.Builder().index([S.OfInt]).element([
        B.OfContainer.Builder().index([S.OfInt]).element([S.OfInt]).create()]).create(),
    "readings": B.OfContainer.Builder().index([S.OfInt]).element([B.OfUnion.Builder().branches([
        lambda t: t.name("value").schema([S.OfFloat]), lambda t: t.name("note").schema([S.OfStr])]).create()]).create(),
    "sockets": B.OfContainer.Builder().index([S.OfInt]).element([Socket]).create(),
    "banks": B.OfContainer.Builder().index([S.OfInt]).element([B.OfObject.Builder().properties({
        "sockets": B.OfContainer.Builder().index([S.OfInt]).element([Socket]).create()}).create()]).create(),
    "matrix": B.OfContainer.Builder().index([B.OfObject.Builder().properties({
        "r": S.OfInt, "c": S.OfInt}).create()]).element([S.OfInt]).create(),
    "cells": B.OfContainer.Builder().index([S.OfInt]).element([S.OfInt]).layout("sparse").create(),
    "attrs": B.OfContainer.Builder().index([S.OfStr]).element([S.OfFloat]).create(),
    "weights": B.OfContainer.Builder().index([S.OfFloat]).element([S.OfStr]).create(),
}))
LISTS = (Socket, Board)


def module(txn):
    """The corpus's own schemas as data, beside the address book's, the family's, the embedded values' and the lists':
    parametric schemas, each declaring its set of parameters (Parametrics, installed before), a flat union and a flat
    intersection. It is an install, not globals: a schema's set of parameters is an object of the store's
    `Parametrics.OfParameters`, which a global's spec, run with no store, cannot build."""
    S = txn.Schemas
    return txn.uid("corpus.module/1").mutations([lambda mu: mu.upsert(lambda u: u.exists([lambda p: p
        .symbols({"Grid": S.OfObject, "Tricky": S.OfObject, "Choice": S.OfUnion, "Marked": S.OfIntersection})
        .spec([
            lambda _: _.Grid.name("Grid").parameters([txn.Parametrics.OfParameters(lambda ps: ps.parameters({
                "n": lambda d: d.parameter(lambda p: p.description("Its side").for_value([S.OfInt])),
                "x": lambda d: d.parameter(lambda p: p.for_value([S.OfInt])),
            }))]).properties({"mask": S.OfInt, "cells": S.OfContainer(lambda c: c.index([S.OfInt]).element([S.OfInt]))}),
            lambda _: _.Tricky.name("Tricky").parameters([txn.Parametrics.OfParameters(lambda ps: ps.parameters({
                "a": lambda d: d.parameter(lambda p: p.for_value([S.OfInt])),
                "b": lambda d: d.parameter(lambda p: p.for_value([S.OfStr])),
                "c": lambda d: d.parameter(lambda p: p.for_object([_.Grid])),
                "d": lambda d: d.parameter(lambda p: p.for_object([_.Tricky])),
            }))]),
            lambda _: _.Choice.name("Choice").flat(True).branches([
                lambda t: t.name("n").schema([S.OfInt]), lambda t: t.name("s").schema([S.OfStr])]),
            lambda _: _.Marked.name("Marked").flat(True).parts([
                lambda t: t.name("when").schema([S.OfObject(lambda o: o.properties({"at": S.OfInt}))]),
                lambda t: t.name("who").schema([S.OfObject(lambda o: o.properties({"by": S.OfStr}))]),
            ]),
        ])]))])


def patterns(txn):
    """A pattern over the address book's schemas, with a variable, a constraint and a spec, and a collector of it with
    an expression: recorded once the schemas it names are registered. It is an install, not globals: a pattern and a
    collector have no `Create`, and the pattern's set of parameters is an object of the store's
    `Parametrics.OfParameters`."""
    S = txn.Schemas
    return txn.uid("corpus.patterns/1").mutations([lambda mu: mu.upsert(lambda u: u.exists([lambda p: p
        .symbols({"Lives": S.OfPattern, "Homes": S.OfCollector})
        .spec([
            lambda _: _.Lives.name("Lives").description("Who lives where").symbols([
                lambda t: t.name("who").schema([txn.Contact]),
                lambda t: t.name("where").schema([txn.Address]).description("A home"),
            ]).variables([
                lambda t: t.name("since").schema([S.OfStr]),
            ]).requires([
                lambda c: c.description("lived there since").result([S.OfBool]),
            ]).parameters([txn.Parametrics.OfParameters(lambda ps: ps.parameters({
                "era": lambda d: d.parameter(lambda p: p.for_value([S.OfStr])),
            }))]).spec([
                lambda _: _.who.addresses({"home": _.where}),
                lambda _: _.where.locality("London"),
            ]),
            lambda _: _.Homes.name("Homes").pattern([_.Lives]).symbols(["where"]).commutative(True).associative(True)
            .suffixes({"current": "_here", "next": "_there"})
            .computes([S.OfExpression(lambda e: e.pattern([_.Lives]).result([S.OfInt]))]),
        ])]))])


# --- The cases ---


def build():
    """The corpus: each case's store, and the data built in it."""
    cases = {}

    s = B.Store()
    s.register(*ADDRESS_BOOK, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        home = s.Address(lambda a: a.street1("10 Downing Street").locality("London").postal_code("SW1A 2AA").country_code("GB"))
        alice = s.Contact(lambda c: (
            c.given_name("Alice").family_name("Liddell").birth_date("1852-05-04")
            .addresses(lambda a: a.insert(lambda x: x.address(home).label("home")))
            .phones(lambda a: a.insert(lambda x: x.phone(lambda p: p.number("+447700900123")).label("mobile")))
            .phones(lambda a: a.insert(lambda x: x.phone(lambda p: p.number("+14155550100")).label("work")))))
        bob = s.Contact(lambda c: c.given_name("Bob").addresses(lambda a: a.insert(lambda x: x.address(home).label("home"))))
        _hold(s, [home, alice, bob])
        cases["address_book"] = (s, [home, alice, bob])

    s = B.Store()
    s.register(*SCALARS, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        samples = [
            dict(label="", payload=b"", count=0, ratio=0.0, flag=False),
            dict(label="日本語 🚀", payload=bytes(range(256)), count=2**100, ratio=-0.0, flag=True),
            dict(label='\x00\x1f\x7f "q" \\ \n\t\r', payload=b"\x00", count=-(2**70), ratio=5e-324),
            dict(label="non-finite", ratio=math.nan),
            dict(label="+inf", ratio=math.inf),
            dict(label="-inf", ratio=-math.inf),
            dict(label="big", ratio=1e16, count=2**63),
            dict(label="small", ratio=0.1),
            dict(label="max", ratio=1e308),
            dict(label="two", ratio=2.0),
        ]
        bag = s.Bag(lambda b: b.name("edges"))
        items = []
        for slot, values in enumerate(samples):
            item = s.Sample(lambda b, values=values: [getattr(b, name)(value) for name, value in values.items()])
            items.append(item)
            s.Bag(bag, lambda b, item=item, slot=slot: b.items(lambda a: a.insert(lambda x: x.item(item).slot(slot))))
        _hold(s, [bag, *items])
        cases["scalars"] = (s, [bag, *items])

    s = B.Store()
    s.register(*FAMILY, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        ada = s.Person(lambda p: p.given_name("Ada").birth_date("1815-12-10"))
        bob = s.Person(lambda p: p.given_name("Bob").parents(lambda a: a.insert(lambda x: x.parent(ada).kind("biological"))))
        carol = s.Person(lambda p: p.given_name("Carol").children(lambda a: a.insert(
            lambda x: x.child(lambda y: y.given_name("Dan").birth_date("2001-02-03")).kind("adoptive"))))
        s.Person(ada, lambda p: p.mentees(lambda a: a.insert(lambda x: x.mentee(bob))))
        s.Person(carol, lambda p: p.mentees(lambda a: a.insert(lambda x: x.mentee(carol))))
        s.Person(bob, lambda p: p.mentees(lambda a: a.insert(lambda x: x.mentee(ada))))
        _hold(s, [ada, bob, carol])
        cases["family"] = (s, [ada, bob, carol])

    s = B.Store()
    s.register(*ENROLLMENT, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        fall = s.Term(lambda t: t.code("2026-FA").starts("2026-09-01"))
        cs101 = s.Course(lambda c: c.code("CS101"))
        mia = s.Student(lambda st: (
            st.name("Mia")
            .enrollments(lambda a: a.insert(lambda x: x.course(cs101).term(fall).credits(4).score(3.75).audit(False)))
            .enrollments(lambda a: a.insert(lambda x: x.course(lambda c: c.code("MA201")).term(fall).credits(3).score(-0.0)))))
        noah = s.Student(lambda st: st.name("Noah").enrollments(lambda a: a.insert(lambda x: x.course(cs101).term(fall).audit(True))))
        _hold(s, [fall, cs101, mia, noah])
        cases["enrollment"] = (s, [fall, cs101, mia, noah])

    s = B.Store()
    s.register(*YAML_STRINGS, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        tricky = ["yes", "No", "on", "OFF", "y", "true", "null", "~", "", "010", "0o17", "0x1F", "1e3", "1_000", "1:30",
                  "2026-09-01", ".inf", ".nan", "NaN", "Infinity", "-0.0", "+1", " lead", "trail ", "a: b", "- dash",
                  "#hash", "x #y", '"dq"', "'sq'", "@at", "`tick", "%pct", "!bang", "&amp", "*star", "|", ">", "{}", "[]",
                  ",", "?", "<<", "---", "...", "a\nb", "\t", "\x00", "\x07\x7f\x9b", "﻿bom", "a\x85b", "a b",
                  "日本語 🚀", "word " * 30]
        notebook = s.Notebook(lambda n: n.title("tricky"))
        notes = []
        for page, value in enumerate(tricky):
            note = s.Note(lambda n, value=value: n.text(value))
            notes.append(note)
            s.Notebook(notebook, lambda n, note=note, page=page: n.notes(lambda a: a.insert(lambda x: x.note(note).page(page))))
        _hold(s, [notebook, *notes])
        cases["yaml_strings"] = (s, [notebook, *notes])

    s = B.Store()
    s.register(*EMBEDDED, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        deck = s.Deck(lambda d: d.title("contacts"))
        cards = [
            s.Card(lambda c: c.name("Ann").home(lambda p: p.as_object(lambda r: r.number("+1 555 0100").label("home").extensions(
                [lambda x: x.as_scalar("12")]))).reach(lambda p: p.as_value(lambda a: a.as_union(lambda u: u.email(
                    lambda r: r.address("ann@example.com"))))).ident(lambda p: p.as_value(lambda a: a.as_union(lambda u: u.number(7))))),
            s.Card(lambda c: c.name("Bo").reach(lambda p: p.as_value(lambda a: a.as_union(lambda u: u.phone(
                lambda r: r.number("+44 20 7946 0000"))))).ident(lambda p: p.as_value(lambda a: a.as_union(lambda u: u.code("B-2"))))
                .meta(lambda p: p.as_value(lambda a: a.as_intersection(lambda i: i.stamp(lambda r: r.updated("2026-09-29")).audit(
                    lambda r: r.updated("2026-09-29").by("ann")))))),
            s.Card(lambda c: c.name("Cy")),
        ]
        for card in cards:
            s.Deck(deck, lambda d, card=card: d.cards(lambda a: a.insert(lambda x: x.card(card))))
        _hold(s, [deck, *cards])
        cases["embedded"] = (s, [deck, *cards])

    s = B.Store()
    s.register(*LISTS, *ROOTED)
    with s.transaction():  # the case's data, one transaction
        board = s.Board(lambda r: r
            .name("rack")
            .tags([lambda x: x.as_scalar(""), lambda x: x.as_scalar("日本語 🚀"), lambda x: x.as_scalar("a")])
            .blobs([lambda x: x.as_scalar(b""), lambda x: x.as_scalar(b"\x00\xff")])
            .grid([
                lambda x: x.as_container([lambda y: y.as_scalar(1), lambda y: y.as_scalar(-(2**70))]),
                lambda x: x.as_container([]),
                lambda x: x.as_container([lambda y: y.as_scalar(0)]),
            ])
            .readings([
                lambda x: x.as_union(lambda u: u.value(-0.0)),
                lambda x: x.as_union(lambda u: u.note("off")),
                lambda x: x.as_union(lambda u: u.value(math.inf)),
            ])
            .sockets([
                lambda x: x.as_object(lambda o: o.name("in").pins([lambda y: y.as_scalar("1"), lambda y: y.as_scalar("2")])),
                lambda x: x.as_object(lambda o: o.name("out")),
            ])
            .banks([
                lambda x: x.as_object(lambda b: b),
                lambda x: x.as_object(lambda b: b.sockets([
                    lambda y: y.as_object(lambda o: o.name("spare").pins([lambda z: z.as_scalar("9")]))])),
            ])
            .matrix({(2, 1): lambda x: x.as_scalar(0), (1, 1): lambda x: x.as_scalar(1), (1, 2): lambda x: x.as_scalar(0),
                     (2, 2): lambda x: x.as_scalar(1)})
            .cells({5: lambda x: x.as_scalar(6), 6: lambda x: x.as_scalar(7), 0: lambda x: x.as_scalar(0)})
            .attrs({"gain": lambda x: x.as_scalar(1.5), "": lambda x: x.as_scalar(-0.0)})
            .weights({0.5: lambda x: x.as_scalar("half"), -2.5: lambda x: x.as_scalar("neg")}))
        _hold(s, [board])
        cases["lists"] = (s, [board])

    s = B.Store()
    s.transaction(Parametrics.install)
    s.register(*ADDRESS_BOOK, *FAMILY, *EMBEDDED, *LISTS)
    s.transaction(module)
    s.transaction(patterns)
    s.register(*ROOTED)
    with s.transaction():  # the case's data, none but its root's
        _hold(s, [])
    cases["module"] = (s, [])
    return cases

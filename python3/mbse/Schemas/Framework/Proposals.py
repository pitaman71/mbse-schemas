"""Proposals: a transaction's writes, held apart from the store they change until the transaction commits
(object identity 89, 96, 99 in [CAP-124: writes all-or-nothing in transactions](mbse:mbse-basis/docs/capabilities/CAP-124.md#decided), 100 in [CAP-149: data accessed through the store protocol](mbse:mbse-basis/docs/capabilities/CAP-149.md#decided)).

`OfStore` implements `Visitors.OfStore` over what the store holds as committed, its base: a data object's property
values, a value object's, and the entry tables of an object are copied from the base when first written, and read in
its place while the proposals are open; what they do not hold, they read through to the base. Committed, they write
what they hold into the store; aborted, they are dropped, and the store's registries are as they were when they began.
A transaction has one, and nothing makes proposals over another's: a write within a transaction that fails leaves what
it wrote until the transaction aborts, and where it is caught, the transaction commits nothing (`refused`).

The updates of schema objects that existed before the transaction began wait in its proposals too, and are applied when
it commits.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import Any

__all__ = ["OfStore"]


class OfStore:
    """A transaction's proposals for `store`, the store whose data they change, over what it holds as committed
    (`base`)."""

    def __init__(self, store: Any) -> None:
        self.base, self.store = store._committed, store
        self.values_: dict[int, tuple[Any, dict[str, Any]]] = {}  # each holder's values, by its id
        self.entries_: dict[int, tuple[Any, dict[Hashable, dict[Hashable, Any]]]] = {}  # each holder's entry tables
        self.deferred: dict[int, Any] = {}  # each schema object's last builder, whose update waits for commit
        # the data objects its builders created, and those they wrote, by id: what Provenance records (`note`)
        # the relations a removal of which removed nothing, by id: what a writer whose view was stale sends (CAP-293)
        self.missed: set[int] = set()
        self.created: dict[int, Any] = {}
        self.written: dict[int, Any] = {}
        self.expression: Any = None  # the transaction's expression, where it has one: its record's data (Provenance)
        self.uid: str | None = None  # the transaction's uid, once asked for (`Provenance._uid`)
        self.writes = 0  # how many writes it holds: whether a write that failed left any (`Proxies.OfStore._joined`)
        # a write within it that failed, having written, and was caught: what its commit raises, committing nothing
        self.refused: BaseException | None = None
        # the schema objects held when the transaction began, numbered below it: those its updates of wait for its commit
        self.existing: int = store._existing()
        self.saved = store._saved()  # the store's registries, restored where the proposals are aborted
        self.pending = (len(store._unowned), len(store._orphaned))  # the ownership to settle, as it was

    # --- Visitors.OfStore: the store's schemas, read through ---

    def schema(self, name: str) -> Any:
        return self.store.schema(name)

    def registered(self, name: str) -> Any:
        return self.store.registered(name)

    def name_of(self, schema: Any) -> str:
        return self.store.name_of(schema)

    def names(self) -> Iterable[str]:
        return self.store.names()

    def builder(self, name: str, instance: Any = None) -> Any:
        return self.store.builder(name, instance)

    def framework(self, schema: Any) -> bool:
        return self.store.framework(schema)

    def member(self, instance: Any, name: str) -> Any:
        return self.store.member(instance, name)

    def singleton(self, name: str) -> Any:
        return self.store.singleton(name)

    def extent(self, name: str) -> Iterable[Any]:
        return self.store.extent(name)

    # --- Visitors.OfStore: data ---

    def values(self, holder: Any, write: bool = False) -> dict[str, Any]:
        """A data object's or a value object's property values as the proposals have them: to write, their copy, made
        the first time from the base's."""
        if write:
            self.store._written()
        held = self.values_.get(id(holder))
        if held is not None:
            return held[1]
        below = self.base.values(holder)
        if not write:
            return below
        copied = self.values_[id(holder)] = (holder, dict(below))
        return copied[1]

    def entries(self, holder: Any, write: bool = False) -> dict[Hashable, dict[Hashable, Any]]:
        """The entry tables of an object as the proposals have them: to write, their copy, made the first time from the
        base's."""
        if write:
            self.store._written()
        held = self.entries_.get(id(holder))
        if held is not None:
            return held[1]
        below = self.base.entries(holder)
        if not write:
            return below
        copied = self.entries_[id(holder)] = (holder, {key: dict(table) for key, table in below.items()})
        return copied[1]

    def note(self, target: Any, created: bool) -> None:
        """Notes a data object a builder created, or wrote (Provenance); not one a snapshot being read restores, whose
        records it restores with it."""
        if not self.store._restoring:
            (self.created if created else self.written)[id(target)] = target

    def refuse(self, error: BaseException) -> None:
        """Notes a write within the transaction that failed, having written, so that its commit raises the first such
        error, committing nothing, where a caller caught it."""
        if self.refused is None:
            self.refused = error

    # --- Ending ---

    def commit(self) -> None:
        """Writes what the proposals hold into the store, the updates of schema objects that waited first; where one of
        those is refused, nothing is written, and the store's registries are as they were."""
        try:
            with self.store._expression():  # its commit
                self.store._commit_schemas(self)
        except BaseException:
            self.store._restore(self.saved)
            raise
        for holder, values in self.values_.values():
            into = self.base.values(holder, True)
            into.clear()
            into.update(values)
        for holder, tables in self.entries_.values():
            into = self.base.entries(holder, True)
            into.clear()
            into.update(tables)

    def abort(self) -> None:
        """Drops what the proposals hold: the store's registries, and the ownership left to settle, as they were when
        they began."""
        self.store._restore(self.saved)
        del self.store._unowned[self.pending[0]:]
        del self.store._orphaned[self.pending[1]:]

"""Typed access to one row's mapped fields, for report-type record builders.

Column-level facts (day-first dates, 0-1 percentages) are worked out once per file and
shared by every row. Parse errors become RowError, which rejects just that row.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import cache
from typing import TypeVar

from app.processing.extract import Cell, RawTable
from app.processing.normalize import detect_dayfirst, detect_fraction, parse_date, parse_percent

T = TypeVar("T")


class RowError(Exception):
    """The row cannot be used; the message is stored as the rejection reason."""


class Columns:
    def __init__(self, table: RawTable, mapping: dict[str, str]):
        self.table, self.mapping = table, mapping
        self.index = {h: i for i, h in enumerate(table.headers)}
        self.dayfirst = cache(self._dayfirst)
        self.fraction = cache(self._fraction)

    def values(self, name: str) -> list[Cell]:
        header = self.mapping.get(name)
        if header is None:
            return []
        i = self.index[header]
        return [cells[i] for _, cells in self.table.rows]

    def _dayfirst(self, name: str) -> bool:
        return detect_dayfirst(self.values(name))

    def _fraction(self, name: str) -> bool:
        return detect_fraction(self.values(name))


class Row:
    def __init__(self, cells: list[Cell], columns: Columns):
        self._cells, self._columns = cells, columns

    def mapped(self, name: str) -> bool:
        return name in self._columns.mapping

    def raw(self, name: str) -> Cell:
        header = self._columns.mapping.get(name)
        return self._cells[self._columns.index[header]] if header else None

    def get(self, name: str, parse: Callable[[Cell], T | None], required: bool = False) -> T | None:
        try:
            value = parse(self.raw(name))
        except ValueError as exc:
            raise RowError(f'Column "{self._columns.mapping[name]}": {exc}.') from exc
        if value is None and required:
            raise RowError(f'Column "{self._columns.mapping.get(name, name)}" is empty.')
        return value

    def require(self, name: str, parse: Callable[[Cell], T | None]) -> T:
        value = self.get(name, parse, required=True)
        assert value is not None
        return value

    def date_parser(self, name: str) -> Callable[[Cell], date | None]:
        dayfirst = self._columns.dayfirst(name)
        return lambda v: parse_date(v, dayfirst)

    def percent_parser(self, name: str) -> Callable[[Cell], Decimal | None]:
        fraction = self._columns.fraction(name)
        return lambda v: parse_percent(v, fraction)

"""Turn raw cell values into typed values. Parsers raise ValueError with a readable reason."""

import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from dateutil import parser as date_parser

from app.processing.extract import Cell

_CURRENCY = re.compile(r"(?i)\b(usd|eur|gbp|php|jpy|aud|cad|chf|inr|sgd)\b|[$€£¥₱₹]")
_NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$")
_EXCEL_EPOCH = date(1899, 12, 30)
MAX_ABS_AMOUNT = Decimal("1e15")


def text(value: Cell) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # Excel stores IDs like 1001 as 1001.0
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    result = str(value).strip()
    return result or None


def label_key(value: str) -> str:
    """Lowercase, punctuation and separators to single spaces: 'In-Progress' -> 'in progress'."""
    if value.strip() in {"✓", "✔"}:
        return value.strip()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", value.lower()).split())


def parse_label[K: str](
    value: Cell, vocabulary: Mapping[K, tuple[str, ...]], what: str
) -> K | None:
    raw = text(value)
    if raw is None:
        return None
    key = label_key(raw)
    for canonical, labels in vocabulary.items():
        if key in labels:
            return canonical
    raise ValueError(f"'{raw}' is not a known {what}")


def parse_number(value: Cell) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, date):
        raise ValueError(f"'{value}' is not a number")
    if isinstance(value, int | float):
        return Decimal(str(value))
    raw = value.strip()
    s = _CURRENCY.sub("", raw).replace(" ", "").replace(" ", "").replace("'", "")
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    if s.endswith("-"):
        negative, s = True, s[:-1]
    if s.startswith("-"):
        negative, s = not negative, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    s = _CURRENCY.sub("", s)  # symbol inside the sign: -$1,000
    if not re.fullmatch(r"\d[\d.,]*|[.,]\d+", s):
        raise ValueError(f"'{raw}' is not a number")
    s = _normalize_separators(s, raw)
    try:
        number = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"'{raw}' is not a number") from exc
    return -number if negative else number


def _normalize_separators(s: str, raw: str) -> str:
    if "," in s and "." in s:
        decimal_sep = "," if s.rfind(",") > s.rfind(".") else "."
        thousands_sep = "." if decimal_sep == "," else ","
        s = s.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif "," in s:
        # 1,234 / 1,234,567 are thousands; 12,5 is a decimal comma.
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif s.count(".") > 1:
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            raise ValueError(f"'{raw}' is not a number")
        s = s.replace(".", "")
    if s.count(".") > 1:
        raise ValueError(f"'{raw}' is not a number")
    return s


def detect_dayfirst(values: list[Cell]) -> bool:
    """Day-first if any d/m/y value has a first part above 12; month-first by default."""
    for value in values:
        if isinstance(value, str) and (m := _NUMERIC_DATE.match(value.strip())):
            first, second = int(m.group(1)), int(m.group(2))
            if first > 12 >= second:
                return True
            if second > 12 >= first:
                return False
    return False


def parse_date(value: Cell, dayfirst: bool = False) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        result = value.date()
    elif isinstance(value, date):
        result = value
    elif isinstance(value, int | float):
        result = _from_number(value, str(value))
    else:
        raw = value.strip()
        if re.fullmatch(r"\d+(\.0)?", raw):
            result = _from_number(float(raw), raw)
        else:
            result = _from_text(raw, dayfirst)
    if not 1900 <= result.year <= 2100:
        raise ValueError(f"'{value}' is not a possible date")
    return result


def _from_number(number: float, raw: str) -> date:
    if 20000 <= number <= 80000:  # Excel serial day (1954-2119)
        return _EXCEL_EPOCH + timedelta(days=int(number))
    digits = str(int(number))
    if len(digits) == 8:  # 20240315
        try:
            return datetime.strptime(digits, "%Y%m%d").date()
        except ValueError:
            pass
    raise ValueError(f"'{raw}' is not a date")


def _from_text(raw: str, dayfirst: bool) -> date:
    # A date without a year ("March 3") would silently get the parser's default year.
    if not re.search(r"\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2}\b", raw):
        raise ValueError(f"'{raw}' is not a date with a year")
    try:
        if re.match(r"\d{4}-\d{2}-\d{2}", raw):
            return date.fromisoformat(raw[:10])
        # Missing day ("Jan 2024") defaults to the 1st.
        parsed: datetime = date_parser.parse(raw, dayfirst=dayfirst, default=datetime(2000, 1, 1))
        return parsed.date()
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"'{raw}' is not a date") from exc


def detect_fraction(values: list[Cell]) -> bool:
    """Percent columns stored as 0-1 fractions (Excel % format) rather than 0-100."""
    numbers = [float(v) for v in values if isinstance(v, int | float)]
    for v in values:
        if isinstance(v, str) and "%" not in v:
            try:
                parsed = parse_number(v)
            except ValueError:
                continue
            if parsed is not None:
                numbers.append(float(parsed))
    if not any(0 < n < 1 for n in numbers):
        return False
    # Mostly 0-1 values: a stray 1.5 is an invalid 150%, not proof of a 0-100 column.
    return sum(0 <= n <= 1 for n in numbers) >= 0.9 * len(numbers)


def parse_percent(value: Cell, fraction: bool = False) -> Decimal | None:
    if value is None:
        return None
    has_sign = isinstance(value, str) and "%" in value
    number = parse_number(value.replace("%", "") if isinstance(value, str) else value)
    if number is None:
        return None
    if fraction and not has_sign:
        number *= 100
    if not 0 <= number <= 100:
        raise ValueError(f"'{value}' is not a percentage between 0 and 100")
    return number


def to_json(value: Cell) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    return value

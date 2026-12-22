#!/usr/bin/env python3
"""Compare two daily Google Search Console exports. Standard-library Python 3.10+."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date
import html
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

MAX_INPUT = 12 * 1024 * 1024
MAX_CSV = 24 * 1024 * 1024
MAX_ROWS = 20000
DIMENSIONS = {"date": "days", "top pages": "pages", "top queries": "queries"}
CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]+")


@dataclass(frozen=True)
class Metrics:
    clicks: int
    impressions: int
    position: float | None

    @property
    def ctr(self) -> float | None:
        return self.clicks * 100 / self.impressions if self.impressions else None


Table = dict[str, Metrics]


@dataclass
class Period:
    days: Table
    pages: Table
    queries: Table
    filters: dict[str, str]

    @property
    def label(self) -> str:
        return f"{min(self.days)} to {max(self.days)}"

    @property
    def complete(self) -> bool:
        span = date.fromisoformat(max(self.days)) - date.fromisoformat(min(self.days))
        return len(self.days) == span.days + 1


def clean(value: str) -> str:
    return CONTROLS.sub(" ", value).strip()


def count(raw: str) -> int:
    raw = raw.strip()
    if not re.fullmatch(r"(?:[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})", raw):
        raise ValueError("use nonnegative whole numbers for clicks and impressions")
    return int(raw.replace(",", ""))


def position(raw: str) -> float | None:
    raw = raw.strip()
    if raw.lower() in ("", "-", "—", "n/a", "0"):
        return None
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]+)?", raw) or float(raw) < 1:
        raise ValueError("invalid average position")
    return float(raw)


def add_csv(payload: bytes, period: Period, seen: set[str]) -> None:
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    headers = [h.strip().lower() for h in next(reader, [])]
    if headers == ["filter", "value"]:
        if "filters" in seen:
            raise ValueError("duplicate filters table")
        seen.add("filters")
        for i, fields in enumerate(reader):
            if len(fields) != 2 or i >= 100:
                raise ValueError("unexpected filters table")
            key = clean(fields[0]).lower()
            if key not in {"date", "dates", "date range"}:
                period.filters[key] = clean(fields[1])
        return
    matches = [h for h in headers if h in DIMENSIONS]
    if not matches:
        return
    if len(matches) != 1 or len(set(headers)) != len(headers):
        raise ValueError("use one dimension per CSV and unique column names")
    key = matches[0]
    kind = DIMENSIONS[key]
    if kind in seen:
        raise ValueError(f"duplicate {kind} table")
    seen.add(kind)
    if "clicks" not in headers or "impressions" not in headers:
        raise ValueError("enable Clicks and Impressions, turn Compare off, then export each period")
    rows = getattr(period, kind)
    for record in reader:
        if not record:
            continue
        try:
            if len(record) != len(headers):
                raise ValueError("header and row have different cell counts")
            if len(rows) >= MAX_ROWS:
                raise ValueError("the table exceeds 20,000 records")
            values = dict(zip(headers, record))
            label = clean(values[key])
            if not label or label in rows or len(label) > 8192:
                raise ValueError("missing, very long or duplicate label")
            if kind == "days" and date.fromisoformat(label).isoformat() != label:
                raise ValueError("expected a YYYY-MM-DD date")
            clicks = count(values["clicks"])
            impressions = count(values["impressions"])
            if clicks > impressions:
                raise ValueError("clicks exceed impressions, check the source")
            pos = position(values.get("position", values.get("average position", "")))
            rows[label] = Metrics(clicks, impressions, pos if impressions else None)
        except ValueError as exc:
            raise ValueError(f"{kind}, line {reader.line_num}: {exc}") from exc


def read_period(path: Path) -> Period:
    if not path.is_file() or path.stat().st_size > MAX_INPUT:
        raise ValueError("supply a local ZIP or Chart.csv file up to 12 MiB")
    period = Period({}, {}, {}, {})
    seen: set[str] = set()
    if path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            total = 0
            if len(archive.infolist()) > 100:
                raise ValueError("too many ZIP entries")
            for entry in archive.infolist():
                name = entry.filename.replace("\\", "/")
                if not name.lower().endswith(".csv") or any(
                    part.startswith((".", "__MACOSX")) for part in name.split("/")
                ):
                    continue
                total += entry.file_size
                if total > MAX_CSV or entry.flag_bits & 1:
                    raise ValueError("use unencrypted CSV files totaling at most 24 MiB")
                # No extraction to disk. Read only the number of bytes advertised.
                with archive.open(entry) as file:
                    data = file.read(entry.file_size + 1)
                if len(data) != entry.file_size:
                    raise ValueError("inconsistent ZIP entry size")
                add_csv(data, period, seen)
    elif path.suffix.lower() == ".csv":
        add_csv(path.read_bytes(), period, seen)
    else:
        raise ValueError("expected a .zip or .csv file")
    if not period.days:
        raise ValueError("include the daily Chart.csv with Date, Clicks and Impressions")
    return period


def aggregate(rows: Table) -> Metrics:
    n = sum(v.clicks for v in rows.values())
    d = sum(v.impressions for v in rows.values())
    possible = d > 0 and all(v.position is not None or not v.impressions for v in rows.values())
    avg = sum((v.position or 0) * v.impressions for v in rows.values()) / d if possible else None
    return Metrics(n, d, avg)


def values(m: Metrics) -> dict:
    return dict(clicks=m.clicks, impressions=m.impressions, ctr_percent=m.ctr, position=m.position)


def click_breakdown(now: Metrics, before: Metrics) -> dict | None:
    """Exact midpoint split of change in I * CTR, displayed as whole clicks."""
    a, b = before.impressions, now.impressions
    if not a or not b:
        return None
    numerator = (b - a) * (before.clicks * b + now.clicks * a)
    denominator = 2 * a * b
    # Round half away from zero and preserve both the total and reversal symmetry.
    magnitude = (abs(numerator) + denominator // 2) // denominator
    volume = -magnitude if numerator < 0 else magnitude
    return {"from_impressions": volume, "from_ctr": now.clicks - before.clicks - volume}


def display_path(label: str) -> str:
    """Omit domain, URL params and fragments in displayed page rows only."""
    try:
        page = urlsplit(label)
    except ValueError:
        return "[invalid URL omitted]"
    if page.scheme and page.scheme.lower() not in ("http", "https"):
        return "[invalid URL omitted]"
    if page.scheme and not page.hostname:
        return "[invalid URL omitted]"
    if not page.netloc and not page.path.startswith("/"):
        return "[unrecognized URL omitted]"
    return (page.path or "/") + ("…" if page.query or page.fragment else "")


def matched(now: Table, before: Table, limit: int, *, breakdown=False, paths_only=False) -> dict:
    common = now.keys() & before.keys()
    delta = {k: now[k].clicks - before[k].clicks for k in common}
    result = {
        "matched": len(common),
        "current_only": len(now.keys() - before.keys()),
        "previous_only": len(before.keys() - now.keys()),
    }
    if paths_only:
        result["paths_only"] = True
    for direction, multiplier in (("gains", 1), ("losses", -1)):
        keys = sorted(
            (k for k, d in delta.items() if d * multiplier > 0),
            key=lambda k: (-delta[k] * multiplier, k),
        )
        result[direction] = []
        for k in keys[:limit]:
            entry = dict(label=display_path(k) if paths_only else k,
                         current=now[k].clicks, previous=before[k].clicks, change=delta[k])
            if breakdown:
                entry["click_breakdown"] = click_breakdown(now[k], before[k])
            result[direction].append(entry)
    return result


def compare(now: Period, before: Period, limit: int = 5, include_queries: bool = False,
            *, breakdown=False, paths_only=False) -> dict:
    warnings = []
    if len(now.days) != len(before.days):
        warnings.append("Unequal day counts. Review clicks per reported day alongside raw totals.")
    if min(now.days) <= max(before.days):
        warnings.append("Periods overlap or are reversed. Check file order and dates.")
    if not now.complete or not before.complete:
        warnings.append("Dates are missing or grouping is not daily. Only reported rows are used.")
    if now.filters != before.filters:
        warnings.append("Filter metadata differs or is missing in one export. Check scope.")
    result = {"warnings": warnings}
    for name, period in (("current", now), ("previous", before)):
        t = aggregate(period.days)
        result[name] = {
            "dates": period.label,
            "reported_days": len(period.days),
            "clicks_per_day": t.clicks / len(period.days),
            **values(t),
        }
    if breakdown:
        result["click_breakdown"] = click_breakdown(aggregate(now.days), aggregate(before.days))
    for dim in (("pages", "queries") if include_queries else ("pages",)):
        a, b = getattr(now, dim), getattr(before, dim)
        if a and b:
            result[dim] = matched(a, b, limit, breakdown=breakdown,
                                  paths_only=paths_only and dim == "pages")
        elif a or b:
            warnings.append(f"Only one export includes {dim}. This table is omitted.")
    return result


def cell(text: str) -> str:
    # Render untrusted labels as inline code. Internal backticks are escaped as entities.
    text = text[:179] + "…" if len(text) > 180 else text
    safe = html.escape(text, quote=False).replace("|", "&#124;").replace(chr(96), "&#96;")
    return "<code>" + safe + "</code>"


def markdown(result: dict) -> str:
    n, p = result["current"], result["previous"]
    lines = [
        "# Search performance",
        "",
        f"**{n['dates']}** compared with **{p['dates']}**",
        "",
    ]
    for note in result["warnings"]:
        lines += ["> **Check** · " + note, ""]
    lines += ["| Metric | Current | Previous | Change |", "| --- | ---: | ---: | ---: |"]
    for key, name, fmt, suffix in (
        ("clicks", "Clicks", ",", ""),
        ("impressions", "Impressions", ",", ""),
        ("ctr_percent", "CTR", ".2f", "%"),
        ("position", "Average position", ".2f", ""),
        ("clicks_per_day", "Clicks / reported day", ",.1f", ""),
    ):
        a, b = n[key], p[key]
        current = format(a, fmt) + suffix if a is not None else "—"
        previous = format(b, fmt) + suffix if b is not None else "—"
        change = "—"
        if a is not None and b is not None:
            if key == "ctr_percent":
                change = f"{a-b:+.2f} pp"
            elif key == "position":
                change = f"{a-b:+.2f}"
            elif b:
                change = f"{(a-b)*100/b:+.1f}%"
        lines.append(f"| {name} | {current} | {previous} | {change} |")
    lines += [
        "",
        "Totals use the daily chart. CTR change is in percentage points. Lower position is better.",
    ]
    split = "click_breakdown" in result
    if split:
        value = result["click_breakdown"]
        lines += ["", "## Click change by metric", ""]
        if value is not None:
            lines += [
                f"Impressions {value['from_impressions']:+,} clicks · "
                f"CTR {value['from_ctr']:+,} clicks · total {n['clicks']-p['clicks']:+,} clicks.",
            ]
        else:
            lines += ["The daily total has no impressions in at least one period."]
        lines += [
            "",
            "Each metric’s change is multiplied by the mean of the other metric. "
            "Figures are rounded to whole clicks. A dash indicates missing CTR. "
            "The calculation alone cannot establish cause.",
        ]
    for dim in ("pages", "queries"):
        if dim not in result:
            continue
        table = result[dim]
        lines += [
            "",
            f"## {dim.title()}",
            "",
            f"{table['matched']} matched · {table['current_only']} current only · "
            f"{table['previous_only']} previous only",
        ]
        if table.get("paths_only"):
            lines += ["", "Paths omit domains, query strings and fragments. Each row is one URL."]
        for direction in ("gains", "losses"):
            if not table[direction]:
                continue
            lines += [
                "",
                f"### Largest click {direction}",
                "",
                "| Item | Current | Previous | Change |" +
                (" From impressions | From CTR |" if split else ""),
                "| --- | ---: | ---: | ---: |" + (" ---: | ---: |" if split else ""),
            ]
            for row in table[direction]:
                lines.append(f"| {cell(row['label'])} | {row['current']:,} | "
                             f"{row['previous']:,} | {row['change']:+,} |")
                if split:
                    value = row["click_breakdown"]
                    lines[-1] += (" — | — |" if value is None else
                                  f" {value['from_impressions']:+,} | {value['from_ctr']:+,} |")
    return "\n".join(lines + [
        "",
        "An absent row is unknown. Changes are calculated only for exact matches. "
        "Google Search Console may omit rows from its tables.",
        "",
    ])


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("current", type=Path, help="latest GSC export ZIP or Chart.csv")
    cli.add_argument("previous", type=Path, help="earlier export for comparison")
    cli.add_argument("--json", action="store_true", help="write JSON instead of Markdown")
    cli.add_argument("--queries", action="store_true", help="also include matched search terms")
    vis = cli.add_mutually_exclusive_group()
    vis.add_argument("--no-pages", action="store_true", help="omit page URLs")
    vis.add_argument("--paths-only", action="store_true", help="omit domains, URL parameters and fragments")
    cli.add_argument("--breakdown", action="store_true", help="split click changes into impressions and CTR")
    cli.add_argument("--top", type=int, default=5, metavar="N", help="1 to 50 rows per direction")
    args = cli.parse_args()
    if not 1 <= args.top <= 50:
        cli.error("--top must be between 1 and 50")
    try:
        result = compare(read_period(args.current), read_period(args.previous), args.top, args.queries,
                         breakdown=args.breakdown, paths_only=args.paths_only)
    except (BadZipFile, OSError, RuntimeError, ValueError, csv.Error, ZlibError, EOFError) as exc:
        print("Import failed: " + clean(str(exc))[:260], file=sys.stderr)
        return 2
    if args.no_pages:
        result.pop("pages", None)
    print(json.dumps(result, indent=2) if args.json else markdown(result), end="\n" if args.json else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())

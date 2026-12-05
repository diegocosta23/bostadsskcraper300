"""Filtered CSV and Excel exports for the primary listings table."""

from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from housing_hunter.listings.repository import ListingQuery, ListingRecord, ListingRepository

EXPORT_HEADERS = (
    "Hyra",
    "Område",
    "Adress",
    "Rum",
    "Yta",
    "Uthyrningsform",
    "Hyresvärd",
    "Telefon",
    "E-post",
    "Publiceringsdatum",
    "Kötid",
    "Ansökningsstatus",
    "Originalannons",
    "Senast kontrollerad",
)


def _price(record: ListingRecord) -> str:
    if record.total_cost_verified and record.total_cost_sek is not None:
        return f"{record.total_cost_sek} kr/mån"
    if record.base_rent_sek is not None:
        return f"Från {record.base_rent_sek} kr/mån · total okänd"
    return "Okänd"


def _safe_cell(value: str | None) -> str:
    """Prevent spreadsheet formula execution from user- or source-supplied strings."""
    if value is None:
        return ""
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def export_values(record: ListingRecord) -> tuple[str, ...]:
    """Render a listing to the fourteen user-facing table columns."""
    from housing_hunter.listings.table_model import (
        CONTRACT_LABELS,
        STATUS_LABELS,
    )

    fields = (
        _price(record),
        record.area or "Okänt",
        record.address or "Okänd",
        f"{record.rooms} rum" if record.rooms is not None else "Okänt",
        f"{record.living_area_sqm:g} m²" if record.living_area_sqm is not None else "Okänd",
        CONTRACT_LABELS.get(record.contract_type or "", "Okänt"),
        record.landlord_name or "Okänd",
        record.phone or "Okänd",
        record.organizational_email or "Okänd",
        record.publication_date.isoformat() if record.publication_date else "Okänt",
        record.queue_requirement or "Okänt",
        STATUS_LABELS.get(record.status, record.status),
        record.original_url or "",
        record.last_verified_at.isoformat(sep=" ", timespec="minutes")
        if record.last_verified_at
        else "Aldrig",
    )
    return tuple(_safe_cell(value) for value in fields)


def _temporary_path(destination: Path, suffix: str) -> Path:
    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix=f".{destination.stem}.", suffix=suffix, dir=destination.parent
    )
    os.close(fd)
    return Path(name)


def export_csv(repository: ListingRepository, query: ListingQuery, destination: Path) -> int:
    """Export all current filter results to UTF-8-with-BOM CSV; return row count."""
    destination = destination.expanduser().resolve()
    temporary = _temporary_path(destination, ".csv.tmp")
    count = 0
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(EXPORT_HEADERS)
            for record in repository.iter_all(query):
                writer.writerow(export_values(record))
                count += 1
        os.replace(temporary, destination)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    return count


def export_excel(repository: ListingRepository, query: ListingQuery, destination: Path) -> int:
    """Export all current filter results to a formatted Excel workbook."""
    destination = destination.expanduser().resolve()
    temporary = _temporary_path(destination, ".xlsx.tmp")
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Annonser"
    sheet.append(EXPORT_HEADERS)
    header_fill = PatternFill("solid", fgColor="173A64")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"

    count = 0
    try:
        for record in repository.iter_all(query):
            values = list(export_values(record))
            sheet.append(values)
            url = record.original_url
            if url and urlparse(url).scheme in {"http", "https"}:
                cell = sheet.cell(row=sheet.max_row, column=13)
                cell.hyperlink = url
                cell.style = "Hyperlink"
            count += 1
        sheet.auto_filter.ref = sheet.dimensions
        widths = (27, 18, 30, 12, 14, 20, 26, 18, 30, 18, 24, 24, 42, 24)
        for column, width in enumerate(widths, start=1):
            sheet.column_dimensions[chr(64 + column)].width = width
        workbook.save(temporary)
        os.replace(temporary, destination)
    except (OSError, ValueError):
        temporary.unlink(missing_ok=True)
        raise
    finally:
        workbook.close()
    return count

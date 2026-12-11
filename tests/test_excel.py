from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from alarmkpi.cli import main
from alarmkpi.events import JournalError, read_journal

openpyxl = pytest.importorskip("openpyxl")


@pytest.fixture
def journal_book(tmp_path: Path) -> Path:
    path = tmp_path / "journal.XLSX"
    book = openpyxl.Workbook()
    first = book.active
    first.title = "November"
    first.append(["EventTime", "Source", "EventType", "Priority", "Message"])
    first.append([datetime(2026, 11, 20, 9), "00012", 1, 0, None])
    first.append(["20/11/2026 08:00", "00012", 0, 2, "Temperature high"])
    first.append([None, None, None, None, None])
    first.append(["unknown", "00009", 2, 1, None])
    december = book.create_sheet("December")
    december.append(["When", "Point", "State"])
    december.append([datetime(2026, 12, 1, 7), "00018", "Active"])
    book.create_sheet("Empty")
    book.save(path)
    return path


def test_first_sheet_reuses_presets_and_parses_mixed_time_types(journal_book: Path) -> None:
    journal = read_journal(journal_book, preset="ignition", time_format="%d/%m/%Y %H:%M")
    assert [event.time for event in journal.events] == [
        datetime(2026, 11, 20, 8),
        datetime(2026, 11, 20, 9),
    ]
    assert [event.kind for event in journal.events] == ["active", "clear"]
    assert [event.tag for event in journal.events] == ["00012", "00012"]
    assert [event.priority for event in journal.events] == ["2", "0"]
    assert [event.message for event in journal.events] == ["Temperature high", ""]
    assert journal.skipped == 1


def test_report_selects_named_sheet_and_matches_csv(journal_book: Path, tmp_path: Path) -> None:
    csv_path = tmp_path / "december.csv"
    csv_path.write_text("When,Point,State\n2026-12-01 07:00:00,00018,Active\n", encoding="utf-8")
    options = ["--time-col", "When", "--tag-col", "Point", "--quiet"]
    xlsx_report = tmp_path / "xlsx.json"
    csv_report = tmp_path / "csv.json"
    assert (
        main(
            [
                "report",
                str(journal_book),
                "--sheet",
                "December",
                "--json",
                str(xlsx_report),
                *options,
            ]
        )
        == 0
    )
    assert main(["report", str(csv_path), "--json", str(csv_report), *options]) == 0
    xlsx = json.loads(xlsx_report.read_text(encoding="utf-8"))
    csv = json.loads(csv_report.read_text(encoding="utf-8"))
    assert xlsx == csv


@pytest.mark.parametrize(("sheet", "error"), [("Missing", "not found"), ("Empty", "empty header")])
def test_sheet_errors(journal_book: Path, sheet: str, error: str) -> None:
    with pytest.raises(JournalError, match=error):
        read_journal(journal_book, sheet=sheet)


def test_non_workbook_gets_readable_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "not-a-workbook.xlsx"
    path.write_text("This is a text file.", encoding="utf-8")
    assert main(["report", str(path)]) == 2
    assert "unable to read Excel workbook" in capsys.readouterr().err

"""College academic calendar: semester breaks, exam periods and holidays.

The calendar lives in ``data/academic_calendar.csv`` with these columns:
``start_date, end_date, type, name``. ``type`` is one of:

  semester_break  students mostly away -> demand drops sharply
  exam            exam period -> meals dip, tea/coffee rise
  holiday         canteen closed (treated like a Sunday)

The calendar is known IN ADVANCE, so using it for the prediction date is not
data leakage. The admin should keep this file up to date (including future
dates) - predictions for a date not covered by it assume a regular day.
"""
from __future__ import annotations

import warnings
from functools import lru_cache
from pathlib import Path

import pandas as pd

from demand import config

VALID_TYPES = {"semester_break", "exam", "holiday"}
COLUMNS = ["start_date", "end_date", "type", "name"]


def load_calendar(path: Path | str | None = None) -> pd.DataFrame:
    """Load and validate the calendar. A missing file gives an empty calendar."""
    path = Path(path or config.ACADEMIC_CALENDAR_CSV)
    if not path.exists():
        warnings.warn(f"Academic calendar not found at {path}; assuming no breaks/exams/holidays.")
        return pd.DataFrame(columns=COLUMNS)
    return _load_cached(str(path), path.stat().st_mtime)


@lru_cache(maxsize=4)
def _load_cached(path: str, _mtime: float) -> pd.DataFrame:
    cal = pd.read_csv(path)
    missing = [c for c in COLUMNS if c not in cal.columns]
    if missing:
        raise ValueError(f"Academic calendar missing columns: {missing}")
    cal["start_date"] = pd.to_datetime(cal["start_date"])
    cal["end_date"] = pd.to_datetime(cal["end_date"])
    cal["type"] = cal["type"].str.strip().str.lower()
    bad = set(cal["type"]) - VALID_TYPES
    if bad:
        raise ValueError(f"Unknown calendar types {bad}; use one of {sorted(VALID_TYPES)}")
    if (cal["end_date"] < cal["start_date"]).any():
        raise ValueError("Academic calendar has an end_date before its start_date")
    return cal


def _dates_of(cal: pd.DataFrame, kind: str) -> pd.DatetimeIndex:
    rows = cal[cal["type"] == kind]
    if rows.empty:
        return pd.DatetimeIndex([])
    return pd.DatetimeIndex(sorted({d for s, e in zip(rows["start_date"], rows["end_date"])
                                    for d in pd.date_range(s, e)}))


def holiday_dates(cal: pd.DataFrame | None = None) -> pd.DatetimeIndex:
    """Days the canteen is closed for a holiday."""
    return _dates_of(load_calendar() if cal is None else cal, "holiday")


def period_flags(dates, cal: pd.DataFrame | None = None) -> pd.DataFrame:
    """is_semester_break / is_exam_period (0/1) for each date."""
    cal = load_calendar() if cal is None else cal
    d = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    return pd.DataFrame({
        "is_semester_break": d.isin(_dates_of(cal, "semester_break")).astype(int),
        "is_exam_period": d.isin(_dates_of(cal, "exam")).astype(int),
    })


def describe_date(date, cal: pd.DataFrame | None = None) -> dict:
    """Academic status of one date, for prediction output."""
    cal = load_calendar() if cal is None else cal
    date = pd.Timestamp(date).normalize()
    hits = cal[(cal["start_date"] <= date) & (cal["end_date"] >= date)]
    if hits.empty:
        return {"academic_period": "regular", "academic_event": None}
    row = hits.iloc[0]
    return {"academic_period": row["type"], "academic_event": row["name"]}

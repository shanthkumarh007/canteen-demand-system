import pandas as pd
import pytest

from demand import academic_calendar as ac
from demand.features import build_features
from demand.predict import next_operating_day
from demand.preprocessing import operating_days

CAL = pd.DataFrame({
    "start_date": pd.to_datetime(["2026-03-10", "2026-03-16", "2026-03-25"]),
    "end_date": pd.to_datetime(["2026-03-10", "2026-03-20", "2026-03-27"]),
    "type": ["holiday", "semester_break", "exam"],
    "name": ["Test holiday", "Test break", "Test exams"],
})


def test_default_calendar_loads_and_is_valid():
    cal = ac.load_calendar()
    assert set(cal["type"]) <= ac.VALID_TYPES
    assert (cal["end_date"] >= cal["start_date"]).all()


def test_bad_calendar_type_rejected(tmp_path):
    f = tmp_path / "cal.csv"
    f.write_text("start_date,end_date,type,name\n2026-01-01,2026-01-02,party,Fest\n")
    with pytest.raises(ValueError, match="Unknown calendar types"):
        ac.load_calendar(f)


def test_missing_calendar_file_means_regular_days(tmp_path):
    with pytest.warns(UserWarning):
        cal = ac.load_calendar(tmp_path / "missing.csv")
    assert ac.period_flags(["2026-03-17"], cal).iloc[0].sum() == 0


def test_flags_and_describe():
    f = ac.period_flags(["2026-03-09", "2026-03-17", "2026-03-26"], CAL)
    assert f["is_semester_break"].tolist() == [0, 1, 0]
    assert f["is_exam_period"].tolist() == [0, 0, 1]
    assert ac.describe_date("2026-03-17", CAL) == {"academic_period": "semester_break", "academic_event": "Test break"}
    assert ac.describe_date("2026-03-09", CAL)["academic_period"] == "regular"


def test_holidays_are_closed_days():
    hol = ac.holiday_dates(CAL)
    days = operating_days("2026-03-09", "2026-03-14", holidays=hol)
    assert pd.Timestamp("2026-03-10") not in days          # holiday
    assert pd.Timestamp("2026-03-11") in days
    assert next_operating_day("2026-03-09", holidays=hol) == pd.Timestamp("2026-03-11")
    assert next_operating_day("2026-03-14", holidays=hol) == pd.Timestamp("2026-03-16")  # skips Sunday


def _daily(start, end, hol=()):
    days = [d for d in pd.date_range(start, end) if d.dayofweek != 6 and d not in pd.DatetimeIndex(hol)]
    return pd.DataFrame({"date": days, "food_item_id": 1, "food_item_name": "Dosa",
                         "food_category": "Breakfast", "quantity": range(10, 10 + len(days))})


def test_break_share_uses_only_previous_days():
    f = build_features(_daily("2026-03-02", "2026-03-24", CAL["start_date"][:1]), CAL).set_index("date")
    # Mon 16 Mar is the first break day: flag on, but no PREVIOUS day was a break
    assert f.loc["2026-03-16", "is_semester_break"] == 1
    assert f.loc["2026-03-16", "break_share_last_7"] == 0
    # Sat 21 Mar: the previous 7 open days include 5 break days (16-20 Mar)
    assert f.loc["2026-03-21", "break_share_last_7"] == pytest.approx(5 / 7)


def test_lag_7_falls_back_when_last_week_was_a_holiday():
    hol = CAL["start_date"][:1]                              # Tue 10 Mar closed
    f = build_features(_daily("2026-03-02", "2026-03-24", hol), CAL).set_index("date")
    # Tue 17 Mar: 7 days earlier is the holiday -> use Mon 9 Mar instead of NaN
    assert f.loc["2026-03-17", "lag_7"] == f.loc["2026-03-09", "quantity"]

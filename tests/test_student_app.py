"""Tests for models, SQLite repository, analytics, CSV helpers, and Streamlit UI."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import (
    build_department_chart,
    build_gpa_histogram,
    build_semester_chart,
    build_status_chart,
    compute_summary_metrics,
)
from src.database import StudentRepository
from src.models import normalize_and_validate_student
from src.seed_data import SAMPLE_STUDENTS
from src.ui_helpers import (
    build_csv_template_bytes,
    dataframe_to_csv_bytes,
    parse_uploaded_csv,
    records_to_dataframe,
    render_profile_card_html,
)


def _valid_payload(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "student_id": "stu-2026-099",
        "full_name": "  Kavya Srinivasan  ",
        "email": "  KAVYA.SRINIVASAN@University.EDU ",
        "phone": "+91 98765 12345",
        "gender": "Female",
        "date_of_birth": "2005-05-10",
        "department": "Computer Science",
        "semester": 3,
        "gpa": 3.816,
        "enrollment_date": "2025-08-18",
        "status": "Active",
        "guardian_name": "Ramesh Srinivasan",
        "guardian_phone": "+91 98765 12340",
        "address": "14 Malleswaram, Bengaluru",
        "notes": "Honors track",
    }
    base.update(overrides)
    return base


def test_normalize_and_validate_student_success() -> None:
    cleaned, errors = normalize_and_validate_student(_valid_payload())
    assert errors == []
    assert cleaned["student_id"] == "STU-2026-099"
    assert cleaned["full_name"] == "Kavya Srinivasan"
    assert cleaned["email"] == "kavya.srinivasan@university.edu"
    assert cleaned["gpa"] == 3.82
    assert cleaned["semester"] == 3


@pytest.mark.parametrize(
    "overrides, expected_fragment",
    [
        ({"student_id": "x"}, "Student ID must be 3-30 characters"),
        ({"full_name": ""}, "Full Name is required"),
        ({"email": "not-an-email"}, "valid email"),
        ({"phone": "123"}, "between 7 and 15 digits"),
        ({"gpa": 4.5}, "between 0.00 and 4.00"),
        ({"semester": 9}, "between 1 and 8"),
        ({"status": "Unknown"}, "Status must be one of"),
        (
            {"date_of_birth": "2026-01-01", "enrollment_date": "2025-08-18"},
            "earlier than enrollment date",
        ),
    ],
)
def test_normalize_and_validate_student_errors(
    overrides: dict[str, object], expected_fragment: str
) -> None:
    _, errors = normalize_and_validate_student(_valid_payload(**overrides))
    assert any(expected_fragment in err for err in errors)


def test_repository_seeding_and_clear_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "students.db"
    repo = StudentRepository(db_file)
    repo.initialize(seed_if_first_run=True)

    initial = repo.list_students()
    assert len(initial) == len(SAMPLE_STUDENTS)

    # Re-initializing must not duplicate sample data
    repo.initialize(seed_if_first_run=True)
    assert len(repo.list_students()) == len(SAMPLE_STUDENTS)

    # Deliberately clearing records must stay empty on next startup
    cleared = repo.clear_all_students()
    assert cleared == len(SAMPLE_STUDENTS)
    repo.initialize(seed_if_first_run=True)
    assert repo.list_students() == []

    # Explicit reset restores sample data
    restored = repo.reset_to_sample_data()
    assert restored == len(SAMPLE_STUDENTS)
    assert len(repo.list_students()) == len(SAMPLE_STUDENTS)


def test_repository_crud_and_uniqueness(tmp_path: Path) -> None:
    repo = StudentRepository(tmp_path / "crud.db")
    repo.initialize(seed_if_first_run=False)

    created_id = repo.create_student(_valid_payload())
    fetched = repo.get_student_by_id(created_id)
    assert fetched is not None
    assert fetched["student_id"] == "STU-2026-099"

    # Duplicate student_id and email are rejected
    with pytest.raises(ValueError, match="Student ID"):
        repo.create_student(_valid_payload(email="other@university.edu"))
    with pytest.raises(ValueError, match="Email"):
        repo.create_student(_valid_payload(student_id="STU-2026-100"))

    # Update succeeds while preserving uniqueness against other rows
    repo.update_student(created_id, _valid_payload(full_name="Kavya S.", gpa=3.95))
    updated = repo.get_student_by_student_id("STU-2026-099")
    assert updated is not None
    assert updated["full_name"] == "Kavya S."
    assert updated["gpa"] == 3.95

    # Delete removes row cleanly
    assert repo.delete_student(created_id) is True
    assert repo.delete_student(created_id) is False
    assert repo.get_student_by_id(created_id) is None


def test_repository_search_filters_and_next_id(tmp_path: Path) -> None:
    repo = StudentRepository(tmp_path / "filter.db")
    repo.initialize(seed_if_first_run=True)

    cs_high = repo.list_students(
        departments=["Computer Science"],
        statuses=["Active"],
        gpa_range=(3.7, 4.0),
        sort_by="gpa",
        descending=True,
    )
    assert len(cs_high) >= 2
    assert all(r["department"] == "Computer Science" and r["gpa"] >= 3.7 for r in cs_high)
    assert cs_high == sorted(cs_high, key=lambda r: r["gpa"], reverse=True)

    search_hits = repo.list_students(search="aarav")
    assert len(search_hits) == 1
    assert search_hits[0]["student_id"] == "STU-2026-001"

    next_id = repo.get_next_student_id(year=2026)
    assert next_id == "STU-2026-019"


def test_bulk_import_and_csv_roundtrip(tmp_path: Path) -> None:
    repo = StudentRepository(tmp_path / "csv.db")
    repo.initialize(seed_if_first_run=False)

    template_rows = parse_uploaded_csv(build_csv_template_bytes())
    assert len(template_rows) == 1

    summary = repo.bulk_import_students(
        [
            *template_rows,
            *template_rows,  # duplicate should be skipped
            {"student_id": "BAD", "full_name": "", "email": "bad"},
        ],
        skip_duplicates=True,
    )
    assert summary["inserted"] == 1
    assert summary["skipped"] == 1
    assert len(summary["errors"]) == 1

    records = repo.list_students()
    df = records_to_dataframe(records)
    csv_bytes = dataframe_to_csv_bytes(df)
    re_parsed = parse_uploaded_csv(csv_bytes)
    assert len(re_parsed) == 1
    assert re_parsed[0]["student_id"] == "STU-2026-101"

    # Partial dicts without semester/gpa must not raise KeyError
    partial_df = records_to_dataframe([{"student_id": "STU-1", "full_name": "Test"}])
    assert list(partial_df.columns) == ["student_id", "full_name"]


def test_analytics_and_html_escaping() -> None:
    metrics = compute_summary_metrics(
        [
            {"status": "Active", "gpa": 3.8, "department": "Computer Science"},
            {"status": "Graduated", "gpa": 3.2, "department": "Data Science"},
        ]
    )
    assert metrics["total_students"] == 2
    assert metrics["active_students"] == 1
    assert metrics["avg_gpa"] == 3.5
    assert metrics["honors_count"] == 1

    empty_df = records_to_dataframe([])
    for builder in (
        build_department_chart,
        build_status_chart,
        build_gpa_histogram,
        build_semester_chart,
    ):
        fig = builder(empty_df)
        assert fig is not None

    populated_df = pd.DataFrame(SAMPLE_STUDENTS)
    for builder in (
        build_department_chart,
        build_status_chart,
        build_gpa_histogram,
        build_semester_chart,
    ):
        fig = builder(populated_df)
        assert len(fig.data) >= 1

    xss_card = render_profile_card_html(
        {
            "student_id": "STU-2026-777",
            "full_name": "<script>alert(1)</script>",
            "department": "Computer Science",
            "semester": 3,
            "gpa": 3.5,
            "status": "Active",
            "notes": "<img src=x onerror=alert(1)>",
        }
    )
    assert "<script>" not in xss_card
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss_card
    assert "&lt;img src=x onerror=alert(1)&gt;" in xss_card


def test_streamlit_app_all_pages_and_add_flow(tmp_path: Path) -> None:
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    repo = StudentRepository(tmp_path / "ui_test.db")
    repo.initialize(seed_if_first_run=True)

    at = AppTest.from_file(str(app_path))
    at.session_state["repo"] = repo
    at.run(timeout=15)
    assert not at.exception
    assert any("Overview & Analytics" in h.value for h in at.header)

    for page_name, expected_header in [
        ("Student Directory", "Student Directory"),
        ("Edit & Delete", "Edit & Delete Student"),
        ("Import / Export & Data", "Import / Export & Data"),
        ("Add Student", "Add Student"),
    ]:
        at.sidebar.radio[0].set_value(page_name).run(timeout=15)
        assert not at.exception
        assert any(expected_header in h.value for h in at.header)

    # Fill and submit Add Student form
    at.text_input[0].set_value("STU-2026-500")
    at.text_input[1].set_value("Esha Verma")
    at.text_input[2].set_value("esha.verma@university.edu")
    at.date_input[1].set_value(date(2026, 8, 17))
    at.button[0].click().run(timeout=15)
    assert not at.exception

    created = repo.get_student_by_student_id("STU-2026-500")
    assert created is not None
    assert created["full_name"] == "Esha Verma"

    # Navigate to Student Directory and click "Edit or Delete This Student"
    at.sidebar.radio[0].set_value("Student Directory").run(timeout=15)
    assert not at.exception
    edit_jump_btn = next(b for b in at.button if "Edit or Delete" in b.label)
    edit_jump_btn.click().run(timeout=15)
    assert not at.exception
    assert any("Edit & Delete Student" in h.value for h in at.header)

    # Update the selected student via Edit & Delete form
    at.text_input[1].set_value("Esha Verma-Updated")
    save_btn = next(b for b in at.button if "Save Changes" in b.label)
    save_btn.click().run(timeout=15)
    assert not at.exception
    updated = repo.get_student_by_student_id("STU-2026-500")
    assert updated is not None
    assert updated["full_name"] == "Esha Verma-Updated"

    # Confirm and delete the student
    del_checkbox = next(
        c for c in at.checkbox if "permanently delete" in c.label
    )
    del_checkbox.set_value(True).run(timeout=15)
    del_btn = next(b for b in at.button if "Delete Student Record" in b.label)
    del_btn.click().run(timeout=15)
    assert not at.exception
    assert repo.get_student_by_student_id("STU-2026-500") is None

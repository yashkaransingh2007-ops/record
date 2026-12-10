"""Data definitions, constants, and validation helpers for student records."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Mapping

DEPARTMENTS: tuple[str, ...] = (
    "Computer Science",
    "Information Technology",
    "Electronics & Communication",
    "Mechanical Engineering",
    "Civil Engineering",
    "Business Administration",
    "Data Science",
)

STATUSES: tuple[str, ...] = (
    "Active",
    "On Leave",
    "Graduated",
    "Inactive",
)

GENDERS: tuple[str, ...] = (
    "Prefer not to say",
    "Female",
    "Male",
    "Non-binary",
)

SEMESTERS: tuple[int, ...] = tuple(range(1, 9))

CSV_EXPORT_COLUMNS: tuple[str, ...] = (
    "student_id",
    "full_name",
    "email",
    "phone",
    "gender",
    "date_of_birth",
    "department",
    "semester",
    "gpa",
    "enrollment_date",
    "status",
    "guardian_name",
    "guardian_phone",
    "address",
    "notes",
)

_STUDENT_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,29}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_CHARS_RE = re.compile(r"^[+\d\s().-]+$")


def _clean_text(value: Any) -> str:
    """Convert optional values (including None or NaN) into trimmed strings."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def _parse_iso_date(value: Any, field_label: str, required: bool = False) -> tuple[str, str | None]:
    """Parse date or ISO YYYY-MM-DD string, returning (iso_string, error_message)."""
    if isinstance(value, datetime):
        return value.date().isoformat(), None
    if isinstance(value, date):
        return value.isoformat(), None

    text = _clean_text(value)
    if not text:
        if required:
            return "", f"{field_label} is required."
        return "", None

    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return "", f"{field_label} must be in YYYY-MM-DD format."
    return parsed.isoformat(), None


def _validate_phone(value: Any, field_label: str) -> tuple[str, str | None]:
    """Validate optional phone numbers containing 7 to 15 digits."""
    text = _clean_text(value)
    if not text:
        return "", None
    if not _PHONE_CHARS_RE.match(text):
        return text, f"{field_label} contains invalid characters."
    digits = re.sub(r"\D", "", text)
    if not (7 <= len(digits) <= 15):
        return text, f"{field_label} must contain between 7 and 15 digits."
    return text, None


def normalize_and_validate_student(data: Mapping[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Normalize student fields and return (cleaned_payload, validation_errors)."""
    errors: list[str] = []

    student_id = _clean_text(data.get("student_id")).upper()
    if not student_id:
        errors.append("Student ID is required.")
    elif not _STUDENT_ID_RE.match(student_id):
        errors.append(
            "Student ID must be 3-30 characters using letters, numbers, '-' or '_'."
        )

    full_name = _clean_text(data.get("full_name"))
    if not full_name:
        errors.append("Full Name is required.")
    elif len(full_name) < 2 or len(full_name) > 100:
        errors.append("Full Name must be between 2 and 100 characters.")

    email = _clean_text(data.get("email")).lower()
    if not email:
        errors.append("Email address is required.")
    elif not _EMAIL_RE.match(email):
        errors.append("Please enter a valid email address.")

    phone, phone_err = _validate_phone(data.get("phone"), "Phone number")
    if phone_err:
        errors.append(phone_err)

    gender = _clean_text(data.get("gender")) or "Prefer not to say"
    if gender not in GENDERS:
        errors.append(f"Gender must be one of: {', '.join(GENDERS)}.")

    dob_iso, dob_err = _parse_iso_date(data.get("date_of_birth"), "Date of birth", required=False)
    if dob_err:
        errors.append(dob_err)

    department = _clean_text(data.get("department"))
    if not department:
        errors.append("Department is required.")
    elif len(department) > 80:
        errors.append("Department name must be 80 characters or fewer.")

    raw_semester = data.get("semester")
    semester = 1
    try:
        if raw_semester is None or _clean_text(raw_semester) == "":
            raise ValueError("missing")
        semester = int(float(raw_semester)) if isinstance(raw_semester, str) else int(raw_semester)
        if semester not in SEMESTERS:
            errors.append("Semester must be between 1 and 8.")
    except (TypeError, ValueError):
        errors.append("Semester must be a whole number between 1 and 8.")

    raw_gpa = data.get("gpa")
    gpa = 0.0
    try:
        if raw_gpa is None or _clean_text(raw_gpa) == "":
            raise ValueError("missing")
        gpa = round(float(raw_gpa), 2)
        if math.isnan(gpa) or math.isinf(gpa) or not (0.0 <= gpa <= 4.0):
            errors.append("GPA must be between 0.00 and 4.00.")
    except (TypeError, ValueError):
        errors.append("GPA must be a numeric value between 0.00 and 4.00.")

    enrollment_iso, enroll_err = _parse_iso_date(
        data.get("enrollment_date"), "Enrollment date", required=True
    )
    if enroll_err:
        errors.append(enroll_err)

    if dob_iso and enrollment_iso:
        dob_date = date.fromisoformat(dob_iso)
        enroll_date = date.fromisoformat(enrollment_iso)
        if dob_date > date.today():
            errors.append("Date of birth cannot be in the future.")
        elif dob_date >= enroll_date:
            errors.append("Date of birth must be earlier than enrollment date.")

    status = _clean_text(data.get("status")) or "Active"
    if status not in STATUSES:
        errors.append(f"Status must be one of: {', '.join(STATUSES)}.")

    guardian_name = _clean_text(data.get("guardian_name"))
    guardian_phone, guardian_err = _validate_phone(
        data.get("guardian_phone"), "Guardian phone"
    )
    if guardian_err:
        errors.append(guardian_err)

    address = _clean_text(data.get("address"))
    notes = _clean_text(data.get("notes"))

    cleaned = {
        "student_id": student_id,
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "gender": gender,
        "date_of_birth": dob_iso,
        "department": department,
        "semester": semester,
        "gpa": gpa,
        "enrollment_date": enrollment_iso,
        "status": status,
        "guardian_name": guardian_name,
        "guardian_phone": guardian_phone,
        "address": address,
        "notes": notes,
    }
    return cleaned, errors

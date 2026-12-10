"""UI formatting, HTML profile rendering, and CSV import/export utilities."""

from __future__ import annotations

import html
import io
from typing import Any, Sequence

import pandas as pd

from src.models import CSV_EXPORT_COLUMNS

_STATUS_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "Active": ("#DCFCE7", "#166534"),
    "On Leave": ("#FEF3C7", "#92400E"),
    "Graduated": ("#DBEAFE", "#1E40AF"),
    "Inactive": ("#E2E8F0", "#334155"),
}


def records_to_dataframe(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert database record dictionaries into a consistently typed DataFrame."""
    if not records:
        return pd.DataFrame(columns=["id", *CSV_EXPORT_COLUMNS, "created_at", "updated_at"])
    df = pd.DataFrame(records)
    if "semester" in df.columns:
        df["semester"] = pd.to_numeric(df["semester"], errors="coerce").fillna(1).astype(int)
    if "gpa" in df.columns:
        df["gpa"] = pd.to_numeric(df["gpa"], errors="coerce").fillna(0.0).astype(float)
    return df


def dataframe_to_csv_bytes(
    df: pd.DataFrame,
    columns: Sequence[str] = CSV_EXPORT_COLUMNS,
) -> bytes:
    """Serialize selected columns of a DataFrame to UTF-8 CSV bytes."""
    export_df = df.reindex(columns=list(columns), fill_value="")
    return export_df.to_csv(index=False).encode("utf-8")


def build_csv_template_bytes() -> bytes:
    """Generate a single-row sample CSV template for bulk student import."""
    template = pd.DataFrame(
        [
            {
                "student_id": "STU-2026-101",
                "full_name": "Sample Student",
                "email": "sample.student@university.edu",
                "phone": "+91 98765 00000",
                "gender": "Prefer not to say",
                "date_of_birth": "2005-06-15",
                "department": "Computer Science",
                "semester": 3,
                "gpa": 3.65,
                "enrollment_date": "2025-08-18",
                "status": "Active",
                "guardian_name": "Parent Name",
                "guardian_phone": "+91 98765 00001",
                "address": "123 Campus Road",
                "notes": "Imported via CSV template.",
            }
        ],
        columns=list(CSV_EXPORT_COLUMNS),
    )
    return template.to_csv(index=False).encode("utf-8")


def parse_uploaded_csv(file_bytes: bytes) -> list[dict[str, Any]]:
    """Parse an uploaded CSV file into normalized record dictionaries."""
    df = pd.read_csv(io.BytesIO(file_bytes), dtype=str, keep_default_na=False)
    normalized_cols: dict[str, str] = {}
    for col in df.columns:
        clean_col = str(col).strip().lower().replace(" ", "_").replace("-", "_")
        normalized_cols[col] = clean_col
    df = df.rename(columns=normalized_cols)

    if df.empty:
        return []

    records: list[dict[str, Any]] = []
    for raw_row in df.to_dict(orient="records"):
        cleaned_row = {str(k): str(v).strip() for k, v in raw_row.items()}
        records.append(cleaned_row)
    return records


def status_badge_html(status: str) -> str:
    """Return an escaped HTML badge pill for an enrollment status."""
    bg, fg = _STATUS_BADGE_STYLES.get(status, ("#E2E8F0", "#334155"))
    safe_status = html.escape(status)
    return (
        f'<span style="background:{bg};color:{fg};padding:0.2rem 0.65rem;'
        f'border-radius:999px;font-size:0.78rem;font-weight:600;">{safe_status}</span>'
    )


def render_profile_card_html(student: dict[str, Any]) -> str:
    """Build an XSS-safe HTML summary card for a selected student profile."""
    def val(key: str, fallback: str = "—") -> str:
        raw = str(student.get(key) or "").strip()
        return html.escape(raw) if raw else fallback

    gpa_val = f"{float(student.get('gpa', 0.0)):.2f}"
    sem_val = f"Semester {int(student.get('semester', 1))}"
    badge = status_badge_html(str(student.get("status", "Active")))

    return f"""
    <div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:12px;padding:1.25rem 1.4rem;box-shadow:0 1px 2px rgba(15,23,42,0.04);">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:0.75rem;border-bottom:1px solid #F1F5F9;padding-bottom:0.9rem;margin-bottom:0.95rem;">
        <div>
          <div style="font-size:0.8rem;font-weight:600;color:#2563EB;letter-spacing:0.03em;">{val("student_id")}</div>
          <h3 style="margin:0.15rem 0 0.25rem 0;color:#0F172A;font-size:1.3rem;">{val("full_name")}</h3>
          <div style="color:#475569;font-size:0.9rem;">{val("department")} &middot; {sem_val}</div>
        </div>
        <div style="display:flex;align-items:center;gap:0.75rem;">
          <div style="text-align:right;">
            <div style="font-size:0.72rem;text-transform:uppercase;color:#64748B;font-weight:600;">Current GPA</div>
            <div style="font-size:1.25rem;font-weight:700;color:#0F172A;">{gpa_val} <span style="font-size:0.8rem;color:#64748B;font-weight:500;">/ 4.00</span></div>
          </div>
          {badge}
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0.8rem 1.25rem;font-size:0.88rem;color:#334155;">
        <div><strong style="color:#0F172A;">Email:</strong> {val("email")}</div>
        <div><strong style="color:#0F172A;">Phone:</strong> {val("phone")}</div>
        <div><strong style="color:#0F172A;">Gender:</strong> {val("gender")}</div>
        <div><strong style="color:#0F172A;">Date of Birth:</strong> {val("date_of_birth")}</div>
        <div><strong style="color:#0F172A;">Enrollment Date:</strong> {val("enrollment_date")}</div>
        <div><strong style="color:#0F172A;">Guardian:</strong> {val("guardian_name")}</div>
        <div><strong style="color:#0F172A;">Guardian Phone:</strong> {val("guardian_phone")}</div>
        <div><strong style="color:#0F172A;">Address:</strong> {val("address")}</div>
      </div>
      <div style="margin-top:0.9rem;padding-top:0.75rem;border-top:1px solid #F1F5F9;font-size:0.86rem;color:#475569;">
        <strong style="color:#0F172A;">Notes:</strong> {val("notes", "No additional notes.")}
      </div>
    </div>
    """

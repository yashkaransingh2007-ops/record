"""SQLite persistence layer for the Student Record Management System."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from src.models import normalize_and_validate_student
from src.seed_data import SAMPLE_STUDENTS

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "students.db"

ALLOWED_SORT_COLUMNS: dict[str, str] = {
    "student_id": "student_id",
    "full_name": "LOWER(full_name)",
    "department": "LOWER(department)",
    "semester": "semester",
    "gpa": "gpa",
    "status": "status",
    "enrollment_date": "enrollment_date",
    "updated_at": "updated_at",
}


def _utc_now_iso() -> str:
    """Return current UTC timestamp truncated to seconds in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class StudentRepository:
    """Repository encapsulating SQLite operations for student records."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a SQLite connection with row access and guaranteed close."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self, seed_if_first_run: bool = True) -> None:
        """Create database tables, indexes, and initial sample data if uninitialized."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    phone TEXT NOT NULL DEFAULT '',
                    gender TEXT NOT NULL DEFAULT 'Prefer not to say',
                    date_of_birth TEXT NOT NULL DEFAULT '',
                    department TEXT NOT NULL,
                    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
                    gpa REAL NOT NULL CHECK (gpa >= 0.0 AND gpa <= 4.0),
                    enrollment_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    guardian_name TEXT NOT NULL DEFAULT '',
                    guardian_phone TEXT NOT NULL DEFAULT '',
                    address TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_students_department ON students(department)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_students_status ON students(status)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_students_semester ON students(semester)"
            )

            if seed_if_first_run:
                row = conn.execute(
                    "SELECT value FROM app_meta WHERE key = 'seeded'"
                ).fetchone()
                count_row = conn.execute("SELECT COUNT(*) AS cnt FROM students").fetchone()
                if row is None and count_row["cnt"] == 0:
                    self._insert_sample_rows(conn)
                    conn.execute(
                        "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seeded', '1')"
                    )

    def _insert_sample_rows(self, conn: sqlite3.Connection) -> int:
        """Insert curated sample records within an existing transaction."""
        now = _utc_now_iso()
        inserted = 0
        for raw in SAMPLE_STUDENTS:
            cleaned, errors = normalize_and_validate_student(raw)
            if errors:
                raise ValueError(f"Invalid seed student {raw.get('student_id')}: {errors}")
            conn.execute(
                """
                INSERT INTO students (
                    student_id, full_name, email, phone, gender, date_of_birth,
                    department, semester, gpa, enrollment_date, status,
                    guardian_name, guardian_phone, address, notes,
                    created_at, updated_at
                ) VALUES (
                    :student_id, :full_name, :email, :phone, :gender, :date_of_birth,
                    :department, :semester, :gpa, :enrollment_date, :status,
                    :guardian_name, :guardian_phone, :address, :notes,
                    :created_at, :updated_at
                )
                """,
                {**cleaned, "created_at": now, "updated_at": now},
            )
            inserted += 1
        return inserted

    def list_students(
        self,
        search: str = "",
        departments: Sequence[str] | None = None,
        statuses: Sequence[str] | None = None,
        semesters: Sequence[int] | None = None,
        gpa_range: tuple[float, float] = (0.0, 4.0),
        sort_by: str = "student_id",
        descending: bool = False,
    ) -> list[dict[str, Any]]:
        """Query student records matching optional search, facet filters, and sort order."""
        clauses: list[str] = ["gpa >= ? AND gpa <= ?"]
        params: list[Any] = [float(gpa_range[0]), float(gpa_range[1])]

        search_clean = search.strip()
        if search_clean:
            like = f"%{search_clean}%"
            clauses.append(
                "(student_id LIKE ? OR full_name LIKE ? OR email LIKE ? OR phone LIKE ? OR department LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        if departments:
            placeholders = ", ".join("?" for _ in departments)
            clauses.append(f"department IN ({placeholders})")
            params.extend(departments)

        if statuses:
            placeholders = ", ".join("?" for _ in statuses)
            clauses.append(f"status IN ({placeholders})")
            params.extend(statuses)

        if semesters:
            placeholders = ", ".join("?" for _ in semesters)
            clauses.append(f"semester IN ({placeholders})")
            params.extend([int(s) for s in semesters])

        order_expr = ALLOWED_SORT_COLUMNS.get(sort_by, "student_id")
        direction = "DESC" if descending else "ASC"
        where_sql = " AND ".join(clauses)

        query = (
            f"SELECT * FROM students WHERE {where_sql} "
            f"ORDER BY {order_expr} {direction}, id ASC"
        )
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def get_student_by_id(self, record_id: int) -> dict[str, Any] | None:
        """Fetch a single student record by primary key ID."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM students WHERE id = ?", (record_id,)).fetchone()
            return dict(row) if row is not None else None

    def get_student_by_student_id(self, student_id: str) -> dict[str, Any] | None:
        """Fetch a single student record by normalized Student ID."""
        normalized = student_id.strip().upper()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM students WHERE student_id = ?", (normalized,)
            ).fetchone()
            return dict(row) if row is not None else None

    def create_student(self, data: Mapping[str, Any]) -> int:
        """Validate and insert a new student record, returning its database ID."""
        cleaned, errors = normalize_and_validate_student(data)
        if errors:
            raise ValueError("\n".join(errors))

        now = _utc_now_iso()
        with self._connect() as conn:
            self._ensure_unique_fields(
                conn,
                student_id=cleaned["student_id"],
                email=cleaned["email"],
                exclude_id=None,
            )
            cursor = conn.execute(
                """
                INSERT INTO students (
                    student_id, full_name, email, phone, gender, date_of_birth,
                    department, semester, gpa, enrollment_date, status,
                    guardian_name, guardian_phone, address, notes,
                    created_at, updated_at
                ) VALUES (
                    :student_id, :full_name, :email, :phone, :gender, :date_of_birth,
                    :department, :semester, :gpa, :enrollment_date, :status,
                    :guardian_name, :guardian_phone, :address, :notes,
                    :created_at, :updated_at
                )
                """,
                {**cleaned, "created_at": now, "updated_at": now},
            )
            return int(cursor.lastrowid)

    def update_student(self, record_id: int, data: Mapping[str, Any]) -> None:
        """Validate and update an existing student record by primary key ID."""
        cleaned, errors = normalize_and_validate_student(data)
        if errors:
            raise ValueError("\n".join(errors))

        now = _utc_now_iso()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM students WHERE id = ?", (record_id,)
            ).fetchone()
            if existing is None:
                raise ValueError(f"Student record #{record_id} was not found.")

            self._ensure_unique_fields(
                conn,
                student_id=cleaned["student_id"],
                email=cleaned["email"],
                exclude_id=record_id,
            )
            conn.execute(
                """
                UPDATE students SET
                    student_id = :student_id,
                    full_name = :full_name,
                    email = :email,
                    phone = :phone,
                    gender = :gender,
                    date_of_birth = :date_of_birth,
                    department = :department,
                    semester = :semester,
                    gpa = :gpa,
                    enrollment_date = :enrollment_date,
                    status = :status,
                    guardian_name = :guardian_name,
                    guardian_phone = :guardian_phone,
                    address = :address,
                    notes = :notes,
                    updated_at = :updated_at
                WHERE id = :id
                """,
                {**cleaned, "updated_at": now, "id": record_id},
            )

    def delete_student(self, record_id: int) -> bool:
        """Delete a student record by primary key ID. Returns True if a row was removed."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM students WHERE id = ?", (record_id,))
            return cursor.rowcount > 0

    def bulk_import_students(
        self,
        rows: Sequence[Mapping[str, Any]],
        skip_duplicates: bool = True,
    ) -> dict[str, Any]:
        """Import multiple student rows, returning summary counts and row-level errors."""
        inserted = 0
        skipped = 0
        errors: list[str] = []
        now = _utc_now_iso()

        with self._connect() as conn:
            for idx, row in enumerate(rows, start=1):
                cleaned, row_errors = normalize_and_validate_student(row)
                if row_errors:
                    errors.append(f"Row {idx}: {'; '.join(row_errors)}")
                    continue

                duplicate = conn.execute(
                    "SELECT id FROM students WHERE student_id = ? OR email = ?",
                    (cleaned["student_id"], cleaned["email"]),
                ).fetchone()
                if duplicate is not None:
                    if skip_duplicates:
                        skipped += 1
                        continue
                    errors.append(
                        f"Row {idx}: Duplicate Student ID ({cleaned['student_id']}) or Email ({cleaned['email']})."
                    )
                    continue

                conn.execute(
                    """
                    INSERT INTO students (
                        student_id, full_name, email, phone, gender, date_of_birth,
                        department, semester, gpa, enrollment_date, status,
                        guardian_name, guardian_phone, address, notes,
                        created_at, updated_at
                    ) VALUES (
                        :student_id, :full_name, :email, :phone, :gender, :date_of_birth,
                        :department, :semester, :gpa, :enrollment_date, :status,
                        :guardian_name, :guardian_phone, :address, :notes,
                        :created_at, :updated_at
                    )
                    """,
                    {**cleaned, "created_at": now, "updated_at": now},
                )
                inserted += 1

        return {"inserted": inserted, "skipped": skipped, "errors": errors}

    def reset_to_sample_data(self) -> int:
        """Replace all existing records with the default curated sample dataset."""
        with self._connect() as conn:
            conn.execute("DELETE FROM students")
            inserted = self._insert_sample_rows(conn)
            conn.execute(
                "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seeded', '1')"
            )
            return inserted

    def clear_all_students(self) -> int:
        """Delete every student record and mark the database as intentionally initialized."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM students")
            conn.execute(
                "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seeded', '1')"
            )
            return int(cursor.rowcount)

    def get_distinct_departments(self) -> list[str]:
        """Return sorted distinct department names currently in the database."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT department FROM students ORDER BY LOWER(department)"
            ).fetchall()
            return [str(r["department"]) for r in rows]

    def get_next_student_id(self, year: int | None = None) -> str:
        """Suggest the next sequential Student ID such as STU-2026-019."""
        target_year = year or datetime.now().year
        prefix = f"STU-{target_year}-"
        pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
        max_num = 0
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT student_id FROM students WHERE student_id LIKE ?",
                (f"{prefix}%",),
            ).fetchall()
            for row in rows:
                match = pattern.match(str(row["student_id"]).upper())
                if match:
                    max_num = max(max_num, int(match.group(1)))
        return f"{prefix}{max_num + 1:03d}"

    @staticmethod
    def _ensure_unique_fields(
        conn: sqlite3.Connection,
        student_id: str,
        email: str,
        exclude_id: int | None,
    ) -> None:
        """Verify student_id and email are not already used by another record."""
        if exclude_id is None:
            id_clash = conn.execute(
                "SELECT id FROM students WHERE student_id = ?", (student_id,)
            ).fetchone()
            email_clash = conn.execute(
                "SELECT id FROM students WHERE email = ?", (email,)
            ).fetchone()
        else:
            id_clash = conn.execute(
                "SELECT id FROM students WHERE student_id = ? AND id != ?",
                (student_id, exclude_id),
            ).fetchone()
            email_clash = conn.execute(
                "SELECT id FROM students WHERE email = ? AND id != ?",
                (email, exclude_id),
            ).fetchone()

        conflicts: list[str] = []
        if id_clash is not None:
            conflicts.append(f"Student ID '{student_id}' is already registered.")
        if email_clash is not None:
            conflicts.append(f"Email '{email}' is already registered.")
        if conflicts:
            raise ValueError("\n".join(conflicts))

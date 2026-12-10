"""Streamlit Student Record Management System."""

from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from src.analytics import (
    build_department_chart,
    build_gpa_histogram,
    build_semester_chart,
    build_status_chart,
    compute_summary_metrics,
)
from src.database import StudentRepository
from src.models import CSV_EXPORT_COLUMNS, DEPARTMENTS, GENDERS, SEMESTERS, STATUSES
from src.ui_helpers import (
    build_csv_template_bytes,
    dataframe_to_csv_bytes,
    parse_uploaded_csv,
    records_to_dataframe,
    render_profile_card_html,
)

PAGES = (
    "Overview & Analytics",
    "Student Directory",
    "Add Student",
    "Edit & Delete",
    "Import / Export & Data",
)


def get_repository() -> StudentRepository:
    """Return an initialized StudentRepository cached in Streamlit session state."""
    if "repo" not in st.session_state:
        repo = StudentRepository()
        repo.initialize(seed_if_first_run=True)
        st.session_state["repo"] = repo
    return st.session_state["repo"]


def _navigate_to(page: str, record_id: int | None = None) -> None:
    """Callback to switch active sidebar page and optionally preselect a student."""
    st.session_state["nav_page"] = page
    if record_id is not None:
        st.session_state["selected_record_id"] = record_id


def _inject_styles() -> None:
    """Apply subtle spacing and card styling overrides."""
    st.markdown(
        """
        <style>
          .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
          }
          div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _department_choices(repo: StudentRepository) -> list[str]:
    """Combine default departments with any custom departments already in SQLite."""
    existing = set(repo.get_distinct_departments())
    combined = list(DEPARTMENTS)
    for dept in sorted(existing):
        if dept not in combined:
            combined.append(dept)
    return combined


def _render_sidebar(repo: StudentRepository) -> str:
    """Render sidebar navigation and live database summary metrics."""
    if "nav_page" not in st.session_state:
        st.session_state["nav_page"] = PAGES[0]

    with st.sidebar:
        st.title("🎓 Student Records")
        st.caption("SQLite-backed Academic Directory")

        page = st.radio(
            "Navigation",
            options=list(PAGES),
            key="nav_page",
            label_visibility="collapsed",
        )

        st.divider()
        all_records = repo.list_students()
        metrics = compute_summary_metrics(all_records)
        st.subheader("Live Summary")
        col1, col2 = st.columns(2)
        col1.metric("Total", metrics["total_students"])
        col2.metric("Active", metrics["active_students"])
        st.metric("Average GPA", f"{metrics['avg_gpa']:.2f} / 4.00")
        st.caption(f"Database: `{repo.db_path.name}`")

    return str(page)


def _render_overview_page(repo: StudentRepository) -> None:
    """Render KPI metrics, interactive Plotly visualizations, and quick tables."""
    st.header("Overview & Analytics")
    st.caption("Real-time snapshot of student enrollment, academic standing, and department distribution.")

    records = repo.list_students()
    metrics = compute_summary_metrics(records)
    df = records_to_dataframe(records)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Students", metrics["total_students"])
    k2.metric("Active Enrollment", metrics["active_students"])
    k3.metric("Average GPA", f"{metrics['avg_gpa']:.2f}")
    k4.metric("Dean's List (GPA ≥ 3.50)", metrics["honors_count"])

    if df.empty:
        st.info(
            "No student records found. Add a student from **Add Student** or load sample records under **Import / Export & Data**."
        )
        return

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(build_department_chart(df), width="stretch")
    with c2:
        st.plotly_chart(build_status_chart(df), width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        st.plotly_chart(build_gpa_histogram(df), width="stretch")
    with c4:
        st.plotly_chart(build_semester_chart(df), width="stretch")

    st.subheader("Highlights")
    tab_top, tab_recent = st.tabs(["Top Academic Performers", "Recently Updated"])
    display_cols = ["student_id", "full_name", "department", "semester", "gpa", "status"]
    column_config = {
        "student_id": st.column_config.TextColumn("Student ID"),
        "full_name": st.column_config.TextColumn("Full Name"),
        "department": st.column_config.TextColumn("Department"),
        "semester": st.column_config.NumberColumn("Semester", format="Sem %d"),
        "gpa": st.column_config.NumberColumn("GPA", format="%.2f"),
        "status": st.column_config.TextColumn("Status"),
    }

    with tab_top:
        top_df = df.sort_values(by=["gpa", "student_id"], ascending=[False, True]).head(8)
        st.dataframe(
            top_df[display_cols],
            width="stretch",
            hide_index=True,
            column_config=column_config,
        )

    with tab_recent:
        recent_df = df.sort_values(by=["updated_at", "id"], ascending=[False, False]).head(8)
        st.dataframe(
            recent_df[[*display_cols, "updated_at"]],
            width="stretch",
            hide_index=True,
            column_config={
                **column_config,
                "updated_at": st.column_config.TextColumn("Last Updated (UTC)"),
            },
        )


def _render_directory_page(repo: StudentRepository) -> None:
    """Render searchable, filterable student directory with profile card preview."""
    st.header("Student Directory")
    st.caption("Search, filter, inspect individual student profiles, and export filtered records.")

    dept_options = _department_choices(repo)

    f1, f2, f3 = st.columns([2.2, 1.4, 1.2])
    with f1:
        search = st.text_input(
            "Search",
            placeholder="Search by Student ID, name, email, phone, or department...",
        )
    with f2:
        selected_depts = st.multiselect("Department", options=dept_options, default=[])
    with f3:
        selected_statuses = st.multiselect("Status", options=list(STATUSES), default=[])

    f4, f5, f6, f7 = st.columns([1.4, 1.4, 1.2, 0.8])
    with f4:
        selected_semesters = st.multiselect(
            "Semester",
            options=list(SEMESTERS),
            format_func=lambda s: f"Semester {s}",
            default=[],
        )
    with f5:
        gpa_range = st.slider("GPA Range", min_value=0.0, max_value=4.0, value=(0.0, 4.0), step=0.05)
    with f6:
        sort_label_map = {
            "Student ID": "student_id",
            "Full Name": "full_name",
            "Department": "department",
            "Semester": "semester",
            "GPA": "gpa",
            "Status": "status",
            "Enrollment Date": "enrollment_date",
        }
        sort_choice = st.selectbox("Sort By", options=list(sort_label_map.keys()))
    with f7:
        sort_desc = st.checkbox("Descending", value=False)

    records = repo.list_students(
        search=search,
        departments=selected_depts or None,
        statuses=selected_statuses or None,
        semesters=selected_semesters or None,
        gpa_range=gpa_range,
        sort_by=sort_label_map[sort_choice],
        descending=sort_desc,
    )
    df = records_to_dataframe(records)

    bar_left, bar_right = st.columns([3, 1])
    with bar_left:
        st.write(f"Showing **{len(records)}** student record(s).")
    with bar_right:
        if not df.empty:
            st.download_button(
                label="Export Filtered CSV",
                data=dataframe_to_csv_bytes(df),
                file_name="filtered_students.csv",
                mime="text/csv",
                width="stretch",
            )

    if df.empty:
        st.info("No students match the current search or filter criteria.")
        return

    table_cols = [
        "student_id",
        "full_name",
        "email",
        "department",
        "semester",
        "gpa",
        "status",
        "enrollment_date",
    ]
    event = st.dataframe(
        df[table_cols],
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "student_id": st.column_config.TextColumn("Student ID"),
            "full_name": st.column_config.TextColumn("Full Name"),
            "email": st.column_config.TextColumn("Email"),
            "department": st.column_config.TextColumn("Department"),
            "semester": st.column_config.NumberColumn("Semester", format="Sem %d"),
            "gpa": st.column_config.NumberColumn("GPA", format="%.2f"),
            "status": st.column_config.TextColumn("Status"),
            "enrollment_date": st.column_config.TextColumn("Enrolled"),
        },
    )

    st.subheader("Student Profile Preview")
    selected_rows = event.selection.rows if hasattr(event, "selection") else []

    record_map = {int(r["id"]): r for r in records}
    record_ids = list(record_map.keys())

    if selected_rows and selected_rows[0] < len(records):
        chosen_record = records[selected_rows[0]]
        default_id = int(chosen_record["id"])
    else:
        prev_id = st.session_state.get("selected_record_id")
        default_id = prev_id if prev_id in record_map else record_ids[0]

    selected_id = st.selectbox(
        "Select a student (or click any row in the table above)",
        options=record_ids,
        index=record_ids.index(default_id),
        format_func=lambda rid: (
            f"{record_map[rid]['student_id']} — {record_map[rid]['full_name']} ({record_map[rid]['department']})"
        ),
    )

    chosen = record_map[int(selected_id)]
    st.markdown(render_profile_card_html(chosen), unsafe_allow_html=True)

    act1, _ = st.columns([1.4, 3.6])
    with act1:
        st.button(
            "Edit or Delete This Student",
            type="primary",
            width="stretch",
            on_click=_navigate_to,
            args=("Edit & Delete", int(chosen["id"])),
        )


def _render_student_form_fields(
    repo: StudentRepository,
    defaults: dict[str, Any],
    is_edit: bool = False,
) -> dict[str, Any]:
    """Render shared Add/Edit student form fields and return submitted payload."""
    dept_options = _department_choices(repo)
    if defaults["department"] and defaults["department"] not in dept_options:
        dept_options.append(defaults["department"])
    dept_options_with_custom = [*dept_options, "Other (Enter custom)"]

    c1, c2 = st.columns(2)
    with c1:
        student_id = st.text_input(
            "Student ID *",
            value=defaults["student_id"],
            placeholder="e.g., STU-2026-019",
            help="Unique alphanumeric ID (3-30 chars, '-' and '_' allowed).",
        )
        full_name = st.text_input(
            "Full Name *",
            value=defaults["full_name"],
            placeholder="e.g., Ananya Sharma",
        )
        email = st.text_input(
            "Email Address *",
            value=defaults["email"],
            placeholder="e.g., ananya.sharma@university.edu",
        )
        phone = st.text_input(
            "Phone Number",
            value=defaults["phone"],
            placeholder="e.g., +91 98765 43210",
        )
        gender = st.selectbox(
            "Gender",
            options=list(GENDERS),
            index=list(GENDERS).index(defaults["gender"])
            if defaults["gender"] in GENDERS
            else 0,
        )
        dob_value = (
            date.fromisoformat(defaults["date_of_birth"])
            if defaults["date_of_birth"]
            else None
        )
        date_of_birth = st.date_input(
            "Date of Birth",
            value=dob_value,
            min_value=date(1950, 1, 1),
            max_value=date.today(),
        )

    with c2:
        dept_index = (
            dept_options_with_custom.index(defaults["department"])
            if defaults["department"] in dept_options_with_custom
            else 0
        )
        department_choice = st.selectbox(
            "Department *",
            options=dept_options_with_custom,
            index=dept_index,
        )
        custom_department = st.text_input(
            "Custom Department (if 'Other' selected)",
            value="",
            placeholder="Enter department name",
        )
        semester = st.selectbox(
            "Semester *",
            options=list(SEMESTERS),
            index=list(SEMESTERS).index(int(defaults["semester"]))
            if int(defaults["semester"]) in SEMESTERS
            else 0,
            format_func=lambda s: f"Semester {s}",
        )
        gpa = st.number_input(
            "GPA (0.00 – 4.00) *",
            min_value=0.0,
            max_value=4.0,
            value=float(defaults["gpa"]),
            step=0.01,
            format="%.2f",
        )
        enroll_value = (
            date.fromisoformat(defaults["enrollment_date"])
            if defaults["enrollment_date"]
            else date.today()
        )
        enrollment_date = st.date_input(
            "Enrollment Date *",
            value=enroll_value,
            min_value=date(1990, 1, 1),
            max_value=date(2035, 12, 31),
        )
        status = st.selectbox(
            "Enrollment Status *",
            options=list(STATUSES),
            index=list(STATUSES).index(defaults["status"])
            if defaults["status"] in STATUSES
            else 0,
        )

    st.markdown("##### Additional Contact & Academic Notes")
    g1, g2 = st.columns(2)
    with g1:
        guardian_name = st.text_input(
            "Guardian Name",
            value=defaults["guardian_name"],
            placeholder="Optional parent/guardian name",
        )
    with g2:
        guardian_phone = st.text_input(
            "Guardian Phone",
            value=defaults["guardian_phone"],
            placeholder="Optional guardian contact number",
        )

    address = st.text_input(
        "Address",
        value=defaults["address"],
        placeholder="Residential or campus address",
    )
    notes = st.text_area(
        "Notes",
        value=defaults["notes"],
        placeholder="Honors, scholarships, advising remarks, etc.",
        height=85,
    )

    resolved_department = (
        custom_department.strip()
        if department_choice == "Other (Enter custom)"
        else department_choice
    )

    return {
        "student_id": student_id,
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "gender": gender,
        "date_of_birth": date_of_birth.isoformat() if date_of_birth else "",
        "department": resolved_department,
        "semester": semester,
        "gpa": gpa,
        "enrollment_date": enrollment_date.isoformat() if enrollment_date else "",
        "status": status,
        "guardian_name": guardian_name,
        "guardian_phone": guardian_phone,
        "address": address,
        "notes": notes,
    }


def _render_add_student_page(repo: StudentRepository) -> None:
    """Render form to register a new student record."""
    st.header("Add Student")
    st.caption("Create a new student profile. Fields marked with * are required.")

    if "add_form_nonce" not in st.session_state:
        st.session_state["add_form_nonce"] = 0

    if st.session_state.pop("add_success_msg", None):
        st.success(st.session_state.pop("add_success_detail", "Student record added."))

    nonce = st.session_state["add_form_nonce"]
    defaults = {
        "student_id": repo.get_next_student_id(),
        "full_name": "",
        "email": "",
        "phone": "",
        "gender": "Prefer not to say",
        "date_of_birth": "",
        "department": DEPARTMENTS[0],
        "semester": 1,
        "gpa": 3.00,
        "enrollment_date": date.today().isoformat(),
        "status": "Active",
        "guardian_name": "",
        "guardian_phone": "",
        "address": "",
        "notes": "",
    }

    with st.form(f"add_student_form_{nonce}"):
        payload = _render_student_form_fields(repo, defaults, is_edit=False)
        submitted = st.form_submit_button("Add Student Record", type="primary")

    if submitted:
        try:
            new_id = repo.create_student(payload)
            st.session_state["selected_record_id"] = new_id
            st.session_state["add_form_nonce"] += 1
            st.session_state["add_success_msg"] = True
            st.session_state["add_success_detail"] = (
                f"Added **{payload['full_name'].strip()}** (`{payload['student_id'].strip().upper()}`)."
            )
            st.rerun()
        except ValueError as exc:
            for line in str(exc).splitlines():
                st.error(line)


def _render_edit_delete_page(repo: StudentRepository) -> None:
    """Render student selection, update form, and confirmed deletion workflow."""
    st.header("Edit & Delete Student")
    st.caption("Select an existing student to update details or permanently remove their record.")

    if st.session_state.pop("delete_success_msg", None):
        st.success(st.session_state.pop("delete_success_detail", "Student record deleted."))

    records = repo.list_students(sort_by="student_id", descending=False)
    if not records:
        st.info("No student records exist yet. Add a student first.")
        return

    record_map = {int(r["id"]): r for r in records}
    record_ids = list(record_map.keys())
    preselected = st.session_state.get("selected_record_id")
    default_idx = record_ids.index(preselected) if preselected in record_map else 0

    selected_id = st.selectbox(
        "Choose Student Record",
        options=record_ids,
        index=default_idx,
        format_func=lambda rid: (
            f"{record_map[rid]['student_id']} — {record_map[rid]['full_name']} ({record_map[rid]['department']})"
        ),
    )
    st.session_state["selected_record_id"] = int(selected_id)
    current = record_map[int(selected_id)]

    if st.session_state.pop("edit_success_msg", None):
        st.success(st.session_state.pop("edit_success_detail", "Student updated."))

    st.markdown(render_profile_card_html(current), unsafe_allow_html=True)
    st.write("")

    with st.form(f"edit_student_form_{selected_id}"):
        payload = _render_student_form_fields(repo, current, is_edit=True)
        save_clicked = st.form_submit_button("Save Changes", type="primary")

    if save_clicked:
        try:
            repo.update_student(int(selected_id), payload)
            st.session_state["edit_success_msg"] = True
            st.session_state["edit_success_detail"] = (
                f"Updated **{payload['full_name'].strip()}** (`{payload['student_id'].strip().upper()}`)."
            )
            st.rerun()
        except ValueError as exc:
            for line in str(exc).splitlines():
                st.error(line)

    st.divider()
    with st.expander("Danger Zone — Delete Student Record", expanded=False):
        st.warning(
            f"Deleting **{current['full_name']}** (`{current['student_id']}`) will permanently remove their record from SQLite."
        )
        confirm_delete = st.checkbox(
            "I confirm I want to permanently delete this student record.",
            key=f"confirm_del_{selected_id}",
        )
        if st.button(
            "Delete Student Record",
            type="secondary",
            disabled=not confirm_delete,
        ):
            removed = repo.delete_student(int(selected_id))
            if removed:
                st.session_state.pop("selected_record_id", None)
                st.session_state["delete_success_msg"] = True
                st.session_state["delete_success_detail"] = (
                    f"Deleted `{current['student_id']}` ({current['full_name']})."
                )
                st.rerun()
            else:
                st.error("Student record could not be found.")


def _render_data_management_page(repo: StudentRepository) -> None:
    """Render CSV export/import and database maintenance actions."""
    import pandas as pd

    st.header("Import / Export & Data")
    st.caption("Back up records to CSV, bulk import students, or reset sample dataset.")

    import_summary = st.session_state.pop("import_summary", None)
    if import_summary is not None:
        st.success(
            f"Import complete: **{import_summary['inserted']}** added, **{import_summary['skipped']}** skipped."
        )
        if import_summary["errors"]:
            with st.expander(f"View {len(import_summary['errors'])} row error(s)", expanded=True):
                for err in import_summary["errors"]:
                    st.error(err)

    if st.session_state.pop("data_action_msg", None):
        st.success(st.session_state.pop("data_action_detail", "Database updated."))

    records = repo.list_students()
    df = records_to_dataframe(records)

    col_exp, col_tpl = st.columns(2)
    with col_exp:
        st.subheader("Export All Records")
        st.write(f"Currently stored: **{len(records)}** student record(s).")
        st.download_button(
            label="Download Full Students CSV",
            data=dataframe_to_csv_bytes(df, CSV_EXPORT_COLUMNS),
            file_name="student_records_export.csv",
            mime="text/csv",
            type="primary",
            disabled=df.empty,
        )

    with col_tpl:
        st.subheader("CSV Import Template")
        st.write("Download a formatted template with supported column names.")
        st.download_button(
            label="Download CSV Template",
            data=build_csv_template_bytes(),
            file_name="student_import_template.csv",
            mime="text/csv",
        )

    st.divider()
    st.subheader("Bulk Import from CSV")
    uploaded = st.file_uploader("Upload a CSV file", type=["csv"])
    if uploaded is not None:
        try:
            parsed_rows = parse_uploaded_csv(uploaded.getvalue())
            if not parsed_rows:
                st.warning("The uploaded CSV file has no data rows.")
            else:
                st.write(f"Previewing first rows from **{len(parsed_rows)}** uploaded row(s):")
                st.dataframe(pd.DataFrame(parsed_rows).head(10), width="stretch", hide_index=True)

                skip_dups = st.checkbox(
                    "Skip rows whose Student ID or Email already exists",
                    value=True,
                )
                if st.button("Import Uploaded Students", type="primary"):
                    summary = repo.bulk_import_students(parsed_rows, skip_duplicates=skip_dups)
                    st.session_state["import_summary"] = summary
                    st.rerun()
        except Exception as exc:
            st.error(f"Could not parse CSV file: {exc}")

    st.divider()
    st.subheader("Database Maintenance")
    m1, m2 = st.columns(2)
    with m1:
        confirm_reset = st.checkbox("Confirm reset to default sample dataset (replaces current records)")
        if st.button("Restore Sample Dataset", disabled=not confirm_reset):
            count = repo.reset_to_sample_data()
            st.session_state.pop("selected_record_id", None)
            st.session_state["data_action_msg"] = True
            st.session_state["data_action_detail"] = (
                f"Database reset with {count} sample student records."
            )
            st.rerun()

    with m2:
        confirm_clear = st.checkbox("Confirm deleting ALL student records from SQLite")
        if st.button("Clear All Records", disabled=not confirm_clear):
            removed = repo.clear_all_students()
            st.session_state.pop("selected_record_id", None)
            st.session_state["data_action_msg"] = True
            st.session_state["data_action_detail"] = f"Cleared {removed} student record(s)."
            st.rerun()


def main() -> None:
    """Configure page and dispatch to the active Streamlit view."""
    st.set_page_config(
        page_title="Student Record Management System",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_styles()
    repo = get_repository()
    active_page = _render_sidebar(repo)

    if active_page == "Overview & Analytics":
        _render_overview_page(repo)
    elif active_page == "Student Directory":
        _render_directory_page(repo)
    elif active_page == "Add Student":
        _render_add_student_page(repo)
    elif active_page == "Edit & Delete":
        _render_edit_delete_page(repo)
    elif active_page == "Import / Export & Data":
        _render_data_management_page(repo)


if __name__ == "__main__":
    main()

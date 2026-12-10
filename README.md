# Student Record Management System (Streamlit + SQLite)

A clean, local-first Student Record Management System built with **Streamlit**, **SQLite**, **Pandas**, and **Plotly**.

## Features

- **Overview & Analytics**: Real-time KPI summary cards and interactive Plotly charts (students & average GPA by department, enrollment status distribution, GPA histogram, and semester breakdown) plus Top Performers and Recently Updated views.
- **Student Directory**: Full-text search across Student ID, name, email, phone, and department; multi-facet filters (department, status, semester, GPA range, sorting); interactive table row selection with an XSS-safe student profile card; and one-click filtered CSV export.
- **Add Student**: Validated registration form with automatic sequential Student ID suggestion, optional custom department entry, and duplicate Student ID / Email protection.
- **Edit & Delete**: Update any student profile cleanly and delete records safely with explicit confirmation.
- **Import / Export & Data**: Full CSV export, downloadable CSV import template, bulk CSV upload with duplicate handling and per-row error reporting, and one-click reset to the 18 sample records.

## Project Structure

```text
├── app.py                   # Main Streamlit entry point & multi-view UI
├── requirements.txt         # Runtime dependencies
├── .streamlit/config.toml   # Theme and server defaults
├── data/students.db         # Auto-created SQLite database on first launch
├── src/
│   ├── analytics.py         # KPI metrics & Plotly chart builders
│   ├── database.py          # SQLite repository, schema, CRUD & search queries
│   ├── models.py            # Constants, normalization & field validation
│   ├── seed_data.py         # Initial 18 sample student records
│   └── ui_helpers.py        # DataFrame/CSV helpers & profile card HTML builder
└── tests/
    └── test_student_app.py  # Unit tests + Streamlit AppTest integration checks
```

## Quick Start

Activate the virtual environment and launch Streamlit:

```powershell
.venv\Scripts\activate
streamlit run app.py
```

Or run directly using the virtual environment executable:

```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

## Running Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

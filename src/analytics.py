"""KPI computation and interactive Plotly chart builders for student records."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.models import SEMESTERS, STATUSES

STATUS_COLORS: dict[str, str] = {
    "Active": "#10B981",
    "On Leave": "#F59E0B",
    "Graduated": "#2563EB",
    "Inactive": "#64748B",
}


def compute_summary_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute top-level KPI metrics from a list of student record dicts."""
    total = len(records)
    if total == 0:
        return {
            "total_students": 0,
            "active_students": 0,
            "graduated_students": 0,
            "avg_gpa": 0.0,
            "honors_count": 0,
            "department_count": 0,
        }

    active = sum(1 for r in records if r.get("status") == "Active")
    graduated = sum(1 for r in records if r.get("status") == "Graduated")
    honors = sum(1 for r in records if float(r.get("gpa", 0.0)) >= 3.5)
    avg_gpa = round(sum(float(r.get("gpa", 0.0)) for r in records) / total, 2)
    departments = {str(r.get("department", "")).strip() for r in records if r.get("department")}

    return {
        "total_students": total,
        "active_students": active,
        "graduated_students": graduated,
        "avg_gpa": avg_gpa,
        "honors_count": honors,
        "department_count": len(departments),
    }


def _empty_figure(message: str) -> go.Figure:
    """Create a clean placeholder figure when no data is available."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(size=14, color="#64748B"),
    )
    fig.update_layout(
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=20, r=20, t=36, b=20),
    )
    return fig


def build_department_chart(df: pd.DataFrame) -> go.Figure:
    """Build horizontal bar chart of student counts and average GPA by department."""
    if df.empty:
        return _empty_figure("No student records available for department breakdown.")

    summary = (
        df.groupby("department", as_index=False)
        .agg(student_count=("student_id", "count"), avg_gpa=("gpa", "mean"))
        .sort_values("student_count", ascending=True)
    )
    summary["avg_gpa"] = summary["avg_gpa"].round(2)

    fig = px.bar(
        summary,
        x="student_count",
        y="department",
        orientation="h",
        text="student_count",
        color="avg_gpa",
        color_continuous_scale="Blues",
        range_color=[2.0, 4.0],
        labels={
            "student_count": "Students",
            "department": "Department",
            "avg_gpa": "Avg GPA",
        },
        hover_data={"avg_gpa": ":.2f", "student_count": True},
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(
        title="Students & Average GPA by Department",
        height=340,
        margin=dict(l=16, r=28, t=46, b=16),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        coloraxis_colorbar=dict(title="Avg GPA", thickness=12),
        yaxis_title="",
        xaxis=dict(showgrid=True, gridcolor="#E2E8F0", dtick=1),
    )
    return fig


def build_status_chart(df: pd.DataFrame) -> go.Figure:
    """Build donut chart summarizing student enrollment statuses."""
    if df.empty:
        return _empty_figure("No student records available for status breakdown.")

    counts = (
        df["status"]
        .value_counts()
        .reindex([s for s in STATUSES if s in set(df["status"])], fill_value=0)
        .reset_index()
    )
    counts.columns = ["status", "count"]

    fig = px.pie(
        counts,
        names="status",
        values="count",
        hole=0.55,
        color="status",
        color_discrete_map=STATUS_COLORS,
    )
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        hovertemplate="%{label}: %{value} students (%{percent})<extra></extra>",
    )
    fig.update_layout(
        title="Enrollment Status Distribution",
        height=340,
        margin=dict(l=16, r=16, t=46, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5),
    )
    return fig


def build_gpa_histogram(df: pd.DataFrame) -> go.Figure:
    """Build GPA distribution histogram with a vertical mean indicator."""
    if df.empty:
        return _empty_figure("No student records available for GPA distribution.")

    mean_gpa = float(df["gpa"].mean())
    fig = px.histogram(
        df,
        x="gpa",
        nbins=12,
        range_x=[0.0, 4.05],
        color_discrete_sequence=["#2563EB"],
        labels={"gpa": "GPA (0.00 - 4.00)", "count": "Students"},
    )
    fig.update_traces(marker_line_color="#FFFFFF", marker_line_width=1.2)
    fig.add_vline(
        x=mean_gpa,
        line_width=2,
        line_dash="dash",
        line_color="#0F172A",
        annotation_text=f"Mean: {mean_gpa:.2f}",
        annotation_position="top right",
    )
    fig.update_layout(
        title="GPA Distribution",
        height=330,
        margin=dict(l=16, r=20, t=46, b=16),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        yaxis_title="Number of Students",
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor="#E2E8F0", dtick=1),
        bargap=0.08,
    )
    return fig


def build_semester_chart(df: pd.DataFrame) -> go.Figure:
    """Build bar chart of enrolled student counts across semesters 1 through 8."""
    if df.empty:
        return _empty_figure("No student records available for semester breakdown.")

    counts = (
        df["semester"]
        .value_counts()
        .reindex(list(SEMESTERS), fill_value=0)
        .reset_index()
    )
    counts.columns = ["semester", "count"]
    counts["semester_label"] = counts["semester"].apply(lambda s: f"Sem {s}")

    fig = px.bar(
        counts,
        x="semester_label",
        y="count",
        text="count",
        color_discrete_sequence=["#0EA5E9"],
        labels={"semester_label": "Semester", "count": "Students"},
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(
        title="Students by Semester",
        height=330,
        margin=dict(l=16, r=20, t=46, b=16),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis_title="",
        yaxis_title="Number of Students",
        yaxis=dict(showgrid=True, gridcolor="#E2E8F0", dtick=1),
    )
    return fig

"""Stage 4 - Interview Result dashboard.

While the stage is ``GENERATE_RESULT`` the component calls the evaluation
service (Groq-powered, or heuristic in offline demo mode). Once the report is
ready it is rendered as a dashboard and the stage becomes ``COMPLETED``.
"""
from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any

import streamlit as st

from services import evaluation_service
from services.evaluation_service import CATEGORY_LABELS, EvaluationError
from services.groq_service import GroqServiceError
from utils.helpers import (
    MODE_AVATAR,
    STAGE_COMPLETED,
    STAGE_GENERATE_RESULT,
    STAGE_INTERVIEW,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_GENERATING,
    clear_all_session,
    esc,
    format_duration,
    inline_html,
    reset_interview_state,
    truncate_text,
)

_CATEGORY_ICONS = {
    "technical_knowledge": "🧠",
    "answer_relevance": "🎯",
    "problem_solving": "🧩",
    "communication": "🗣️",
    "resume_knowledge": "📄",
}


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def _score_band(score: int) -> str:
    if score >= 85:
        return "Outstanding"
    if score >= 70:
        return "Strong performance"
    if score >= 55:
        return "Good foundation"
    if score >= 40:
        return "Developing"
    return "Needs practice"


def _format_generated_at(value: str | None) -> str:
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y · %H:%M UTC")
    except ValueError:
        return value


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text or "interview").strip("-").lower() or "interview"


def _score_ring(score: int) -> str:
    radius = 68
    circumference = 2 * math.pi * radius
    clamped = max(0, min(100, score))
    offset = circumference * (1 - clamped / 100.0)
    # Keep the ring on a single line: it is embedded inside the result-hero HTML block.
    return inline_html(f"""
    <div class="ring">
      <svg width="172" height="172" viewBox="0 0 168 168" role="img" aria-label="Overall score {clamped} out of 100">
        <defs>
          <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#8B5CF6"/>
            <stop offset="60%" stop-color="#6366F1"/>
            <stop offset="100%" stop-color="#22D3EE"/>
          </linearGradient>
        </defs>
        <circle cx="84" cy="84" r="{radius}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="13"/>
        <circle class="ring-arc" cx="84" cy="84" r="{radius}" fill="none" stroke="url(#ringGrad)" stroke-width="13"
                stroke-linecap="round" stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{offset:.1f}"
                style="--ring-full:{circumference:.1f}; --ring-target:{offset:.1f};" transform="rotate(-90 84 84)"/>
      </svg>
      <div class="ring-center">
        <div class="ring-value">{clamped}</div>
        <div class="ring-max">out of 100</div>
      </div>
    </div>
    """)


def _list_card(title: str, icon: str, items: list[str], css: str) -> str:
    rows = "".join(f'<li><span class="li-icon">{icon}</span><span>{esc(item)}</span></li>' for item in items)
    if not rows:
        rows = '<li><span class="li-icon">•</span><span class="muted">No items were generated for this section.</span></li>'
    return inline_html(f"""
    <div class="card card-tall">
      <div class="card-title">{esc(title)}</div>
      <ul class="result-list {css}">{rows}</ul>
    </div>
    """)


# ---------------------------------------------------------------------------
# Error state
# ---------------------------------------------------------------------------
def _render_error(error: str) -> None:
    s = st.session_state
    with st.container(border=True, key="card_report_error"):
        st.markdown('<div class="section-label">Step 4 · Interview Result</div>', unsafe_allow_html=True)
        st.error(f"**Report generation failed:** {error}")
        if s.responses:
            st.caption(
                f"Your {len(s.responses)} recorded answer(s) are still saved in this session — nothing was lost. "
                "Retry to generate the report."
            )
        else:
            st.caption("No answered questions were recorded, so there is nothing to evaluate yet.")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("🔄 Retry evaluation", type="primary", use_container_width=True, key="retry_evaluation"):
                s.final_report_error = None
                s.interview_status = STATUS_GENERATING
                st.rerun()
        with c2:
            if st.button("Start over", use_container_width=True, key="error_start_over"):
                s.final_report_error = None
                reset_interview_state()
                s.selected_role = None
                s.stage = STAGE_SELECT_ROLE if s.resume_data else STAGE_UPLOAD_RESUME
                st.rerun()


# ---------------------------------------------------------------------------
# Report dashboard
# ---------------------------------------------------------------------------
def _render_report(report: dict[str, Any]) -> None:
    s = st.session_state
    meta = report.get("metadata") or {}
    score = int(report.get("overall_score") or 0)
    candidate = meta.get("candidate_name") or "Candidate"
    role = meta.get("role") or s.selected_role or "Interview"
    num_questions = meta.get("num_questions") or len(report.get("question_feedback") or [])
    generated = _format_generated_at(meta.get("generated_at"))
    demo = bool(meta.get("demo_mode"))
    mode_label = "Live AI Avatar" if s.interview_mode == MODE_AVATAR else "Guided Voice Interview"
    band = _score_band(score)
    duration = _duration_seconds()

    st.markdown(
        inline_html(f"""
        <div class="card result-hero">
          <div class="result-copy">
            <div class="section-label">Interview Complete · Performance Report</div>
            <h1 class="result-title">{esc(candidate)}, here's your interview debrief</h1>
            <p class="muted" style="margin:10px 0 0">Target role: <b class="accent">{esc(role)}</b></p>
            <div class="result-badges">
              <span class="badge badge-green">✓ Interview completed</span>
              <span class="badge badge-purple">{esc(band)}</span>
              <span class="badge badge-muted">{esc(mode_label)}</span>
              <span class="badge badge-muted">{int(num_questions)} question{'s' if int(num_questions) != 1 else ''}</span>
              {f'<span class="badge badge-amber">Demo mode — heuristic scoring</span>' if demo else ''}
            </div>
            <div class="muted small" style="margin-top:12px">{esc(generated)}{f' · Duration {esc(format_duration(duration))}' if duration else ''}</div>
          </div>
          <div class="result-score">
            {_score_ring(score)}
            <div class="score-caption">Overall Performance Score</div>
          </div>
        </div>
        """),
        unsafe_allow_html=True,
    )

    # ---- Category-wise evaluation + Strengths --------------------------------
    cat_rows = ""
    for key, label in CATEGORY_LABELS.items():
        value = max(0, min(100, int(report.get(key) or 0)))
        icon = _CATEGORY_ICONS.get(key, "•")
        tone = "high" if value >= 75 else ("low" if value < 50 else "")
        cat_rows += inline_html(f"""
        <div class="cat-row">
          <div class="cat-top"><span>{icon} {esc(label)}</span><span class="cat-score">{value}<span class="cat-max">/100</span></span></div>
          <div class="bar"><div class="bar-fill {tone}" style="width:{value}%"></div></div>
        </div>
        """)
    category_card = inline_html(f"""
    <div class="card card-tall">
      <div class="card-title">Category-wise Evaluation</div>
      {cat_rows}
    </div>
    """)

    col_a, col_b = st.columns([1.05, 1], gap="medium")
    with col_a:
        st.markdown(category_card, unsafe_allow_html=True)
    with col_b:
        st.markdown(_list_card("Strengths", "✅", report.get("strengths") or [], "list-good"), unsafe_allow_html=True)

    col_c, col_d = st.columns(2, gap="medium")
    with col_c:
        st.markdown(
            _list_card("Areas of Improvement", "🔧", report.get("improvements") or [], "list-improve"),
            unsafe_allow_html=True,
        )
    with col_d:
        st.markdown(
            _list_card("Recommendations", "📚", report.get("recommendations") or [], "list-rec"),
            unsafe_allow_html=True,
        )

    # ---- Question-wise feedback ---------------------------------------------
    st.markdown(
        inline_html("""
        <div class="section-head">
          <div class="section-label">Detailed Review</div>
          <h2 class="section-title">Question-wise Feedback</h2>
          <p class="muted small">Review each question, what you answered, how it was evaluated and how to improve it next time.</p>
        </div>
        """),
        unsafe_allow_html=True,
    )

    feedback = report.get("question_feedback") or []
    responses = s.responses or []
    for i, fb in enumerate(feedback, start=1):
        q_score = max(0, min(100, int(fb.get("score") or 0)))
        category = ""
        if i - 1 < len(responses) and isinstance(responses[i - 1], dict):
            category = str(responses[i - 1].get("category") or "")
        title = f"Q{i} · {truncate_text(fb.get('question') or '', 78)}  —  {q_score}/100"
        with st.expander(title, expanded=(i == 1)):
            cat_badge = f'<span class="badge badge-purple">{esc(category)}</span>' if category else ""
            score_badge = f'<span class="badge {"badge-green" if q_score >= 75 else ("badge-amber" if q_score < 50 else "badge-purple")}">{q_score}/100</span>'
            st.markdown(
                inline_html(f"""
                <div class="fb-block">
                  <div class="fb-row">
                    <div class="fb-label">Interview Question {cat_badge}</div>
                    <div class="fb-q">{esc(fb.get("question") or "")}</div>
                  </div>
                  <div class="fb-row">
                    <div class="fb-label">Your Answer</div>
                    <div class="fb-a">{esc(fb.get("answer") or "")}</div>
                  </div>
                  <div class="fb-grid">
                    <div class="fb-panel">
                      <div class="fb-label">Evaluation {score_badge}</div>
                      <p>{esc(fb.get("evaluation") or "")}</p>
                    </div>
                    <div class="fb-panel">
                      <div class="fb-label">Suggested Improvement</div>
                      <p>{esc(fb.get("suggested_improvement") or "")}</p>
                    </div>
                  </div>
                </div>
                """),
                unsafe_allow_html=True,
            )

    # ---- Disclaimer ----------------------------------------------------------
    st.markdown(
        inline_html("""
        <div class="disclaimer">
          <b>About these scores:</b> this report is an indicative, AI-generated assessment of this practice interview
          (rule-based when running in offline demo mode) — not an objective measurement of employability. Feedback
          evaluates only the content of your answers, never your personality, confidence or appearance.
        </div>
        """),
        unsafe_allow_html=True,
    )

    # ---- Actions -------------------------------------------------------------
    markdown_report = evaluation_service.report_to_markdown(report)
    json_report = evaluation_service.report_to_json(report)
    filename = f"interview-report-{_slug(role)}"

    st.write("")
    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        st.download_button(
            "⬇ Download Markdown",
            data=markdown_report,
            file_name=f"{filename}.md",
            mime="text/markdown",
            use_container_width=True,
            key="download_report_md",
        )
    with c2:
        st.download_button(
            "⬇ Download JSON",
            data=json_report,
            file_name=f"{filename}.json",
            mime="application/json",
            use_container_width=True,
            key="download_report_json",
        )
    with c3:
        if st.button("🔁 Retake Interview", use_container_width=True, key="retake_interview"):
            reset_interview_state()
            s.stage = STAGE_SELECT_ROLE
            st.rerun()
    with c4:
        if st.button("✨ New Interview", type="primary", use_container_width=True, key="new_interview"):
            clear_all_session()
            st.rerun()


def _duration_seconds() -> int:
    s = st.session_state
    started = s.interview_started_at
    ended = s.interview_ended_at
    if started and ended:
        return max(0, int(ended - started))
    return 0


def _render_generating() -> None:
    """Friendly loading state shown while Aria evaluates the interview."""
    s = st.session_state
    answered = len(s.responses or [])
    role = s.selected_role or "your target role"
    st.markdown(
        f"""
        <div class="loader-card">
          <div class="loader-orb"><span></span></div>
          <div>
            <div class="loader-title">Aria is evaluating your interview…</div>
            <div class="loader-sub">Reviewing {answered} answer{'s' if answered != 1 else ''} for <b>{esc(role)}</b> and building your
            personalised report with category scores, strengths, areas to improve and question-wise feedback.</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def render_result_dashboard() -> None:
    """Generate (if needed) and render the final interview report."""
    s = st.session_state

    if not s.selected_role or not s.resume_data:
        s.stage = STAGE_UPLOAD_RESUME
        st.rerun()
        return

    if s.stage == STAGE_INTERVIEW and not s.responses:
        st.rerun()
        return

    # ---- Generation phase ----------------------------------------------------
    if not s.final_report:
        if s.final_report_error:
            _render_error(s.final_report_error)
            return

        _render_generating()
        with st.spinner("Aria is evaluating your interview and preparing your report..."):
            try:
                report = evaluation_service.generate_final_report(
                    role=s.selected_role,
                    resume_data=s.resume_data,
                    responses=s.responses,
                    transcript_text=s.transcript_text,
                    candidate_name=(s.resume_data or {}).get("name"),
                )
            except (EvaluationError, GroqServiceError) as exc:
                s.final_report_error = str(exc)
                s.interview_status = STATUS_FAILED
                st.rerun()
            except Exception as exc:  # defensive: never lose the candidate's answers on an unexpected error
                s.final_report_error = f"Unexpected error: {exc}"
                s.interview_status = STATUS_FAILED
                st.rerun()
        s.final_report = report
        s.report_demo_mode = bool((report.get("metadata") or {}).get("demo_mode"))
        s.interview_status = STATUS_COMPLETED
        s.final_report_error = None
        s.stage = STAGE_COMPLETED
        st.rerun()

    s.stage = STAGE_COMPLETED
    _render_report(s.final_report)

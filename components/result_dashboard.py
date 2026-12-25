"""Completion screen + Stage 4 - Interview Result dashboard."""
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
    STAGE_INTERVIEW_DONE,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_GENERATING,
    clear_all_session,
    esc,
    format_duration,
    get_interview_config,
    inline_html,
    reset_interview_state,
    truncate_text,
)

_CATEGORY_ICONS = {
    "technical_knowledge": "psychology",
    "answer_relevance": "target",
    "problem_solving": "extension",
    "communication": "record_voice_over",
    "resume_knowledge": "description",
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


def _list_card(title: str, icon: str, items: list[str], css: str, *, material: bool = False) -> str:
    icon_tag = f'<span class="li-icon mi">{esc(icon)}</span>' if material else f'<span class="li-icon">{icon}</span>'
    rows = "".join(f'<li>{icon_tag}<span>{esc(item)}</span></li>' for item in items)
    if not rows:
        rows = f'<li>{icon_tag}<span class="muted">No items were generated for this section.</span></li>'
    return inline_html(f"""
    <div class="card card-tall">
      <div class="card-title">{esc(title)}</div>
      <ul class="result-list {css}">{rows}</ul>
    </div>
    """)


def _score_cards(report: dict[str, Any]) -> str:
    """Return the 5 category score cards with progress bars as one HTML block."""
    cards = ""
    for key, label in CATEGORY_LABELS.items():
        value = max(0, min(100, int(report.get(key) or 0)))
        icon = _CATEGORY_ICONS.get(key, "insights")
        tone = "high" if value >= 75 else ("low" if value < 50 else "")
        icon_tone = "green" if value >= 75 else ("amber" if value < 50 else "")
        cards += inline_html(f"""
        <div class="score-card">
          <div class="score-card-top">
            <div class="icon-box {icon_tone}"><span class="mi">{icon}</span></div>
            <div class="score-card-value">{value}<span>/100</span></div>
          </div>
          <div class="score-card-label">{esc(label)}</div>
          <div class="bar"><div class="bar-fill {tone}" style="width:{value}%"></div></div>
        </div>
        """)
    return f'<div class="score-grid">{cards}</div>'


def _duration_seconds() -> int:
    s = st.session_state
    started = s.interview_started_at
    ended = s.interview_ended_at
    if started and ended:
        return max(0, int(ended - started))
    return 0


# ---------------------------------------------------------------------------
# Completion screen (between the interview and report generation)
# ---------------------------------------------------------------------------
def render_interview_completion() -> None:
    """Professional completion screen with a guarded Generate Report action."""
    s = st.session_state
    if not s.selected_role or not s.resume_data:
        s.stage = STAGE_UPLOAD_RESUME
        st.rerun()
        return

    s.stage = STAGE_INTERVIEW_DONE
    config = get_interview_config()
    answered = len(s.responses or [])
    duration = _duration_seconds()
    role = s.selected_role
    mode_label = "Live AI Avatar" if s.interview_mode == MODE_AVATAR else "Guided Voice Interview"
    candidate = (s.resume_data or {}).get("name") or "Candidate"
    duration_label = format_duration(duration) if duration else "00:00"

    st.markdown(
        inline_html(
            f"""
            <div class="completion-wrap">
              <div class="completion-hero">
                <div class="completion-icon"><span class="mi">task_alt</span></div>
                <div class="section-label">Interview Complete</div>
                <h1>Great work, {esc(candidate)} — you finished your interview</h1>
                <p>Your responses for the <b class="accent">{esc(role)}</b> role are saved in this session.
                Generate your report to see an overall score, category breakdown, AI summary and question-wise
                feedback. Evaluation looks at answer content only — never appearance or personality.</p>
                <div class="completion-stats">
                  <div class="completion-stat">
                    <div class="k"><span class="mi">timer</span>Total duration</div>
                    <div class="v">{esc(duration_label)}</div>
                  </div>
                  <div class="completion-stat">
                    <div class="k"><span class="mi">help</span>Questions answered</div>
                    <div class="v">{answered} of {config['num_questions']}</div>
                  </div>
                  <div class="completion-stat">
                    <div class="k"><span class="mi">category</span>Interview format</div>
                    <div class="v">{esc(config['interview_type'])} · {esc(config['difficulty'])}</div>
                  </div>
                  <div class="completion-stat">
                    <div class="k"><span class="mi">mic</span>Interview mode</div>
                    <div class="v" style="font-size:.92rem">{esc(mode_label)}</div>
                  </div>
                </div>
              </div>
              <div class="completion-next">
                <div class="icon-box"><span class="mi">auto_awesome</span></div>
                <div>
                  <div class="summary-card-title" style="margin-bottom:2px">What happens next</div>
                  <ul>
                    <li>Aria reviews each answer and scores Technical Knowledge, Communication, Problem-Solving,
                    Answer Relevance and Resume Knowledge.</li>
                    <li>You get an overall score out of 100, strengths, areas to improve, recommended learning topics
                    and question-by-question feedback.</li>
                    <li>Report generation runs once — duplicate clicks are ignored, and your answers stay safe if it fails.</li>
                  </ul>
                </div>
              </div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    if s.interview_demo_mode:
        st.markdown(
            '<div class="notice notice-amber"><span class="mi">bolt</span> <b>Offline demo mode:</b> the report '
            "uses rule-based heuristic scoring. Add <code>GROQ_API_KEY</code> to <code>.env</code> for AI-generated "
            "evaluation and summaries.</div>",
            unsafe_allow_html=True,
        )

    st.write("")
    if st.button(
        "Generate Interview Report",
        type="primary",
        icon=":material/auto_awesome:",
        width="stretch",
        key="generate_report_btn",
        disabled=answered == 0 or bool(s.report_generation_started),
    ):
        if not s.report_generation_started and answered > 0:
            s.report_generation_started = True
            s.interview_status = STATUS_GENERATING
            s.final_report_error = None
            s.stage = STAGE_GENERATE_RESULT
            st.rerun()

    if answered == 0:
        st.warning("No answered questions were recorded, so a report cannot be generated.")
    else:
        st.caption(
            "Click once to start. Generation may take a few seconds while Aria reviews your answers."
        )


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
            if st.button(
                "Retry evaluation",
                type="primary",
                icon=":material/refresh:",
                width="stretch",
                key="retry_evaluation",
            ):
                s.final_report_error = None
                s.report_generation_started = True
                s.interview_status = STATUS_GENERATING
                s.stage = STAGE_GENERATE_RESULT
                st.rerun()
        with c2:
            if st.button(
                "Start over",
                icon=":material/replay:",
                width="stretch",
                key="error_start_over",
            ):
                s.final_report_error = None
                reset_interview_state()
                s.selected_role = "Software Engineer"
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

    # ---- Final AI summary ----------------------------------------------------
    summary = str(report.get("summary") or "").strip()
    if summary:
        st.markdown(
            inline_html(f"""
            <div class="summary-card">
              <div class="icon-box cyan"><span class="mi">auto_awesome</span></div>
              <div>
                <div class="summary-card-title">Final AI Summary</div>
                <p>{esc(summary)}</p>
              </div>
            </div>
            """),
            unsafe_allow_html=True,
        )

    # ---- Category score cards ------------------------------------------------
    st.markdown(
        inline_html("""
        <div class="section-head" style="margin-top:18px;margin-bottom:10px">
          <div class="section-label">Performance Breakdown</div>
          <h2 class="section-title" style="font-size:1.28rem">Category Scores</h2>
        </div>
        """),
        unsafe_allow_html=True,
    )
    st.markdown(_score_cards(report), unsafe_allow_html=True)

    # ---- Strengths + improvements -------------------------------------------
    col_a, col_b = st.columns(2, gap="medium")
    with col_a:
        st.markdown(
            _list_card("Strengths", "verified", report.get("strengths") or [], "list-good", material=True),
            unsafe_allow_html=True,
        )
    with col_b:
        st.markdown(
            _list_card("Areas of Improvement", "build", report.get("improvements") or [], "list-improve", material=True),
            unsafe_allow_html=True,
        )

    # ---- Recommended learning topics ----------------------------------------
    st.markdown(
        _list_card(
            "Recommended Learning Topics",
            "school",
            report.get("recommendations") or [],
            "list-rec",
            material=True,
        ),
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
            "Download Markdown",
            data=markdown_report,
            file_name=f"{filename}.md",
            mime="text/markdown",
            icon=":material/download:",
            width="stretch",
            key="download_report_md",
        )
    with c2:
        st.download_button(
            "Download JSON",
            data=json_report,
            file_name=f"{filename}.json",
            mime="application/json",
            icon=":material/data_object:",
            width="stretch",
            key="download_report_json",
        )
    with c3:
        if st.button(
            "Retake Interview",
            icon=":material/replay:",
            width="stretch",
            key="retake_interview",
        ):
            reset_interview_state()
            s.stage = STAGE_SELECT_ROLE
            st.rerun()
    with c4:
        if st.button(
            "New Interview",
            type="primary",
            icon=":material/add:",
            width="stretch",
            key="new_interview",
        ):
            clear_all_session()
            st.rerun()


def _render_generating() -> None:
    """Friendly loading state shown while Aria evaluates the interview."""
    s = st.session_state
    answered = len(s.responses or [])
    role = s.selected_role or "your target role"
    st.markdown(
        inline_html(
            f"""
            <div class="completion-wrap">
              <div class="loader-card" style="margin-top:40px">
                <div class="loader-orb"><span></span></div>
                <div>
                  <div class="loader-title">Aria is evaluating your interview…</div>
                  <div class="loader-sub">Reviewing {answered} answer{'s' if answered != 1 else ''} for
                  <b>{esc(role)}</b> and building your personalised report with category scores, an AI summary,
                  strengths, areas to improve and question-wise feedback.</div>
                </div>
              </div>
            </div>
            """
        ),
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

    if s.stage == STAGE_INTERVIEW_DONE:
        render_interview_completion()
        return

    if s.stage == STAGE_INTERVIEW and not s.responses:
        st.rerun()
        return

    # ---- Generation phase ----------------------------------------------------
    if not s.final_report:
        if s.final_report_error:
            _render_error(s.final_report_error)
            return

        if s.stage != STAGE_GENERATE_RESULT:
            s.stage = STAGE_GENERATE_RESULT
        s.report_generation_started = True
        _render_generating()
        with st.spinner("Aria is evaluating your interview and preparing your report..."):
            try:
                report = evaluation_service.generate_final_report(
                    role=s.selected_role,
                    resume_data=s.resume_data,
                    responses=s.responses,
                    transcript_text=s.transcript_text,
                    candidate_name=(s.resume_data or {}).get("name"),
                    interview_config=get_interview_config(),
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

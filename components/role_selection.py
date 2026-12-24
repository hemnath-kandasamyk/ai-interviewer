"""Stage 2 - Job Role Selection component."""
from __future__ import annotations

import streamlit as st

from utils.helpers import (
    CUSTOM_ROLE_OPTION,
    MODE_AVATAR,
    MODE_GUIDED,
    ROLE_OPTIONS,
    STAGE_INTERVIEW,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    esc,
    get_settings,
    new_interview_id,
    reset_interview_state,
    truncate_text,
)
from utils.validators import validate_role

_MODE_AVATAR_LABEL = "Live AI Avatar — face-to-face video"
_MODE_GUIDED_LABEL = "Guided Voice Interview — built-in voice"


def _render_resume_mini(resume_data: dict) -> None:
    name = resume_data.get("name") or "Candidate"
    skills = (resume_data.get("technical_skills") or [])[:8]
    chips = "".join(f'<span class="chip chip-sm">{esc(skill)}</span>' for skill in skills)
    if not chips:
        chips = '<span class="muted small">No skills extracted</span>'
    st.markdown(
        f"""
        <div class="card">
          <div class="card-title">Candidate Profile</div>
          <div class="mini-title" style="font-size:1.05rem">{esc(name)}</div>
          <p class="muted small" style="margin:6px 0 10px;line-height:1.6">{esc(truncate_text(resume_data.get("summary") or "", 170))}</p>
          <div class="chips">{chips}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_blueprint(question_limit: int, max_duration: int) -> None:
    categories = ["Introduction", "Technical", "Resume-Based", "Project-Based", "Scenario-Based", "Problem-Solving"]
    chips = "".join(f'<span class="chip chip-sm">{esc(c)}</span>' for c in categories)
    st.markdown(
        f"""
        <div class="card">
          <div class="card-title">Interview Blueprint</div>
          <div class="stat-row">
            <div class="stat-box"><div class="stat-value">{question_limit}</div><div class="stat-label">Questions</div></div>
            <div class="stat-box"><div class="stat-value">{max_duration}<span style="font-size:.8rem"> min</span></div><div class="stat-label">Max duration</div></div>
            <div class="stat-box"><div class="stat-value" style="font-size:1.05rem">Intermediate</div><div class="stat-label">Difficulty</div></div>
          </div>
          <div class="card-title" style="margin-top:14px">Question categories</div>
          <div class="chips">{chips}</div>
          <p class="muted small" style="margin-top:12px;line-height:1.6">One question at a time. Follow-up questions adapt to your answers, and the interview ends automatically after {question_limit} questions.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_privacy() -> None:
    st.markdown(
        """
        <div class="card">
          <div class="card-title">Privacy & Consent</div>
          <ul class="consent-list">
            <li>Your resume is processed in memory for this session only — no permanent copy is stored by the app.</li>
            <li>Microphone access is requested only after you give explicit consent in the interview room.</li>
            <li>Answers are evaluated on content only — never on appearance, confidence or personality.</li>
            <li>Scores are indicative practice feedback, not an objective measure of employability.</li>
          </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_mode_description(mode: str) -> None:
    if mode == MODE_AVATAR:
        body = (
            "🎥 <b>Live AI Avatar:</b> Aria appears as a real-time talking video avatar with two-way voice. "
            "Your microphone (and camera, if your browser asks) is used inside the avatar room — headphones give the "
            "most natural conversation. After the call, your transcript is evaluated by Groq."
        )
    else:
        body = (
            "🎙️ <b>Guided Voice Interview:</b> Aria speaks each question aloud, you answer with your microphone or by "
            "typing, and follow-up questions adapt to your answers. No camera needed — and you can type at any time."
        )
    st.markdown(f'<div class="notice" style="margin-top:4px">{body}</div>', unsafe_allow_html=True)


def render_role_selection() -> None:
    """Render the job role input, interview mode selection and Start Interview action."""
    s = st.session_state
    if not s.resume_data:
        s.stage = STAGE_UPLOAD_RESUME
        st.rerun()
        return

    s.stage = STAGE_SELECT_ROLE
    settings = get_settings()

    st.markdown(
        """
        <div class="page-head">
          <div class="section-label">Step 2 · Job Role Selection</div>
          <h1 class="page-title">Which role are you preparing for?</h1>
          <p class="page-sub">Pick a role below or enter a custom one. The AI interviewer will tailor every question to
          this role and to the skills, projects and experience on your resume.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.15, 1], gap="medium")

    with left:
        with st.container(border=True, key="card_role"):
            st.selectbox(
                "Select your desired job role",
                options=ROLE_OPTIONS + [CUSTOM_ROLE_OPTION],
                key="role_select",
            )
            choice = st.session_state.get("role_select") or ROLE_OPTIONS[0]

            custom_role = ""
            if choice == CUSTOM_ROLE_OPTION:
                custom_role = st.text_input(
                    "Enter your custom job role",
                    key="custom_role_input",
                    placeholder="e.g. DevOps Engineer, Cloud Architect, QA Automation Engineer",
                    max_chars=80,
                )
            role = (custom_role or "").strip() if choice == CUSTOM_ROLE_OPTION else choice

            st.markdown(
                f"""
                <div class="role-preview">
                  <div class="role-preview-icon">🎯</div>
                  <div>
                    <div class="muted small">You will be interviewed for</div>
                    <div class="role-preview-name">{esc(role or "Your selected role")}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown('<div class="section-label" style="margin-top:20px">Interview Mode</div>', unsafe_allow_html=True)
            mode = MODE_GUIDED

            if settings.beyond_available:
                mode_label = st.radio(
                    "Choose how you want to be interviewed",
                    options=[_MODE_AVATAR_LABEL, _MODE_GUIDED_LABEL],
                    index=0,
                    key="mode_radio",
                    label_visibility="collapsed",
                )
                mode = MODE_AVATAR if (mode_label or "").startswith("Live") else MODE_GUIDED
                _render_mode_description(mode)
            else:
                st.markdown(
                    '<div class="notice">🎥 <b>Live AI Avatar (Beyond Presence)</b> is available once '
                    "<code>BEYOND_API_KEY</code> is added to <code>.env</code>. You can still complete the full voice "
                    "interview in Guided mode right now.</div>",
                    unsafe_allow_html=True,
                )
                _render_mode_description(MODE_GUIDED)

            if settings.demo_mode:
                st.markdown(
                    '<div class="notice notice-amber">⚡ Demo mode is active (no <code>GROQ_API_KEY</code>). '
                    "Questions and evaluation are simulated with built-in heuristics.</div>",
                    unsafe_allow_html=True,
                )

            st.write("")
            if st.button("🎬 Start Interview", type="primary", use_container_width=True, key="start_interview"):
                valid, error = validate_role(role)
                if not valid:
                    st.error(error)
                else:
                    reset_interview_state()
                    s.selected_role = role
                    s.interview_mode = mode
                    s.interview_id = new_interview_id()
                    s.stage = STAGE_INTERVIEW
                    st.rerun()

        if st.button("← Change Resume", use_container_width=True, key="back_to_resume"):
            s.stage = STAGE_UPLOAD_RESUME
            st.rerun()

    with right:
        _render_resume_mini(s.resume_data)
        _render_blueprint(settings.question_limit, settings.max_duration_minutes)
        _render_privacy()

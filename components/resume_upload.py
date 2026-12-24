"""Stage 1 - Resume Upload component (landing page, PDF validation, AI analysis)."""
from __future__ import annotations

import streamlit as st

from services import groq_service, resume_parser
from services.groq_service import GroqServiceError
from utils.helpers import (
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    esc,
    get_settings,
    reset_interview_state,
    truncate_text,
)
from utils.validators import validate_resume_file


def _reset_resume_state() -> None:
    s = st.session_state
    s.resume_data = None
    s.resume_text = None
    s.resume_file_hash = None
    s.resume_analysis_error = None
    s.resume_demo_mode = False
    s.selected_role = None
    reset_interview_state()


def _chips(items: list[str], limit: int = 30, extra_class: str = "") -> str:
    items = [str(i).strip() for i in (items or []) if str(i).strip()][:limit]
    if not items:
        return '<span class="muted small">None extracted</span>'
    return "".join(f'<span class="chip {extra_class}">{esc(item)}</span>' for item in items)


def _bullets(items: list[str], limit: int = 6) -> str:
    items = [str(i).strip() for i in (items or []) if str(i).strip()][:limit]
    if not items:
        return '<div class="muted small">None extracted</div>'
    return "".join(f'<div class="bullet-row"><span class="bullet-dot"></span><span>{esc(item)}</span></div>' for item in items)


def _initials(name: str) -> str:
    parts = [p for p in (name or "Candidate").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "C").upper()


def _render_hero() -> None:
    steps = [
        ("1", "Upload resume", "PDF · analysed in memory"),
        ("2", "Choose role", "Role + interview mode"),
        ("3", "AI interview", "Voice · follow-up questions"),
        ("4", "Performance report", "Scores · feedback · tips"),
    ]
    steps_html = "".join(
        f'<div class="flow-step"><span class="flow-num">{num}</span>'
        f'<div><div class="flow-name">{esc(name)}</div><div class="flow-sub">{esc(sub)}</div></div></div>'
        for num, name, sub in steps
    )
    st.markdown(
        f"""
        <div class="hero">
          <div class="hero-eyebrow"><span class="eyebrow-dot"></span> AI-Powered Mock Interviews</div>
          <h1>Face-to-face practice with your <span class="grad-text">personal AI interviewer</span></h1>
          <p class="hero-sub">Upload your resume, pick a role, and sit a realistic voice interview with a virtual AI
          interviewer. Get personalised questions built from your resume — then an instant performance report with
          scores, strengths and a clear improvement plan.</p>
          <div class="hero-pills">
            <span class="pill">📄 PDF resume analysis</span>
            <span class="pill">🎯 Role-specific questions</span>
            <span class="pill">🎙️ Voice interview</span>
            <span class="pill">📊 Instant performance report</span>
          </div>
          <div class="flow-steps">{steps_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_resume_summary(d: dict) -> None:
    name = d.get("name") or "Candidate"
    contact_parts = [p for p in [d.get("email"), d.get("phone")] if p]
    contact = "  ·  ".join(esc(p) for p in contact_parts) or "No contact details found"

    projects = d.get("projects") or []
    experience = d.get("work_experience") or []
    education = d.get("education") or []
    certifications = d.get("certifications") or []
    skills = d.get("technical_skills") or []
    languages = d.get("programming_languages") or []

    stats = [
        (len(skills), "Technical skills"),
        (len(projects), "Projects"),
        (len(experience), "Experience"),
        (len(education), "Education"),
    ]
    stats_html = "".join(
        f'<div class="summary-stat"><b>{count}</b><span>{esc(label)}</span></div>' for count, label in stats
    )

    st.markdown(
        f"""
        <div class="card summary-head">
          <div class="summary-avatar">{esc(_initials(name))}</div>
          <div class="summary-id">
            <div class="section-label">Resume analysed</div>
            <h2 class="summary-name">{esc(name)}</h2>
            <div class="muted small">{contact}</div>
          </div>
          <div class="status-pill">✓ Resume ready</div>
          <div class="summary-stats">{stats_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    summary = d.get("summary") or ""
    if summary:
        st.markdown(
            f"""
            <div class="card">
              <div class="card-title">Professional Summary</div>
              <p class="body-text">{esc(summary)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    col_a, col_b = st.columns([1.2, 1], gap="medium")
    with col_a:
        st.markdown(
            f"""
            <div class="card card-tall">
              <div class="card-title">Technical Skills</div>
              <div class="chips">{_chips(skills, 30)}</div>
              <div class="card-title" style="margin-top:18px">Programming Languages</div>
              <div class="chips">{_chips(languages, 15, "chip-cyan")}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_b:
        st.markdown(
            f"""
            <div class="card card-tall">
              <div class="card-title">Education</div>
              {_bullets(education, 5)}
              <div class="card-title" style="margin-top:18px">Certifications</div>
              {_bullets(certifications, 5)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    col_c, col_d = st.columns(2, gap="medium")
    with col_c:
        if projects:
            items = ""
            for p in projects[:5]:
                tech = "".join(f'<span class="chip chip-sm">{esc(t)}</span>' for t in (p.get("technologies") or [])[:8])
                items += (
                    '<div class="mini-item">'
                    f'<div class="mini-title">{esc(p.get("title") or "Project")}</div>'
                    f'<div class="mini-desc">{esc(truncate_text(p.get("description") or "", 220))}</div>'
                    f'<div class="chips" style="margin-top:8px">{tech}</div>'
                    "</div>"
                )
        else:
            items = '<div class="muted small">No projects were identified on the resume.</div>'
        st.markdown(
            f'<div class="card card-tall"><div class="card-title">Projects</div>{items}</div>',
            unsafe_allow_html=True,
        )
    with col_d:
        if experience:
            items = ""
            for x in experience[:5]:
                meta = " · ".join(part for part in [x.get("company"), x.get("duration")] if part)
                items += (
                    '<div class="mini-item">'
                    f'<div class="mini-title">{esc(x.get("role") or "Experience")}</div>'
                    + (f'<div class="mini-meta">{esc(meta)}</div>' if meta else "")
                    + f'<div class="mini-desc">{esc(truncate_text(x.get("description") or "", 220))}</div>'
                    "</div>"
                )
        else:
            items = '<div class="muted small">No work experience was identified on the resume.</div>'
        st.markdown(
            f'<div class="card card-tall"><div class="card-title">Work Experience</div>{items}</div>',
            unsafe_allow_html=True,
        )


def _render_upload_card(settings) -> object:
    """Render the resume upload card and return the validated uploaded file (or None)."""
    s = st.session_state
    with st.container(border=True, key="card_upload"):
        st.markdown(
            """
            <div class="section-label">Step 1 · Resume Upload</div>
            <div class="h3" style="margin-bottom:4px">Upload your resume as a PDF</div>
            <p class="muted small" style="margin:0 0 12px">We read the text in memory, pull out your skills, projects and
            experience, and tailor the interview to your profile. Nothing is stored permanently.</p>
            """,
            unsafe_allow_html=True,
        )
        uploaded = st.file_uploader(
            "Upload your resume (PDF only)",
            type=["pdf"],
            accept_multiple_files=False,
            key="resume_uploader",
            help=f"Text-based PDF, up to {settings.resume_max_mb:g} MB. Your file is processed in memory and never stored permanently.",
        )

        if uploaded is None:
            # Uploader cleared -> discard previous resume and downstream state
            if s.resume_data or s.resume_text or s.resume_file_hash:
                _reset_resume_state()
            st.markdown(
                f'<div class="small muted" style="margin-top:8px">📎 PDF only · Text-based resumes work best · Max {settings.resume_max_mb:g} MB</div>',
                unsafe_allow_html=True,
            )
            return None

        data = uploaded.getvalue()
        valid, error = validate_resume_file(uploaded.name, data, settings.resume_max_mb)
        if not valid:
            if s.resume_data or s.resume_text or s.resume_file_hash:
                _reset_resume_state()
            st.error(f"**Invalid resume:** {error}")
            return None

        file_hash = resume_parser.resume_file_hash(data)
        if s.resume_file_hash != file_hash:
            # New file uploaded: reset any previous analysis
            s.resume_data = None
            s.resume_text = None
            s.resume_file_hash = file_hash
            s.resume_analysis_error = None
            s.resume_demo_mode = False
            s.selected_role = None
            reset_interview_state()

        # ---- Extract text (PyMuPDF, in memory) -----------------------------
        if not s.resume_data and s.resume_text is None and not s.resume_analysis_error:
            try:
                with st.spinner("Reading your PDF resume..."):
                    s.resume_text = resume_parser.extract_text_from_pdf(data)
            except resume_parser.ResumeParseError as exc:
                st.error(f"**Could not read resume:** {exc}")
                s.resume_file_hash = None  # allow re-upload of a fixed file
                return None

        # ---- Analyse resume with Groq (or heuristic fallback in demo mode) --
        if not s.resume_data:
            if s.resume_analysis_error:
                st.error(f"**Resume analysis failed:** {s.resume_analysis_error}")
                st.caption(
                    "Your PDF is still loaded and your resume text is preserved. Retry the analysis or upload a different file."
                )
                if st.button("Retry analysis", type="primary", key="retry_resume_analysis"):
                    s.resume_analysis_error = None
                    st.rerun()
                return None

            try:
                spinner_text = (
                    "Analysing your resume with AI..." if settings.ai_available else "Extracting resume information..."
                )
                with st.spinner(spinner_text):
                    resume_data = groq_service.analyze_resume(s.resume_text)
            except GroqServiceError as exc:
                s.resume_analysis_error = str(exc)
                st.rerun()
            else:
                s.resume_data = resume_data
                s.resume_demo_mode = bool(resume_data.get("demo_mode"))
                s.resume_analysis_error = None

        return uploaded


def render_resume_upload() -> None:
    """Render the landing page + resume upload / analysis flow."""
    settings = get_settings()
    s = st.session_state
    s.stage = STAGE_UPLOAD_RESUME

    _render_hero()

    if settings.demo_mode:
        st.markdown(
            '<div class="notice notice-amber">⚡ <b>Offline demo mode:</b> no <code>GROQ_API_KEY</code> is configured yet, '
            "so resume extraction and the interview use built-in heuristics. Add your key to <code>.env</code> and restart "
            "the app for the full AI experience.</div>",
            unsafe_allow_html=True,
        )

    _render_upload_card(settings)

    if not s.resume_data:
        return

    if s.resume_demo_mode:
        st.info(
            "Offline demo mode: this summary was extracted with built-in heuristics, not the Groq AI model. "
            "Add GROQ_API_KEY to .env to enable AI resume analysis."
        )

    st.markdown(
        '<div class="section-label" style="margin-top:18px">Extracted Candidate Information</div>',
        unsafe_allow_html=True,
    )
    _render_resume_summary(s.resume_data)

    st.write("")
    left, right = st.columns([2, 1.2], gap="medium")
    with left:
        if st.button("Continue to Role Selection →", type="primary", use_container_width=True, key="continue_to_role"):
            s.stage = STAGE_SELECT_ROLE
            st.rerun()
    with right:
        st.caption("Upload a different PDF above at any time to replace this analysis.")

"""Landing page + Stage 1 - Resume Upload (PDF validation, preview, AI analysis)."""
from __future__ import annotations

import streamlit as st

from services import groq_service, resume_parser
from services.groq_service import GroqServiceError
from utils.helpers import (
    DEFAULT_ROLE,
    STAGE_LANDING,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    esc,
    format_file_size,
    get_settings,
    inline_html,
    load_asset_text,
    normalize_interview_config,
    reset_interview_state,
    truncate_text,
)
from utils.validators import validate_resume_file


# ---------------------------------------------------------------------------
# Landing page
# ---------------------------------------------------------------------------
def _landing_feature_cards() -> str:
    features = [
        ("auto_awesome", "AI-powered interviews", "A realistic, structured interview experience that adapts to your answers."),
        ("description", "Resume-based questions", "Questions grounded in your actual projects, skills and experience."),
        ("smart_display", "Real-time AI avatar interaction", "Speak naturally with Aria through live voice or a video avatar."),
        ("monitoring", "Instant interview evaluation", "Get scores, strengths, gaps and a clear learning plan right away."),
    ]
    return "".join(
        inline_html(
            f"""
            <div class="land-feature">
              <div class="icon-box"><span class="mi">{icon}</span></div>
              <h3>{esc(title)}</h3>
              <p>{esc(desc)}</p>
            </div>
            """
        )
        for icon, title, desc in features
    )


def _landing_steps() -> str:
    steps = [
        ("1", "Upload your resume", "Drop in a text-based PDF. We extract your profile in memory."),
        ("2", "Choose role & format", "Pick from 12 roles or set a custom one, then tune the interview."),
        ("3", "Sit the interview", "Answer by voice or text in a focused full-screen interview room."),
        ("4", "Review your report", "See your score, AI summary, question feedback and learning topics."),
    ]
    return "".join(
        inline_html(
            f"""
            <div class="land-step">
              <div class="land-step-num">{num}</div>
              <h3>{esc(title)}</h3>
              <p>{esc(desc)}</p>
            </div>
            """
        )
        for num, title, desc in steps
    )


def render_landing() -> None:
    """Professional landing page with a prominent Start Interview action."""
    st.session_state.stage = STAGE_LANDING
    logo = load_asset_text("logo.svg")

    st.markdown(
        inline_html(
            f"""
            <div class="landing-mode-marker"></div>
            <nav class="land-nav">
              <a class="land-brand" href="#start">
                <span class="side-logo">{logo}</span>
                <span class="land-brand-text">AI <span>Interviewer</span></span>
              </a>
              <div class="land-links">
                <a href="#features">Features</a>
                <a href="#how-it-works">How it works</a>
                <a class="land-nav-cta" href="#start">Start Interview</a>
              </div>
            </nav>
            """
        ),
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.12, 1], gap="large", vertical_alignment="center")

    with left:
        st.markdown(
            inline_html(
                """
                <div id="start" class="land-hero-copy">
                  <div class="land-hero-eyebrow"><span class="eyebrow-dot"></span> AI-Powered Mock Interviews</div>
                  <h1>Practice real interviews with your <span class="grad-text">personal AI interviewer</span></h1>
                  <p>Upload your resume, choose a role and interview configuration, then sit a realistic voice or
                  video interview with Aria. Get instant, content-only evaluation with practical next steps.</p>
                  <div class="land-hero-points">
                    <span><span class="mi">check_circle</span> Resume-personalised questions</span>
                    <span><span class="mi">check_circle</span> Voice or live AI avatar</span>
                    <span><span class="mi">check_circle</span> Instant performance report</span>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        if st.button(
            "Start Interview",
            type="primary",
            icon=":material/arrow_forward:",
            width="stretch",
            key="landing_start",
        ):
            st.session_state.stage = STAGE_UPLOAD_RESUME
            st.rerun()
        st.caption("Free practice · No sign-up · Your resume stays in this browser session only")

    with right:
        avatar_svg = load_asset_text("avatar.svg")
        st.markdown(
            inline_html(
                f"""
                <div class="land-mock">
                  <div class="land-mock-top">
                    <span class="land-mock-label"><span class="live-dot"></span> Live mock interview</span>
                    <span class="badge badge-purple">AI Interviewer</span>
                  </div>
                  <div class="land-mock-cam">
                    <div class="avatar-frame">{avatar_svg}</div>
                    <div class="land-mock-name"><span class="live-dot"></span> Aria <span class="muted" style="font-weight:500;font-size:.8rem">· AI Interviewer</span></div>
                    <div class="land-wave"><i></i><i></i><i></i><i></i><i></i><i></i></div>
                  </div>
                  <div class="land-mock-q">
                    <div class="tagline">Question 03 · Resume-Based</div>
                    <p>“I noticed your Budget Tracker project — could you walk me through your contribution and the
                    biggest technical challenge you solved?”</p>
                  </div>
                  <div class="land-mock-stats">
                    <div class="land-mock-stat"><b>10</b><span>Questions</span></div>
                    <div class="land-mock-stat"><b>20 min</b><span>Session</span></div>
                    <div class="land-mock-stat"><b>/100</b><span>Report</span></div>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

    st.markdown(
        inline_html(
            f"""
            <section id="features" class="land-section">
              <div class="land-section-head">
                <div class="section-label">Why AI Interviewer</div>
                <h2>Everything you need to prepare with confidence</h2>
                <p>A focused interview workflow with clear feedback — built to help you practise the way real interviews feel.</p>
              </div>
              <div class="land-feature-grid">{_landing_feature_cards()}</div>
            </section>
            """
        ),
        unsafe_allow_html=True,
    )

    st.markdown(
        inline_html(
            f"""
            <section id="how-it-works" class="land-section">
              <div class="land-section-head">
                <div class="section-label">How it works</div>
                <h2>Four simple steps from resume to report</h2>
                <p>No setup, no clutter. Move through one clear workflow and leave with actionable feedback.</p>
              </div>
              <div class="land-steps">{_landing_steps()}</div>
            </section>
            """
        ),
        unsafe_allow_html=True,
    )

    st.markdown(
        inline_html(
            """
            <div class="land-cta">
              <div>
                <h2>Ready for your next practice interview?</h2>
                <p>Start with your resume — Aria will tailor the rest to your target role.</p>
              </div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )
    if st.button(
        "Start Interview",
        type="primary",
        icon=":material/arrow_forward:",
        width="stretch",
        key="landing_footer_start",
    ):
        st.session_state.stage = STAGE_UPLOAD_RESUME
        st.rerun()


# ---------------------------------------------------------------------------
# Resume upload helpers
# ---------------------------------------------------------------------------
def _reset_resume_state(*, reset_uploader: bool = False) -> None:
    """Clear resume + downstream interview state (keeps config, resets role to default)."""
    s = st.session_state
    s.resume_data = None
    s.resume_text = None
    s.resume_file_hash = None
    s.resume_file_info = None
    s.resume_preview_png = None
    s.resume_analysis_error = None
    s.resume_demo_mode = False
    s.selected_role = DEFAULT_ROLE
    s.role_error = None
    config = normalize_interview_config(s.get("interview_config"))
    config["job_role"] = DEFAULT_ROLE
    s.interview_config = config
    for widget_key, field in {
        "config_type": "interview_type",
        "config_difficulty": "difficulty",
        "config_count": "num_questions",
        "config_duration": "duration_minutes",
        "config_language": "language",
    }.items():
        # Reset only when no widget is currently mounted for this key.
        s[widget_key] = config[field]
    reset_interview_state()
    if reset_uploader:
        s.resume_upload_nonce = int(s.get("resume_upload_nonce") or 0) + 1


def _render_page_head() -> None:
    st.markdown(
        inline_html(
            """
            <div class="page-head">
              <div class="section-label">Step 1 · Resume Upload</div>
              <h1 class="page-title">Let's start with your resume</h1>
              <p class="page-sub">Upload a text-based PDF resume. Aria reads it in memory, extracts your skills,
              projects and experience, and tailors the interview to your profile.</p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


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


def _render_file_card(info: dict, preview_png: bytes | None, settings) -> None:
    status = info.get("status") or "processing"
    status_label = {
        "ready": "Ready",
        "processing": "Analysing",
        "error": "Needs attention",
    }.get(status, "Processing")
    status_icon = {"ready": "check_circle", "processing": "hourglass_top", "error": "error"}.get(status, "hourglass_top")
    pages = info.get("pages") or 0
    meta_bits = [format_file_size(info.get("size")), "PDF"]
    if pages:
        meta_bits.append(f"{pages} page{'s' if pages != 1 else ''}")
    meta_bits.append(f"Max {settings.resume_max_mb:g} MB")
    st.markdown(
        inline_html(
            f"""
            <div class="file-card">
              <div class="file-card-left">
                <div class="icon-box"><span class="mi">picture_as_pdf</span></div>
                <div>
                  <div class="file-card-name">{esc(info.get("name") or "resume.pdf")}</div>
                  <div class="file-card-meta">{esc(" · ".join(meta_bits))}</div>
                </div>
              </div>
              <span class="file-status {esc(status)}"><span class="mi" style="font-size:14px">{status_icon}</span>{esc(status_label)}</span>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    action_a, action_b, action_spacer = st.columns([1, 1, 3.2], gap="small")
    with action_a:
        if st.button("Replace", icon=":material/upload_file:", width="stretch", key="replace_resume"):
            _reset_resume_state(reset_uploader=True)
            st.rerun()
    with action_b:
        if st.button("Remove", icon=":material/delete:", width="stretch", key="remove_resume"):
            _reset_resume_state(reset_uploader=True)
            st.rerun()

    with st.expander("Preview resume PDF", expanded=False):
        if preview_png:
            st.markdown('<div class="preview-frame">', unsafe_allow_html=True)
            st.image(preview_png, caption=f"{info.get('name') or 'resume.pdf'} — page 1", width="stretch")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.caption("A visual preview is not available for this PDF, but your resume text was still read in memory.")


def _render_upload_card(settings) -> None:
    """Render the uploader, validate/analyse the PDF and show file status/preview."""
    s = st.session_state
    with st.container(border=True, key="card_upload"):
        st.markdown(
            inline_html(
                """
                <div class="section-label">Resume PDF</div>
                <div class="h3" style="margin-bottom:4px">Upload your resume</div>
                <p class="muted small" style="margin:0 0 12px">Drag and drop a PDF up to the size limit. We read the
                text in memory, extract your profile and never store the file permanently.</p>
                """
            ),
            unsafe_allow_html=True,
        )

        nonce = int(s.get("resume_upload_nonce") or 0)
        uploader_key = "resume_uploader" if nonce == 0 else f"resume_uploader_{nonce}"
        uploaded = st.file_uploader(
            "Upload your resume (PDF only)",
            type=["pdf"],
            accept_multiple_files=False,
            key=uploader_key,
            help=(
                f"Text-based PDF, up to {settings.resume_max_mb:g} MB. "
                "Your file is processed in memory and never stored permanently."
            ),
        )

        if uploaded is None:
            if s.resume_data or s.resume_text or s.resume_file_hash or s.resume_file_info:
                _reset_resume_state()
            st.markdown(
                f'<div class="small muted" style="margin-top:8px">PDF only · Text-based resumes work best · Max {settings.resume_max_mb:g} MB</div>',
                unsafe_allow_html=True,
            )
            return

        data = uploaded.getvalue()
        valid, error = validate_resume_file(uploaded.name, data, settings.resume_max_mb)
        if not valid:
            if s.resume_data or s.resume_text or s.resume_file_hash:
                _reset_resume_state()
            info = {"name": uploaded.name, "size": len(data or b""), "pages": 0, "status": "error"}
            s.resume_file_info = info
            _render_file_card(info, None, settings)
            st.error(f"**Invalid resume:** {error}")
            return

        file_hash = resume_parser.resume_file_hash(data)
        if s.resume_file_hash != file_hash:
            # New file uploaded: discard previous analysis and downstream state
            _reset_resume_state()
            s.resume_file_hash = file_hash
            s.resume_file_info = {"name": uploaded.name, "size": len(data), "pages": 0, "status": "processing"}
            s.resume_preview_png = None
            try:
                pdf_info = resume_parser.inspect_pdf(data)
                s.resume_file_info["pages"] = int(pdf_info.get("pages") or 0)
                s.resume_preview_png = pdf_info.get("preview_png") or None
            except resume_parser.ResumeParseError:
                # extract_text_from_pdf below reports the specific error message.
                pass

        file_info = s.resume_file_info or {
            "name": uploaded.name,
            "size": len(data),
            "pages": 0,
            "status": "processing",
        }
        file_info["name"] = uploaded.name
        file_info["size"] = len(data)

        error_message = ""
        extraction_error = False

        # ---- Extract text (PyMuPDF, in memory) -----------------------------
        if not s.resume_data and s.resume_text is None and not s.resume_analysis_error:
            try:
                with st.spinner("Reading your PDF resume..."):
                    s.resume_text = resume_parser.extract_text_from_pdf(data)
            except resume_parser.ResumeParseError as exc:
                extraction_error = True
                error_message = f"**Could not read resume:** {exc}"
                file_info["status"] = "error"
                s.resume_file_hash = None  # allow re-upload of a fixed file

        # ---- Analyse resume with Groq (or heuristic fallback in demo mode) --
        if not extraction_error and not s.resume_data and not s.resume_analysis_error:
            try:
                spinner_text = (
                    "Analysing your resume with AI..." if settings.ai_available else "Extracting resume information..."
                )
                with st.spinner(spinner_text):
                    resume_data = groq_service.analyze_resume(s.resume_text)
            except GroqServiceError as exc:
                s.resume_analysis_error = str(exc)
            else:
                s.resume_data = resume_data
                s.resume_demo_mode = bool(resume_data.get("demo_mode"))
                s.resume_analysis_error = None

        if s.resume_data:
            file_info["status"] = "ready"
        elif extraction_error or s.resume_analysis_error:
            file_info["status"] = "error"
        else:
            file_info["status"] = "processing"
        s.resume_file_info = file_info

        _render_file_card(file_info, s.resume_preview_png, settings)

        if extraction_error:
            st.error(error_message)
            return

        if s.resume_analysis_error and not s.resume_data:
            st.error(f"**Resume analysis failed:** {s.resume_analysis_error}")
            st.caption(
                "Your PDF is still loaded and your resume text is preserved. Retry the analysis or upload a different file."
            )
            if st.button("Retry analysis", type="primary", key="retry_resume_analysis"):
                s.resume_analysis_error = None
                st.rerun()
            return

        if s.resume_data:
            st.markdown(
                '<div class="notice notice-green" style="margin-top:4px"><span class="mi">check_circle</span> '
                "<b>Resume uploaded and analysed successfully.</b> Review the extracted profile below, then continue to "
                "role selection.</div>",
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
        inline_html(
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
            """
        ),
        unsafe_allow_html=True,
    )

    summary = d.get("summary") or ""
    if summary:
        st.markdown(
            inline_html(
                f"""
                <div class="card">
                  <div class="card-title">Professional Summary</div>
                  <p class="body-text">{esc(summary)}</p>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

    col_a, col_b = st.columns([1.2, 1], gap="medium")
    with col_a:
        st.markdown(
            inline_html(
                f"""
                <div class="card card-tall">
                  <div class="card-title">Technical Skills</div>
                  <div class="chips">{_chips(skills, 30)}</div>
                  <div class="card-title" style="margin-top:18px">Programming Languages</div>
                  <div class="chips">{_chips(languages, 15, "chip-cyan")}</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
    with col_b:
        st.markdown(
            inline_html(
                f"""
                <div class="card card-tall">
                  <div class="card-title">Education</div>
                  {_bullets(education, 5)}
                  <div class="card-title" style="margin-top:18px">Certifications</div>
                  {_bullets(certifications, 5)}
                </div>
                """
            ),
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


def render_resume_upload() -> None:
    """Render the resume upload, preview, analysis and continue action."""
    settings = get_settings()
    s = st.session_state
    s.stage = STAGE_UPLOAD_RESUME

    _render_page_head()

    if settings.demo_mode:
        st.markdown(
            inline_html(
                """
                <div class="notice notice-amber"><span class="mi">bolt</span> <b>Offline demo mode:</b> no
                <code>GROQ_API_KEY</code> is configured yet, so resume extraction and the interview use built-in
                heuristics. Add your key to <code>.env</code> and restart the app for the full AI experience.</div>
                """
            ),
            unsafe_allow_html=True,
        )

    _render_upload_card(settings)

    if not s.resume_data:
        st.write("")
        st.button(
            "Continue to Role Selection",
            type="primary",
            icon=":material/arrow_forward:",
            width="stretch",
            disabled=True,
            key="continue_to_role",
        )
        st.caption("Upload and validate a PDF resume to unlock role selection.")
        return

    if s.resume_demo_mode:
        st.markdown(
            inline_html(
                """
                <div class="notice notice-amber"><span class="mi">info</span> Offline demo mode: this summary was
                extracted with built-in heuristics, not the Groq AI model. Add <code>GROQ_API_KEY</code> to enable AI
                resume analysis.</div>
                """
            ),
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="section-label" style="margin-top:18px">Extracted Candidate Information</div>',
        unsafe_allow_html=True,
    )
    _render_resume_summary(s.resume_data)

    st.write("")
    if st.button(
        "Continue to Role Selection",
        type="primary",
        icon=":material/arrow_forward:",
        width="stretch",
        key="continue_to_role",
    ):
        s.stage = STAGE_SELECT_ROLE
        st.rerun()
    st.caption("You can replace or remove this PDF above at any time before starting the interview.")

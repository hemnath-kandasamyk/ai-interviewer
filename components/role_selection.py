"""Stage 2 - Job Role Selection + Interview Configuration."""
from __future__ import annotations

import streamlit as st

from utils.helpers import (
    DIFFICULTY_LEVELS,
    INTERVIEW_TYPES,
    LANGUAGE_OPTIONS,
    MODE_AVATAR,
    MODE_GUIDED,
    ROLE_OPTIONS,
    STAGE_INTERVIEW,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    duration_options,
    esc,
    get_interview_config,
    get_settings,
    inline_html,
    new_interview_id,
    normalize_interview_config,
    question_count_options,
    reset_interview_config,
    reset_interview_state,
    role_meta,
    role_slug,
    sync_config_from_widgets,
    truncate_text,
)
from utils.validators import validate_role

_MODE_AVATAR_LABEL = "Live AI Avatar — face-to-face video"
_MODE_GUIDED_LABEL = "Guided Voice Interview — built-in voice"


# ---------------------------------------------------------------------------
# Callbacks (run before the script reruns so widget state can be reset safely)
# ---------------------------------------------------------------------------
def _set_selected_role(role: str) -> None:
    s = st.session_state
    s.selected_role = role
    config = normalize_interview_config(s.get("interview_config"))
    config["job_role"] = role
    s.interview_config = config
    s.role_error = None


def _select_role(role: str) -> None:
    _set_selected_role(role)


def _clear_role_selection() -> None:
    s = st.session_state
    s.selected_role = None
    config = normalize_interview_config(s.get("interview_config"))
    config["job_role"] = ""
    s.interview_config = config
    s.role_error = None


def _apply_custom_role() -> None:
    s = st.session_state
    text = s.get("custom_role_input") or ""
    valid, error = validate_role(text)
    if not valid:
        s.role_error = error
        return
    role = text.strip()
    s.selected_role = role
    config = normalize_interview_config(s.get("interview_config"))
    config["job_role"] = role
    s.interview_config = config
    s.role_error = None


def _reset_config_defaults() -> None:
    reset_interview_config()


# ---------------------------------------------------------------------------
# Static cards
# ---------------------------------------------------------------------------
def _render_resume_mini(resume_data: dict) -> None:
    name = resume_data.get("name") or "Candidate"
    skills = (resume_data.get("technical_skills") or [])[:8]
    chips = "".join(f'<span class="chip chip-sm">{esc(skill)}</span>' for skill in skills)
    if not chips:
        chips = '<span class="muted small">No skills extracted</span>'
    st.markdown(
        inline_html(
            f"""
            <div class="card">
              <div class="card-title">Candidate Profile</div>
              <div class="mini-title" style="font-size:1.05rem">{esc(name)}</div>
              <p class="muted small" style="margin:6px 0 10px;line-height:1.6">{esc(truncate_text(resume_data.get("summary") or "", 170))}</p>
              <div class="chips">{chips}</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def _render_privacy() -> None:
    st.markdown(
        inline_html(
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
            """
        ),
        unsafe_allow_html=True,
    )


def _render_mode_description(mode: str) -> None:
    if mode == MODE_AVATAR:
        body = (
            "<span class='mi'>videocam</span> <b>Live AI Avatar:</b> Aria appears as a real-time talking video avatar "
            "with two-way voice. Your microphone is used inside the avatar room — headphones give the most natural "
            "conversation. After the call, your transcript is evaluated by Groq."
        )
    else:
        body = (
            "<span class='mi'>mic</span> <b>Guided Voice Interview:</b> Aria speaks each question aloud, you answer "
            "with your microphone or by typing, and follow-up questions adapt to your answers. You can type at any time."
        )
    st.markdown(f'<div class="notice" style="margin-top:4px">{body}</div>', unsafe_allow_html=True)


def _render_role_preview(role: str | None) -> None:
    if role:
        meta = role_meta(role)
        st.markdown(
            inline_html(
                f"""
                <div class="role-preview">
                  <div class="role-preview-icon"><span class="mi" style="font-size:22px">{esc(meta.get("icon") or "work")}</span></div>
                  <div>
                    <div class="muted small">You will be interviewed for</div>
                    <div class="role-preview-name">{esc(role)}</div>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            inline_html(
                """
                <div class="role-preview">
                  <div class="role-preview-icon"><span class="mi" style="font-size:22px">work_off</span></div>
                  <div>
                    <div class="muted small">Target role</div>
                    <div class="role-preview-name" style="color:#B9C3DA">No role selected yet</div>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )


def _render_blueprint(config: dict) -> None:
    items = [
        ("category", "Type", config["interview_type"]),
        ("trending_up", "Difficulty", config["difficulty"]),
        ("help", "Questions", f"{config['num_questions']}"),
        ("timer", "Duration", f"{config['duration_minutes']} min"),
        ("translate", "Language", config["language"]),
    ]
    items_html = "".join(
        f'<div class="config-summary-item"><span class="mi">{icon}</span><span>{esc(label)}: <b>{esc(value)}</b></span></div>'
        for icon, label, value in items
    )
    categories = ["Introduction", "Technical", "Resume-Based", "Project-Based", "Scenario-Based", "Problem-Solving"]
    chips = "".join(f'<span class="chip chip-sm">{esc(c)}</span>' for c in categories)
    st.markdown(
        inline_html(
            f"""
            <div class="card" style="margin-top:6px">
              <div class="card-title">Interview Blueprint</div>
              <div class="config-summary-list">{items_html}</div>
              <div class="card-title" style="margin-top:14px">Question categories</div>
              <div class="chips">{chips}</div>
              <p class="muted small" style="margin-top:10px;line-height:1.6;margin-bottom:0">One question at a time.
              Follow-ups adapt to your answers, and the interview finishes after {config['num_questions']} questions or
              when the {config['duration_minutes']}-minute time limit is reached.</p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Stage entry point
# ---------------------------------------------------------------------------
def render_role_selection() -> None:
    """Render role cards/search, custom role, configuration and Start Interview."""
    s = st.session_state
    if not s.resume_data:
        s.stage = STAGE_UPLOAD_RESUME
        st.rerun()
        return

    s.stage = STAGE_SELECT_ROLE
    settings = get_settings()

    st.markdown(
        inline_html(
            """
            <div class="page-head">
              <div class="section-label">Step 2 · Role Selection & Configuration</div>
              <h1 class="page-title">Set up your interview</h1>
              <p class="page-sub">Choose the role you are preparing for, then tune the interview type, difficulty,
              length and language. Aria tailors every question to your resume and these settings.</p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.28, 1], gap="large")

    with left:
        with st.container(border=True, key="card_role"):
            st.markdown(
                inline_html(
                    """
                    <div class="section-label">Job Role</div>
                    <div class="h3" style="margin-bottom:4px">Which role are you preparing for?</div>
                    <p class="muted small" style="margin:0 0 10px">Search or pick one of 12 built-in roles, or enter
                    your own custom role below.</p>
                    """
                ),
                unsafe_allow_html=True,
            )
            query = (st.text_input(
                "Search roles",
                key="role_search",
                placeholder="Search roles — e.g. Python, data, cloud...",
                label_visibility="collapsed",
            ) or "").strip().lower()

            filtered_roles = []
            for role in ROLE_OPTIONS:
                if not query or query in role.lower():
                    filtered_roles.append(role)

            st.markdown(
                f'<div class="role-results-count">Showing {len(filtered_roles)} of {len(ROLE_OPTIONS)} roles</div>',
                unsafe_allow_html=True,
            )

            if filtered_roles:
                grid_cols = st.columns(3, gap="small")
                for idx, role in enumerate(filtered_roles):
                    meta = role_meta(role)
                    slug = role_slug(role)
                    selected = s.selected_role == role
                    with grid_cols[idx % 3]:
                        with st.container(key=f"role_card_wrap_{slug}"):
                            st.button(
                                role,
                                key=f"role_card_{slug}",
                                icon=f":material/{meta.get('icon') or 'work'}:",
                                type="primary" if selected else "secondary",
                                width="stretch",
                                on_click=_select_role,
                                args=(role,),
                            )
                            check = '<span class="mi role-card-check">check_circle</span>' if selected else ""
                            st.markdown(
                                f'<div class="role-blurb">{check}{esc(meta.get("blurb") or "")}</div>',
                                unsafe_allow_html=True,
                            )
            else:
                st.markdown(
                    '<div class="notice notice-amber">No built-in roles match your search. Try another keyword or '
                    "enter a custom role below.</div>",
                    unsafe_allow_html=True,
                )

            st.markdown('<div class="divider" style="margin:16px 0 12px"></div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="config-label"><span class="mi">edit</span>Custom role</div>',
                unsafe_allow_html=True,
            )
            custom_cols = st.columns([3.1, 1], gap="small", vertical_alignment="bottom")
            with custom_cols[0]:
                st.text_input(
                    "Custom job role",
                    key="custom_role_input",
                    placeholder="e.g. Cloud Architect, QA Automation Engineer",
                    max_chars=80,
                    label_visibility="collapsed",
                )
            with custom_cols[1]:
                st.button(
                    "Use role",
                    key="use_custom_role",
                    width="stretch",
                    on_click=_apply_custom_role,
                )
            if s.role_error:
                st.error(s.role_error)

        with st.container(key="role_profile"):
            st.write("")
            _render_resume_mini(s.resume_data)

    config = get_interview_config()

    with right:
        with st.container(border=True, key="card_config"):
            st.markdown(
                inline_html(
                    """
                    <div class="section-label">Selected Role</div>
                    """
                ),
                unsafe_allow_html=True,
            )
            _render_role_preview(s.selected_role)
            if st.button(
                "Clear selection",
                icon=":material/close:",
                width="stretch",
                key="clear_role_selection",
                on_click=_clear_role_selection,
                disabled=not bool(s.selected_role),
            ):
                pass  # handled by callback

            st.markdown(
                inline_html(
                    """
                    <div class="section-label" style="margin-top:18px">Interview Configuration</div>
                    <div class="h3" style="margin-bottom:6px;font-size:1.15rem">Personalise your session</div>
                    """
                ),
                unsafe_allow_html=True,
            )

            st.markdown('<div class="config-label"><span class="mi">category</span>Interview Type</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Interview Type",
                options=INTERVIEW_TYPES,
                key="config_type",
                label_visibility="collapsed",
            )

            st.markdown('<div class="config-label"><span class="mi">trending_up</span>Difficulty</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Difficulty",
                options=DIFFICULTY_LEVELS,
                key="config_difficulty",
                label_visibility="collapsed",
            )

            st.markdown('<div class="config-label"><span class="mi">help</span>Number of Questions</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Number of Questions",
                options=question_count_options(settings),
                key="config_count",
                label_visibility="collapsed",
            )

            st.markdown('<div class="config-label"><span class="mi">timer</span>Duration (minutes)</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Duration",
                options=duration_options(settings),
                key="config_duration",
                label_visibility="collapsed",
            )

            st.markdown('<div class="config-label"><span class="mi">translate</span>Language</div>', unsafe_allow_html=True)
            st.segmented_control(
                "Language",
                options=LANGUAGE_OPTIONS,
                key="config_language",
                label_visibility="collapsed",
            )

            reset_col, _spacer = st.columns([1.4, 1], gap="small")
            with reset_col:
                if st.button(
                    "Reset to Defaults",
                    icon=":material/settings_backup_restore:",
                    width="stretch",
                    key="reset_config_defaults",
                    on_click=_reset_config_defaults,
                ):
                    pass  # handled by callback

            if s.get("config_notice"):
                st.markdown(
                    '<div class="notice notice-green" style="margin:4px 0 6px"><span class="mi">check_circle</span> '
                    "Configuration reset to defaults.</div>",
                    unsafe_allow_html=True,
                )
                s.config_notice = None

            # Copy widget state into the config dict and refresh the selected role preview.
            config = sync_config_from_widgets()
            config["job_role"] = str(s.selected_role or "").strip()
            s.interview_config = config

            # ---- Interview mode ------------------------------------------
            mode = MODE_GUIDED
            st.markdown('<div class="section-label" style="margin-top:16px">Interview Mode</div>', unsafe_allow_html=True)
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
                    '<div class="notice" style="margin-top:4px"><span class="mi">videocam</span> <b>Live AI Avatar '
                    "(Beyond Presence)</b> is available once <code>BEYOND_API_KEY</code> is added to <code>.env</code>. "
                    "You can complete the full voice interview in Guided mode right now.</div>",
                    unsafe_allow_html=True,
                )
                _render_mode_description(MODE_GUIDED)

            if settings.demo_mode:
                st.markdown(
                    '<div class="notice notice-amber" style="margin-top:4px"><span class="mi">bolt</span> <b>Demo '
                    "mode is active</b> (no <code>GROQ_API_KEY</code>). Questions and evaluation use built-in "
                    "heuristics; Tamil selection falls back to English in demo mode.</div>",
                    unsafe_allow_html=True,
                )

            _render_blueprint(config)

            st.write("")
            if st.button(
                "Start Interview",
                type="primary",
                icon=":material/play_arrow:",
                width="stretch",
                key="start_interview",
                disabled=not bool(s.selected_role),
            ):
                role = str(s.selected_role or "").strip()
                valid, error = validate_role(role)
                if not valid:
                    s.role_error = error
                    st.error(error)
                else:
                    config = sync_config_from_widgets()
                    config["job_role"] = role
                    reset_interview_state()
                    s.selected_role = role
                    s.interview_config = config
                    s.interview_mode = mode
                    s.interview_id = new_interview_id()
                    s.stage = STAGE_INTERVIEW
                    st.rerun()

        if st.button(
            "Change Resume",
            icon=":material/arrow_back:",
            width="stretch",
            key="back_to_resume",
        ):
            s.stage = STAGE_UPLOAD_RESUME
            st.rerun()

        _render_privacy()

"""Stage 3 - AI Face-to-Face Interview room.

Two interview engines share this room:

1. ``guided`` - Built-in guided voice interview:
   Aria (the AI interviewer) speaks each Groq-generated question, the candidate
   answers with the microphone (Groq Whisper speech-to-text) or by typing, and
   Groq evaluates every answer live and decides whether to ask a follow-up.

2. ``avatar`` - Beyond Presence live video avatar:
   A disposable Beyond Presence Managed Agent is created with a system prompt
   containing the Groq-generated interview plan. The candidate speaks with the
   video avatar directly; afterwards the conversation transcript is fetched and
   passed to Groq for evaluation.
"""
from __future__ import annotations

import json
import time

import streamlit as st

try:  # Streamlit < 1.68 fallback for embedding raw HTML/JS snippets
    import streamlit.components.v1 as components
except Exception:  # pragma: no cover
    components = None  # type: ignore[assignment]

from services import beyond_service, groq_service, speech_service
from services.beyond_service import BeyondServiceError
from services.groq_service import GroqServiceError
from services.speech_service import SpeechToTextError
from utils import prompts
from utils.helpers import (
    MODE_AVATAR,
    MODE_GUIDED,
    STAGE_GENERATE_RESULT,
    STAGE_INTERVIEW,
    STAGE_SELECT_ROLE,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_IN_PROGRESS,
    STATUS_NOT_STARTED,
    esc,
    format_transcript,
    get_settings,
    load_asset_text,
    new_interview_id,
    next_follow_up_id,
    now_utc_iso,
    pair_transcript_to_qa,
    reset_interview_state,
    truncate_text,
)
from utils.validators import sanitize_text, validate_audio

_TIMER_HTML = """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
  html, body {{ margin:0; padding:0; background:transparent; font-family:'Inter','Segoe UI',system-ui,sans-serif; }}
  .wrap {{ display:flex; justify-content:flex-end; padding-top:6px; }}
  .pill {{ display:inline-flex; align-items:center; gap:8px; background:rgba(124,92,255,0.14);
           border:1px solid rgba(124,92,255,0.38); border-radius:14px; padding:9px 15px; color:#E6E8F0; font-size:13px; }}
  .dot {{ width:8px; height:8px; border-radius:50%; background:#34D399; box-shadow:0 0 0 4px rgba(52,211,153,0.18); }}
  .t {{ font-variant-numeric:tabular-nums; font-weight:700; letter-spacing:0.4px; }}
  .lbl {{ color:#9AA3B8; }}
</style></head>
<body>
  <div class="wrap"><div class="pill"><span class="dot"></span><span class="t" id="timer">00:00</span><span class="lbl">elapsed</span></div></div>
  <script>
    const START = {start_ms};
    const END = {end_ms};
    function fmt(total) {{
      const m = Math.floor(total / 60).toString().padStart(2, '0');
      const s = Math.floor(total % 60).toString().padStart(2, '0');
      return m + ':' + s;
    }}
    function tick() {{
      const now = END || Date.now();
      document.getElementById('timer').textContent = fmt(Math.max(0, (now - START) / 1000));
    }}
    tick();
    if (!END) {{ setInterval(tick, 1000); }}
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Small rendering helpers
# ---------------------------------------------------------------------------
def _html_frame(html: str, height: int = 100) -> None:
    """Embed a trusted HTML/JS snippet in an iframe.

    Uses the modern ``st.iframe`` (Streamlit >= 1.68) and falls back to
    ``streamlit.components.v1.html`` on older Streamlit releases.
    """
    if hasattr(st, "iframe"):
        # st.iframe requires a positive pixel height; 1px is used for hidden helpers
        st.iframe(html, height=max(1, int(height)))
    elif components is not None:  # pragma: no cover - legacy Streamlit
        components.html(html, height=height)


def _timer_html(started_at: float | None, ended_at: float | None) -> str:
    start_ms = int((started_at or time.time()) * 1000)
    end_ms = int(ended_at * 1000) if ended_at else 0
    return _TIMER_HTML.format(start_ms=start_ms, end_ms=end_ms)


def _render_room_header(mode_label: str) -> None:
    s = st.session_state
    c1, c2 = st.columns([2.7, 1], gap="small", vertical_alignment="center")
    with c1:
        st.markdown(
            f"""
            <div class="room-top">
              <div>
                <div class="section-label">Live Interview · {esc(mode_label)}</div>
                <h2 class="room-title">{esc(s.selected_role or "Interview")}</h2>
              </div>
              <div class="room-badges">
                <span class="badge badge-purple">Intermediate</span>
                <span class="badge badge-muted">ID {esc(s.interview_id or "—")}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        _html_frame(_timer_html(s.interview_started_at, s.interview_ended_at), height=60)


def _render_consent_gate(role: str, mode: str) -> None:
    s = st.session_state
    settings = get_settings()
    is_avatar = mode == MODE_AVATAR

    st.markdown(
        f"""
        <div class="page-head">
          <div class="section-label">Step 3 · AI Face-to-Face Interview</div>
          <h1 class="page-title">You're interviewing for <span class="grad-text">{esc(role)}</span></h1>
          <p class="page-sub">One last step before Aria joins you. Review how your microphone and data are used, then
          give your consent to begin the interview.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if is_avatar:
        body = (
            "Your live interview uses the <b>Beyond Presence</b> AI video avatar. Joining the avatar room requires "
            "access to your <b>microphone</b> (and camera, if your browser requests it). Your voice is processed in "
            "real time so the avatar can hold a natural conversation with you."
        )
        last_bullet = "You can end the call inside the avatar room at any time and still receive your report."
    else:
        body = (
            "During this interview your <b>microphone</b> records each spoken answer. Recordings are sent to "
            "<b>Groq Whisper</b> for speech-to-text, then analysed by the AI interviewer to generate feedback and "
            "follow-up questions."
        )
        last_bullet = "You can type your answers instead of speaking at any time during the interview."

    left, right = st.columns([1.55, 1], gap="medium")
    with left:
        with st.container(border=True, key="card_consent"):
            st.markdown(
                '<div class="section-label">Before we begin</div><div class="h3">Consent & microphone access</div>',
                unsafe_allow_html=True,
            )
            st.markdown(f'<p class="body-text">{body}</p>', unsafe_allow_html=True)
            st.markdown(
                f"""
                <ul class="consent-list">
                  <li>Audio is processed only to conduct and evaluate this mock interview.</li>
                  <li>Recordings, transcripts and scores live only in this browser session and are discarded when you start a new interview or close the tab.</li>
                  <li>Nothing is posted publicly or shared with third parties beyond the configured AI providers (Groq / Beyond Presence).</li>
                  <li>{last_bullet}</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )
            consent = st.checkbox(
                "I consent to microphone use and AI processing of my answers for this mock interview.",
                key="consent_checkbox",
            )
            btn_col, back_col = st.columns([1.65, 1], gap="small")
            with btn_col:
                if st.button(
                    "🎙️ I'm ready — begin the interview",
                    type="primary",
                    use_container_width=True,
                    disabled=not consent,
                    key="begin_interview",
                ):
                    s.consent_given = True
                    s.confirm_end = False
                    st.rerun()
            with back_col:
                if st.button("← Change role", use_container_width=True, key="back_role_from_consent"):
                    s.stage = STAGE_SELECT_ROLE
                    st.rerun()

    with right:
        with st.container(border=True, key="card_expect"):
            voice_bullet = (
                "Two-way voice conversation with the live AI avatar — headphones recommended."
                if is_avatar
                else "Aria reads each question aloud — answer by voice or by typing."
            )
            st.markdown(
                f"""
                <div class="card-title">What to expect</div>
                <div class="stat-row">
                  <div class="stat-box"><div class="stat-value">{settings.question_limit}</div><div class="stat-label">Questions</div></div>
                  <div class="stat-box"><div class="stat-value">{settings.max_duration_minutes}<span style="font-size:.8rem"> min</span></div><div class="stat-label">Max time</div></div>
                  <div class="stat-box"><div class="stat-value" style="font-size:1.05rem">Intermediate</div><div class="stat-label">Level</div></div>
                </div>
                <ul class="consent-list" style="margin-top:14px">
                  <li>Mixed interview: introduction, technical, resume, project, scenario and problem-solving questions.</li>
                  <li>One question at a time, with natural follow-ups when your answer can go deeper.</li>
                  <li>{voice_bullet}</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )
        st.markdown(
            '<div class="notice notice-green" style="margin-top:2px">🔒 <b>Private by design:</b> Aria evaluates the '
            "content of your answers only — never your appearance, personality or confidence.</div>",
            unsafe_allow_html=True,
        )


def _switch_mode(mode: str) -> None:
    """Switch interview engine while keeping the resume, role and consent."""
    s = st.session_state
    reset_interview_state()  # also cleans up any unused Beyond agent
    s.interview_mode = mode
    s.consent_given = True
    s.stage = STAGE_INTERVIEW
    s.interview_status = STATUS_NOT_STARTED
    st.rerun()


def _finish_interview() -> None:
    s = st.session_state
    s.interview_ended_at = time.time()
    s.interview_status = STATUS_COMPLETED
    s.confirm_end = False
    s.stage = STAGE_GENERATE_RESULT
    st.rerun()


# ---------------------------------------------------------------------------
# Guided voice interview
# ---------------------------------------------------------------------------
def _avatar_card_html(role: str, speaking: bool = False) -> str:
    svg = load_asset_text("avatar.svg") or (
        '<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="116" fill="#1D1B45"/>'
        '<circle cx="120" cy="96" r="44" fill="#F8D9C7"/><path d="M28 224c4-44 40-66 68-74h48c28 8 64 30 68 74z" fill="#6D5DFC"/></svg>'
    )
    pulse_class = "avatar-frame speaking" if speaking else "avatar-frame"
    return f"""
    <div class="avatar-stage">
      <div class="avatar-halo"></div>
      <div class="{pulse_class}">{svg}</div>
      <div class="avatar-name"><span class="live-dot"></span> Aria <span class="muted">· AI Interviewer</span></div>
      <div class="avatar-sub">Interviewing for {esc(role)}</div>
      <div class="avatar-tags">
        <span class="tag">🎙️ Voice enabled</span>
        <span class="tag">🤖 Powered by Groq</span>
      </div>
    </div>
    """


def _speak_with_browser(text: str, nonce: int = 0) -> None:
    """Fallback voice output using the browser's built-in speech synthesis."""
    payload = json.dumps(text)
    _html_frame(
        f"""
        <script>
        (function() {{
          const NONCE = {int(nonce)};
          try {{
            if (!('speechSynthesis' in window)) return;
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance({payload});
            u.rate = 1.0;
            u.pitch = 1.0;
            const voices = window.speechSynthesis.getVoices();
            const preferred = voices.find(v => /^en/i.test(v.lang) && /(aria|zira|samantha|jenny|google us english|female)/i.test(v.name))
                           || voices.find(v => /^en/i.test(v.lang));
            if (preferred) u.voice = preferred;
            window.speechSynthesis.speak(u);
          }} catch (err) {{}}
        }})();
        </script>
        <!-- speech nonce: {int(nonce)} -->
        """,
        height=1,
    )


def _ensure_guided_started() -> bool:
    """Generate the personalised interview plan once, before the first question."""
    s = st.session_state
    if s.interview_status == STATUS_IN_PROGRESS and s.questions:
        return True

    settings = get_settings()
    st.markdown(
        f"""
        <div class="loader-card">
          <div class="loader-orb"><span></span></div>
          <div>
            <div class="loader-title">Aria is preparing your personalised interview…</div>
            <div class="loader-sub">Building {settings.question_limit} questions from your resume for the {esc(s.selected_role or "target")} role.</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.spinner("Preparing your questions..."):
        try:
            plan = groq_service.generate_interview_plan(s.resume_data, s.selected_role, settings.question_limit)
        except GroqServiceError as exc:
            s.interview_status = STATUS_FAILED
            s.interview_error = str(exc)
            return False

    greeting = sanitize_text(str(plan.get("greeting") or "")).strip()
    questions = []
    for idx, q in enumerate(plan.get("questions") or []):
        questions.append(
            {
                "id": f"q{idx + 1}",
                "category": q.get("category") or "General",
                "question": q.get("question") or "",
                "focus": q.get("focus") or "",
                "source": "plan",
                "lead_in": greeting if idx == 0 else "",
            }
        )
    s.interview_plan = plan
    s.greeting = greeting
    s.questions = questions
    s.current_question_index = 0
    s.current_question = questions[0] if questions else None
    s.interview_demo_mode = bool(plan.get("demo_mode"))
    s.interview_status = STATUS_IN_PROGRESS
    s.interview_started_at = time.time()
    s.interview_ended_at = None
    s.interview_error = None
    s.pending_lead_in = ""
    return True


def _resolve_answer(audio_val, typed_val: str | None) -> tuple[str, str]:
    """Turn the recorded audio / typed text into an answer string.

    Returns ``(answer_text, notice)``. When ``answer_text`` is empty, ``notice``
    explains what the candidate needs to do.
    """
    typed = sanitize_text(typed_val or "").strip()
    if audio_val is not None:
        try:
            audio_bytes = audio_val.getvalue()
        except Exception:
            audio_bytes = bytes(audio_val) if isinstance(audio_val, (bytes, bytearray)) else b""

        ok, error = validate_audio(audio_bytes)
        if ok:
            try:
                with st.spinner("Transcribing your spoken answer..."):
                    transcript = speech_service.transcribe_audio(audio_bytes, getattr(audio_val, "name", "answer.wav"))
            except SpeechToTextError as exc:
                if typed:
                    return typed, f"Transcription failed ({exc}) — using your typed answer instead."
                return "", f"Transcription failed: {exc}"
            if transcript:
                return transcript, ""
            if typed:
                return typed, "We couldn't detect speech in that recording — using your typed answer instead."
            return "", "We couldn't detect any speech in that recording. Please record again or type your answer."
        if typed:
            return typed, ""
        return "", error

    if typed:
        return typed, ""
    return "", "Please record your answer with the microphone, or type it in the box, before submitting."


def _record_answer_and_advance(question: dict, answer_text: str, result: dict) -> None:
    s = st.session_state
    limit = get_settings().question_limit
    asked_count = len(s.responses) + 1

    s.responses.append(
        {
            "id": question["id"],
            "question": question["question"],
            "category": question.get("category") or "General",
            "answer": sanitize_text(answer_text).strip(),
            "answer_score": result.get("answer_score"),
            "brief_feedback": result.get("brief_feedback", ""),
            "acknowledgment": result.get("acknowledgment", ""),
            "topic_tag": result.get("topic_tag", ""),
            "answered_at": now_utc_iso(),
        }
    )

    if asked_count >= limit:
        _finish_interview()
        return

    idx = s.current_question_index
    ack = sanitize_text(str(result.get("acknowledgment") or "")).strip() or "Thanks for sharing that."

    if result.get("follow_up_needed") and result.get("follow_up_question"):
        s.questions.insert(
            idx + 1,
            {
                "id": next_follow_up_id(s.questions),
                "category": f"Follow-up · {result.get('topic_tag') or question.get('category') or 'Probe'}",
                "question": result["follow_up_question"],
                "focus": "Follow-up probe",
                "source": "follow_up",
                "lead_in": ack,
            },
        )
    elif idx + 1 < len(s.questions):
        s.questions[idx + 1]["lead_in"] = ack
    else:
        s.pending_lead_in = ack

    s.current_question_index = idx + 1
    s.current_question = s.questions[s.current_question_index] if s.current_question_index < len(s.questions) else None
    st.rerun()


def _render_question_audio(question: dict) -> None:
    """Voice the current question (Groq Orpheus TTS, falling back to browser speech).

    Includes a Replay button so the candidate can hear the question again even
    when the browser blocks autoplay or TTS falls back to browser speech.
    """
    s = st.session_state
    qid = question["id"]
    speak_text = " ".join(
        part for part in [question.get("lead_in") or "", question.get("question") or ""] if str(part).strip()
    ).strip()
    if not speak_text:
        return

    audio_map = s.question_audio if isinstance(s.question_audio, dict) else {}
    if qid not in audio_map:
        audio_map[qid] = speech_service.synthesize_speech(speak_text) or b""
        s.question_audio = audio_map

    audio_bytes = audio_map.get(qid) or b""
    play_count = int(s.get("audio_play_count") or 0)
    first_play = s.audio_played_for != qid
    key_suffix = f"{qid}_{play_count}"

    with st.container(key=f"audio_box_{key_suffix}"):
        a, b = st.columns([5, 1.35], gap="small", vertical_alignment="center")
        with a:
            if audio_bytes:
                st.audio(audio_bytes, format="audio/wav", autoplay=first_play)
            else:
                st.markdown(
                    '<div class="audio-hint" style="margin:6px 0 8px">🔈 Aria reads this question with your browser\'s '
                    "voice. Press <b>Replay</b> if you don't hear it.</div>",
                    unsafe_allow_html=True,
                )
        with b:
            replay_clicked = st.button(
                "🔁 Replay",
                use_container_width=True,
                key=f"replay_{qid}",
                help="Hear the question again",
            )

    if replay_clicked:
        s.audio_played_for = None
        s.browser_spoken_for = None
        s.audio_play_count = play_count + 1
        st.rerun()

    if audio_bytes:
        if first_play:
            s.audio_played_for = qid
    elif s.browser_spoken_for != qid:
        _speak_with_browser(speak_text, nonce=play_count)
        s.browser_spoken_for = qid


def _render_progress(answered: int, limit: int) -> None:
    pct = min(100.0, max(0.0, (answered / float(limit)) * 100.0)) if limit else 0.0
    q_number = min(answered + 1, limit)
    dots = "".join(
        f'<span class="q-dot {"done" if i < answered else ("current" if i == answered else "")}"></span>'
        for i in range(limit)
    )
    st.markdown(
        f"""
        <div class="q-progress-card">
          <div class="q-progress-top">
            <span class="badge badge-purple">Question {q_number} of {limit}</span>
            <span class="muted small">{answered} answered · Aria adapts follow-ups to your answers</span>
          </div>
          <div class="q-progress"><div class="q-progress-fill" style="width:{pct:.1f}%"></div></div>
          <div class="q-dots">{dots}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_guided_interview() -> None:
    s = st.session_state
    settings = get_settings()
    limit = settings.question_limit

    if s.interview_status == STATUS_COMPLETED:
        s.stage = STAGE_GENERATE_RESULT
        st.rerun()

    if s.interview_status == STATUS_FAILED and s.interview_error:
        with st.container(border=True, key="card_guided_error"):
            st.markdown('<div class="section-label">Step 3 · AI Face-to-Face Interview</div>', unsafe_allow_html=True)
            st.error(f"**The interview could not start:** {s.interview_error}")
            st.caption("Your resume and role are still loaded. Retry when you're ready, or switch to the other interview mode.")
            c1, c2 = st.columns(2)
            if c1.button("🔄 Retry", type="primary", use_container_width=True, key="retry_guided_start"):
                s.interview_status = STATUS_NOT_STARTED
                s.interview_error = None
                st.rerun()
            with c2:
                if settings.beyond_available and s.interview_mode != MODE_AVATAR:
                    if st.button("🎥 Use Live AI Avatar instead", use_container_width=True, key="failed_to_avatar"):
                        _switch_mode(MODE_AVATAR)
                elif st.button("← Back to role selection", use_container_width=True, key="failed_to_role"):
                    s.stage = STAGE_SELECT_ROLE
                    st.rerun()
        return

    was_started = s.interview_status == STATUS_IN_PROGRESS and bool(s.questions)
    started = _ensure_guided_started()
    if not started or not was_started:
        # Rerun once the plan is ready (or failed) so the loading card is replaced by the room / error card.
        st.rerun()

    _render_room_header("Guided Voice Interview")

    answered = len(s.responses)

    # ---- End-interview confirmation ---------------------------------------
    if s.confirm_end:
        with st.container(border=True, key="card_end_confirm"):
            st.warning(
                f"**End the interview now?** You have answered **{answered} of {limit}** questions. "
                "Your answers so far will be evaluated as they are."
            )
            c1, c2 = st.columns(2)
            if c1.button("Yes, end & evaluate", type="primary", use_container_width=True, key="confirm_end_yes"):
                if answered == 0:
                    s.confirm_end = False
                    st.error("Please answer at least one question before ending the interview.")
                    st.rerun()
                else:
                    _finish_interview()
            if c2.button("Continue interview", use_container_width=True, key="confirm_end_no"):
                s.confirm_end = False
                st.rerun()
        return

    # Progress
    _render_progress(answered, limit)
    if s.interview_demo_mode:
        st.markdown(
            '<div class="notice notice-amber">⚡ <b>Offline demo mode:</b> questions are from the built-in question bank '
            "and feedback is rule-based. Add <code>GROQ_API_KEY</code> to <code>.env</code> for real AI questions, "
            "follow-ups and evaluation.</div>",
            unsafe_allow_html=True,
        )

    # Make sure the next question exists (plan ran out -> ask Groq for one more)
    idx = s.current_question_index
    if idx >= len(s.questions):
        if s.interview_status != STATUS_IN_PROGRESS:
            return
        try:
            with st.spinner("Aria is thinking of the next question..."):
                nxt = groq_service.generate_next_question(s.selected_role, s.resume_data, s.questions)
        except GroqServiceError as exc:
            with st.container(border=True, key="card_next_error"):
                st.error(f"**Could not prepare the next question:** {exc}")
                c1, c2 = st.columns([1, 1.4])
                with c1:
                    if st.button("🔄 Try again", type="primary", use_container_width=True, key="retry_next_question"):
                        st.rerun()
                with c2:
                    if s.responses and st.button(
                        "End Interview & Evaluate →",
                        use_container_width=True,
                        key="end_after_next_error",
                    ):
                        _finish_interview()
            return
        s.questions.append(
            {
                "id": f"q{len(s.questions) + 1}",
                "category": nxt.get("category") or "General",
                "question": nxt.get("question") or "",
                "focus": nxt.get("focus") or "",
                "source": nxt.get("source") or "generated",
                "lead_in": s.pending_lead_in or "",
            }
        )
        s.pending_lead_in = ""

    question = s.questions[idx]
    s.current_question = question
    qid = question["id"]
    q_number = min(answered + 1, limit)

    left, right = st.columns([1, 1.7], gap="medium")

    with left:
        st.markdown(_avatar_card_html(s.selected_role or "this role"), unsafe_allow_html=True)

    with right:
        with st.container(border=True, key="card_question"):
            lead_in = sanitize_text(str(question.get("lead_in") or "")).strip()
            lead_html = f'<div class="lead-in">Aria: “{esc(lead_in)}”</div>' if lead_in else ""
            st.markdown(
                f"""
                <div class="q-head">
                  <span class="badge badge-purple">{esc(question.get("category") or "Question")}</span>
                  <span class="muted small">Question {q_number} of {limit}</span>
                </div>
                {lead_html}
                <div class="q-text">{esc(question.get("question") or "")}</div>
                """,
                unsafe_allow_html=True,
            )

            _render_question_audio(question)
            st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

            audio_key = f"answer_audio_{qid}"
            text_key = f"answer_text_{qid}"

            c1, c2 = st.columns([1, 1.15], gap="medium")
            with c1:
                st.markdown('<div class="input-label">🎙️ Speak your answer</div>', unsafe_allow_html=True)
                st.audio_input("Record your answer", key=audio_key, label_visibility="collapsed")
                st.caption("Click the mic, speak naturally, then stop the recording.")
            with c2:
                st.markdown('<div class="input-label">⌨️ Or type your answer</div>', unsafe_allow_html=True)
                st.text_area(
                    "Type your answer",
                    key=text_key,
                    height=110,
                    placeholder="Prefer typing? Write your answer here...",
                    label_visibility="collapsed",
                )
                st.caption("Typed answers are used if no recording is attached.")

            st.write("")
            b1, b2 = st.columns([1.6, 1], gap="small")
            with b1:
                submit_clicked = st.button(
                    "Submit Answer →",
                    type="primary",
                    use_container_width=True,
                    key=f"submit_{qid}",
                )
            with b2:
                end_clicked = st.button("End Interview", use_container_width=True, key=f"end_{qid}")

            if end_clicked:
                s.confirm_end = True
                st.rerun()

            if submit_clicked:
                audio_val = s.get(audio_key)
                typed_val = s.get(text_key)
                answer_text, notice = _resolve_answer(audio_val, typed_val)
                if notice:
                    st.warning(notice)
                if answer_text:
                    asked_questions = s.questions[: idx + 1]
                    asked_count = len(s.responses) + 1
                    result = None
                    with st.spinner("Aria is listening and thinking about your answer..."):
                        try:
                            result = groq_service.analyze_answer_and_next(
                                role=s.selected_role,
                                resume_data=s.resume_data,
                                question=question["question"],
                                answer=answer_text,
                                asked_questions=asked_questions,
                                asked_count=asked_count,
                                question_limit=limit,
                            )
                        except GroqServiceError as exc:
                            st.error(
                                f"**Could not process your answer:** {exc} "
                                "Your recording/typed answer is still here — nothing was lost. Press **Submit Answer** again to retry."
                            )
                    if result is not None:
                        _record_answer_and_advance(question, answer_text, result)

    # Transcript so far
    if s.responses:
        with st.expander(f"📜 Interview transcript · {len(s.responses)} answer{'s' if len(s.responses) != 1 else ''}", expanded=False):
            rows = ""
            for i, r in enumerate(s.responses, start=1):
                rows += (
                    '<div class="transcript-item">'
                    f'<div class="t-q"><b>Q{i}.</b> {esc(r.get("question") or "")}</div>'
                    f'<div class="t-a"><b>You:</b> {esc(r.get("answer") or "")}</div>'
                    "</div>"
                )
            st.markdown(rows, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Beyond Presence live avatar interview
# ---------------------------------------------------------------------------
def _complete_avatar_interview() -> None:
    s = st.session_state
    if not s.avatar_agent_id:
        st.error("The avatar session was not initialised. Please retry the avatar setup.")
        return
    with st.spinner("Fetching your interview transcript from the avatar room..."):
        try:
            conversation_id, messages = beyond_service.fetch_interview_transcript(s.avatar_agent_id)
        except BeyondServiceError as exc:
            st.error(
                f"**Could not fetch the interview transcript:** {exc} "
                "Your conversation is not lost — wait a few seconds and click **End Interview & Evaluate** again."
            )
            return

    pairs = pair_transcript_to_qa(messages)
    if not pairs:
        st.error(
            "No completed question-and-answer turns were found yet. Make sure you spoke with the avatar and allowed "
            "microphone access, finish the call inside the avatar room, then click **End Interview & Evaluate** again."
        )
        return

    s.avatar_conversation_id = conversation_id
    s.responses = [
        {"question": pair["question"], "answer": pair["answer"], "source": "beyond_avatar"} for pair in pairs
    ]
    s.transcript_text = format_transcript(messages)
    beyond_service.delete_agent(s.avatar_agent_id)
    s.avatar_agent_id = None
    _finish_interview()


def _render_avatar_interview() -> None:
    s = st.session_state
    settings = get_settings()

    if s.interview_status == STATUS_COMPLETED:
        s.stage = STAGE_GENERATE_RESULT
        st.rerun()

    # Error state (avatar setup failed) with recovery options
    if s.interview_status == STATUS_FAILED or s.avatar_error:
        with st.container(border=True, key="card_avatar_error"):
            st.markdown('<div class="section-label">Step 3 · Live AI Avatar Interview</div>', unsafe_allow_html=True)
            st.error(f"**The live avatar interview could not start:** {s.avatar_error or s.interview_error or 'Unknown error'}")
            st.caption(
                "Your resume, role and interview plan are safe. You can retry the avatar or continue with the built-in "
                "Guided Voice Interview right away."
            )
            c1, c2 = st.columns(2)
            if c1.button("🔄 Retry avatar setup", type="primary", use_container_width=True, key="retry_avatar"):
                interview_id = s.interview_id
                reset_interview_state()  # also deletes any half-created Beyond agent
                s.interview_mode = MODE_AVATAR
                s.interview_id = interview_id or new_interview_id()
                s.consent_given = True
                st.rerun()
            if c2.button("🎙️ Switch to Guided Voice Interview", use_container_width=True, key="switch_to_guided"):
                _switch_mode(MODE_GUIDED)
        return

    # First entry: build the interview plan and create the disposable Beyond agent
    if not s.avatar_agent_id or s.interview_status != STATUS_IN_PROGRESS:
        st.markdown(
            """
            <div class="loader-card">
              <div class="loader-orb"><span></span></div>
              <div>
                <div class="loader-title">Aria is preparing your personal interview room…</div>
                <div class="loader-sub">Creating a private, disposable live avatar session for this interview.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.spinner("Preparing your live avatar..."):
            try:
                plan = s.interview_plan
                if not plan:
                    plan = groq_service.generate_interview_plan(s.resume_data, s.selected_role, settings.question_limit)
                    s.interview_plan = plan
                greeting = sanitize_text(str(plan.get("greeting") or "")).strip() or (
                    f"Hello and welcome! I'm Aria, your interviewer today for the {s.selected_role} role. Shall we begin?"
                )
                system_prompt = prompts.build_beyond_system_prompt(
                    role=s.selected_role,
                    resume_data=s.resume_data,
                    plan=plan,
                    greeting=greeting,
                    question_limit=settings.question_limit,
                )
                agent = beyond_service.create_interview_agent(
                    system_prompt=system_prompt,
                    greeting=greeting,
                    max_session_minutes=settings.max_duration_minutes,
                )
            except (GroqServiceError, BeyondServiceError) as exc:
                s.avatar_error = str(exc)
                s.interview_status = STATUS_FAILED
                st.rerun()
        s.avatar_agent_id = agent["id"]
        s.avatar_embed_url = agent["embed_url"]
        s.greeting = greeting
        s.interview_demo_mode = bool(plan.get("demo_mode"))
        s.interview_status = STATUS_IN_PROGRESS
        s.interview_started_at = time.time()
        s.interview_ended_at = None
        s.interview_error = None
        st.rerun()

    embed_url = s.avatar_embed_url or beyond_service.get_agent_embed_url(s.avatar_agent_id)

    _render_room_header("Live AI Avatar · Beyond Presence")
    if s.interview_demo_mode:
        st.markdown(
            '<div class="notice notice-amber">⚡ <b>Offline demo mode:</b> the avatar follows a rule-based question plan '
            "and the final report uses heuristic scoring. Add <code>GROQ_API_KEY</code> for real AI questions.</div>",
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div class="notice">🎥 <b>How to interview with the live avatar:</b> allow microphone (and camera) access when '
        "asked, speak naturally with Aria, and end the call inside the avatar room when you're done. Then click "
        "<b>End Interview &amp; Evaluate</b> to get your report. If the embed cannot access your microphone, use the "
        "button below the video to open the avatar in its own tab.</div>",
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.65, 1], gap="medium")
    with left:
        iframe_html = f"""
        <!DOCTYPE html>
        <html><head><meta charset="utf-8"><style>
          html, body {{ margin:0; padding:0; background:#070B18; }}
          .shell {{ border-radius:18px; overflow:hidden; border:1px solid rgba(124,92,255,0.35);
                    box-shadow:0 20px 60px rgba(0,0,0,0.45); background:#0B1020; }}
          iframe {{ display:block; width:100%; height:590px; border:0; }}
        </style></head>
        <body><div class="shell">
          <iframe src="{esc(embed_url)}" allow="camera; microphone; fullscreen; autoplay; display-capture" allowfullscreen></iframe>
        </div></body></html>
        """
        _html_frame(iframe_html, height=606)
        st.link_button("↗ Open the live avatar in a new tab (recommended if the mic is blocked)", embed_url, use_container_width=True)

    with right:
        with st.container(border=True, key="card_avatar_info"):
            st.markdown(
                f"""
                <div class="card-title">Interview Room</div>
                <div class="mini-title" style="font-size:1.05rem">{esc(s.selected_role or "Interview")}</div>
                <div class="mini-desc">Live face-to-face interview with Aria, your Beyond Presence AI avatar.</div>
                <div class="card-title" style="margin-top:16px">Tips for a realistic interview</div>
                <ul class="consent-list">
                  <li>Use headphones if you can — it prevents echo and helps the avatar hear you clearly.</li>
                  <li>Speak naturally and take a moment to think before answering.</li>
                  <li>When you're finished, end the call in the avatar room, then click <b>End Interview &amp; Evaluate</b>.</li>
                  <li>Your plan: about {settings.question_limit} questions (~10–15 minutes).</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )
            st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
            if st.button("✅ End Interview & Evaluate", type="primary", use_container_width=True, key="end_avatar_interview"):
                _complete_avatar_interview()
            st.write("")
            if st.button("🎙️ Switch to Guided Voice Interview", use_container_width=True, key="avatar_switch_guided"):
                _switch_mode(MODE_GUIDED)
            st.caption(f"Interview ID: {s.interview_id or '—'}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def render_interview_room() -> None:
    """Route to the consent gate or the selected interview engine."""
    s = st.session_state
    if not s.selected_role:
        s.stage = STAGE_SELECT_ROLE
        st.rerun()
        return

    settings = get_settings()

    # If avatar mode was chosen but the key disappeared, fall back gracefully
    if s.interview_mode == MODE_AVATAR and not settings.beyond_available:
        reset_interview_state()
        s.interview_mode = MODE_GUIDED
        s.consent_given = False

    if not s.consent_given:
        _render_consent_gate(s.selected_role, s.interview_mode)
        return

    if s.interview_mode == MODE_AVATAR:
        _render_avatar_interview()
    else:
        _render_guided_interview()

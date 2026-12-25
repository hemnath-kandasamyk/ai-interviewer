"""Stage 3 - Full-screen AI interview room.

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

A tiny same-origin helper iframe drives the pieces Streamlit cannot update on
its own every second: the elapsed/remaining timers, the browser-fullscreen
button, the live camera preview tile and the who-is-speaking indicator.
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
    STAGE_INTERVIEW,
    STAGE_INTERVIEW_DONE,
    STAGE_SELECT_ROLE,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_IN_PROGRESS,
    STATUS_NOT_STARTED,
    elapsed_seconds,
    esc,
    format_duration,
    format_transcript,
    get_interview_config,
    get_settings,
    inline_html,
    language_code,
    load_asset_text,
    new_interview_id,
    next_follow_up_id,
    now_utc_iso,
    pair_transcript_to_qa,
    reset_interview_state,
)
from utils.validators import sanitize_text, validate_audio


# ---------------------------------------------------------------------------
# Raw HTML/JS templates
# ---------------------------------------------------------------------------
_ROOM_HELPER_HTML = """
<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:transparent;}</style></head>
<body>
<script>
(function(){
  var P = window.parent;
  var doc;
  try { doc = P.document; } catch (e) { return; }
  var START = __START__, END = __END__, DURATION = __DURATION__, CAMERA_ON = __CAMERA_ON__;
  if (P.__aiRoomHelperTimer) { try { clearInterval(P.__aiRoomHelperTimer); } catch (e) {} P.__aiRoomHelperTimer = null; }
  var camStream = P.__aiInterviewerCamStream || null;
  var camState = (camStream && camStream.active) ? 'ready' : 'idle';
  var camErrorMsg = '';

  function fmt(total){ total = Math.max(0, Math.floor(total)); var m = Math.floor(total / 60), s = total % 60; return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s; }
  function stopCam(){ if (camStream) { try { camStream.getTracks().forEach(function(t){ t.stop(); }); } catch (e) {} } camStream = null; P.__aiInterviewerCamStream = null; camState = 'idle'; }
  function camHost(){
    // Avatar room: inline slot inside the info column. Guided room: the keyed stage container.
    var inline = doc.querySelector('#ai-room-cam-slot.room-cam-inline');
    if (inline) return inline;
    return doc.querySelector('.st-key-room_stage');
  }
  function removeStrayCamTiles(keep){
    try {
      doc.querySelectorAll('.cam-tile').forEach(function(t){
        if (t !== keep && !(keep && keep.contains(t))) t.remove();
      });
    } catch (e) {}
  }
  function paintCam(mode, msg){
    var host = camHost(); if (!host) return null;
    var inline = host.id === 'ai-room-cam-slot';
    var tile = null;
    if (inline) {
      tile = host.querySelector('.cam-tile');
    } else {
      for (var i = 0; i < host.children.length; i++) {
        var child = host.children[i];
        if (child.classList && child.classList.contains('cam-tile')) { tile = child; break; }
      }
    }
    if (!tile) {
      tile = doc.createElement('div');
      tile.className = inline ? 'cam-tile' : 'cam-tile room-cam-overlay';
      tile.innerHTML = '<video autoplay muted playsinline></video><div class="cam-placeholder" style="display:none"></div><span class="cam-tag">You</span>';
      host.appendChild(tile);
    }
    removeStrayCamTiles(tile);
    var video = tile.querySelector('video'); var ph = tile.querySelector('.cam-placeholder');
    if (mode === 'live') { ph.style.display = 'none'; video.style.display = 'block'; }
    else {
      video.style.display = 'none'; ph.style.display = 'flex';
      ph.innerHTML = '<span class="mi">videocam_off</span><span></span>';
      ph.querySelector('span:last-child').textContent = msg;
      if (video.srcObject) { try { video.srcObject = null; } catch (e) {} }
    }
    return { video: video, tile: tile };
  }
  function ensureCamera(){
    if (!camHost()) return;
    if (!CAMERA_ON) { if (camStream) stopCam(); paintCam('off', 'Camera is off'); return; }
    if (camState === 'error') { paintCam('off', camErrorMsg); return; }
    if (camStream && camStream.active) {
      camState = 'ready';
      var parts = paintCam('live');
      if (parts && parts.video && parts.video.srcObject !== camStream) { try { parts.video.srcObject = camStream; parts.video.play().catch(function(){}); } catch (e) {} }
      return;
    }
    if (camState === 'requesting') return;
    if (!P.navigator.mediaDevices || !P.navigator.mediaDevices.getUserMedia) { camState = 'error'; camErrorMsg = 'Camera is not supported in this browser'; paintCam('off', camErrorMsg); return; }
    camState = 'requesting'; paintCam('off', 'Requesting camera access…');
    P.navigator.mediaDevices.getUserMedia({ video: true, audio: false }).then(function(stream){
      camStream = stream; P.__aiInterviewerCamStream = stream; camState = 'ready';
      var parts = paintCam('live');
      if (parts && parts.video) { try { parts.video.srcObject = stream; parts.video.play().catch(function(){}); } catch (e) {} }
    }).catch(function(err){
      camState = 'error';
      var name = err && err.name ? err.name : '';
      if (name === 'NotAllowedError' || name === 'SecurityError') camErrorMsg = 'Camera permission blocked — allow camera access in your browser, then toggle the camera off and on.';
      else if (name === 'NotFoundError' || name === 'DevicesNotFoundError' || name === 'OverconstrainedError') camErrorMsg = 'No camera was found on this device';
      else if (name === 'NotReadableError') camErrorMsg = 'Your camera is in use by another app';
      else camErrorMsg = 'Camera preview unavailable — check browser permissions';
      paintCam('off', camErrorMsg);
    });
  }
  function fsLabel(btn){
    var active = !!doc.fullscreenElement;
    var label = btn.querySelector('.fs-label'); var icon = btn.querySelector('.mi');
    if (label) label.textContent = active ? 'Exit full screen' : 'Full screen';
    if (icon) icon.textContent = active ? 'fullscreen_exit' : 'fullscreen';
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  }
  function wireFullscreen(){
    var slot = doc.getElementById('ai-room-fs-slot'); if (!slot) return;
    var btn = slot.querySelector('.room-fs-btn');
    if (!btn) {
      btn = doc.createElement('button'); btn.type = 'button'; btn.className = 'room-fs-btn';
      btn.innerHTML = '<span class="mi">fullscreen</span><span class="fs-label">Full screen</span>';
      btn.setAttribute('aria-label', 'Toggle full screen');
      btn.addEventListener('click', function(){
        try {
          if (!doc.fullscreenElement) {
            var el = doc.documentElement;
            var req = el.requestFullscreen || el.webkitRequestFullscreen;
            if (req) { var r = req.call(el); if (r && r.catch) r.catch(function(){}); }
          } else {
            var ex = doc.exitFullscreen || doc.webkitExitFullscreen;
            if (ex) { var r2 = ex.call(doc); if (r2 && r2.catch) r2.catch(function(){}); }
          }
        } catch (e) {}
        setTimeout(function(){ var b = slot.querySelector('.room-fs-btn'); if (b) fsLabel(b); }, 300);
      });
      slot.appendChild(btn);
    }
    fsLabel(btn);
  }
  function updateSpeaking(){
    var wrap = doc.querySelector('.room-speaking-row'); if (!wrap) return;
    var mode = wrap.getAttribute('data-mode') || 'guided';
    var a = doc.querySelector('.speaking-pill.aria'); var y = doc.querySelector('.speaking-pill.you');
    var label = doc.querySelector('.room-turn-label');
    var frame = doc.querySelector('.st-key-room_stage .avatar-frame');
    if (mode === 'avatar') {
      if (a) a.classList.add('active');
      if (y) y.classList.add('active');
      if (frame) frame.classList.remove('speaking');
      if (label) label.textContent = 'Live with Aria — speak naturally, then end the call in the avatar room.';
      return;
    }
    var speaking = false;
    try { if (P.speechSynthesis && P.speechSynthesis.speaking) speaking = true; } catch (e) {}
    try { doc.querySelectorAll('audio').forEach(function(el){ try { if (!el.paused && !el.ended && el.currentTime > 0) speaking = true; } catch (e) {} }); } catch (e) {}
    if (a) a.classList.toggle('active', speaking);
    if (y) y.classList.toggle('active', !speaking);
    if (frame) frame.classList.toggle('speaking', speaking);
    if (label) label.textContent = speaking ? 'Aria is speaking…' : 'Your turn — answer when you are ready.';
  }
  var timerId = setInterval(tick, 400);
  P.__aiRoomHelperTimer = timerId;
  function ownStop(){ if (P.__aiRoomHelperTimer === timerId) { clearInterval(timerId); P.__aiRoomHelperTimer = null; } }
  function tick(){
    if (P.__aiRoomHelperTimer !== timerId) { clearInterval(timerId); return; }
    if (!doc.querySelector('.room-mode-marker')) { ownStop(); if (camStream) stopCam(); return; }
    var now = END || Date.now();
    var elapsed = Math.max(0, (now - START) / 1000);
    var remaining = Math.max(0, DURATION - elapsed);
    var els = doc.querySelectorAll('[data-ai-elapsed]');
    for (var i = 0; i < els.length; i++) els[i].textContent = fmt(elapsed);
    var rem = doc.querySelectorAll('[data-ai-remaining]');
    for (var j = 0; j < rem.length; j++) rem[j].textContent = fmt(remaining);
    var boxes = doc.querySelectorAll('.room-time-box[data-ai-remaining-box]');
    for (var k = 0; k < boxes.length; k++) boxes[k].classList.toggle('low', remaining <= 120);
    wireFullscreen(); ensureCamera(); updateSpeaking();
  }
  tick();
  window.addEventListener('pagehide', function(){ ownStop(); });
})();
</script>
</body></html>
"""

_SPEAK_HTML = """
<script>
(function() {
  const NONCE = __NONCE__;
  try {
    const P = (window.parent && window.parent.speechSynthesis) ? window.parent : window;
    if (!P.speechSynthesis) return;
    const Ctor = P.SpeechSynthesisUtterance || SpeechSynthesisUtterance;
    P.speechSynthesis.cancel();
    const u = new Ctor(__TEXT__);
    u.lang = __LANG__;
    u.rate = 1.0;
    u.pitch = 1.0;
    const voices = P.speechSynthesis.getVoices() || [];
    const TA = __IS_TA__;
    let preferred = null;
    if (TA) preferred = voices.find(v => /^ta/i.test(v.lang)) || null;
    if (!preferred) preferred = voices.find(v => /^en/i.test(v.lang) && /(aria|zira|samantha|jenny|google us english|female)/i.test(v.name)) || voices.find(v => /^en/i.test(v.lang)) || null;
    if (preferred) u.voice = preferred;
    P.speechSynthesis.speak(u);
  } catch (err) {}
})();
</script>
<!-- speech nonce: __NONCE__ -->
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


def _render_room_helper() -> None:
    """Hidden helper iframe: timers, fullscreen button, camera preview, speaking state."""
    s = st.session_state
    config = get_interview_config()
    started = s.interview_started_at or time.time()
    ended = s.interview_ended_at
    html = (
        _ROOM_HELPER_HTML.replace("__START__", str(int(started * 1000)))
        .replace("__END__", str(int(ended * 1000) if ended else 0))
        .replace("__DURATION__", str(int(config["duration_minutes"]) * 60))
        .replace("__CAMERA_ON__", "true" if s.get("camera_on") else "false")
    )
    with st.container(key="room_helper"):
        _html_frame(html, height=1)


# ---------------------------------------------------------------------------
# Room-control callbacks (run before the script reruns)
# ---------------------------------------------------------------------------
def _toggle_mic() -> None:
    s = st.session_state
    s.mic_muted = not bool(s.get("mic_muted"))
    if s.mic_muted:
        # Drop any un-submitted recording so a muted candidate does not send stale audio.
        for key in [k for k in list(s.keys()) if str(k).startswith("answer_audio_")]:
            try:
                del s[key]
            except Exception:
                pass


def _toggle_camera() -> None:
    s = st.session_state
    s.camera_on = not bool(s.get("camera_on"))


def _toggle_captions() -> None:
    s = st.session_state
    s.captions_on = not bool(s.get("captions_on"))


def _request_end() -> None:
    st.session_state.confirm_end = True


def _finish_interview() -> None:
    """End the interview and move to the completion screen (not straight to evaluation)."""
    s = st.session_state
    now = time.time()
    if not s.interview_started_at:
        s.interview_started_at = now
    s.interview_ended_at = now
    s.interview_status = STATUS_COMPLETED
    s.confirm_end = False
    s.stage = STAGE_INTERVIEW_DONE
    st.rerun()


# ---------------------------------------------------------------------------
# Consent gate
# ---------------------------------------------------------------------------
def _render_consent_gate(role: str, mode: str) -> None:
    s = st.session_state
    settings = get_settings()
    config = get_interview_config()
    is_avatar = mode == MODE_AVATAR

    st.markdown(
        inline_html(
            f"""
            <div class="page-head">
              <div class="section-label">Step 3 · AI Face-to-Face Interview</div>
              <h1 class="page-title">You're interviewing for <span class="grad-text">{esc(role)}</span></h1>
              <p class="page-sub">One last step before Aria joins you. Review how your microphone and data are used,
              then give your consent to begin the interview.</p>
            </div>
            """
        ),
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
                '<div class="section-label">Before we begin</div><div class="h3">Consent &amp; microphone access</div>',
                unsafe_allow_html=True,
            )
            st.markdown(f'<p class="body-text">{body}</p>', unsafe_allow_html=True)
            st.markdown(
                inline_html(
                    f"""
                    <ul class="consent-list">
                      <li>Audio is processed only to conduct and evaluate this mock interview.</li>
                      <li>Recordings, transcripts and scores live only in this browser session and are discarded when you start a new interview or close the tab.</li>
                      <li>Nothing is posted publicly or shared with third parties beyond the configured AI providers (Groq / Beyond Presence).</li>
                      <li>{last_bullet}</li>
                    </ul>
                    """
                ),
                unsafe_allow_html=True,
            )
            consent = st.checkbox(
                "I consent to microphone use and AI processing of my answers for this mock interview.",
                key="consent_checkbox",
            )
            btn_col, back_col = st.columns([1.65, 1], gap="small")
            with btn_col:
                if st.button(
                    "I'm ready — begin the interview",
                    type="primary",
                    icon=":material/mic:",
                    width="stretch",
                    disabled=not consent,
                    key="begin_interview",
                ):
                    s.consent_given = True
                    s.confirm_end = False
                    s.interview_error = None
                    st.rerun()
            with back_col:
                if st.button(
                    "Change role",
                    icon=":material/arrow_back:",
                    width="stretch",
                    key="back_role_from_consent",
                ):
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
                inline_html(
                    f"""
                    <div class="card-title">What to expect</div>
                    <div class="stat-row">
                      <div class="stat-box"><div class="stat-value">{config['num_questions']}</div><div class="stat-label">Questions</div></div>
                      <div class="stat-box"><div class="stat-value">{config['duration_minutes']}<span style="font-size:.8rem"> min</span></div><div class="stat-label">Max time</div></div>
                      <div class="stat-box"><div class="stat-value" style="font-size:1.05rem">{esc(config['difficulty'])}</div><div class="stat-label">Level</div></div>
                    </div>
                    <ul class="consent-list" style="margin-top:14px">
                      <li>{esc(config['interview_type'])} interview · {esc(config['language'])} · most questions are tailored to your resume and target role.</li>
                      <li>One question at a time, with natural follow-ups when your answer can go deeper.</li>
                      <li>{voice_bullet}</li>
                      <li>The room opens in a focused full-screen layout with mic, camera, captions and an end-interview confirmation.</li>
                    </ul>
                    """
                ),
                unsafe_allow_html=True,
            )
        st.markdown(
            '<div class="notice notice-green" style="margin-top:2px"><span class="mi">lock</span> <b>Private by design:</b> '
            "Aria evaluates the content of your answers only — never your appearance, personality or confidence.</div>",
            unsafe_allow_html=True,
        )
        if settings.demo_mode and str(config.get("language")).lower() == "tamil":
            st.markdown(
                '<div class="notice notice-amber"><span class="mi">bolt</span> <b>Tamil in demo mode:</b> without a '
                "Groq key the offline demo falls back to English questions.</div>",
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# Full-screen room chrome (top bar, toolbar, confirmation, helper)
# ---------------------------------------------------------------------------
def _render_room_topbar(*, mode_label: str, status_text: str, status_class: str = "") -> None:
    s = st.session_state
    config = get_interview_config()
    logo = load_asset_text("logo.svg")
    elapsed = elapsed_seconds() if s.interview_status == STATUS_IN_PROGRESS else 0
    remaining = max(0, int(config["duration_minutes"]) * 60 - elapsed)
    status_cls = f" {status_class}" if status_class else ""
    st.markdown(
        inline_html(
            f"""
            <div class="room-topbar">
              <div class="room-brand">
                <span class="side-logo">{logo}</span>
                <div>
                  <div class="room-brand-title">AI Interviewer</div>
                  <div class="room-brand-role">{esc(s.selected_role or "Interview")} · {esc(mode_label)}</div>
                </div>
              </div>
              <div class="room-top-mid">
                <span class="room-live-chip{status_cls}"><span class="live-dot"></span>{esc(status_text)}</span>
                <span class="badge badge-purple">{esc(config['interview_type'])} · {esc(config['difficulty'])}</span>
                <span class="badge badge-muted">{esc(config['language'])} · {config['num_questions']} questions</span>
              </div>
              <div class="room-timers">
                <div class="room-time-box">
                  <span class="mi">schedule</span>
                  <div><span class="k">Elapsed</span><span class="v" data-ai-elapsed>{esc(format_duration(elapsed))}</span></div>
                </div>
                <div class="room-time-box" data-ai-remaining-box>
                  <span class="mi">hourglass_bottom</span>
                  <div><span class="k">Remaining</span><span class="v" data-ai-remaining>{esc(format_duration(remaining))}</span></div>
                </div>
              </div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def _render_room_toolbar(*, end_key: str, mode: str) -> None:
    s = st.session_state
    is_avatar = mode == MODE_AVATAR
    with st.container(key="room_toolbar"):
        cols = st.columns([1.08, 1.12, 1.16, 1.18, 2.0, 1.3], gap="small", vertical_alignment="center")

        with cols[0]:
            if s.mic_muted:
                st.button(
                    "Mic off",
                    key="room_mic_toggle",
                    icon=":material/mic_off:",
                    width="stretch",
                    on_click=_toggle_mic,
                    help="Turn the microphone back on",
                )
            else:
                st.button(
                    "Mic on",
                    key="room_mic_toggle",
                    icon=":material/mic:",
                    type="primary",
                    width="stretch",
                    on_click=_toggle_mic,
                    help="Mute the microphone",
                )

        with cols[1]:
            if s.camera_on:
                st.button(
                    "Camera on",
                    key="room_camera_toggle",
                    icon=":material/videocam:",
                    type="primary",
                    width="stretch",
                    on_click=_toggle_camera,
                    help="Turn the camera preview off",
                )
            else:
                st.button(
                    "Camera off",
                    key="room_camera_toggle",
                    icon=":material/videocam_off:",
                    width="stretch",
                    on_click=_toggle_camera,
                    help="Turn the camera preview on",
                )

        with cols[2]:
            if s.captions_on:
                st.button(
                    "Captions on",
                    key="room_captions_toggle",
                    icon=":material/subtitles:",
                    type="primary",
                    width="stretch",
                    on_click=_toggle_captions,
                    help="Hide captions",
                )
            else:
                st.button(
                    "Captions off",
                    key="room_captions_toggle",
                    icon=":material/subtitles_off:",
                    width="stretch",
                    on_click=_toggle_captions,
                    help="Show captions of the current question",
                )

        with cols[3]:
            st.markdown('<div id="ai-room-fs-slot" class="room-fs-slot"></div>', unsafe_allow_html=True)

        with cols[4]:
            st.markdown("", unsafe_allow_html=True)

        with cols[5]:
            with st.container(key="room_end_wrap"):
                st.button(
                    "End Interview",
                    key=end_key,
                    icon=":material/call_end:",
                    width="stretch",
                    on_click=_request_end,
                    help="Finish the interview and continue to your report",
                )

    if is_avatar and s.mic_muted:
        st.caption("Mic is marked muted in this room — use the avatar call's own mute control as well if you need silence.")


def _render_end_confirm(*, answered: int, limit: int, mode: str) -> None:
    s = st.session_state
    is_avatar = mode == MODE_AVATAR
    if is_avatar:
        body = (
            "Aria will fetch your conversation transcript from the avatar room and prepare your report. "
            "If you are still in the call, end it inside the avatar room as well."
        )
        can_end = True
        confirm_label = "Yes, end interview"
    else:
        body = (
            f"You have answered <b>{answered} of {limit}</b> questions. Everything you have answered so far is kept "
            "and will be used to generate your report."
        )
        can_end = answered > 0
        confirm_label = "Yes, end interview"

    st.markdown(
        inline_html(
            f"""
            <div class="room-confirm">
              <div class="room-confirm-card">
                <div class="confirm-icon"><span class="mi">logout</span></div>
                <div class="section-label">End Interview</div>
                <h2>End this interview now?</h2>
                <p>{body}</p>
              </div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )
    with st.container(key="room_confirm_actions"):
        c1, c2 = st.columns(2, gap="small")
        with c1:
            yes = st.button(
                confirm_label,
                type="primary",
                icon=":material/check_circle:",
                width="stretch",
                key="confirm_end_yes",
                disabled=not can_end,
            )
        with c2:
            no = st.button(
                "Continue interview",
                icon=":material/arrow_back:",
                width="stretch",
                key="confirm_end_no",
            )
    if not can_end:
        st.caption("Answer at least one question before ending so a report can be generated.")
    if no:
        s.confirm_end = False
        st.rerun()
    if yes:
        s.confirm_end = False
        if is_avatar:
            _complete_avatar_interview()
        else:
            _finish_interview()


# ---------------------------------------------------------------------------
# Guided voice interview helpers
# ---------------------------------------------------------------------------
def _avatar_stage_html(role: str, config: dict, demo: bool) -> str:
    svg = load_asset_text("avatar.svg") or (
        '<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg"><circle cx="120" cy="120" r="116" fill="#1D1B45"/>'
        '<circle cx="120" cy="96" r="44" fill="#F8D9C7"/><path d="M28 224c4-44 40-66 68-74h48c28 8 64 30 68 74z" fill="#6D5DFC"/></svg>'
    )
    engine_tag = (
        '<span class="tag"><span class="mi" style="font-size:14px">bolt</span> Offline demo engine</span>'
        if demo
        else '<span class="tag"><span class="mi" style="font-size:14px">auto_awesome</span> Powered by Groq</span>'
    )
    return inline_html(
        f"""
        <div class="avatar-stage">
          <div class="avatar-halo"></div>
          <div class="room-stage-label"><span class="live-dot"></span> AI Interviewer</div>
          <div class="avatar-frame">{svg}</div>
          <div class="avatar-name"><span class="live-dot"></span> Aria <span class="muted" style="font-weight:500;font-size:.82rem">· AI Interviewer</span></div>
          <div class="avatar-sub">Interviewing for {esc(role)}</div>
          <div class="avatar-tags">
            <span class="tag"><span class="mi" style="font-size:14px">mic</span> Voice enabled</span>
            {engine_tag}
            <span class="tag"><span class="mi" style="font-size:14px">translate</span> {esc(config['language'])}</span>
          </div>
        </div>
        """
    )


def _render_speaking_row(*, mode: str) -> None:
    is_avatar = mode == MODE_AVATAR
    initial_aria = " active" if is_avatar else " active"
    initial_you = " active" if is_avatar else ""
    label = (
        "Live with Aria — speak naturally, then end the call in the avatar room."
        if is_avatar
        else "Aria is asking…"
    )
    st.markdown(
        inline_html(
            f"""
            <div class="room-speaking-row" data-mode="{esc(mode)}">
              <span class="speaking-pill aria{initial_aria}"><span class="mi">graphic_eq</span> Aria</span>
              <span class="speaking-pill you{initial_you}"><span class="mi">mic</span> You</span>
            </div>
            <div class="room-turn-label">{esc(label)}</div>
            """
        ),
        unsafe_allow_html=True,
    )


def _render_captions(*, aria_text: str, note: str = "") -> None:
    note_html = f'<p class="cap-you" style="color:#97A2BC">{esc(note)}</p>' if note else ""
    st.markdown(
        inline_html(
            f"""
            <div class="captions-box">
              <div class="cap-label">Captions · {esc("Aria")}</div>
              <p>{esc(aria_text)}</p>
              {note_html}
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def _speak_with_browser(text: str, language: str = "English", nonce: int = 0) -> None:
    """Fallback voice output using the browser's built-in speech synthesis.

    Runs in the parent window so the room helper can detect when Aria is speaking.
    """
    is_tamil = str(language or "").lower() == "tamil"
    html = (
        _SPEAK_HTML.replace("__TEXT__", json.dumps(text))
        .replace("__LANG__", json.dumps("ta-IN" if is_tamil else "en-US"))
        .replace("__IS_TA__", "true" if is_tamil else "false")
        .replace("__NONCE__", str(int(nonce)))
    )
    _html_frame(html, height=1)


def _ensure_guided_started() -> bool:
    """Generate the personalised interview plan once, before the first question."""
    s = st.session_state
    if s.interview_status == STATUS_IN_PROGRESS and s.questions:
        return True

    config = get_interview_config()
    limit = int(config["num_questions"])
    st.markdown(
        inline_html(
            f"""
            <div class="room-loading">
              <div class="loader-card">
                <div class="loader-orb"><span></span></div>
                <div>
                  <div class="loader-title">Aria is preparing your personalised interview…</div>
                  <div class="loader-sub">Building {limit} {esc(config['difficulty'].lower())} · {esc(config['interview_type'])} questions from your resume for the {esc(s.selected_role or "target")} role, in {esc(config['language'])}.</div>
                </div>
              </div>
              <div class="room-loading-note">This usually takes a few seconds. Aria will speak first as soon as your room is ready.</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )
    with st.spinner("Preparing your questions..."):
        try:
            plan = groq_service.generate_interview_plan(
                s.resume_data,
                s.selected_role,
                limit,
                interview_type=config["interview_type"],
                difficulty=config["difficulty"],
                language=config["language"],
            )
        except GroqServiceError as exc:
            s.interview_status = STATUS_FAILED
            s.interview_error = str(exc)
            return False

    greeting = sanitize_text(str(plan.get("greeting") or "")).strip()
    questions = []
    for idx, q in enumerate(plan.get("questions") or []):
        question_text = str(q.get("question") or "").strip()
        if not question_text:
            continue
        questions.append(
            {
                "id": f"q{idx + 1}",
                "category": q.get("category") or "General",
                "question": question_text,
                "focus": q.get("focus") or "",
                "source": "plan",
                "lead_in": greeting if idx == 0 else "",
            }
        )
    if not questions:
        s.interview_status = STATUS_FAILED
        s.interview_error = "Aria could not prepare interview questions for this resume and role. Please retry."
        return False

    s.interview_plan = plan
    s.greeting = greeting
    s.questions = questions
    s.current_question_index = 0
    s.current_question = questions[0]
    s.interview_demo_mode = bool(plan.get("demo_mode"))
    s.interview_status = STATUS_IN_PROGRESS
    s.interview_started_at = time.time()
    s.interview_ended_at = None
    s.interview_error = None
    s.pending_lead_in = ""
    return True


def _resolve_answer(audio_val, typed_val: str | None, language: str = "English") -> tuple[str, str]:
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
                    transcript = speech_service.transcribe_audio(
                        audio_bytes,
                        getattr(audio_val, "name", "answer.wav"),
                        language=language_code(language),
                    )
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
    config = get_interview_config()
    limit = int(config["num_questions"])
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
    config = get_interview_config()
    language = config["language"]
    qid = question["id"]
    speak_text = " ".join(
        part for part in [question.get("lead_in") or "", question.get("question") or ""] if str(part).strip()
    ).strip()
    if not speak_text:
        return

    audio_map = s.question_audio if isinstance(s.question_audio, dict) else {}
    if qid not in audio_map:
        if str(language).lower() == "english":
            audio_map[qid] = speech_service.synthesize_speech(speak_text) or b""
        else:
            # Groq Orpheus TTS is English-only; non-English questions use browser speech.
            audio_map[qid] = b""
        s.question_audio = audio_map

    audio_bytes = audio_map.get(qid) or b""
    play_count = int(s.get("audio_play_count") or 0)
    first_play = s.audio_played_for != qid
    key_suffix = f"{qid}_{play_count}"

    replay_clicked = False
    with st.container(key=f"audio_box_{key_suffix}"):
        a, b = st.columns([5, 1.35], gap="small", vertical_alignment="center")
        with a:
            if audio_bytes:
                st.audio(audio_bytes, format="audio/wav", autoplay=first_play)
            else:
                hint = (
                    "Aria reads this question with your browser's voice. Press Replay if you don't hear it."
                    if str(language).lower() == "english"
                    else f"Aria reads this question with your browser's {esc(language)} voice (availability depends on your device). Press Replay if you don't hear it."
                )
                st.markdown(
                    f'<div class="audio-hint"><span class="mi" style="font-size:15px">volume_up</span> {hint}</div>',
                    unsafe_allow_html=True,
                )
        with b:
            replay_clicked = st.button(
                "Replay",
                icon=":material/replay:",
                width="stretch",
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
        _speak_with_browser(speak_text, language=language, nonce=play_count)
        s.browser_spoken_for = qid


def _render_progress(answered: int, limit: int) -> None:
    pct = min(100.0, max(0.0, (answered / float(limit)) * 100.0)) if limit else 0.0
    q_number = min(answered + 1, limit)
    dots = "".join(
        f'<span class="q-dot {"done" if i < answered else ("current" if i == answered else "")}"></span>'
        for i in range(limit)
    )
    st.markdown(
        inline_html(
            f"""
            <div class="q-progress-card">
              <div class="q-progress-top">
                <span class="badge badge-purple">Question {q_number} of {limit}</span>
                <span class="muted small">{answered} answered · Aria adapts follow-ups to your answers</span>
              </div>
              <div class="q-progress"><div class="q-progress-fill" style="width:{pct:.1f}%"></div></div>
              <div class="q-dots">{dots}</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def _render_guided_error() -> None:
    s = st.session_state
    settings = get_settings()
    with st.container(key="room_error_shell"):
        st.markdown(
            inline_html(
                f"""
                <div class="room-error-wrap">
                  <div class="card room-error-card">
                    <div class="section-label">Step 3 · AI Interview</div>
                    <div class="card-title">The interview could not start</div>
                    <p class="body-text">{esc(s.interview_error or "Unknown error")}</p>
                    <p class="muted small" style="margin-top:8px">Your resume, role and configuration are still loaded. Retry when you're ready, or switch to the other interview mode.</p>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button(
                "Retry",
                type="primary",
                icon=":material/refresh:",
                width="stretch",
                key="retry_guided_start",
            ):
                s.interview_status = STATUS_NOT_STARTED
                s.interview_error = None
                st.rerun()
        with c2:
            if settings.beyond_available and s.interview_mode != MODE_AVATAR:
                if st.button(
                    "Use Live AI Avatar instead",
                    icon=":material/videocam:",
                    width="stretch",
                    key="failed_to_avatar",
                ):
                    _switch_mode(MODE_AVATAR)
            else:
                if st.button(
                    "Back to role selection",
                    icon=":material/arrow_back:",
                    width="stretch",
                    key="failed_to_role",
                ):
                    s.stage = STAGE_SELECT_ROLE
                    st.rerun()


def _render_guided_interview() -> None:
    s = st.session_state
    config = get_interview_config()
    limit = int(config["num_questions"])
    language = config["language"]

    if s.interview_status == STATUS_COMPLETED:
        s.stage = STAGE_INTERVIEW_DONE
        st.rerun()

    if s.interview_status == STATUS_FAILED and s.interview_error:
        _render_guided_error()
        return

    was_started = s.interview_status == STATUS_IN_PROGRESS and bool(s.questions)
    started = _ensure_guided_started()
    if not started or not was_started:
        # Rerun once the plan is ready (or failed) so the loading card is replaced by the room / error card.
        st.rerun()

    answered = len(s.responses)

    # ---- Full-screen end confirmation ------------------------------------
    with st.container(key="room_shell"):
        if s.confirm_end:
            _render_room_topbar(
                mode_label="Guided Voice Interview",
                status_text="Interview paused",
                status_class="connecting",
            )
            _render_end_confirm(answered=answered, limit=limit, mode=MODE_GUIDED)
            return

        # Make sure the next question exists (plan ran out -> ask Groq for one more)
        idx = s.current_question_index
        if idx >= len(s.questions):
            if s.interview_status != STATUS_IN_PROGRESS:
                return
            try:
                with st.spinner("Aria is thinking of the next question..."):
                    nxt = groq_service.generate_next_question(
                        s.selected_role,
                        s.resume_data,
                        s.questions,
                        interview_type=config["interview_type"],
                        difficulty=config["difficulty"],
                        language=language,
                    )
            except GroqServiceError as exc:
                with st.container(border=True, key="card_next_error"):
                    st.error(f"**Could not prepare the next question:** {exc}")
                    c1, c2 = st.columns([1, 1.4])
                    with c1:
                        if st.button(
                            "Try again",
                            type="primary",
                            icon=":material/refresh:",
                            width="stretch",
                            key="retry_next_question",
                        ):
                            st.rerun()
                    with c2:
                        if s.responses and st.button(
                            "End Interview",
                            icon=":material/call_end:",
                            width="stretch",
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

        status_text = "Demo mode · on-device" if s.interview_demo_mode else "Live · connected"
        status_class = "connecting" if s.interview_demo_mode else ""
        _render_room_topbar(
            mode_label="Guided Voice Interview",
            status_text=status_text,
            status_class=status_class,
        )
        _render_room_toolbar(end_key=f"end_{qid}", mode=MODE_GUIDED)

        left, right = st.columns([1.12, 1], gap="medium")

        with left:
            with st.container(key="room_stage"):
                st.markdown('<div class="room-stage-marker"></div>', unsafe_allow_html=True)
                st.markdown(
                    _avatar_stage_html(s.selected_role or "this role", config, bool(s.interview_demo_mode)),
                    unsafe_allow_html=True,
                )
                _render_speaking_row(mode=MODE_GUIDED)
                if s.captions_on:
                    lead_in = sanitize_text(str(question.get("lead_in") or "")).strip()
                    caption_text = " ".join(part for part in [lead_in, question.get("question") or ""] if part)
                    _render_captions(aria_text=caption_text)

        with right:
            with st.container(border=True, key="room_question_wrap"):
                if s.interview_demo_mode:
                    demo_note = "Offline demo mode: questions come from the built-in bank and feedback is rule-based."
                    if str(language).lower() != "english":
                        demo_note += f" {language} selection falls back to English in offline demo mode."
                    st.markdown(
                        f'<div class="notice notice-amber" style="margin:0 0 8px;padding:8px 11px;font-size:0.78rem">'
                        f'<span class="mi" style="font-size:15px">bolt</span> {esc(demo_note)}</div>',
                        unsafe_allow_html=True,
                    )

                _render_progress(answered, limit)

                lead_in = sanitize_text(str(question.get("lead_in") or "")).strip()
                lead_html = f'<div class="lead-in">Aria: “{esc(lead_in)}”</div>' if lead_in else ""
                st.markdown(
                    inline_html(
                        f"""
                        <div class="q-head">
                          <span class="badge badge-purple">{esc(question.get("category") or "Question")}</span>
                          <span class="muted small">Question {q_number} of {limit}</span>
                        </div>
                        {lead_html}
                        <div class="q-text">{esc(question.get("question") or "")}</div>
                        """
                    ),
                    unsafe_allow_html=True,
                )

                _render_question_audio(question)
                st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

                audio_key = f"answer_audio_{qid}"
                text_key = f"answer_text_{qid}"

                c1, c2 = st.columns([1, 1.15], gap="medium")
                with c1:
                    st.markdown('<div class="input-label"><span class="mi" style="font-size:15px">mic</span> Speak your answer</div>', unsafe_allow_html=True)
                    if s.mic_muted:
                        st.markdown(
                            '<div class="notice" style="margin:2px 0 0;padding:11px 13px;font-size:0.82rem">'
                            '<b>Microphone is muted.</b> Use <b>Mic off</b> in the toolbar above to record, or type your answer.</div>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.audio_input("Record your answer", key=audio_key, label_visibility="collapsed")
                        st.caption("Click the mic, speak naturally, then stop the recording. If your browser blocks the mic, allow microphone access in the address bar or type your answer.")
                with c2:
                    st.markdown('<div class="input-label"><span class="mi" style="font-size:15px">keyboard</span> Or type your answer</div>', unsafe_allow_html=True)
                    st.text_area(
                        "Type your answer",
                        key=text_key,
                        height=110,
                        placeholder="Prefer typing? Write your answer here...",
                        label_visibility="collapsed",
                    )
                    st.caption("Typed answers are used if no recording is attached.")

                st.write("")
                submit_clicked = st.button(
                    "Submit Answer",
                    type="primary",
                    icon=":material/send:",
                    width="stretch",
                    key=f"submit_{qid}",
                )

                if submit_clicked:
                    audio_val = s.get(audio_key) if not s.mic_muted else None
                    typed_val = s.get(text_key)
                    answer_text, notice = _resolve_answer(audio_val, typed_val, language=language)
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
                                    interview_type=config["interview_type"],
                                    difficulty=config["difficulty"],
                                    language=language,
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
            with st.expander(
                f"Interview transcript · {len(s.responses)} answer{'s' if len(s.responses) != 1 else ''}",
                expanded=False,
            ):
                rows = ""
                for i, r in enumerate(s.responses, start=1):
                    rows += (
                        '<div class="transcript-item">'
                        f'<div class="t-q"><b>Q{i}.</b> {esc(r.get("question") or "")}</div>'
                        f'<div class="t-a"><b>You:</b> {esc(r.get("answer") or "")}</div>'
                        "</div>"
                    )
                st.markdown(rows, unsafe_allow_html=True)

        _render_room_helper()


# ---------------------------------------------------------------------------
# Beyond Presence live avatar interview
# ---------------------------------------------------------------------------
def _complete_avatar_interview() -> None:
    s = st.session_state
    if not s.avatar_agent_id:
        s.interview_error = "The avatar session was not initialised. Please retry the avatar setup."
        st.rerun()
        return
    with st.spinner("Fetching your interview transcript from the avatar room..."):
        try:
            conversation_id, messages = beyond_service.fetch_interview_transcript(s.avatar_agent_id)
        except BeyondServiceError as exc:
            s.interview_error = (
                f"Could not fetch the interview transcript: {exc} "
                "Your conversation is not lost — wait a few seconds and click End Interview again."
            )
            st.rerun()
            return

    pairs = pair_transcript_to_qa(messages)
    if not pairs:
        s.interview_error = (
            "No completed question-and-answer turns were found yet. Make sure you spoke with the avatar and allowed "
            "microphone access, finish the call inside the avatar room, then click End Interview again."
        )
        st.rerun()
        return

    s.avatar_conversation_id = conversation_id
    s.responses = [
        {"question": pair["question"], "answer": pair["answer"], "source": "beyond_avatar"} for pair in pairs
    ]
    s.transcript_text = format_transcript(messages)
    beyond_service.delete_agent(s.avatar_agent_id)
    s.avatar_agent_id = None
    s.avatar_embed_url = None
    s.interview_error = None
    _finish_interview()


def _switch_mode(mode: str) -> None:
    """Switch interview engine while keeping the resume, role and consent."""
    s = st.session_state
    reset_interview_state()  # also cleans up any unused Beyond agent
    s.interview_mode = mode
    s.consent_given = True
    s.stage = STAGE_INTERVIEW
    s.interview_status = STATUS_NOT_STARTED
    st.rerun()


def _render_avatar_loading() -> None:
    s = st.session_state
    config = get_interview_config()
    st.markdown(
        inline_html(
            f"""
            <div class="room-loading">
              <div class="loader-card">
                <div class="loader-orb"><span></span></div>
                <div>
                  <div class="loader-title">Connecting you with Aria…</div>
                  <div class="loader-sub">Creating a private, disposable live avatar room for your {esc(s.selected_role or "target")} interview ({config['num_questions']} questions · up to {config['duration_minutes']} min).</div>
                </div>
              </div>
              <div class="room-loading-note">Please allow microphone (and camera) access when your browser asks. The room opens automatically as soon as Aria is ready.</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def _render_avatar_error() -> None:
    s = st.session_state
    with st.container(key="room_error_shell"):
        st.markdown(
            inline_html(
                f"""
                <div class="room-error-wrap">
                  <div class="card room-error-card">
                    <div class="section-label">Step 3 · Live AI Avatar Interview</div>
                    <div class="card-title">The live avatar interview could not start</div>
                    <p class="body-text">{esc(s.avatar_error or s.interview_error or "Unknown error")}</p>
                    <p class="muted small" style="margin-top:8px">Your resume, role and interview plan are safe. You can retry the avatar or continue with the built-in Guided Voice Interview right away.</p>
                  </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            if st.button(
                "Retry avatar setup",
                type="primary",
                icon=":material/refresh:",
                width="stretch",
                key="retry_avatar",
            ):
                interview_id = s.interview_id
                reset_interview_state()  # also deletes any half-created Beyond agent
                s.interview_mode = MODE_AVATAR
                s.interview_id = interview_id or new_interview_id()
                s.consent_given = True
                st.rerun()
        with c2:
            if st.button(
                "Switch to Guided Voice Interview",
                icon=":material/mic:",
                width="stretch",
                key="switch_to_guided",
            ):
                _switch_mode(MODE_GUIDED)


def _render_avatar_interview() -> None:
    s = st.session_state
    settings = get_settings()
    config = get_interview_config()
    limit = int(config["num_questions"])

    if s.interview_status == STATUS_COMPLETED:
        s.stage = STAGE_INTERVIEW_DONE
        st.rerun()

    # Error state (avatar setup failed) with recovery options
    if s.interview_status == STATUS_FAILED or s.avatar_error:
        _render_avatar_error()
        return

    # First entry: build the interview plan and create the disposable Beyond agent
    if not s.avatar_agent_id or s.interview_status != STATUS_IN_PROGRESS:
        _render_avatar_loading()
        with st.spinner("Preparing your live avatar..."):
            try:
                plan = s.interview_plan
                if not plan:
                    plan = groq_service.generate_interview_plan(
                        s.resume_data,
                        s.selected_role,
                        limit,
                        interview_type=config["interview_type"],
                        difficulty=config["difficulty"],
                        language=config["language"],
                    )
                    s.interview_plan = plan
                greeting = sanitize_text(str(plan.get("greeting") or "")).strip() or (
                    f"Hello and welcome! I'm Aria, your interviewer today for the {s.selected_role} role. Shall we begin?"
                )
                system_prompt = prompts.build_beyond_system_prompt(
                    role=s.selected_role,
                    resume_data=s.resume_data,
                    plan=plan,
                    greeting=greeting,
                    question_limit=limit,
                    interview_type=config["interview_type"],
                    difficulty=config["difficulty"],
                    language=config["language"],
                )
                agent = beyond_service.create_interview_agent(
                    system_prompt=system_prompt,
                    greeting=greeting,
                    max_session_minutes=int(config["duration_minutes"]),
                    language=language_code(config["language"]),
                )
            except (GroqServiceError, BeyondServiceError) as exc:
                s.avatar_error = str(exc)
                s.interview_status = STATUS_FAILED
                st.rerun()
                return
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
    demo = bool(s.interview_demo_mode)

    with st.container(key="room_shell"):
        if s.confirm_end:
            _render_room_topbar(
                mode_label="Live AI Avatar",
                status_text="Interview paused",
                status_class="connecting",
            )
            _render_end_confirm(answered=len(s.responses or []), limit=limit, mode=MODE_AVATAR)
            return

        _render_room_topbar(
            mode_label="Live AI Avatar · Beyond Presence",
            status_text="Live · avatar connected",
            status_class="",
        )
        _render_room_toolbar(end_key="end_avatar_interview", mode=MODE_AVATAR)

        if s.get("interview_error"):
            st.error(s.interview_error)

        if s.interview_demo_mode:
            st.markdown(
                '<div class="notice notice-amber" style="margin:0 0 4px;padding:8px 12px;font-size:0.8rem">'
                '<span class="mi" style="font-size:15px">bolt</span> <b>Offline demo mode:</b> the avatar follows a '
                "rule-based question plan and the final report uses heuristic scoring. Add <code>GROQ_API_KEY</code> "
                "for real AI questions.</div>",
                unsafe_allow_html=True,
            )

        left, right = st.columns([1.62, 1], gap="medium")

        with left:
            iframe_html = (
                '<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
                "html,body{margin:0;padding:0;height:100%;background:#0B1020;}"
                ".shell{height:100%;border-radius:22px;overflow:hidden;border:1px solid rgba(124,92,255,0.34);"
                "background:#0B1020;box-shadow:0 20px 54px rgba(2,6,23,0.45);}"
                "iframe{display:block;width:100%;height:100%;border:0;background:#0B1020;}"
                "</style></head><body><div class=\"shell\">"
                f'<iframe src="{esc(embed_url)}" title="Aria live AI avatar interview room" '
                'allow="camera; microphone; fullscreen; autoplay; display-capture" allowfullscreen></iframe>'
                "</div></body></html>"
            )
            _html_frame(iframe_html, height=560)

        with right:
            with st.container(border=True, key="card_avatar_info"):
                st.markdown('<div id="ai-room-cam-slot" class="room-cam-inline"></div>', unsafe_allow_html=True)
                _render_speaking_row(mode=MODE_AVATAR)
                if s.captions_on:
                    plan = s.interview_plan or {}
                    planned = (plan.get("questions") or [{}])[0].get("question") if plan.get("questions") else ""
                    opening = " ".join(part for part in [s.greeting or "", planned or ""] if part)
                    _render_captions(
                        aria_text=opening or "Aria is ready to begin your live interview.",
                        note="Live captions inside the avatar call are controlled by Beyond Presence.",
                    )
                st.markdown(
                    inline_html(
                        f"""
                        <div class="divider" style="margin-top:12px"></div>
                        <div class="card-title">Live Interview Room</div>
                        <div class="mini-title" style="font-size:1.05rem">{esc(s.selected_role or "Interview")}</div>
                        <div class="mini-desc">Face-to-face interview with Aria, your Beyond Presence AI avatar.</div>
                        <ul class="consent-list" style="margin-top:10px">
                          <li>Allow microphone (and camera) access when your browser asks.</li>
                          <li>Use headphones if you can — it prevents echo and helps Aria hear you clearly.</li>
                          <li>When you are finished, end the call inside the avatar room, then click <b>End Interview</b>.</li>
                          <li>Plan: about {limit} questions (~{config['duration_minutes']} minute limit).</li>
                        </ul>
                        """
                    ),
                    unsafe_allow_html=True,
                )
                st.link_button(
                    "Open avatar in a new tab",
                    embed_url,
                    icon=":material/open_in_new:",
                    width="stretch",
                )
                st.caption("Recommended if your browser blocks the microphone inside the embedded call. Interview ID: " + str(s.interview_id or "—"))

        # Compact transcript if available + switch mode control
        if s.responses:
            with st.expander(f"Interview transcript · {len(s.responses)} answers", expanded=False):
                rows = ""
                for i, r in enumerate(s.responses, start=1):
                    rows += (
                        '<div class="transcript-item">'
                        f'<div class="t-q"><b>Q{i}.</b> {esc(r.get("question") or "")}</div>'
                        f'<div class="t-a"><b>You:</b> {esc(r.get("answer") or "")}</div>'
                        "</div>"
                    )
                st.markdown(rows, unsafe_allow_html=True)

        controls_col, _spacer = st.columns([1, 3])
        with controls_col:
            if st.button(
                "Switch to Guided Voice Interview",
                icon=":material/mic:",
                width="stretch",
                key="avatar_switch_guided",
            ):
                _switch_mode(MODE_GUIDED)

        _render_room_helper()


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
        st.rerun()
        return

    if not s.consent_given:
        _render_consent_gate(s.selected_role, s.interview_mode)
        return

    # Room-mode marker: hides the sidebar/header and switches the page to full-viewport room mode.
    st.markdown(f'<div class="room-mode-marker" data-mode="{esc(s.interview_mode)}"></div>', unsafe_allow_html=True)

    if s.interview_mode == MODE_AVATAR:
        _render_avatar_interview()
    else:
        _render_guided_interview()

"""AI Interviewer - Face-to-Face AI Interview Platform.

Streamlit entry point. Routes the candidate through the four PRD stages:
1. Resume Upload  ->  components/resume_upload.py
2. Role Selection ->  components/role_selection.py
3. AI Interview   ->  components/interview_room.py
4. Interview Result -> components/result_dashboard.py
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

# Load API keys before any service reads the environment.
# Priority: environment variables (GitHub Codespaces secrets) -> .env -> Streamlit secrets
try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
except ImportError:  # pragma: no cover - dependency guard
    pass

for _key in ("BEYOND_API_KEY", "GROQ_API_KEY"):
    if not os.getenv(_key):
        try:
            os.environ[_key] = str(st.secrets[_key])
        except (KeyError, FileNotFoundError):
            pass  # key not set: the sidebar shows demo mode / not configured

from components.interview_room import render_interview_room
from components.result_dashboard import render_result_dashboard
from components.resume_upload import render_resume_upload
from components.role_selection import render_role_selection
from utils.helpers import (
    MODE_AVATAR,
    STAGE_COMPLETED,
    STAGE_GENERATE_RESULT,
    STAGE_INTERVIEW,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    clear_all_session,
    esc,
    get_settings,
    init_session_state,
    load_asset_text,
)

st.set_page_config(
    page_title="AI Interviewer · Face-to-Face Mock Interviews",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@600;700;800&family=Inter:wght@400;500;600;700&display=swap');

:root {
  --bg: #070B18;
  --panel: rgba(255,255,255,0.05);
  --panel-strong: rgba(255,255,255,0.075);
  --border: rgba(255,255,255,0.10);
  --border-strong: rgba(255,255,255,0.16);
  --text: #EEF1FA;
  --text-2: #C3CBE0;
  --muted: #8E99B3;
  --violet: #8B5CF6;
  --indigo: #6366F1;
  --cyan: #22D3EE;
  --green: #34D399;
  --amber: #FBBF24;
  --rose: #FB7185;
}

html { scroll-behavior: smooth; }
html, body, [class*="css"] {
  font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
}
::selection { background: rgba(139,92,246,0.45); color: #fff; }
* { scrollbar-width: thin; scrollbar-color: rgba(139,92,246,0.45) transparent; }
::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-thumb { background: rgba(139,92,246,0.38); border-radius: 999px; }
::-webkit-scrollbar-track { background: transparent; }

.stApp {
  background:
    radial-gradient(1100px 620px at 8% -10%, rgba(124,92,255,0.26), transparent 60%),
    radial-gradient(900px 560px at 100% 0%, rgba(34,211,238,0.13), transparent 55%),
    radial-gradient(900px 620px at 50% 122%, rgba(139,92,246,0.12), transparent 60%),
    #070B18;
  color: var(--text);
}
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
[data-testid="stMainBlockContainer"], .block-container {
  padding: 1.4rem 2.25rem 3.6rem !important;
  max-width: 1240px !important;
}
h1, h2, h3, h4, .hero h1, .page-title, .room-title, .result-title {
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
}

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0E1530 0%, #0A0F20 100%);
  border-right: 1px solid var(--border);
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.9rem; }

.side-brand { display:flex; align-items:center; gap:12px; margin-bottom: 4px; }
.side-logo svg { width: 46px; height: 46px; display:block; filter: drop-shadow(0 8px 18px rgba(124,92,255,.45)); }
.side-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.12rem; letter-spacing:-0.2px; color:#fff; }
.side-motto { font-size:0.73rem; color: var(--muted); margin-top:2px; line-height:1.4; }

.side-label { font-size:0.68rem; letter-spacing:0.14em; text-transform:uppercase; color:#7E8AA6; font-weight:700; margin: 20px 0 8px; }

.side-steps { position:relative; }
.side-step { display:flex; align-items:center; gap:10px; padding:8px 10px; border-radius:12px; font-size:0.86rem; color:#8C97B2; margin-bottom:4px; border:1px solid transparent; transition: background .15s ease, border-color .15s ease; }
.side-step-dot { width:23px; height:23px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:0.68rem; font-weight:700; background:rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.10); color:#8C97B2; flex-shrink:0; }
.side-step.active { background: rgba(124,92,255,0.15); border-color: rgba(124,92,255,0.38); color:#fff; font-weight:600; }
.side-step.active .side-step-dot { background: linear-gradient(135deg,#8B5CF6,#6366F1); border-color: transparent; color:#fff; box-shadow: 0 0 0 4px rgba(124,92,255,0.18); }
.side-step.done { color:#C7D0E6; }
.side-step.done .side-step-dot { background: rgba(52,211,153,0.16); border-color: rgba(52,211,153,0.45); color:#34D399; }

.side-meta { background: var(--panel); border:1px solid var(--border); border-radius:14px; padding: 10px 13px; margin-bottom: 4px; }
.side-meta-row { display:flex; justify-content:space-between; gap:10px; font-size:0.82rem; padding:3px 0; }
.side-meta-row .k { color: var(--muted); flex-shrink:0; }
.side-meta-row .v { color:#E6E8F0; font-weight:600; text-align:right; max-width: 64%; overflow-wrap:anywhere; }

.svc-row { display:flex; align-items:center; justify-content:space-between; font-size:0.82rem; padding: 5px 0; color:#C3CCE0; }
.svc-badge { font-size:0.66rem; font-weight:700; padding:3px 9px; border-radius:999px; letter-spacing:0.03em; text-transform:uppercase; }
.svc-badge.ok { background: rgba(52,211,153,0.14); color:#34D399; border:1px solid rgba(52,211,153,0.35); }
.svc-badge.warn { background: rgba(251,191,36,0.13); color:#FBBF24; border:1px solid rgba(251,191,36,0.35); }
.svc-badge.off { background: rgba(255,255,255,0.05); color:#8C97B2; border:1px solid rgba(255,255,255,0.12); }

/* ---------- Generic text ---------- */
.grad-text { background: linear-gradient(100deg,#A78BFA 0%,#818CF8 42%,#22D3EE 100%); -webkit-background-clip: text; background-clip: text; color: transparent; }
.accent { color:#A5B4FC; }
.muted { color: var(--muted); }
.small { font-size: 0.82rem; }
.body-text { color: var(--text-2); font-size:0.95rem; line-height:1.7; margin: 6px 0 0; }
.section-label { font-size:0.7rem; letter-spacing:0.15em; text-transform:uppercase; color:#A5B4FC; font-weight:700; margin-bottom:6px; }
.h3 { font-size:1.3rem; margin: 2px 0 10px; color:#fff; letter-spacing:-0.01em; }

/* ---------- Hero ---------- */
.hero { position:relative; overflow:hidden; padding: 34px 36px 30px; border-radius: 28px; margin: 4px 0 20px;
  background: linear-gradient(135deg, rgba(124,92,255,0.22) 0%, rgba(13,20,44,0.92) 48%, rgba(34,211,238,0.10) 100%);
  border: 1px solid rgba(139,92,246,0.30);
  box-shadow: 0 30px 80px rgba(2,6,23,0.50), inset 0 1px 0 rgba(255,255,255,0.08); }
.hero::before { content:''; position:absolute; width: 420px; height: 420px; right:-130px; top:-190px; border-radius:50%;
  background: radial-gradient(circle, rgba(139,92,246,0.55), transparent 66%); pointer-events:none; }
.hero::after { content:''; position:absolute; width: 320px; height: 320px; left:-140px; bottom:-190px; border-radius:50%;
  background: radial-gradient(circle, rgba(34,211,238,0.30), transparent 66%); pointer-events:none; }
.hero > * { position: relative; }
.hero-eyebrow { display:inline-flex; align-items:center; gap:8px; font-size:0.72rem; font-weight:700; letter-spacing:0.12em; text-transform:uppercase; color:#C7CCFF; background: rgba(124,92,255,0.14); border:1px solid rgba(124,92,255,0.34); padding:7px 14px; border-radius:999px; margin-bottom:18px; }
.eyebrow-dot { width:7px; height:7px; border-radius:50%; background:#22D3EE; box-shadow:0 0 0 4px rgba(34,211,238,0.16); }
.hero h1 { font-size: clamp(2.05rem, 4.4vw, 3.25rem); line-height:1.07; font-weight:800; letter-spacing:-0.03em; color:#fff; margin: 0 0 16px; max-width: 820px; }
.hero-sub { color:#B9C3DA; font-size:1.02rem; line-height:1.72; max-width: 760px; margin: 0 0 20px; }
.hero-pills { display:flex; flex-wrap:wrap; gap:9px; }
.pill { font-size:0.83rem; color:#DCE2F4; background: rgba(255,255,255,0.055); border:1px solid rgba(255,255,255,0.11); padding: 8px 14px; border-radius: 999px; backdrop-filter: blur(6px); }

.flow-steps { display:grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-top: 24px; }
.flow-step { display:flex; align-items:center; gap:11px; padding: 11px 13px; border-radius: 15px; background: rgba(8,12,26,0.45); border:1px solid rgba(255,255,255,0.08); }
.flow-num { width:30px; height:30px; border-radius:10px; display:inline-flex; align-items:center; justify-content:center; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:0.82rem; color:#fff; background: linear-gradient(135deg, rgba(139,92,246,0.95), rgba(99,102,241,0.9)); box-shadow: 0 6px 16px rgba(99,102,241,0.35); flex-shrink:0; }
.flow-step:nth-child(2) .flow-num { background: linear-gradient(135deg, #6366F1, #3B82F6); }
.flow-step:nth-child(3) .flow-num { background: linear-gradient(135deg, #3B82F6, #22D3EE); }
.flow-step:nth-child(4) .flow-num { background: linear-gradient(135deg, #22D3EE, #34D399); }
.flow-name { font-size:0.82rem; font-weight:700; color:#F1F4FC; line-height:1.25; }
.flow-sub { font-size:0.7rem; color:#8E99B3; margin-top:2px; line-height:1.35; }

/* ---------- Cards ---------- */
.card { background: linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.028)); border:1px solid var(--border); border-radius: 20px; padding: 18px 20px; margin-bottom: 14px; box-shadow: 0 18px 46px rgba(2,6,23,0.32), inset 0 1px 0 rgba(255,255,255,0.05); }
.card-tall { height: 100%; }
.card-title { font-family:'Plus Jakarta Sans',sans-serif; font-size:0.76rem; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; color:#A5B4FC; margin-bottom:12px; }

.notice { background: rgba(99,102,241,0.10); border:1px solid rgba(99,102,241,0.30); border-radius: 14px; padding: 12px 16px; font-size:0.88rem; line-height:1.65; color:#D2D9F8; margin: 10px 0 14px; }
.notice-amber { background: rgba(251,191,36,0.08); border-color: rgba(251,191,36,0.30); color:#F4E3B2; }
.notice-green { background: rgba(52,211,153,0.08); border-color: rgba(52,211,153,0.28); color:#C9F5E3; }
.notice code { background: rgba(255,255,255,0.08); padding: 1px 6px; border-radius: 6px; font-size:0.82rem; color:#FDE68A; }

/* Streamlit bordered containers -> glass cards (older wrapper + 1.68 keyed container) */
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stVerticalBlock"][class*="st-key-card_"] {
  background: linear-gradient(180deg, rgba(255,255,255,0.062), rgba(255,255,255,0.028)) !important;
  border: 1px solid rgba(255,255,255,0.10) !important;
  border-radius: 22px !important;
  padding: 1.15rem 1.25rem 1.25rem !important;
  box-shadow: 0 22px 60px rgba(2,6,23,0.38), inset 0 1px 0 rgba(255,255,255,0.06) !important;
}

/* ---------- Badges / chips / pills ---------- */
.badge { display:inline-flex; align-items:center; gap:6px; font-size:0.7rem; font-weight:700; padding: 5px 11px; border-radius:999px; letter-spacing:0.03em; white-space:nowrap; }
.badge-purple { background: rgba(124,92,255,0.16); color:#C4B5FD; border:1px solid rgba(124,92,255,0.38); }
.badge-green { background: rgba(52,211,153,0.13); color:#6EE7B7; border:1px solid rgba(52,211,153,0.38); }
.badge-amber { background: rgba(251,191,36,0.12); color:#FCD34D; border:1px solid rgba(251,191,36,0.35); }
.badge-cyan { background: rgba(34,211,238,0.12); color:#67E8F9; border:1px solid rgba(34,211,238,0.35); }
.badge-muted { background: rgba(255,255,255,0.05); color:#A8B2C9; border:1px solid rgba(255,255,255,0.10); }

.chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { display:inline-flex; align-items:center; font-size:0.8rem; font-weight:500; padding: 5px 11px; border-radius: 9px; background: rgba(124,92,255,0.13); border:1px solid rgba(124,92,255,0.28); color:#D9D2FF; }
.chip-cyan { background: rgba(34,211,238,0.10); border-color: rgba(34,211,238,0.28); color:#B6F1FB; }
.chip-sm { font-size:0.72rem; padding: 3px 8px; border-radius: 7px; }

/* ---------- Resume summary ---------- */
.summary-head { display:flex; align-items:center; gap:16px; flex-wrap:wrap; }
.summary-avatar { width:58px; height:58px; border-radius:17px; background: linear-gradient(135deg,#8B5CF6,#4F46E5); display:flex; align-items:center; justify-content:center; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.15rem; color:#fff; flex-shrink:0; box-shadow: 0 10px 24px rgba(124,92,255,0.4); }
.summary-id { flex:1; min-width: 200px; }
.summary-name { margin: 0; font-size:1.5rem; font-weight:800; color:#fff; letter-spacing:-0.02em; }
.status-pill { font-size:0.76rem; font-weight:700; color:#6EE7B7; background: rgba(52,211,153,0.12); border:1px solid rgba(52,211,153,0.35); padding: 7px 14px; border-radius:999px; white-space:nowrap; }
.summary-stats { display:flex; gap:8px; flex-wrap:wrap; width:100%; margin-top: 14px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,0.07); }
.summary-stat { flex:1 1 110px; background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.07); border-radius: 12px; padding: 9px 12px; }
.summary-stat b { display:block; font-family:'Plus Jakarta Sans',sans-serif; font-size:1.15rem; color:#fff; line-height:1.2; }
.summary-stat span { font-size:0.68rem; color:#8E99B3; text-transform:uppercase; letter-spacing:0.08em; font-weight:600; }

.bullet-row { display:flex; align-items:flex-start; gap:9px; font-size:0.88rem; color:var(--text-2); line-height:1.55; margin-bottom:7px; }
.bullet-dot { width:6px; height:6px; border-radius:50%; background:#8B5CF6; margin-top:7px; flex-shrink:0; }

.mini-item { padding: 11px 0; border-top: 1px solid rgba(255,255,255,0.06); }
.mini-item:first-of-type { border-top: none; padding-top: 2px; }
.mini-title { font-weight:700; color:#EEF1FA; font-size:0.93rem; line-height:1.4; }
.mini-meta { font-size:0.76rem; color:#A5B4FC; margin-top: 2px; font-weight:600; }
.mini-desc { font-size:0.85rem; color:#AEB8CE; line-height:1.6; margin-top: 4px; }

/* ---------- Page head / role ---------- */
.page-head { margin: 6px 0 20px; }
.page-title { font-size: clamp(1.75rem, 3.2vw, 2.45rem); font-weight:800; letter-spacing:-0.025em; color:#fff; margin: 0 0 10px; line-height:1.15; }
.page-sub { color:#AEB8CE; font-size:0.98rem; line-height:1.68; max-width: 820px; margin: 0; }

.role-preview { display:flex; align-items:center; gap:13px; background: linear-gradient(120deg, rgba(124,92,255,0.16), rgba(34,211,238,0.08)); border:1px solid rgba(124,92,255,0.32); border-radius: 16px; padding: 13px 16px; margin-top: 14px; }
.role-preview-icon { width:40px; height:40px; border-radius:12px; background: rgba(124,92,255,0.22); display:flex; align-items:center; justify-content:center; font-size:1.15rem; flex-shrink:0; }
.role-preview-name { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.12rem; color:#fff; margin-top:2px; }

.stat-row { display:flex; gap:8px; flex-wrap:wrap; }
.stat-box { flex:1 1 86px; min-width: 86px; background: rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.07); border-radius: 12px; padding: 10px 10px 8px; text-align:center; overflow-wrap:anywhere; }
.stat-value { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.3rem; color:#fff; line-height:1.2; }
.stat-label { font-size:0.68rem; color:#8E99B3; text-transform:uppercase; letter-spacing:0.06em; margin-top:4px; font-weight:600; }

.consent-list { list-style:none; padding:0; margin: 8px 0 0; }
.consent-list li { position:relative; padding-left: 20px; font-size:0.86rem; color:#B7C0D6; line-height:1.62; margin-bottom:7px; }
.consent-list li::before { content:''; position:absolute; left:2px; top:8px; width:7px; height:7px; border-radius:50%; background: linear-gradient(135deg,#8B5CF6,#22D3EE); }

/* ---------- Interview room ---------- */
.room-top { display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; margin-bottom: 4px; }
.room-title { font-size: clamp(1.5rem, 2.6vw, 2rem); font-weight:800; letter-spacing:-0.02em; margin: 2px 0 0; color:#fff; }
.room-badges { display:flex; gap:7px; flex-wrap:wrap; }

.q-progress-card { background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08); border-radius: 16px; padding: 12px 16px; margin: 4px 0 16px; }
.q-progress-top { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-bottom: 10px; }
.q-progress { height: 8px; border-radius: 999px; background: rgba(255,255,255,0.07); overflow: hidden; }
.q-progress-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg,#8B5CF6 0%,#6366F1 50%,#22D3EE 100%); box-shadow: 0 0 16px rgba(124,92,255,0.55); transition: width .4s ease; }
.q-dots { display:flex; flex-wrap:wrap; gap:6px; margin-top: 11px; }
.q-dot { width: 9px; height: 9px; border-radius: 50%; background: rgba(255,255,255,0.12); }
.q-dot.done { background: #34D399; box-shadow: 0 0 8px rgba(52,211,153,0.5); }
.q-dot.current { background: #A78BFA; box-shadow: 0 0 0 3px rgba(124,92,255,0.25); animation: dotPulse 1.6s ease-in-out infinite; }
@keyframes dotPulse { 0%,100% { box-shadow: 0 0 0 3px rgba(124,92,255,0.22); } 50% { box-shadow: 0 0 0 5px rgba(124,92,255,0.08); } }

.avatar-stage { position:relative; border-radius: 24px; padding: 24px 18px 22px; text-align:center; overflow:hidden;
  background: linear-gradient(180deg, rgba(124,92,255,0.18), rgba(11,16,32,0.55)); border:1px solid rgba(124,92,255,0.30);
  box-shadow: 0 18px 50px rgba(2,6,23,0.45), inset 0 1px 0 rgba(255,255,255,0.07); }
.avatar-halo { position:absolute; inset:-40% -20% auto -20%; height: 420px; background: radial-gradient(closest-side, rgba(124,92,255,0.38), transparent 70%); pointer-events:none; }
.avatar-frame { position:relative; width: min(230px, 76%); margin: 0 auto; border-radius: 50%; padding: 0; }
.avatar-frame svg { width:100%; height:auto; display:block; border-radius:50%; box-shadow: 0 0 0 6px rgba(124,92,255,0.16), 0 0 0 1px rgba(255,255,255,0.10), 0 24px 60px rgba(2,6,23,0.55); }
.avatar-frame.speaking { animation: avatarPulse 2.4s ease-in-out infinite; }
@keyframes avatarPulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.018); } }
.avatar-name { position:relative; margin-top: 18px; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.12rem; color:#fff; display:flex; align-items:center; justify-content:center; gap:8px; }
.live-dot { width:9px; height:9px; border-radius:50%; background:#34D399; box-shadow: 0 0 0 4px rgba(52,211,153,0.18); display:inline-block; animation: livePulse 1.8s ease-in-out infinite; }
@keyframes livePulse { 0%,100% { box-shadow: 0 0 0 3px rgba(52,211,153,0.20); } 50% { box-shadow: 0 0 0 7px rgba(52,211,153,0.06); } }
.avatar-sub { position:relative; color:#AEB8CE; font-size:0.86rem; margin-top: 5px; }
.avatar-tags { position:relative; display:flex; justify-content:center; flex-wrap:wrap; gap:7px; margin-top: 16px; }
.tag { font-size:0.72rem; color:#C9D2EA; background: rgba(255,255,255,0.05); border:1px solid rgba(255,255,255,0.09); padding: 5px 10px; border-radius: 999px; }

.q-head { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom: 10px; flex-wrap:wrap; }
.lead-in { font-size:0.88rem; color:#C4CCFF; font-style: italic; line-height:1.58; margin-bottom: 10px; padding: 8px 12px; background: rgba(124,92,255,0.08); border-left: 2px solid rgba(124,92,255,0.65); border-radius: 0 10px 10px 0; }
.q-text { font-family:'Plus Jakarta Sans',sans-serif; font-size: clamp(1.14rem, 2vw, 1.42rem); font-weight:700; line-height:1.45; color:#fff; letter-spacing:-0.01em; margin: 2px 0 8px; }
.divider { height:1px; background: rgba(255,255,255,0.08); margin: 12px 0 14px; }
.input-label { font-size:0.8rem; font-weight:700; color:#C7D0E6; margin-bottom: 6px; letter-spacing:0.01em; }
.audio-row { background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.07); border-radius: 14px; padding: 8px 10px 2px; margin-bottom: 4px; }
.audio-hint { font-size:0.74rem; color:#8E99B3; margin: 2px 0 6px; }

.transcript-item { padding: 11px 0; border-top:1px solid rgba(255,255,255,0.06); }
.transcript-item:first-child { border-top:none; padding-top: 0; }
.t-q { font-size:0.88rem; color:#DCE2F2; line-height:1.55; }
.t-a { font-size:0.85rem; color:#9FE8D0; line-height:1.58; margin-top: 5px; }

/* ---------- Results dashboard ---------- */
.result-hero { display:flex; align-items:center; justify-content:space-between; gap: 24px; padding: 26px 28px; margin-bottom: 16px;
  background: linear-gradient(130deg, rgba(124,92,255,0.22), rgba(15,23,48,0.85) 56%, rgba(34,211,238,0.10));
  border-color: rgba(124,92,255,0.32); flex-wrap: wrap; }
.result-copy { flex: 1 1 420px; min-width: 0; }
.result-title { font-size: clamp(1.55rem, 3vw, 2.15rem); font-weight:800; letter-spacing:-0.025em; color:#fff; margin: 0; line-height:1.16; }
.result-badges { display:flex; flex-wrap:wrap; gap:7px; margin-top: 14px; }
.result-score { text-align:center; flex-shrink:0; margin: 0 auto; }
.ring { position: relative; width: 172px; height: 172px; margin: 0 auto; }
.ring svg { display:block; filter: drop-shadow(0 10px 26px rgba(124,92,255,0.35)); }
.ring-center { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; }
.ring-value { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:3rem; line-height:1; color:#fff; letter-spacing:-0.03em; }
.ring-max { font-size:0.68rem; color:#9AA3B8; margin-top: 6px; text-transform:uppercase; letter-spacing:0.1em; font-weight:600; }
.score-caption { margin-top: 8px; font-size:0.72rem; color:#AEB8CE; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; }
.ring-arc { animation: ringDraw 1.2s cubic-bezier(.22,.8,.25,1) forwards; }
@keyframes ringDraw { from { stroke-dashoffset: var(--ring-full); } to { stroke-dashoffset: var(--ring-target); } }

.cat-row { margin-bottom: 15px; }
.cat-row:last-child { margin-bottom: 4px; }
.cat-top { display:flex; justify-content:space-between; align-items:baseline; font-size:0.87rem; color:#D6DDEE; font-weight:600; margin-bottom:7px; }
.cat-score { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.02rem; color:#fff; }
.cat-max { font-size:0.72rem; color:#8E99B3; font-weight:500; margin-left:2px; }
.bar { height: 9px; border-radius: 999px; background: rgba(255,255,255,0.07); overflow:hidden; }
.bar-fill { height:100%; border-radius:999px; transform-origin: left center; background: linear-gradient(90deg,#8B5CF6 0%,#6366F1 55%,#22D3EE 100%); box-shadow: 0 0 14px rgba(124,92,255,0.45); animation: barGrow 1s cubic-bezier(.22,.8,.25,1) both; animation-delay: .15s; }
.bar-fill.high { background: linear-gradient(90deg,#10B981,#34D399 50%,#22D3EE 100%); box-shadow: 0 0 14px rgba(52,211,153,0.4); }
.bar-fill.low { background: linear-gradient(90deg,#F59E0B,#FB7185 100%); box-shadow: 0 0 14px rgba(251,113,133,0.35); }
@keyframes barGrow { from { transform: scaleX(0); } to { transform: scaleX(1); } }

.result-list { list-style:none; padding:0; margin:0; }
.result-list li { display:flex; align-items:flex-start; gap:10px; font-size:0.88rem; line-height:1.6; color:var(--text-2); padding: 8px 0; border-top:1px solid rgba(255,255,255,0.055); }
.result-list li:first-child { border-top:none; padding-top: 0; }
.li-icon { flex-shrink:0; font-size:0.9rem; margin-top: 1px; }

.section-head { margin: 24px 0 12px; }
.section-title { font-size:1.5rem; font-weight:800; letter-spacing:-0.02em; margin: 0 0 6px; color:#fff; }

.fb-block { padding: 2px 2px 4px; }
.fb-row { margin-bottom: 14px; }
.fb-label { font-size:0.68rem; letter-spacing:0.11em; text-transform:uppercase; color:#A5B4FC; font-weight:700; margin-bottom: 6px; display:flex; align-items:center; gap:6px; }
.fb-q { font-family:'Plus Jakarta Sans',sans-serif; font-weight:700; font-size:1.02rem; color:#fff; line-height:1.5; }
.fb-a { font-size:0.92rem; color:var(--text-2); line-height:1.7; background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.07); border-radius: 12px; padding: 11px 14px; white-space:pre-wrap; }
.fb-grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
.fb-panel { background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.07); border-radius: 12px; padding: 12px 14px; }
.fb-panel p { margin: 0; font-size:0.88rem; color:var(--text-2); line-height:1.65; }

.disclaimer { margin: 18px 0 6px; background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.08); border-left: 3px solid #8B5CF6; border-radius: 12px; padding: 13px 16px; font-size:0.82rem; color:#AEB8CE; line-height:1.68; }

/* Loading card shown while Aria prepares questions or evaluates answers */
.loader-card { display:flex; align-items:center; gap:18px; padding: 22px 24px; margin: 10px 0 16px; border-radius: 20px;
  background: linear-gradient(120deg, rgba(124,92,255,0.16), rgba(15,23,48,0.85)); border:1px solid rgba(124,92,255,0.30); }
.loader-orb { width: 46px; height: 46px; border-radius: 50%; flex-shrink:0; background: conic-gradient(from 0deg, #8B5CF6, #22D3EE, #8B5CF6); padding: 4px; animation: spin 1.2s linear infinite; }
.loader-orb span { display:block; width:100%; height:100%; border-radius:50%; background:#0B1124; }
@keyframes spin { to { transform: rotate(360deg); } }
.loader-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.08rem; color:#fff; }
.loader-sub { font-size:0.85rem; color:#AEB8CE; margin-top: 3px; line-height:1.55; }

/* ---------- Streamlit widget polish ---------- */
.stButton > button, .stDownloadButton > button, .stLinkButton > a {
  border-radius: 13px !important;
  font-weight: 650 !important;
  letter-spacing: 0.01em;
  min-height: 2.65rem;
  transition: transform 0.14s ease, box-shadow 0.14s ease, border-color 0.14s ease, background 0.14s ease;
}
.stButton > button:focus-visible, .stDownloadButton > button:focus-visible, .stLinkButton > a:focus-visible {
  outline: 2px solid #22D3EE !important; outline-offset: 2px;
}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: linear-gradient(120deg, #7C5CFF 0%, #5B5BF0 55%, #3FA9F5 100%) !important;
  border: none !important;
  color: #fff !important;
  box-shadow: 0 12px 28px rgba(99,102,241,0.40);
}
.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  transform: translateY(-1.5px);
  box-shadow: 0 16px 36px rgba(99,102,241,0.55);
}
.stButton > button[kind="primary"]:active, .stDownloadButton > button[kind="primary"]:active { transform: translateY(0); }
.stButton > button:not([kind="primary"]), .stDownloadButton > button:not([kind="primary"]), .stLinkButton > a {
  background: rgba(255,255,255,0.045) !important;
  border: 1px solid rgba(255,255,255,0.12) !important;
  color: #DCE2F2 !important;
}
.stButton > button:not([kind="primary"]):hover, .stDownloadButton > button:not([kind="primary"]):hover, .stLinkButton > a:hover {
  border-color: rgba(124,92,255,0.55) !important;
  background: rgba(124,92,255,0.10) !important;
  transform: translateY(-1px);
}
.stButton > button:disabled { opacity: 0.42 !important; box-shadow: none !important; }

div[data-testid="stFileUploaderDropzone"] {
  background: rgba(124,92,255,0.055);
  border: 1.5px dashed rgba(124,92,255,0.45);
  border-radius: 16px;
  padding: 20px 16px;
  transition: border-color .15s ease, background .15s ease;
}
div[data-testid="stFileUploaderDropzone"]:hover { border-color: rgba(124,92,255,0.85); background: rgba(124,92,255,0.09); }
div[data-testid="stFileUploader"] section[data-testid="stFileUploaderDropzone"] + div,
div[data-testid="stFileUploaderFile"] { border-radius: 12px; }

div[data-testid="stExpander"] {
  background: rgba(255,255,255,0.035);
  border: 1px solid rgba(255,255,255,0.085);
  border-radius: 14px !important;
  margin-bottom: 9px;
  overflow: hidden;
}
div[data-testid="stExpander"] summary { font-weight: 600; color:#E2E8F6; padding: 4px 2px; }
div[data-testid="stExpander"] summary:hover { color:#fff; }

div[data-testid="stAudioInput"] button { border-radius: 50% !important; }
div[data-testid="stAudioInput"] { background: rgba(255,255,255,0.03); border-radius: 14px; padding: 6px 8px; border: 1px solid rgba(255,255,255,0.07); }
audio { width: 100%; height: 40px; border-radius: 10px; }

/* Radio options as selectable cards (full-width inside their card) */
div[data-testid="stElementContainer"]:has([data-testid="stRadio"]) { width: 100% !important; }
div.st-key-mode_r { width: 100% !important; }
div[data-testid="stRadio"], div[data-testid="stRadio"] > div { width: 100% !important; }
div[data-testid="stRadioGroup"] { gap: 9px !important; width: 100% !important; }
div[data-testid="stRadioGroup"] > div {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid rgba(255,255,255,0.10);
  background: rgba(255,255,255,0.035);
  border-radius: 14px;
  padding: 10px 12px;
  transition: border-color .15s ease, background .15s ease, box-shadow .15s ease;
  cursor: pointer;
}
div[data-testid="stRadioGroup"] > div:hover { border-color: rgba(124,92,255,0.55); background: rgba(124,92,255,0.08); }
div[data-testid="stRadioGroup"] > div[data-selected="true"] {
  border-color: rgba(124,92,255,0.80);
  background: linear-gradient(120deg, rgba(124,92,255,0.22), rgba(34,211,238,0.07));
  box-shadow: 0 10px 26px rgba(124,92,255,0.20);
}
div[data-testid="stRadioGroup"] > div[data-selected="true"] label p { color: #fff !important; font-weight: 600; }

/* Consent checkbox as a callout box */
div[data-testid="stCheckbox"] {
  background: rgba(124,92,255,0.07);
  border: 1px solid rgba(124,92,255,0.26);
  border-radius: 14px;
  padding: 11px 14px;
  margin: 4px 0 10px;
}
div[data-testid="stCheckbox"] label p { font-size: 0.87rem !important; line-height: 1.55; }

.stProgress > div > div > div > div { background: linear-gradient(90deg,#8B5CF6,#22D3EE) !important; }
.stProgress > div > div > div { background: rgba(255,255,255,0.07) !important; }

div[data-baseweb="select"] > div, .stTextInput input, .stTextArea textarea {
  background: rgba(255,255,255,0.045) !important;
  border-color: rgba(255,255,255,0.12) !important;
  border-radius: 12px !important;
  color: #EEF1FA !important;
}
div[data-baseweb="select"] > div:focus-within, .stTextInput input:focus, .stTextArea textarea:focus {
  border-color: rgba(124,92,255,0.7) !important;
  box-shadow: 0 0 0 3px rgba(124,92,255,0.15) !important;
}
.stTextArea textarea::placeholder, .stTextInput input::placeholder { color: #7E8AA6 !important; }

label, .stSelectbox label, .stTextInput label, .stTextArea label, .stFileUploader label, .stRadio label, .stCheckbox label { color: #C7D0E6 !important; font-size: 0.88rem !important; }
.stCaption, div[data-testid="stCaptionContainer"] { color: #8E99B3 !important; }

div[data-testid="stAlert"] { border-radius: 14px; }
div[data-testid="stSidebar"] .stButton > button { min-height: 2.4rem; }

/* Collapse side-by-side layouts when the viewport (minus the sidebar) gets tight */
@media (max-width: 1180px) {
  [data-testid="stMainBlockContainer"], .block-container { padding: 1.25rem 1.4rem 2.8rem !important; }
  div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .8rem !important; }
  div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] { flex: 1 1 100% !important; width: 100% !important; min-width: 100% !important; }
  .flow-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .card-tall { height: auto; }
}

@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"], .block-container { padding: 1rem .85rem 2.4rem !important; }
  .hero { padding: 22px 18px 20px; border-radius: 22px; }
  .hero h1 { font-size: 1.9rem; }
  .flow-steps { grid-template-columns: 1fr; }
  .result-hero { padding: 20px 16px; }
  .avatar-stage { margin-bottom: 8px; }
  .result-hero .ring { width: 148px; height: 148px; }
  .result-hero .ring svg { width: 148px; height: 148px; }
}
</style>
"""


def inject_global_css() -> None:
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def render_sidebar() -> None:
    """Persistent sidebar: branding, stage tracker, session info, service status and clear-session control."""
    s = st.session_state
    settings = get_settings()
    logo = load_asset_text("logo.svg")

    with st.sidebar:
        st.markdown(
            f"""
            <div class="side-brand">
              <div class="side-logo">{logo}</div>
              <div>
                <div class="side-title">AI Interviewer</div>
                <div class="side-motto">Real interview practice.<br>Smarter preparation.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # ---- Stage tracker ---------------------------------------------------
        step_index = {
            STAGE_UPLOAD_RESUME: 0,
            STAGE_SELECT_ROLE: 1,
            STAGE_INTERVIEW: 2,
            STAGE_GENERATE_RESULT: 3,
            STAGE_COMPLETED: 3,
        }
        labels = ["Resume Upload", "Role Selection", "AI Interview", "Interview Result"]
        current = step_index.get(s.stage, 0)
        is_completed = s.stage == STAGE_COMPLETED
        rows = ""
        for i, label in enumerate(labels):
            if i < current or (is_completed and i == current):
                state, marker = "done", "✓"
            elif i == current:
                state, marker = "active", str(i + 1)
            else:
                state, marker = "", str(i + 1)
            rows += f'<div class="side-step {state}"><span class="side-step-dot">{marker}</span><span>{esc(label)}</span></div>'
        st.markdown(f'<div class="side-label">Your Progress</div><div class="side-steps">{rows}</div>', unsafe_allow_html=True)

        # ---- Session summary ------------------------------------------------
        meta_rows = []
        candidate = (s.resume_data or {}).get("name") if s.resume_data else None
        if candidate:
            meta_rows.append(("Candidate", candidate))
        if s.selected_role:
            meta_rows.append(("Target role", s.selected_role))
        if s.interview_id:
            mode = "Live AI Avatar" if s.interview_mode == MODE_AVATAR else "Guided Voice"
            meta_rows.append(("Mode", mode))
            answered = min(len(s.responses or []), settings.question_limit)
            meta_rows.append(("Progress", f"{answered} / {settings.question_limit} questions"))
        if meta_rows:
            meta_html = "".join(
                f'<div class="side-meta-row"><span class="k">{esc(k)}</span><span class="v">{esc(v)}</span></div>'
                for k, v in meta_rows
            )
            st.markdown(f'<div class="side-label">Session</div><div class="side-meta">{meta_html}</div>', unsafe_allow_html=True)

        # ---- Service status (never shows keys) --------------------------------
        if settings.ai_available:
            ai_html = '<span class="svc-badge ok">Connected</span>'
        else:
            ai_html = '<span class="svc-badge warn">Demo mode</span>'
        beyond_html = '<span class="svc-badge ok">Configured</span>' if settings.beyond_available else '<span class="svc-badge off">Not configured</span>'
        st.markdown(
            f"""
            <div class="side-label">AI Services</div>
            <div class="side-meta">
              <div class="svc-row"><span>🧠 Groq AI Brain</span>{ai_html}</div>
              <div class="svc-row"><span>🎥 Beyond Avatar</span>{beyond_html}</div>
            </div>
            <div class="small muted" style="margin-top:8px;line-height:1.55">API keys are read server-side from environment variables or secrets and never exposed to the browser.</div>
            """,
            unsafe_allow_html=True,
        )

        # ---- Clear current session ------------------------------------------
        st.write("")
        if st.button("🧹 Start New Interview", use_container_width=True, key="sidebar_clear_session"):
            clear_all_session()
            st.rerun()
        st.caption("Your resume, recordings and answers stay in this session only and are cleared when you start over or close the tab.")


def main() -> None:
    inject_global_css()
    init_session_state()
    render_sidebar()

    stage = st.session_state.get("stage", STAGE_UPLOAD_RESUME)

    if stage == STAGE_UPLOAD_RESUME:
        render_resume_upload()
    elif stage == STAGE_SELECT_ROLE:
        render_role_selection()
    elif stage == STAGE_INTERVIEW:
        render_interview_room()
    elif stage in (STAGE_GENERATE_RESULT, STAGE_COMPLETED):
        render_result_dashboard()
    else:
        st.session_state.stage = STAGE_UPLOAD_RESUME
        st.rerun()


if __name__ == "__main__":
    main()

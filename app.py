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
from components.result_dashboard import render_interview_completion, render_result_dashboard
from components.resume_upload import render_landing, render_resume_upload
from components.role_selection import render_role_selection
from utils.helpers import (
    MODE_AVATAR,
    STAGE_COMPLETED,
    STAGE_GENERATE_RESULT,
    STAGE_INTERVIEW,
    STAGE_INTERVIEW_DONE,
    STAGE_LANDING,
    STAGE_SELECT_ROLE,
    STAGE_UPLOAD_RESUME,
    clear_all_session,
    esc,
    get_interview_config,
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
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@600;700;800&family=Inter:wght@400;500;600;700&family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=swap');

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

/* ==========================================================================
   UI upgrade: design system additions
   ========================================================================== */
.mi {
  font-family: 'Material Symbols Rounded';
  font-weight: normal;
  font-style: normal;
  font-size: 1.15rem;
  line-height: 1;
  letter-spacing: normal;
  text-transform: none;
  display: inline-block;
  white-space: nowrap;
  word-wrap: normal;
  direction: ltr;
  -webkit-font-feature-settings: 'liga';
  -webkit-font-smoothing: antialiased;
  vertical-align: -0.18em;
}
.icon-box { width: 42px; height: 42px; border-radius: 13px; display:inline-flex; align-items:center; justify-content:center; background: rgba(124,92,255,0.16); border:1px solid rgba(124,92,255,0.30); color:#C4B5FD; flex-shrink:0; }
.icon-box .mi { font-size: 22px; }
.icon-box.cyan { background: rgba(34,211,238,0.11); border-color: rgba(34,211,238,0.28); color:#67E8F9; }
.icon-box.green { background: rgba(52,211,153,0.11); border-color: rgba(52,211,153,0.28); color:#6EE7B7; }
.icon-box.amber { background: rgba(251,191,36,0.10); border-color: rgba(251,191,36,0.28); color:#FCD34D; }

/* ---------- Landing / nav ---------- */
body:has(.landing-mode-marker) section[data-testid="stSidebar"],
body:has(.room-mode-marker) section[data-testid="stSidebar"] { display: none !important; }
body:has(.landing-mode-marker) header[data-testid="stHeader"],
body:has(.room-mode-marker) header[data-testid="stHeader"] { display: none !important; }
body:has(.landing-mode-marker) [data-testid="stMainBlockContainer"] { max-width: 1240px !important; padding-top: 1.1rem !important; }
body:has(.landing-mode-marker) footer { display: none !important; }

.land-nav { display:flex; align-items:center; justify-content:space-between; gap:18px; padding: 10px 4px 22px; }
.land-brand { display:flex; align-items:center; gap:11px; text-decoration:none; }
.land-brand .side-logo svg { width: 38px; height: 38px; display:block; filter: drop-shadow(0 8px 18px rgba(124,92,255,.45)); }
.land-brand-text { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.05rem; letter-spacing:-0.02em; color:#fff; }
.land-brand-text span { color:#A5B4FC; }
.land-links { display:flex; align-items:center; gap:26px; }
.land-links a { color:#AEB8CE; text-decoration:none; font-size:0.86rem; font-weight:600; transition: color .15s ease; }
.land-links a:hover { color:#fff; }
.land-links a.land-nav-cta { color:#fff; background: rgba(124,92,255,0.20); border:1px solid rgba(124,92,255,0.45); padding: 8px 15px; border-radius: 999px; }
.land-hero-eyebrow { display:inline-flex; align-items:center; gap:8px; font-size:0.72rem; font-weight:700; letter-spacing:0.12em; text-transform:uppercase; color:#C7CCFF; background: rgba(124,92,255,0.14); border:1px solid rgba(124,92,255,0.34); padding:7px 14px; border-radius:999px; margin-bottom:16px; }
.land-hero-copy h1 { font-family:'Plus Jakarta Sans',sans-serif; font-size: clamp(2.25rem, 4.6vw, 3.55rem); line-height:1.05; font-weight:800; letter-spacing:-0.035em; color:#fff; margin: 0 0 16px; }
.land-hero-copy p { color:#B9C3DA; font-size:1.03rem; line-height:1.72; max-width: 600px; margin: 0 0 18px; }
.land-hero-points { display:flex; flex-wrap:wrap; gap:8px; margin-bottom: 18px; }
.land-hero-points span { display:inline-flex; align-items:center; gap:6px; font-size:0.8rem; color:#DCE2F4; background: rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.10); padding: 6px 11px; border-radius: 999px; }
.land-hero-points .mi { font-size: 16px; color:#6EE7B7; }
div.st-key-landing_start button, .st-key-landing_footer_start button {
  min-height: 3.25rem !important; font-size: 1rem !important; font-weight: 750 !important; padding: 0 1.6rem !important;
  border-radius: 15px !important;
}
.land-hero-visual { position:relative; }
.land-mock { position:relative; border-radius: 26px; padding: 20px; background: linear-gradient(150deg, rgba(124,92,255,0.22), rgba(12,18,38,0.92) 52%, rgba(34,211,238,0.10)); border:1px solid rgba(139,92,246,0.32); box-shadow: 0 30px 80px rgba(2,6,23,0.55), inset 0 1px 0 rgba(255,255,255,0.08); overflow:hidden; }
.land-mock::before { content:''; position:absolute; width: 280px; height:280px; right:-100px; top:-120px; border-radius:50%; background: radial-gradient(circle, rgba(139,92,246,0.48), transparent 68%); pointer-events:none; }
.land-mock-top { position:relative; display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom: 18px; }
.land-mock-label { display:inline-flex; align-items:center; gap:7px; font-size:0.7rem; font-weight:700; text-transform:uppercase; letter-spacing:0.1em; color:#C7CCFF; }
.land-mock-cam { position:relative; display:flex; flex-direction:column; align-items:center; gap:10px; padding: 16px 12px 14px; border-radius: 20px; background: rgba(6,10,24,0.46); border:1px solid rgba(255,255,255,0.08); }
.land-mock-cam .avatar-frame { width: 150px; margin: 0 auto; }
.land-mock-cam .avatar-frame svg { border-radius: 50%; box-shadow: 0 0 0 5px rgba(124,92,255,0.16), 0 20px 44px rgba(2,6,23,0.55); }
.land-mock-name { display:flex; align-items:center; gap:7px; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; color:#fff; font-size:0.95rem; }
.land-wave { display:flex; align-items:center; gap:3px; height: 16px; margin-top: 2px; }
.land-wave i { display:block; width:3px; border-radius:999px; background: linear-gradient(180deg,#22D3EE,#8B5CF6); animation: wave 1.2s ease-in-out infinite; }
.land-wave i:nth-child(1){height:6px; animation-delay:0s}.land-wave i:nth-child(2){height:13px; animation-delay:.12s}.land-wave i:nth-child(3){height:9px; animation-delay:.24s}.land-wave i:nth-child(4){height:16px; animation-delay:.36s}.land-wave i:nth-child(5){height:8px; animation-delay:.48s}.land-wave i:nth-child(6){height:12px; animation-delay:.6s}
@keyframes wave { 0%,100%{transform:scaleY(.45); opacity:.6} 50%{transform:scaleY(1); opacity:1} }
.land-mock-q { position:relative; margin-top: 14px; padding: 13px 15px; border-radius: 15px; background: rgba(255,255,255,0.055); border:1px solid rgba(255,255,255,0.10); }
.land-mock-q .tagline { font-size:0.66rem; text-transform:uppercase; letter-spacing:0.1em; font-weight:700; color:#A5B4FC; margin-bottom:5px; }
.land-mock-q p { margin:0; font-size:0.88rem; line-height:1.55; color:#E8ECF8; }
.land-mock-stats { position:relative; display:grid; grid-template-columns: repeat(3, 1fr); gap:8px; margin-top: 12px; }
.land-mock-stat { border-radius: 12px; padding: 9px 8px; text-align:center; background: rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.07); }
.land-mock-stat b { display:block; font-family:'Plus Jakarta Sans',sans-serif; font-size:1rem; color:#fff; }
.land-mock-stat span { font-size:0.62rem; color:#8E99B3; text-transform:uppercase; letter-spacing:0.07em; font-weight:600; }

.land-section { margin-top: 46px; }
.land-section-head { text-align:center; max-width: 680px; margin: 0 auto 22px; }
.land-section-head h2 { font-family:'Plus Jakarta Sans',sans-serif; font-size: clamp(1.55rem, 2.9vw, 2.15rem); font-weight:800; letter-spacing:-0.025em; color:#fff; margin: 6px 0 8px; }
.land-section-head p { color:#AEB8CE; font-size:0.96rem; line-height:1.65; margin:0; }
.land-feature-grid { display:grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.land-feature { padding: 18px 16px; border-radius: 19px; background: linear-gradient(180deg, rgba(255,255,255,0.055), rgba(255,255,255,0.025)); border:1px solid rgba(255,255,255,0.09); box-shadow: 0 16px 40px rgba(2,6,23,0.28); transition: transform .18s ease, border-color .18s ease; }
.land-feature:hover { transform: translateY(-2px); border-color: rgba(124,92,255,0.42); }
.land-feature h3 { font-family:'Plus Jakarta Sans',sans-serif; font-size:0.95rem; font-weight:700; color:#fff; margin: 12px 0 6px; }
.land-feature p { color:#AEB8CE; font-size:0.82rem; line-height:1.6; margin:0; }
.land-steps { display:grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.land-step { padding: 17px 16px; border-radius: 18px; background: rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.08); }
.land-step-num { width: 30px; height: 30px; border-radius: 10px; display:inline-flex; align-items:center; justify-content:center; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:0.8rem; color:#fff; background: linear-gradient(135deg,#8B5CF6,#6366F1); margin-bottom: 10px; }
.land-step h3 { font-family:'Plus Jakarta Sans',sans-serif; font-size:0.93rem; color:#fff; margin:0 0 4px; }
.land-step p { color:#97A2BC; font-size:0.8rem; line-height:1.55; margin:0; }
.land-cta { margin-top: 36px; padding: 28px 30px; border-radius: 24px; background: linear-gradient(125deg, rgba(124,92,255,0.22), rgba(15,23,48,0.9) 58%, rgba(34,211,238,0.10)); border:1px solid rgba(139,92,246,0.32); display:flex; align-items:center; justify-content:space-between; gap: 22px; flex-wrap:wrap; }
.land-cta h2 { font-family:'Plus Jakarta Sans',sans-serif; font-size: clamp(1.3rem, 2.4vw, 1.7rem); font-weight:800; letter-spacing:-0.02em; color:#fff; margin:0 0 4px; }
.land-cta p { margin:0; color:#AEB8CE; font-size:0.9rem; }

/* ---------- Resume upload enhanced ---------- */
.file-card { display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; padding: 14px 16px; border-radius: 16px; background: rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.10); margin: 12px 0 10px; }
.file-card-left { display:flex; align-items:center; gap:12px; min-width:0; flex:1; }
.file-card-name { font-weight:700; color:#fff; font-size:0.93rem; overflow-wrap:anywhere; }
.file-card-meta { color:#97A2BC; font-size:0.77rem; margin-top:2px; }
.file-status { display:inline-flex; align-items:center; gap:5px; font-size:0.69rem; font-weight:700; text-transform:uppercase; letter-spacing:0.06em; padding: 5px 10px; border-radius:999px; white-space:nowrap; }
.file-status.ready { background: rgba(52,211,153,0.13); color:#6EE7B7; border:1px solid rgba(52,211,153,0.36); }
.file-status.processing { background: rgba(34,211,238,0.11); color:#67E8F9; border:1px solid rgba(34,211,238,0.32); }
.file-status.error { background: rgba(251,113,133,0.12); color:#FDA4AF; border:1px solid rgba(251,113,133,0.34); }
.preview-frame { border-radius: 16px; overflow:hidden; border:1px solid rgba(255,255,255,0.10); background: rgba(255,255,255,0.04); padding: 8px; }
.preview-frame img { border-radius: 10px; display:block; width:100%; height:auto; }

/* ---------- Role selection & configuration ---------- */
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] {
  background: rgba(255,255,255,0.032) !important;
  border: 1px solid rgba(255,255,255,0.085) !important;
  border-radius: 16px !important;
  padding: 8px 9px 9px !important;
  gap: 3px !important;
  min-height: 106px;
  transition: border-color .15s ease, background .15s ease, transform .15s ease, box-shadow .15s ease;
}
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"]:hover {
  border-color: rgba(124,92,255,0.48) !important;
  background: rgba(124,92,255,0.07) !important;
  transform: translateY(-1px);
}
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"]:has(button[kind="primary"]) {
  border-color: rgba(124,92,255,0.85) !important;
  background: linear-gradient(135deg, rgba(124,92,255,0.22), rgba(34,211,238,0.06)) !important;
  box-shadow: 0 12px 28px rgba(124,92,255,0.18);
}
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] button {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  transform: none !important;
  min-height: 2.2rem !important;
  padding: 0.2rem 0.25rem !important;
  justify-content: flex-start !important;
  font-size: 0.86rem !important;
  font-weight: 700 !important;
  color: #E8ECF8 !important;
  text-align: left;
}
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] button:hover { color:#fff !important; background: rgba(255,255,255,0.04) !important; }
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] button[kind="primary"] { color:#fff !important; }
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] button p { font-size: 0.86rem !important; font-weight: 700 !important; }
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] .role-blurb { padding: 0 5px; font-size: 0.73rem; line-height: 1.42; color:#93A0BC; }
div[data-testid="stVerticalBlock"][class*="st-key-role_card_wrap_"] .role-card-check { float:right; color:#6EE7B7; font-size:15px; margin-top: 2px; }

.role-results-count { font-size:0.73rem; color:#8E99B3; margin: 2px 0 8px; }
.config-block { margin-bottom: 13px; }
.config-label { display:flex; align-items:center; gap:7px; font-size:0.76rem; font-weight:700; color:#C7D0E6; margin-bottom: 6px; }
.config-label .mi { font-size: 17px; color:#A5B4FC; }
div[data-testid="stButtonGroup"] { width: 100%; gap: 6px !important; }
div[data-testid="stButtonGroup"] button { min-height: 2.15rem !important; padding: 0.22rem 0.72rem !important; font-size: 0.79rem !important; border-radius: 10px !important; }
div.st-key-card_config div[data-testid="stVerticalBlock"] { gap: 0.45rem !important; }
.config-summary-list { display:grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-top: 4px; }
.config-summary-item { display:flex; align-items:center; gap:8px; padding: 8px 10px; border-radius: 11px; background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.07); font-size:0.78rem; color:#C7D0E6; }
.config-summary-item .mi { font-size: 16px; color:#A5B4FC; }
.config-summary-item b { color:#fff; font-weight:600; }

/* ---------- Interview completion ---------- */
.completion-wrap { max-width: 920px; margin: 10px auto 0; }
.completion-hero { position:relative; overflow:hidden; text-align:center; padding: 34px 28px 30px; border-radius: 26px; background: linear-gradient(140deg, rgba(124,92,255,0.20), rgba(13,20,44,0.92) 52%, rgba(52,211,153,0.10)); border:1px solid rgba(139,92,246,0.30); box-shadow: 0 26px 70px rgba(2,6,23,0.45), inset 0 1px 0 rgba(255,255,255,0.07); }
.completion-hero::before { content:''; position:absolute; width: 340px; height:340px; left:50%; top:-230px; transform:translateX(-50%); border-radius:50%; background: radial-gradient(circle, rgba(139,92,246,0.45), transparent 68%); pointer-events:none; }
.completion-hero > * { position:relative; }
.completion-icon { width: 64px; height: 64px; border-radius: 50%; display:inline-flex; align-items:center; justify-content:center; background: rgba(52,211,153,0.15); border:1px solid rgba(52,211,153,0.40); color:#6EE7B7; margin-bottom: 14px; box-shadow: 0 0 0 8px rgba(52,211,153,0.06); }
.completion-icon .mi { font-size: 32px; }
.completion-hero h1 { font-family:'Plus Jakarta Sans',sans-serif; font-size: clamp(1.8rem, 3.4vw, 2.5rem); font-weight:800; letter-spacing:-0.03em; color:#fff; margin: 0 0 10px; }
.completion-hero p { color:#B9C3DA; font-size:0.98rem; line-height:1.7; max-width: 620px; margin: 0 auto 18px; }
.completion-stats { display:grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-top: 18px; text-align:left; }
.completion-stat { padding: 12px 13px; border-radius: 14px; background: rgba(8,12,26,0.42); border:1px solid rgba(255,255,255,0.09); }
.completion-stat .k { display:flex; align-items:center; gap:6px; font-size:0.66rem; text-transform:uppercase; letter-spacing:0.09em; color:#8E99B3; font-weight:700; }
.completion-stat .k .mi { font-size: 15px; color:#A5B4FC; }
.completion-stat .v { margin-top: 5px; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size: 1.12rem; color:#fff; overflow-wrap:anywhere; }
.completion-next { display:flex; align-items:flex-start; gap:11px; padding: 16px 18px; border-radius: 18px; background: rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.085); margin: 14px 0; }
.completion-next ul { margin: 6px 0 0; padding-left: 18px; color:#AEB8CE; font-size:0.86rem; line-height:1.7; }

/* ---------- Result dashboard additions ---------- */
.summary-card { display:flex; align-items:flex-start; gap: 15px; padding: 19px 21px; border-radius: 20px; margin-bottom: 14px; background: linear-gradient(120deg, rgba(124,92,255,0.16), rgba(15,23,48,0.82) 60%, rgba(34,211,238,0.08)); border:1px solid rgba(124,92,255,0.30); box-shadow: 0 18px 46px rgba(2,6,23,0.30), inset 0 1px 0 rgba(255,255,255,0.05); }
.summary-card .icon-box { margin-top: 1px; }
.summary-card-title { display:flex; align-items:center; gap:8px; font-family:'Plus Jakarta Sans',sans-serif; font-size:0.95rem; font-weight:800; color:#fff; margin-bottom: 5px; }
.summary-card p { margin:0; color:#C6CEE2; font-size:0.9rem; line-height:1.72; }
.score-grid { display:grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 16px; }
.score-card { padding: 14px 13px 13px; border-radius: 17px; background: linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.028)); border:1px solid rgba(255,255,255,0.09); box-shadow: 0 14px 34px rgba(2,6,23,0.26), inset 0 1px 0 rgba(255,255,255,0.05); }
.score-card-top { display:flex; align-items:center; justify-content:space-between; gap:6px; }
.score-card-top .icon-box { width: 34px; height: 34px; border-radius: 10px; }
.score-card-top .icon-box .mi { font-size: 18px; }
.score-card-value { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.45rem; color:#fff; letter-spacing:-0.03em; line-height:1; }
.score-card-value span { font-size:0.68rem; color:#8E99B3; font-weight:600; letter-spacing:0; }
.score-card-label { font-size:0.78rem; font-weight:700; color:#D6DDEE; margin: 10px 0 8px; line-height:1.3; }
.score-card .bar { height: 7px; }

/* ---------- Full-screen interview room ---------- */
body:has(.room-mode-marker) footer { display: none !important; }
body:has(.room-mode-marker) [data-testid="stMainBlockContainer"],
body:has(.room-mode-marker) .block-container {
  padding: 0 !important;
  max-width: none !important;
  width: 100% !important;
}
body:has(.room-mode-marker) [data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] {
  gap: 0 !important;
}
div[data-testid="stVerticalBlock"][class*="st-key-room_shell"] {
  min-height: 100vh;
  box-sizing: border-box;
  padding: 14px 22px 18px !important;
  border: none !important;
  border-radius: 0 !important;
  background:
    radial-gradient(900px 480px at 8% -10%, rgba(124,92,255,0.20), transparent 60%),
    radial-gradient(760px 420px at 100% 0%, rgba(34,211,238,0.10), transparent 55%),
    #070B18 !important;
  box-shadow: none !important;
  gap: 10px !important;
}
.room-topbar { display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; padding: 2px 2px 4px; }
.room-brand { display:flex; align-items:center; gap:10px; min-width:0; }
.room-brand .side-logo svg { width: 34px; height: 34px; display:block; filter: drop-shadow(0 6px 14px rgba(124,92,255,.4)); }
.room-brand-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:0.98rem; color:#fff; letter-spacing:-0.01em; line-height:1.2; }
.room-brand-role { font-size:0.73rem; color:#9AA6C0; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width: 360px; }
.room-top-mid { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.room-live-chip { display:inline-flex; align-items:center; gap:7px; padding: 6px 11px; border-radius:999px; font-size:0.72rem; font-weight:700; background: rgba(52,211,153,0.10); border:1px solid rgba(52,211,153,0.30); color:#A7F3D0; }
.room-live-chip.connecting { background: rgba(251,191,36,0.10); border-color: rgba(251,191,36,0.30); color:#FDE68A; }
.room-live-chip.offline { background: rgba(255,255,255,0.05); border-color: rgba(255,255,255,0.12); color:#B8C1D9; }
.room-live-chip .live-dot { width:7px; height:7px; }
.room-timers { display:flex; align-items:center; gap:8px; }
.room-time-box { display:flex; align-items:center; gap:8px; padding: 6px 11px; border-radius: 12px; background: rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.09); }
.room-time-box .mi { font-size: 17px; color:#A5B4FC; }
.room-time-box .k { font-size:0.64rem; color:#8E99B3; text-transform:uppercase; letter-spacing:0.07em; font-weight:700; display:block; line-height:1.1; }
.room-time-box .v { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:0.95rem; color:#fff; font-variant-numeric: tabular-nums; display:block; line-height:1.25; }
.room-time-box.low { border-color: rgba(251,113,133,0.42); background: rgba(251,113,133,0.09); }
.room-time-box.low .v { color:#FDA4AF; }
.room-toolbar { padding: 0 2px; }
div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] { gap: 8px !important; align-items: center; }
div.st-key-room_toolbar button { min-height: 2.45rem !important; padding: 0 0.7rem !important; font-size: 0.8rem !important; border-radius: 12px !important; white-space: nowrap; }
.room-fs-slot { display:flex; align-items:center; height: 100%; }
.room-fs-btn { display:inline-flex; align-items:center; justify-content:center; gap:7px; width:100%; min-height: 2.45rem; padding: 0 0.7rem; border-radius: 12px; border:1px solid rgba(255,255,255,0.12); background: rgba(255,255,255,0.045); color:#DCE2F2; font-family:'Inter','Segoe UI',sans-serif; font-size:0.8rem; font-weight:650; cursor:pointer; transition: border-color .15s ease, background .15s ease, transform .15s ease; white-space:nowrap; }
.room-fs-btn:hover { border-color: rgba(124,92,255,0.55); background: rgba(124,92,255,0.10); transform: translateY(-1px); }
.room-fs-btn .mi { font-size: 18px; }
div.st-key-room_end_wrap button { background: linear-gradient(120deg,#E11D48,#FB7185) !important; border:none !important; color:#fff !important; box-shadow: 0 10px 24px rgba(225,29,72,0.30) !important; }
div.st-key-room_end_wrap button:hover { box-shadow: 0 14px 30px rgba(225,29,72,0.42) !important; }

div[data-testid="stVerticalBlock"][class*="st-key-room_helper"] {
  position: absolute !important;
  left: -9999px !important;
  top: 0 !important;
  width: 1px !important;
  height: 1px !important;
  overflow: hidden !important;
  gap: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
}
div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 8px !important; align-items: center; }
div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] { flex: 0 1 auto !important; width: auto !important; min-width: 0 !important; }
div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(5) { flex: 1 1 0% !important; }
div.st-key-room_toolbar button { width: auto !important; }
div.st-key-room_toolbar .room-fs-slot { width: auto; }
div.st-key-room_toolbar .room-fs-slot .room-fs-btn { width: auto; }
div.st-key-room_end_wrap { width: auto; }

/* Guided stage: keyed container acts as the stage card */
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] {
  position: relative;
  overflow: hidden;
  border-radius: 24px;
  padding: 24px 18px 18px !important;
  min-height: 430px;
  height: clamp(430px, calc(100vh - 300px), 560px);
  display: flex !important;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0 !important;
  background: linear-gradient(165deg, rgba(124,92,255,0.22), rgba(11,16,32,0.72) 52%, rgba(34,211,238,0.08)) !important;
  border: 1px solid rgba(124,92,255,0.30) !important;
  box-shadow: 0 20px 54px rgba(2,6,23,0.45), inset 0 1px 0 rgba(255,255,255,0.07);
}
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] > div:not(.cam-tile) { width: 100%; }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-stage {
  position: static;
  display: flex;
  flex-direction: column;
  align-items: center;
  border: none;
  padding: 0;
  margin: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  overflow: visible;
  text-align: center;
}
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-halo { position:absolute; inset:-35% -20% auto -20%; height: 440px; background: radial-gradient(closest-side, rgba(124,92,255,0.42), transparent 70%); pointer-events:none; }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-frame { position:relative; width: min(190px, 29vh); margin: 0 auto; }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-frame svg { width:100%; height:auto; display:block; border-radius:50%; box-shadow: 0 0 0 6px rgba(124,92,255,0.16), 0 0 0 1px rgba(255,255,255,0.10), 0 24px 60px rgba(2,6,23,0.55); }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-name { position:relative; margin-top: 13px; font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.08rem; color:#fff; display:flex; align-items:center; justify-content:center; gap:8px; }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-sub { position:relative; color:#AEB8CE; font-size:0.82rem; margin-top: 4px; text-align:center; }
div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] .avatar-tags { position:relative; display:flex; justify-content:center; flex-wrap:wrap; gap:7px; margin-top: 12px; }
.st-key-room_stage .room-speaking-row { display:flex; align-items:center; justify-content:center; gap:8px; flex-wrap:wrap; margin-top: 12px; position:relative; z-index:2; }
.live-dot { width:9px; height:9px; border-radius:50%; background:#34D399; box-shadow:0 0 0 4px rgba(52,211,153,0.18); display:inline-block; animation: livePulse 1.8s ease-in-out infinite; }
.livePulse { animation: livePulse 1.8s ease-in-out infinite; }
@keyframes livePulse { 0%,100% { box-shadow: 0 0 0 3px rgba(52,211,153,0.20); } 50% { box-shadow: 0 0 0 7px rgba(52,211,153,0.06); } }
.speaking-pill { display:inline-flex; align-items:center; gap:6px; font-size:0.72rem; font-weight:700; color:#9AA6C0; background: rgba(8,12,26,0.50); border:1px solid rgba(255,255,255,0.10); padding: 6px 11px; border-radius: 999px; transition: all .18s ease; }
.speaking-pill .mi { font-size: 15px; }
.speaking-pill.active { color:#fff; border-color: rgba(34,211,238,0.50); background: rgba(34,211,238,0.14); box-shadow: 0 0 0 4px rgba(34,211,238,0.07); }
.speaking-pill.you.active { border-color: rgba(52,211,153,0.50); background: rgba(52,211,153,0.13); box-shadow: 0 0 0 4px rgba(52,211,153,0.06); }
.room-turn-label { position:relative; z-index:2; margin-top: 9px; font-size:0.78rem; color:#C7D0E6; text-align:center; }
.room-stage-label { position:absolute; left: 16px; top: 14px; z-index:3; display:inline-flex; align-items:center; gap:6px; font-size:0.68rem; font-weight:700; text-transform:uppercase; letter-spacing:0.09em; color:#DCE2F2; background: rgba(8,12,26,0.60); border:1px solid rgba(255,255,255,0.12); padding: 5px 9px; border-radius: 999px; backdrop-filter: blur(8px); }
.room-stage-label .live-dot { width:6px; height:6px; }

/* Candidate camera preview tile (injected by the room helper as a direct child of the stage,
   or into #ai-room-cam-slot.room-cam-inline inside the avatar room's info column) */
.cam-tile.room-cam-overlay { position:absolute; right: 14px; top: 14px; width: clamp(120px, 15vw, 176px); aspect-ratio: 16 / 10; z-index: 6; border-radius: 14px; overflow:hidden; background:#0D1428; border:1px solid rgba(255,255,255,0.16); box-shadow: 0 14px 34px rgba(2,6,23,0.50); display:flex; align-items:center; justify-content:center; color:#AEB8CE; font-size:0.72rem; text-align:center; }
#ai-room-cam-slot { position:relative; width: 100%; aspect-ratio: 16 / 9; max-height: 190px; margin-bottom: 10px; border-radius: 16px; }
#ai-room-cam-slot .cam-tile { position:absolute; inset:0; width:100%; height:100%; border-radius: 16px; overflow:hidden; background:#0D1428; border:1px solid rgba(255,255,255,0.16); box-shadow: 0 14px 34px rgba(2,6,23,0.50); display:flex; align-items:center; justify-content:center; color:#AEB8CE; font-size:0.72rem; text-align:center; }
.cam-tile.room-cam-overlay video,
#ai-room-cam-slot .cam-tile video { width:100%; height:100%; object-fit: cover; display:block; transform: scaleX(-1); background:#0D1428; }
.cam-tile.room-cam-overlay .cam-placeholder,
#ai-room-cam-slot .cam-tile .cam-placeholder { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:5px; padding: 8px; width:100%; height:100%; font-size:0.68rem; line-height:1.35; }
.cam-tile.room-cam-overlay .cam-placeholder .mi,
#ai-room-cam-slot .cam-tile .cam-placeholder .mi { font-size: 24px; color:#8E99B3; }
.cam-tile.room-cam-overlay .cam-tag,
#ai-room-cam-slot .cam-tile .cam-tag { position:absolute; left: 7px; top: 6px; z-index:2; font-size:0.6rem; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:#EEF1FA; background: rgba(8,12,26,0.62); border:1px solid rgba(255,255,255,0.12); padding: 2px 7px; border-radius:999px; backdrop-filter: blur(6px); }

.captions-box { position:relative; z-index:2; width:100%; box-sizing: border-box; margin-top: 11px; padding: 10px 12px; border-radius: 13px; background: rgba(8,12,26,0.62); border:1px solid rgba(255,255,255,0.10); text-align:left; max-height: 112px; overflow-y:auto; }
.captions-box .cap-label { font-size:0.62rem; font-weight:700; text-transform:uppercase; letter-spacing:0.09em; color:#A5B4FC; margin-bottom: 4px; }
.captions-box p { margin: 0 0 4px; font-size:0.79rem; line-height:1.5; color:#E2E8F6; }
.captions-box p:last-child { margin-bottom:0; }
.captions-box .cap-you { color:#9FE8D0; }
div[class*="st-key-room_question_wrap"] .q-progress-card { margin: 0 0 10px; padding: 9px 12px; }
div[class*="st-key-room_question_wrap"] .q-text { font-size: clamp(1.02rem, 1.6vw, 1.24rem); margin-bottom: 6px; }
div[class*="st-key-room_question_wrap"] .divider { margin: 8px 0 9px; }
div[class*="st-key-room_question_wrap"] .stTextArea textarea { min-height: 82px !important; }
div[class*="st-key-room_question_wrap"] .q-dots { margin-top: 8px; }
div[class*="st-key-room_question_wrap"] .audio-hint { margin: 4px 0 6px; }
.room-loading { min-height: calc(100vh - 40px); display:flex; flex-direction:column; align-items:center; justify-content:center; gap: 16px; text-align:center; padding: 24px; }
.room-loading .loader-card { max-width: 640px; margin: 0 auto; text-align:left; }
.room-loading-note { color:#8E99B3; font-size:0.82rem; line-height:1.6; max-width: 480px; }
.room-confirm { min-height: calc(100vh - 150px); display:flex; flex-direction:column; align-items:center; justify-content:center; padding: 20px; }
.room-confirm-card { width: min(560px, 100%); box-sizing:border-box; text-align:center; padding: 28px 26px 24px; border-radius: 24px; background: linear-gradient(150deg, rgba(251,113,133,0.12), rgba(13,20,44,0.96) 48%, rgba(124,92,255,0.10)); border:1px solid rgba(251,113,133,0.30); box-shadow: 0 30px 80px rgba(2,6,23,0.55); }
.room-confirm-card .confirm-icon { width: 58px; height: 58px; border-radius: 50%; display:inline-flex; align-items:center; justify-content:center; background: rgba(251,113,133,0.14); border:1px solid rgba(251,113,133,0.36); color:#FDA4AF; margin-bottom: 12px; }
.room-confirm-card .confirm-icon .mi { font-size: 29px; }
.room-confirm-card h2 { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.55rem; font-weight:800; letter-spacing:-0.02em; color:#fff; margin: 0 0 8px; }
.room-confirm-card p { color:#B9C3DA; font-size:0.9rem; line-height:1.68; margin: 0 auto; max-width: 420px; }
div.st-key-room_confirm_actions { width: min(560px, 100%); margin: 10px auto 0; }
.room-error-wrap { min-height: calc(100vh - 140px); display:flex; align-items:center; justify-content:center; padding: 20px; }
.room-error-card { width: min(680px, 100%); box-sizing:border-box; }
div[class*="st-key-room_error_shell"] { max-width: 760px; margin: 0 auto; }
div[class*="st-key-room_error_shell"] .room-error-wrap { min-height: auto; padding: 10px 0; }
div[class*="st-key-room_error_shell"] .room-error-card { width: 100%; }

/* ---------- Responsive ---------- */
@media (max-width: 1100px) {
  .score-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .land-feature-grid, .land-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .completion-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .land-links { gap: 12px; }
  .land-links a:not(.land-nav-cta) { display: none; }
  .land-hero-copy h1 { font-size: 2.15rem; }
  .land-feature-grid, .land-steps { grid-template-columns: 1fr; }
  .land-cta { padding: 22px 18px; }
  .config-summary-list { grid-template-columns: 1fr; }
  .score-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .room-topbar { align-items:flex-start; }
  .room-brand-role { max-width: 200px; }
  div[data-testid="stVerticalBlock"][class*="st-key-room_stage"] { height: auto; min-height: 380px; padding-bottom: 120px !important; }
  .cam-tile.room-cam-overlay { width: 118px; right: 10px; top: 10px; }
  div.st-key-room_shell { padding: 10px 12px 14px !important; }
  .completion-stats { grid-template-columns: 1fr; }
  .room-loading, .room-confirm { min-height: calc(100vh - 30px); }
  div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
  div.st-key-room_toolbar div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:nth-child(5) { display: none !important; }
}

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
            STAGE_INTERVIEW_DONE: 3,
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
        config = get_interview_config()
        limit = config["num_questions"]
        candidate = (s.resume_data or {}).get("name") if s.resume_data else None
        if candidate:
            meta_rows.append(("Candidate", candidate))
        if s.selected_role:
            meta_rows.append(("Target role", s.selected_role))
        if s.interview_id:
            mode = "Live AI Avatar" if s.interview_mode == MODE_AVATAR else "Guided Voice"
            meta_rows.append(("Mode", mode))
            meta_rows.append(("Format", f"{config['interview_type']} · {config['difficulty']}"))
            meta_rows.append(("Duration", f"Up to {config['duration_minutes']} min"))
            answered = min(len(s.responses or []), limit)
            meta_rows.append(("Progress", f"{answered} / {limit} questions"))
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
        if st.button(
            "Start New Interview",
            icon=":material/restart_alt:",
            width="stretch",
            key="sidebar_clear_session",
        ):
            clear_all_session()
            st.rerun()
        st.caption("Your resume, recordings and answers stay in this session only and are cleared when you start over or close the tab.")


def main() -> None:
    inject_global_css()
    init_session_state()

    stage = st.session_state.get("stage", STAGE_LANDING)
    room_active = stage == STAGE_INTERVIEW and bool(st.session_state.get("consent_given"))

    # Landing and the active interview room stay focused: no sidebar/navigation.
    if stage != STAGE_LANDING and not room_active:
        render_sidebar()

    if stage == STAGE_LANDING:
        render_landing()
    elif stage == STAGE_UPLOAD_RESUME:
        render_resume_upload()
    elif stage == STAGE_SELECT_ROLE:
        render_role_selection()
    elif stage == STAGE_INTERVIEW:
        render_interview_room()
    elif stage == STAGE_INTERVIEW_DONE:
        render_interview_completion()
    elif stage in (STAGE_GENERATE_RESULT, STAGE_COMPLETED):
        render_result_dashboard()
    else:
        st.session_state.stage = STAGE_LANDING
        st.rerun()


if __name__ == "__main__":
    main()

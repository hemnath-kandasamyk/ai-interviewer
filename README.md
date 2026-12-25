# AI Interviewer — Face-to-Face AI Interview Platform

> **Your personal AI interviewer. Real interview practice. Smarter preparation.**

AI Interviewer is a Streamlit application that simulates a real-world, face-to-face job interview with a virtual AI
interviewer. Upload a PDF resume, choose a target role, sit a voice interview with an AI avatar, and receive a
detailed, personalised performance report.

Built to the **AI Interviewer PRD v1.0**.

---

## Features

The app follows a guided seven-step flow: **Landing → Resume Upload → Role & Configuration → Full-Screen Interview → Completion → Result Dashboard**.

| Step | What happens |
|---|---|
| **Landing** | A polished overview of the platform (AI-powered interviews, resume-based questions, real-time AI avatar, instant evaluation) with a prominent **Start Interview** call to action. |
| **1. Resume Upload** | Drag-and-drop **PDF-only** upload validated in memory, with the file name, size, upload status, a first-page preview and one-click replace/remove. Text is extracted with **PyMuPDF** and analysed by **Groq** into a structured candidate profile (name, education, skills, languages, projects, experience, certifications). You cannot continue without a valid PDF. |
| **2. Role & Configuration** | Pick one of **12 suggested roles** (with search) or enter a custom role, then configure interview type (Technical / HR / Behavioral / Mixed), difficulty (Beginner / Intermediate / Advanced), number of questions (5 / 10 / 15), duration (10 / 20 / 30 / 45 min) and language (English / Tamil). Defaults: **Software Engineer · Mixed · Intermediate · 10 questions · 20 min · English**. **Reset to Defaults** restores every setting while keeping your resume. |
| **3. Full-Screen Interview** | A distraction-free interview room that fills the viewport and hides Streamlit chrome. Aria asks one question at a time, listens to spoken answers (Groq Whisper) or typed answers, reacts naturally, asks adaptive follow-ups, and voices questions (Groq Orpheus TTS / browser speech fallback). Includes a live camera preview, speaking indicator, captions, mic/camera toggles, fullscreen button, elapsed/remaining timers, progress bar and an end-interview confirmation. Optionally runs as a **live video avatar** via **Beyond Presence**. |
| **4. Completion** | A session summary (total duration, questions answered, format and mode) with a button to generate the report. A clear loading state is shown while Groq evaluates — duplicate generation is prevented. |
| **5. Interview Result** | Overall /100 ring, category scores (Technical Knowledge, Communication, Problem-Solving, Answer Relevance, Resume Knowledge), final AI summary, strengths, areas to improve, question-wise feedback, recommended learning topics and Markdown/JSON downloads. |

### Two interview modes

- **Guided Voice Interview (built-in)** — works with only a Groq API key. Aria is shown as an animated avatar card and
  speaks each question; you answer with the microphone or by typing. Every answer is evaluated by Groq in real time and
  may trigger a follow-up question.
- **Live AI Avatar (Beyond Presence)** — when `BEYOND_API_KEY` is configured, the app creates a disposable Beyond
  Presence Managed Agent whose system prompt contains the Groq-generated personalised interview plan, embeds the live
  video avatar in the interview room, and after the call pulls the conversation transcript from the Beyond API for
  Groq-powered evaluation.

### Graceful degradation

- **No `GROQ_API_KEY`?** The app runs in a clearly labelled **offline demo mode** (heuristic resume extraction,
  built-in role-aware question bank, browser speech synthesis and rule-based scoring) so the full workflow can still be
  explored.
- **API failure mid-interview?** Errors are shown inline and your answers are preserved so you can retry without
  losing progress.
- **Beyond avatar setup fails?** Retry, or switch to Guided Voice mode with one click.
- **No camera / microphone permission?** The interview room explains the permission problem in plain language, keeps
  the avatar and question visible, and lets you continue with **typed answers** (camera preview shows a placeholder).
- **Tamil TTS / speech not available on the device?** Aria falls back to an English browser voice with an on-screen
  note; questions are always shown as text and captions.
- **Browser fullscreen unsupported?** The room still fills the browser viewport; the fullscreen button is optional.

---

## Project Structure

```text
AI-Interviewer/
├── app.py                        # Streamlit entry point, routing, sidebar, theme + responsive CSS
├── components/
│   ├── resume_upload.py          # Landing page + Stage 1: PDF upload, preview + resume summary
│   ├── role_selection.py         # Stage 2: role cards/search/custom role + interview configuration
│   ├── interview_room.py         # Stage 3: full-screen guided voice room + Beyond live avatar room
│   └── result_dashboard.py       # Completion screen + report loader + Stage 4 result dashboard
├── services/
│   ├── groq_service.py           # Groq LLM: resume analysis, plan, answer analysis, demo fallbacks
│   ├── beyond_service.py         # Beyond Presence REST API: agents, embed URL, transcripts
│   ├── resume_parser.py          # PyMuPDF text extraction + heuristic parser + normalisation
│   ├── speech_service.py         # Groq Whisper speech-to-text + Orpheus text-to-speech
│   └── evaluation_service.py     # Final report generation, scoring, Markdown/JSON export
├── utils/
│   ├── prompts.py                # All system/user prompt builders
│   ├── validators.py             # Resume, role, audio validation + score clamping
│   └── helpers.py                # Settings from env, session state, JSON/transcript helpers
├── assets/
│   └── images/                   # logo.svg, avatar.svg
├── tests/
│   └── test_services.py          # Unit + AppTest smoke tests
├── .streamlit/config.toml        # Dark theme + upload limit
├── .env                          # Your local secrets (gitignored) — paste API keys here
├── .env.example                  # Template
├── .gitignore
├── requirements.txt
├── PRD.md
└── README.md
```

---

## Getting Started

### 1. Prerequisites

- Python **3.10+** with **Streamlit >= 1.68** (Python 3.12 or 3.13 recommended on Streamlit Community Cloud)
- A modern Chromium/Firefox/Safari browser with microphone (and optionally camera) access

> No API keys? The app still runs end-to-end in offline demo mode.

### 2. Create a virtual environment & install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

(macOS/Linux: `source .venv/bin/activate`)

### 3. Configure API keys in `.env`

A ready-to-edit `.env` file is included at the project root. Paste your keys:

```dotenv
GROQ_API_KEY=gsk_...
BEYOND_API_KEY=sk-...
```

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | Yes (for real AI) | Groq API key from <https://console.groq.com/keys>. Used for resume analysis, question generation, answer analysis, evaluation and speech. |
| `GROQ_MODEL` | No | Chat model. Default `openai/gpt-oss-120b` (`llama-3.3-70b-versatile` is Enterprise-only on Groq now). |
| `GROQ_STT_MODEL` | No | Speech-to-text model. Default `whisper-large-v3-turbo`. |
| `GROQ_TTS_MODEL` / `GROQ_TTS_VOICE` | No | Question voice. Defaults `canopylabs/orpheus-v1-english` / `hannah` (voices: `autumn`, `diana`, `hannah`, `austin`, `daniel`, `troy`). Requires accepting the model terms once in the Groq console; otherwise the app falls back to browser speech. |
| `STT_LANGUAGE` | No | Transcription language (ISO-639-1). Default `en`. |
| `BEYOND_API_KEY` | No | Beyond Presence API key from <https://bey.studio/settings/api-keys>. Enables the live video avatar mode. |
| `BEYOND_AVATAR_ID` | No | Pin a specific avatar. Leave empty to use the first available avatar on your account. |
| `BEYOND_BASE_URL` | No | Default `https://api.bey.dev`. |
| `INTERVIEW_QUESTION_COUNT` | No | Initial question-count default `10` (clamped 3–20). Values outside 5/10/15 are added to the dropdown options. |
| `INTERVIEW_MAX_DURATION_MINUTES` | No | Initial duration default `20` (clamped 5–90; also used as the Beyond session length cap). Values outside 10/20/30/45 are added to the options. |
| `RESUME_MAX_SIZE_MB` | No | Default `5` (absolute cap 25 MB). |

> The environment defaults seed the first-run interview configuration (and **Reset to Defaults**). Every candidate can still change role, type, difficulty, question count, duration and language on the configuration screen.
>
> Restart the Streamlit app after editing `.env`.

### 4. Run the app

```powershell
streamlit run app.py
```

Open <http://localhost:8501>.

### 5. Run the tests

```powershell
python -m unittest discover -s tests -v
```

---

## How the Interview Works

### Flow and controls

1. **Landing** — open the app and choose **Start Interview**.
2. **Resume Upload** — drop a PDF resume (or browse), check its status and first-page preview, then continue.
3. **Role & Configuration** — pick a role card (12 roles with search) or enter a custom role, adjust the interview
   type / difficulty / question count / duration / language, and choose Guided Voice or Live AI Avatar when available.
   The first interview type defaults to Mixed, difficulty Intermediate, 10 questions, 20 minutes, English, and role
   Software Engineer. **Reset to Defaults** resets every value on this screen but keeps the uploaded resume.
4. **Full-Screen Interview Room** — Streamlit's sidebar and header are hidden and the room fills the viewport. The
   top bar shows the role, live connection status, config chips, elapsed and remaining time (countdown based on the
   configured duration), and a progress bar with "Question X of N". The toolbar provides:
   - **Mic on/off** — mute pauses recording; when muted you can still type.
   - **Camera on/off** — candidate preview tile (camera is optional and never used for evaluation).
   - **Captions** — shows/hides what Aria is saying as text.
   - **Full screen** — browser fullscreen where supported.
   - **End Interview** — asks for confirmation, keeps everything answered so far, then opens the completion screen.
   The room shows a clear loading state while Aria is connecting/generating the plan and friendly error cards with
   **Retry** / **Switch to Guided Voice** when provider calls fail.
5. **Completion** — duration, answered count and format summary, with **Generate Interview Report**.
6. **Result Dashboard** — overall score /100, the five category score cards, final AI summary, strengths, areas to
   improve, question-wise feedback, recommended learning topics, and **Download Markdown** / **Download JSON**.
   From here you can **Retake Interview**, **Start New Interview** or **New Interview**.

The configured language (English or Tamil) is passed to question generation, the answer transcription call and the
Beyond agent (`language` code), and browser speech picks a matching voice where available.

### Guided Voice Interview

1. Aria's greeting + a **personalised interview plan** (Introduction, Technical, Resume-Based, Project-Based,
   Scenario-Based, Problem-Solving) is generated in one Groq call, tailored to your resume, target role, interview
   type, difficulty, question count, duration and language. In offline demo mode a built-in role-aware bank is used
   instead.
2. Each question is voiced with Groq Orpheus TTS (falls back to browser speech synthesis) and shown on screen.
3. You record your answer with the microphone. The audio is transcribed with Groq Whisper (you can also type).
4. Groq scores the answer privately, produces a short spoken acknowledgment, and decides whether a probing follow-up
   is worthwhile. Follow-ups are inserted into the queue while keeping the total at the configured question limit.
5. After the last question, the timer reaches zero, or you end the interview, the completion screen appears and Groq
   evaluates the whole interview and builds the report.

### Live AI Avatar (Beyond Presence)

1. On entering the room, the app generates the same personalised plan with Groq and calls
   `POST https://api.bey.dev/v1/agents` to create a disposable Managed Agent whose system prompt embeds the greeting,
   resume summary, question plan and interview rules (one question at a time, brief acknowledgments, no answer
   reveals, warm closing after the last question).
2. The agent is embedded via `https://bey.chat/{agent_id}` in the interview room (plus a button to open it in its own
   tab if the embedded frame cannot access the microphone).
3. When you click **End Interview & Evaluate**, the app looks up the agent's conversation
   (`GET /v1/conversations`), fetches the transcript (`GET /v1/conversations/{id}/messages`), pairs questions with
   answers, deletes the disposable agent (`DELETE /v1/agents/{id}`) and sends the Q&A pairs to Groq for evaluation.

### Evaluation

The report follows the PRD schema:

```json
{
  "overall_score": 82,
  "technical_knowledge": 85,
  "answer_relevance": 88,
  "problem_solving": 78,
  "communication": 80,
  "resume_knowledge": 79,
  "summary": "Final AI-generated debrief...",
  "strengths": ["..."],
  "improvements": ["..."],
  "recommendations": ["..."],
  "question_feedback": [
    {
      "question": "...",
      "answer": "...",
      "score": 84,
      "evaluation": "...",
      "suggested_improvement": "..."
    }
  ],
  "metadata": {
    "candidate_name": "Jane Doe",
    "role": "Python Developer",
    "num_questions": 10,
    "generated_at": "2026-01-01T10:00:00+00:00",
    "demo_mode": false
  }
}
```

`summary` powers the Final AI Summary card, `recommendations` powers Recommended Learning Topics and
`question_feedback` powers the expandable question-wise review. Scores are indicative AI-generated assessments of a
practice interview — **not** objective measurements of employability. Evaluation is based only on answer content,
never on personality, confidence or appearance.

---

## Session State & Data Retention

The app keeps all state in Streamlit session state (in memory on the server for the life of your browser session):

`stage`, `resume_data`, `resume_file_info`, `resume_upload_nonce`, `resume_preview_png`, `selected_role`,
`role_search`, `custom_role_input`, `interview_config` (`job_role`, `interview_type`, `difficulty`, `num_questions`,
`duration_minutes`, `language`), `interview_mode`, `interview_id`, `interview_plan`, `questions`, `responses`,
`current_question`, `interview_status`, `interview_started_at`, `interview_ended_at`, `final_report` and UI/flow
helpers (timer/playback, captions, mic/camera toggles, notices etc.). All of it is preserved across Streamlit reruns
and cleared by **Start New Interview**.

**Retention policy (MVP):**

- Uploaded PDFs are processed **in memory** (PyMuPDF `stream=`) — no temporary files are written to disk by the app.
- Resume text, audio recordings, transcripts and reports are **never persisted to a database** and live only in the
  active Streamlit session.
- **Start New Interview** (sidebar) or **New Interview** (results screen) clears everything immediately; closing the
  browser tab ends the session and the server discards it.
- Data is sent only to the configured providers for processing: Groq (resume analysis, LLM, speech-to-text,
  text-to-speech) and, when Live Avatar mode is used, Beyond Presence (avatar conversation).
- A disposable Beyond Presence agent is deleted as soon as the transcript is retrieved.
- Microphone use requires explicit consent before the interview starts.
- API keys are read server-side from `.env` and never sent to the browser; the Beyond iframe only receives the public
  agent ID.

To persist interview history later, add a database layer in a new service and call it from `evaluation_service` — the
MVP intentionally keeps storage out of scope per the PRD.

---

## Deploy Online (Free)

The project runs on **Streamlit Community Cloud** free of charge. Never commit `.env`; API keys are added in the hosting dashboard.

### 1. Push the code to GitHub

```powershell
git remote add origin https://github.com/<your-username>/ai-interviewer.git
git branch -M main
git push -u origin main
```

Create the empty repository `ai-interviewer` on <https://github.com/new> first (no README, no `.gitignore`).

### 2. Deploy on Streamlit Community Cloud

1. Sign in at <https://share.streamlit.io> with GitHub.
2. Click **Create app** -> **Deploy a public app from GitHub**.
3. Repository: `<your-username>/ai-interviewer`, Branch: `main`, Main file path: `app.py`.
4. Open **Advanced settings** -> Python version: **3.12** (or 3.13) and paste the secrets below.
5. Click **Deploy**. The first build takes a few minutes and gives you `https://<app-name>.streamlit.app`.

Secrets TOML (replace the two key values):

```toml
GROQ_API_KEY = "gsk_your_key_here"
BEYOND_API_KEY = "your_beyond_key_here"
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_STT_MODEL = "whisper-large-v3-turbo"
GROQ_TTS_MODEL = "canopylabs/orpheus-v1-english"
GROQ_TTS_VOICE = "hannah"
STT_LANGUAGE = "en"
BEYOND_AVATAR_ID = ""
BEYOND_BASE_URL = "https://api.bey.dev"
INTERVIEW_QUESTION_COUNT = "10"
INTERVIEW_MAX_DURATION_MINUTES = "20"
RESUME_MAX_SIZE_MB = "5"
```

Notes:
- Without `GROQ_API_KEY` the deployed app still works in offline demo mode.
- Without `BEYOND_API_KEY` only Guided Voice mode is offered (Groq-only interview).
- Streamlit Cloud serves HTTPS automatically, so microphone recording works in production.
- Free apps sleep after inactivity; the first visit then takes ~30-60 seconds to wake up.
- If the embedded Beyond avatar is blocked, use the **Open the live avatar in a new tab** button in the room.

### Alternative: Hugging Face Spaces

Create a Space with SDK **Streamlit**, push this repository to it, and add the same names under **Settings -> Variables and secrets** (as Secrets). Add this front-matter to the Space's `README.md`:

```yaml
---
title: AI Interviewer
emoji: 🎙️
colorFrom: indigo
colorTo: blue
sdk: streamlit
sdk_version: 1.68.0
app_file: app.py
pinned: false
---
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "GROQ_API_KEY is not configured" / Demo mode badge | Paste your key into `.env` (no quotes needed), save, and restart `streamlit run app.py`. |
| "Groq rejected the API key" | Verify the key at <https://console.groq.com/keys> and that `.env` sits next to `app.py`. |
| "Groq rejected the request ... check GROQ_MODEL" | The configured model may be deprecated; set `GROQ_MODEL` to a currently supported model. |
| Resume rejected as "No readable text" | Scanned/image-only PDFs are not supported — upload a text-based PDF (export from Word/Google Docs). |
| Resume rejected / wrong file type | Only `.pdf` files are accepted; remove the file and upload a valid, unlocked PDF up to `RESUME_MAX_SIZE_MB`. |
| Microphone doesn't record in the browser | Allow microphone permission for `localhost:8501` (or your deployed HTTPS URL); in the room, re-enable the mic in the toolbar, or type your answer instead. In Live Avatar mode use the "Open in a new tab" button if the embed is blocked. |
| Camera preview shows a permission message | Allow camera access in the browser and toggle **Camera off → on**, or leave the camera off — it is optional and never used for evaluation. |
| Timer reaches 00:00 | The interview ends automatically and moves to the completion screen with the answers recorded so far. |
| Clicked End Interview by mistake | Choose **Continue interview** in the confirmation dialog; your timer keeps running. |
| Full-screen button does nothing | Browser fullscreen may be blocked by an iframe/embedded preview; open the app in its own top-level tab or use F11. |
| Tamil voice is not spoken | Browser speech falls back to an English voice when no Tamil voice is installed; the Tamil question is still shown on screen and captions. Groq TTS is English-only. |
| Avatar mode errors with "Beyond Presence rejected the API key" | Check `BEYOND_API_KEY` in `.env`; the key is verified immediately when entering the avatar room. |
| Avatar finds no avatar | Create an avatar in Beyond Studio or set `BEYOND_AVATAR_ID` in `.env`. Then retry or switch to Guided mode. |
| "No completed question-and-answer turns were found yet" | Speak with the avatar (allow the mic), end the call inside the avatar room, wait a few seconds and click **End Interview & Evaluate** again. |
| Browser speech is silent in demo mode | Browser autoplay policies may block speech until you interact with the page; the question is always shown on screen and Groq TTS plays automatically when a key is configured. |
| TTS unavailable | Questions still appear on screen; the app falls back to browser speech synthesis when Groq TTS fails. |
| Report generation fails | The error card keeps your answers; click **Try again** to re-run evaluation (duplicate generation is prevented once a report exists). |

---

## Tech Stack

- **Frontend:** Streamlit (custom dark SaaS-style UI, responsive layout, full-screen interview room, Material Symbols icons)
- **Language:** Python
- **LLM / STT / TTS:** Groq API (`groq` SDK)
- **Virtual Interviewer:** Beyond Presence REST API
- **Resume extraction:** PyMuPDF
- **Config:** python-dotenv
- **HTTP:** requests
- **State:** Streamlit session state

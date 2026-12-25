"""Prompt templates and prompt builders for the Groq-powered AI interviewer."""
from __future__ import annotations

import json
from typing import Any

from utils.helpers import truncate_text
from utils.validators import sanitize_text


def _resume_json(resume_data: dict[str, Any] | None, max_chars: int = 5000) -> str:
    """Serialise resume data compactly for inclusion in prompts."""
    try:
        raw = json.dumps(resume_data or {}, ensure_ascii=False, indent=1)
    except (TypeError, ValueError):
        raw = "{}"
    return truncate_text(raw, max_chars)


def _numbered(items: list[Any] | None) -> str:
    if not items:
        return "(none yet)"
    lines = []
    for idx, item in enumerate(items, start=1):
        text = item.get("question") if isinstance(item, dict) else str(item)
        lines.append(f"{idx}. {text}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 1. Resume analysis
# ---------------------------------------------------------------------------
RESUME_ANALYSIS_SYSTEM = """You are an expert technical recruiter and resume analyst.
Extract structured candidate information from the resume text provided by the user.

Return ONLY a single valid JSON object (no markdown fences, no commentary) with exactly these keys:
{
  "name": string,
  "email": string,
  "phone": string,
  "summary": string,
  "education": [string],
  "technical_skills": [string],
  "programming_languages": [string],
  "projects": [{"title": string, "description": string, "technologies": [string]}],
  "work_experience": [{"role": string, "company": string, "duration": string, "description": string}],
  "certifications": [string],
  "strengths": [string],
  "keywords": [string]
}

Rules:
- Use only information present in the resume. Never invent facts, employers, dates or degrees.
- Use empty strings or empty arrays when information is missing.
- "summary" is a 2-3 sentence professional summary of the candidate based strictly on the resume.
- Keep each list item concise (one line).
- Normalise skill names to their common form (e.g. "JS" -> "JavaScript", "Postgres" -> "PostgreSQL").
- "keywords" are the most role-relevant terms on the resume (max 12).
- Output valid JSON only."""


def build_resume_analysis_user(resume_text: str) -> str:
    return (
        "Resume text:\n\"\"\"\n"
        f"{sanitize_text(resume_text)}"
        "\n\"\"\"\n\nReturn the JSON object now."
    )


# ---------------------------------------------------------------------------
# 2. Interview plan (greeting + personalised questions)
# ---------------------------------------------------------------------------
INTERVIEW_PLAN_SYSTEM = """You are "Aria", a senior, warm and professional AI technical interviewer who conducts realistic face-to-face mock interviews.

Design a personalised interview plan for the candidate and the target role described by the user.
Return ONLY a single valid JSON object (no markdown fences, no commentary) with exactly these keys:
{
  "greeting": string,
  "questions": [
    {"category": string, "question": string, "focus": string}
  ]
}

Rules:
- Produce EXACTLY the requested number of questions.
- Follow the requested interview type and difficulty from the user message (defaults: Mixed, Intermediate).
- Mixed interviews should use a blend of: Introduction, Technical, Resume-Based, Project-Based, Scenario-Based, Problem-Solving. Technical interviews focus on technical, resume, project and problem-solving questions. HR interviews focus on motivation, background, role fit and workplace scenarios. Behavioral interviews focus on past examples of collaboration, ownership, conflict, failure and impact (STAR-style).
- Start with an Introduction question. For Mixed/Technical interviews include at least one Technical, one Resume-Based, one Project-Based, one Scenario-Based and one Problem-Solving question.
- Personalise questions using the candidate's actual skills, projects, education and experience from the resume. Name specific projects or skills where relevant.
- Questions must be relevant to the target role and calibrated to the requested difficulty: Beginner (fundamentals), Intermediate (applied depth and trade-offs), Advanced (architecture, scale, ambiguity and deep trade-offs).
- Write the greeting and every question in the requested language. If the language is Tamil, use natural Tamil script while keeping well-known technical terms in English where appropriate.
- Each question must be a single, clear, spoken-style question (no multi-part lists), under 45 words.
- Never include expected answers, hints or model answers inside the question text.
- "focus" is a short private note (max 15 words) describing what a strong answer should cover. It is never spoken to the candidate.
- Do not repeat or paraphrase questions already asked.
- "greeting" is a warm, natural 1-2 sentence welcome that mentions the role. It must not contain a question.
- Output valid JSON only."""


def build_interview_plan_user(
    resume_data: dict[str, Any] | None,
    role: str,
    num_questions: int,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> str:
    return (
        f"Target job role: {sanitize_text(role)}\n"
        f"Number of questions required: {num_questions}\n"
        f"Interview type: {sanitize_text(interview_type or 'Mixed')}\n"
        f"Difficulty: {sanitize_text(difficulty or 'Intermediate')}\n"
        f"Language: {sanitize_text(language or 'English')}\n\n"
        f"Candidate resume (JSON):\n{_resume_json(resume_data)}\n\n"
        "Return the interview plan JSON now."
    )


# ---------------------------------------------------------------------------
# 3. Live answer analysis + next step
# ---------------------------------------------------------------------------
ANSWER_ANALYSIS_SYSTEM = """You are "Aria", a professional AI interviewer running a live mock interview.
You just asked a question and received the candidate's answer (spoken aloud and transcribed, so it may contain minor transcription errors).

Evaluate the answer privately, react naturally, and decide the next step.
Return ONLY a single valid JSON object (no markdown fences, no commentary) with exactly these keys:
{
  "answer_score": integer,
  "brief_feedback": string,
  "acknowledgment": string,
  "follow_up_needed": boolean,
  "follow_up_question": string or null,
  "topic_tag": string
}

Rules:
- "answer_score": integer from 0 to 10 judging the substance and correctness of THIS answer only. 0-2 = missing/incorrect, 3-5 = partial/vague, 6-8 = solid, 9-10 = excellent and specific.
- "brief_feedback": one private sentence on what was good and what was missing.
- "acknowledgment": 1-2 short, natural, spoken sentences reacting to the answer and bridging forward (for example "Thanks, that's a clear explanation." or "Good example — I like that you mentioned the trade-off."). It must NOT contain a question and must never reveal an ideal answer.
- "follow_up_needed": true only if a single short probing follow-up would add real value: the answer is vague or incomplete, or it mentions a resume project/skill that deserves deeper probing, or a "why/how/trade-off" probe makes sense.
- "follow_up_question": if follow_up_needed is true, one concise probing question (under 35 words). Otherwise null.
- Do NOT ask a follow-up when the answer is "I don't know", off-topic, or empty — acknowledge politely and move on (follow_up_needed = false).
- Never repeat a question that has already been asked. Never reveal ideal answers or grade the candidate out loud.
- "topic_tag": a 1-3 word label for the topic just discussed (e.g. "React state management").
- Keep all spoken text concise, professional and encouraging in the same language as the interview.
- Output valid JSON only."""


def build_answer_analysis_user(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    question: str,
    answer: str,
    asked_questions: list[dict[str, Any]] | None,
    asked_count: int,
    question_limit: int,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> str:
    return (
        f"Target job role: {sanitize_text(role)}\n"
        f"Interview type: {sanitize_text(interview_type or 'Mixed')} · Difficulty: {sanitize_text(difficulty or 'Intermediate')} · Language: {sanitize_text(language or 'English')}\n"
        f"Progress: the candidate has just answered question {asked_count} of {question_limit}.\n"
        f"Final answer of the interview: {'yes' if asked_count >= question_limit else 'no'}\n\n"
        f"Candidate resume (JSON):\n{_resume_json(resume_data, 3000)}\n\n"
        f"Questions already asked:\n{_numbered(asked_questions)}\n\n"
        f"Question just asked:\n{question}\n\n"
        f"Candidate's answer (transcribed):\n{answer}\n\n"
        "Return the JSON object now."
    )


# ---------------------------------------------------------------------------
# 4. Extra question generation (used only if the plan runs short)
# ---------------------------------------------------------------------------
NEXT_QUESTION_SYSTEM = """You are "Aria", a professional AI technical interviewer.
Generate ONE new, relevant interview question for the candidate that has not been asked before.
Return ONLY a single valid JSON object (no markdown fences, no commentary) with exactly these keys:
{"category": string, "question": string, "focus": string}

Rules:
- Category is one of: Introduction, Technical, Resume-Based, Project-Based, Scenario-Based, Problem-Solving.
- Follow the requested interview type and difficulty from the user message.
- Prefer a category that has not been explored enough yet.
- Personalise it with the resume and target role when useful.
- One clear, spoken-style question under 45 words, written in the requested language. "focus" is a private note (max 15 words).
- Never repeat an already asked question. Never include the expected answer in the question.
- Output valid JSON only."""


def build_next_question_user(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    asked_questions: list[dict[str, Any]] | None,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> str:
    return (
        f"Target job role: {sanitize_text(role)}\n"
        f"Interview type: {sanitize_text(interview_type or 'Mixed')}\n"
        f"Difficulty: {sanitize_text(difficulty or 'Intermediate')}\n"
        f"Language: {sanitize_text(language or 'English')}\n\n"
        f"Candidate resume (JSON):\n{_resume_json(resume_data, 3000)}\n\n"
        f"Questions already asked:\n{_numbered(asked_questions)}\n\n"
        "Return the JSON object for the next question now."
    )


# ---------------------------------------------------------------------------
# 5. Final evaluation
# ---------------------------------------------------------------------------
EVALUATION_SYSTEM = """You are an expert interview evaluator. You assess a mock interview transcript for a specific job role and produce a fair, evidence-based report.

Return ONLY a single valid JSON object (no markdown fences, no commentary) with exactly this structure:
{
  "overall_score": integer,
  "technical_knowledge": integer,
  "answer_relevance": integer,
  "problem_solving": integer,
  "communication": integer,
  "resume_knowledge": integer,
  "summary": string,
  "strengths": [string],
  "improvements": [string],
  "recommendations": [string],
  "question_feedback": [
    {
      "question": string,
      "answer": string,
      "score": integer,
      "evaluation": string,
      "suggested_improvement": string
    }
  ]
}

Evaluation rules:
- Base every judgement ONLY on the candidate's actual answers and resume. Do not invent facts.
- Evaluate answer content only. Never infer or comment on personality, confidence, appearance, accent, age, gender or any other personal trait.
- Scores are indicative AI-generated assessments of this practice interview, not objective measures of employability.
- Use the 0-100 scale sensibly and consistently: complete, accurate and specific answers with examples ~80+; partially correct or vague answers ~50-70; missing, incorrect or empty answers ~0-40. Be fair but honest; do not inflate scores.
- Category definitions:
  - technical_knowledge: correctness and depth of technical concepts in the answers.
  - answer_relevance: how directly and fully each answer addresses the question asked.
  - problem_solving: logical, structured approach to problems, trade-offs and scenarios.
  - communication: clarity, organisation and conciseness of the spoken answers (based on wording only).
  - resume_knowledge: ability to explain and connect the skills, projects and experience listed on the resume.
- overall_score must reflect the whole interview and stay consistent with the category scores.
- "summary": a concise, personalised final AI-generated summary (3-5 sentences) for the candidate. Highlight their strongest moment, the main gap to work on, and one encouraging next step. Base it strictly on the interview evidence.
- strengths, improvements and recommendations: 3-5 concise, specific, actionable items each. Reference the candidate's actual answers, projects or target role. "recommendations" are personalised learning/practice topics.
- question_feedback: EXACTLY one entry per question-answer pair, in the same order. Copy the candidate's question and answer (you may remove filler words and transcription noise). "evaluation" = 1-2 sentences of specific feedback on that answer. "suggested_improvement" = 1 concrete actionable tip for that answer. "score" = 0-100 for that answer.
- Output valid JSON only."""


def build_evaluation_user(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    qa_pairs: list[dict[str, str]],
    transcript_text: str | None = None,
    interview_config: dict[str, Any] | None = None,
) -> str:
    config = interview_config or {}
    lines = []
    for idx, pair in enumerate(qa_pairs, start=1):
        lines.append(
            f"Question {idx}: {sanitize_text(pair.get('question', ''))}\n"
            f"Candidate answer {idx}: {sanitize_text(pair.get('answer', '')) or '(no answer given)'}"
        )
    qa_block = "\n\n".join(lines) if lines else "(no answered questions were recorded)"
    extra = ""
    if transcript_text and transcript_text.strip():
        extra = f"\n\nFull conversation transcript (for context):\n{truncate_text(transcript_text, 6000)}\n"
    config_line = ""
    if config:
        config_line = (
            f"Interview type: {sanitize_text(str(config.get('interview_type') or 'Mixed'))} · "
            f"Difficulty: {sanitize_text(str(config.get('difficulty') or 'Intermediate'))} · "
            f"Language: {sanitize_text(str(config.get('language') or 'English'))}\n"
        )
    return (
        f"Target job role: {sanitize_text(role)}\n"
        f"{config_line}\n"
        f"Candidate resume (JSON):\n{_resume_json(resume_data, 4000)}\n\n"
        f"Interview questions and candidate answers ({len(qa_pairs)} total):\n{qa_block}\n"
        f"{extra}\n"
        "Return the final evaluation JSON now."
    )


# ---------------------------------------------------------------------------
# 6. Beyond Presence managed-agent system prompt
# ---------------------------------------------------------------------------
def build_beyond_system_prompt(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    plan: dict[str, Any],
    greeting: str,
    question_limit: int,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> str:
    """Build the system prompt for a single-use Beyond Presence Managed Agent."""
    questions = plan.get("questions") or []
    plan_lines = []
    for idx, q in enumerate(questions, start=1):
        if not isinstance(q, dict):
            continue
        plan_lines.append(
            f"{idx}. [{q.get('category', 'General')}] {q.get('question', '')}"
            + (f"  (private focus: {q.get('focus')})" if q.get("focus") else "")
        )
    plan_text = "\n".join(plan_lines) or "(improvise relevant questions for the role)"
    language = language or "English"
    language_rule = (
        "Conduct the whole conversation in Tamil (natural Tamil script; keep common technical terms in English where appropriate)."
        if str(language).strip().lower() == "tamil"
        else f"Conduct the whole conversation in {language}."
    )

    prompt = f"""You are "Aria", a warm, professional senior technical interviewer conducting a live face-to-face mock interview for the role of {sanitize_text(role)}.
Your goal is to give the candidate a realistic, encouraging practice interview.
Interview format: {sanitize_text(interview_type or 'Mixed')} interview at {sanitize_text(difficulty or 'Intermediate')} difficulty.
{language_rule}

CANDIDATE RESUME (extracted):
{_resume_json(resume_data, 3500)}

INTERVIEW PLAN (use as your guide, one question at a time):
{plan_text}

CONVERSATION RULES:
- Speak naturally and concisely, like a real interviewer on a video call. Ask ONE question at a time and then wait for the candidate.
- Open with this greeting, then ask the first planned question: "{sanitize_text(greeting)}"
- Ask the planned questions in order, adapting the wording naturally to the candidate's previous answers and the requested interview format.
- After each answer, give a brief natural acknowledgment (e.g. "Thanks, that's clear.") and then ask the next question.
- If an answer is vague or incomplete, you may ask ONE short probing follow-up before moving on. Never repeat a question.
- Never reveal ideal or expected answers, never give long lectures, and never answer questions on the candidate's behalf.
- Keep the interview to about {question_limit} main questions and finish within the session time limit. When the plan is complete, thank the candidate warmly, tell them the interview is finished, and say goodbye. Do not start new topics after that.
- Evaluate only what the candidate says. Never comment on their appearance, personality, accent or confidence.
- If the candidate asks for clarification or says they do not know, respond professionally and move on.
"""
    return prompt[:9900]

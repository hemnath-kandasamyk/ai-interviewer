"""Groq API integration - the AI brain of the interview platform.

Responsibilities (PRD section 7.1):
- Resume analysis
- Interview plan / question generation (personalised to resume + role)
- Follow-up question generation and answer analysis during the interview
- Final interview evaluation (delegated to evaluation_service)

When ``GROQ_API_KEY`` is not configured the service falls back to a clearly
flagged offline *demo mode* so the whole workflow can still be explored.
"""
from __future__ import annotations

import json
import re
from typing import Any

from services import resume_parser
from utils import prompts
from utils.helpers import (
    Settings,
    get_settings,
    parse_json_response,
    strip_leading_question_number,
    truncate_text,
)
from utils.validators import clamp_score, sanitize_text


class GroqServiceError(Exception):
    """Raised when the Groq API is unavailable, misconfigured or returns unusable output."""


# ---------------------------------------------------------------------------
# Client helpers
# ---------------------------------------------------------------------------
def is_ai_available(settings: Settings | None = None) -> bool:
    """True when a Groq API key is configured."""
    return bool((settings or get_settings()).groq_api_key)


def _get_client(settings: Settings):
    if not settings.groq_api_key:
        raise GroqServiceError(
            "GROQ_API_KEY is not configured. Add your Groq API key to the .env file to enable the AI interviewer."
        )
    try:
        from groq import Groq
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise GroqServiceError("The 'groq' package is not installed. Run: pip install -r requirements.txt") from exc

    try:
        return Groq(api_key=settings.groq_api_key, timeout=60.0, max_retries=1)
    except Exception as exc:  # pragma: no cover - defensive
        raise GroqServiceError(f"Could not initialise the Groq client: {truncate_text(str(exc), 160)}") from exc


def _map_groq_error(exc: Exception) -> GroqServiceError:
    """Convert SDK / network exceptions into concise, user-friendly errors."""
    name = type(exc).__name__
    message = str(exc)
    lower = message.lower()
    status = getattr(exc, "status_code", None)

    if "Authentication" in name or status == 401 or "invalid_api_key" in lower or "invalid api key" in lower:
        return GroqServiceError("Groq rejected the API key. Check that GROQ_API_KEY in your .env file is correct.")
    if "RateLimit" in name or status == 429 or "rate limit" in lower:
        return GroqServiceError("Groq rate limit reached. Please wait a moment and try again.")
    if "Connection" in name or "Timeout" in name or "timeout" in lower or "connection" in lower:
        return GroqServiceError("Could not reach the Groq API. Check your internet connection and try again.")
    if "BadRequest" in name or status == 400 or "model" in lower and ("decommission" in lower or "does not exist" in lower):
        return GroqServiceError(
            f"Groq rejected the request ({truncate_text(message, 160)}). "
            "Check GROQ_MODEL in your .env file — it may be outdated."
        )
    return GroqServiceError(f"Groq API error: {truncate_text(message, 200)}")


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.4,
    max_tokens: int = 2000,
    model: str | None = None,
) -> dict[str, Any]:
    """Call the Groq chat completions API and return a parsed JSON object."""
    settings = get_settings()
    client = _get_client(settings)
    try:
        completion = client.chat.completions.create(
            model=model or settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        raise _map_groq_error(exc) from exc

    try:
        content = completion.choices[0].message.content or ""
        return parse_json_response(content)
    except Exception as exc:
        raise GroqServiceError("Groq returned an unexpected response. Please try again.") from exc


# ---------------------------------------------------------------------------
# 1. Resume analysis
# ---------------------------------------------------------------------------
def analyze_resume(resume_text: str) -> dict[str, Any]:
    """Extract structured candidate information from resume text.

    Returns the normalised resume dict with an extra ``demo_mode`` flag.
    """
    settings = get_settings()
    if not settings.groq_api_key:
        data = resume_parser.heuristic_resume_data(resume_text)
        data["demo_mode"] = True
        return data

    raw = chat_json(
        prompts.RESUME_ANALYSIS_SYSTEM,
        prompts.build_resume_analysis_user(resume_text),
        temperature=0.1,
        max_tokens=2500,
    )
    data = resume_parser.normalize_resume_data(raw, resume_text)
    data["demo_mode"] = False
    return data


# ---------------------------------------------------------------------------
# Offline demo question bank
# ---------------------------------------------------------------------------
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "are", "was", "were", "have", "has",
    "had", "will", "would", "could", "should", "can", "about", "into", "when", "what", "which", "how", "why",
    "who", "whom", "tell", "me", "some", "any", "our", "their", "them", "they", "its", "it's", "not", "but",
    "how", "does", "did", "use", "used", "using", "one", "two", "also", "more", "most", "than", "then",
    "there", "here", "been", "being", "over", "under", "such", "like", "just", "very", "really", "a", "an",
    "to", "of", "in", "on", "at", "is", "be", "as", "or", "by", "if", "we", "i", "my", "your", "please",
}


def _role_family(role: str) -> str:
    r = (role or "").lower()
    if any(k in r for k in ("machine learning", "artificial intelligence", " ai", "ai/", "/ai", "ai ", "ml ", " ml", "deep learning", "data scientist")):
        return "ai"
    if any(k in r for k in ("data analyst", "data analytics", "business intelligence", "analytics", "bi analyst")):
        return "data"
    if "java" in r:
        return "java"
    if "python" in r:
        return "python"
    if any(k in r for k in ("frontend", "front-end", "front end", "full stack", "fullstack", "full-stack", "web develop", "react", "ui ", "ux ")):
        return "web"
    if any(k in r for k in ("backend", "back-end", "back end", "software", "developer", "engineer", "programmer", "sde")):
        return "software"
    return "general"


_TECH_Q1 = {
    "java": "Can you explain the difference between an interface and an abstract class in Java, and when you would use each?",
    "python": "What is the difference between a Python list and a tuple, and when would you choose one over the other?",
    "web": "Can you explain the difference between the virtual DOM and the real DOM, and why frameworks like React rely on it?",
    "data": "How would you use SQL window functions to solve a reporting problem? Could you walk through an example?",
    "ai": "How would you detect and address overfitting when training a machine learning model?",
    "software": "Can you explain the difference between a process and a thread, and why it matters when building scalable applications?",
    "general": "Can you explain the difference between a process and a thread, and why it matters when building scalable applications?",
}

_TECH_Q2 = {
    "java": "How does garbage collection work in Java, and what can cause a memory leak in a long-running application?",
    "python": "How do Python generators differ from lists, and when would you use a generator to improve performance?",
    "web": "How would you manage state in a large frontend application, and what trade-offs come with different approaches?",
    "data": "How would you validate the quality of a dataset before using it for analysis or modelling?",
    "ai": "Can you explain at a high level how transformer attention works, and why it has become so important for modern AI?",
    "software": "How would you design a REST API for a resource used by thousands of concurrent clients? What would you consider?",
    "general": "How would you design a REST API for a resource used by thousands of concurrent clients? What would you consider?",
}

_DESIGN_Q = {
    "web": "How would you improve the loading performance of a slow web page? Walk me through your approach and the trade-offs involved.",
    "data": "Daily active users dropped by 20% overnight. How would you investigate the cause? Walk me through your approach.",
    "ai": "How would you approach building a spam classifier from scratch? Walk me through the steps and the trade-offs.",
    "java": "A service you own starts responding slowly during peak hours. How would you investigate and fix it? Walk me through your approach.",
    "python": "A service you own starts responding slowly during peak hours. How would you investigate and fix it? Walk me through your approach.",
    "software": "A service you own starts responding slowly during peak hours. How would you investigate and fix it? Walk me through your approach.",
    "general": "A service you own starts responding slowly during peak hours. How would you investigate and fix it? Walk me through your approach.",
}


def _demo_question_bank(role: str, resume_data: dict[str, Any] | None) -> list[tuple[str, str, str]]:
    """Deterministic, role-aware question bank used only in offline demo mode."""
    data = resume_data or {}
    skills = [s for s in (data.get("technical_skills") or []) if s]
    projects = [p for p in (data.get("projects") or []) if isinstance(p, dict)]
    education = [e for e in (data.get("education") or []) if e]
    family = _role_family(role)

    top_skill = skills[0] if skills else "your core technical skills"
    second_skill = skills[1] if len(skills) > 1 else top_skill

    bank: list[tuple[str, str, str]] = [
        (
            "Introduction",
            f"To get us started, could you tell me a little about yourself and what interests you in the {role} role?",
            "Background and motivation",
        ),
    ]

    if projects:
        first = projects[0]
        title = truncate_text(first.get("title") or "your recent project", 70)
        bank.append(
            (
                "Resume-Based",
                f'I noticed "{title}" on your resume. Could you walk me through what it does, your specific contribution, '
                "and the biggest challenge you faced while building it?",
                "Ownership and challenges",
            )
        )
    else:
        bank.append(
            (
                "Resume-Based",
                f"Your resume highlights {top_skill}. Could you describe a specific piece of work where you applied it "
                "and what you learned from it?",
                "Concrete example",
            )
        )

    bank.extend(
        [
            ("Technical", _TECH_Q1[family], "Core technical concepts"),
            (
                "Technical",
                f"Your resume lists {top_skill} and {second_skill}. How have you used them together in practice, "
                "and what trade-offs did you run into?",
                "Applied technical depth",
            ),
        ]
    )

    if len(projects) > 1:
        second_title = truncate_text(projects[1].get("title") or "your second project", 70)
        bank.append(
            (
                "Project-Based",
                f'Tell me about "{second_title}". What were the key technical decisions you made, and what trade-offs did you consider?',
                "Design decisions and trade-offs",
            )
        )
    else:
        bank.append(
            (
                "Project-Based",
                "Think about a project you are proud of. What was the most difficult technical decision you made, "
                "and how did you arrive at it?",
                "Design decisions and trade-offs",
            )
        )

    bank.extend(
        [
            (
                "Scenario-Based",
                f"Imagine you are working as a {role} and a critical feature fails right before a release. "
                "How would you approach diagnosing and resolving the issue?",
                "Triage, communication and ownership",
            ),
            ("Problem-Solving", _DESIGN_Q[family], "Structured approach and trade-offs"),
            (
                "Problem-Solving",
                "Tell me about a time you had to resolve a disagreement or a difficult technical decision with a teammate. "
                "How did you handle it?",
                "Structured reasoning and collaboration",
            ),
        ]
    )

    edu = truncate_text(education[0], 80) if education else "your academic background"
    bank.extend(
        [
            (
                "Resume-Based",
                f"Your resume mentions {edu}. How has that experience prepared you for this role, and what have you learned most recently?",
                "Learning ability and relevance",
            ),
            ("Technical", _TECH_Q2[family], "Technical depth"),
            (
                "Scenario-Based",
                f"Suppose you have two days to learn a new tool or framework for a {role} project. "
                "How would you go about it, and how would you know you have learned enough?",
                "Learning strategy",
            ),
        ]
    )
    return bank


def _fallback_question(role: str, resume_data: dict[str, Any] | None, asked_questions: list[Any] | None, index: int) -> dict[str, str]:
    bank = _demo_question_bank(role, resume_data)
    asked_texts = {
        str((q.get("question") if isinstance(q, dict) else q) or "").strip().lower()
        for q in (asked_questions or [])
    }
    for offset in range(len(bank)):
        category, question, focus = bank[(index + offset) % len(bank)]
        if question.strip().lower() not in asked_texts:
            return {"category": category, "question": question, "focus": focus}
    category, question, focus = bank[index % len(bank)]
    return {"category": category, "question": f"{question} Please share another example from your experience.", "focus": focus}


def _demo_interview_plan(role: str, resume_data: dict[str, Any] | None, num_questions: int) -> dict[str, Any]:
    bank = _demo_question_bank(role, resume_data)
    questions: list[dict[str, str]] = []
    for idx in range(num_questions):
        if idx < len(bank):
            category, question, focus = bank[idx]
        else:
            category, question, focus = bank[idx % len(bank)]
            question = f"{question} Please share another example from your experience."
        questions.append({"category": category, "question": question, "focus": focus})
    greeting = (
        f"Hello and welcome! I'm Aria, and I'll be your interviewer today for the {role} position. "
        "Thanks for joining — let's get started."
    )
    return {"greeting": greeting, "questions": questions, "demo_mode": True}


# ---------------------------------------------------------------------------
# 2. Interview plan
# ---------------------------------------------------------------------------
def generate_interview_plan(
    resume_data: dict[str, Any] | None,
    role: str,
    num_questions: int,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> dict[str, Any]:
    """Generate a greeting and a personalised list of interview questions."""
    settings = get_settings()
    num_questions = max(1, int(num_questions))
    role = sanitize_text(role).strip()

    if not settings.groq_api_key:
        plan = _demo_interview_plan(role, resume_data, num_questions)
        plan["interview_type"] = interview_type
        plan["difficulty"] = difficulty
        plan["language"] = language
        plan["language_fallback"] = str(language or "English").lower() != "english"
        return plan

    raw = chat_json(
        prompts.INTERVIEW_PLAN_SYSTEM,
        prompts.build_interview_plan_user(
            resume_data,
            role,
            num_questions,
            interview_type=interview_type,
            difficulty=difficulty,
            language=language,
        ),
        temperature=0.6,
        max_tokens=2500,
    )

    questions: list[dict[str, str]] = []
    seen: set[str] = set()
    raw_questions = raw.get("questions")
    if isinstance(raw_questions, list):
        for item in raw_questions:
            if isinstance(item, str):
                item = {"question": item}
            if not isinstance(item, dict):
                continue
            question = strip_leading_question_number(sanitize_text(str(item.get("question") or "")))
            if len(question) < 8:
                continue
            key = re.sub(r"[^a-z0-9 ]", "", question.lower())
            if key in seen:
                continue
            seen.add(key)
            category = sanitize_text(str(item.get("category") or "General")).strip() or "General"
            focus = sanitize_text(str(item.get("focus") or "")).strip()
            questions.append({"category": category[:40], "question": question[:400], "focus": focus[:120]})
            if len(questions) >= num_questions:
                break

    greeting = sanitize_text(str(raw.get("greeting") or "")).strip()
    if not greeting:
        greeting = (
            f"Hello and welcome! I'm Aria, and I'll be your interviewer today for the {role} position. "
            "Thanks for joining — let's get started."
        )

    # Top up if the model returned fewer questions than requested
    attempts = 0
    while len(questions) < num_questions and attempts < num_questions * 2:
        attempts += 1
        fallback = _fallback_question(role, resume_data, questions, len(questions) + attempts)
        if fallback["question"].strip().lower() in {q["question"].strip().lower() for q in questions}:
            continue
        questions.append(fallback)

    if not questions:
        raise GroqServiceError("Groq did not return any interview questions. Please try again.")

    return {
        "greeting": greeting,
        "questions": questions[:num_questions],
        "demo_mode": False,
        "interview_type": interview_type,
        "difficulty": difficulty,
        "language": language,
    }


def generate_next_question(
    role: str,
    resume_data: dict[str, Any] | None,
    asked_questions: list[dict[str, Any]] | None,
    interview_type: str = "Mixed",
    difficulty: str = "Intermediate",
    language: str = "English",
) -> dict[str, str]:
    """Generate one extra question when the pre-generated plan has run out."""
    settings = get_settings()
    asked = asked_questions or []
    if not settings.groq_api_key:
        return _fallback_question(role, resume_data, asked, len(asked))

    asked_texts = {str(q.get("question", "")).strip().lower() for q in asked if isinstance(q, dict)}
    try:
        raw = chat_json(
            prompts.NEXT_QUESTION_SYSTEM,
            prompts.build_next_question_user(
                role=role,
                resume_data=resume_data,
                asked_questions=asked,
                interview_type=interview_type,
                difficulty=difficulty,
                language=language,
            ),
            temperature=0.7,
            max_tokens=500,
        )
        question = strip_leading_question_number(sanitize_text(str(raw.get("question") or "")))
        if len(question) >= 8 and question.strip().lower() not in asked_texts:
            return {
                "category": sanitize_text(str(raw.get("category") or "Technical")).strip()[:40] or "Technical",
                "question": question[:400],
                "focus": sanitize_text(str(raw.get("focus") or "")).strip()[:120],
                "source": "generated",
            }
    except GroqServiceError:
        raise
    return _fallback_question(role, resume_data, asked, len(asked))


# ---------------------------------------------------------------------------
# 3. Answer analysis + next-step decision
# ---------------------------------------------------------------------------
_FOLLOW_UPS = [
    "Could you make that more concrete with a specific example from one of your projects?",
    "What trade-offs or alternatives would you consider in that approach, and why?",
    "You mentioned the what — could you also explain the how and why behind it?",
    "How would your approach change if the scale or constraints were much larger?",
]


def _demo_answer_analysis(
    *,
    question: str,
    answer: str,
    resume_data: dict[str, Any] | None,
    asked_count: int,
    question_limit: int,
) -> dict[str, Any]:
    text = sanitize_text(answer or "").strip()
    lower = text.lower()
    words = re.findall(r"[A-Za-z0-9+#.']+", text)
    word_count = len(words)

    dont_know = lower in {"i don't know", "i dont know", "idk", "not sure", "no idea", "i do not know"} or lower.startswith("i don't know")
    if not text or word_count < 3 or dont_know:
        score = 15
    else:
        score = 40 + min(25, word_count // 4)
        markers = (
            "first", "second", "then", "because", "for example", "for instance", "however", "trade-off",
            "tradeoff", "as a result", "finally", "such as", "so that", "in my project", "i built", "i implemented",
        )
        has_structure = any(m in lower for m in markers)
        has_example = bool(re.search(r"\b\d+(\.\d+)?\s*(%|ms|seconds|users|rows|records|percent)?", lower)) or any(
            m in lower for m in ("for example", "for instance", "in my project", "i built", "i implemented", "i worked")
        )
        if has_structure:
            score += 8
        if has_example:
            score += 7
        q_tokens = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z+#]{2,}", question) if w.lower() not in _STOPWORDS}
        skill_tokens: set[str] = set()
        for skill in (resume_data or {}).get("technical_skills") or []:
            skill_tokens.update(t.lower() for t in re.findall(r"[A-Za-z][A-Za-z+#]{1,}", str(skill)))
        a_tokens = {w.lower() for w in words if len(w) > 2} - _STOPWORDS
        overlap = len((q_tokens | skill_tokens) & a_tokens)
        score += min(15, overlap * 3)
        score = max(15, min(95, score))

    if score >= 78:
        acknowledgment = "That's a strong answer — thanks for the detail."
        brief = "Specific, well-structured and relevant answer."
    elif score >= 55:
        acknowledgment = "Thanks, that covers the main idea."
        brief = "Relevant answer, but a concrete example or more depth would make it stronger."
    else:
        acknowledgment = "Thanks for giving that a go — it's a tricky one."
        brief = "Answer was brief, vague or incomplete; more detail and a structured example would help."

    follow_up_needed = bool(35 <= score < 78 and word_count >= 3 and asked_count < question_limit)
    follow_up_question = _FOLLOW_UPS[(max(1, asked_count) - 1) % len(_FOLLOW_UPS)] if follow_up_needed else None

    topic_words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+#]+", question) if w.lower() not in _STOPWORDS]
    topic_tag = " ".join(topic_words[:3]) if topic_words else "General"

    return {
        "answer_score": max(0, min(10, round(score / 10))),
        "answer_score_100": score,
        "brief_feedback": brief,
        "acknowledgment": acknowledgment,
        "follow_up_needed": follow_up_needed,
        "follow_up_question": follow_up_question,
        "topic_tag": topic_tag,
        "demo_mode": True,
    }


def analyze_answer_and_next(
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
) -> dict[str, Any]:
    """Evaluate the candidate's latest answer and decide whether to ask a follow-up."""
    settings = get_settings()
    if not settings.groq_api_key:
        return _demo_answer_analysis(
            question=question,
            answer=answer,
            resume_data=resume_data,
            asked_count=asked_count,
            question_limit=question_limit,
        )

    raw = chat_json(
        prompts.ANSWER_ANALYSIS_SYSTEM,
        prompts.build_answer_analysis_user(
            role=role,
            resume_data=resume_data,
            question=question,
            answer=answer,
            asked_questions=asked_questions,
            asked_count=asked_count,
            question_limit=question_limit,
            interview_type=interview_type,
            difficulty=difficulty,
            language=language,
        ),
        temperature=0.4,
        max_tokens=700,
    )

    score = clamp_score(raw.get("answer_score"), 0, 10, 5)
    acknowledgment = sanitize_text(str(raw.get("acknowledgment") or "")).strip() or "Thanks for sharing that."
    follow_up_needed = bool(raw.get("follow_up_needed"))
    follow_up_question = strip_leading_question_number(sanitize_text(str(raw.get("follow_up_question") or ""))).strip()

    asked_texts = {
        str(q.get("question", "")).strip().lower() for q in (asked_questions or []) if isinstance(q, dict)
    }
    if follow_up_needed and (len(follow_up_question) < 8 or follow_up_question.lower() in asked_texts):
        follow_up_needed = False
        follow_up_question = ""
    if asked_count >= question_limit:
        follow_up_needed = False
        follow_up_question = ""

    return {
        "answer_score": score,
        "brief_feedback": sanitize_text(str(raw.get("brief_feedback") or "")).strip() or "Answer recorded.",
        "acknowledgment": acknowledgment[:400],
        "follow_up_needed": follow_up_needed,
        "follow_up_question": follow_up_question[:400] or None,
        "topic_tag": sanitize_text(str(raw.get("topic_tag") or "")).strip()[:60] or "General",
        "demo_mode": False,
    }


def serialize_resume_for_prompt(resume_data: dict[str, Any] | None) -> str:
    """Small helper for debugging/logging (never logs secrets)."""
    try:
        return json.dumps(resume_data or {}, ensure_ascii=False)
    except (TypeError, ValueError):
        return "{}"

"""Final interview evaluation and report generation (PRD sections 4 & 8)."""
from __future__ import annotations

import json
import re
from typing import Any

from services.groq_service import chat_json
from utils import prompts
from utils.helpers import get_settings, now_utc_iso, truncate_text
from utils.validators import clamp_score, sanitize_text

SCORE_KEYS = [
    "overall_score",
    "technical_knowledge",
    "answer_relevance",
    "problem_solving",
    "communication",
    "resume_knowledge",
]

CATEGORY_LABELS = {
    "technical_knowledge": "Technical Knowledge",
    "answer_relevance": "Answer Relevance",
    "problem_solving": "Problem-Solving",
    "communication": "Communication",
    "resume_knowledge": "Resume Knowledge",
}

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "are", "was", "were", "have", "has",
    "had", "will", "would", "could", "should", "can", "about", "into", "when", "what", "which", "how", "why",
    "who", "whom", "tell", "me", "some", "any", "our", "their", "them", "they", "its", "not", "but", "does",
    "did", "use", "used", "using", "one", "two", "also", "more", "most", "than", "then", "there", "here",
    "been", "being", "over", "under", "such", "like", "just", "very", "really", "a", "an", "to", "of", "in",
    "on", "at", "is", "be", "as", "or", "by", "if", "we", "i", "my", "your", "please", "would", "explain",
    "describe", "walk", "through", "example", "time",
}

_STRUCTURE_MARKERS = (
    "first", "second", "third", "then", "because", "for example", "for instance", "however", "trade-off",
    "tradeoff", "as a result", "finally", "such as", "so that", "in my project", "i built", "i implemented",
    "on the other hand", "therefore", "specifically",
)
_EXAMPLE_MARKERS = (
    "for example", "for instance", "in my project", "i built", "i implemented", "i worked", "we used",
    "in one project", "i designed", "i developed", "experience with",
)
_DONT_KNOW = {"i don't know", "i dont know", "idk", "not sure", "no idea", "i do not know", "i have no idea"}


class EvaluationError(Exception):
    """Raised when the report cannot be generated (e.g. no answered questions)."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _clean_list(value: Any, limit: int = 6, item_len: int = 240) -> list[str]:
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        items = []
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            item = item.get("text") or item.get("description") or item.get("title") or ""
        text = sanitize_text(str(item or "")).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            result.append(truncate_text(text, item_len))
        if len(result) >= limit:
            break
    return result


def _skills(resume_data: dict[str, Any] | None) -> list[str]:
    data = resume_data or {}
    combined = list(data.get("technical_skills") or []) + list(data.get("programming_languages") or [])
    seen: set[str] = set()
    result: list[str] = []
    for skill in combined:
        key = str(skill).strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(str(skill).strip())
    return result


def _tokenize(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z0-9+#.']+", text or "")]


def _heuristic_answer_metrics(question: str, answer: str, resume_data: dict[str, Any] | None) -> dict[str, Any]:
    """Deterministic content-only scoring used for offline mode / missing AI fields."""
    text = sanitize_text(answer or "").strip()
    lower = text.lower()
    words = _tokenize(text)
    word_count = len(words)
    is_dont_know = (not text) or lower in _DONT_KNOW or any(lower.startswith(p) for p in ("i don't know", "i dont know", "i am not sure", "i'm not sure"))

    if is_dont_know:
        zero = 12 if not text else 20
        return {
            "score": zero,
            "relevance": zero,
            "problem_solving": zero,
            "communication": zero if not text else 30,
            "technical": zero,
            "resume": zero,
            "word_count": word_count,
            "matched_skills": [],
            "is_dont_know": True,
            "has_structure": False,
            "has_example": False,
        }

    q_tokens = {t for t in _tokenize(question) if len(t) > 2 and t not in _STOPWORDS}
    answer_tokens = {w for w in words if len(w) > 2} - _STOPWORDS
    overlap = len(q_tokens & answer_tokens)

    resume_skills = _skills(resume_data)
    matched_skills = [s for s in resume_skills if s.lower() in lower]
    resume_tokens: set[str] = set()
    for skill in resume_skills:
        resume_tokens.update(t for t in _tokenize(skill) if len(t) > 1)
    resume_overlap = len(resume_tokens & answer_tokens)

    has_structure = any(m in lower for m in _STRUCTURE_MARKERS)
    structure_hits = sum(1 for m in _STRUCTURE_MARKERS if m in lower)
    has_numbers = bool(re.search(r"\b\d+(\.\d+)?\s*(%|ms|seconds|users|rows|records|percent|x|gb|mb|k)?\b", lower))
    has_example = has_numbers or any(m in lower for m in _EXAMPLE_MARKERS)

    # Sub-scores (0-100), content-only
    relevance = clamp_score(30 + min(40, overlap * 10) + min(25, word_count * 0.5))
    technical = clamp_score(28 + min(32, len(matched_skills) * 8) + min(25, word_count * 0.35) + (10 if has_example else 0))
    problem_solving = clamp_score(32 + min(30, structure_hits * 10) + (14 if has_example else 0) + min(18, word_count * 0.25))
    communication = clamp_score(28 + min(48, word_count * 0.55) + (10 if has_structure else 0) + (8 if 2 <= len(re.findall(r"[.!?]", text)) <= 8 else 0))
    resume_knowledge = clamp_score(35 + min(35, resume_overlap * 8) + min(18, len(matched_skills) * 7) + (10 if has_example else 0))

    score = clamp_score(
        relevance * 0.30 + technical * 0.25 + problem_solving * 0.20 + communication * 0.15 + resume_knowledge * 0.10
    )
    if word_count < 4:
        score = min(score, 28)
        relevance = min(relevance, 30)

    return {
        "score": score,
        "relevance": relevance,
        "problem_solving": problem_solving,
        "communication": communication,
        "technical": technical,
        "resume": resume_knowledge,
        "word_count": word_count,
        "matched_skills": matched_skills,
        "is_dont_know": False,
        "has_structure": has_structure,
        "has_example": has_example,
    }


def _heuristic_feedback_entry(pair: dict[str, str], resume_data: dict[str, Any] | None) -> dict[str, Any]:
    question = pair.get("question", "")
    answer = pair.get("answer", "")
    m = _heuristic_answer_metrics(question, answer, resume_data)
    score = m["score"]

    if m["is_dont_know"] and m["word_count"] == 0:
        evaluation = "No answer was recorded for this question."
        improvement = "Attempt an answer, even if partial: restate the question, share what you know, and explain how you would find the rest."
    elif m["is_dont_know"]:
        evaluation = "The question was not answered substantively. Saying you don't know is honest, but it leaves the interviewer without evidence of your reasoning."
        improvement = "Instead of stopping at 'I don't know', explain what you do know about the topic and how you would research or approach it."
    elif score >= 75:
        extra = " using relevant skills from your resume" if m["matched_skills"] else ""
        evaluation = f"Strong, relevant answer with good depth{extra}. The response addressed the question directly."
        improvement = "Keep this level of detail and add a measurable outcome or trade-off to make the example even more convincing."
    elif score >= 55:
        evaluation = "Relevant answer that covers the main idea, though it could be more specific or better structured."
        improvement = "Use a clear structure: give your direct answer first, then a concrete example from your experience, then the result or trade-off."
    else:
        evaluation = "The answer was brief or vague and only partially addressed the question."
        improvement = "Expand your answer with a concrete example from one of your projects, the technologies involved, and what you learned."

    return {
        "question": question,
        "answer": answer or "(no answer given)",
        "score": score,
        "evaluation": evaluation,
        "suggested_improvement": improvement,
    }


def _aggregate_metrics(qa_pairs: list[dict[str, str]], resume_data: dict[str, Any] | None) -> dict[str, Any]:
    metrics = [_heuristic_answer_metrics(p.get("question", ""), p.get("answer", ""), resume_data) for p in qa_pairs]
    if not metrics:
        return {k: 0 for k in ("technical_knowledge", "answer_relevance", "problem_solving", "communication", "resume_knowledge")}

    def avg(key: str) -> float:
        return sum(m[key] for m in metrics) / len(metrics)

    return {
        "technical_knowledge": clamp_score(avg("technical")),
        "answer_relevance": clamp_score(avg("relevance")),
        "problem_solving": clamp_score(avg("problem_solving")),
        "communication": clamp_score(avg("communication")),
        "resume_knowledge": clamp_score(avg("resume")),
        "metrics": metrics,
    }


def _overall_from_categories(scores: dict[str, int]) -> int:
    return clamp_score(
        scores["technical_knowledge"] * 0.25
        + scores["answer_relevance"] * 0.25
        + scores["problem_solving"] * 0.20
        + scores["communication"] * 0.15
        + scores["resume_knowledge"] * 0.15
    )


# ---------------------------------------------------------------------------
# Heuristic (offline demo) report
# ---------------------------------------------------------------------------
def build_heuristic_report(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    qa_pairs: list[dict[str, str]],
    candidate_name: str | None = None,
) -> dict[str, Any]:
    agg = _aggregate_metrics(qa_pairs, resume_data)
    feedback = [_heuristic_feedback_entry(pair, resume_data) for pair in qa_pairs]
    sorted_scores = sorted(feedback, key=lambda f: f["score"], reverse=True)
    avg_score = sum(f["score"] for f in feedback) / max(1, len(feedback))

    matched_skills: list[str] = []
    for m in agg.get("metrics", []):
        for s in m.get("matched_skills", []):
            if s not in matched_skills:
                matched_skills.append(s)

    # Strengths
    strengths: list[str] = []
    if avg_score >= 65:
        strengths.append(f"Solid overall understanding of {role} fundamentals across the answered questions.")
    top = sorted_scores[0] if sorted_scores else None
    if top and top["score"] >= 50:
        strengths.append(
            f"Handled \"{truncate_text(top['question'], 70)}\" relatively well with a relevant, on-topic answer."
        )
    if matched_skills:
        strengths.append(f"Connected your answers to skills listed on your resume ({', '.join(matched_skills[:4])}).")
    if any(m.get("word_count", 0) >= 25 for m in agg.get("metrics", [])):
        strengths.append("Provided detailed spoken answers rather than one-line responses.")
    strengths.append("Completed the interview and engaged professionally with every question asked.")
    strengths = _clean_list(strengths, 5)

    # Improvements
    improvements: list[str] = []
    low = sorted_scores[-1] if sorted_scores else None
    if low:
        improvements.append(
            f"Strengthen your answer to \"{truncate_text(low['question'], 70)}\": {low['suggested_improvement']}"
        )
    if any(m.get("is_dont_know") for m in agg.get("metrics", [])):
        improvements.append(
            "Prepare a strategy for unfamiliar questions — explain what you do know and how you would find the answer instead of stopping at 'I don't know'."
        )
    if agg.get("problem_solving", 0) < 70:
        improvements.append("Structure problem-solving answers step by step: clarify constraints, outline options, then explain the trade-offs and outcome.")
    if agg.get("technical_knowledge", 0) < 70:
        improvements.append("Add more technical depth — name the specific tools, patterns or design decisions behind your examples.")
    if avg_score >= 60 and len(improvements) < 3:
        improvements.append("Quantify the impact of your examples with numbers or measurable outcomes wherever possible.")
    improvements.append("Keep answers focused: lead with the key point, then support it with one strong example.")
    improvements = _clean_list(improvements, 5)

    # Recommendations
    top_resume_skill = (_skills(resume_data) or ["the core tools of the role"])[0]
    recommendations = [
        f"Revise core {role} concepts and practise explaining each one aloud in under two minutes.",
        f"Build or polish a hands-on example using {top_resume_skill} so you can discuss design decisions confidently.",
        "Prepare 3-4 STAR-format stories from your resume projects that you can adapt to scenario and behavioural questions.",
        "Do two more timed mock interviews and review the question-wise feedback after each attempt.",
        "Practise answering 'I don't know' gracefully: state what you know and how you would investigate.",
    ]
    recommendations = _clean_list(recommendations, 5)

    categories = {
        "technical_knowledge": agg["technical_knowledge"],
        "answer_relevance": agg["answer_relevance"],
        "problem_solving": agg["problem_solving"],
        "communication": agg["communication"],
        "resume_knowledge": agg["resume_knowledge"],
    }
    overall = _overall_from_categories(categories)
    candidate = candidate_name or (resume_data or {}).get("name") or "Candidate"
    strongest = next((k for k, v in sorted(categories.items(), key=lambda kv: kv[1], reverse=True)), "technical_knowledge")
    weakest = next((k for k, v in sorted(categories.items(), key=lambda kv: kv[1])), "technical_knowledge")
    strongest_label = CATEGORY_LABELS.get(strongest, strongest)
    weakest_label = CATEGORY_LABELS.get(weakest, weakest)
    summary = (
        f"{candidate} completed a practice interview for the {role} role, answering {len(qa_pairs)} "
        f"question{'s' if len(qa_pairs) != 1 else ''} with an overall score of {overall}/100. "
        f"The strongest area was {strongest_label} ({categories[strongest]}/100), while {weakest_label} "
        f"({categories[weakest]}/100) is the clearest area to develop next. "
        "Review the question-wise feedback, practise structured answers with concrete examples, "
        "and use the recommended learning topics to prepare for the next attempt."
    )
    if strengths:
        summary += f" One highlight: {truncate_text(strengths[0], 140)}"

    return {
        "overall_score": overall,
        **categories,
        "summary": summary,
        "strengths": strengths,
        "improvements": improvements,
        "recommendations": recommendations,
        "question_feedback": feedback,
        "metadata": {
            "candidate_name": candidate,
            "role": role,
            "num_questions": len(qa_pairs),
            "generated_at": now_utc_iso(),
            "demo_mode": True,
        },
    }


# ---------------------------------------------------------------------------
# Normalisation of AI-generated report
# ---------------------------------------------------------------------------
def normalize_report(
    raw: dict[str, Any],
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    qa_pairs: list[dict[str, str]],
    candidate_name: str | None = None,
    demo_mode: bool = False,
) -> dict[str, Any]:
    heuristic = build_heuristic_report(role=role, resume_data=resume_data, qa_pairs=qa_pairs, candidate_name=candidate_name)
    agg = _aggregate_metrics(qa_pairs, resume_data)

    raw_feedback = raw.get("question_feedback")
    raw_feedback = raw_feedback if isinstance(raw_feedback, list) else []

    feedback: list[dict[str, Any]] = []
    for idx, pair in enumerate(qa_pairs):
        fallback = heuristic["question_feedback"][idx]
        match: dict[str, Any] | None = None
        if idx < len(raw_feedback) and isinstance(raw_feedback[idx], dict):
            match = raw_feedback[idx]
        else:
            for cand in raw_feedback:
                if isinstance(cand, dict) and str(cand.get("question", "")).strip().lower() == pair.get("question", "").strip().lower():
                    match = cand
                    break
        if match is None:
            feedback.append(fallback)
            continue
        evaluation = sanitize_text(str(match.get("evaluation") or "")).strip()
        improvement = sanitize_text(str(match.get("suggested_improvement") or "")).strip()
        feedback.append(
            {
                "question": pair.get("question", ""),
                "answer": pair.get("answer", "") or "(no answer given)",
                "score": clamp_score(match.get("score"), 0, 100, fallback["score"]),
                "evaluation": truncate_text(evaluation, 500) if evaluation else fallback["evaluation"],
                "suggested_improvement": truncate_text(improvement, 400) if improvement else fallback["suggested_improvement"],
            }
        )

    categories: dict[str, int] = {}
    for key in ("technical_knowledge", "answer_relevance", "problem_solving", "communication", "resume_knowledge"):
        default = agg.get(key, heuristic[key])
        categories[key] = clamp_score(raw.get(key), 0, 100, default)

    overall_default = _overall_from_categories(categories)
    overall = clamp_score(raw.get("overall_score"), 0, 100, overall_default)

    strengths = _clean_list(raw.get("strengths"), 6) or heuristic["strengths"]
    improvements = _clean_list(raw.get("improvements"), 6) or heuristic["improvements"]
    recommendations = _clean_list(raw.get("recommendations"), 6) or heuristic["recommendations"]
    summary = sanitize_text(str(raw.get("summary") or "")).strip()
    if not summary:
        summary = heuristic["summary"]
    summary = truncate_text(summary, 1000)

    return {
        "overall_score": overall,
        **categories,
        "summary": summary,
        "strengths": strengths,
        "improvements": improvements,
        "recommendations": recommendations,
        "question_feedback": feedback,
        "metadata": {
            "candidate_name": candidate_name or (resume_data or {}).get("name") or "Candidate",
            "role": role,
            "num_questions": len(qa_pairs),
            "generated_at": now_utc_iso(),
            "demo_mode": demo_mode,
        },
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def extract_qa_pairs(responses: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """Convert session-state responses into clean question/answer pairs."""
    pairs: list[dict[str, str]] = []
    for item in responses or []:
        if not isinstance(item, dict):
            continue
        question = sanitize_text(str(item.get("question") or "")).strip()
        answer = sanitize_text(str(item.get("answer") or "")).strip()
        if question:
            pairs.append({"question": question, "answer": answer})
    return pairs


def generate_final_report(
    *,
    role: str,
    resume_data: dict[str, Any] | None,
    responses: list[dict[str, Any]] | None,
    transcript_text: str | None = None,
    candidate_name: str | None = None,
    interview_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate the structured interview report (AI when configured, heuristic otherwise).

    Raises:
        EvaluationError: if there are no answered questions to evaluate.
        GroqServiceError: if the Groq API fails while generating the report.
    """
    qa_pairs = extract_qa_pairs(responses)
    answered = [p for p in qa_pairs if p.get("answer") and p["answer"] != "(no answer given)"]
    if not answered:
        raise EvaluationError("No answered questions were recorded, so a report cannot be generated.")

    config = interview_config if isinstance(interview_config, dict) else {}
    config_meta = {
        "interview_type": str(config.get("interview_type") or "Mixed"),
        "difficulty": str(config.get("difficulty") or "Intermediate"),
        "language": str(config.get("language") or "English"),
    }

    settings = get_settings()
    if not settings.groq_api_key:
        report = build_heuristic_report(
            role=role,
            resume_data=resume_data,
            qa_pairs=qa_pairs,
            candidate_name=candidate_name,
        )
        report["metadata"].update(config_meta)
        return report

    raw = chat_json(
        prompts.EVALUATION_SYSTEM,
        prompts.build_evaluation_user(
            role=role,
            resume_data=resume_data,
            qa_pairs=qa_pairs,
            transcript_text=transcript_text,
            interview_config=interview_config,
        ),
        temperature=0.2,
        max_tokens=4000,
    )
    report = normalize_report(
        raw,
        role=role,
        resume_data=resume_data,
        qa_pairs=qa_pairs,
        candidate_name=candidate_name,
        demo_mode=False,
    )
    report["metadata"].update(config_meta)
    return report


# ---------------------------------------------------------------------------
# Export helpers
# ---------------------------------------------------------------------------
def report_to_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False)


def report_to_markdown(report: dict[str, Any]) -> str:
    meta = report.get("metadata") or {}
    lines: list[str] = [
        "# AI Interviewer — Interview Performance Report",
        "",
        f"- **Candidate:** {meta.get('candidate_name', 'Candidate')}",
        f"- **Target Role:** {meta.get('role', '')}",
        f"- **Questions Evaluated:** {meta.get('num_questions', len(report.get('question_feedback', [])))}",
        f"- **Generated:** {meta.get('generated_at', '')}",
        f"- **Interview Format:** {meta.get('interview_type', 'Mixed')} · {meta.get('difficulty', 'Intermediate')} · {meta.get('language', 'English')}",
        f"- **Overall Score:** **{report.get('overall_score', 0)} / 100**",
        "",
        "## Final AI Summary",
        "",
        str(report.get("summary") or "No summary was generated."),
        "",
        "## Category-wise Evaluation",
        "",
        "| Category | Score |",
        "|---|---|",
    ]
    for key, label in CATEGORY_LABELS.items():
        lines.append(f"| {label} | {report.get(key, 0)} / 100 |")

    lines.extend(["", "## Strengths", ""])
    lines.extend(f"- {item}" for item in report.get("strengths", []))
    lines.extend(["", "## Areas of Improvement", ""])
    lines.extend(f"- {item}" for item in report.get("improvements", []))
    lines.extend(["", "## Recommended Learning Topics", ""])
    lines.extend(f"- {item}" for item in report.get("recommendations", []))

    lines.extend(["", "## Question-wise Feedback", ""])
    for idx, fb in enumerate(report.get("question_feedback", []), start=1):
        lines.extend(
            [
                f"### Question {idx}",
                "",
                f"**Question:** {fb.get('question', '')}",
                "",
                f"**Candidate's Answer:** {fb.get('answer', '')}",
                "",
                f"**Score:** {fb.get('score', 0)} / 100",
                "",
                f"**Evaluation:** {fb.get('evaluation', '')}",
                "",
                f"**Suggested Improvement:** {fb.get('suggested_improvement', '')}",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "> Scores are indicative AI-generated / heuristic assessments of this practice interview, not objective "
            "measurements of employability. Feedback evaluates answer content only — never personality, confidence or appearance.",
            "",
        ]
    )
    return "\n".join(lines)


__all__ = [
    "CATEGORY_LABELS",
    "EvaluationError",
    "GroqServiceError",
    "SCORE_KEYS",
    "build_heuristic_report",
    "extract_qa_pairs",
    "generate_final_report",
    "normalize_report",
    "report_to_json",
    "report_to_markdown",
]

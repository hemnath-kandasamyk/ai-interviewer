"""Unit tests and end-to-end AppTest smoke tests for AI Interviewer.

All tests run in offline demo mode (no API keys, no network calls).
Run from the project root:

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Force offline demo mode for the entire test-suite (must happen before app import)
os.environ["GROQ_API_KEY"] = ""
os.environ["BEYOND_API_KEY"] = ""
os.environ["INTERVIEW_QUESTION_COUNT"] = "3"
os.environ["INTERVIEW_MAX_DURATION_MINUTES"] = "20"


def make_sample_pdf(text: str) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_textbox(pymupdf.Rect(48, 48, 548, 800), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


SAMPLE_RESUME_TEXT = """JANE DOE
jane.doe@example.com | +1 555 123 4567
SUMMARY
Backend developer with Python and SQL experience building reliable web services.
SKILLS
Python, SQL, PostgreSQL, Docker, AWS, REST API
EDUCATION
B.Tech in Computer Science, State University
PROJECTS
Budget Tracker - Built a web app with Python and PostgreSQL for tracking expenses.
EXPERIENCE
Software Engineering Intern at Acme Corp
"""


class ValidatorTests(unittest.TestCase):
    def test_resume_validation(self):
        from utils.validators import validate_resume_file

        pdf = make_sample_pdf("Hello world resume")
        ok, err = validate_resume_file("resume.pdf", pdf, 5)
        self.assertTrue(ok, err)

        ok, err = validate_resume_file("resume.docx", pdf, 5)
        self.assertFalse(ok)
        self.assertIn("PDF", err)

        ok, err = validate_resume_file("resume.pdf", b"", 5)
        self.assertFalse(ok)

        ok, err = validate_resume_file("resume.pdf", b"not a pdf at all", 5)
        self.assertFalse(ok)
        self.assertIn("not a valid PDF", err)

        ok, err = validate_resume_file("resume.pdf", b"%PDF-" + b"0" * (6 * 1024 * 1024), 5)
        self.assertFalse(ok)
        self.assertIn("too large", err)

    def test_role_validation(self):
        from utils.validators import validate_role

        self.assertTrue(validate_role("Java Developer")[0])
        self.assertTrue(validate_role("AI/ML Engineer")[0])
        self.assertTrue(validate_role("Custom C++ Developer")[0])
        self.assertFalse(validate_role("")[0])
        self.assertFalse(validate_role("   ")[0])
        self.assertFalse(validate_role("x")[0])
        self.assertFalse(validate_role("a" * 120)[0])
        self.assertFalse(validate_role("<script>alert(1)</script>")[0])

    def test_clamp_score(self):
        from utils.validators import clamp_score

        self.assertEqual(clamp_score(105), 100)
        self.assertEqual(clamp_score(-5), 0)
        self.assertEqual(clamp_score("82.6"), 83)
        self.assertEqual(clamp_score(None, default=40), 40)
        self.assertEqual(clamp_score("abc", default=7), 7)
        self.assertEqual(clamp_score(9, 0, 10), 9)


class ResumeParserTests(unittest.TestCase):
    def test_extract_text_from_pdf(self):
        from services.resume_parser import extract_text_from_pdf

        pdf = make_sample_pdf(SAMPLE_RESUME_TEXT)
        text = extract_text_from_pdf(pdf)
        self.assertIn("JANE DOE", text)
        self.assertIn("Python", text)

    def test_invalid_and_empty_pdfs(self):
        from services.resume_parser import ResumeParseError, extract_text_from_pdf

        with self.assertRaises(ResumeParseError):
            extract_text_from_pdf(b"definitely not a pdf")

        with self.assertRaises(ResumeParseError):
            extract_text_from_pdf(b"")

        blank = make_sample_pdf("")
        with self.assertRaises(ResumeParseError):
            extract_text_from_pdf(blank)

    def test_heuristic_resume_data(self):
        from services.resume_parser import heuristic_resume_data

        data = heuristic_resume_data(SAMPLE_RESUME_TEXT)
        self.assertEqual(data["name"], "Jane Doe")
        self.assertEqual(data["email"], "jane.doe@example.com")
        self.assertIn("Python", data["technical_skills"])
        self.assertIn("Python", data["programming_languages"])
        self.assertIn("PostgreSQL", data["technical_skills"])
        self.assertTrue(data["summary"])
        self.assertTrue(any("Budget Tracker" in p["title"] for p in data["projects"]))
        self.assertEqual(data["projects"][0]["title"], "Budget Tracker")
        self.assertIn("Budget Tracker", data["projects"][0]["description"])
        self.assertTrue(data["projects"][0]["technologies"])
        self.assertTrue(any("B.Tech" in e for e in data["education"]))
        self.assertTrue(data["work_experience"])
        self.assertEqual(data["work_experience"][0]["role"], "Software Engineering Intern")
        self.assertEqual(data["work_experience"][0]["company"], "Acme Corp")

    def test_normalize_resume_data(self):
        from services.resume_parser import normalize_resume_data

        raw = {
            "name": "",
            "technical_skills": "Python; Docker",
            "projects": ["Built an app", {"title": "Shop", "description": "E-commerce site", "technologies": ["React", "Node.js"]}],
            "work_experience": "Intern",
        }
        data = normalize_resume_data(raw, "John Smith\nPython developer")
        self.assertEqual(data["name"], "John Smith")
        self.assertEqual(data["technical_skills"], ["Python", "Docker"])
        self.assertEqual(len(data["projects"]), 2)
        self.assertEqual(data["projects"][1]["technologies"], ["React", "Node.js"])
        for key in ("education", "certifications", "strengths", "keywords", "programming_languages", "summary"):
            self.assertIn(key, data)


class HelperTests(unittest.TestCase):
    def test_parse_json_response(self):
        from utils.helpers import parse_json_response

        self.assertEqual(parse_json_response('{"a": 1}'), {"a": 1})
        self.assertEqual(parse_json_response('```json\n{"a": 2}\n```'), {"a": 2})
        self.assertEqual(parse_json_response('Here you go: {"a": 3} — thanks'), {"a": 3})
        with self.assertRaises(ValueError):
            parse_json_response("no json here")
        with self.assertRaises(ValueError):
            parse_json_response("[1, 2, 3]")
        with self.assertRaises(ValueError):
            parse_json_response("")

    def test_pair_transcript_to_qa(self):
        from utils.helpers import format_transcript, pair_transcript_to_qa

        messages = [
            {"sender": "ai", "message": "Hello and welcome!"},
            {"sender": "ai", "message": "Tell me about yourself."},
            {"sender": "user", "message": "I am a Python developer."},
            {"sender": "ai", "message": "What is a tuple?"},
            {"sender": "user", "message": "An immutable sequence."},
            {"sender": "user", "message": "It is ordered too."},
            {"sender": "ai", "message": "Thanks, goodbye!"},
        ]
        pairs = pair_transcript_to_qa(messages)
        self.assertEqual(len(pairs), 2)
        self.assertIn("Tell me about yourself", pairs[0]["question"])
        self.assertEqual(pairs[0]["answer"], "I am a Python developer.")
        self.assertEqual(pairs[1]["question"], "What is a tuple?")
        self.assertIn("immutable sequence", pairs[1]["answer"])
        self.assertIn("Interviewer:", format_transcript(messages))
        self.assertEqual(pair_transcript_to_qa([]), [])

    def test_inline_html_flattens_markdown_breaking_fragments(self):
        from utils.helpers import inline_html

        fragment = """
        <div class="card">
          <div class="row">
            <span>Hello</span>
          </div>

          <p>World</p>
        </div>
        """
        flat = inline_html(fragment)
        self.assertNotIn("\n", flat)
        self.assertFalse(flat.startswith(" "))
        self.assertIn('<div class="card">', flat)
        self.assertIn("<span>Hello</span>", flat)
        self.assertIn("<p>World</p>", flat)
        self.assertEqual(inline_html(""), "")
        self.assertEqual(inline_html(None), "")

    def test_dashboard_html_fragments_are_single_line(self):
        from components.result_dashboard import _list_card, _score_ring

        ring = _score_ring(71)
        self.assertNotIn("\n", ring)
        self.assertTrue(ring.startswith('<div class="ring">'))
        self.assertIn(">71<", ring)
        card = _list_card("Strengths", "✅", ["Clear explanations", "Good use of examples"], "list-good")
        self.assertNotIn("\n", card)
        self.assertTrue(card.startswith('<div class="card'))
        self.assertEqual(card.count("<li>"), 2)

    def test_truncate_and_duration(self):
        from utils.helpers import format_duration, strip_leading_question_number, truncate_text

        self.assertEqual(truncate_text("hello   world", 50), "hello world")
        self.assertTrue(truncate_text("a" * 100, 10).endswith("…"))
        self.assertEqual(format_duration(125), "02:05")
        self.assertEqual(format_duration(None), "00:00")
        self.assertEqual(strip_leading_question_number("Q1: What is Python?"), "What is Python?")
        self.assertEqual(strip_leading_question_number("2. Explain SQL joins."), "Explain SQL joins.")


class GroqDemoModeTests(unittest.TestCase):
    def test_analyze_resume_demo(self):
        from services.groq_service import analyze_resume

        data = analyze_resume(SAMPLE_RESUME_TEXT)
        self.assertTrue(data["demo_mode"])
        self.assertEqual(data["name"], "Jane Doe")

    def test_generate_interview_plan_demo(self):
        from services.groq_service import generate_interview_plan
        from services.resume_parser import heuristic_resume_data

        resume = heuristic_resume_data(SAMPLE_RESUME_TEXT)
        role = "Python Developer"
        plan = generate_interview_plan(resume, role, 10)
        self.assertTrue(plan["demo_mode"])
        self.assertTrue(plan["greeting"])
        self.assertEqual(len(plan["questions"]), 10)
        self.assertEqual(plan["questions"][0]["category"], "Introduction")
        categories = {q["category"] for q in plan["questions"]}
        for expected in ("Introduction", "Technical", "Resume-Based", "Project-Based", "Scenario-Based", "Problem-Solving"):
            self.assertIn(expected, categories)
        self.assertEqual(len({q["question"] for q in plan["questions"]}), 10)
        self.assertTrue(all(role in q["question"] or role in plan["greeting"] or q["question"] for q in plan["questions"]))

    def test_generate_interview_plan_handles_short_plan(self):
        from services.groq_service import generate_interview_plan

        plan = generate_interview_plan({"technical_skills": []}, "Data Analyst", 15)
        self.assertEqual(len(plan["questions"]), 15)

    def test_analyze_answer_demo(self):
        from services.groq_service import analyze_answer_and_next

        bad = analyze_answer_and_next(
            role="Java Developer",
            resume_data={"technical_skills": ["Java"]},
            question="Explain interfaces in Java.",
            answer="I don't know",
            asked_questions=[],
            asked_count=1,
            question_limit=10,
        )
        self.assertLessEqual(bad["answer_score"], 3)
        self.assertFalse(bad["follow_up_needed"])
        self.assertIsNone(bad["follow_up_question"])
        self.assertTrue(bad["acknowledgment"])

        good_answer = (
            "First, I would clarify the requirements and constraints. For example, in my project I built a REST API "
            "using Python and SQL, and I reduced response time by 40% by adding caching. Because I measured the "
            "bottleneck first, the trade-off was worth it and the service handled twice the traffic."
        )
        good = analyze_answer_and_next(
            role="Python Developer",
            resume_data={"technical_skills": ["Python", "SQL"]},
            question="How would you improve the performance of a slow REST API?",
            answer=good_answer,
            asked_questions=[],
            asked_count=1,
            question_limit=10,
        )
        self.assertGreaterEqual(good["answer_score"], 7)
        self.assertFalse(good["follow_up_needed"])

        vague = analyze_answer_and_next(
            role="Python Developer",
            resume_data={"technical_skills": ["Python"]},
            question="How would you improve the performance of a slow REST API?",
            answer="I would probably look at it and fix the slow parts somehow.",
            asked_questions=[],
            asked_count=2,
            question_limit=10,
        )
        self.assertTrue(vague["follow_up_needed"])
        self.assertTrue(vague["follow_up_question"])

    def test_next_question_demo(self):
        from services.groq_service import generate_next_question

        asked = [{"question": "How would you improve the performance of a slow REST API? Please share another example from your experience."}]
        nxt = generate_next_question("Backend Developer", {}, asked)
        self.assertTrue(nxt["question"])
        self.assertNotEqual(nxt["question"].strip().lower(), asked[0]["question"].strip().lower())

    def test_speech_fallbacks_without_key(self):
        from services.speech_service import SpeechToTextError, synthesize_speech, transcribe_audio

        self.assertIsNone(synthesize_speech("Hello candidate"))
        with self.assertRaises(SpeechToTextError):
            transcribe_audio(b"\x00" * 2048, "answer.wav")

    def test_tts_config_failure_enters_cooldown(self):
        from services import speech_service

        class FakeTtsError(Exception):
            status_code = 400

        try:
            speech_service.reset_tts_cache()
            self.assertEqual(speech_service.tts_fallback_reason(), "")

            # A configuration error (e.g. Orpheus terms not accepted) pauses TTS attempts
            speech_service._remember_tts_failure(FakeTtsError("model_terms_required: requires terms acceptance"))
            reason = speech_service.tts_fallback_reason()
            self.assertIn("terms acceptance", reason)

            # Non-configuration (transient) errors do not pause TTS for the whole session
            speech_service.reset_tts_cache()
            transient = FakeTtsError("temporary upstream timeout")
            transient.status_code = 500
            speech_service._remember_tts_failure(transient)
            self.assertEqual(speech_service.tts_fallback_reason(), "")
        finally:
            speech_service.reset_tts_cache()


class EvaluationServiceTests(unittest.TestCase):
    def setUp(self):
        self.resume = {
            "name": "Jane Doe",
            "technical_skills": ["Python", "SQL", "Docker"],
            "programming_languages": ["Python"],
            "projects": [{"title": "Budget Tracker"}],
            "education": ["B.Tech in Computer Science"],
        }
        self.responses = [
            {
                "question": "Tell me about yourself.",
                "answer": "First, I am a Python developer with two years of experience. For example, in my project I built a REST API using Python and SQL that served 5000 users.",
            },
            {
                "question": "What is the difference between a list and a tuple in Python?",
                "answer": "A list is mutable and a tuple is immutable. Because tuples cannot change, they are useful for fixed data and can be faster and hashable.",
            },
            {
                "question": "Explain how you would debug a slow SQL query.",
                "answer": "I don't know",
            },
        ]

    def test_heuristic_report_structure_and_ranges(self):
        from services.evaluation_service import (
            CATEGORY_LABELS,
            generate_final_report,
            report_to_json,
            report_to_markdown,
        )

        report = generate_final_report(role="Python Developer", resume_data=self.resume, responses=self.responses)
        self.assertTrue(report["metadata"]["demo_mode"])
        self.assertEqual(report["metadata"]["role"], "Python Developer")
        self.assertEqual(report["metadata"]["candidate_name"], "Jane Doe")
        for key in ("overall_score", "technical_knowledge", "answer_relevance", "problem_solving", "communication", "resume_knowledge"):
            self.assertIsInstance(report[key], int)
            self.assertGreaterEqual(report[key], 0)
            self.assertLessEqual(report[key], 100)
        self.assertEqual(len(report["question_feedback"]), 3)
        self.assertGreaterEqual(len(report["strengths"]), 3)
        self.assertGreaterEqual(len(report["improvements"]), 3)
        self.assertGreaterEqual(len(report["recommendations"]), 3)
        self.assertLess(report["question_feedback"][2]["score"], report["question_feedback"][0]["score"])
        for fb in report["question_feedback"]:
            for key in ("question", "answer", "score", "evaluation", "suggested_improvement"):
                self.assertIn(key, fb)
            self.assertGreaterEqual(fb["score"], 0)
            self.assertLessEqual(fb["score"], 100)

        md = report_to_markdown(report)
        self.assertIn("Overall Score", md)
        self.assertIn("Question-wise Feedback", md)
        for label in CATEGORY_LABELS.values():
            self.assertIn(label, md)
        parsed = json.loads(report_to_json(report))
        self.assertEqual(parsed["overall_score"], report["overall_score"])

    def test_no_answers_raises(self):
        from services.evaluation_service import EvaluationError, generate_final_report

        with self.assertRaises(EvaluationError):
            generate_final_report(role="Python Developer", resume_data=self.resume, responses=[])

    def test_normalize_partial_ai_report(self):
        from services.evaluation_service import normalize_report

        qa = [{"question": "Q1", "answer": "A1"}, {"question": "Q2", "answer": "A2"}]
        raw = {
            "overall_score": 150,
            "technical_knowledge": "88.4",
            "strengths": ["Good depth"],
            "recommendations": "Practise more",
            "question_feedback": [{"question": "Q1", "answer": "A1", "score": 91, "evaluation": "Nice", "suggested_improvement": "More examples"}],
        }
        report = normalize_report(raw, role="Backend Developer", resume_data=self.resume, qa_pairs=qa)
        self.assertEqual(report["overall_score"], 100)
        self.assertEqual(report["technical_knowledge"], 88)
        self.assertEqual(len(report["question_feedback"]), 2)
        self.assertEqual(report["question_feedback"][0]["evaluation"], "Nice")
        self.assertTrue(report["question_feedback"][1]["evaluation"])  # heuristic fallback filled
        self.assertEqual(report["strengths"], ["Good depth"])
        self.assertEqual(report["recommendations"], ["Practise more"])
        self.assertTrue(report["improvements"])
        self.assertFalse(report["metadata"]["demo_mode"])


class BeyondServiceTests(unittest.TestCase):
    def test_not_configured(self):
        from services.beyond_service import BeyondServiceError, create_interview_agent, is_configured

        self.assertFalse(is_configured())
        with self.assertRaises(BeyondServiceError):
            create_interview_agent(system_prompt="test", greeting="Hello")

    def test_embed_url(self):
        from services.beyond_service import get_agent_embed_url

        self.assertEqual(get_agent_embed_url("abc-123"), "https://bey.chat/abc-123")
        self.assertEqual(get_agent_embed_url("bad/<id>"), "https://bey.chat/badid")


class AppFlowTests(unittest.TestCase):
    """End-to-end UI smoke test using Streamlit's AppTest (offline demo mode)."""

    def test_full_interview_workflow(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        at.run()
        self.assertFalse(at.exception, msg=f"Landing page exception: {[e.message for e in at.exception]}")
        self.assertEqual(at.session_state["stage"], "UPLOAD_RESUME")

        # ---- Stage 1: upload a PDF resume -----------------------------------
        pdf = make_sample_pdf(SAMPLE_RESUME_TEXT)
        at.file_uploader(key="resume_uploader").set_value(("resume.pdf", pdf, "application/pdf")).run()
        self.assertFalse(at.exception, msg=f"Upload exception: {[e.message for e in at.exception]}")
        self.assertIsNotNone(at.session_state["resume_data"])
        self.assertEqual(at.session_state["resume_data"]["name"], "Jane Doe")
        self.assertTrue(at.session_state["resume_demo_mode"])

        at.button(key="continue_to_role").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["stage"], "SELECT_ROLE")

        # ---- Stage 2: choose role + start -----------------------------------
        at.selectbox(key="role_select").select("Python Developer").run()
        at.button(key="start_interview").click().run()
        self.assertFalse(at.exception, msg=f"Start exception: {[e.message for e in at.exception]}")
        self.assertEqual(at.session_state["stage"], "INTERVIEW")
        self.assertEqual(at.session_state["selected_role"], "Python Developer")
        self.assertFalse(at.session_state["consent_given"])

        # ---- Consent gate ----------------------------------------------------
        at.checkbox(key="consent_checkbox").check().run()
        at.button(key="begin_interview").click().run()
        self.assertFalse(at.exception, msg=f"Consent exception: {[e.message for e in at.exception]}")
        self.assertTrue(at.session_state["consent_given"])
        self.assertEqual(at.session_state["interview_status"], "in_progress")
        self.assertEqual(len(at.session_state["questions"]), 3)
        self.assertTrue(at.session_state["interview_demo_mode"])

        # ---- Answer all 3 questions with typed answers -----------------------
        detailed_answers = [
            "First, I am a Python developer with hands-on experience building REST APIs. For example, in my project "
            "I built a Budget Tracker using Python and PostgreSQL, and I reduced query time by 40% with indexing. "
            "Because I measured the bottleneck first, the trade-off was worth it for 5000 users.",
            "A list is mutable while a tuple is immutable. For example, in my project I used tuples as dictionary "
            "keys because they are hashable. The trade-off is that tuples cannot be modified, which prevents bugs.",
            "First, I would read the query execution plan to find the bottleneck. For example, in my project I added "
            "an index on the join column and query time dropped by 60%. Because I measured before and after, I could "
            "prove the improvement and weigh the write overhead trade-off.",
        ]
        for i in range(3):
            q = at.session_state["current_question"]
            qid = q["id"]
            at.text_area(key=f"answer_text_{qid}").set_value(detailed_answers[i]).run()
            at.button(key=f"submit_{qid}").click().run()
            self.assertFalse(at.exception, msg=f"Answer {i + 1} exception: {[e.message for e in at.exception]}")
            self.assertEqual(len(at.session_state["responses"]), i + 1)

        # After the 3rd answer the interview finishes and evaluation runs automatically
        self.assertEqual(at.session_state["stage"], "COMPLETED")
        self.assertEqual(at.session_state["interview_status"], "completed")
        report = at.session_state["final_report"]
        self.assertIsNotNone(report)
        self.assertEqual(report["metadata"]["role"], "Python Developer")
        self.assertEqual(report["metadata"]["num_questions"], 3)
        self.assertEqual(len(report["question_feedback"]), 3)
        for key in ("overall_score", "technical_knowledge", "answer_relevance", "problem_solving", "communication", "resume_knowledge"):
            self.assertGreaterEqual(report[key], 0)
            self.assertLessEqual(report[key], 100)
        self.assertEqual(report["overall_score"], at.session_state["final_report"]["overall_score"])

        # ---- Clear session from the sidebar ----------------------------------
        at.button(key="sidebar_clear_session").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["stage"], "UPLOAD_RESUME")
        self.assertIsNone(at.session_state["resume_data"])
        self.assertIsNone(at.session_state["final_report"])

    def test_clear_session_deletes_disposable_avatar_agent(self):
        from unittest.mock import patch

        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        at.run()
        at.session_state["avatar_agent_id"] = "agent_demo_123"
        at.session_state["avatar_embed_url"] = "https://bey.chat/agent_demo_123"
        with patch("services.beyond_service.delete_agent", return_value=True) as mocked_delete:
            at.button(key="sidebar_clear_session").click().run()
            self.assertFalse(at.exception)
            mocked_delete.assert_called_once_with("agent_demo_123")
        self.assertIsNone(at.session_state["avatar_agent_id"])
        self.assertIsNone(at.session_state["avatar_embed_url"])
        self.assertEqual(at.session_state["stage"], "UPLOAD_RESUME")

    def test_invalid_non_pdf_upload_rejected(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        at.run()
        at.file_uploader(key="resume_uploader").set_value(("resume.pdf", b"this is not a real pdf", "application/pdf")).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["resume_data"])
        self.assertTrue(any("not a valid PDF" in e.value for e in at.error))

    def test_empty_role_custom_is_rejected(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        at.run()
        pdf = make_sample_pdf(SAMPLE_RESUME_TEXT)
        at.file_uploader(key="resume_uploader").set_value(("resume.pdf", pdf, "application/pdf")).run()
        at.button(key="continue_to_role").click().run()
        at.selectbox(key="role_select").select("Other (enter custom role)").run()
        at.text_input(key="custom_role_input").set_value("   ").run()
        at.button(key="start_interview").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["stage"], "SELECT_ROLE")
        self.assertTrue(any(e.value for e in at.error))


if __name__ == "__main__":
    unittest.main()

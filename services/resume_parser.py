"""PDF resume extraction (PyMuPDF) and heuristic fallback parsing."""
from __future__ import annotations

import hashlib
import re
from typing import Any

from utils.helpers import truncate_text
from utils.validators import sanitize_text


class ResumeParseError(Exception):
    """Raised when a PDF resume cannot be read or contains no usable text."""


# ---------------------------------------------------------------------------
# Vocabulary used by the heuristic (offline / demo) parser
# ---------------------------------------------------------------------------
_SKILL_VOCAB = [
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Rust", "Kotlin", "Swift", "PHP", "Ruby",
    "Scala", "React Native", "React", "Angular", "Vue.js", "Next.js", "Redux", "HTML", "CSS", "Sass",
    "Tailwind CSS", "Bootstrap", "Node.js", "Express.js", "Django", "Flask", "FastAPI", "Spring Boot", "Spring",
    "Hibernate", ".NET", "REST API", "GraphQL", "SQL", "MySQL", "PostgreSQL", "MongoDB", "Redis", "Oracle",
    "SQLite", "Elasticsearch", "Firebase", "Docker", "Kubernetes", "AWS", "Azure", "Google Cloud", "Git",
    "GitHub Actions", "Jenkins", "CI/CD", "Linux", "Terraform", "Ansible", "Machine Learning", "Deep Learning",
    "NLP", "Computer Vision", "TensorFlow", "PyTorch", "scikit-learn", "Keras", "Pandas", "NumPy", "Matplotlib",
    "Seaborn", "Data Analysis", "Data Visualization", "Power BI", "Tableau", "Statistics", "A/B Testing", "ETL",
    "Airflow", "Spark", "Hadoop", "Kafka", "Microservices", "System Design", "OOP", "Data Structures",
    "Algorithms", "Unit Testing", "Agile", "Scrum", "Jira", "Figma", "Flutter", "Android", "iOS",
]

_PROGRAMMING_LANGUAGES = {
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Rust", "Kotlin", "Swift", "PHP", "Ruby",
    "Scala",
}

# Build one longest-first regex so "JavaScript" wins over "Java" and "C++" over "C#".
_SKILL_LOOKUP = {skill.lower(): skill for skill in _SKILL_VOCAB}
_SKILL_REGEX = re.compile(
    r"(?<![A-Za-z0-9+#.])(" + "|".join(re.escape(s) for s in sorted(_SKILL_VOCAB, key=len, reverse=True)) + r")(?![A-Za-z0-9+#])",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:(?:\+|00)\d{1,3}[\s\-.]?)?(?:\(?\d{2,4}\)?[\s\-.]?){2,4}\d{2,4}")
_DEGREE_RE = re.compile(
    r"\b(Bachelor|Master|B\.?\s?Tech|B\.?\s?E\.?|B\.?\s?Sc|M\.?\s?Sc|M\.?\s?Tech|MBA|BCA|MCA|B\.?\s?Com|M\.?\s?Com|"
    r"PhD|Doctorate|Diploma|Associate|Degree|University|College|Institute of Technology)\b",
    re.IGNORECASE,
)
_CERT_RE = re.compile(r"\b(certified|certification|certificate|AWS Certified|Azure|Google Cloud|Cisco|CCNA|PMP|Scrum Master)\b", re.IGNORECASE)

_SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "summary": re.compile(r"^(professional\s+)?(summary|profile|objective|about(\s+me)?|career\s+objective)\b[:\s]*$", re.I),
    "education": re.compile(r"^(education(\s+details|\s+qualifications)?|academic\s+background|qualifications)\b[:\s]*$", re.I),
    "skills": re.compile(r"^(technical\s+skills|skills(\s+&\s+technologies)?|core\s+competencies|technologies|tech\s+stack)\b[:\s]*$", re.I),
    "projects": re.compile(r"^(projects?|personal\s+projects|academic\s+projects|key\s+projects|selected\s+projects)\b[:\s]*$", re.I),
    "experience": re.compile(r"^(work\s+experience|professional\s+experience|experience|employment(\s+history)?|internships?|work\s+history)\b[:\s]*$", re.I),
    "certifications": re.compile(r"^(certifications?|licenses?\s*&\s*certifications?|courses?\s*&\s*certifications?)\b[:\s]*$", re.I),
    "achievements": re.compile(r"^(achievements?|awards?|honors?|accomplishments?|activities)\b[:\s]*$", re.I),
}


def resume_file_hash(data: bytes) -> str:
    """SHA-256 hash of the uploaded file bytes (used to avoid re-analysing the same file)."""
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# PDF text extraction
# ---------------------------------------------------------------------------
def extract_text_from_pdf(data: bytes) -> str:
    """Extract and clean text from an in-memory PDF using PyMuPDF.

    The file is processed purely in memory (no temporary files are written to disk).
    Raises ResumeParseError for invalid, encrypted, empty or scanned PDFs.
    """
    if not data:
        raise ResumeParseError("The uploaded file is empty. Please upload a valid PDF resume.")

    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise ResumeParseError("PyMuPDF is not installed. Run: pip install -r requirements.txt") from exc

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ResumeParseError("This file could not be opened as a valid PDF. Please upload another PDF.") from exc

    try:
        if doc.needs_pass:
            raise ResumeParseError("This PDF is password-protected. Please upload an unlocked copy of your resume.")
        if doc.page_count == 0:
            raise ResumeParseError("The PDF has no pages. Please upload a valid resume.")
        pages = [page.get_text("text") or "" for page in doc]
    except ResumeParseError:
        raise
    except Exception as exc:
        raise ResumeParseError("Something went wrong while reading this PDF. Please try another file.") from exc
    finally:
        try:
            doc.close()
        except Exception:
            pass

    text = sanitize_text("\n".join(pages))
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()

    if len(re.sub(r"\s+", "", text)) < 40:
        raise ResumeParseError(
            "No readable text was found in this PDF. Scanned or image-only resumes are not supported — "
            "please upload a text-based PDF."
        )

    return text


def inspect_pdf(data: bytes, preview_dpi: int = 96) -> dict[str, Any]:
    """Return page count and a PNG preview of the first page (in memory)."""
    if not data:
        raise ResumeParseError("The uploaded file is empty. Please upload a valid PDF resume.")
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise ResumeParseError("PyMuPDF is not installed. Run: pip install -r requirements.txt") from exc
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ResumeParseError("This file could not be opened as a valid PDF. Please upload another PDF.") from exc
    try:
        if doc.needs_pass:
            raise ResumeParseError("This PDF is password-protected. Please upload an unlocked copy of your resume.")
        if doc.page_count == 0:
            raise ResumeParseError("The PDF has no pages. Please upload a valid resume.")
        preview_png = b""
        try:
            scale = max(0.5, min(2.0, float(preview_dpi) / 72.0))
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            preview_png = pix.tobytes("png")
        except Exception:
            preview_png = b""
        return {"pages": int(doc.page_count), "preview_png": preview_png}
    finally:
        try:
            doc.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Heuristic resume parsing (used only in offline demo mode)
# ---------------------------------------------------------------------------
def _clean_heading(line: str) -> str:
    return re.sub(r"^[\s#*\-•·>]+", "", line).strip().rstrip(":").strip()


def _match_section_heading(line: str) -> str | None:
    cleaned = _clean_heading(line)
    if not cleaned or len(cleaned) > 45:
        return None
    for name, pattern in _SECTION_PATTERNS.items():
        if pattern.match(cleaned):
            return name
    return None


def _section_lines(lines: list[str], section: str) -> list[str]:
    """Return content lines that follow a section heading until the next heading."""
    collecting = False
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        heading = _match_section_heading(stripped)
        if heading == section and not collecting:
            collecting = True
            continue
        if collecting:
            if heading is not None:
                break
            if stripped:
                collected.append(re.sub(r"^[\-•*·]\s*", "", stripped))
            elif collected:
                # Blank line inside a section: keep going only briefly
                continue
    return collected


def _extract_skills(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in _SKILL_REGEX.finditer(text):
        canonical = _SKILL_LOOKUP.get(match.group(1).lower())
        if canonical and canonical.lower() not in seen:
            seen.add(canonical.lower())
            found.append(canonical)
    return found


def _guess_name(lines: list[str]) -> str:
    for line in lines[:8]:
        candidate = _clean_heading(line)
        if not candidate or len(candidate) > 48 or len(candidate) < 3:
            continue
        if _match_section_heading(candidate):
            continue
        if _EMAIL_RE.search(candidate) or _PHONE_RE.fullmatch(candidate.replace(" ", "")):
            continue
        if re.search(r"(resume|curriculum\s+vitae|\bcv\b|@|https?://|www\.|\d{4})", candidate, re.I):
            continue
        words = candidate.split()
        if 1 <= len(words) <= 5 and re.fullmatch(r"[A-Za-z][A-Za-z.'\- ]+", candidate):
            return candidate.title() if candidate.isupper() or candidate.islower() else candidate
    return "Candidate"


def _split_title_and_rest(cleaned: str, max_title: int = 70) -> tuple[str, str]:
    """Split 'Title - description' / 'Title: description' style resume lines."""
    for sep in (": ", " - ", " — ", " – ", " | "):
        if sep in cleaned:
            head, tail = cleaned.split(sep, 1)
            head, tail = head.strip(), tail.strip()
            if 2 <= len(head) <= max_title and len(tail) >= 8:
                return head, tail
    return "", cleaned


def _guess_projects(project_lines: list[str], full_text: str) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    lines = project_lines or [ln.strip() for ln in full_text.splitlines() if re.search(r"\b(project|built|developed|designed)\b", ln, re.I)]
    for line in lines:
        cleaned = re.sub(r"^[\-•*·\d.)\s]+", "", line).strip()
        if len(cleaned) < 12:
            continue
        title, _rest = _split_title_and_rest(cleaned, 70)
        projects.append(
            {
                "title": truncate_text(title or cleaned, 60),
                "description": truncate_text(cleaned, 240),
                "technologies": _extract_skills(cleaned),
            }
        )
        if len(projects) >= 5:
            break
    return projects


def _guess_experience(experience_lines: list[str], full_text: str) -> list[dict[str, str]]:
    lines = experience_lines or [
        ln.strip()
        for ln in full_text.splitlines()
        if re.search(r"\b(intern|engineer|developer|analyst|scientist|manager|associate|consultant)\b", ln, re.I)
    ]
    experience: list[dict[str, str]] = []
    for line in lines:
        cleaned = re.sub(r"^[\-•*·\d.)\s]+", "", line).strip()
        if len(cleaned) < 10:
            continue
        title, rest = _split_title_and_rest(cleaned, 80)
        role, company = "", ""
        if title:
            role = title
            # Short trailing text is treated as the company, long text as a description
            if len(rest) <= 80 and not rest.endswith("."):
                company = rest
        else:
            match = re.match(r"^(.{3,80}?)\s+(?:at|@)\s+(.{2,80})$", cleaned, re.I)
            if match:
                role, company = match.group(1).strip(), match.group(2).strip()
            else:
                role = cleaned
        experience.append(
            {
                "role": truncate_text(role, 80),
                "company": truncate_text(company, 80),
                "duration": "",
                "description": truncate_text(cleaned, 240),
            }
        )
        if len(experience) >= 5:
            break
    return experience


def heuristic_resume_data(resume_text: str) -> dict[str, Any]:
    """Best-effort rule-based resume extraction for offline demo mode.

    The output is normalised to the same schema as the Groq-powered extraction.
    """
    text = sanitize_text(resume_text)
    lines = [ln.rstrip() for ln in text.splitlines()]

    email_match = _EMAIL_RE.search(text)
    email = email_match.group(0) if email_match else ""
    phone = ""
    for line in lines[:20]:
        if _EMAIL_RE.search(line) and len(re.sub(r"\D", "", line)) < 10:
            continue
        digits = re.sub(r"\D", "", line)
        if 10 <= len(digits) <= 13 and len(line) < 30:
            candidate = line.strip()
            if re.fullmatch(r"[+\d\s().\-]+", candidate):
                phone = candidate
                break

    skills = _extract_skills(text)
    languages = [s for s in skills if s in _PROGRAMMING_LANGUAGES]

    education_lines = _section_lines(lines, "education")
    if not education_lines:
        education_lines = [ln.strip() for ln in lines if _DEGREE_RE.search(ln)][:5]

    summary_lines = _section_lines(lines, "summary")
    if summary_lines:
        summary = truncate_text(" ".join(summary_lines), 350)
    else:
        summary = truncate_text(re.sub(r"\s+", " ", text), 320)

    certifications_lines = _section_lines(lines, "certifications")
    if not certifications_lines:
        certifications_lines = [ln.strip() for ln in lines if _CERT_RE.search(ln)][:5]

    projects = _guess_projects(_section_lines(lines, "projects"), text)
    experience = _guess_experience(_section_lines(lines, "experience"), text)

    strengths: list[str] = []
    if skills:
        strengths.append(f"Hands-on exposure to {', '.join(skills[:3])}")
    if projects:
        strengths.append(f"Project experience: {truncate_text(projects[0]['title'], 60)}")
    if experience:
        strengths.append("Practical work or internship experience listed on the resume")
    if education_lines:
        strengths.append("Relevant academic background")

    data = {
        "name": _guess_name(lines),
        "email": email,
        "phone": phone,
        "summary": summary or "Resume extracted successfully.",
        "education": [truncate_text(ln, 200) for ln in education_lines[:5]],
        "technical_skills": skills,
        "programming_languages": languages,
        "projects": projects,
        "work_experience": experience,
        "certifications": [truncate_text(ln, 200) for ln in certifications_lines[:5]],
        "strengths": strengths[:5],
        "keywords": skills[:12],
    }
    return normalize_resume_data(data, resume_text)


# ---------------------------------------------------------------------------
# Normalisation (shared by AI and heuristic output)
# ---------------------------------------------------------------------------
def _to_str(value: Any, max_len: int = 300) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return truncate_text("; ".join(str(v) for v in value if v), max_len)
    return truncate_text(str(value), max_len)


def _to_str_list(value: Any, limit: int = 20, item_len: int = 200) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [part.strip() for part in re.split(r"[\n;•]", value) if part.strip()]
    elif isinstance(value, (list, tuple)):
        items = [x for x in value if x is not None]
    else:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            text = _to_str(item.get("name") or item.get("title") or item.get("description") or item, item_len)
        else:
            text = _to_str(item, item_len)
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _to_projects(value: Any) -> list[dict[str, Any]]:
    projects: list[dict[str, Any]] = []
    if not isinstance(value, (list, tuple)):
        return projects
    for item in value[:8]:
        if isinstance(item, dict):
            title = _to_str(item.get("title") or item.get("name"), 100)
            description = _to_str(item.get("description") or item.get("details"), 400)
            technologies = _to_str_list(item.get("technologies") or item.get("tech_stack") or item.get("skills"), 15, 40)
            if title or description:
                projects.append({"title": title or truncate_text(description, 60), "description": description, "technologies": technologies})
        elif isinstance(item, str) and item.strip():
            projects.append({"title": truncate_text(item, 60), "description": truncate_text(item, 300), "technologies": []})
    return projects


def _to_experience(value: Any) -> list[dict[str, str]]:
    experience: list[dict[str, str]] = []
    if not isinstance(value, (list, tuple)):
        return experience
    for item in value[:8]:
        if isinstance(item, dict):
            role = _to_str(item.get("role") or item.get("title") or item.get("position"), 100)
            company = _to_str(item.get("company") or item.get("organization") or item.get("employer"), 100)
            duration = _to_str(item.get("duration") or item.get("dates") or item.get("period"), 60)
            description = _to_str(item.get("description") or item.get("details") or item.get("responsibilities"), 400)
            if role or company or description:
                experience.append({"role": role or company, "company": company, "duration": duration, "description": description})
        elif isinstance(item, str) and item.strip():
            experience.append({"role": truncate_text(item, 80), "company": "", "duration": "", "description": truncate_text(item, 300)})
    return experience


def normalize_resume_data(raw: dict[str, Any] | None, resume_text: str = "") -> dict[str, Any]:
    """Coerce raw AI/heuristic output into the canonical resume schema."""
    raw = raw if isinstance(raw, dict) else {}
    lines = [ln.strip() for ln in (resume_text or "").splitlines() if ln.strip()]
    fallback_name = _guess_name(lines) if lines else "Candidate"

    technical_skills = _to_str_list(raw.get("technical_skills"), 30, 60)
    programming_languages = _to_str_list(raw.get("programming_languages"), 20, 40)

    data: dict[str, Any] = {
        "name": _to_str(raw.get("name"), 80) or fallback_name,
        "email": _to_str(raw.get("email"), 120),
        "phone": _to_str(raw.get("phone"), 40),
        "summary": _to_str(raw.get("summary"), 500),
        "education": _to_str_list(raw.get("education"), 10, 200),
        "technical_skills": technical_skills,
        "programming_languages": programming_languages,
        "projects": _to_projects(raw.get("projects")),
        "work_experience": _to_experience(raw.get("work_experience")),
        "certifications": _to_str_list(raw.get("certifications"), 10, 200),
        "strengths": _to_str_list(raw.get("strengths"), 10, 200),
        "keywords": _to_str_list(raw.get("keywords"), 15, 60),
    }
    return data

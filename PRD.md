# PRD.md
# AI Interviewer – Face-to-Face AI Interview Platform

**Version:** 1.0  
**Project Type:** AI-Powered Mock Interview Application  
**Frontend:** Streamlit  
**Programming Language:** Python  
**AI Model:** Groq API  
**AI Avatar:** Beyond API  
**Resume Format:** PDF Only

---

# 1. Product Overview

## 1.1 Introduction

AI Interviewer is an AI-powered mock interview application that simulates a real-world face-to-face job interview using a virtual AI interviewer.

Users upload their resumes, select their desired job roles, and participate in an interactive interview with an AI avatar.

The AI interviewer generates personalized questions based on the candidate's resume and selected job role.

After completing the interview, the application evaluates the candidate's responses and generates a detailed performance report.

## 1.2 Problem Statement

Students and job seekers often lack opportunities to practice realistic interviews.

Traditional interview preparation platforms primarily provide predefined questions and text-based interactions.

Candidates need a platform that provides personalized interview experiences and meaningful feedback.

## 1.3 Proposed Solution

Build a simple Streamlit application that:

1. Accepts a candidate's PDF resume.
2. Extracts relevant candidate information.
3. Asks the candidate to enter their desired job role.
4. Starts a face-to-face interview with an AI avatar.
5. Generates personalized interview questions.
6. Listens to and processes candidate responses.
7. Evaluates the interview.
8. Displays the final interview performance report.

---

# 2. Project Scope

The application contains ONLY four major stages.

| Stage | Description |
|---|---|
| 1. Resume Upload | Upload and analyze PDF resume |
| 2. Role Selection | Enter the desired job role |
| 3. AI Interview | Conduct a face-to-face interview |
| 4. Interview Result | Display performance evaluation |

### Out of Scope

The initial version will NOT include:

- User registration and login.
- Admin dashboard.
- User profile management.
- Interview history dashboard.
- Multiple application modules.
- Payment integration.
- Social features.
- Separate learning management system.

The goal is to build a focused, functional AI interview application.

---

# 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | Streamlit |
| Application Logic | Python |
| LLM Integration | Groq API |
| Virtual Interviewer | Beyond API |
| Resume Extraction | PyMuPDF |
| Voice Input | Compatible Speech-to-Text service |
| Voice Output | Beyond API supported capabilities |
| Configuration | python-dotenv |
| Session Management | Streamlit Session State |

MongoDB is not mandatory for the first MVP. Interview data can initially be maintained using Streamlit session state. Persistent storage can be added later.

---

# 4. Complete User Workflow

## Stage 1: Resume Upload

### Objective

Collect the candidate's resume and extract information required for the interview.

### User Interaction

When the user opens the application, the landing page displays:

- Application name.
- Short application description.
- Resume upload section.
- Continue button.

### Input

The user uploads a PDF resume.

### System Processing

The application:

1. Validates the PDF file.
2. Extracts text using PyMuPDF.
3. Sends extracted information to Groq.
4. Identifies candidate information.

### Information to Extract

- Candidate name (if available).
- Educational qualifications.
- Technical skills.
- Programming languages.
- Projects.
- Work experience.
- Certifications (if available).

### Output

Display a resume summary and allow the candidate to proceed.

### Acceptance Criteria

- Only PDF files are accepted.
- Invalid files display an error.
- Empty or unreadable PDFs are rejected.
- Extracted information is available for interview generation.

---

## Stage 2: Job Role Selection

### Objective

Understand which job position the candidate wants to practice for.

### User Interaction

After successful resume processing, display a job role input section.

Example job roles:

- Java Developer
- Python Developer
- Full Stack Developer
- Frontend Developer
- Backend Developer
- AI/ML Engineer
- Data Analyst
- Software Engineer

The candidate can also enter a custom role.

### Input

Selected job role.

### System Processing

Combine:

- Extracted resume information.
- Selected job role.

Groq uses both to prepare an appropriate interview strategy.

### Output

The application displays the selected role and a Start Interview button.

### Acceptance Criteria

- User must provide a job role.
- Empty roles are rejected.
- Custom job roles are supported.
- Interview questions must be relevant to the selected role.

---

## Stage 3: AI Face-to-Face Interview

### Objective

Conduct a realistic interview between the candidate and the AI avatar.

This is the core feature of the entire application.

### Interview Room Interface

The interview screen should display:

- AI interviewer avatar.
- Interviewer's spoken questions.
- Candidate microphone control.
- Interview progress.
- Current question.
- End Interview button.

### Interview Process

1. Initialize the Beyond avatar session.
2. Display the AI interviewer.
3. AI interviewer welcomes the candidate.
4. Groq generates the first question.
5. The avatar speaks the question.
6. Candidate responds using their microphone.
7. Speech-to-Text converts the response into text.
8. The response is sent to Groq with interview context.
9. Groq evaluates the response and generates the next question.
10. The avatar delivers the next question.
11. Repeat until the interview is completed.

### Question Generation Strategy

Questions must be based on:

- Candidate's resume.
- Selected job role.
- Technical skills.
- Projects.
- Previous answers.

### Interview Question Categories

1. Introduction Questions.
2. Technical Questions.
3. Resume-Based Questions.
4. Project-Based Questions.
5. Scenario-Based Questions.
6. Problem-Solving Questions.

### Interview Rules

- Ask one question at a time.
- Avoid unnecessary repeated questions.
- Maintain conversation context.
- Generate relevant follow-up questions.
- Maintain a professional interview environment.
- Do not reveal expected answers before the candidate responds.
- Finish the interview after the configured question limit or duration.

### Initial MVP Configuration

- Number of questions: 10.
- Interview type: Mixed.
- Difficulty: Intermediate.
- Interview duration: Approximately 15–20 minutes.

These settings can be adjusted during development.

### Acceptance Criteria

- AI avatar initializes successfully.
- Avatar communicates interview questions.
- Candidate can submit voice responses.
- AI processes the candidate's responses.
- Follow-up questions are contextually relevant.
- Interview can be completed successfully.

---

## Stage 4: Interview Result

### Objective

Generate a detailed report after the candidate completes the interview.

### Evaluation Categories

| Category | Evaluation |
|---|---|
| Technical Knowledge | Understanding of technical concepts |
| Answer Relevance | Relevance to the questions |
| Problem-Solving | Logical approach to problems |
| Communication | Clarity and organization of answers |
| Resume Knowledge | Understanding of listed skills and projects |

### Result Dashboard

The final screen displays:

**1. Overall Performance Score**

A score out of 100.

**2. Category-wise Evaluation**

Individual scores for each evaluation category.

**3. Strengths**

Identify areas where the candidate performed well.

**4. Areas of Improvement**

Identify topics where the candidate needs improvement.

**5. Question-wise Feedback**

For every question, display:

- Interview question.
- Candidate's answer.
- Evaluation.
- Suggested improvements.

**6. Recommendations**

Provide personalized learning recommendations based on interview performance.

### Acceptance Criteria

- Interview responses are evaluated.
- Scores are generated consistently.
- Feedback is relevant to candidate responses.
- Strengths and weaknesses are displayed.
- Final report is displayed after interview completion.

---

# 5. Application Flow Diagram

```mermaid
flowchart TD
    A([User Opens Application])
    A --> B[Streamlit Landing Page]

    B --> C[Upload PDF Resume]
    C --> D{Valid PDF?}

    D -->|No| E[Display Error]
    E --> C

    D -->|Yes| F[Extract Resume Information]

    F --> G[Analyze Resume Using Groq]
    G --> H[Enter Job Role]

    H --> I{Valid Role?}
    I -->|No| H

    I -->|Yes| J[Prepare Interview Context]

    J --> K[Initialize Beyond AI Avatar]

    K --> L[AI Asks Question]
    L --> M[Candidate Answers]

    M --> N[Speech-to-Text]
    N --> O[Groq Processes Answer]

    O --> P{Interview Completed?}

    P -->|No| Q[Generate Next Question]
    Q --> L

    P -->|Yes| R[Evaluate All Responses]

    R --> S[Generate Final Report]

    S --> T([Display Interview Results])
```

---

# 6. System Architecture

```mermaid
flowchart TB

    USER[Candidate]

    subgraph STREAMLIT[Streamlit Application - Python]
        UI[User Interface]
        RESUME[Resume Processing]
        ROLE[Job Role Management]
        INTERVIEW[Interview Manager]
        RESULT[Result Generator]
    end

    GROQ[Groq API]
    BEYOND[Beyond Avatar API]
    STT[Speech-to-Text Service]

    USER <--> UI

    UI --> RESUME
    RESUME <--> GROQ

    RESUME --> ROLE
    ROLE --> INTERVIEW

    INTERVIEW <--> GROQ
    INTERVIEW <--> BEYOND

    USER -->|Voice Answer| STT
    STT --> INTERVIEW

    INTERVIEW --> RESULT
    RESULT --> GROQ
    RESULT --> UI

    UI --> USER
```

---

# 7. AI Integration Design

## 7.1 Groq API – AI Brain

Groq is responsible for:

- Resume analysis.
- Understanding candidate skills.
- Generating interview questions.
- Generating follow-up questions.
- Analyzing candidate answers.
- Evaluating technical knowledge.
- Generating the final interview report.

## 7.2 Beyond API – Virtual Interviewer

Beyond API is responsible for the virtual interviewer experience.

Expected integration capabilities:

- Initialize the AI avatar.
- Display the virtual human interviewer.
- Deliver AI-generated questions.
- Support voice and video interaction.
- Support the required real-time audio/video communication.

Implementation must follow the actual Beyond API documentation and supported streaming protocol.

## 7.3 Speech Processing

The speech pipeline handles:

1. Candidate microphone input.
2. Audio processing.
3. Speech-to-text conversion.
4. Passing recognized text to Groq.
5. Delivering generated responses through the avatar.

The avatar's native audio capabilities should be reused where supported to avoid unnecessary duplicate speech processing.

---

# 8. Interview Evaluation Logic

After the interview, Groq receives:

- Candidate resume information.
- Selected job role.
- Interview questions.
- Candidate answers.

It generates a structured evaluation.

### Example Result

```json
{
  "overall_score": 82,
  "technical_knowledge": 85,
  "answer_relevance": 88,
  "problem_solving": 78,
  "communication": 80,
  "resume_knowledge": 79,
  "strengths": [
    "Good understanding of Java OOP",
    "Clear explanation of projects"
  ],
  "improvements": [
    "Improve advanced SQL knowledge",
    "Explain problem-solving approaches more clearly"
  ],
  "recommendations": [
    "Practice advanced SQL queries",
    "Practice scenario-based Java questions"
  ]
}
```

Scores are indicative AI-generated assessments, not objective measurements of employability.

The system should evaluate answer content rather than infer personality, confidence, or ability from facial appearance.

---

# 9. Streamlit Application Structure

```text
AI-Interviewer/
│
├── app.py
│
├── components/
│   ├── resume_upload.py
│   ├── role_selection.py
│   ├── interview_room.py
│   └── result_dashboard.py
│
├── services/
│   ├── groq_service.py
│   ├── beyond_service.py
│   ├── resume_parser.py
│   ├── speech_service.py
│   └── evaluation_service.py
│
├── utils/
│   ├── prompts.py
│   ├── validators.py
│   └── helpers.py
│
├── assets/
│   └── images/
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

# 10. Session State Management

Streamlit session state maintains information across application reruns.

Required session variables:

```python
st.session_state["resume_data"]
st.session_state["selected_role"]
st.session_state["interview_id"]
st.session_state["questions"]
st.session_state["responses"]
st.session_state["current_question"]
st.session_state["interview_status"]
st.session_state["final_report"]
```

Application stages:

```text
UPLOAD_RESUME
      |
      v
SELECT_ROLE
      |
      v
INTERVIEW
      |
      v
GENERATE_RESULT
      |
      v
COMPLETED
```

The interview state must be preserved during Streamlit reruns and recover gracefully from temporary connection failures.

---

# 11. Security and Privacy

- Groq API key must be stored in backend environment variables.
- Beyond API key must never be exposed to the browser.
- Uploaded resumes must be validated.
- Audio/video recording requires explicit user consent.
- Candidate data must not be shared without permission.
- Temporary resume files should be deleted when no longer required.
- Define an appropriate data retention policy.
- Provide a way to clear the current interview session.

---

# 12. Non-Functional Requirements

### Performance
- Fast resume processing.
- Minimal unnecessary AI API calls.
- Low-latency interview responses.

### Reliability
- Handle Groq API failures.
- Handle avatar connection failures.
- Handle microphone permission errors.
- Handle incomplete speech recognition.

### Usability
- Simple interface.
- Minimal navigation.
- Clear instructions.
- Responsive interview screen.

### Accuracy
- Generate role-relevant questions.
- Use resume information appropriately.
- Evaluate actual candidate answers.
- Avoid unsupported performance claims.

---

# 13. Development Milestones

## Milestone 1: Streamlit Application
- Build landing page.
- Implement PDF upload.
- Implement role selection.
- Build interview screen.
- Build results screen.

## Milestone 2: Resume Processing
- Extract PDF text.
- Analyze resume using Groq.
- Display extracted information.

## Milestone 3: AI Question Generation
- Create interviewer system prompt.
- Generate personalized questions.
- Generate follow-up questions.
- Maintain interview context.

## Milestone 4: Avatar Integration
- Integrate Beyond API.
- Initialize avatar.
- Connect audio input/output.
- Implement interview conversation.

## Milestone 5: Evaluation
- Evaluate candidate responses.
- Generate scores.
- Generate strengths and weaknesses.
- Display final report.

## Milestone 6: Testing and Deployment
- Test complete workflow.
- Test API failures.
- Test voice interactions.
- Protect API credentials.
- Deploy Streamlit application.

---

# 14. Final MVP Acceptance Criteria

The project is complete when the following workflow works successfully:

1. User opens the Streamlit application.
2. User uploads a PDF resume.
3. System extracts candidate information.
4. User enters the desired job role.
5. Groq generates personalized interview questions.
6. Beyond avatar starts the face-to-face interview.
7. Candidate answers questions using their voice.
8. AI conducts the complete interview.
9. Groq evaluates the candidate's responses.
10. Application displays the final interview report.

---

# 15. Final Product Vision

Build a simple, realistic, AI-powered interview platform that allows candidates to experience face-to-face interviews without requiring a human interviewer.

**Product Motto:**

"Your personal AI interviewer. Real interview practice. Smarter preparation."

**PRD Status:** Finalized MVP Scope – Version 1.0
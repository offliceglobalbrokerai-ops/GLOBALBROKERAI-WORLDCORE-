"""Extended WORLD EARNING ENGINE services: learning, trust workflow, matching and growth.

This module deliberately keeps money movement and public certification disabled.
All records are scoped to the authenticated account until organization tenancy is
implemented and reviewed.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from worldcore.plugins.package_manifest import PackageManifest

router = APIRouter(prefix="/hub/earning", tags=["world-earning-extended"])

COURSES = [
    {
        "course_id": "digital-freelance-foundations",
        "title": "Digital Freelance Foundations",
        "description": "Build a practical service offer, portfolio and first client workflow.",
        "skill": "freelancing",
        "level": "beginner",
        "lessons": [
            {"lesson_id": "offer-design", "title": "Design a clear service offer",
             "content": "A sellable service explains who it helps, which problem it solves, what the client receives, what is excluded, the delivery window and how acceptance is decided. Start with one narrow customer group rather than promising everything.",
             "exercise": "Write a one-paragraph service offer for one customer type. Include three deliverables, two exclusions and one measurable acceptance criterion.",
             "deliverable": "A one-page service offer with scope and acceptance criteria.", "estimated_minutes": 25},
            {"lesson_id": "portfolio-basics", "title": "Build a proof-based portfolio",
             "content": "A useful portfolio case study records the brief, constraints, your contribution, the process, the result and evidence. Label practice projects honestly; never present a fictional client or invented metric as real work.",
             "exercise": "Create a sample case study. Separate verified results from assumptions and add screenshots or a repository link when available.",
             "deliverable": "One portfolio case study with context, contribution and evidence.", "estimated_minutes": 35},
            {"lesson_id": "client-briefs", "title": "Understand and scope a client brief",
             "content": "Before quoting, clarify the business goal, audience, required outputs, existing assets, deadlines, dependencies, budget range, decision maker and approval process. Turn vague requests into written assumptions and open questions.",
             "exercise": "Prepare a client discovery checklist and rewrite a vague request as a short scope with assumptions, milestones and exclusions.",
             "deliverable": "A client brief and scope checklist ready for review.", "estimated_minutes": 30},
            {"lesson_id": "delivery-quality", "title": "Deliver and document quality work",
             "content": "Reliable delivery uses agreed milestones, versioned files, change requests, quality checks and a documented handover. Record what was delivered, known limitations and what the client must do next.",
             "exercise": "Create a delivery checklist with acceptance tests, handover items, change-control steps and a post-delivery follow-up.",
             "deliverable": "A reusable delivery and handover checklist.", "estimated_minutes": 30},
        ],
    },
    {
        "course_id": "web-development-starter",
        "title": "Web Development Starter",
        "description": "Plan, build and present a small responsive business website.",
        "skill": "web-development",
        "level": "beginner",
        "lessons": [
            {"lesson_id": "web-structure", "title": "Plan page structure and content",
             "content": "A small business site should make its purpose, offer, proof and next action clear. Plan a semantic page outline before styling: header, navigation, main content sections, contact action and footer.",
             "exercise": "Draft a sitemap and content outline for a three-page service website. Identify the primary action on each page.",
             "deliverable": "A sitemap and low-fidelity page outline.", "estimated_minutes": 25},
            {"lesson_id": "html-css", "title": "Create semantic HTML and responsive CSS",
             "content": "Use HTML elements for meaning and CSS for presentation. Build mobile-first layouts, flexible widths, readable line lengths and consistent spacing. Avoid fixed-width assumptions that break on narrow screens.",
             "exercise": "Build a semantic landing page with a header, service section, proof section and contact action. Check it at narrow and wide viewport widths.",
             "deliverable": "A responsive HTML/CSS landing page.", "estimated_minutes": 50},
            {"lesson_id": "accessibility", "title": "Apply accessibility and usability checks",
             "content": "Provide labels for form controls, keyboard-operable navigation, visible focus, meaningful link text, sufficient contrast and useful alternative text. Do not communicate meaning by color alone.",
             "exercise": "Review your page using only a keyboard. Add labels, focus styles and alternative text; record issues and fixes.",
             "deliverable": "An accessibility checklist with fixes documented.", "estimated_minutes": 35},
            {"lesson_id": "publish-portfolio", "title": "Document the project in a portfolio",
             "content": "A portfolio handoff explains the goal, technologies, design decisions, responsive behavior, accessibility choices and known limitations. Include a working preview or repository only when you have permission to share it.",
             "exercise": "Write a project README and short case study. Include setup instructions, screenshots and a list of known limitations.",
             "deliverable": "A project README and portfolio case study.", "estimated_minutes": 30},
        ],
    },
    {
        "course_id": "ai-automation-practical",
        "title": "Practical AI Automation",
        "description": "Map a workflow, define safe automation boundaries and measure outcomes.",
        "skill": "ai-automation",
        "level": "intermediate",
        "lessons": [
            {"lesson_id": "workflow-map", "title": "Map a repeatable workflow",
             "content": "Choose a repetitive process with a clear trigger, inputs, steps, decision points, outputs and owner. Identify exceptions and sensitive data before choosing automation technology.",
             "exercise": "Map one workflow from trigger to outcome. Mark manual steps, exceptions, data sources and the person accountable for the result.",
             "deliverable": "A workflow map with inputs, outputs and exception paths.", "estimated_minutes": 30},
            {"lesson_id": "automation-spec", "title": "Write an automation specification",
             "content": "A safe specification defines trigger conditions, validated inputs, permitted actions, output schema, retries, timeouts, audit events and failure handling. Keep credentials outside prompts and source code.",
             "exercise": "Write an automation spec for a low-risk task. Include input validation, idempotency key, retry limit and an error log format.",
             "deliverable": "An automation specification with testable acceptance criteria.", "estimated_minutes": 40},
            {"lesson_id": "human-approval", "title": "Design human approval and fallback steps",
             "content": "Require human approval for consequential, irreversible, financial, legal or uncertain actions. Give reviewers the context, proposed action, risk and safe alternatives. A failure path must stop safely rather than retry forever.",
             "exercise": "Add approval gates and a rollback or manual fallback to your workflow map. State which actions must never run without a person.",
             "deliverable": "A human-approval and safe-fallback decision table.", "estimated_minutes": 35},
            {"lesson_id": "measure-results", "title": "Measure time, quality and failure rates",
             "content": "Compare the automated process with a baseline. Track time saved, completion quality, error rate, exception rate, human review time and operating cost. Do not claim benefits without measured evidence.",
             "exercise": "Create a measurement plan with baseline, sample size, success thresholds and stop conditions.",
             "deliverable": "A small automation evaluation plan and metric definitions.", "estimated_minutes": 30},
        ],
    },
]

ASSESSMENTS = {
    "digital-freelance-foundations": [
        {"question_id": "scope", "prompt": "What should a clear service scope contain?",
         "options": ["Only a price", "Deliverables, exclusions and acceptance criteria", "A vague promise"],
         "correct": "Deliverables, exclusions and acceptance criteria"},
        {"question_id": "portfolio", "prompt": "What makes portfolio evidence useful?",
         "options": ["A claim without examples", "A real project with context and outcome", "Only a logo"],
         "correct": "A real project with context and outcome"},
        {"question_id": "change", "prompt": "How should a material scope change be handled?",
         "options": ["Document and agree the change", "Ignore it", "Hide the extra work"],
         "correct": "Document and agree the change"},
    ],
    "web-development-starter": [
        {"question_id": "semantic", "prompt": "Why use semantic HTML elements?",
         "options": ["For meaning and accessibility", "Only to change colors", "To replace all CSS"],
         "correct": "For meaning and accessibility"},
        {"question_id": "responsive", "prompt": "What is a responsive layout designed to do?",
         "options": ["Work across screen sizes", "Load only on desktops", "Remove navigation"],
         "correct": "Work across screen sizes"},
        {"question_id": "accessibility", "prompt": "Which is a useful accessibility practice?",
         "options": ["Rely only on color", "Provide labels and keyboard access", "Disable focus indicators"],
         "correct": "Provide labels and keyboard access"},
    ],
    "ai-automation-practical": [
        {"question_id": "approval", "prompt": "When should a human approval step be used?",
         "options": ["For consequential or uncertain actions", "Never", "Only after deletion"],
         "correct": "For consequential or uncertain actions"},
        {"question_id": "fallback", "prompt": "What should happen when an automation fails?",
         "options": ["Retry forever", "Hide the error", "Use a safe fallback and record the failure"],
         "correct": "Use a safe fallback and record the failure"},
        {"question_id": "metrics", "prompt": "Which metrics help evaluate an automation?",
         "options": ["Only number of prompts", "Time saved, quality and failure rate", "Color of the dashboard"],
         "correct": "Time saved, quality and failure rate"},
    ],
}

class EnrollmentCreate(BaseModel):
    learning_goal: str = Field(default="", max_length=500)

class LessonComplete(BaseModel):
    lesson_id: str = Field(min_length=2, max_length=100)
    reflection: str = Field(min_length=10, max_length=2000)

class AssessmentSubmission(BaseModel):
    answers: dict[str, str]

class LearningProjectCreate(BaseModel):
    course_id: str = Field(min_length=3, max_length=100)
    lesson_id: str = Field(min_length=2, max_length=100)
    title: str = Field(min_length=5, max_length=160)
    description: str = Field(min_length=20, max_length=3000)
    artifact_url: str | None = Field(default=None, max_length=1000, pattern=r"^https://")

class TrustReviewCreate(BaseModel):
    evidence_id: str = Field(min_length=8, max_length=80)
    context: str = Field(default="", max_length=2000)

class PluginSubmissionCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    version: str = Field(min_length=1, max_length=40)
    category: str = Field(min_length=2, max_length=60)
    description: str = Field(min_length=20, max_length=3000)
    pricing_model: str = Field(pattern="^(free|one_time|subscription|usage_based)$")
    price_amount: float | None = Field(default=None, ge=0, le=100000)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    permissions: list[str] = Field(default_factory=list, max_length=50)
    dependencies: dict[str, str] = Field(default_factory=dict, max_length=50)
    entrypoint: str | None = Field(default=None, max_length=300)
    organization_id: str | None = Field(default=None, min_length=8, max_length=100)

class OpportunityReportDecision(BaseModel):
    decision: str = Field(pattern="^(upheld|dismissed)$")
    note: str = Field(default="", max_length=2000)

class ReviewDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=2000)

class EarningExtendedStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS hub_learning_enrollments (
                    enrollment_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    course_id TEXT NOT NULL, learning_goal TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT,
                    UNIQUE(user_id, course_id)
                );
                CREATE TABLE IF NOT EXISTS hub_learning_completions (
                    completion_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    course_id TEXT NOT NULL, lesson_id TEXT NOT NULL,
                    reflection TEXT NOT NULL DEFAULT '',
                    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, course_id, lesson_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_learning_user
                    ON hub_learning_enrollments(user_id, status);
                CREATE TABLE IF NOT EXISTS hub_learning_assessment_attempts (
                    attempt_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    course_id TEXT NOT NULL, score_percent INTEGER NOT NULL,
                    passed INTEGER NOT NULL, answers_json TEXT NOT NULL,
                    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_assessment_user
                    ON hub_learning_assessment_attempts(user_id, course_id, submitted_at);
                CREATE TABLE IF NOT EXISTS hub_learning_project_submissions (
                    project_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    course_id TEXT NOT NULL, lesson_id TEXT NOT NULL,
                    title TEXT NOT NULL, description TEXT NOT NULL,
                    artifact_url TEXT, status TEXT NOT NULL DEFAULT 'pending_review',
                    reviewer_user_id TEXT, review_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_hub_learning_projects_user
                    ON hub_learning_project_submissions(user_id,status,created_at);
                CREATE INDEX IF NOT EXISTS idx_hub_learning_projects_review
                    ON hub_learning_project_submissions(status,created_at);
                CREATE TABLE IF NOT EXISTS hub_trust_review_requests (
                    review_id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, context TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending_review',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(evidence_id, user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_trust_user
                    ON hub_trust_review_requests(user_id, status);
                CREATE TABLE IF NOT EXISTS hub_plugin_submissions (
                    submission_id TEXT PRIMARY KEY, seller_user_id TEXT NOT NULL,
                    name TEXT NOT NULL, version TEXT NOT NULL, category TEXT NOT NULL,
                    description TEXT NOT NULL, pricing_model TEXT NOT NULL,
                    price_amount REAL, currency TEXT NOT NULL,
                    manifest_json TEXT NOT NULL DEFAULT '{}',
                    organization_id TEXT,
                    status TEXT NOT NULL DEFAULT 'draft',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(seller_user_id, name, version)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_plugin_seller
                    ON hub_plugin_submissions(seller_user_id, status);
                CREATE TABLE IF NOT EXISTS hub_earning_review_audit (
                    audit_id TEXT PRIMARY KEY, record_type TEXT NOT NULL,
                    record_id TEXT NOT NULL, reviewer_user_id TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_review_audit_record
                    ON hub_earning_review_audit(record_type, record_id, created_at);
            """)
            plugin_columns = {row["name"] for row in db.execute("PRAGMA table_info(hub_plugin_submissions)")}
            if "manifest_json" not in plugin_columns:
                db.execute(
                    "ALTER TABLE hub_plugin_submissions ADD COLUMN manifest_json TEXT NOT NULL DEFAULT '{}'"
                )
            if "organization_id" not in plugin_columns:
                db.execute(
                    "ALTER TABLE hub_plugin_submissions ADD COLUMN organization_id TEXT"
                )

    def connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def enroll(self, user_id: str, course_id: str, goal: str):
        if course_id not in {c["course_id"] for c in COURSES}:
            raise HTTPException(status_code=404, detail="Course not found")
        with self.connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO hub_learning_enrollments
                   (enrollment_id,user_id,course_id,learning_goal) VALUES (?,?,?,?)""",
                (str(uuid4()), user_id, course_id, goal.strip()),
            )
            row = db.execute(
                "SELECT * FROM hub_learning_enrollments WHERE user_id=? AND course_id=?",
                (user_id, course_id),
            ).fetchone()
        return dict(row)

    def complete_lesson(self, user_id: str, lesson_id: str, reflection: str):
        course = next((c for c in COURSES if any(l["lesson_id"] == lesson_id for l in c["lessons"])), None)
        if course is None:
            raise HTTPException(status_code=404, detail="Lesson not found")
        with self.connect() as db:
            enrollment = db.execute(
                "SELECT * FROM hub_learning_enrollments WHERE user_id=? AND course_id=?",
                (user_id, course["course_id"]),
            ).fetchone()
            if enrollment is None:
                raise HTTPException(status_code=409, detail="Enroll in the course first")
            db.execute(
                """INSERT OR IGNORE INTO hub_learning_completions
                   (completion_id,user_id,course_id,lesson_id,reflection) VALUES (?,?,?,?,?)""",
                (str(uuid4()), user_id, course["course_id"], lesson_id, reflection.strip()),
            )
            completed = db.execute(
                "SELECT COUNT(*) FROM hub_learning_completions WHERE user_id=? AND course_id=?",
                (user_id, course["course_id"]),
            ).fetchone()[0]
            total = len(course["lessons"])
            assessment_passed = db.execute(
                "SELECT 1 FROM hub_learning_assessment_attempts "
                "WHERE user_id=? AND course_id=? AND passed=1 LIMIT 1",
                (user_id, course["course_id"]),
            ).fetchone() is not None
            status = "completed" if completed >= total and assessment_passed else "in_progress"
            db.execute(
                """UPDATE hub_learning_enrollments SET status=?,
                   completed_at=CASE WHEN ?='completed' THEN CURRENT_TIMESTAMP ELSE completed_at END
                   WHERE user_id=? AND course_id=?""",
                (status, status, user_id, course["course_id"]),
            )
        return {"course_id": course["course_id"], "lesson_id": lesson_id,
                "completed_lessons": completed, "total_lessons": total,
                "progress_percent": round(completed / total * 100), "status": status,
                "credential_status": "completion_record_only"}


    def assessment_questions(self, user_id: str, course_id: str):
        if course_id not in ASSESSMENTS:
            raise HTTPException(status_code=404, detail="Assessment not found")
        with self.connect() as db:
            enrolled = db.execute(
                "SELECT 1 FROM hub_learning_enrollments WHERE user_id=? AND course_id=?",
                (user_id, course_id),
            ).fetchone()
        if enrolled is None:
            raise HTTPException(status_code=409, detail="Enroll in the course first")
        return [{"question_id": q["question_id"], "prompt": q["prompt"],
                 "options": q["options"]} for q in ASSESSMENTS[course_id]]

    def submit_assessment(self, user_id: str, course_id: str, answers: dict[str, str]):
        questions = ASSESSMENTS.get(course_id)
        if questions is None:
            raise HTTPException(status_code=404, detail="Assessment not found")
        if not answers or len(answers) > 20:
            raise HTTPException(status_code=422, detail="Assessment must contain between 1 and 20 answers")
        expected_ids = {q["question_id"] for q in questions}
        if set(answers) - expected_ids:
            raise HTTPException(status_code=422, detail="Submission contains unknown question IDs")
        with self.connect() as db:
            enrolled = db.execute(
                "SELECT 1 FROM hub_learning_enrollments WHERE user_id=? AND course_id=?",
                (user_id, course_id),
            ).fetchone()
            if enrolled is None:
                raise HTTPException(status_code=409, detail="Enroll in the course first")
            correct = sum(
                1 for q in questions if answers.get(q["question_id"]) == q["correct"]
            )
            score = round(correct / len(questions) * 100)
            passed = score >= 67
            attempt_id = str(uuid4())
            db.execute(
                """INSERT INTO hub_learning_assessment_attempts
                   (attempt_id,user_id,course_id,score_percent,passed,answers_json)
                   VALUES (?,?,?,?,?,?)""",
                (attempt_id, user_id, course_id, score, int(passed),
                 json.dumps(answers, sort_keys=True)),
            )
            completed_lessons = db.execute(
                "SELECT COUNT(*) FROM hub_learning_completions WHERE user_id=? AND course_id=?",
                (user_id, course_id),
            ).fetchone()[0]
            course_status = "in_progress"
            if passed and completed_lessons >= len(next(c for c in COURSES if c["course_id"] == course_id)["lessons"]):
                course_status = "completed"
                db.execute(
                    "UPDATE hub_learning_enrollments SET status='completed',completed_at=CURRENT_TIMESTAMP "
                    "WHERE user_id=? AND course_id=?",
                    (user_id, course_id),
                )
        return {"attempt_id": attempt_id, "course_id": course_id,
                "score_percent": score, "passed": passed, "course_status": course_status,
                "credential_status": "internal_learning_assessment_only",
                "accredited_certificate": False}

    def learning_dashboard(self, user_id: str):
        with self.connect() as db:
            enrollments = db.execute(
                "SELECT * FROM hub_learning_enrollments WHERE user_id=? ORDER BY enrolled_at DESC",
                (user_id,),
            ).fetchall()
            completions = db.execute(
                "SELECT course_id,COUNT(*) AS count FROM hub_learning_completions WHERE user_id=? GROUP BY course_id",
                (user_id,),
            ).fetchall()
        counts = {r["course_id"]: r["count"] for r in completions}
        result = []
        for row in enrollments:
            course = next(c for c in COURSES if c["course_id"] == row["course_id"])
            done = counts.get(row["course_id"], 0)
            total = len(course["lessons"])
            result.append({"course_id": row["course_id"], "title": course["title"],
                           "status": row["status"], "completed_lessons": done,
                           "total_lessons": total, "progress_percent": round(done / total * 100)})
        return result

    def assessment_history(self, user_id: str):
        with self.connect() as db:
            rows = db.execute(
                """SELECT attempt_id,course_id,score_percent,passed,submitted_at
                   FROM hub_learning_assessment_attempts
                   WHERE user_id=? ORDER BY submitted_at DESC LIMIT 100""",
                (user_id,),
            ).fetchall()
        return [
            {**dict(row), "passed": bool(row["passed"])} for row in rows
        ]

    def submit_learning_project(self, user_id: str, payload: LearningProjectCreate):
        course = next((item for item in COURSES if item["course_id"] == payload.course_id), None)
        if course is None:
            raise HTTPException(status_code=404, detail="Learning course not found")
        if payload.lesson_id not in {lesson["lesson_id"] for lesson in course["lessons"]}:
            raise HTTPException(status_code=404, detail="Lesson does not belong to this course")
        project_id = str(uuid4())
        with self.connect() as db:
            enrolled = db.execute(
                "SELECT 1 FROM hub_learning_enrollments WHERE user_id=? AND course_id=?",
                (user_id, payload.course_id),
            ).fetchone()
            if enrolled is None:
                raise HTTPException(status_code=409, detail="Enroll in the course first")
            completed = db.execute(
                "SELECT 1 FROM hub_learning_completions WHERE user_id=? AND course_id=? AND lesson_id=?",
                (user_id, payload.course_id, payload.lesson_id),
            ).fetchone()
            if completed is None:
                raise HTTPException(status_code=409, detail="Complete the lesson before submitting its project")
            db.execute(
                """INSERT INTO hub_learning_project_submissions
                   (project_id,user_id,course_id,lesson_id,title,description,artifact_url)
                   VALUES (?,?,?,?,?,?,?)""",
                (project_id, user_id, payload.course_id, payload.lesson_id,
                 payload.title.strip(), payload.description.strip(), payload.artifact_url),
            )
            row = db.execute(
                "SELECT * FROM hub_learning_project_submissions WHERE project_id=?",
                (project_id,),
            ).fetchone()
        return dict(row)

    def learning_projects(self, user_id: str):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM hub_learning_project_submissions WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def request_trust_review(self, user_id: str, evidence_id: str, context: str):
        # The evidence ownership check prevents one account submitting another account's evidence.
        with self.connect() as db:
            evidence = db.execute(
                "SELECT evidence_id FROM hub_skill_evidence WHERE evidence_id=? AND user_id=?",
                (evidence_id, user_id),
            ).fetchone()
            if evidence is None:
                raise HTTPException(status_code=404, detail="Owned skill evidence not found")
            db.execute(
                """INSERT OR IGNORE INTO hub_trust_review_requests
                   (review_id,evidence_id,user_id,context) VALUES (?,?,?,?)""",
                (str(uuid4()), evidence_id, user_id, context.strip()),
            )
            row = db.execute(
                "SELECT * FROM hub_trust_review_requests WHERE evidence_id=? AND user_id=?",
                (evidence_id, user_id),
            ).fetchone()
        return dict(row)

    def trust_requests(self, user_id: str):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM hub_trust_review_requests WHERE user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()]

    def submit_plugin(self, user_id: str, payload: PluginSubmissionCreate, organization_id: str | None = None):
        if payload.pricing_model == "free" and payload.price_amount not in (None, 0):
            raise HTTPException(status_code=422, detail="Free submissions cannot have a positive price")
        if payload.pricing_model != "free" and payload.price_amount is None:
            raise HTTPException(status_code=422, detail="A price is required for paid pricing models")
        sid = str(uuid4())
        slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-") or "plugin"
        plugin_id = f"{slug[:48]}-{sid[:8]}"
        try:
            manifest = PackageManifest.from_dict({
                "plugin_id": plugin_id,
                "version": payload.version.strip(),
                "description": payload.description.strip()[:500],
                "permissions": payload.permissions,
                "dependencies": payload.dependencies,
                "entrypoint": payload.entrypoint,
            })
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid plugin package manifest: {exc}") from exc
        manifest_json = json.dumps(manifest.to_dict(), sort_keys=True)
        with self.connect() as db:
            try:
                db.execute(
                    """INSERT INTO hub_plugin_submissions
                       (submission_id,seller_user_id,name,version,category,description,
                        pricing_model,price_amount,currency,manifest_json,organization_id)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (sid, user_id, payload.name.strip(), payload.version.strip(),
                     payload.category.lower(), payload.description.strip(),
                     payload.pricing_model, payload.price_amount, payload.currency.upper(),
                     manifest_json, organization_id),
                )
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=409, detail="This plugin version already exists for this seller") from exc
            row = db.execute(
                "SELECT * FROM hub_plugin_submissions WHERE submission_id=?", (sid,)
            ).fetchone()
        return dict(row)

    def plugin_submissions(self, user_id: str):
        with self.connect() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT * FROM hub_plugin_submissions WHERE seller_user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()]
        for row in rows:
            try:
                row["manifest"] = json.loads(row.pop("manifest_json") or "{}")
            except (TypeError, ValueError):
                row["manifest"] = {}
        return rows

def _user_id(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Account bearer session required")
    user = request.app.state.auth_service.authenticate(token.strip())
    if user is None:
        raise HTTPException(status_code=401, detail="Account session is invalid or expired")
    return str(user["user_id"])

@router.get("/learning/courses")
def learning_courses():
    return {"items": COURSES, "credentials": "completion records only; no accredited certification"}

@router.post("/learning/enroll/{course_id}", status_code=201)
def enroll_course(course_id: str, payload: EnrollmentCreate, request: Request):
    return request.app.state.earning_extended_store.enroll(_user_id(request), course_id, payload.learning_goal)

@router.post("/learning/lessons/complete")
def complete_lesson(payload: LessonComplete, request: Request):
    return request.app.state.earning_extended_store.complete_lesson(
        _user_id(request), payload.lesson_id, payload.reflection
    )

@router.get("/learning/assessment-attempts/me")
def my_learning_assessment_history(request: Request):
    return {"items": request.app.state.earning_extended_store.assessment_history(_user_id(request))}

@router.get("/learning/me")
def my_learning(request: Request):
    return {"items": request.app.state.earning_extended_store.learning_dashboard(_user_id(request))}


@router.get("/learning/assessments/{course_id}")
def get_learning_assessment(course_id: str, request: Request):
    return {"items": request.app.state.earning_extended_store.assessment_questions(
        _user_id(request), course_id
    ), "accredited_certificate": False}

@router.post("/learning/assessments/{course_id}/submit")
def submit_learning_assessment(course_id: str, payload: AssessmentSubmission, request: Request):
    return request.app.state.earning_extended_store.submit_assessment(
        _user_id(request), course_id, payload.answers
    )


@router.post("/learning/projects", status_code=201)
def submit_learning_project(payload: LearningProjectCreate, request: Request):
    return request.app.state.earning_extended_store.submit_learning_project(_user_id(request), payload)

@router.get("/learning/projects/me")
def my_learning_projects(request: Request):
    return {"items": request.app.state.earning_extended_store.learning_projects(_user_id(request))}

@router.post("/trust/reviews", status_code=201)
def request_trust_review(payload: TrustReviewCreate, request: Request):
    return request.app.state.earning_extended_store.request_trust_review(
        _user_id(request), payload.evidence_id, payload.context
    )

@router.get("/trust/me")
def my_trust_reviews(request: Request):
    return {"items": request.app.state.earning_extended_store.trust_requests(_user_id(request)),
            "identity_verified": False, "skill_certification": "not_granted"}

@router.get("/radar/matches")
def opportunity_matches(
    request: Request,
    limit: int = Query(default=20, ge=1, le=50),
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    category: str | None = Query(default=None, min_length=2, max_length=60),
    language: str | None = Query(default=None, min_length=2, max_length=12),
    min_budget: float | None = Query(default=None, ge=0),
    max_budget: float | None = Query(default=None, ge=0),
    currency: str | None = Query(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$"),
):
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        raise HTTPException(status_code=422, detail="min_budget cannot exceed max_budget")
    if (min_budget is not None or max_budget is not None) and currency is None:
        raise HTTPException(status_code=422, detail="Budget filters require an explicit currency")
    user_id = _user_id(request)
    earning = request.app.state.earning_store
    with earning.connect() as db:
        evidence = [dict(r) for r in db.execute(
            "SELECT skill_name,description,verification_status FROM hub_skill_evidence WHERE user_id=?",
            (user_id,),
        ).fetchall()]
        sql = "SELECT * FROM hub_opportunity_signals WHERE status='open'"
        params = []
        if country_code:
            sql += " AND country_code=?"; params.append(country_code.upper())
        if category:
            sql += " AND category=?"; params.append(category.lower())
        if language:
            sql += " AND language=?"; params.append(language.lower())
        if currency:
            sql += " AND currency=?"; params.append(currency.upper())
        if min_budget is not None:
            sql += " AND budget_amount IS NOT NULL AND budget_amount>=?"; params.append(min_budget)
        if max_budget is not None:
            sql += " AND budget_amount IS NOT NULL AND budget_amount<=?"; params.append(max_budget)
        sql += " ORDER BY created_at DESC LIMIT 500"
        opportunities = [dict(r) for r in db.execute(sql, params).fetchall()]

    stop_words = {"and", "the", "with", "for", "from", "that", "this", "your", "you", "are", "was"}
    skill_terms = set()
    verified_terms = set()
    for item in evidence:
        terms = {
            term for term in (item["skill_name"] + " " + item["description"]).lower().replace("/", " ").replace("-", " ").split()
            if len(term) > 2 and term not in stop_words
        }
        skill_terms.update(terms)
        if item["verification_status"] == "verified":
            verified_terms.update(terms)

    matches = []
    for item in opportunities:
        category = item["category"].lower().replace("-", " ")
        text = (item["title"] + " " + item["description"] + " " + category).lower().replace("-", " ")
        matched = sorted(term for term in skill_terms if term in text)
        if not matched:
            continue
        category_match = any(term in category.split() for term in matched)
        verified_match = any(term in verified_terms for term in matched)
        score = min(60, len(matched) * 12)
        if category_match:
            score += 20
        if verified_match:
            score += 10
        score = min(score, 90)
        matches.append({
            "opportunity": item,
            "match_score": score,
            "matched_skills": matched,
            "verified_evidence_overlap": verified_match,
            "score_explanation": "Keyword overlap in submitted skill names/descriptions and opportunity text; category and reviewed evidence add weight. This is a discovery aid, not a hiring decision or guarantee.",
        })
    matches.sort(key=lambda x: (x["match_score"], x["opportunity"]["created_at"]), reverse=True)
    return {
        "items": matches[:limit],
        "matching_mode": "transparent_keyword_baseline_v2",
        "filters": {
            "country_code": country_code.upper() if country_code else None,
            "category": category.lower() if category else None,
            "language": language.lower() if language else None,
            "min_budget": min_budget,
            "max_budget": max_budget,
            "currency": currency.upper() if currency else None,
        },
        "external_market_data": False,
        "skill_verification": "only independently reviewed evidence receives additional score weight",
        "employment_decision": False,
        "income_guaranteed": False,
    }

@router.post("/plugins/submissions", status_code=201)
def create_plugin_submission(payload: PluginSubmissionCreate, request: Request):
    user_id = _user_id(request)
    organization_id = None
    if payload.organization_id:
        try:
            ctx = request.app.state.tenant_access.resolve(
                payload.organization_id, user_id, "admin"
            )
            organization_id = ctx.organization_id
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
    return request.app.state.earning_extended_store.submit_plugin(
        user_id, payload, organization_id
    )

@router.get("/plugins/submissions/me")
def my_plugin_submissions(request: Request):
    return {"items": request.app.state.earning_extended_store.plugin_submissions(_user_id(request)),
            "publication_enabled": False, "reason": "Human security and compatibility review is required."}

@router.post("/plugins/submissions/{submission_id}/request-review")
def request_plugin_review(submission_id: str, request: Request):
    user_id = _user_id(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        cur = db.execute(
            """UPDATE hub_plugin_submissions SET status='pending_review'
               WHERE submission_id=? AND seller_user_id=? AND status='draft'""",
            (submission_id, user_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=404, detail="Draft submission not found")
        row = db.execute("SELECT * FROM hub_plugin_submissions WHERE submission_id=?",
                         (submission_id,)).fetchone()
    return dict(row)


@router.post("/microbusinesses/{business_id}/request-publication")
def request_microbusiness_publication(business_id: str, request: Request):
    user_id = _user_id(request)
    store = request.app.state.earning_store
    with store.connect() as db:
        cur = db.execute(
            """UPDATE hub_microbusinesses SET status='pending_review'
               WHERE business_id=? AND owner_user_id=? AND status='draft'""",
            (business_id, user_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=404, detail="Owned draft microbusiness not found")
        row = db.execute(
            "SELECT business_id,name,category,country_code,currency,status,created_at "
            "FROM hub_microbusinesses WHERE business_id=?",
            (business_id,),
        ).fetchone()
    return dict(row)

@router.get("/revenue/policy")
def revenue_policy():
    try:
        rate = int(os.environ.get("WORLDCORE_PLATFORM_FEE_BPS", "500"))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Platform fee configuration is invalid") from exc
    if not 0 <= rate <= 2000:
        raise HTTPException(status_code=503, detail="Platform fee configuration is outside the permitted range")
    return {
        "platform_fee_rate_bps": rate,
        "platform_fee_percent": rate / 100,
        "currency_conversion": "not_supported",
        "payment_processing": "not_integrated",
        "escrow_or_funds_custody": False,
        "provider_payouts": "not_integrated",
        "refunds_and_disputes": "not_integrated",
        "financial_ledger": "sandbox_only_not_production",
        "quote_is_not_a_payment": True,
    }


def _require_reviewer(request: Request) -> str:
    user_id = _user_id(request)
    allowed = {
        item.strip() for item in os.environ.get("WORLDCORE_EARNING_REVIEWER_IDS", "").split(",")
        if item.strip()
    }
    if not allowed or user_id not in allowed:
        raise HTTPException(status_code=403, detail="This account is not authorized to review earning submissions")
    return user_id

@router.get("/review/queue")
def earning_review_queue(request: Request):
    _require_reviewer(request)
    extended = request.app.state.earning_extended_store
    earning = request.app.state.earning_store
    with extended.connect() as db:
        trust = [dict(r) for r in db.execute(
            "SELECT r.review_id,r.evidence_id,r.user_id,r.context,r.created_at,"
            "e.skill_name,e.evidence_type,e.evidence_url,e.description "
            "FROM hub_trust_review_requests r JOIN hub_skill_evidence e "
            "ON e.evidence_id=r.evidence_id AND e.user_id=r.user_id "
            "WHERE r.status='pending_review' ORDER BY r.created_at LIMIT 100"
        ).fetchall()]
        plugins = [dict(r) for r in db.execute(
            "SELECT submission_id,seller_user_id,name,version,category,description,"
            "pricing_model,price_amount,currency,manifest_json,organization_id,created_at "
            "FROM hub_plugin_submissions WHERE status='pending_review' ORDER BY created_at LIMIT 100"
        ).fetchall()]
        for plugin in plugins:
            try:
                plugin["manifest"] = json.loads(plugin.pop("manifest_json") or "{}")
            except (TypeError, ValueError):
                plugin["manifest"] = {}
        businesses = [dict(r) for r in db.execute(
            "SELECT business_id,owner_user_id,name,category,description,country_code,currency,created_at "
            "FROM hub_microbusinesses WHERE status='pending_review' ORDER BY created_at LIMIT 100"
        ).fetchall()]
        opportunities = [dict(r) for r in db.execute(
            "SELECT opportunity_id,owner_user_id,title,description,category,country_code,language,budget_amount,currency,source_type,created_at "
            "FROM hub_opportunity_signals WHERE status='pending_review' ORDER BY created_at LIMIT 100"
        ).fetchall()]
        learning_projects = [dict(r) for r in db.execute(
            "SELECT project_id,user_id,course_id,lesson_id,title,description,artifact_url,created_at "
            "FROM hub_learning_project_submissions WHERE status='pending_review' ORDER BY created_at LIMIT 100"
        ).fetchall()]
        opportunity_reports = [dict(r) for r in db.execute(
            """SELECT r.report_id,r.opportunity_id,r.owner_user_id,r.reporter_user_id,
                      r.reason,r.description,r.created_at,o.title AS opportunity_title
               FROM hub_opportunity_reports r
               JOIN hub_opportunity_signals o ON o.opportunity_id=r.opportunity_id
               WHERE r.status='pending_review' ORDER BY r.created_at LIMIT 100"""
        ).fetchall()]
    return {"trust_reviews": trust, "plugin_submissions": plugins,
            "microbusinesses": businesses, "opportunities": opportunities,
            "learning_projects": learning_projects, "opportunity_reports": opportunity_reports}

@router.post("/review/opportunity-reports/{report_id}/decision")
def decide_opportunity_report(report_id: str, payload: OpportunityReportDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        row = db.execute(
            "SELECT report_id,opportunity_id,owner_user_id,reporter_user_id "
            "FROM hub_opportunity_reports WHERE report_id=? AND status='pending_review'",
            (report_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Pending opportunity report not found")
        if reviewer_id in {row["owner_user_id"], row["reporter_user_id"]}:
            raise HTTPException(status_code=403, detail="Report participants cannot review this report")
        status = payload.decision
        cur = db.execute(
            """UPDATE hub_opportunity_reports SET status=?,reviewer_user_id=?,
               review_note=?,reviewed_at=CURRENT_TIMESTAMP
               WHERE report_id=? AND status='pending_review'""",
            (status, reviewer_id, payload.note.strip(), report_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Opportunity report was already reviewed")
        suspended = False
        if status == "upheld":
            suspended_update = db.execute(
                "UPDATE hub_opportunity_signals SET status='suspended' "
                "WHERE opportunity_id=? AND status='open'",
                (row["opportunity_id"],),
            )
            suspended = suspended_update.rowcount == 1
        db.execute(
            """INSERT INTO hub_earning_review_audit
               (audit_id,record_type,record_id,reviewer_user_id,decision,note)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), "opportunity_report", report_id, reviewer_id,
             "approved" if status == "upheld" else "rejected",
             payload.note.strip()),
        )
    request.app.state.earning_store.create_notification(
        row["reporter_user_id"], "opportunity_report", "Opportunity report reviewed",
        "Your report was upheld." if status == "upheld" else "Your report was reviewed and dismissed.",
        "opportunity_report", report_id,
    )
    if status == "upheld":
        request.app.state.earning_store.create_notification(
            row["owner_user_id"], "opportunity_report_upheld", "Opportunity report upheld",
            "A reviewer upheld a report about your opportunity listing.",
            "opportunity", row["opportunity_id"],
        )
    return {"report_id": report_id, "status": status,
            "opportunity_suspended": suspended}

@router.post("/review/learning-projects/{project_id}/decision")
def decide_learning_project(project_id: str, payload: ReviewDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        row = db.execute(
            "SELECT project_id,user_id,course_id,lesson_id,title,description,artifact_url "
            "FROM hub_learning_project_submissions WHERE project_id=? AND status='pending_review'",
            (project_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Pending learning project not found")
        if reviewer_id == row["user_id"]:
            raise HTTPException(status_code=403, detail="Learners cannot review their own projects")
        status = "approved" if payload.decision == "approved" else "rejected"
        cur = db.execute(
            """UPDATE hub_learning_project_submissions
               SET status=?,reviewer_user_id=?,review_note=?,reviewed_at=CURRENT_TIMESTAMP
               WHERE project_id=? AND status='pending_review'""",
            (status, reviewer_id, payload.note.strip(), project_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Learning project review was already completed")
        evidence_id = None
        if status == "approved":
            course = next(item for item in COURSES if item["course_id"] == row["course_id"])
            evidence_id = str(uuid4())
            evidence_description = (
                f"Reviewer-approved course project '{row['title']}' for lesson {row['lesson_id']}. "
                f"{row['description']}"
            )
            db.execute(
                """INSERT INTO hub_skill_evidence
                   (evidence_id,user_id,skill_name,evidence_type,evidence_url,description,verification_status)
                   VALUES (?,?,?,?,?,?, 'verified')""",
                (evidence_id, row["user_id"], course["skill"], "project",
                 row["artifact_url"], evidence_description),
            )
        db.execute(
            """INSERT INTO hub_earning_review_audit
               (audit_id,record_type,record_id,reviewer_user_id,decision,note)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), "learning_project", project_id, reviewer_id,
             payload.decision, payload.note.strip()),
        )
    request.app.state.earning_store.create_notification(
        row["user_id"], "learning_project_review", "Learning project review completed",
        f"Your learning project was {status}.",
        "learning_project", project_id,
    )
    return {"project_id": project_id, "status": status,
            "verified_skill_evidence_id": evidence_id,
            "skill_evidence_created": evidence_id is not None}

@router.post("/review/opportunities/{opportunity_id}/decision")
def decide_opportunity_review(opportunity_id: str, payload: ReviewDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        row = db.execute(
            "SELECT opportunity_id,owner_user_id FROM hub_opportunity_signals "
            "WHERE opportunity_id=? AND status='pending_review'",
            (opportunity_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Pending opportunity review not found")
        if reviewer_id == row["owner_user_id"]:
            raise HTTPException(status_code=403, detail="Reviewers cannot approve their own opportunity")
        status = "open" if payload.decision == "approved" else "rejected"
        cur = db.execute(
            "UPDATE hub_opportunity_signals SET status=? WHERE opportunity_id=? AND status='pending_review'",
            (status, opportunity_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Opportunity review was already completed")
        db.execute(
            """INSERT INTO hub_earning_review_audit
               (audit_id,record_type,record_id,reviewer_user_id,decision,note)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), "opportunity", opportunity_id, reviewer_id,
             payload.decision, payload.note.strip()),
        )
    request.app.state.earning_store.create_notification(
        row["owner_user_id"], "opportunity_review", "Opportunity review completed",
        "Your opportunity was approved and added to the radar." if status == "open" else "Your opportunity submission was not approved.",
        "opportunity", opportunity_id,
    )
    return {"opportunity_id": opportunity_id, "status": status,
            "visible_in_radar": status == "open"}

@router.post("/review/trust/{review_id}/decision")
def decide_trust_review(review_id: str, payload: ReviewDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        row = db.execute(
            "SELECT evidence_id,user_id FROM hub_trust_review_requests "
            "WHERE review_id=? AND status='pending_review'", (review_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Pending trust review not found")
        if reviewer_id == row["user_id"]:
            raise HTTPException(status_code=403, detail="Reviewers cannot review their own evidence")
        status = "verified" if payload.decision == "approved" else "rejected"
        cur = db.execute(
            "UPDATE hub_trust_review_requests SET status=? WHERE review_id=? AND status='pending_review'",
            (payload.decision, review_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Trust review was already completed")
        db.execute("UPDATE hub_skill_evidence SET verification_status=? WHERE evidence_id=? AND user_id=?",
                   (status, row["evidence_id"], row["user_id"]))
        db.execute(
            """INSERT INTO hub_earning_review_audit
               (audit_id,record_type,record_id,reviewer_user_id,decision,note)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), "skill_evidence", row["evidence_id"], reviewer_id,
             payload.decision, payload.note.strip()),
        )
    request.app.state.earning_store.create_notification(
        row["user_id"], "skill_review", "Skill evidence review completed",
        "Your submitted skill evidence was " + ("verified." if status == "verified" else "rejected."),
        "skill_evidence", row["evidence_id"],
    )
    return {"review_id": review_id, "status": payload.decision,
            "evidence_verification_status": status, "reviewer_user_id": reviewer_id}

@router.post("/review/businesses/{business_id}/decision")
def decide_business_review(business_id: str, payload: ReviewDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        row = db.execute(
            "SELECT business_id,owner_user_id FROM hub_microbusinesses WHERE business_id=? AND status='pending_review'",
            (business_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Pending microbusiness review not found")
        if reviewer_id == row["owner_user_id"]:
            raise HTTPException(status_code=403, detail="Reviewers cannot review their own business")
        status = "approved" if payload.decision == "approved" else "rejected"
        cur = db.execute(
            "UPDATE hub_microbusinesses SET status=? WHERE business_id=? AND status='pending_review'",
            (status, business_id),
        )
        if cur.rowcount != 1:
            raise HTTPException(status_code=409, detail="Microbusiness review was already completed")
        db.execute(
            """INSERT INTO hub_earning_review_audit
               (audit_id,record_type,record_id,reviewer_user_id,decision,note)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), "microbusiness", business_id, reviewer_id,
             payload.decision, payload.note.strip()),
        )
    request.app.state.earning_store.create_notification(
        row["owner_user_id"], "business_review", "Business listing review completed",
        "Your business listing was approved for the public directory." if status == "approved" else "Your business listing was not approved.",
        "microbusiness", business_id,
    )
    return {"business_id": business_id, "status": status,
            "public_storefront_enabled": False}

@router.post("/review/plugins/{submission_id}/decision")
def decide_plugin_review(submission_id: str, payload: ReviewDecision, request: Request):
    reviewer_id = _require_reviewer(request)
    store = request.app.state.earning_extended_store
    with store.connect() as db:
        found = db.execute(
            "SELECT submission_id,seller_user_id,name,version,description,manifest_json,organization_id "
            "FROM hub_plugin_submissions WHERE submission_id=? AND status='pending_review'",
            (submission_id,),
        ).fetchone()
    if found is None:
        raise HTTPException(status_code=404, detail="Pending plugin review not found")
    row = dict(found)
    if reviewer_id == row["seller_user_id"]:
        raise HTTPException(status_code=403, detail="Reviewers cannot review their own plugin")

    status = "approved_for_package_review" if payload.decision == "approved" else "rejected"
    organization_plugin_registered = False
    plugin_id = None
    newly_registered = False
    organization_id = row["organization_id"]
    if status == "approved_for_package_review" and organization_id:
        try:
            ctx = request.app.state.tenant_access.resolve(
                organization_id, row["seller_user_id"], "admin"
            )
        except PermissionError as exc:
            raise HTTPException(
                status_code=409,
                detail="Seller must retain organization admin access before package review approval",
            ) from exc
        try:
            manifest = json.loads(row["manifest_json"] or "{}")
            plugin_id = manifest["plugin_id"]
            existing = request.app.state.tenant_plugin_store.get(ctx.organization_id, plugin_id)
            if existing is None:
                request.app.state.tenant_plugin_store.register(
                    ctx.organization_id, plugin_id, row["version"],
                    row["description"][:500], manifest.get("permissions", []),
                    row["seller_user_id"],
                )
                newly_registered = True
                organization_plugin_registered = True
            elif (existing["version"] == row["version"]
                  and sorted(existing["permissions"]) == sorted(manifest.get("permissions", []))):
                organization_plugin_registered = True
            else:
                raise ValueError("A different organization plugin declaration already uses this plugin ID")
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=f"Could not register organization plugin declaration: {exc}") from exc

    try:
        with store.connect() as db:
            cur = db.execute(
                "UPDATE hub_plugin_submissions SET status=? "
                "WHERE submission_id=? AND status='pending_review'",
                (status, submission_id),
            )
            if cur.rowcount != 1:
                raise HTTPException(status_code=409, detail="Plugin review was already completed")
            db.execute(
                """INSERT INTO hub_earning_review_audit
                   (audit_id,record_type,record_id,reviewer_user_id,decision,note)
                   VALUES (?,?,?,?,?,?)""",
                (str(uuid4()), "plugin_submission", submission_id, reviewer_id,
                 payload.decision, payload.note.strip()),
            )
    except Exception:
        if newly_registered and organization_id and plugin_id:
            try:
                request.app.state.tenant_plugin_store.delete(organization_id, plugin_id, reviewer_id)
            except (KeyError, ValueError):
                pass
        raise

    request.app.state.earning_store.create_notification(
        row["seller_user_id"], "plugin_review", "Plugin submission review completed",
        ("Your plugin was accepted for package review and its organization declaration was registered."
         if organization_plugin_registered else
         "Your plugin was accepted for package review; link an organization workspace before package upload.")
        if status == "approved_for_package_review" else "Your plugin submission was not approved.",
        "plugin_submission", submission_id,
    )
    return {"submission_id": submission_id, "status": status,
            "organization_id": organization_id,
            "plugin_id": plugin_id,
            "organization_plugin_registered": organization_plugin_registered,
            "published": False, "executable": False}

@router.get("/growth/me")
def growth_dashboard(request: Request):
    user_id = _user_id(request)
    earning = request.app.state.earning_store
    extended = request.app.state.earning_extended_store
    with earning.connect() as db:
        skills = db.execute("SELECT COUNT(*) FROM hub_skill_evidence WHERE user_id=?", (user_id,)).fetchone()[0]
        verified_skills = db.execute("SELECT COUNT(*) FROM hub_skill_evidence WHERE user_id=? AND verification_status='verified'", (user_id,)).fetchone()[0]
        businesses = db.execute("SELECT COUNT(*) FROM hub_microbusinesses WHERE owner_user_id=?", (user_id,)).fetchone()[0]
        businesses_pending = db.execute("SELECT COUNT(*) FROM hub_microbusinesses WHERE owner_user_id=? AND status='pending_review'", (user_id,)).fetchone()[0]
        businesses_approved = db.execute("SELECT COUNT(*) FROM hub_microbusinesses WHERE owner_user_id=? AND status='approved'", (user_id,)).fetchone()[0]
        opportunities = db.execute("SELECT COUNT(*) FROM hub_opportunity_signals WHERE owner_user_id=?", (user_id,)).fetchone()[0]
        opportunities_pending = db.execute("SELECT COUNT(*) FROM hub_opportunity_signals WHERE owner_user_id=? AND status='pending_review'", (user_id,)).fetchone()[0]
        opportunities_approved = db.execute("SELECT COUNT(*) FROM hub_opportunity_signals WHERE owner_user_id=? AND status='open'", (user_id,)).fetchone()[0]
        business_inquiries_received = db.execute("SELECT COUNT(*) FROM hub_microbusiness_inquiries WHERE owner_user_id=?", (user_id,)).fetchone()[0]
        business_inquiries_replied = db.execute("SELECT COUNT(*) FROM hub_microbusiness_inquiries WHERE owner_user_id=? AND status='replied'", (user_id,)).fetchone()[0]
        business_inquiries_sent = db.execute("SELECT COUNT(*) FROM hub_microbusiness_inquiries WHERE sender_user_id=?", (user_id,)).fetchone()[0]
        completed_provider_orders = db.execute(
            "SELECT COUNT(*) FROM hub_orders WHERE provider_user_id=? AND status='completed'",
            (user_id,),
        ).fetchone()[0]
    with extended.connect() as db:
        courses = db.execute("SELECT COUNT(*) FROM hub_learning_enrollments WHERE user_id=?", (user_id,)).fetchone()[0]
        completed = db.execute("SELECT COUNT(*) FROM hub_learning_enrollments WHERE user_id=? AND status='completed'", (user_id,)).fetchone()[0]
        plugins = db.execute("SELECT COUNT(*) FROM hub_plugin_submissions WHERE seller_user_id=?", (user_id,)).fetchone()[0]
        plugins_pending = db.execute("SELECT COUNT(*) FROM hub_plugin_submissions WHERE seller_user_id=? AND status='pending_review'", (user_id,)).fetchone()[0]
        plugins_approved = db.execute("SELECT COUNT(*) FROM hub_plugin_submissions WHERE seller_user_id=? AND status='approved_for_package_review'", (user_id,)).fetchone()[0]
    milestones = []
    for key, label, count in [
        ("first_skill", "First skill evidence added", skills),
        ("first_verified_skill", "First skill evidence independently reviewed", verified_skills),
        ("first_business", "First microbusiness draft created", businesses),
        ("business_review_approved", "First microbusiness review approved", businesses_approved),
        ("first_opportunity", "First work opportunity submitted", opportunities),
        ("opportunity_approved", "First opportunity approved for radar", opportunities_approved),
        ("first_inquiry_received", "First customer inquiry received", business_inquiries_received),
        ("first_inquiry_replied", "First customer inquiry answered", business_inquiries_replied),
        ("first_inquiry_sent", "First customer inquiry sent", business_inquiries_sent),
        ("first_course", "First learning path started", courses),
        ("first_course_completed", "First learning path completed", completed),
        ("first_plugin", "First plugin submitted", plugins),
        ("plugin_review_approved", "First plugin accepted for package review", plugins_approved),
        ("first_completed_order", "First marketplace order completed as provider", completed_provider_orders),
    ]:
        milestones.append({"id": key, "title": label, "achieved": count > 0})
    return {
        "counts": {
            "skill_evidence": skills, "verified_skill_evidence": verified_skills,
            "microbusinesses": businesses, "microbusinesses_pending_review": businesses_pending,
            "microbusinesses_approved": businesses_approved,
            "opportunities_submitted": opportunities,
            "opportunities_pending_review": opportunities_pending,
            "opportunities_approved": opportunities_approved,
            "business_inquiries_received": business_inquiries_received,
            "business_inquiries_replied": business_inquiries_replied,
            "business_inquiries_sent": business_inquiries_sent,
            "courses_started": courses, "courses_completed": completed,
            "plugin_submissions": plugins, "plugins_pending_review": plugins_pending,
            "plugins_approved_for_package_review": plugins_approved,
            "completed_provider_orders": completed_provider_orders,
        },
        "milestones": milestones,
        "income_tracking": "not_available_until_payment_ledger_exists",
        "verified_growth_claims": False,
    }

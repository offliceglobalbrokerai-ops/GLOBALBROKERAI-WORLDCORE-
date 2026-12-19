from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum


class EnrollmentStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class LearningProgress:
    learner_id: str
    course_id: str
    completed_lessons: frozenset[str]
    required_lessons: frozenset[str]
    status: EnrollmentStatus
    updated_at: str

    @property
    def completion_ratio(self) -> float:
        if not self.required_lessons:
            return 0.0
        return len(self.completed_lessons & self.required_lessons) / len(self.required_lessons)


class LearningProgressService:
    """In-memory prototype; production persistence and tenant scoping remain required."""
    def __init__(self) -> None:
        self._progress: dict[tuple[str, str], LearningProgress] = {}

    def record_lesson(self, learner_id: str, course_id: str,
                      lesson_id: str, required_lessons: set[str]) -> LearningProgress:
        if not all((learner_id, course_id, lesson_id)):
            raise ValueError("Learner, course and lesson identifiers are required")
        required = frozenset(required_lessons)
        if not required or lesson_id not in required:
            raise ValueError("Lesson is not part of the course requirements")
        key = (learner_id, course_id)
        previous = self._progress.get(key)
        if previous and previous.status != EnrollmentStatus.ACTIVE:
            raise ValueError("Learning record is not active")
        completed = set(previous.completed_lessons if previous else ())
        completed.add(lesson_id)
        status = EnrollmentStatus.COMPLETED if completed >= required else EnrollmentStatus.ACTIVE
        result = LearningProgress(learner_id, course_id, frozenset(completed),
                                  required, status, datetime.now(timezone.utc).isoformat())
        self._progress[key] = result
        return result

    def get(self, learner_id: str, course_id: str) -> LearningProgress | None:
        return self._progress.get((learner_id, course_id))

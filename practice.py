"""Timed practice-mode session: scoring, timer bookkeeping, and result summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from time import monotonic
from typing import Any


@dataclass
class PracticeQuestion:
    question: str
    options: list[str]
    answer_index: int
    explanation: str = ""


@dataclass
class PracticeAnswer:
    question_index: int
    selected_index: int | None
    correct: bool
    time_taken_seconds: float


@dataclass
class PracticeResult:
    total: int
    correct: int
    skipped: int
    elapsed_seconds: float
    answers: list[PracticeAnswer] = field(default_factory=list)

    @property
    def wrong(self) -> int:
        return self.total - self.correct - self.skipped

    @property
    def score_percent(self) -> float:
        return round(100.0 * self.correct / self.total, 1) if self.total else 0.0

    @property
    def average_time_seconds(self) -> float:
        if not self.answers:
            return 0.0
        return round(sum(a.time_taken_seconds for a in self.answers) / len(self.answers), 1)


def questions_from_ai_payload(items: list[dict[str, Any]]) -> list[PracticeQuestion]:
    """Convert validated AI-generated items (see ai_client.parse_practice_response)."""
    return [
        PracticeQuestion(
            question=str(item["question"]),
            options=list(item["options"]),
            answer_index=int(item["answer_index"]),
            explanation=str(item.get("explanation", "")),
        )
        for item in items
    ]


class PracticeSession:
    """Drives one timed practice run: per-question timing, scoring, early finish."""

    def __init__(
        self,
        questions: list[PracticeQuestion],
        seconds_per_question: int = 60,
        clock: Any = monotonic,
    ) -> None:
        if not questions:
            raise ValueError("A practice session needs at least one question.")
        self.questions = questions
        self.seconds_per_question = max(5, int(seconds_per_question))
        self._clock = clock
        self._index = 0
        self._answers: list[PracticeAnswer] = []
        self._question_start: float | None = None
        self._session_start = self._clock()
        self._finished = False

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def current_index(self) -> int:
        return self._index

    @property
    def finished(self) -> bool:
        return self._finished

    @property
    def current_question(self) -> PracticeQuestion | None:
        if self._finished or self._index >= self.total:
            return None
        return self.questions[self._index]

    def start_current_question(self) -> None:
        if not self._finished:
            self._question_start = self._clock()

    def seconds_remaining(self) -> int:
        if self._question_start is None or self._finished:
            return self.seconds_per_question
        elapsed = self._clock() - self._question_start
        return max(0, int(round(self.seconds_per_question - elapsed)))

    def submit_answer(self, selected_index: int | None) -> PracticeAnswer:
        """Record an answer (None = skipped/timed out) and advance to the next question."""
        if self._finished or self._index >= self.total:
            raise RuntimeError("Practice session already finished.")

        question = self.questions[self._index]
        start = self._question_start if self._question_start is not None else self._clock()
        elapsed = max(0.0, self._clock() - start)
        correct = selected_index is not None and selected_index == question.answer_index

        answer = PracticeAnswer(
            question_index=self._index,
            selected_index=selected_index,
            correct=correct,
            time_taken_seconds=round(elapsed, 2),
        )
        self._answers.append(answer)
        self._index += 1
        self._question_start = None
        if self._index >= self.total:
            self._finished = True
        return answer

    def finish_early(self) -> None:
        self._finished = True

    def result(self) -> PracticeResult:
        correct = sum(1 for a in self._answers if a.correct)
        answered = len(self._answers)
        skipped = sum(1 for a in self._answers if a.selected_index is None)
        elapsed = self._clock() - self._session_start
        return PracticeResult(
            total=self.total,
            correct=correct,
            skipped=skipped + max(0, self.total - answered),
            elapsed_seconds=round(elapsed, 1),
            answers=list(self._answers),
        )

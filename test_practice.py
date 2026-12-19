"""Tests for timed practice-mode scoring and timer logic."""

from __future__ import annotations

import unittest

import conftest_helpers  # noqa: F401

from practice import PracticeQuestion, PracticeSession, questions_from_ai_payload


def q(answer=1):
    return PracticeQuestion("2+2?", ["3", "4", "5", "6"], answer)


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class PracticeTests(unittest.TestCase):
    def test_scoring_correct_wrong_skip(self) -> None:
        clock = FakeClock()
        session = PracticeSession([q(1), q(2), q(0)], seconds_per_question=30, clock=clock)

        session.start_current_question(); clock.advance(5)
        session.submit_answer(1)  # correct
        session.start_current_question(); clock.advance(3)
        session.submit_answer(3)  # wrong
        session.start_current_question(); clock.advance(2)
        session.submit_answer(None)  # skipped

        self.assertTrue(session.finished)
        result = session.result()
        self.assertEqual((result.total, result.correct, result.wrong, result.skipped), (3, 1, 1, 1))
        self.assertAlmostEqual(result.score_percent, 33.3, places=1)
        self.assertEqual(result.average_time_seconds, round((5 + 3 + 2) / 3, 1))

    def test_timeout_counts_as_skipped_via_none(self) -> None:
        clock = FakeClock()
        session = PracticeSession([q(0)], seconds_per_question=10, clock=clock)
        session.start_current_question()
        clock.advance(15)
        self.assertEqual(session.seconds_remaining(), 0)
        session.submit_answer(None)
        self.assertEqual(session.result().skipped, 1)

    def test_seconds_remaining_counts_down(self) -> None:
        clock = FakeClock()
        session = PracticeSession([q(0), q(0)], seconds_per_question=20, clock=clock)
        session.start_current_question()
        self.assertEqual(session.seconds_remaining(), 20)
        clock.advance(7)
        self.assertEqual(session.seconds_remaining(), 13)

    def test_finish_early_counts_remaining_as_skipped(self) -> None:
        clock = FakeClock()
        session = PracticeSession([q(0), q(0), q(0)], seconds_per_question=30, clock=clock)
        session.start_current_question()
        session.submit_answer(0)
        session.finish_early()
        result = session.result()
        self.assertEqual(result.total, 3)
        self.assertEqual(result.correct, 1)
        self.assertEqual(result.skipped, 2)

    def test_cannot_submit_after_finished(self) -> None:
        session = PracticeSession([q(0)], clock=FakeClock())
        session.submit_answer(0)
        with self.assertRaises(RuntimeError):
            session.submit_answer(0)

    def test_requires_at_least_one_question(self) -> None:
        with self.assertRaises(ValueError):
            PracticeSession([])

    def test_questions_from_ai_payload(self) -> None:
        items = [{"question": "Q", "options": ["a", "b"], "answer_index": 1, "explanation": "e"}]
        converted = questions_from_ai_payload(items)
        self.assertEqual(converted[0].answer_index, 1)
        self.assertEqual(converted[0].options, ["a", "b"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import services as account_services
from ai_grading import services as ai
from ai_grading.models import AIGradingJob
from ai_grading.validators import AIValidationError, validate_grading_result
from classrooms import services as class_services
from classrooms.models import Classroom
from examinations import services as exam_services
from examinations.models import Examination, ExamAttempt, StudentAnswer
from grading.models import GradingHistory

User = get_user_model()


def make_teacher(username="t1"):
    t = account_services.create_teacher(username=username, password="Str0ng!Pass99",
                                        first_name="علی", last_name="معلم")
    t.teacher_profile.must_change_password = False
    t.teacher_profile.save(update_fields=["must_change_password"])
    return t


def make_student(username="s1"):
    return User.objects.create_user(username, password="Str0ng!Pass99", role=User.Role.STUDENT,
                                    first_name="سارا", last_name="احمدی")


@override_settings(AI_ESSAY_GRADING={**__import__("django.conf", fromlist=["settings"]).settings.AI_ESSAY_GRADING, "MOCK": True})
class AITests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.exam = Examination.objects.create(classroom=self.c, created_by=self.t, title="آزمون",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=2),
                                               duration_minutes=30, is_published=True)
        self.essay = exam_services.save_question(
            exam=self.exam, data={"order": 1, "kind": "essay", "text": "توضیح دهید", "score": Decimal("10"),
                                  "expected_answer": "پاسخ استاندارد", "rubric": "معیار", "allow_text": True})

    def _attempt_with_answer(self, text="پاسخ دانش‌آموز"):
        a = exam_services.start_attempt(student=self.s, exam=self.exam)
        ans = a.answers.first()
        exam_services.save_answer(attempt=a, question=self.essay, text=text)
        exam_services.finalize_attempt(a)
        return a, ans

    def test_enqueue_idempotent(self):
        a, ans = self._attempt_with_answer()
        ai.enqueue_for_answer(ans)
        self.assertEqual(AIGradingJob.objects.filter(answer=ans).count(), 1)

    def test_mcq_never_enqueued(self):
        exam_services.save_question(exam=self.exam, data={"order": 2, "kind": "mcq", "text": "۲+۲", "score": Decimal("5")},
                                    options={1: "۳", 2: "۴", 3: "۵", 4: "۶", "correct": 2})
        a = exam_services.start_attempt(student=self.s, exam=self.exam)
        exam_services.finalize_attempt(a)
        self.assertEqual(AIGradingJob.objects.filter(answer__question__kind="mcq").count(), 0)

    def test_mock_grades_and_applies(self):
        a, ans = self._attempt_with_answer()
        ai.process_pending()
        ans.refresh_from_db(); a.refresh_from_db()
        self.assertEqual(ans.ai_score, Decimal("5"))
        self.assertEqual(ans.final_score, Decimal("5"))
        self.assertEqual(a.essay_score, Decimal("5"))
        self.assertTrue(GradingHistory.objects.filter(object_id=ans.pk, reason="ai_suggestion").exists())

    def test_empty_answer_zero_no_job(self):
        a = exam_services.start_attempt(student=self.s, exam=self.exam)
        exam_services.finalize_attempt(a)
        ans = a.answers.first()
        self.assertEqual(ans.final_score, Decimal("0"))
        self.assertEqual(AIGradingJob.objects.count(), 0)

    def test_invalid_json_fails_no_score(self):
        a, ans = self._attempt_with_answer()
        with patch("ai_grading.services.get_provider") as gp:
            gp.return_value.grade.return_value = "not json"
            ai.process_pending()
        ans.refresh_from_db()
        self.assertIsNone(ans.final_score)
        job = AIGradingJob.objects.get(answer=ans)
        self.assertIn(job.status, ["pending", "failed"])

    def test_out_of_range_rejected(self):
        with self.assertRaises(AIValidationError):
            validate_grading_result('{"score": 99, "reason": "x", "feedback": "y"}', max_score=10)

    def test_valid_json_accepted(self):
        out = validate_grading_result('{"score": 7.5, "reason": "x", "feedback": "y", "criteria_coverage": 80}', max_score=10)
        self.assertEqual(out["score"], 7.5)

    def test_claim_no_duplicate(self):
        a, ans = self._attempt_with_answer()
        j1 = ai.claim_next_job()
        j2 = ai.claim_next_job()
        self.assertIsNotNone(j1)
        self.assertIsNone(j2)

    def test_retry_reset(self):
        a, ans = self._attempt_with_answer()
        job = AIGradingJob.objects.get(answer=ans)
        job.status = "failed"; job.attempts = 3; job.save()
        ai.enqueue_for_answer(ans, reset=True)
        job.refresh_from_db()
        self.assertEqual(job.status, "pending")
        self.assertEqual(job.attempts, 0)

    @override_settings(AI_RATE_LIMIT={"REQUESTS_PER_MINUTE": 1, "REQUESTS_PER_HOUR": 100})
    def test_rate_limit(self):
        a1, ans1 = self._attempt_with_answer()
        s2 = make_student("s2"); class_services.join_classroom(student=s2, classroom=self.c)
        a2 = exam_services.start_attempt(student=s2, exam=self.exam)
        exam_services.save_answer(attempt=a2, question=self.essay, text="پاسخ ۲")
        exam_services.finalize_attempt(a2)
        processed = ai.process_pending()
        self.assertEqual(processed, 1)


class TeacherReviewTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.exam = Examination.objects.create(classroom=self.c, created_by=self.t, title="آزمون",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=2),
                                               duration_minutes=30, is_published=True, total_score=10)
        self.essay = exam_services.save_question(
            exam=self.exam, data={"order": 1, "kind": "essay", "text": "توضیح", "score": Decimal("10"),
                                  "expected_answer": "استاندارد", "allow_text": True})
        self.a = exam_services.start_attempt(student=self.s, exam=self.exam)
        exam_services.save_answer(attempt=self.a, question=self.essay, text="پاسخ")
        exam_services.finalize_attempt(self.a)
        self.ans = self.a.answers.first()

    def test_manual_grade_and_history(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.client.post(reverse("exams:answer_grade", kwargs={"pk": self.exam.pk, "answer_id": self.ans.pk}),
                         {"score": "8.00", "feedback": "خوب"})
        self.ans.refresh_from_db(); self.a.refresh_from_db()
        self.assertEqual(self.ans.final_score, Decimal("8"))
        self.assertEqual(self.a.essay_score, Decimal("8"))
        self.assertTrue(GradingHistory.objects.filter(object_id=self.ans.pk, reason="manual").exists())

    def test_out_of_range_manual_rejected(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.client.post(reverse("exams:answer_grade", kwargs={"pk": self.exam.pk, "answer_id": self.ans.pk}),
                         {"score": "15", "feedback": ""})
        self.ans.refresh_from_db()
        self.assertIsNone(self.ans.final_score)

    def test_other_teacher_404(self):
        make_teacher("t2"); self.client.login(username="t2", password="Str0ng!Pass99")
        r = self.client.get(reverse("exams:attempt_review", kwargs={"pk": self.exam.pk, "attempt_id": self.a.pk}))
        self.assertEqual(r.status_code, 404)

    def test_report_stats(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.client.post(reverse("exams:answer_grade", kwargs={"pk": self.exam.pk, "answer_id": self.ans.pk}),
                         {"score": "8", "feedback": ""})
        r = self.client.get(reverse("exams:report", kwargs={"pk": self.exam.pk}))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["stats"]["participants"], 1)
        self.assertEqual(r.context["stats"]["absentees"], 0)
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts import services as account_services
from attendance.models import AttendanceRequest, AttendanceSubmission
from classrooms import services as class_services
from classrooms.models import Classroom
from examinations import services
from examinations.models import Examination, Question, ExamAttempt

User = get_user_model()


def fmt(dt):
    return timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")


def make_teacher(username="t1"):
    t = account_services.create_teacher(username=username, password="Str0ng!Pass99",
                                        first_name="علی", last_name="معلم")
    t.teacher_profile.must_change_password = False
    t.teacher_profile.save(update_fields=["must_change_password"])
    return t


def make_student(username="s1"):
    return User.objects.create_user(username, password="Str0ng!Pass99", role=User.Role.STUDENT,
                                    first_name="سارا", last_name="احمدی")


def mcq_data(**over):
    d = {"order": 1, "kind": "mcq", "text": "۲+۲؟", "score": "5.00",
         "option_1": "۳", "option_2": "۴", "option_3": "۵", "option_4": "۶", "correct_option": "2"}
    d.update(over)
    return d


class BuilderTests(TestCase):
    def setUp(self):
        self.t1 = make_teacher("t1"); self.t2 = make_teacher("t2")
        self.c = Classroom.objects.create(teacher=self.t1, name="A10")
        self.exam = Examination.objects.create(classroom=self.c, created_by=self.t1, title="آزمون ۱",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=2),
                                               duration_minutes=30, is_published=True)

    def test_create_mcq_with_correct(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        r = self.client.post(reverse("exams:question_create", kwargs={"pk": self.exam.pk}), mcq_data())
        self.assertEqual(r.status_code, 302)
        q = self.exam.questions.first()
        self.assertEqual(q.options.count(), 4)
        self.assertEqual(q.options.filter(is_correct=True).count(), 1)
        self.assertEqual(q.options.get(is_correct=True).order, 2)

    def test_mcq_requires_four_options(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        r = self.client.post(reverse("exams:question_create", kwargs={"pk": self.exam.pk}), mcq_data(option_4=""))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.exam.questions.count(), 0)

    def test_other_teacher_404(self):
        self.client.login(username="t2", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("exams:detail", kwargs={"pk": self.exam.pk})).status_code, 404)

    def test_student_system_403(self):
        make_student("s1"); self.client.login(username="s1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("exams:list")).status_code, 403)

    def test_delete_with_attempts_unpublishes(self):
        s = make_student(); class_services.join_classroom(student=s, classroom=self.c)
        services.start_attempt(student=s, exam=self.exam)
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.client.post(reverse("exams:delete", kwargs={"pk": self.exam.pk}))
        self.exam.refresh_from_db()
        self.assertTrue(Examination.objects.filter(pk=self.exam.pk).exists())
        self.assertFalse(self.exam.is_published)


class AttemptTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.exam = Examination.objects.create(classroom=self.c, created_by=self.t, title="آزمون",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=2),
                                               duration_minutes=30, is_published=True, max_attempts=2)
        self.q = services.save_question(exam=self.exam, data={"order": 1, "kind": "mcq", "text": "۲+۲؟", "score": Decimal("5")},
                                        options={1: "۳", 2: "۴", 3: "۵", 4: "۶", "correct": 2})

    def test_start_creates_answers_and_expiry(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        self.assertEqual(a.answers.count(), 1)
        self.assertLessEqual(a.expires_at, self.exam.ends_at)

    def test_attempts_limit(self):
        for _ in range(2):
            a = services.start_attempt(student=self.s, exam=self.exam)
            services.finalize_attempt(a)
        with self.assertRaises(services.AttemptsExhaustedError):
            services.start_attempt(student=self.s, exam=self.exam)

    def test_attendance_gate(self):
        req = AttendanceRequest.objects.create(classroom=self.c, title="حضور",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=1))
        self.exam.require_attendance = True; self.exam.attendance_request = req; self.exam.save()
        with self.assertRaises(services.AttendanceRequiredError):
            services.start_attempt(student=self.s, exam=self.exam)
        AttendanceSubmission.objects.create(request=req, student=self.s, status="finalized", finalized_at=timezone.now())
        services.start_attempt(student=self.s, exam=self.exam)

    def test_non_member_blocked(self):
        other = make_student("s2")
        with self.assertRaises(services.NotClassMemberError):
            services.start_attempt(student=other, exam=self.exam)

    def test_option_api_no_correct_leak(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        self.client.login(username="s1", password="Str0ng!Pass99")
        r = self.client.get(reverse("exam_api:option", args=[a.pk, self.q.pk, 2]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "۴")
        self.assertNotIn("is_correct", r.json())

    def test_option_api_other_student_404(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        make_student("s2"); self.client.login(username="s2", password="Str0ng!Pass99")
        r = self.client.get(reverse("exam_api:option", args=[a.pk, self.q.pk, 1]))
        self.assertEqual(r.status_code, 404)

    def test_submit_autogrades_mcq(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        services.save_answer(attempt=a, question=self.q, selected_option=2)
        services.finalize_attempt(a)
        a.refresh_from_db()
        self.assertEqual(a.mcq_score, Decimal("5"))
        self.assertEqual(a.status, "submitted")
        self.assertTrue(a.results_visible)

    def test_wrong_answer_zero(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        services.save_answer(attempt=a, question=self.q, selected_option=1)
        services.finalize_attempt(a)
        a.refresh_from_db()
        self.assertEqual(a.mcq_score, Decimal("0"))

    def test_expired_finalized(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        a.expires_at = timezone.now() - timedelta(seconds=1); a.save()
        with self.assertRaises(services.AttemptNotActiveError):
            services.ensure_active(a)
        a.refresh_from_db()
        self.assertEqual(a.status, "expired")

    def test_manual_results_hidden(self):
        self.exam.results_policy = "manual"; self.exam.results_published = False; self.exam.save()
        a = services.start_attempt(student=self.s, exam=self.exam)
        services.finalize_attempt(a)
        self.assertFalse(services.results_visible(a))

    def test_player_html_no_correct_key(self):
        a = services.start_attempt(student=self.s, exam=self.exam)
        self.client.login(username="s1", password="Str0ng!Pass99")
        r = self.client.get(reverse("my_exams:player", args=[a.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "is_correct")
        self.assertNotContains(r, "۴")   # گزینه‌ها در HTML اولیه نیستند؛ فقط با API می‌آیند

    def test_shuffle_deterministic(self):
        self.exam.shuffle_questions = True; self.exam.save()
        services.save_question(exam=self.exam, data={"order": 2, "kind": "mcq", "text": "س۲", "score": Decimal("5")},
                               options={1: "a", 2: "b", 3: "c", 4: "d", "correct": 1})
        a = services.start_attempt(student=self.s, exam=self.exam)
        self.assertEqual([q.pk for q in services.ordered_questions(a)],
                         [q.pk for q in services.ordered_questions(a)])
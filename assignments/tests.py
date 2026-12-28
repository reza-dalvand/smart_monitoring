import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import services as account_services
from assignments import services
from assignments.models import Assignment, AssignmentSubmission
from attendance.models import AttendanceRequest, AttendanceSubmission
from classrooms import services as class_services
from classrooms.models import Classroom
from grading.models import Grade, GradingHistory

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


def png_bytes():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buf, format="PNG")
    return buf.getvalue()


def assignment_payload(classroom, **over):
    now = timezone.now()
    data = {"classroom": classroom.pk, "title": "تکلیف ۱", "description": "",
            "published_at": fmt(now - timedelta(hours=1)), "due_at": fmt(now + timedelta(days=2)),
            "total_score": "20.00", "allow_files": "on", "allow_text": "on",
            "allow_resubmission": "on", "is_active": "on"}
    data.update(over)
    return data


class TeacherAssignmentTests(TestCase):
    def setUp(self):
        self.t1 = make_teacher("t1"); self.t2 = make_teacher("t2")
        self.c1 = Classroom.objects.create(teacher=self.t1, name="A10")
        self.a1 = Assignment.objects.create(classroom=self.c1, created_by=self.t1, title="تکلیف ۱",
                                            due_at=timezone.now() + timedelta(days=2))

    def test_create(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        r = self.client.post(reverse("assignments:create"), assignment_payload(self.c1, title="جدید"))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Assignment.objects.filter(classroom=self.c1, title="جدید").exists())

    def test_other_teacher_404(self):
        self.client.login(username="t2", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("assignments:detail", kwargs={"pk": self.a1.pk})).status_code, 404)

    def test_student_system_403(self):
        make_student("s1"); self.client.login(username="s1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("assignments:list")).status_code, 403)
        self.client.logout()
        User.objects.create_user("boss", password="Str0ng!Pass99", role=User.Role.SYSTEM)
        self.client.login(username="boss", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("assignments:list")).status_code, 403)

    def test_delete_with_submission_deactivates(self):
        s = make_student(); class_services.join_classroom(student=s, classroom=self.c1)
        services.submit_assignment(student=s, assignment=self.a1, text="پاسخ")
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.client.post(reverse("assignments:delete", kwargs={"pk": self.a1.pk}))
        self.a1.refresh_from_db()
        self.assertTrue(Assignment.objects.filter(pk=self.a1.pk).exists())
        self.assertFalse(self.a1.is_active)

    def test_require_attendance_without_request_rejected(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        r = self.client.post(reverse("assignments:create"),
                             assignment_payload(self.c1, require_attendance="on"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Assignment.objects.filter(title="تکلیف ۱", require_attendance=True).exists())

    def test_both_allow_off_rejected(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        p = assignment_payload(self.c1); p.pop("allow_files"); p.pop("allow_text")
        r = self.client.post(reverse("assignments:create"), p)
        self.assertEqual(r.status_code, 200)


class StudentSubmissionTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.a = Assignment.objects.create(classroom=self.c, created_by=self.t, title="تکلیف",
                                           published_at=timezone.now() - timedelta(hours=1),
                                           due_at=timezone.now() + timedelta(days=2))

    def _post(self, files=None, text="پاسخ من"):
        self.client.login(username="s1", password="Str0ng!Pass99")
        data = {"text": text}
        if files:
            data["files"] = files
        return self.client.post(reverse("my_assignments:detail", kwargs={"pk": self.a.pk}), data)

    def test_submit_text_and_multiple_files(self):
        files = [SimpleUploadedFile("a.txt", b"hello", content_type="text/plain"),
                 SimpleUploadedFile("b.pdf", b"%PDF-1.4 test", content_type="application/pdf")]
        self._post(files=files)
        sub = AssignmentSubmission.objects.get(assignment=self.a, student=self.s)
        self.assertEqual(sub.files.count(), 2)
        self.assertEqual(sub.submit_count, 1)

    def test_submit_image_valid(self):
        self._post(files=[SimpleUploadedFile("c.png", png_bytes(), content_type="image/png")])
        self.assertEqual(AssignmentSubmission.objects.get(assignment=self.a, student=self.s).files.count(), 1)

    def test_deadline_blocks(self):
        self.a.due_at = timezone.now() - timedelta(hours=1); self.a.save()
        self._post()
        self.assertFalse(AssignmentSubmission.objects.filter(assignment=self.a, student=self.s).exists())

    def test_resubmission_allowed(self):
        self._post(text="اول")
        self._post(text="دوم", files=[SimpleUploadedFile("n.txt", b"new")])
        sub = AssignmentSubmission.objects.get(assignment=self.a, student=self.s)
        self.assertEqual(sub.submit_count, 2)
        self.assertEqual(sub.text, "دوم")
        self.assertEqual(sub.files.count(), 1)

    def test_resubmission_not_allowed(self):
        self.a.allow_resubmission = False; self.a.save()
        self._post(text="اول")
        self._post(text="دوم")
        sub = AssignmentSubmission.objects.get(assignment=self.a, student=self.s)
        self.assertEqual(sub.submit_count, 1)
        self.assertEqual(sub.text, "اول")

    def test_bad_extension_rejected(self):
        self._post(files=[SimpleUploadedFile("evil.exe", b"MZ...")])
        self.assertFalse(AssignmentSubmission.objects.filter(assignment=self.a, student=self.s).exists())

    @override_settings(UPLOAD_MAX_DOCUMENT_MB=1)
    def test_oversize_rejected(self):
        self._post(files=[SimpleUploadedFile("big.txt", b"x" * (1024 * 1024 + 1))])
        self.assertFalse(AssignmentSubmission.objects.filter(assignment=self.a, student=self.s).exists())

    def test_attendance_gate(self):
        req = AttendanceRequest.objects.create(classroom=self.c, title="حضور",
                                               starts_at=timezone.now() - timedelta(hours=1),
                                               ends_at=timezone.now() + timedelta(hours=1))
        self.a.require_attendance = True; self.a.attendance_request = req; self.a.save()
        self._post()
        self.assertFalse(AssignmentSubmission.objects.filter(assignment=self.a, student=self.s).exists())
        AttendanceSubmission.objects.create(request=req, student=self.s, status="finalized",
                                            finalized_at=timezone.now())
        self._post()
        self.assertTrue(AssignmentSubmission.objects.filter(assignment=self.a, student=self.s).exists())

    def test_non_member_blocked(self):
        other = make_student("s2")
        with self.assertRaises(services.NotClassMemberError):
            services.submit_assignment(student=other, assignment=self.a, text="x")

    def test_list_only_own_class(self):
        c2 = Classroom.objects.create(teacher=self.t, name="B10")
        Assignment.objects.create(classroom=c2, created_by=self.t, title="دیگر",
                                  due_at=timezone.now() + timedelta(days=1))
        self.client.login(username="s1", password="Str0ng!Pass99")
        r = self.client.get(reverse("my_assignments:list"))
        self.assertContains(r, "تکلیف")
        self.assertNotContains(r, "دیگر")


class DownloadTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.a = Assignment.objects.create(classroom=self.c, created_by=self.t, title="ت",
                                           due_at=timezone.now() + timedelta(days=1))
        sub = services.submit_assignment(student=self.s, assignment=self.a,
                                         files=[SimpleUploadedFile("a.txt", b"hello")])
        self.f = sub.files.first()

    def test_owner_ok(self):
        self.client.login(username="s1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("my_assignments:file_download", kwargs={"pk": self.f.pk})).status_code, 200)

    def test_teacher_ok(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("assignments:file_download", kwargs={"pk": self.f.pk})).status_code, 200)

    def test_other_student_403(self):
        make_student("s2"); self.client.login(username="s2", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("my_assignments:file_download", kwargs={"pk": self.f.pk})).status_code, 403)

    def test_anonymous_redirect(self):
        self.assertEqual(self.client.get(reverse("assignments:file_download", kwargs={"pk": self.f.pk})).status_code, 302)


class GradingTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.a = Assignment.objects.create(classroom=self.c, created_by=self.t, title="ت", total_score=20,
                                           due_at=timezone.now() + timedelta(days=1))
        self.sub = services.submit_assignment(student=self.s, assignment=self.a, text="پاسخ")

    def _grade(self, score, feedback="خوب"):
        self.client.login(username="t1", password="Str0ng!Pass99")
        return self.client.post(reverse("assignments:grade", kwargs={"pk": self.a.pk, "submission_pk": self.sub.pk}),
                                {"score": score, "feedback": feedback})

    def test_record_grade_and_feedback(self):
        self._grade("15.00", "آفرین")
        g = Grade.objects.get(submission=self.sub)
        self.assertEqual(str(g.score), "15.00")
        self.assertEqual(g.feedback, "آفرین")

    def test_out_of_range_rejected(self):
        self._grade("25.00")
        self.assertFalse(Grade.objects.filter(submission=self.sub).exists())

    def test_grade_edit_history(self):
        self._grade("10.00"); self._grade("15.00")
        hist = GradingHistory.objects.filter(object_id=self.sub.pk).order_by("created_at")
        self.assertEqual(hist.count(), 2)
        self.assertEqual(str(hist.last().new_score), "15.00")
        self.assertEqual(str(hist.last().old_score), "10.00")

    def test_other_teacher_cannot_grade(self):
        make_teacher("t2"); self.client.login(username="t2", password="Str0ng!Pass99")
        r = self.client.post(reverse("assignments:grade", kwargs={"pk": self.a.pk, "submission_pk": self.sub.pk}),
                             {"score": "10", "feedback": ""})
        self.assertEqual(r.status_code, 404)

    def test_resubmission_clears_grade(self):
        self._grade("12.00")
        services.submit_assignment(student=self.s, assignment=self.a, text="پاسخ جدید")
        self.assertFalse(Grade.objects.filter(submission=self.sub).exists())
        self.assertTrue(GradingHistory.objects.filter(object_id=self.sub.pk, reason="resubmission").exists())
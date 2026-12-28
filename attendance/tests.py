import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import services as account_services
from attendance import services
from attendance.models import AttendanceRequest, AttendanceSubmission, AttendanceHistory
from classrooms import services as class_services
from classrooms.models import Classroom

User = get_user_model()


def png():
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(b, format="PNG"); return b.getvalue()


def img(name="a.png"):
    return SimpleUploadedFile(name, png(), content_type="image/png")


def make_teacher(u="t1"):
    t = account_services.create_teacher(username=u, password="Str0ng!Pass99", first_name="علی", last_name="معلم")
    t.teacher_profile.must_change_password = False; t.teacher_profile.save(); return t


def make_student(u="s1"):
    return User.objects.create_user(u, password="Str0ng!Pass99", role=User.Role.STUDENT, first_name="س", last_name="ا")


class AttendanceTests(TestCase):
    def setUp(self):
        self.t = make_teacher(); self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = make_student(); class_services.join_classroom(student=self.s, classroom=self.c)
        self.req = AttendanceRequest.objects.create(classroom=self.c, title="حضور",
                                                    starts_at=timezone.now() - timedelta(hours=1),
                                                    ends_at=timezone.now() + timedelta(hours=1))

    def _sub(self):
        return services.get_or_create_submission(student=self.s, request=self.req)

    def test_upload_multiple_and_finalize_locks(self):
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img("a.png"), img("b.png")])
        self.assertEqual(sub.images.count(), 2)
        services.finalize(student=self.s, submission=sub)
        with self.assertRaises(services.SubmissionLockedError):
            services.add_images(student=self.s, submission=sub, files=[img()])
        with self.assertRaises(services.SubmissionLockedError):
            services.remove_image(student=self.s, submission=sub, image_id=sub.images.first().pk)

    def test_finalize_requires_image(self):
        sub = self._sub()
        with self.assertRaises(services.EmptySubmissionError):
            services.finalize(student=self.s, submission=sub)

    def test_remove_before_finalize(self):
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img()])
        services.remove_image(student=self.s, submission=sub, image_id=sub.images.first().pk)
        self.assertEqual(sub.images.count(), 0)

    def test_reopen_by_teacher(self):
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img()])
        services.finalize(student=self.s, submission=sub)
        services.reopen_submission(actor=self.t, submission=sub)
        sub.refresh_from_db()
        self.assertEqual(sub.status, "draft")
        self.assertEqual(sub.revision, 1)
        services.add_images(student=self.s, submission=sub, files=[img("c.png")])
        services.finalize(student=self.s, submission=sub)
        self.assertEqual(sub.status, "finalized")

    def test_verdict_and_history(self):
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img()])
        services.finalize(student=self.s, submission=sub)
        services.set_verdict(actor=self.t, submission=sub, verdict="present")
        sub.refresh_from_db()
        self.assertEqual(sub.verdict, "present")
        self.assertTrue(AttendanceHistory.objects.filter(submission=sub, action="verdict_set").exists())

    def test_gate_opens_after_finalize(self):
        from assignments.models import Assignment
        a = Assignment.objects.create(classroom=self.c, created_by=self.t, title="ت",
                                      due_at=timezone.now() + timedelta(days=1),
                                      require_attendance=True, attendance_request=self.req)
        self.assertFalse(services.gate_passed(student=self.s, activity=a))
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img()])
        services.finalize(student=self.s, submission=sub)
        self.assertTrue(services.gate_passed(student=self.s, activity=a))

    def test_non_member_blocked(self):
        other = make_student("s2")
        with self.assertRaises(services.NotClassMemberError):
            services.get_or_create_submission(student=other, request=self.req)

    def test_outside_window_blocked(self):
        self.req.ends_at = timezone.now() - timedelta(minutes=1); self.req.save()
        with self.assertRaises(services.RequestUnavailableError):
            services.get_or_create_submission(student=self.s, request=self.req)

    def test_image_access_control(self):
        sub = self._sub()
        services.add_images(student=self.s, submission=sub, files=[img()])
        image = sub.images.first()
        self.client.login(username="s1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("my_attendance:image", kwargs={"pk": image.pk})).status_code, 200)
        self.client.logout(); self.client.login(username="t1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("attendance:image", kwargs={"pk": image.pk})).status_code, 200)
        self.client.logout(); make_student("s2"); self.client.login(username="s2", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("my_attendance:image", kwargs={"pk": image.pk})).status_code, 403)

    def test_student_cannot_set_verdict(self):
        sub = self._sub()
        self.client.login(username="s1", password="Str0ng!Pass99")
        r = self.client.post(reverse("attendance:review", kwargs={"pk": self.req.pk, "sub_id": sub.pk}),
                             {"verdict": "present"})
        self.assertEqual(r.status_code, 403)

    def test_other_teacher_404(self):
        make_teacher("t2"); self.client.login(username="t2", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("attendance:detail", kwargs={"pk": self.req.pk})).status_code, 404)
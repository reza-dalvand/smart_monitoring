from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
import io

from accounts import services as account_services
from attendance import services as att
from attendance.models import AttendanceRequest
from classrooms import services as class_services
from classrooms.models import Classroom
from face import services as face
from face.models import AttendanceFaceCheck

User = get_user_model()


def png():
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (10, 10), "red").save(b, format="PNG"); return b.getvalue()


@override_settings(FACE_ENABLED=True, FACE_MOCK=True, FACE_MATCH_THRESHOLD=0.45)
class FaceTests(TestCase):
    def setUp(self):
        self.t = account_services.create_teacher(username="t1", password="Str0ng!Pass99", first_name="ع", last_name="م")
        self.c = Classroom.objects.create(teacher=self.t, name="A10")
        self.s = User.objects.create_user("s1", password="Str0ng!Pass99", role=User.Role.STUDENT, first_name="س", last_name="ا")
        class_services.join_classroom(student=self.s, classroom=self.c)
        self.req = AttendanceRequest.objects.create(classroom=self.c, title="ح",
                                                    starts_at=timezone.now() - timedelta(hours=1),
                                                    ends_at=timezone.now() + timedelta(hours=1))

    def _finalize(self, with_ref=True):
        if with_ref:
            face.enroll_reference(student=self.s, file=SimpleUploadedFile("r.png", png(), "image/png"))
        sub = att.get_or_create_submission(student=self.s, request=self.req)
        att.add_images(student=self.s, submission=sub, files=[SimpleUploadedFile("a.png", png(), "image/png")])
        att.finalize(student=self.s, submission=sub)
        return sub

    def test_check_created_and_processed(self):
        sub = self._finalize()
        self.assertTrue(AttendanceFaceCheck.objects.filter(submission=sub).exists())
        face.process_pending()
        check = AttendanceFaceCheck.objects.get(submission=sub)
        self.assertEqual(check.status, "done")
        self.assertTrue(check.matched)

    def test_no_reference_skipped(self):
        sub = self._finalize(with_ref=False)
        check = AttendanceFaceCheck.objects.get(submission=sub)
        self.assertEqual(check.status, "skipped")

    def test_face_never_changes_verdict(self):
        sub = self._finalize()
        face.process_pending()
        sub.refresh_from_db()
        self.assertEqual(sub.verdict, "pending")

    @override_settings(FACE_ENABLED=False)
    def test_disabled_no_check(self):
        sub = self._finalize()
        self.assertFalse(AttendanceFaceCheck.objects.filter(submission=sub).exists())
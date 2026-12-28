from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts import services
from classrooms.models import Classroom, ClassroomMembership

User = get_user_model()


def make_teacher(username="t1", password="Str0ng!Pass99"):
    return services.create_teacher(username=username, password=password,
                                   first_name="علی", last_name="معلم")


class RegistrationTests(TestCase):
    def test_public_registration_creates_student_only(self):
        self.client.post(reverse("accounts:register"), {
            "username": "s1", "first_name": "سارا", "last_name": "احمدی",
            "password1": "Str0ng!Pass99", "password2": "Str0ng!Pass99",
            "role": "teacher", "is_staff": "1",          # تلاش برای دستکاری
        })
        u = User.objects.get(username="s1")
        self.assertEqual(u.role, User.Role.STUDENT)
        self.assertFalse(u.is_staff)
        self.assertFalse(u.is_superuser)

    def test_names_required(self):
        r = self.client.post(reverse("accounts:register"), {
            "username": "s2", "password1": "Str0ng!Pass99", "password2": "Str0ng!Pass99"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="s2").exists())

    def test_password_hashed(self):
        self.client.post(reverse("accounts:register"), {
            "username": "s3", "first_name": "الف", "last_name": "ب",
            "password1": "Str0ng!Pass99", "password2": "Str0ng!Pass99"})
        u = User.objects.get(username="s3")
        self.assertNotEqual(u.password, "Str0ng!Pass99")
        self.assertTrue(u.check_password("Str0ng!Pass99"))


class SystemPanelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("boss", password="Str0ng!Pass99",
                                              role=User.Role.SYSTEM, first_name="مدیر", last_name="سیستم")

    def test_system_has_no_django_admin_access(self):
        self.assertFalse(self.admin.is_staff)
        self.client.login(username="boss", password="Str0ng!Pass99")
        self.assertNotEqual(self.client.get("/admin/").status_code, 200)

    def test_only_system_can_create_teacher(self):
        t1 = make_teacher("t1")
        t1.teacher_profile.must_change_password = False
        t1.teacher_profile.save(update_fields=["must_change_password"])
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("system:teacher_list")).status_code, 403)
        self.client.logout()
        self.client.login(username="boss", password="Str0ng!Pass99")
        r = self.client.post(reverse("system:teacher_create"), {
            "username": "t2", "first_name": "مریم", "last_name": "رضایی",
            "password1": "Str0ng!Pass99", "password2": "Str0ng!Pass99"})
        self.assertEqual(r.status_code, 302)
        t2 = User.objects.get(username="t2")
        self.assertEqual(t2.role, User.Role.TEACHER)
        self.assertTrue(t2.teacher_profile.must_change_password)

    def test_soft_delete_preserves_records_and_suspends_membership(self):
        t = make_teacher()
        s = User.objects.create_user("st", password="Str0ng!Pass99", role=User.Role.STUDENT,
                                     first_name="د", last_name="ش")
        c = Classroom.objects.create(teacher=t, name="A10")
        ClassroomMembership.objects.create(classroom=c, student=s)
        self.client.login(username="boss", password="Str0ng!Pass99")
        self.client.post(reverse("system:teacher_delete", args=[t.pk]))
        t.refresh_from_db(); c.refresh_from_db()
        m = ClassroomMembership.objects.get(student=s)
        self.assertFalse(t.is_active)
        self.assertIsNotNone(t.teacher_profile.deleted_at)
        self.assertFalse(c.is_active)
        self.assertEqual(m.status, "suspended")
        self.assertTrue(Classroom.objects.filter(pk=c.pk).exists())    # سوابق حفظ شد

    def test_release_allows_new_membership(self):
        t = make_teacher()
        s = User.objects.create_user("st", password="x", role=User.Role.STUDENT)
        c = Classroom.objects.create(teacher=t, name="A10")
        ClassroomMembership.objects.create(classroom=c, student=s)
        services.soft_delete_teacher(teacher=t)
        services.release_students(actor=self.admin, teacher=t)
        t2 = make_teacher("t2")
        c2 = Classroom.objects.create(teacher=t2, name="B10")
        ClassroomMembership.objects.create(classroom=c2, student=s)   # نباید خطا بدهد
        self.assertEqual(ClassroomMembership.objects.filter(student=s, status="active").count(), 1)


class MembershipConstraintTests(TestCase):
    def test_single_current_membership_enforced_by_db(self):
        t = make_teacher()
        s = User.objects.create_user("st", password="x", role=User.Role.STUDENT)
        c1 = Classroom.objects.create(teacher=t, name="A10")
        c2 = Classroom.objects.create(teacher=t, name="A11")
        ClassroomMembership.objects.create(classroom=c1, student=s)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ClassroomMembership.objects.create(classroom=c2, student=s)


class LoginSecurityTests(TestCase):
    def setUp(self):
        self.t = make_teacher()

    def test_inactive_teacher_cannot_login(self):
        services.set_teacher_active(teacher=self.t, active=False)
        ok = self.client.login(username="t1", password="Str0ng!Pass99")
        self.assertFalse(ok)

    def test_throttle_locks_after_max_failures(self):
        url = reverse("accounts:login")
        for _ in range(5):
            self.client.post(url, {"username": "t1", "password": "wrong"})
        r = self.client.post(url, {"username": "t1", "password": "Str0ng!Pass99"})
        self.assertContains(r, "تعداد تلاش")     # حتی رمز درست هم موقتاً قفل است

    def test_forced_password_change_flow(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        r = self.client.get(reverse("dashboard:home"))
        self.assertRedirects(r, reverse("accounts:password_change"))
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": "Str0ng!Pass99",
            "new_password1": "N3w!Str0ngPass77", "new_password2": "N3w!Str0ngPass77"})
        self.assertRedirects(r, reverse("dashboard:home"))
        self.t.teacher_profile.refresh_from_db()
        self.assertFalse(self.t.teacher_profile.must_change_password)

    def test_logout_requires_post(self):
        self.client.login(username="t1", password="Str0ng!Pass99")
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)

    def test_password_reset_forces_change_again(self):
        services.reset_teacher_password(teacher=self.t, new_password="An0ther!Pass55")
        self.t.teacher_profile.refresh_from_db()
        self.assertTrue(self.t.teacher_profile.must_change_password)
        self.assertTrue(self.t.check_password("An0ther!Pass55"))
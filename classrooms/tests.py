from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts import services as account_services
from classrooms import services
from classrooms.models import Classroom, ClassroomMembership

User = get_user_model()


def make_teacher(username="t1"):
    return account_services.create_teacher(username=username, password="Str0ng!Pass99",
                                           first_name="علی", last_name="معلم")


def make_student(username="s1"):
    return User.objects.create_user(username, password="Str0ng!Pass99", role=User.Role.STUDENT,
                                    first_name="سارا", last_name="احمدی")


def login(client, username):
    client.login(username=username, password="Str0ng!Pass99")


class TeacherClassManagementTests(TestCase):
    def setUp(self):
        self.t1 = make_teacher("t1")
        self.t2 = make_teacher("t2")
        for t in (self.t1, self.t2):
            t.teacher_profile.must_change_password = False
            t.teacher_profile.save(update_fields=["must_change_password"])
        self.c1 = Classroom.objects.create(teacher=self.t1, name="A10")

    def test_create_class_freeform_name(self):
        login(self.client, "t1")
        r = self.client.post(reverse("classrooms:create"), {"name": "کلاس شبکه", "description": ""})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Classroom.objects.filter(teacher=self.t1, name="کلاس شبکه").exists())

    def test_list_shows_only_own_classes(self):
        Classroom.objects.create(teacher=self.t2, name="B10")
        login(self.client, "t1")
        r = self.client.get(reverse("classrooms:list"))
        self.assertContains(r, "A10")
        self.assertNotContains(r, "B10")

    def test_cannot_access_other_teacher_class(self):
        login(self.client, "t2")
        for name, kwargs in [("classrooms:detail", {"pk": self.c1.pk}),
                             ("classrooms:edit", {"pk": self.c1.pk}),
                             ("classrooms:delete", {"pk": self.c1.pk})]:
            self.assertEqual(self.client.get(reverse(name, kwargs=kwargs)).status_code, 404)
        self.assertEqual(self.client.post(reverse("classrooms:toggle", kwargs={"pk": self.c1.pk})).status_code, 404)

    def test_system_and_student_forbidden(self):
        User.objects.create_user("boss", password="Str0ng!Pass99", role=User.Role.SYSTEM)
        login(self.client, "boss")
        self.assertEqual(self.client.get(reverse("classrooms:list")).status_code, 403)
        self.client.logout()
        make_student("s1")
        login(self.client, "s1")
        self.assertEqual(self.client.get(reverse("classrooms:list")).status_code, 403)

    def test_edit_class(self):
        login(self.client, "t1")
        self.client.post(reverse("classrooms:edit", kwargs={"pk": self.c1.pk}), {"name": "A11", "description": "x"})
        self.c1.refresh_from_db()
        self.assertEqual(self.c1.name, "A11")

    def test_duplicate_name_rejected(self):
        login(self.client, "t1")
        r = self.client.post(reverse("classrooms:create"), {"name": "A10", "description": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Classroom.objects.filter(teacher=self.t1, name="A10").count(), 1)

    def test_toggle(self):
        login(self.client, "t1")
        self.client.post(reverse("classrooms:toggle", kwargs={"pk": self.c1.pk}))
        self.c1.refresh_from_db(); self.assertFalse(self.c1.is_active)

    def test_delete_pristine_hard(self):
        login(self.client, "t1")
        self.client.post(reverse("classrooms:delete", kwargs={"pk": self.c1.pk}))
        self.assertFalse(Classroom.objects.filter(pk=self.c1.pk).exists())

    def test_delete_with_records_deactivates(self):
        s = make_student()
        ClassroomMembership.objects.create(classroom=self.c1, student=s)
        login(self.client, "t1")
        self.client.post(reverse("classrooms:delete", kwargs={"pk": self.c1.pk}))
        self.c1.refresh_from_db()
        self.assertTrue(Classroom.objects.filter(pk=self.c1.pk).exists())
        self.assertFalse(self.c1.is_active)

    def test_remove_student_by_teacher(self):
        s = make_student()
        ClassroomMembership.objects.create(classroom=self.c1, student=s)
        login(self.client, "t1")
        self.client.post(reverse("classrooms:remove_student", kwargs={"pk": self.c1.pk, "student_pk": s.pk}))
        m = ClassroomMembership.objects.get(classroom=self.c1, student=s)
        self.assertEqual(m.status, "removed")
        self.assertIsNotNone(m.removed_at)
        self.assertEqual(m.removed_by, self.t1)
        self.assertEqual(services.onboarding_state(s), "free")

    def test_cannot_remove_from_other_teacher_class(self):
        s = make_student()
        ClassroomMembership.objects.create(classroom=self.c1, student=s)
        login(self.client, "t2")
        r = self.client.post(reverse("classrooms:remove_student", kwargs={"pk": self.c1.pk, "student_pk": s.pk}))
        self.assertEqual(r.status_code, 404)


class OnboardingTests(TestCase):
    def setUp(self):
        self.t1 = make_teacher("t1")
        self.c1 = Classroom.objects.create(teacher=self.t1, name="A10")
        self.s = make_student("s1")

    def test_free_student_sees_active_teachers_only(self):
        inactive = make_teacher("t_off")
        account_services.set_teacher_active(teacher=inactive, active=False)
        deleted = make_teacher("t_del")
        account_services.soft_delete_teacher(teacher=deleted)
        login(self.client, "s1")
        r = self.client.get(reverse("onboarding:teachers"))
        self.assertContains(r, f"/onboarding/teacher/{self.t1.pk}/")
        self.assertNotContains(r, f"/onboarding/teacher/{inactive.pk}/")
        self.assertNotContains(r, f"/onboarding/teacher/{deleted.pk}/")

    def test_classes_page_only_active_of_teacher(self):
        Classroom.objects.create(teacher=self.t1, name="inactive", is_active=False)
        login(self.client, "s1")
        r = self.client.get(reverse("onboarding:classes", kwargs={"teacher_pk": self.t1.pk}))
        self.assertContains(r, "A10")
        self.assertNotContains(r, "inactive")

    def test_join_creates_membership_and_redirects(self):
        login(self.client, "s1")
        r = self.client.post(reverse("onboarding:join", kwargs={"classroom_pk": self.c1.pk}))
        self.assertRedirects(r, reverse("dashboard:home"))
        self.assertEqual(services.onboarding_state(self.s), "member")

    def test_cannot_join_second_class(self):
        c2 = Classroom.objects.create(teacher=self.t1, name="A11")
        services.join_classroom(student=self.s, classroom=self.c1)
        with self.assertRaises(services.AlreadyMemberError):
            services.join_classroom(student=self.s, classroom=c2)
        self.assertEqual(ClassroomMembership.objects.filter(student=self.s, status="active").count(), 1)

    def test_member_redirected_from_onboarding(self):
        services.join_classroom(student=self.s, classroom=self.c1)
        login(self.client, "s1")
        r = self.client.get(reverse("onboarding:teachers"))
        self.assertRedirects(r, reverse("dashboard:home"))

    def test_suspended_sees_notice_cannot_join(self):
        ClassroomMembership.objects.create(classroom=self.c1, student=self.s)
        account_services.soft_delete_teacher(teacher=self.t1)
        login(self.client, "s1")
        r = self.client.get(reverse("onboarding:teachers"))
        self.assertContains(r, "معلق")
        r = self.client.post(reverse("onboarding:join", kwargs={"classroom_pk": self.c1.pk}))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ClassroomMembership.objects.filter(student=self.s, status="active").count(), 0)

    def test_student_cannot_self_remove(self):
        services.join_classroom(student=self.s, classroom=self.c1)
        login(self.client, "s1")
        r = self.client.post(reverse("classrooms:remove_student", kwargs={"pk": self.c1.pk, "student_pk": self.s.pk}))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(services.onboarding_state(self.s), "member")

    def test_reselect_after_teacher_removal(self):
        services.join_classroom(student=self.s, classroom=self.c1)
        services.remove_student(actor=self.t1, classroom=self.c1, student=self.s)
        c2 = Classroom.objects.create(teacher=self.t1, name="B10")
        services.join_classroom(student=self.s, classroom=c2)
        self.assertEqual(services.get_current_membership(self.s).classroom, c2)

    def test_join_inactive_class_blocked(self):
        self.c1.is_active = False; self.c1.save()
        with self.assertRaises(services.ClassroomUnavailableError):
            services.join_classroom(student=self.s, classroom=self.c1)

    def test_join_inactive_teacher_class_blocked(self):
        account_services.set_teacher_active(teacher=self.t1, active=False)
        with self.assertRaises(services.ClassroomUnavailableError):
            services.join_classroom(student=self.s, classroom=self.c1)

    def test_middleware_redirects_free_student(self):
        login(self.client, "s1")
        r = self.client.get(reverse("dashboard:home"))
        self.assertRedirects(r, reverse("onboarding:teachers"))

    def test_middleware_allows_member_dashboard(self):
        services.join_classroom(student=self.s, classroom=self.c1)
        login(self.client, "s1")
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual(r.status_code, 200)
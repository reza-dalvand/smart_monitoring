"""تست‌های بانک سؤال: دسترسی، دید پاسخ، ساخت سؤال، تأیید، حذف."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from dashboard.models import Classroom
from .constants import QuestionType, BankQuestionStatus, BankQuestionVisibility
from .models import (
    CurriculumBook, CurriculumModule, BankQuestion, QuestionOption, QuestionRubric,
)

User = get_user_model()


def make_question(module, creator, qtype=QuestionType.MCQ, visibility=BankQuestionVisibility.PUBLIC,
                  status=BankQuestionStatus.APPROVED, score=1.0):
    q = BankQuestion.objects.create(
        question_type=qtype, text='سؤال نمونه ' + qtype, module=module,
        difficulty='medium', suggested_score=score, creator=creator,
        visibility=visibility, status=status,
        standard_answer='پاسخ استاندارد نمونه' if qtype == QuestionType.ESSAY else '',
    )
    if qtype == QuestionType.MCQ:
        for i in range(1, 5):
            QuestionOption.objects.create(question=q, order=i, text=f'گزینه {i}', is_correct=(i == 2))
    else:
        QuestionRubric.objects.create(question=q, title='معیار ۱', expected_concept='مفهوم',
                                      max_score=score, order=1)
    return q


class BankTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.book = CurriculumBook.objects.create(title='ارائه خدمات', grade='10')
        cls.module = CurriculumModule.objects.create(book=cls.book, number=1, title='پودمان اول')
        cls.teacher = User.objects.create_user('t1', password='pass', role='teacher')
        cls.other_teacher = User.objects.create_user('t2', password='pass', role='teacher')
        cls.student = User.objects.create_user('s1', password='pass', role='student')
        cls.designer = User.objects.create_user('d1', password='pass', role='teacher')
        cls.designer.user_permissions.add(Permission.objects.get(codename='add_bankquestion'))
        cls.reviewer = User.objects.create_user('r1', password='pass', role='teacher')
        cls.reviewer.user_permissions.add(Permission.objects.get(codename='review_bank_question'))
        cls.manager = User.objects.create_user('m1', password='pass', role='teacher', is_staff=True)
        cls.public_q = make_question(cls.module, cls.other_teacher)
        cls.private_q = make_question(cls.module, cls.teacher,
                                      visibility=BankQuestionVisibility.PRIVATE,
                                      status=BankQuestionStatus.DRAFT)

    def mcq_post(self, correct_index=1, **overrides):
        data = {
            'question_type': 'mcq', 'text': 'سؤال جدید', 'module': self.module.id,
            'topic': '', 'difficulty': 'medium', 'suggested_score': '1',
            'explanation': '', 'standard_answer': '', 'visibility': 'private',
            'options-TOTAL_FORMS': '4', 'options-INITIAL_FORMS': '0',
            'options-MIN_NUM_FORMS': '4', 'options-MAX_NUM_FORMS': '4',
        }
        for i in range(4):
            data[f'options-{i}-order'] = str(i + 1)
            data[f'options-{i}-text'] = f'گزینه {i+1}'
            if i == correct_index:
                data[f'options-{i}-is_correct'] = 'on'
        data.update(overrides)
        return data


class AccessTests(BankTestBase):
    def test_student_blocked(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('question_bank:list')).status_code, 302)

    def test_anonymous_redirected(self):
        resp = self.client.get(reverse('question_bank:list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('login', resp.url)

    def test_teacher_sees_public_and_own(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('question_bank:list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.public_q.text)
        self.assertContains(resp, self.private_q.text)

    def test_teacher_cannot_see_other_draft(self):
        other_draft = make_question(self.module, self.other_teacher, status=BankQuestionStatus.DRAFT)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse('question_bank:detail', args=[other_draft.pk])).status_code, 404)


class AnswerVisibilityTests(BankTestBase):
    def test_teacher_cannot_view_public_answers(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('question_bank:detail', args=[self.public_q.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context['can_view_answers'])
        self.assertNotContains(resp, 'گزینه صحیح')

    def test_owner_can_view_own_answers(self):
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('question_bank:detail', args=[self.private_q.pk]))
        self.assertTrue(resp.context['can_view_answers'])

    def test_manager_can_view_answers(self):
        self.client.force_login(self.manager)
        resp = self.client.get(reverse('question_bank:detail', args=[self.public_q.pk]))
        self.assertTrue(resp.context['can_view_answers'])


class CreateEditTests(BankTestBase):
    def test_create_mcq_ok(self):
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('question_bank:create'), self.mcq_post())
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(BankQuestion.objects.filter(text='سؤال جدید').exists())

    def test_create_mcq_two_correct_fails(self):
        self.client.force_login(self.teacher)
        data = self.mcq_post()
        data['options-0-is_correct'] = 'on'
        data['options-1-is_correct'] = 'on'
        resp = self.client.post(reverse('question_bank:create'), data)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(BankQuestion.objects.filter(text='سؤال جدید').exists())

    def test_teacher_visibility_forced_private(self):
        self.client.force_login(self.teacher)
        self.client.post(reverse('question_bank:create'), self.mcq_post(visibility='public'))
        self.assertEqual(BankQuestion.objects.get(text='سؤال جدید').visibility, BankQuestionVisibility.PRIVATE)

    def test_teacher_cannot_edit_others(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse('question_bank:edit', args=[self.public_q.pk])).status_code, 302)

    def test_essay_requires_standard_answer(self):
        self.client.force_login(self.designer)
        data = {
            'question_type': 'essay', 'text': 'سؤال تشریحی', 'module': self.module.id,
            'topic': '', 'difficulty': 'medium', 'suggested_score': '1',
            'explanation': '', 'standard_answer': '', 'visibility': 'public',
            'rubrics-TOTAL_FORMS': '1', 'rubrics-INITIAL_FORMS': '0',
            'rubrics-MIN_NUM_FORMS': '0', 'rubrics-MAX_NUM_FORMS': '1000',
            'rubrics-0-title': 'معیار', 'rubrics-0-expected_concept': 'مفهوم',
            'rubrics-0-description': '', 'rubrics-0-max_score': '1', 'rubrics-0-order': '1',
        }
        resp = self.client.post(reverse('question_bank:create') + '?type=essay', data)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(BankQuestion.objects.filter(text='سؤال تشریحی').exists())


class ReviewDeleteTests(BankTestBase):
    def test_reviewer_approve_incomplete_blocked(self):
        incomplete = BankQuestion.objects.create(
            question_type=QuestionType.MCQ, text='ناقص', module=self.module,
            creator=self.designer, visibility=BankQuestionVisibility.PUBLIC,
            status=BankQuestionStatus.DRAFT, suggested_score=1)
        self.client.force_login(self.reviewer)
        self.client.post(reverse('question_bank:review', args=[incomplete.pk]), {'action': 'approve'})
        incomplete.refresh_from_db()
        self.assertEqual(incomplete.status, BankQuestionStatus.DRAFT)

    def test_teacher_cannot_review(self):
        draft = make_question(self.module, self.designer, status=BankQuestionStatus.DRAFT)
        self.client.force_login(self.teacher)
        self.client.post(reverse('question_bank:review', args=[draft.pk]), {'action': 'approve'})
        draft.refresh_from_db()
        self.assertEqual(draft.status, BankQuestionStatus.DRAFT)

    def test_delete_blocked_when_used(self):
        from teacher.models import Assessment, AssessmentQuestion
        classroom = Classroom.objects.create(name='کلاس', subject='درس', teacher_name='معلم')
        assessment = Assessment.objects.create(title='آزمون', teacher=self.teacher, classroom=classroom)
        used_q = make_question(self.module, self.teacher, visibility=BankQuestionVisibility.PRIVATE)
        AssessmentQuestion.objects.create(assessment=assessment, bank_question=used_q, order=1, score=1)
        self.client.force_login(self.teacher)
        self.client.post(reverse('question_bank:delete', args=[used_q.pk]))
        self.assertTrue(BankQuestion.objects.filter(pk=used_q.pk).exists())
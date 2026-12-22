"""تست‌های آزمون‌ساز مهمان (بدون کلاس/کتاب/پودمان) + تاریخ شمسی + سؤال اختصاصی ساده."""
import jdatetime
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from dashboard.models import Classroom
from question_bank.constants import QuestionType, BankQuestionStatus, BankQuestionVisibility
from question_bank.models import CurriculumBook, CurriculumModule, BankQuestion, QuestionOption
from .constants import AssessmentStatus
from .exam_forms import to_jalali_str
from .models import Assessment, AssessmentQuestion

User = get_user_model()


def bank_q(module, creator, visibility=BankQuestionVisibility.PUBLIC,
           status=BankQuestionStatus.APPROVED, score=1.0):
    q = BankQuestion.objects.create(
        question_type=QuestionType.MCQ, text='سؤال بانک', module=module,
        difficulty='medium', suggested_score=score, creator=creator,
        visibility=visibility, status=status)
    for i in range(1, 5):
        QuestionOption.objects.create(question=q, order=i, text=f'گزینه {i}', is_correct=(i == 1))
    return q


class BuilderBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user('t1', password='p', role='teacher')
        cls.other = User.objects.create_user('t2', password='p', role='teacher')
        cls.student = User.objects.create_user('s1', password='p', role='student')
        cls.cls = Classroom.objects.create(name='کلاس الف', subject='شبکه', teacher_name='معلم', teacher=cls.teacher)
        cls.book = CurriculumBook.objects.create(title='ارائه خدمات', grade='10')
        cls.module = CurriculumModule.objects.create(book=cls.book, number=1, title='پودمان ۱')
        cls.public_q = bank_q(cls.module, cls.other)
        cls.own_q = bank_q(cls.module, cls.teacher, visibility=BankQuestionVisibility.PRIVATE,
                           status=BankQuestionStatus.DRAFT)

    def settings_post(self, **over):
        data = {'title': 'آزمون تست', 'duration_minutes': '30',
                'total_score': '20', 'max_attempts': '1',
                'max_allowed_exits': '3', 'exit_flag_threshold': '5'}
        data.update(over)
        return data

    def make_assessment(self, total=2.0, status=AssessmentStatus.DRAFT, teacher=None):
        return Assessment.objects.create(
            title='آزمون', teacher=teacher or self.teacher,
            total_score=total, duration_minutes=30, status=status)

    def mcq_post(self, **over):
        data = {'question_type': 'mcq', 'text': 'سؤال اختصاصی',
                'suggested_score': '1', 'standard_answer': '', 'explanation': '',
                'options-TOTAL_FORMS': '4', 'options-INITIAL_FORMS': '0',
                'options-MIN_NUM_FORMS': '4', 'options-MAX_NUM_FORMS': '4'}
        for i in range(4):
            data[f'options-{i}-order'] = str(i + 1)
            data[f'options-{i}-text'] = f'گزینه {i+1}'
            if i == 0:
                data[f'options-{i}-is_correct'] = 'on'
        data.update(over)
        return data


class BuilderCreateTests(BuilderBase):
    def test_create_draft_guest_only(self):
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new'), self.settings_post())
        self.assertEqual(resp.status_code, 302)
        a = Assessment.objects.get(title='آزمون تست')
        self.assertEqual(a.status, AssessmentStatus.DRAFT)
        self.assertEqual(a.teacher, self.teacher)
        self.assertIsNone(a.classroom)
        self.assertIsNone(a.book)
        self.assertIsNone(a.module)
        self.assertTrue(a.allow_guest_access)
        self.assertFalse(a.guest_require_class_match)

    def test_create_with_jalali_times(self):
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new'), self.settings_post(
            start_time='۱۴۰۵/۱۰/۰۱ ۰۸:۰۰', end_time='1405/10/01 10:30'))
        self.assertEqual(resp.status_code, 302)
        a = Assessment.objects.get(title='آزمون تست')
        self.assertIsNotNone(a.start_time)
        self.assertTrue(timezone.is_aware(a.start_time))
        self.assertEqual(to_jalali_str(a.start_time), '1405/10/01 08:00')
        self.assertEqual(to_jalali_str(a.end_time), '1405/10/01 10:30')

    def test_invalid_jalali_rejected(self):
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new'), self.settings_post(
            start_time='1405/13/40 99:99'))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Assessment.objects.filter(title='آزمون تست').exists())

    def test_end_before_start_rejected(self):
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new'), self.settings_post(
            start_time='1405/10/01 10:00', end_time='1405/10/01 08:00'))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Assessment.objects.filter(title='آزمون تست').exists())

    def test_student_blocked(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('teacher:assessment_builder_new')).status_code, 302)

    def test_idor_other_teacher(self):
        a = self.make_assessment(teacher=self.other)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse('teacher:assessment_builder', args=[a.id])).status_code, 404)

    def test_classic_create_removed(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get('/teacher/assessments/create/').status_code, 404)


class BuilderQuestionTests(BuilderBase):
    def test_add_bank_questions(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_add_bank', args=[a.id]),
                                {'bank_questions': [self.public_q.id, self.own_q.id]})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(a.questions.count(), 2)

    def test_cannot_add_foreign_private(self):
        foreign = bank_q(self.module, self.other, visibility=BankQuestionVisibility.PRIVATE,
                         status=BankQuestionStatus.DRAFT)
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        self.client.post(reverse('teacher:assessment_builder_add_bank', args=[a.id]),
                        {'bank_questions': [foreign.id]})
        self.assertEqual(a.questions.count(), 0)

    def test_create_private_question_and_attach(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new_question', args=[a.id]),
                                self.mcq_post())
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(a.questions.count(), 1)
        q = a.questions.first().bank_question
        self.assertEqual(q.visibility, BankQuestionVisibility.PRIVATE)
        self.assertEqual(q.creator, self.teacher)
        self.assertIsNone(q.module)
        self.assertEqual(q.topic, '')

    def test_create_essay_question_without_rubric(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new_question', args=[a.id]),
                                {'question_type': 'essay', 'text': 'سؤال تشریحی',
                                 'suggested_score': '2', 'standard_answer': 'پاسخ استاندارد',
                                 'explanation': ''})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(a.questions.count(), 1)
        q = a.questions.first().bank_question
        self.assertEqual(q.question_type, QuestionType.ESSAY)
        self.assertEqual(q.rubrics.count(), 0)
        self.assertEqual(a.questions.first().score, 2)

    def test_essay_requires_standard_answer(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_new_question', args=[a.id]),
                                {'question_type': 'essay', 'text': 'سؤال تشریحی',
                                 'suggested_score': '2', 'standard_answer': '', 'explanation': ''})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(a.questions.count(), 0)

    def test_update_scores_and_remove(self):
        a = self.make_assessment()
        aq = AssessmentQuestion.objects.create(assessment=a, bank_question=self.public_q, order=1, score=1)
        self.client.force_login(self.teacher)
        self.client.post(reverse('teacher:assessment_builder_update_questions', args=[a.id]),
                         {f'score_{aq.id}': '2.5', f'order_{aq.id}': '3'})
        aq.refresh_from_db()
        self.assertEqual(aq.score, 2.5)
        self.assertEqual(aq.order, 3)


class BuilderPublishTests(BuilderBase):
    def test_publish_blocked_no_questions(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        self.client.post(reverse('teacher:assessment_builder_publish', args=[a.id]))
        a.refresh_from_db()
        self.assertEqual(a.status, AssessmentStatus.DRAFT)
        self.assertFalse(a.public_token)

    def test_publish_blocked_sum_mismatch(self):
        a = self.make_assessment(total=5.0)
        AssessmentQuestion.objects.create(assessment=a, bank_question=self.public_q, order=1, score=1)
        self.client.force_login(self.teacher)
        self.client.post(reverse('teacher:assessment_builder_publish', args=[a.id]))
        a.refresh_from_db()
        self.assertEqual(a.status, AssessmentStatus.DRAFT)

    def test_publish_success_generates_token(self):
        a = self.make_assessment(total=2.0)
        AssessmentQuestion.objects.create(assessment=a, bank_question=self.public_q, order=1, score=1)
        AssessmentQuestion.objects.create(assessment=a, bank_question=self.own_q, order=2, score=1)
        self.client.force_login(self.teacher)
        resp = self.client.post(reverse('teacher:assessment_builder_publish', args=[a.id]))
        self.assertEqual(resp.status_code, 302)
        a.refresh_from_db()
        self.assertEqual(a.status, AssessmentStatus.PUBLISHED)
        self.assertTrue(a.public_token)
        self.assertGreaterEqual(len(a.public_token), 32)

    def test_published_not_editable(self):
        a = self.make_assessment(status=AssessmentStatus.PUBLISHED)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse('teacher:assessment_builder', args=[a.id])).status_code, 302)


class BuilderPageTests(BuilderBase):
    def test_builder_page_loads(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('teacher:assessment_builder', args=[a.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'سؤال بانک')

    def test_builder_with_filter_does_not_crash(self):
        a = self.make_assessment()
        self.client.force_login(self.teacher)
        resp = self.client.get(reverse('teacher:assessment_builder', args=[a.id]), {'q': 'بانک'})
        self.assertEqual(resp.status_code, 200)
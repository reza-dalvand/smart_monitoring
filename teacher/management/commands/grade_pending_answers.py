"""تصحیح هوشمند پاسخ‌های تشریحی در انتظار/خطا — قابل اجرا در cron."""
from django.core.management.base import BaseCommand

from teacher.ai_grading import AIGradingService
from teacher.constants import AnswerGradingStatus
from teacher.models import AssessmentAnswer


class Command(BaseCommand):
    help = 'تصحیح هوشمند پاسخ‌های تشریحی pending/failed'

    def add_arguments(self, parser):
        parser.add_argument('--attempt', type=int, default=None, help='محدود به یک تلاش')
        parser.add_argument('--limit', type=int, default=50)

    def handle(self, *args, **opts):
        svc = AIGradingService()
        qs = AssessmentAnswer.objects.filter(
            grading_status__in=[AnswerGradingStatus.PENDING, AnswerGradingStatus.FAILED])
        if opts['attempt']:
            qs = qs.filter(attempt_id=opts['attempt'])
        ids = list(qs.values_list('id', flat=True)[:opts['limit']])
        done = 0
        for aid in ids:
            if svc.grade_answer(aid) is not None:
                done += 1
        self.stdout.write(self.style.SUCCESS(f'{done} پاسخ پردازش شد.'))
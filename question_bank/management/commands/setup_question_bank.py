"""ساخت گروه «تیم طراحی سؤال» (idempotent): python manage.py setup_question_bank"""
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from question_bank.constants import DESIGNER_GROUP_NAME


class Command(BaseCommand):
    help = 'ساخت گروه طراحان سؤال و تخصیص دسترسی‌های بانک سؤال'

    def handle(self, *args, **options):
        group, created = Group.objects.get_or_create(name=DESIGNER_GROUP_NAME)
        codenames = [
            'add_bankquestion', 'change_bankquestion', 'delete_bankquestion', 'view_bankquestion',
            'add_questionoption', 'change_questionoption', 'delete_questionoption', 'view_questionoption',
            'add_questionrubric', 'change_questionrubric', 'delete_questionrubric', 'view_questionrubric',
            'view_curriculumbook', 'view_curriculummodule',
            'review_bank_question',
        ]
        perms = Permission.objects.filter(
            content_type__app_label='question_bank', codename__in=codenames,
        )
        group.permissions.set(perms)
        self.stdout.write(self.style.SUCCESS(
            f'گروه "{DESIGNER_GROUP_NAME}" {"ساخته شد" if created else "به‌روزرسانی شد"} با {perms.count()} دسترسی.'
        ))
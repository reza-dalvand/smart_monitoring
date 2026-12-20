"""پنل مدیریت بانک سؤال — کتاب‌ها/پودمان‌ها/سؤالات/گزینه‌ها/معیارها + تیم طراحی (Groups موجود)."""
from django.contrib import admin, messages
from django.utils import timezone

from .constants import BankQuestionStatus
from .models import (
    CurriculumBook, CurriculumModule, BankQuestion,
    QuestionOption, QuestionRubric,
)
from .permissions import is_bank_manager, is_bank_reviewer


class CurriculumModuleInline(admin.TabularInline):
    model = CurriculumModule
    extra = 1


@admin.register(CurriculumBook)
class CurriculumBookAdmin(admin.ModelAdmin):
    list_display = ('title', 'school', 'field', 'grade', 'is_active', 'created_at')
    list_filter = ('school', 'field', 'grade', 'is_active')
    search_fields = ('title', 'school__name')
    inlines = [CurriculumModuleInline]


@admin.register(CurriculumModule)
class CurriculumModuleAdmin(admin.ModelAdmin):
    list_display = ('title', 'book', 'number', 'is_active')
    list_filter = ('book__grade', 'is_active')
    search_fields = ('title', 'book__title')
    autocomplete_fields = ('book',)


class QuestionOptionInline(admin.TabularInline):
    model = QuestionOption
    extra = 4
    max_num = 4


class QuestionRubricInline(admin.TabularInline):
    model = QuestionRubric
    extra = 1


@admin.register(BankQuestion)
class BankQuestionAdmin(admin.ModelAdmin):
    list_display = (
        'short_text', 'question_type', 'module', 'difficulty',
        'visibility', 'status', 'creator', 'created_at',
    )
    list_filter = ('status', 'visibility', 'question_type', 'difficulty',
                   'module__book__school', 'module__book__field',
                   'module__book__grade', 'module__book')
    search_fields = ('text', 'topic')
    autocomplete_fields = ('module',)
    readonly_fields = ('creator', 'approved_by', 'approved_at', 'created_at', 'updated_at')
    inlines = [QuestionOptionInline, QuestionRubricInline]
    actions = ('approve_questions', 'reject_questions')
    fieldsets = (
        ('سؤال', {'fields': ('question_type', 'text', 'module', 'topic',
                             'difficulty', 'suggested_score', 'explanation')}),
        ('تشریحی', {'fields': ('standard_answer',)}),
        ('اشتراک و وضعیت', {'fields': ('visibility', 'status')}),
        ('متادیتا', {'fields': ('creator', 'approved_by', 'approved_at',
                               'created_at', 'updated_at')}),
    )

    @admin.display(description='متن سؤال')
    def short_text(self, obj):
        return obj.text[:70]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if is_bank_manager(request.user):
            return qs
        return qs.filter(creator=request.user)  # طراح فقط سؤالات خودش

    def save_model(self, request, obj, form, change):
        if not change and not obj.creator_id:
            obj.creator = request.user
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        if obj is None:
            return super().has_change_permission(request, obj)
        if is_bank_manager(request.user):
            return True
        return obj.creator_id == request.user.id

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request, obj)
        return is_bank_manager(request.user) or obj.creator_id == request.user.id

    def _audit(self, request, action, obj, old, new):
        try:
            from school.models import SchoolAuditLog
            SchoolAuditLog.objects.create(
                actor=request.user, school=None, action=action,
                object_type='BankQuestion', object_id=str(obj.id),
                old_values={'status': old}, new_values={'status': new},
            )
        except Exception:
            pass

    @admin.action(description='تأیید سؤالات انتخاب‌شده (با کنترل کامل بودن)')
    def approve_questions(self, request, queryset):
        if not is_bank_reviewer(request.user):
            self.message_user(request, 'شما مجوز تأیید سؤالات را ندارید.', messages.ERROR)
            return
        ok, failed = 0, 0
        for q in queryset.select_related('module').prefetch_related('options', 'rubrics'):
            errors = q.approval_errors()
            if errors:
                failed += 1
                self.message_user(request, f'سؤال {q.id}: ' + ' / '.join(errors), messages.WARNING)
                continue
            old = q.status
            q.status = BankQuestionStatus.APPROVED
            q.approved_by = request.user
            q.approved_at = timezone.now()
            q.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
            self._audit(request, 'bank_question_approve', q, old, q.status)
            ok += 1
        self.message_user(request, f'{ok} سؤال تأیید شد، {failed} سؤال ناقص بود.', messages.SUCCESS)

    @admin.action(description='رد سؤالات انتخاب‌شده')
    def reject_questions(self, request, queryset):
        if not is_bank_reviewer(request.user):
            self.message_user(request, 'شما مجوز رد سؤالات را ندارید.', messages.ERROR)
            return
        for q in queryset:
            old = q.status
            q.status = BankQuestionStatus.REJECTED
            q.save(update_fields=['status', 'updated_at'])
            self._audit(request, 'bank_question_reject', q, old, q.status)
        self.message_user(request, 'سؤالات رد شدند.', messages.SUCCESS)


@admin.register(QuestionOption)
class QuestionOptionAdmin(admin.ModelAdmin):
    list_display = ('question', 'order', 'text', 'is_correct')
    list_filter = ('is_correct',)
    search_fields = ('text', 'question__text')


@admin.register(QuestionRubric)
class QuestionRubricAdmin(admin.ModelAdmin):
    list_display = ('title', 'question', 'max_score', 'order')
    search_fields = ('title', 'expected_concept')
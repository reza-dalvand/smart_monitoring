"""ثابت‌های بانک سؤالات تخصصی هنرستان (رشته شبکه و نرم‌افزار)"""


class QuestionType:
    MCQ = 'mcq'
    ESSAY = 'essay'
    CHOICES = ((MCQ, 'چهارگزینه‌ای'), (ESSAY, 'تشریحی'))


class BankQuestionStatus:
    DRAFT = 'draft'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    CHOICES = ((DRAFT, 'پیش‌نویس'), (APPROVED, 'تأییدشده'), (REJECTED, 'ردشده'))


class BankQuestionVisibility:
    PUBLIC = 'public'    # بانک مشترک
    PRIVATE = 'private'  # اختصاصی معلم / طراح
    CHOICES = ((PUBLIC, 'مشترک (عمومی)'), (PRIVATE, 'اختصاصی'))


class BankDifficulty:
    EASY = 'easy'
    MEDIUM = 'medium'
    HARD = 'hard'
    CHOICES = ((EASY, 'آسان'), (MEDIUM, 'متوسط'), (HARD, 'سخت'))


class BookField:
    NETWORK_SOFTWARE = 'network_software'
    COMPUTER = 'computer'
    ELECTRICAL = 'electrical'
    MECHANICAL = 'mechanical'
    ACCOUNTING = 'accounting'
    MATH = 'math'
    EXPERIMENTAL = 'experimental'
    HUMANITIES = 'humanities'
    CHOICES = (
        (NETWORK_SOFTWARE, 'شبکه و نرم‌افزار'),
        (COMPUTER, 'کامپیوتر'),
        (ELECTRICAL, 'برق'),
        (MECHANICAL, 'مکانیک'),
        (ACCOUNTING, 'حسابداری'),
        (MATH, 'ریاضی'),
        (EXPERIMENTAL, 'تجربی'),
        (HUMANITIES, 'انسانی'),
    )


DESIGNER_GROUP_NAME = 'question_designers'
MCQ_OPTION_COUNT = 4 
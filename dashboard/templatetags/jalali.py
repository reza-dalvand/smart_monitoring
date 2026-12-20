"""فیلترهای نمایش تاریخ/ساعت به تقویم شمسی (جلالی) در قالب‌ها."""
import datetime as _dt

import jdatetime
from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def jalali(value, fmt='%Y/%m/%d %H:%M'):
    """نمایش datetime/date میلادی به شمسی. مثال: {{ a.start_time|jalali }}"""
    if not value:
        return ''
    try:
        if isinstance(value, _dt.datetime):
            if timezone.is_aware(value):
                value = timezone.localtime(value)
            return jdatetime.datetime.fromgregorian(datetime=value).strftime(fmt)
        if isinstance(value, _dt.date):
            return jdatetime.date.fromgregorian(date=value).strftime(fmt)
    except (ValueError, OverflowError, TypeError):
        return ''
    return ''
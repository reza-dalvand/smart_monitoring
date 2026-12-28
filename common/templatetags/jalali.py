import jdatetime
from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def jdate(value, fmt="%Y/%m/%d"):
    if not value:
        return ""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return jdatetime.datetime.fromgregorian(datetime=value).strftime(fmt)


@register.simple_tag
def server_jalali_now(fmt="%Y/%m/%d"):
    """تاریخ واترمارک/مهر آزمون — فقط از ساعت سرور."""
    return jdatetime.datetime.fromgregorian(datetime=timezone.localtime()).strftime(fmt)
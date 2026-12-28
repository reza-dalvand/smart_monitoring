from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import User

# Django Admin فقط برای superuser عملیاتی است (is_staff). نقش system هرگز is_staff نمی‌شود.
admin.site.register(User, UserAdmin)
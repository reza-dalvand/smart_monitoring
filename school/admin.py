from django.contrib import admin
# فقط مدل School وارد می‌شود. اگر نام مدل یا فیلدهای آن متفاوت است، اصلاح کنید.
from .models import School 

@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'is_active') # فیلدها را بر اساس models.py خود تنظیم کنید
    list_filter = ('is_active',)
    search_fields = ('name', 'code')
    
    # دسترسی فقط برای سوپریوزر باز است و رول مدیر مدرسه در UI وجود ندارد
    def has_module_permission(self, request):
        return request.user.is_superuser
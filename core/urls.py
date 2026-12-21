from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse


urlpatterns = [
    path('healthz', lambda request: HttpResponse('ok')),
    path('admin/', admin.site.urls),
    path('', include('dashboard.urls', namespace='dashboard')),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('teacher/', include('teacher.urls', namespace='teacher')),
    path('student/', include('student.urls', namespace='student')),
    path('school/', include('school.urls', namespace='school')),
    path('face/', include('face.urls', namespace='face')),
    path('national/', include('national.urls', namespace='national')),
    path('province/', include('province.urls', namespace='province')),
    path('district/', include('district.urls', namespace='district')),
    path('question-bank/', include('question_bank.urls', namespace='question_bank')),
    path('exam/', include('exam.urls', namespace='exam')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
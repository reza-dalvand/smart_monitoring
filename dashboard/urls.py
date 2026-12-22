from django.urls import path
from . import views
from django.views.generic import RedirectView


app_name = 'dashboard'

urlpatterns = [
    # داشبورد اصلی (روتر بر اساس نقش)
    path('', views.dashboard_home, name='home'),
    path('assistant/',
     RedirectView.as_view(pattern_name='school:assistant_dashboard', permanent=False),
     name='assistant_dashboard'),
]
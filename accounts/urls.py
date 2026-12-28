# accounts/urls.py
from django.contrib.auth.views import LogoutView
from django.urls import path

from accounts import views

app_name = "accounts"
urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),   # فقط POST (پیش‌فرض Django)
    path("register/", views.register_view, name="register"),
    path("password-change/", views.password_change_view, name="password_change"),
]
# attendance/urls.py
from django.urls import path
from attendance import views

app_name = "attendance"
urlpatterns = [
    path("", views.request_list, name="list"),
    path("new/", views.request_create, name="create"),
    path("<int:pk>/", views.request_detail, name="detail"),
    path("<int:pk>/edit/", views.request_edit, name="edit"),
    path("<int:pk>/toggle/", views.request_toggle, name="toggle"),
    path("<int:pk>/delete/", views.request_delete, name="delete"),
    path("<int:pk>/submission/<int:sub_id>/", views.submission_review, name="review"),
    path("<int:pk>/submission/<int:sub_id>/reopen/", views.submission_reopen, name="reopen"),
    path("image/<int:pk>/", views.image_view, name="image"),
]
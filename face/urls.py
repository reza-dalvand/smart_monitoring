from django.urls import path

from face import views

app_name = "face"
urlpatterns = [
    path("references/", views.reference_list, name="references"),
    path("references/add/", views.reference_add, name="reference_add"),
    path("image/<int:pk>/", views.image_view, name="image"),
]
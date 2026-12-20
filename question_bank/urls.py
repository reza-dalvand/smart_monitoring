from django.urls import path
from . import views

app_name = 'question_bank'

urlpatterns = [
    path('', views.bank_list, name='list'),
    path('new/', views.question_create, name='create'),
    path('<int:pk>/', views.question_detail, name='detail'),
    path('<int:pk>/edit/', views.question_edit, name='edit'),
    path('<int:pk>/delete/', views.question_delete, name='delete'),
    path('<int:pk>/review/', views.question_review, name='review'),
    path('api/books/', views.api_books_by_grade, name='api_books'),
    path('api/modules/', views.api_modules_by_book, name='api_modules'),
]
from django.urls import path
from . import views

app_name = 'exam'

urlpatterns = [
    path('my/', views.my_exams, name='my_exams'),
    path('<str:token>/', views.entry, name='entry'),
    path('<str:token>/take/', views.take, name='take'),
    path('<str:token>/save/', views.save, name='save'),
    path('<str:token>/event/', views.event, name='event'),
    path('<str:token>/submit/', views.submit, name='submit'),
    path('<str:token>/done/', views.submitted, name='submitted'),
]
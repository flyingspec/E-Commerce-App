from django.urls import path
from . import views

urlpatterns = [
    path('form/', views.feedback_form, name='feedback_form'),
    path('submit-feedback/', views.submit_feedback, name='submit_feedback'),
    path('view-feedbacks/', views.view_feedbacks, name='view_feedbacks'),
    path('success/', views.feedback_success, name='feedback_success'),
    path('api/', views.feedback_api_list, name='feedback_api_list'),
]


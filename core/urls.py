from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('project/<int:id>/', views.project_detail, name='project_detail'),
    path('works/', views.works, name='works'),
    path('about/', views.about, name='about'),

]
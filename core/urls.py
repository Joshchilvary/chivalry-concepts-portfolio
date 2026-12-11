from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('works/', views.works, name='works'),
    path('works/<slug:slug>/', views.project_detail, name='project_detail'),
    path('project/<int:pk>/', views.project_detail_legacy, name='project_detail_legacy'),
    path('disciplines/<slug:slug>/', views.discipline_detail, name='discipline_detail'),
    path(
        'disciplines/<slug:discipline_slug>/<slug:category_slug>/',
        views.category_detail,
        name='category_detail',
    ),
    path('tags/<slug:slug>/', views.tag_detail, name='tag_detail'),
    path('about/', views.about, name='about'),

]
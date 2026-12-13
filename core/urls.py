from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('works/', views.works, name='works'),
    path('works/<slug:slug>/', views.project_detail, name='project_detail'),
    path('project/<int:pk>/', views.project_detail_legacy, name='project_detail_legacy'),
    path('categories/<slug:slug>/', views.category_detail, name='category_detail'),
    path(
        'categories/<slug:category_slug>/<slug:slug>/',
        views.project_type_detail,
        name='project_type_detail',
    ),
    path(
        'disciplines/<slug:slug>/',
        views.legacy_category_path,
        name='legacy_category_path',
    ),
    path(
        'disciplines/<slug:category_slug>/<slug:slug>/',
        views.legacy_project_type_path,
        name='legacy_project_type_path',
    ),
    path('tags/<slug:slug>/', views.tag_detail, name='tag_detail'),
    path('about/', views.about, name='about'),
    path('resume/download/', views.resume_download, name='resume_download'),

]
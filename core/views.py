from django.shortcuts import render
from .models import Project

def home(request):
    featured_projects = Project.objects.filter(featured=True)[:6]
    return render(request, 'home.html', {
        'featured_projects': featured_projects
    })


def project_detail(request, id):
    project = Project.objects.get(id=id)
    return render(request, 'project_detail.html', {'project': project})


def works(request):
    projects = Project.objects.all()
    return render(request, 'works.html', {'projects': projects})

def about(request):
    return render(request, 'about.html')


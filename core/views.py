from django.shortcuts import get_object_or_404, render

from .models import Project


def home(request):
    featured_projects = Project.objects.filter(
        status=Project.Status.PUBLISHED, featured=True
    ).select_related("discipline", "category")[:6]
    return render(request, "home.html", {"featured_projects": featured_projects})


def project_detail(request, id):
    project = get_object_or_404(
        Project.objects.select_related("discipline", "category"),
        id=id,
        status=Project.Status.PUBLISHED,
    )
    return render(request, "project_detail.html", {"project": project})


def works(request):
    projects = Project.objects.filter(
        status=Project.Status.PUBLISHED
    ).select_related("discipline", "category")
    return render(request, "works.html", {"projects": projects})


def about(request):
    return render(request, "about.html")

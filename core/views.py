from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .models import Category, PortfolioProfile, Project, ProjectType, Tag

PROJECTS_PER_PAGE = 9


def home(request):
    featured_projects = Project.objects.filter(
        status=Project.Status.PUBLISHED, featured=True
    ).select_related("category", "project_type")[:6]
    return render(request, "home.html", {"featured_projects": featured_projects})


def project_detail(request, slug):
    project = get_object_or_404(
        Project.objects.select_related("category", "project_type").prefetch_related(
            "tags", "technologies", "images"
        ),
        slug=slug,
        status=Project.Status.PUBLISHED,
    )
    source = request.GET.get("source", "")
    project_source = source if source in ("home", "work") else "work"
    related_projects = (
        Project.objects.filter(
            status=Project.Status.PUBLISHED,
            category=project.category,
        )
        .exclude(pk=project.pk)
        .select_related("category", "project_type")
        .prefetch_related("tags")
        .order_by("-featured", "-created_at", "-id")[:3]
    )
    return render(
        request,
        "project_detail.html",
        {
            "project": project,
            "related_projects": related_projects,
            "project_source": project_source,
        },
    )


def project_detail_legacy(request, pk):
    project = get_object_or_404(
        Project, pk=pk, status=Project.Status.PUBLISHED
    )
    return redirect("project_detail", slug=project.slug, permanent=True)


def _published_projects():
    return (
        Project.objects.filter(status=Project.Status.PUBLISHED)
        .select_related("category", "project_type")
        .prefetch_related("tags")
        .order_by("-created_at", "-id")
    )


def _filter_projects(
    request, queryset, *, category=None, project_type=None, tag=None
):
    active_category = category
    active_project_type = project_type
    invalid_filters = []

    if active_category is not None:
        queryset = queryset.filter(category=active_category)
    if active_project_type is not None:
        queryset = queryset.filter(project_type=active_project_type)
    if tag is not None:
        queryset = queryset.filter(tags=tag)

    legacy_category_slug = request.GET.get("discipline", "").strip()
    legacy_type_slug = (
        request.GET.get("category", "").strip() if legacy_category_slug else ""
    )
    category_slug = legacy_category_slug or request.GET.get("category", "").strip()
    project_type_slug = (
        request.GET.get("project_type", "").strip() or legacy_type_slug
    )

    if active_category is None and category_slug:
        resolved_category = Category.objects.filter(slug=category_slug).first()
        if resolved_category is not None:
            active_category = resolved_category
            queryset = queryset.filter(category=resolved_category)
        elif not legacy_category_slug and not project_type_slug:
            # Older links used category=<type-slug> without a parent filter.
            if ProjectType.objects.filter(slug=category_slug).exists():
                project_type_slug = category_slug
            else:
                invalid_filters.append(f"Unknown category: {category_slug}")
        else:
            invalid_filters.append(f"Unknown category: {category_slug}")

    if active_project_type is None and project_type_slug:
        project_types = ProjectType.objects.filter(slug=project_type_slug)
        if active_category is not None:
            project_types = project_types.filter(category=active_category)
        resolved_project_type = project_types.first()
        if resolved_project_type is None:
            invalid_filters.append(f"Unknown project type: {project_type_slug}")
        elif active_category is None and project_types.count() > 1:
            invalid_filters.append(
                f"Project type filter requires a category: {project_type_slug}"
            )
        else:
            active_project_type = resolved_project_type
            if active_category is None:
                active_category = resolved_project_type.category
                queryset = queryset.filter(category=active_category)
            queryset = queryset.filter(project_type=resolved_project_type)

    if tag is None:
        slug = request.GET.get("tag", "").strip()
        if slug:
            resolved_tag = Tag.objects.filter(slug=slug).first()
            if resolved_tag is None:
                invalid_filters.append(f"Unknown tag: {slug}")
            else:
                tag = resolved_tag
                queryset = queryset.filter(tags=resolved_tag)

    search_query = request.GET.get("q", "").strip()
    if search_query:
        queryset = queryset.filter(
            Q(title__icontains=search_query)
            | Q(summary__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(design_process__icontains=search_query)
            | Q(tags__name__icontains=search_query)
            | Q(technologies__name__icontains=search_query)
        )

    queryset = queryset.distinct()

    if invalid_filters:
        queryset = queryset.none()

    filters = {
        "category": active_category,
        "project_type": active_project_type,
        "tag": tag,
    }
    return queryset, filters, search_query, invalid_filters


def _render_project_list(
    request, *, page_title, category=None, project_type=None, tag=None
):
    projects, filters, search_query, invalid_filters = _filter_projects(
        request,
        _published_projects(),
        category=category,
        project_type=project_type,
        tag=tag,
    )

    paginator = Paginator(projects, PROJECTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    categories = Category.objects.all()
    project_types = ProjectType.objects.select_related("category")
    if filters["category"] is not None:
        project_types = project_types.filter(category=filters["category"])
    tags = Tag.objects.filter(
        projects__status=Project.Status.PUBLISHED
    ).distinct()

    context = {
        "projects": page_obj.object_list,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_title": page_title,
        "search_query": search_query,
        "current_category": filters["category"],
        "current_project_type": filters["project_type"],
        "current_tag": filters["tag"],
        "categories": categories,
        "project_types": project_types,
        "tags": tags,
        "invalid_filters": invalid_filters,
        "result_count": paginator.count,
        "has_active_filters": bool(
            search_query
            or filters["category"]
            or filters["project_type"]
            or filters["tag"]
            or invalid_filters
        ),
        "show_category_filter": category is None,
        "show_project_type_filter": project_type is None,
        "show_tag_filter": tag is None,
    }
    return render(request, "works.html", context)


def works(request):
    return _render_project_list(request, page_title="My Works")


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug)
    return _render_project_list(request, page_title=category.name, category=category)


def project_type_detail(request, category_slug, slug):
    category = get_object_or_404(Category, slug=category_slug)
    project_type = get_object_or_404(
        ProjectType, category=category, slug=slug
    )
    return _render_project_list(
        request,
        page_title=project_type.name,
        category=category,
        project_type=project_type,
    )


def tag_detail(request, slug):
    tag = get_object_or_404(Tag, slug=slug)
    return _render_project_list(request, page_title=tag.name, tag=tag)


def _permanent_taxonomy_redirect(request, route_name, **kwargs):
    target = reverse(route_name, kwargs=kwargs)
    query = request.GET.urlencode()
    if query:
        target = f"{target}?{query}"
    return HttpResponsePermanentRedirect(target)


def legacy_category_path(request, slug):
    category = get_object_or_404(Category, slug=slug)
    return _permanent_taxonomy_redirect(
        request, "category_detail", slug=category.slug
    )


def legacy_project_type_path(request, category_slug, slug):
    category = get_object_or_404(Category, slug=category_slug)
    project_type = get_object_or_404(
        ProjectType, category=category, slug=slug
    )
    return _permanent_taxonomy_redirect(
        request,
        "project_type_detail",
        category_slug=category.slug,
        slug=project_type.slug,
    )


def about(request):
    profile = PortfolioProfile.get_solo()
    return render(
        request,
        "about.html",
        {"profile": profile},
    )


def resume_download(request):
    profile = PortfolioProfile.objects.filter(pk=1).exclude(resume="").first()
    if profile is None:
        raise Http404

    try:
        resume = profile.resume.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404

    return FileResponse(
        resume,
        as_attachment=True,
        filename="Aondona-Joshua-Resume.pdf",
        content_type="application/pdf",
    )

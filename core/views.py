from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .models import Category, Discipline, Project, Tag

PROJECTS_PER_PAGE = 9


def home(request):
    featured_projects = Project.objects.filter(
        status=Project.Status.PUBLISHED, featured=True
    ).select_related("discipline", "category")[:6]
    return render(request, "home.html", {"featured_projects": featured_projects})


def project_detail(request, slug):
    project = get_object_or_404(
        Project.objects.select_related("discipline", "category").prefetch_related(
            "tags", "technologies", "images"
        ),
        slug=slug,
        status=Project.Status.PUBLISHED,
    )
    return render(request, "project_detail.html", {"project": project})


def project_detail_legacy(request, pk):
    project = get_object_or_404(
        Project, pk=pk, status=Project.Status.PUBLISHED
    )
    return redirect("project_detail", slug=project.slug, permanent=True)


def _published_projects():
    return (
        Project.objects.filter(status=Project.Status.PUBLISHED)
        .select_related("discipline", "category")
        .prefetch_related("tags")
        .order_by("-created_at", "-id")
    )


def _filter_projects(
    request, queryset, *, discipline=None, category=None, tag=None
):
    active_discipline = discipline
    active_category = category
    active_tag = tag
    invalid_filters = []

    if active_discipline is not None:
        queryset = queryset.filter(discipline=active_discipline)
    if active_category is not None:
        queryset = queryset.filter(category=active_category)
    if active_tag is not None:
        queryset = queryset.filter(tags=active_tag)

    if active_discipline is None:
        slug = request.GET.get("discipline", "").strip()
        if slug:
            resolved = Discipline.objects.filter(slug=slug).first()
            if resolved is None:
                invalid_filters.append(f"Unknown discipline: {slug}")
            else:
                active_discipline = resolved
                queryset = queryset.filter(discipline=resolved)

    if active_category is None:
        slug = request.GET.get("category", "").strip()
        if slug:
            categories = Category.objects.filter(slug=slug)
            if active_discipline is not None:
                categories = categories.filter(discipline=active_discipline)
            resolved = categories.first()
            if resolved is None:
                invalid_filters.append(f"Unknown category: {slug}")
            elif active_discipline is None and categories.count() > 1:
                invalid_filters.append(
                    f"Category filter requires a discipline: {slug}"
                )
            else:
                active_category = resolved
                queryset = queryset.filter(category=resolved)

    if active_tag is None:
        slug = request.GET.get("tag", "").strip()
        if slug:
            resolved = Tag.objects.filter(slug=slug).first()
            if resolved is None:
                invalid_filters.append(f"Unknown tag: {slug}")
            else:
                active_tag = resolved
                queryset = queryset.filter(tags=resolved)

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
        "discipline": active_discipline,
        "category": active_category,
        "tag": active_tag,
    }
    return queryset, filters, search_query, invalid_filters


def _render_project_list(
    request, *, page_title, discipline=None, category=None, tag=None
):
    projects, filters, search_query, invalid_filters = _filter_projects(
        request,
        _published_projects(),
        discipline=discipline,
        category=category,
        tag=tag,
    )

    paginator = Paginator(projects, PROJECTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    disciplines = Discipline.objects.all()
    categories = Category.objects.select_related("discipline")
    if filters["discipline"] is not None:
        categories = categories.filter(discipline=filters["discipline"])
    tags = Tag.objects.filter(
        projects__status=Project.Status.PUBLISHED
    ).distinct()

    context = {
        "projects": page_obj.object_list,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_title": page_title,
        "search_query": search_query,
        "current_discipline": filters["discipline"],
        "current_category": filters["category"],
        "current_tag": filters["tag"],
        "disciplines": disciplines,
        "categories": categories,
        "tags": tags,
        "invalid_filters": invalid_filters,
        "result_count": paginator.count,
        "has_active_filters": bool(
            search_query
            or filters["discipline"]
            or filters["category"]
            or filters["tag"]
            or invalid_filters
        ),
        "show_discipline_filter": discipline is None,
        "show_category_filter": category is None,
        "show_tag_filter": tag is None,
    }
    return render(request, "works.html", context)


def works(request):
    return _render_project_list(request, page_title="My Works")


def discipline_detail(request, slug):
    discipline = get_object_or_404(Discipline, slug=slug)
    return _render_project_list(
        request, page_title=discipline.name, discipline=discipline
    )


def category_detail(request, discipline_slug, category_slug):
    discipline = get_object_or_404(Discipline, slug=discipline_slug)
    category = get_object_or_404(
        Category, discipline=discipline, slug=category_slug
    )
    return _render_project_list(
        request,
        page_title=category.name,
        discipline=discipline,
        category=category,
    )


def tag_detail(request, slug):
    tag = get_object_or_404(Tag, slug=slug)
    return _render_project_list(request, page_title=tag.name, tag=tag)


def about(request):
    return render(request, "about.html")

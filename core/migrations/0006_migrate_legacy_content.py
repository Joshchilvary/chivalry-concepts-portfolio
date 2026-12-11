from django.db import migrations
from django.utils.text import slugify

DISCIPLINES = (
    ("Graphic Design", "graphic-design", 0),
    ("Web Development", "web-development", 1),
)

# Evidence-based mapping of the existing free-text categories. Anything not
# listed here aborts the migration rather than silently discarding content.
CATEGORY_DISCIPLINE = {
    "branding": "graphic-design",
    "flyers": "graphic-design",
}


def _unique_slug(Project, value, pk):
    base = slugify(value)[:220].strip("-") or "project"
    slug = base
    counter = 2
    while Project.objects.exclude(pk=pk).filter(slug=slug).exists():
        suffix = f"-{counter}"
        slug = f"{base[: 220 - len(suffix)]}{suffix}"
        counter += 1
    return slug


def forwards(apps, schema_editor):
    Discipline = apps.get_model("core", "Discipline")
    Category = apps.get_model("core", "Category")
    Technology = apps.get_model("core", "Technology")
    Project = apps.get_model("core", "Project")
    ProjectImage = apps.get_model("core", "ProjectImage")

    disciplines = {}
    for name, slug, order in DISCIPLINES:
        discipline, _ = Discipline.objects.get_or_create(
            slug=slug, defaults={"name": name, "order": order}
        )
        disciplines[slug] = discipline

    category_cache = {}
    for project in Project.objects.all().order_by("id"):
        raw_category = (project.legacy_category or "").strip()
        key = raw_category.lower()
        if key not in CATEGORY_DISCIPLINE:
            raise RuntimeError(
                "Unmapped legacy category %r on Project %s; refusing to "
                "discard data." % (raw_category, project.pk)
            )

        discipline = disciplines[CATEGORY_DISCIPLINE[key]]
        category_slug = slugify(raw_category) or "category"
        cache_key = (discipline.pk, category_slug)
        if cache_key not in category_cache:
            category, _ = Category.objects.get_or_create(
                discipline=discipline,
                slug=category_slug,
                defaults={"name": raw_category},
            )
            category_cache[cache_key] = category

        project.discipline = discipline
        project.category = category_cache[cache_key]
        project.status = "published"
        project.slug = _unique_slug(Project, project.title, project.pk)
        project.save()

        seen_tools = set()
        for raw_tool in (project.tools_used or "").split(","):
            name = raw_tool.strip()
            if not name:
                continue
            tool_key = name.lower()
            if tool_key in seen_tools:
                continue
            seen_tools.add(tool_key)
            technology, _ = Technology.objects.get_or_create(
                slug=slugify(name)[:120] or "technology",
                defaults={"name": name},
            )
            project.technologies.add(technology)

    for project in Project.objects.all().order_by("id"):
        for index, image in enumerate(
            ProjectImage.objects.filter(project=project).order_by("id")
        ):
            image.display_order = index
            image.save(update_fields=["display_order"])


def backwards(apps, schema_editor):
    Project = apps.get_model("core", "Project")

    for project in Project.objects.all().order_by("id"):
        category_name = project.category.name if project.category_id else ""
        technology_names = list(
            project.technologies.order_by("name").values_list("name", flat=True)
        )
        project.legacy_category = category_name
        project.tools_used = ", ".join(technology_names)
        project.save(update_fields=["legacy_category", "tools_used"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_cms_models_and_project_fields"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]

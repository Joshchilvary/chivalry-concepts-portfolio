import django.db.models.deletion
from django.db import migrations, models


PROJECT_TYPES = (
    ("graphic-design", "branding", "Branding", 0),
    ("graphic-design", "flyers", "Flyer Design", 1),
    ("graphic-design", "logo-design", "Logo Design", 2),
    ("graphic-design", "social-media-design", "Social Media Design", 3),
    ("web-development", "website", "Website", 0),
    ("web-development", "web-application", "Web Application", 1),
    ("web-development", "e-commerce", "E-commerce", 2),
    ("web-development", "dashboard", "Dashboard", 3),
)

MODEL_RENAMES = (
    ("category", "projecttype", "category", "project type"),
    ("discipline", "category", "discipline", "category"),
)


def _rename_default_permissions(apps, schema_editor, *, forward):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    database = schema_editor.connection.alias

    for old_model, new_model, old_label, new_label in MODEL_RENAMES:
        content_type = (
            ContentType.objects.using(database)
            .filter(app_label="core", model=new_model)
            .first()
        )
        if content_type is None:
            content_type = (
                ContentType.objects.using(database)
                .filter(app_label="core", model=old_model)
                .first()
            )
        if content_type is None:
            continue

        source_model, target_model = (
            (old_model, new_model) if forward else (new_model, old_model)
        )
        source_label, target_label = (
            (old_label, new_label) if forward else (new_label, old_label)
        )
        for action in ("add", "change", "delete", "view"):
            Permission.objects.using(database).filter(
                content_type_id=content_type.pk,
                codename=f"{action}_{source_model}",
            ).update(
                codename=f"{action}_{target_model}",
                name=f"Can {action} {target_label}",
            )


def forwards(apps, schema_editor):
    Category = apps.get_model("core", "Category")
    ProjectType = apps.get_model("core", "ProjectType")
    Project = apps.get_model("core", "Project")
    database = schema_editor.connection.alias

    category_defaults = {
        "graphic-design": ("Graphic Design", 0),
        "web-development": ("Web Development", 1),
    }
    categories = {}
    for slug in ("graphic-design", "web-development"):
        name, order = category_defaults[slug]
        category, _ = Category.objects.using(database).get_or_create(
            slug=slug,
            defaults={"name": name, "order": order},
        )
        categories[slug] = category

    inconsistent_projects = []
    for project in Project.objects.using(database).select_related(
        "category", "project_type"
    ):
        if project.project_type.category_id != project.category_id:
            inconsistent_projects.append(project.pk)
    if inconsistent_projects:
        raise RuntimeError(
            "Projects have mismatched categories and project types "
            "(IDs: %s); refusing to continue."
            % ", ".join(str(pk) for pk in inconsistent_projects)
        )

    _rename_default_permissions(apps, schema_editor, forward=True)

    for category_slug, type_slug, name, order in PROJECT_TYPES:
        category = categories[category_slug]
        project_type = (
            ProjectType.objects.using(database)
            .filter(category_id=category.pk, slug=type_slug)
            .first()
        )
        if project_type is not None:
            if type_slug == "flyers" and project_type.name == "Flyers":
                project_type.name = name
                project_type.save(using=database, update_fields=["name"])
            elif project_type.name != name:
                raise RuntimeError(
                    "Project type %r has unexpected name %r; refusing to "
                    "overwrite it." % (type_slug, project_type.name)
                )
            continue

        ProjectType.objects.using(database).create(
            category_id=category.pk,
            slug=type_slug,
            name=name,
            order=order,
        )


def backwards(apps, schema_editor):
    ProjectType = apps.get_model("core", "ProjectType")
    database = schema_editor.connection.alias
    _rename_default_permissions(apps, schema_editor, forward=False)
    ProjectType.objects.using(database).filter(
        category__slug="graphic-design",
        slug="flyers",
        name="Flyer Design",
    ).update(name="Flyers")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_finalize_cms_schema"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RenameModel(
            old_name="Category",
            new_name="ProjectType",
        ),
        migrations.RemoveConstraint(
            model_name="projecttype",
            name="uniq_category_discipline_slug",
        ),
        migrations.RenameField(
            model_name="project",
            old_name="category",
            new_name="project_type",
        ),
        migrations.RenameField(
            model_name="projecttype",
            old_name="discipline",
            new_name="category",
        ),
        migrations.RenameModel(
            old_name="Discipline",
            new_name="Category",
        ),
        migrations.RenameField(
            model_name="project",
            old_name="discipline",
            new_name="category",
        ),
        migrations.AlterField(
            model_name="projecttype",
            name="category",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="project_types",
                to="core.category",
            ),
        ),
        migrations.AddConstraint(
            model_name="projecttype",
            constraint=models.UniqueConstraint(
                fields=("category", "slug"),
                name="uniq_projecttype_category_slug",
            ),
        ),
        migrations.AlterModelOptions(
            name="projecttype",
            options={
                "ordering": ("order", "name"),
                "verbose_name": "project type",
                "verbose_name_plural": "project types",
            },
        ),
        migrations.RunPython(forwards, backwards),
    ]

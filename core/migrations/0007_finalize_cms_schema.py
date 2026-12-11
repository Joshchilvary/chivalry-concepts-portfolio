import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_migrate_legacy_content"),
    ]

    operations = [
        # Give the legacy columns a default so RemoveField remains reversible
        # on databases that need one when re-adding it during a rollback.
        migrations.AlterField(
            model_name="project",
            name="legacy_category",
            field=models.CharField(default="", max_length=100),
        ),
        migrations.RemoveField(
            model_name="project",
            name="legacy_category",
        ),
        migrations.AlterField(
            model_name="project",
            name="tools_used",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.RemoveField(
            model_name="project",
            name="tools_used",
        ),
        migrations.AlterField(
            model_name="project",
            name="slug",
            field=models.SlugField(blank=True, max_length=220, unique=True),
        ),
        migrations.AlterField(
            model_name="project",
            name="discipline",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="projects",
                to="core.discipline",
            ),
        ),
        migrations.AlterField(
            model_name="project",
            name="category",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="projects",
                to="core.category",
            ),
        ),
        migrations.AlterModelOptions(
            name="project",
            options={"ordering": ("-created_at",)},
        ),
        migrations.AddIndex(
            model_name="project",
            index=models.Index(
                fields=["status", "featured"],
                name="project_status_featured_idx",
            ),
        ),
        migrations.AlterModelOptions(
            name="projectimage",
            options={"ordering": ("display_order", "id")},
        ),
        migrations.AddIndex(
            model_name="projectimage",
            index=models.Index(
                fields=["project", "display_order"],
                name="projectimage_order_idx",
            ),
        ),
    ]

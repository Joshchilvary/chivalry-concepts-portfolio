import core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0008_restructure_taxonomy"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="challenge",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="client",
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name="project",
            name="duration",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="project",
            name="features",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="outcome",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="project_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="project",
            name="role",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="solution",
            field=models.TextField(blank=True),
        ),
        migrations.CreateModel(
            name="PortfolioProfile",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "resume",
                    models.FileField(
                        blank=True,
                        upload_to="resumes/",
                        validators=[core.validators.validate_pdf_upload],
                        help_text="Upload a PDF resume. Replacing this file replaces the public resume.",
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "public portfolio profile",
                "verbose_name_plural": "public portfolio profile",
            },
        ),
    ]

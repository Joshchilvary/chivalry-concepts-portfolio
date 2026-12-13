from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0009_resume_and_project_case_studies"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="cover_image_position",
            field=models.CharField(
                blank=True,
                choices=[
                    ("center", "Center"),
                    ("top", "Top"),
                    ("bottom", "Bottom"),
                    ("left", "Left"),
                    ("right", "Right"),
                ],
                default="center",
                help_text="Adjusts the 4:3 card crop without changing the original image.",
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="project",
            name="cover_image",
            field=models.ImageField(
                help_text=(
                    "Recommended: 1600 x 1200 pixels, 4:3 landscape, WebP or JPEG, "
                    "about 500 KB or less. Used in project cards and featured work."
                ),
                upload_to="projects/",
            ),
        ),
    ]

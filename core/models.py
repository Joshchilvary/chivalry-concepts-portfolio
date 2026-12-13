from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify

from .storage import get_resume_storage
from .validators import validate_pdf_upload


def _unique_slug(model, value, *, instance_pk=None, max_length=220, filters=None):
    """Return a unique slug for ``model``, adding -2, -3, ... on collision."""
    base = slugify(value)[:max_length].strip("-") or "item"
    slug = base
    counter = 2
    qs = model._default_manager.all()
    if filters:
        qs = qs.filter(**filters)
    if instance_pk is not None:
        qs = qs.exclude(pk=instance_pk)
    while qs.filter(slug=slug).exists():
        suffix = f"-{counter}"
        slug = f"{base[: max_length - len(suffix)]}{suffix}"
        counter += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "name")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(
                Category, self.name, instance_pk=self.pk, max_length=120
            )
        super().save(*args, **kwargs)


class ProjectType(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="project_types"
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "name")
        verbose_name = "project type"
        verbose_name_plural = "project types"
        constraints = [
            models.UniqueConstraint(
                fields=("category", "slug"),
                name="uniq_projecttype_category_slug",
            )
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug and self.category_id:
            self.slug = _unique_slug(
                ProjectType,
                self.name,
                instance_pk=self.pk,
                max_length=120,
                filters={"category_id": self.category_id},
            )
        super().save(*args, **kwargs)


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(
                Tag, self.name, instance_pk=self.pk, max_length=60
            )
        super().save(*args, **kwargs)


class Technology(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(
                Technology, self.name, instance_pk=self.pk, max_length=120
            )
        super().save(*args, **kwargs)


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    class CoverPosition(models.TextChoices):
        CENTER = "center", "Center"
        TOP = "top", "Top"
        BOTTOM = "bottom", "Bottom"
        LEFT = "left", "Left"
        RIGHT = "right", "Right"

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    summary = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="projects"
    )
    project_type = models.ForeignKey(
        ProjectType, on_delete=models.PROTECT, related_name="projects"
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="projects")
    technologies = models.ManyToManyField(
        Technology, blank=True, related_name="projects"
    )
    cover_image = models.ImageField(
        upload_to="projects/",
        help_text=(
            "Recommended: 1600 x 1200 pixels, 4:3 landscape, WebP or JPEG, "
            "about 500 KB or less. Used in project cards and featured work."
        ),
    )
    cover_image_position = models.CharField(
        max_length=10,
        choices=CoverPosition.choices,
        default=CoverPosition.CENTER,
        blank=True,
        help_text="Adjusts the 4:3 card crop without changing the original image.",
    )
    featured = models.BooleanField(default=False)
    design_process = models.TextField(blank=True)
    challenge = models.TextField(blank=True)
    role = models.TextField(blank=True)
    solution = models.TextField(blank=True)
    features = models.TextField(blank=True)
    outcome = models.TextField(blank=True)
    project_date = models.DateField(blank=True, null=True)
    client = models.CharField(max_length=200, blank=True)
    duration = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    live_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(
                fields=("status", "featured"),
                name="project_status_featured_idx",
            )
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.category_id and self.project_type_id:
            if self.project_type.category_id != self.category_id:
                raise ValidationError(
                    {
                        "project_type": (
                            "The selected project type does not belong to the "
                            "selected category."
                        )
                    }
                )

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(
                Project, self.title, instance_pk=self.pk, max_length=220
            )
        super().save(*args, **kwargs)


class ProjectImage(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="images"
    )
    image = models.ImageField(upload_to="projects/gallery/")
    caption = models.CharField(max_length=255, blank=True)
    alt_text = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("display_order", "id")
        indexes = [
            models.Index(
                fields=("project", "display_order"),
                name="projectimage_order_idx",
            )
        ]

    def __str__(self):
        return self.caption or f"Image for {self.project.title}"


class PortfolioProfile(models.Model):
    resume = models.FileField(
        upload_to="resumes/",
        storage=get_resume_storage,
        blank=True,
        validators=[validate_pdf_upload],
        help_text="Upload a PDF resume. Replacing this file replaces the public resume.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "public portfolio profile"
        verbose_name_plural = "public portfolio profile"

    def __str__(self):
        return "Public portfolio profile"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

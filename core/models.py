from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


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


class Discipline(models.Model):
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
                Discipline, self.name, instance_pk=self.pk, max_length=120
            )
        super().save(*args, **kwargs)


class Category(models.Model):
    discipline = models.ForeignKey(
        Discipline, on_delete=models.PROTECT, related_name="categories"
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("discipline", "slug"),
                name="uniq_category_discipline_slug",
            )
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug and self.discipline_id:
            self.slug = _unique_slug(
                Category,
                self.name,
                instance_pk=self.pk,
                max_length=120,
                filters={"discipline_id": self.discipline_id},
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

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    summary = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    discipline = models.ForeignKey(
        Discipline, on_delete=models.PROTECT, related_name="projects"
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="projects"
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="projects")
    technologies = models.ManyToManyField(
        Technology, blank=True, related_name="projects"
    )
    cover_image = models.ImageField(upload_to="projects/")
    featured = models.BooleanField(default=False)
    design_process = models.TextField(blank=True)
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
        if self.category_id and self.discipline_id:
            if self.category.discipline_id != self.discipline_id:
                raise ValidationError(
                    {
                        "category": (
                            "The selected category does not belong to the "
                            "selected discipline."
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

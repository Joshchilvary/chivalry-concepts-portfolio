from django.contrib import admin
from django.utils.html import format_html

from .models import (
    Category,
    PortfolioProfile,
    Project,
    ProjectImage,
    ProjectType,
    Tag,
    Technology,
)


@admin.register(PortfolioProfile)
class PortfolioProfileAdmin(admin.ModelAdmin):
    fields = ("resume", "updated_at")
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return not PortfolioProfile.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "order")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")


@admin.register(ProjectType)
class ProjectTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "slug", "order")
    list_filter = ("category",)
    search_fields = ("name", "category__name")
    autocomplete_fields = ("category",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")
    list_select_related = ("category",)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("name",)


@admin.register(Technology)
class TechnologyAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("name",)


class ProjectImageInline(admin.TabularInline):
    model = ProjectImage
    extra = 1
    fields = ("image", "caption", "alt_text", "display_order")
    ordering = ("display_order", "id")
    show_change_link = True


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "project_type",
        "status",
        "featured",
        "updated_at",
    )
    list_filter = (
        "status",
        "featured",
        "category",
        "project_type",
        "tags",
        "technologies",
    )
    search_fields = (
        "title",
        "slug",
        "summary",
        "description",
        "category__name",
        "project_type__name",
        "tags__name",
        "technologies__name",
    )
    autocomplete_fields = ("category", "project_type")
    filter_horizontal = ("tags", "technologies")
    inlines = (ProjectImageInline,)
    readonly_fields = ("cover_preview", "created_at", "updated_at")
    date_hierarchy = "created_at"
    list_select_related = ("category", "project_type")
    save_on_top = True
    fieldsets = (
        ("Basics", {"fields": ("title", "slug", "summary", "description")}),
        (
            "Classification",
            {
                "fields": (
                    "category",
                    "project_type",
                    "tags",
                    "technologies",
                )
            },
        ),
        ("Media", {"fields": ("cover_image", "cover_preview", "cover_image_position")}),
        (
            "Case study",
            {
                "fields": (
                    "challenge",
                    "role",
                    "solution",
                    "features",
                    "outcome",
                    "design_process",
                ),
            },
        ),
        (
            "Project details",
            {
                "fields": ("project_date", "client", "duration"),
            },
        ),
        ("Links", {"fields": ("live_url", "github_url")}),
        ("Publishing", {"fields": ("status", "featured")}),
        (
            "Metadata",
            {
                "fields": ("created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )

    def get_prepopulated_fields(self, request, obj=None):
        if obj is None:
            return {"slug": ("title",)}
        return {}

    def cover_preview(self, obj):
        if not obj or not obj.cover_image:
            return "No cover image"
        return format_html(
            '<img src="{}" alt="{} cover preview" '
            'style="width:240px;height:auto;aspect-ratio:4/3;'
            'object-fit:cover;object-position:{};" />',
            obj.cover_image.url,
            obj.title,
            obj.cover_image_position or "center",
        )
    cover_preview.short_description = "Cover preview"


@admin.register(ProjectImage)
class ProjectImageAdmin(admin.ModelAdmin):
    list_display = ("caption", "project", "display_order")
    list_filter = ("project",)
    search_fields = ("caption", "alt_text", "project__title")
    autocomplete_fields = ("project",)
    ordering = ("project", "display_order", "id")

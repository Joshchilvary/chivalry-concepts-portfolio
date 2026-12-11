from django.contrib import admin

from .models import Category, Discipline, Project, ProjectImage, Tag, Technology


@admin.register(Discipline)
class DisciplineAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "order")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "discipline", "slug", "order")
    list_filter = ("discipline",)
    search_fields = ("name", "discipline__name")
    autocomplete_fields = ("discipline",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("order", "name")
    list_select_related = ("discipline",)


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
        "discipline",
        "category",
        "status",
        "featured",
        "updated_at",
    )
    list_filter = (
        "status",
        "featured",
        "discipline",
        "category",
        "tags",
        "technologies",
    )
    search_fields = (
        "title",
        "slug",
        "summary",
        "description",
        "discipline__name",
        "category__name",
        "tags__name",
        "technologies__name",
    )
    autocomplete_fields = ("discipline", "category")
    filter_horizontal = ("tags", "technologies")
    inlines = (ProjectImageInline,)
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "created_at"
    list_select_related = ("discipline", "category")
    save_on_top = True
    fieldsets = (
        ("Basics", {"fields": ("title", "slug", "summary", "description")}),
        (
            "Classification",
            {"fields": ("discipline", "category", "tags", "technologies")},
        ),
        ("Media", {"fields": ("cover_image",)}),
        ("Process", {"fields": ("design_process",)}),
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


@admin.register(ProjectImage)
class ProjectImageAdmin(admin.ModelAdmin):
    list_display = ("caption", "project", "display_order")
    list_filter = ("project",)
    search_fields = ("caption", "alt_text", "project__title")
    autocomplete_fields = ("project",)
    ordering = ("project", "display_order", "id")

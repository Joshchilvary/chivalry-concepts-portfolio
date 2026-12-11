from io import BytesIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase
from django.urls import reverse
from PIL import Image

from .models import Category, Discipline, Project, ProjectImage, Tag, Technology


def make_image_file(name="test.jpg"):
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "white").save(buffer, format="JPEG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/jpeg")


class BaseDataTestCase(TestCase):
    def setUp(self):
        self.graphic = Discipline.objects.get(slug="graphic-design")
        self.web = Discipline.objects.get(slug="web-development")
        self.branding = Category.objects.create(
            discipline=self.graphic, name="Branding"
        )
        self.websites = Category.objects.create(
            discipline=self.web, name="Websites"
        )

    def create_project(self, **overrides):
        data = {
            "title": "Test Project",
            "description": "A test project description.",
            "discipline": self.graphic,
            "category": self.branding,
            "cover_image": "projects/test-cover.jpg",
        }
        data.update(overrides)
        return Project.objects.create(**data)


class DisciplineMigrationTests(TestCase):
    def test_disciplines_created_by_data_migration(self):
        self.assertTrue(Discipline.objects.filter(slug="graphic-design").exists())
        self.assertTrue(Discipline.objects.filter(slug="web-development").exists())


class ProjectModelTests(BaseDataTestCase):
    def test_slug_is_generated(self):
        project = self.create_project(title="My Unique Project")
        self.assertEqual(project.slug, "my-unique-project")

    def test_slug_collisions_are_resolved(self):
        first = self.create_project(title="Same Title")
        second = self.create_project(title="Same Title")
        self.assertEqual(first.slug, "same-title")
        self.assertEqual(second.slug, "same-title-2")

    def test_slug_is_stable_after_title_change(self):
        project = self.create_project(title="Original Title")
        project.title = "Completely Different Title"
        project.save()
        project.refresh_from_db()
        self.assertEqual(project.slug, "original-title")

    def test_new_projects_default_to_draft(self):
        project = self.create_project()
        self.assertEqual(project.status, Project.Status.DRAFT)

    def test_category_discipline_mismatch_is_invalid(self):
        project = Project(
            title="Mismatch",
            slug="mismatch",
            description="Description.",
            discipline=self.graphic,
            category=self.websites,
            cover_image="projects/mismatch.jpg",
        )
        with self.assertRaises(ValidationError):
            project.full_clean()

    def test_technologies_can_be_assigned(self):
        project = self.create_project()
        technology = Technology.objects.create(name="Adobe Illustrator")
        project.technologies.add(technology)
        self.assertIn(technology, project.technologies.all())


class ProjectVisibilityTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.technology = Technology.objects.create(name="Adobe Illustrator")
        self.published = self.create_project(
            title="Published Project",
            status=Project.Status.PUBLISHED,
            featured=True,
        )
        self.published.technologies.add(self.technology)
        self.draft = self.create_project(
            title="Draft Project",
            status=Project.Status.DRAFT,
            featured=True,
        )

    def test_draft_detail_returns_404(self):
        response = self.client.get(
            reverse("project_detail", args=[self.draft.id])
        )
        self.assertEqual(response.status_code, 404)

    def test_published_detail_returns_200(self):
        response = self.client.get(
            reverse("project_detail", args=[self.published.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_published_detail_displays_technologies(self):
        response = self.client.get(
            reverse("project_detail", args=[self.published.id])
        )
        self.assertContains(response, "Adobe Illustrator")

    def test_works_excludes_drafts(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")

    def test_home_excludes_drafts(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")


class AdminConfigurationTests(BaseDataTestCase):
    def test_all_models_are_registered(self):
        for model in (Discipline, Category, Tag, Technology, Project, ProjectImage):
            self.assertIn(model, admin.site._registry)

    def test_project_admin_includes_gallery_inline(self):
        project_admin = admin.site._registry[Project]
        self.assertTrue(
            any(inline.model is ProjectImage for inline in project_admin.inlines)
        )

    def test_admin_form_rejects_category_discipline_mismatch(self):
        request = RequestFactory().get("/admin/")
        request.user = get_user_model().objects.create_superuser(
            username="admin", email="admin@example.com", password="password"
        )
        form_class = admin.site._registry[Project].get_form(request)
        form = form_class(
            data={
                "title": "Admin Mismatch",
                "slug": "admin-mismatch",
                "description": "Description.",
                "discipline": self.graphic.pk,
                "category": self.websites.pk,
                "status": Project.Status.DRAFT,
            },
            files={"cover_image": make_image_file()},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("category", form.errors)

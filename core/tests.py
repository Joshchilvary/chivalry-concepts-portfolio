import os
import subprocess
import sys
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import (
    RequestFactory,
    SimpleTestCase,
    TestCase,
    TransactionTestCase,
    override_settings,
)
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from PIL import Image
from tempfile import TemporaryDirectory
from django.core.files.base import ContentFile

from .models import (
    Category,
    PortfolioProfile,
    Project,
    ProjectImage,
    ProjectType,
    Tag,
    Technology,
)


class DeploymentSettingsTests(SimpleTestCase):
    project_root = Path(__file__).resolve().parents[1]

    def run_settings_process(self, *, debug, database_url, cloudinary_url, code):
        environment = os.environ.copy()
        environment.update(
            {
                "DEBUG": debug,
                "DATABASE_URL": database_url,
                "CLOUDINARY_URL": cloudinary_url,
                "DJANGO_SETTINGS_MODULE": "portfolio.settings",
                "SECRET_KEY": "deployment-settings-test-key",
            }
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=self.project_root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_production_requires_database_url(self):
        result = self.run_settings_process(
            debug="False",
            database_url="",
            cloudinary_url="cloudinary://test:test@example",
            code="import portfolio.settings",
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DATABASE_URL must be set", result.stderr)

    def test_local_development_uses_filesystem_storage_and_sqlite(self):
        result = self.run_settings_process(
            debug="True",
            database_url="",
            cloudinary_url="",
            code=(
                "import django; django.setup(); "
                "from django.conf import settings; "
                "from core.models import PortfolioProfile; "
                "print(settings.DATABASES['default']['ENGINE']); "
                "print(type(PortfolioProfile._meta.get_field('resume').storage).__name__)"
            ),
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("django.db.backends.sqlite3", result.stdout)
        self.assertIn("FileSystemStorage", result.stdout)

    def test_production_resume_uses_raw_cloudinary_storage(self):
        result = self.run_settings_process(
            debug="False",
            database_url="postgresql://test:test@127.0.0.1:1/test",
            cloudinary_url="cloudinary://test:test@example",
            code=(
                "import django; django.setup(); "
                "from cloudinary_storage.storage import "
                "MediaCloudinaryStorage, RawMediaCloudinaryStorage; "
                "from django.core.files.storage import storages; "
                "from core.models import PortfolioProfile; "
                "assert isinstance(storages['default'], MediaCloudinaryStorage); "
                "assert isinstance(PortfolioProfile._meta.get_field('resume').storage, "
                "RawMediaCloudinaryStorage)"
            ),
        )

        self.assertEqual(result.returncode, 0, result.stderr)


class EnsureAdminCommandTests(SimpleTestCase):
    def run_command(self, environment):
        output = StringIO()
        with patch.dict(os.environ, environment, clear=True):
            call_command("ensure_admin", stdout=output, stderr=output)
        return output.getvalue()

    @patch("core.management.commands.ensure_admin.get_user_model")
    def test_creates_superuser_with_configured_database_manager(self, get_user_model):
        manager = Mock()
        manager.filter.return_value.exists.return_value = False
        model = Mock()
        model.USERNAME_FIELD = "username"
        model._default_manager.db_manager.return_value = manager
        get_user_model.return_value = model
        password = "do-not-print-this-password"

        output = self.run_command(
            {
                "DJANGO_SUPERUSER_USERNAME": "portfolio-admin",
                "DJANGO_SUPERUSER_EMAIL": "admin@example.test",
                "DJANGO_SUPERUSER_PASSWORD": password,
            }
        )

        model._default_manager.db_manager.assert_called_once_with("default")
        manager.create_superuser.assert_called_once_with(
            username="portfolio-admin",
            email="admin@example.test",
            password=password,
        )
        self.assertNotIn(password, output)

    @patch("core.management.commands.ensure_admin.get_user_model")
    def test_missing_all_variables_skips_without_database_access(self, get_user_model):
        output = self.run_command({})

        self.assertIn("skipped", output)
        get_user_model.assert_not_called()

    def test_partial_configuration_fails_and_does_not_expose_password(self):
        secret = "private-bootstrap-secret"
        output = StringIO()
        with (
            patch.dict(
                os.environ,
                {
                    "DJANGO_SUPERUSER_USERNAME": "portfolio-admin",
                    "DJANGO_SUPERUSER_PASSWORD": secret,
                },
                clear=True,
            ),
            self.assertRaisesMessage(CommandError, "Incomplete admin bootstrap"),
        ):
            call_command("ensure_admin", stdout=output, stderr=output)

        self.assertNotIn(secret, output.getvalue())

    @patch("core.management.commands.ensure_admin.get_user_model")
    def test_existing_user_is_not_modified(self, get_user_model):
        manager = Mock()
        manager.filter.return_value.exists.return_value = True
        model = Mock()
        model.USERNAME_FIELD = "username"
        model._default_manager.db_manager.return_value = manager
        get_user_model.return_value = model

        output = self.run_command(
            {
                "DJANGO_SUPERUSER_USERNAME": "portfolio-admin",
                "DJANGO_SUPERUSER_EMAIL": "new-address@example.test",
                "DJANGO_SUPERUSER_PASSWORD": "never-print-me",
            }
        )

        manager.create_superuser.assert_not_called()
        self.assertIn("already exists", output)
        self.assertNotIn("never-print-me", output)


def make_image_file(name="test.jpg"):
    buffer = BytesIO()
    Image.new("RGB", (2, 2), "white").save(buffer, format="JPEG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/jpeg")


class BaseDataTestCase(TestCase):
    def setUp(self):
        self.graphic = Category.objects.get(slug="graphic-design")
        self.web = Category.objects.get(slug="web-development")
        self.branding = ProjectType.objects.get(
            category=self.graphic, slug="branding"
        )
        self.websites = ProjectType.objects.get(
            category=self.web, slug="website"
        )

    def create_project(self, **overrides):
        data = {
            "title": "Test Project",
            "description": "A test project description.",
            "category": self.graphic,
            "project_type": self.branding,
            "cover_image": "projects/test-cover.jpg",
        }
        data.update(overrides)
        return Project.objects.create(**data)


class CategoryMigrationTests(TestCase):
    def test_categories_are_preserved(self):
        self.assertTrue(Category.objects.filter(slug="graphic-design").exists())
        self.assertTrue(Category.objects.filter(slug="web-development").exists())

    def test_project_types_are_available(self):
        self.assertTrue(
            ProjectType.objects.filter(
                category__slug="graphic-design", slug="branding"
            ).exists()
        )
        self.assertTrue(
            ProjectType.objects.filter(
                category__slug="graphic-design",
                slug="flyers",
                name="Flyer Design",
            ).exists()
        )
        self.assertTrue(
            ProjectType.objects.filter(
                category__slug="web-development", slug="web-application"
            ).exists()
        )


class TaxonomyMigrationTests(TransactionTestCase):
    migrate_from = ("core", "0007_finalize_cms_schema")
    migrate_to = ("core", "0008_restructure_taxonomy")

    def tearDown(self):
        call_command("migrate", verbosity=0, interactive=False)
        super().tearDown()

    def test_rename_preserves_records_and_supports_rollback_and_reapply(self):
        using = connection.alias
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps

        Discipline = old_apps.get_model("core", "Discipline")
        OldCategory = old_apps.get_model("core", "Category")
        OldProject = old_apps.get_model("core", "Project")
        OldProjectImage = old_apps.get_model("core", "ProjectImage")
        OldTag = old_apps.get_model("core", "Tag")
        OldTechnology = old_apps.get_model("core", "Technology")

        graphic = Discipline.objects.using(using).get(slug="graphic-design")
        web = Discipline.objects.using(using).get(slug="web-development")
        branding = OldCategory.objects.using(using).get(
            discipline=graphic, slug="branding"
        )
        flyers = OldCategory.objects.using(using).get(
            discipline=graphic, slug="flyers"
        )
        old_category_content_type = ContentType.objects.using(using).get(
            app_label="core", model="projecttype"
        )
        old_discipline_content_type = ContentType.objects.using(using).get(
            app_label="core", model="category"
        )
        category_permission = Permission.objects.using(using).get(
            content_type_id=old_category_content_type.pk,
            codename="add_category",
        )
        discipline_permission = Permission.objects.using(using).get(
            content_type_id=old_discipline_content_type.pk,
            codename="add_discipline",
        )
        custom_permission = Permission.objects.using(using).create(
            content_type_id=old_category_content_type.pk,
            name="Can review category",
            codename="review_category",
        )
        tag = OldTag.objects.using(using).create(name="Migration Tag")
        technology = OldTechnology.objects.using(using).create(
            name="Migration Tool"
        )
        project = OldProject.objects.using(using).create(
            title="Migration Preservation Project",
            slug="migration-preservation-project",
            summary="Preserve this summary.",
            description="Preserve this description.",
            discipline=graphic,
            category=flyers,
            cover_image="projects/preserved-cover.jpg",
            featured=True,
            status="published",
            live_url="https://example.com/project",
            github_url="https://github.com/example/project",
        )
        project.tags.add(tag)
        project.technologies.add(technology)
        gallery = OldProjectImage.objects.using(using).create(
            project=project,
            image="projects/gallery/preserved-image.jpg",
            caption="Preserved gallery image",
            alt_text="A preserved project image",
            display_order=3,
        )

        project_id = project.pk
        category_ids = (graphic.pk, web.pk, branding.pk, flyers.pk)
        category_content_type_id = old_category_content_type.pk
        discipline_content_type_id = old_discipline_content_type.pk
        category_permission_id = category_permission.pk
        discipline_permission_id = discipline_permission.pk
        custom_permission_id = custom_permission.pk
        tag_id = tag.pk
        technology_id = technology.pk
        gallery_id = gallery.pk

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        executor = MigrationExecutor(connection)
        new_apps = executor.loader.project_state([self.migrate_to]).apps
        Category = new_apps.get_model("core", "Category")
        ProjectType = new_apps.get_model("core", "ProjectType")
        Project = new_apps.get_model("core", "Project")
        ProjectImage = new_apps.get_model("core", "ProjectImage")

        migrated_project = Project.objects.using(using).get(pk=project_id)
        self.assertEqual(migrated_project.category_id, category_ids[0])
        self.assertEqual(migrated_project.project_type_id, category_ids[3])
        self.assertEqual(migrated_project.slug, "migration-preservation-project")
        self.assertEqual(migrated_project.cover_image.name, "projects/preserved-cover.jpg")
        self.assertEqual(migrated_project.status, "published")
        self.assertTrue(migrated_project.featured)
        self.assertEqual(migrated_project.live_url, "https://example.com/project")
        self.assertEqual(migrated_project.github_url, "https://github.com/example/project")
        self.assertEqual(
            list(
                migrated_project.tags.using(using).values_list("pk", flat=True)
            ),
            [tag_id],
        )
        self.assertEqual(
            list(
                migrated_project.technologies.using(using).values_list(
                    "pk", flat=True
                )
            ),
            [technology_id],
        )
        migrated_gallery = ProjectImage.objects.using(using).get(pk=gallery_id)
        self.assertEqual(
            migrated_gallery.image.name,
            "projects/gallery/preserved-image.jpg",
        )
        self.assertEqual(migrated_gallery.display_order, 3)
        self.assertEqual(
            Category.objects.using(using).get(pk=category_ids[0]).slug,
            "graphic-design",
        )
        self.assertEqual(
            ProjectType.objects.using(using).get(pk=category_ids[3]).name,
            "Flyer Design",
        )
        self.assertEqual(
            ProjectType.objects.using(using).get(pk=category_ids[3]).slug,
            "flyers",
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=category_permission_id)
            .codename,
            "add_projecttype",
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=discipline_permission_id)
            .codename,
            "add_category",
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=discipline_permission_id)
            .content_type_id,
            discipline_content_type_id,
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=custom_permission_id)
            .content_type_id,
            category_content_type_id,
        )

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        executor = MigrationExecutor(connection)
        rolled_back_apps = executor.loader.project_state([self.migrate_from]).apps
        RolledBackProject = rolled_back_apps.get_model("core", "Project")
        rolled_back_project = RolledBackProject.objects.using(using).get(
            pk=project_id
        )
        self.assertEqual(rolled_back_project.discipline_id, category_ids[0])
        self.assertEqual(rolled_back_project.category_id, category_ids[3])
        self.assertEqual(
            rolled_back_project.tags.using(using).get().pk, tag_id
        )
        self.assertEqual(
            rolled_back_project.technologies.using(using).get().pk,
            technology_id,
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=category_permission_id)
            .codename,
            "add_category",
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=discipline_permission_id)
            .codename,
            "add_discipline",
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=discipline_permission_id)
            .content_type_id,
            discipline_content_type_id,
        )

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        executor = MigrationExecutor(connection)
        reapplied_apps = executor.loader.project_state([self.migrate_to]).apps
        ReappliedProjectType = reapplied_apps.get_model("core", "ProjectType")
        self.assertEqual(
            ReappliedProjectType.objects.using(using).filter(
                category_id=category_ids[0], slug="flyers"
            ).count(),
            1,
        )
        self.assertEqual(
            Permission.objects.using(using)
            .get(pk=custom_permission_id)
            .content_type_id,
            category_content_type_id,
        )
        self.assertEqual(
            ReappliedProjectType.objects.using(using).filter(
                category_id=category_ids[1], slug="web-application"
            ).count(),
            1,
        )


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

    def test_category_slug_is_generated(self):
        category = Category.objects.create(name="Digital Media")
        self.assertEqual(category.slug, "digital-media")

    def test_project_type_slug_is_generated_within_category(self):
        project_type = ProjectType.objects.create(
            category=self.graphic, name="Illustration Design"
        )
        self.assertEqual(project_type.slug, "illustration-design")

    def test_project_type_category_mismatch_is_invalid(self):
        project = Project(
            title="Mismatch",
            slug="mismatch",
            description="Description.",
            category=self.graphic,
            project_type=self.websites,
            cover_image="projects/mismatch.jpg",
        )
        with self.assertRaises(ValidationError):
            project.full_clean()

    def test_technologies_can_be_assigned(self):
        project = self.create_project()
        technology = Technology.objects.create(name="Adobe Illustrator")
        project.technologies.add(technology)
        self.assertIn(technology, project.technologies.all())

    def test_cover_image_position_defaults_to_center(self):
        project = self.create_project()
        self.assertEqual(project.cover_image_position, "center")

    def test_cover_image_position_accepts_focal_choice(self):
        project = self.create_project(cover_image_position="top")
        self.assertEqual(project.cover_image_position, "top")

    def test_case_study_fields_can_be_optional(self):
        project = self.create_project(
            challenge="A verified challenge",
            role="My contribution",
            solution="The implemented solution",
            features="A feature list",
            outcome="A completed outcome",
            project_date="2026-01-15",
            client="An optional client",
            duration="Two weeks",
        )
        self.assertEqual(project.challenge, "A verified challenge")
        self.assertEqual(project.role, "My contribution")
        self.assertEqual(project.solution, "The implemented solution")
        self.assertEqual(project.features, "A feature list")
        self.assertEqual(project.outcome, "A completed outcome")


class PortfolioProfileTests(TestCase):
    def test_pdf_validation_rejects_non_pdf_file(self):
        profile = PortfolioProfile(
            resume=SimpleUploadedFile(
                "resume.txt",
                b"not a pdf",
                content_type="text/plain",
            )
        )
        with self.assertRaises(ValidationError):
            profile.full_clean()

    def test_about_download_button_is_hidden_without_resume(self):
        response = self.client.get(reverse("about"))
        self.assertNotContains(response, "Download Resume")

    def test_about_creator_actions_include_whatsapp_and_conditional_resume(self):
        response = self.client.get(reverse("about"))
        html = response.content.decode()
        actions = html.split('<div class="about-profile-actions">', 1)[1].split(
            "</div>", 1
        )[0]
        self.assertIn('href="https://wa.me/2349029668725"', actions)
        self.assertIn("Start a Conversation", actions)
        self.assertNotIn("Download Resume", actions)

    def test_resume_download_returns_404_without_resume(self):
        response = self.client.get(reverse("resume_download"))
        self.assertEqual(response.status_code, 404)

    def test_resume_download_is_public_and_uses_safe_filename(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                profile = PortfolioProfile.get_solo()
                profile.resume.save(
                    "aondona-resume.pdf",
                    ContentFile(b"%PDF-1.4\n"),
                    save=True,
                )
                response = self.client.get(reverse("resume_download"))
                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    "Aondona-Joshua-Resume.pdf",
                    response["Content-Disposition"],
                )
                response.close()
                about = self.client.get(reverse("about"))
                html = about.content.decode()
                actions = html.split(
                    '<div class="about-profile-actions">', 1
                )[1].split("</div>", 1)[0]
                self.assertIn("Start a Conversation", actions)
                self.assertIn(
                    f'href="{reverse("resume_download")}"', actions
                )
                self.assertIn("Download Resume", actions)
                self.assertEqual(html.count("Download Resume"), 1)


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
            reverse("project_detail", args=[self.draft.slug])
        )
        self.assertEqual(response.status_code, 404)

    def test_nonexistent_slug_returns_404(self):
        response = self.client.get(
            reverse("project_detail", args=["does-not-exist"])
        )
        self.assertEqual(response.status_code, 404)

    def test_published_detail_returns_200(self):
        response = self.client.get(
            reverse("project_detail", args=[self.published.slug])
        )
        self.assertEqual(response.status_code, 200)

    def test_published_detail_displays_technologies(self):
        response = self.client.get(
            reverse("project_detail", args=[self.published.slug])
        )
        self.assertContains(response, "Adobe Illustrator")

    def test_published_detail_displays_populated_case_study_fields(self):
        self.published.challenge = "A clear challenge"
        self.published.role = "My exact contribution"
        self.published.solution = "The solution"
        self.published.features = "A key feature"
        self.published.outcome = "The outcome"
        self.published.save()
        response = self.client.get(
            reverse("project_detail", args=[self.published.slug])
        )
        self.assertContains(response, "Project Brief")
        self.assertContains(response, "A clear challenge")
        self.assertContains(response, "My exact contribution")
        self.assertContains(response, "The solution")
        self.assertContains(response, "A key feature")
        self.assertContains(response, "The outcome")

    def test_works_excludes_drafts(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")

    def test_home_excludes_drafts(self):
        self.draft.featured = True
        self.draft.save(update_fields=["featured"])
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")

    def test_home_includes_featured_project_with_urban_nights_slug(self):
        project = self.create_project(
            title="Urban Nights Flyer Series",
            status=Project.Status.PUBLISHED,
            featured=True,
        )
        self.assertEqual(project.slug, "urban-nights-flyer-series")

        response = self.client.get(reverse("home"))

        self.assertContains(response, project.title)

    def test_home_links_use_canonical_slug_urls(self):
        response = self.client.get(reverse("home"))
        self.assertContains(
            response,
            f'{reverse("project_detail", args=[self.published.slug])}?source=home',
        )
        self.assertNotContains(
            response,
            reverse("project_detail_legacy", args=[self.published.pk]),
        )

    def test_works_links_use_canonical_slug_urls(self):
        response = self.client.get(reverse("works"))
        self.assertContains(
            response,
            f'{reverse("project_detail", args=[self.published.slug])}?source=work',
        )
        self.assertNotContains(
            response,
            reverse("project_detail_legacy", args=[self.published.pk]),
        )


class LegacyProjectUrlTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.published = self.create_project(
            title="Published Project",
            status=Project.Status.PUBLISHED,
        )
        self.draft = self.create_project(
            title="Draft Project",
            status=Project.Status.DRAFT,
        )

    def test_published_legacy_url_redirects_permanently(self):
        response = self.client.get(
            reverse("project_detail_legacy", args=[self.published.pk])
        )
        self.assertRedirects(
            response,
            reverse("project_detail", args=[self.published.slug]),
            status_code=301,
            target_status_code=200,
        )

    def test_draft_legacy_url_returns_404(self):
        response = self.client.get(
            reverse("project_detail_legacy", args=[self.draft.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_nonexistent_legacy_url_returns_404(self):
        response = self.client.get(
            reverse("project_detail_legacy", args=[999999])
        )
        self.assertEqual(response.status_code, 404)


class ProjectDetailPresentationTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.tag = Tag.objects.create(name="Identity")
        self.technology = Technology.objects.create(name="Adobe Illustrator")
        self.project = self.create_project(
            title="Case Study Project",
            status=Project.Status.PUBLISHED,
            summary="A concise case study summary.",
            design_process="Research, design and delivery.",
            live_url="https://example.com/live",
            github_url="https://github.com/example/repo",
        )
        self.project.tags.add(self.tag)
        self.project.technologies.add(self.technology)

        ProjectImage.objects.create(
            project=self.project,
            image="projects/gallery/second.jpg",
            caption="Second caption",
            alt_text="Second alt text",
            display_order=2,
        )
        ProjectImage.objects.create(
            project=self.project,
            image="projects/gallery/first.jpg",
            caption="First caption",
            alt_text="First alt text",
            display_order=1,
        )
        ProjectImage.objects.create(
            project=self.project,
            image="projects/gallery/caption-fallback.jpg",
            caption="Caption fallback",
            alt_text="",
            display_order=3,
        )
        ProjectImage.objects.create(
            project=self.project,
            image="projects/gallery/title-fallback.jpg",
            caption="",
            alt_text="",
            display_order=4,
        )

    def test_detail_metadata_and_optional_sections(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        content = response.content.decode()
        self.assertContains(response, "A concise case study summary.")
        self.assertContains(response, self.branding.name)
        self.assertNotContains(response, f"{self.graphic.name} / {self.branding.name}")
        self.assertContains(response, self.tag.name)
        self.assertContains(response, self.technology.name)
        self.assertContains(response, "Research, design and delivery.")
        self.assertContains(response, "Design Concept")
        self.assertContains(response, "Design Process")
        self.assertContains(response, "Technologies Used")
        self.assertContains(response, "Live Website")
        self.assertContains(response, 'href="https://example.com/live"')
        self.assertContains(response, 'href="https://github.com/example/repo"')
        self.assertContains(response, 'target="_blank" rel="noopener noreferrer"')
        self.assertContains(response, 'aria-label="Visit the live website')
        self.assertLess(
            content.index('class="project-actions"'),
            content.index('id="project-gallery-heading"'),
        )
        self.assertLess(
            content.index('id="project-gallery-heading"'),
            content.index('class="project-accordion"'),
        )
        self.assertContains(response, 'rel="noopener noreferrer"')
        self.assertContains(response, 'alt="Case Study Project cover image"')

    def test_cover_image_is_an_accessible_lightbox_trigger(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(response, 'data-project-cover-trigger')
        self.assertContains(
            response,
            'aria-label="Open full-size cover image: Case Study Project"',
        )
        self.assertContains(response, 'aria-haspopup="dialog"')
        self.assertContains(response, 'aria-controls="lightbox"')

    def test_web_case_study_uses_independent_accordions_and_expected_defaults(self):
        self.project.category = self.web
        self.project.project_type = self.websites
        self.project.challenge = "The project challenge."
        self.project.role = "My contribution."
        self.project.solution = "The solution."
        self.project.features = "The key features."
        self.project.design_process = "Technical implementation."
        self.project.outcome = "The outcome."
        self.project.save()

        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        content = response.content.decode()

        for heading in (
            "Project Overview",
            "Key Features",
            "Technologies Used",
            "The Challenge",
            "My Role",
            "The Solution",
            "Technical Implementation",
            "Project Outcome",
        ):
            with self.subTest(heading=heading):
                self.assertContains(response, heading)

        self.assertEqual(
            content.count('<details class="project-accordion-item" open>'), 3
        )
        self.assertEqual(
            content.count('<details class="project-accordion-item">'), 5
        )
        self.assertNotIn('name="project-accordion"', content)

    def test_graphic_case_study_uses_design_focused_labels(self):
        self.project.challenge = "The design brief."
        self.project.solution = "The creative direction."
        self.project.features = "The final deliverables."
        self.project.save()

        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )

        for heading in ("Project Brief", "Creative Direction", "Deliverables"):
            with self.subTest(heading=heading):
                self.assertContains(response, heading)
        self.assertNotContains(response, "The Challenge")
        self.assertNotContains(response, "Technical Implementation")

    def test_gallery_ordering_captions_and_alt_text(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        content = response.content.decode()
        first_position = content.index("first.jpg")
        second_position = content.index("second.jpg")
        caption_fallback_position = content.index("caption-fallback.jpg")
        title_fallback_position = content.index("title-fallback.jpg")

        self.assertLess(first_position, second_position)
        self.assertLess(second_position, caption_fallback_position)
        self.assertLess(caption_fallback_position, title_fallback_position)
        self.assertContains(response, "First caption")
        self.assertContains(response, "Second caption")
        self.assertContains(response, 'alt="First alt text"')
        self.assertContains(response, 'alt="Second alt text"')
        self.assertContains(response, 'alt="Caption fallback"')
        self.assertContains(response, 'alt="Case Study Project"')
        self.assertContains(
            response, '<dialog id="lightbox" class="project-lightbox"'
        )
        self.assertContains(response, 'data-lightbox-previous')
        self.assertContains(response, 'data-lightbox-next')

    def test_optional_sections_are_hidden_when_empty(self):
        project = self.create_project(
            title="Minimal Project",
            status=Project.Status.PUBLISHED,
        )
        response = self.client.get(
            reverse("project_detail", args=[project.slug])
        )
        self.assertNotContains(response, "Summary")
        self.assertNotContains(response, "Design Process")
        self.assertNotContains(response, "Tags")
        self.assertNotContains(response, "Technologies Used")
        self.assertNotContains(response, "Links")
        self.assertNotContains(response, "Live Website")
        self.assertNotContains(response, "GitHub")
        self.assertNotContains(response, "Gallery")
        self.assertContains(response, 'id="lightbox"')
        self.assertNotContains(response, 'data-lightbox-next')

    def test_detail_prefetches_related_data(self):
        with self.assertNumQueries(5):
            response = self.client.get(
                reverse("project_detail", args=[self.project.slug])
            )
        self.assertEqual(response.status_code, 200)


class ProjectBrowsingTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.flyers = ProjectType.objects.get(
            category=self.graphic, slug="flyers"
        )
        self.tag = Tag.objects.create(name="tagtoken")
        self.second_tag = Tag.objects.create(name="tagtoken two")
        self.poster_tag = Tag.objects.create(name="poster")
        self.technology = Technology.objects.create(name="techtoken")

        self.alpha = self.create_project(
            title="Alpha Search Project",
            summary="Unique summarytoken",
            description="Unique descriptiontoken",
            design_process="Unique processtoken",
            status=Project.Status.PUBLISHED,
            project_type=self.branding,
        )
        self.alpha.tags.add(self.tag, self.second_tag)
        self.alpha.technologies.add(self.technology)

        self.beta = self.create_project(
            title="Beta Flyer Project",
            summary="Beta summary",
            status=Project.Status.PUBLISHED,
            project_type=self.flyers,
        )
        self.beta.tags.add(self.poster_tag)

        self.gamma = self.create_project(
            title="Gamma Website Project",
            status=Project.Status.PUBLISHED,
            category=self.web,
            project_type=self.websites,
        )

        self.draft = self.create_project(
            title="Draft Hidden Project",
            status=Project.Status.DRAFT,
            project_type=self.branding,
        )
        self.draft.tags.add(self.tag)
        self.draft.technologies.add(self.technology)

    def test_project_card_overlays_only_show_title_type_and_view_link(self):
        web_application = ProjectType.objects.get(
            category=self.web, slug="web-application"
        )
        application = self.create_project(
            title="Web Application Card",
            status=Project.Status.PUBLISHED,
            category=self.web,
            project_type=web_application,
        )
        application.tags.add(self.tag)
        application.technologies.add(self.technology)

        response = self.client.get(reverse("works"))
        content = response.content.decode()
        overlays = [
            fragment.partition("</div>")[0]
            for fragment in content.split('<div class="overlay">')[1:]
        ]
        graphic_overlay = next(
            overlay for overlay in overlays if self.alpha.title in overlay
        )
        web_overlay = next(
            overlay for overlay in overlays if application.title in overlay
        )

        self.assertIn("Branding", graphic_overlay)
        self.assertNotIn("Graphic Design", graphic_overlay)
        self.assertNotIn(self.tag.name, graphic_overlay)
        self.assertNotIn(self.second_tag.name, graphic_overlay)
        self.assertNotIn(self.technology.name, graphic_overlay)

        graphic_classification = graphic_overlay.split(
            '<p class="project-card-classification">', 1
        )[1].split("</p>", 1)[0]
        self.assertEqual(graphic_classification.count("<a "), 0)

        self.assertIn("Web Application", web_overlay)
        self.assertNotIn("Web Development", web_overlay)
        self.assertNotIn(self.tag.name, web_overlay)
        self.assertNotIn(self.technology.name, web_overlay)
        web_classification = web_overlay.split(
            '<p class="project-card-classification">', 1
        )[1].split("</p>", 1)[0]
        self.assertEqual(web_classification.count("<a "), 0)
        self.assertIn(
            '<span class="project-card-type">Web Application</span>',
            web_classification,
        )
        self.assertNotContains(response, 'class="project-tags"')
        self.assertNotContains(
            response,
            f'href="{reverse("tag_detail", args=[self.tag.slug])}"',
        )
        self.assertIn(
            f'href="{reverse("project_detail", args=[application.slug])}?source=work"',
            web_overlay,
        )
        self.assertIn("View Project", web_overlay)

    def test_work_project_card_navigation_and_plain_type_label(self):
        response = self.client.get(reverse("works"))
        detail_url = (
            f'{reverse("project_detail", args=[self.alpha.slug])}?source=work'
        )

        self.assertContains(
            response,
            f'<a class="project-item-media" href="{detail_url}"',
        )
        self.assertContains(
            response,
            f'<h3><a href="{detail_url}">{self.alpha.title}</a></h3>',
        )
        self.assertContains(
            response,
            f'href="{detail_url}" class="view-btn"',
        )
        self.assertContains(
            response,
            f'<span class="project-card-type">{self.branding.name}</span>',
        )

    def test_works_excludes_drafts(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.draft.title)

    def test_category_page_lists_only_published_projects(self):
        response = self.client.get(
            reverse("category_detail", args=[self.graphic.slug])
        )
        self.assertContains(response, self.alpha.title)
        self.assertContains(response, self.beta.title)
        self.assertNotContains(response, self.gamma.title)
        self.assertNotContains(response, self.draft.title)

    def test_project_type_page_lists_only_matching_published_projects(self):
        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            )
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)
        self.assertNotContains(response, self.draft.title)

    def test_project_type_outside_category_returns_404(self):
        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.web.slug, self.branding.slug],
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_tag_page_lists_only_tagged_published_projects(self):
        response = self.client.get(
            reverse("tag_detail", args=[self.tag.slug])
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)
        self.assertNotContains(response, self.draft.title)

    def test_unknown_taxonomy_paths_return_404(self):
        for url in (
            reverse("category_detail", args=["missing"]),
            reverse(
                "project_type_detail", args=[self.graphic.slug, "missing"]
            ),
            reverse("tag_detail", args=["missing"]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_search_matches_supported_fields(self):
        for term in (
            "Alpha Search",
            "summarytoken",
            "descriptiontoken",
            "processtoken",
            "tagtoken",
            "techtoken",
        ):
            with self.subTest(term=term):
                response = self.client.get(reverse("works"), {"q": term})
                self.assertContains(response, self.alpha.title)
                self.assertNotContains(response, self.draft.title)

    def test_search_is_case_insensitive_and_ignores_blank_values(self):
        response = self.client.get(reverse("works"), {"q": "ALPHA SEARCH"})
        self.assertContains(response, self.alpha.title)

        response = self.client.get(reverse("works"), {"q": "   "})
        self.assertContains(response, self.alpha.title)
        self.assertContains(response, self.beta.title)
        self.assertContains(response, self.gamma.title)
        self.assertNotContains(response, self.draft.title)

    def test_search_returns_each_project_once(self):
        response = self.client.get(reverse("works"), {"q": "tagtoken"})
        self.assertEqual(response.context["result_count"], 1)
        self.assertEqual(
            response.content.decode().count('class="project-item"'), 1
        )

    def test_search_without_matches_shows_empty_state(self):
        response = self.client.get(
            reverse("works"), {"q": "no-project-matches-this"}
        )
        self.assertEqual(response.context["result_count"], 0)
        self.assertContains(response, "No projects match your search.")

    def test_invalid_taxonomy_query_values_show_empty_state(self):
        expected_labels = {
            "category": "category",
            "project_type": "project type",
            "tag": "tag",
        }
        for key, label in expected_labels.items():
            with self.subTest(key=key):
                response = self.client.get(
                    reverse("works"), {key: "missing"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["result_count"], 0)
                self.assertContains(
                    response, "No projects match the selected filters."
                )
                self.assertContains(response, f"Unknown {label}: missing")

    def test_search_combines_with_category(self):
        response = self.client.get(
            reverse("category_detail", args=[self.graphic.slug]),
            {"q": "summarytoken"},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse("category_detail", args=[self.graphic.slug]),
            {"q": "Gamma"},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_search_combines_with_project_type(self):
        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"q": "processtoken"},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"q": "Beta"},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_search_combines_with_tag(self):
        response = self.client.get(
            reverse("tag_detail", args=[self.tag.slug]),
            {"q": "techtoken"},
        )
        self.assertContains(response, self.alpha.title)

        response = self.client.get(
            reverse("tag_detail", args=[self.tag.slug]), {"q": "Beta"}
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_project_type_and_tag_query_filters_combine(self):
        response = self.client.get(
            reverse("works"),
            {"category": self.graphic.slug, "tag": self.tag.slug},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse("works"),
            {"category": self.web.slug, "tag": self.tag.slug},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_legacy_filter_parameters_still_resolve_to_new_taxonomy(self):
        response = self.client.get(
            reverse("works"),
            {"discipline": self.graphic.slug, "category": self.branding.slug},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

    def test_category_and_tag_query_filters_combine(self):
        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"tag": self.tag.slug},
        )
        self.assertContains(response, self.alpha.title)

        response = self.client.get(
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"tag": self.poster_tag.slug},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_works_renders_data_driven_filter_controls(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, 'name="q"')
        self.assertContains(response, 'name="category"')
        self.assertContains(response, 'name="project_type"')
        self.assertContains(response, 'name="tag"')
        self.assertContains(response, self.graphic.slug)
        self.assertContains(response, self.branding.slug)
        self.assertContains(response, self.tag.slug)
        self.assertNotContains(response, "Discipline")
        self.assertNotContains(response, "data-filter=")

    def test_result_count_and_clear_filters_are_rendered(self):
        response = self.client.get(reverse("works"), {"q": "Alpha"})
        self.assertEqual(response.context["result_count"], 1)
        self.assertContains(response, "1 project")
        self.assertContains(response, "Clear filters")

    def test_clear_filters_link_resets_to_all_works(self):
        response = self.client.get(
            reverse("category_detail", args=[self.graphic.slug]),
            {"q": "Alpha"},
        )
        self.assertContains(response, f'href="{reverse("works")}"')

    def test_detail_shows_project_type_but_not_taxonomy_links(self):
        response = self.client.get(
            reverse("project_detail", args=[self.alpha.slug])
        )
        self.assertContains(response, 'class="project-type-label"')
        self.assertContains(response, self.branding.name)
        self.assertNotContains(
            response,
            reverse("category_detail", args=[self.graphic.slug]),
        )
        self.assertNotContains(
            response,
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertNotContains(
            response, reverse("tag_detail", args=[self.tag.slug])
        )


class EmptyProjectListTests(BaseDataTestCase):
    def test_works_shows_empty_state_without_published_projects(self):
        self.create_project(
            title="Draft Only Project", status=Project.Status.DRAFT
        )
        response = self.client.get(reverse("works"))
        self.assertEqual(response.context["result_count"], 0)
        self.assertContains(response, "No published projects yet.")


class AdminConfigurationTests(BaseDataTestCase):
    def test_all_models_are_registered(self):
        for model in (
            Category,
            ProjectType,
            PortfolioProfile,
            Tag,
            Technology,
            Project,
            ProjectImage,
        ):
            self.assertIn(model, admin.site._registry)

    def test_classification_admin_supports_search_and_ordering(self):
        category_admin = admin.site._registry[Category]
        project_type_admin = admin.site._registry[ProjectType]
        self.assertIn("name", category_admin.search_fields)
        self.assertIn("category", project_type_admin.list_filter)
        self.assertIn("name", project_type_admin.search_fields)
        self.assertIn("category__name", project_type_admin.search_fields)
        self.assertIn("slug", project_type_admin.list_display)

    def test_project_admin_includes_gallery_inline(self):
        project_admin = admin.site._registry[Project]
        self.assertTrue(
            any(inline.model is ProjectImage for inline in project_admin.inlines)
        )

    def test_project_classification_selects_render_all_options(self):
        request = RequestFactory().get("/admin/")
        request.user = get_user_model().objects.create_superuser(
            username="classification-admin",
            email="admin@example.com",
            password="password",
        )
        form_class = admin.site._registry[Project].get_form(request)
        form = form_class()

        for field_name, model in (
            ("category", Category),
            ("project_type", ProjectType),
        ):
            html = str(form[field_name])
            self.assertNotIn("admin-autocomplete", html)
            for record in model.objects.all():
                self.assertIn(f'value="{record.pk}"', html)
                self.assertIn(str(record), html)

    def test_admin_form_rejects_project_type_category_mismatch(self):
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
                "category": self.graphic.pk,
                "project_type": self.websites.pk,
                "status": Project.Status.DRAFT,
            },
            files={"cover_image": make_image_file()},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("project_type", form.errors)


class PaginationTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.tag = Tag.objects.create(name="pagination-tag")
        self.technology = Technology.objects.create(name="Pagination Tech")
        for index in range(1, 13):
            project = self.create_project(
                title=f"Paginated Project {index:02d}",
                status=Project.Status.PUBLISHED,
            )
            project.tags.add(self.tag)
            project.technologies.add(self.technology)

    def ordered_pks(self):
        return list(
            Project.objects.filter(status=Project.Status.PUBLISHED)
            .order_by("-created_at", "-id")
            .values_list("pk", flat=True)
        )

    def test_nine_projects_per_page(self):
        response = self.client.get(reverse("works"))
        self.assertEqual(response.context["page_obj"].number, 1)
        self.assertEqual(response.context["paginator"].num_pages, 2)
        self.assertEqual(len(response.context["projects"]), 9)
        self.assertEqual(response.context["result_count"], 12)

    def test_page_subsets_are_deterministic(self):
        ordered = self.ordered_pks()
        first = self.client.get(reverse("works"))
        second = self.client.get(reverse("works"), {"page": 2})
        self.assertEqual(
            [project.pk for project in first.context["projects"]],
            ordered[:9],
        )
        self.assertEqual(
            [project.pk for project in second.context["projects"]],
            ordered[9:],
        )

    def test_pagination_works_on_all_listing_routes(self):
        routes = [
            (reverse("works"), {}),
            (reverse("category_detail", args=[self.graphic.slug]), {}),
            (
                reverse(
                    "project_type_detail",
                    args=[self.graphic.slug, self.branding.slug],
                ),
                {},
            ),
            (reverse("tag_detail", args=[self.tag.slug]), {}),
        ]
        for url, params in routes:
            with self.subTest(url=url):
                first = self.client.get(url, params)
                second = self.client.get(url, {**params, "page": 2})
                self.assertEqual(first.context["paginator"].num_pages, 2)
                self.assertEqual(len(first.context["projects"]), 9)
                self.assertEqual(len(second.context["projects"]), 3)

    def test_search_parameter_is_preserved_in_pagination_links(self):
        response = self.client.get(reverse("works"), {"q": "Paginated"})
        content = response.content.decode()
        self.assertIn("q=Paginated", content)
        self.assertIn("page=2", content)
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_filter_parameters_are_preserved_in_pagination_links(self):
        for params in (
            {"category": self.graphic.slug},
            {"category": self.graphic.slug, "project_type": self.branding.slug},
            {"tag": self.tag.slug},
        ):
            with self.subTest(params=params):
                response = self.client.get(reverse("works"), params)
                content = response.content.decode()
                for key, value in params.items():
                    self.assertIn(f"{key}={value}", content)
                self.assertIn("page=2", content)

    def test_combined_filter_parameters_are_preserved(self):
        params = {
            "q": "Paginated",
            "category": self.graphic.slug,
            "project_type": self.branding.slug,
            "tag": self.tag.slug,
        }
        response = self.client.get(reverse("works"), params)
        content = response.content.decode()
        for key, value in params.items():
            self.assertIn(f"{key}={value}", content)
        self.assertIn("page=2", content)

    def test_new_search_submission_resets_to_first_page(self):
        paged = self.client.get(reverse("works"), {"page": 2})
        self.assertEqual(paged.context["page_obj"].number, 2)
        self.assertNotContains(paged, 'name="page"')
        self.assertContains(paged, 'action="/works/"')

        fresh = self.client.get(reverse("works"), {"q": "Paginated"})
        self.assertEqual(fresh.context["page_obj"].number, 1)

    def test_non_numeric_page_falls_back_to_first_page(self):
        response = self.client.get(reverse("works"), {"page": "not-a-number"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].number, 1)
        self.assertEqual(len(response.context["projects"]), 9)

    def test_out_of_range_page_falls_back_to_last_page(self):
        response = self.client.get(reverse("works"), {"page": 999})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["page_obj"].number,
            response.context["paginator"].num_pages,
        )
        self.assertEqual(len(response.context["projects"]), 3)

    def test_empty_result_set_has_no_pagination(self):
        response = self.client.get(
            reverse("works"), {"q": "definitely-no-match-xyz"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result_count"], 0)
        self.assertEqual(response.context["page_obj"].number, 1)
        self.assertNotContains(response, 'class="pagination"')
        self.assertContains(response, "No projects match your search.")


class SinglePagePaginationTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        for index in range(9):
            self.create_project(
                title=f"Single Page Project {index}",
                status=Project.Status.PUBLISHED,
            )

    def test_no_pagination_controls_for_single_page(self):
        response = self.client.get(reverse("works"))
        self.assertEqual(response.context["paginator"].num_pages, 1)
        self.assertEqual(len(response.context["projects"]), 9)
        self.assertNotContains(response, 'class="pagination"')
        self.assertNotContains(response, "pagination-link")


class ListingQueryEfficiencyTests(BaseDataTestCase):
    def make_related_project(self, index, tag_count, technology_count):
        project = self.create_project(
            title=f"Efficiency Project {index:02d}",
            status=Project.Status.PUBLISHED,
        )
        tags = [
            Tag.objects.create(name=f"efficiency-tag-{index}-{n}")
            for n in range(tag_count)
        ]
        technologies = [
            Technology.objects.create(name=f"efficiency-tech-{index}-{n}")
            for n in range(technology_count)
        ]
        if tags:
            project.tags.add(*tags)
        if technologies:
            project.technologies.add(*technologies)
        return project

    def measure_works_queries(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse("works"))
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_query_count_is_stable_as_related_records_increase(self):
        self.make_related_project(1, tag_count=1, technology_count=1)
        baseline = self.measure_works_queries()
        self.assertEqual(baseline, 6)

        for index in range(2, 10):
            self.make_related_project(
                index, tag_count=4, technology_count=5
            )

        self.assertEqual(self.measure_works_queries(), baseline)


class NavigationAndCanonicalUrlTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.tag = Tag.objects.create(name="navtag")
        self.project = self.create_project(
            title="Navigation Project",
            status=Project.Status.PUBLISHED,
        )
        self.project.tags.add(self.tag)

    def assert_canonical_navigation(self, response):
        self.assertContains(response, 'href="/"')
        self.assertContains(response, 'href="/works/"')
        self.assertContains(response, 'href="/about/"')
        self.assertContains(response, 'href="/about/#contact"')
        self.assertNotContains(response, 'href="/works">')
        self.assertNotContains(response, 'href="/about">')

    def test_navigation_and_footer_use_canonical_urls_on_public_pages(self):
        for url in (
            reverse("home"),
            reverse("works"),
            reverse("about"),
            reverse("project_detail", args=[self.project.slug]),
            reverse("category_detail", args=[self.graphic.slug]),
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            reverse("tag_detail", args=[self.tag.slug]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assert_canonical_navigation(response)

    def test_about_page_exposes_contact_anchor(self):
        response = self.client.get(reverse("about"))
        self.assertContains(response, 'id="contact"')
        self.assertContains(response, 'href="/about/#contact"')
        self.assertNotContains(response, "Experience &amp; Selected Projects")
        self.assertNotContains(response, "Resume Screening System")
        self.assertNotContains(response, "Authentication Hub")
        self.assertNotContains(response, "Outpatient Management System")
        self.assertNotContains(response, "Case study in preparation")

    def test_about_page_uses_creator_portrait_only(self):
        response = self.client.get(reverse("about"))
        self.assertContains(response, "/static/images/mee.png")
        self.assertContains(response, 'class="about-image float-soft fade-right"')
        self.assertNotContains(response, "/static/images/me2.png")
        self.assertContains(response, "Meet the creator")
        self.assertContains(response, "Creative journey")
        self.assertContains(response, "Skills and tools")
        self.assertContains(response, "My approach")
        self.assertContains(response, "Services")
        self.assertContains(response, "Adobe Photoshop")
        self.assertContains(response, "Adobe Illustrator")
        self.assertContains(response, "Python")
        self.assertContains(response, "Django")
        self.assertContains(response, "Send an Email")
        self.assertContains(
            response,
            'href="mailto:joshuaaondona3@gmail.com"',
        )
        self.assertNotContains(
            response,
            '>joshuaaondona3@gmail.com</a>',
        )
        self.assertContains(response, "https://wa.me/2349029668725")
        self.assertContains(response, "Chat on WhatsApp")

    def test_about_page_has_no_contact_form_or_unverified_statistics(self):
        response = self.client.get(reverse("about"))
        self.assertNotContains(response, 'class="contact-form"')
        self.assertNotContains(response, "20+</h3>")
        self.assertNotContains(response, "10+</h3>")
        self.assertNotContains(response, "30+</h3>")

    def test_homepage_has_no_personal_portrait(self):
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "/static/images/mee.png")
        self.assertContains(response, "Distinctive identities.")
        self.assertContains(response, "Thoughtful digital experiences.")
        self.assertContains(response, 'id="changing-text"')

    def test_listing_uses_canonical_project_links_without_type_label_links(self):
        response = self.client.get(reverse("works"))
        self.assertContains(
            response, reverse("project_detail", args=[self.project.slug])
        )
        self.assertNotContains(
            response,
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertNotContains(
            response,
            reverse("project_detail_legacy", args=[self.project.pk]),
        )

    def test_detail_uses_plain_project_type_without_taxonomy_hierarchy_links(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(response, 'class="project-type-label"')
        self.assertContains(response, self.branding.name)
        self.assertNotContains(
            response,
            reverse("category_detail", args=[self.graphic.slug]),
        )
        self.assertNotContains(
            response,
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertNotContains(
            response, reverse("tag_detail", args=[self.tag.slug])
        )

    def test_project_detail_has_back_to_work_link_by_default(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(response, "Back to Work")
        self.assertContains(response, f'href="{reverse("works")}"')
        self.assertContains(response, 'class="project-back-link"')

    def test_project_detail_back_link_uses_home_source(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug]) + "?source=home"
        )
        self.assertContains(response, "Back to Home")
        self.assertContains(response, f'href="{reverse("home")}"')
        self.assertNotContains(response, "Back to Work")

    def test_project_detail_back_link_defaults_for_invalid_source(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug]) + "?source=evil"
        )
        self.assertContains(response, "Back to Work")
        self.assertContains(response, f'href="{reverse("works")}"')
        self.assertNotContains(response, "Back to Home")

    def test_related_project_links_preserve_valid_source(self):
        related = self.create_project(
            title="Related Case Study",
            status=Project.Status.PUBLISHED,
            category=self.graphic,
            project_type=self.branding,
        )
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug]) + "?source=home"
        )
        self.assertContains(response, "Related Work")
        self.assertContains(
            response,
            f'{reverse("project_detail", args=[related.slug])}?source=home',
        )

    def test_detail_tags_are_plain_labels_not_links(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(response, 'class="project-tag-label"')
        self.assertContains(response, self.tag.name)
        self.assertNotContains(
            response,
            f'href="{reverse("tag_detail", args=[self.tag.slug])}"',
        )

    def test_detail_shows_title_type_description_order_without_category_hierarchy(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        content = response.content.decode()
        self.assertContains(response, 'class="project-type-label"')
        self.assertContains(response, self.project.project_type.name)
        self.assertNotContains(response, f"{self.project.category.name} / {self.project.project_type.name}")
        self.assertNotContains(response, f"{self.project.category.name} <span")
        title_pos = content.index(f'id="project-title"')
        type_pos = content.index('class="project-type-label"')
        summary_pos = content.index('class="project-summary"')
        self.assertLess(title_pos, type_pos)
        self.assertLess(type_pos, summary_pos)

    def test_project_detail_visuals_use_shared_float_class(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(response, 'class="project-hero-frame float-soft"')

    def test_legacy_numeric_route_redirects_to_canonical_slug(self):
        response = self.client.get(
            reverse("project_detail_legacy", args=[self.project.pk])
        )
        self.assertRedirects(
            response,
            reverse("project_detail", args=[self.project.slug]),
            status_code=301,
            target_status_code=200,
        )

    def test_legacy_taxonomy_routes_redirect_to_canonical_urls(self):
        legacy_category = reverse(
            "legacy_category_path", args=[self.graphic.slug]
        )
        response = self.client.get(legacy_category)
        self.assertRedirects(
            response,
            reverse("category_detail", args=[self.graphic.slug]),
            status_code=301,
            target_status_code=200,
        )

        legacy_project_type = reverse(
            "legacy_project_type_path",
            args=[self.graphic.slug, self.branding.slug],
        )
        response = self.client.get(legacy_project_type)
        self.assertRedirects(
            response,
            reverse(
                "project_type_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            status_code=301,
            target_status_code=200,
        )

    def test_homepage_only_script_is_guarded_on_other_pages(self):
        home = self.client.get(reverse("home"))
        works = self.client.get(reverse("works"))
        self.assertContains(home, 'class="home-hero"')
        self.assertNotContains(works, 'id="changing-text"')
        self.assertContains(home, "js/main.js")
        self.assertContains(works, "js/main.js")

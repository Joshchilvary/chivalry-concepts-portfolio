from io import BytesIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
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

    def test_works_excludes_drafts(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")

    def test_home_excludes_drafts(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Published Project")
        self.assertNotContains(response, "Draft Project")

    def test_home_links_use_canonical_slug_urls(self):
        response = self.client.get(reverse("home"))
        self.assertContains(
            response,
            reverse("project_detail", args=[self.published.slug]),
        )
        self.assertNotContains(
            response,
            reverse("project_detail_legacy", args=[self.published.pk]),
        )

    def test_works_links_use_canonical_slug_urls(self):
        response = self.client.get(reverse("works"))
        self.assertContains(
            response,
            reverse("project_detail", args=[self.published.slug]),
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
        self.assertContains(response, "A concise case study summary.")
        self.assertContains(response, self.graphic.name)
        self.assertContains(response, self.branding.name)
        self.assertContains(response, self.tag.name)
        self.assertContains(response, self.technology.name)
        self.assertContains(response, "Research, design and delivery.")
        self.assertContains(response, 'href="https://example.com/live"')
        self.assertContains(response, 'href="https://github.com/example/repo"')
        self.assertContains(response, 'rel="noopener noreferrer"')
        self.assertContains(response, 'alt="Case Study Project cover image"')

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
        self.assertNotContains(response, "Tools &amp; Technologies")
        self.assertNotContains(response, "Links")
        self.assertNotContains(response, "Gallery")
        self.assertNotContains(response, 'id="lightbox"')

    def test_detail_prefetches_related_data(self):
        with self.assertNumQueries(4):
            response = self.client.get(
                reverse("project_detail", args=[self.project.slug])
            )
        self.assertEqual(response.status_code, 200)


class ProjectBrowsingTests(BaseDataTestCase):
    def setUp(self):
        super().setUp()
        self.flyers = Category.objects.create(
            discipline=self.graphic, name="Flyers"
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
            category=self.branding,
        )
        self.alpha.tags.add(self.tag, self.second_tag)
        self.alpha.technologies.add(self.technology)

        self.beta = self.create_project(
            title="Beta Flyer Project",
            summary="Beta summary",
            status=Project.Status.PUBLISHED,
            category=self.flyers,
        )
        self.beta.tags.add(self.poster_tag)

        self.gamma = self.create_project(
            title="Gamma Website Project",
            status=Project.Status.PUBLISHED,
            discipline=self.web,
            category=self.websites,
        )

        self.draft = self.create_project(
            title="Draft Hidden Project",
            status=Project.Status.DRAFT,
            category=self.branding,
        )
        self.draft.tags.add(self.tag)
        self.draft.technologies.add(self.technology)

    def test_works_excludes_drafts(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.draft.title)

    def test_discipline_page_lists_only_published_projects(self):
        response = self.client.get(
            reverse("discipline_detail", args=[self.graphic.slug])
        )
        self.assertContains(response, self.alpha.title)
        self.assertContains(response, self.beta.title)
        self.assertNotContains(response, self.gamma.title)
        self.assertNotContains(response, self.draft.title)

    def test_category_page_lists_only_matching_published_projects(self):
        response = self.client.get(
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            )
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)
        self.assertNotContains(response, self.draft.title)

    def test_category_outside_discipline_returns_404(self):
        response = self.client.get(
            reverse(
                "category_detail",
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
            reverse("discipline_detail", args=["missing"]),
            reverse("category_detail", args=[self.graphic.slug, "missing"]),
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
        for key in ("discipline", "category", "tag"):
            with self.subTest(key=key):
                response = self.client.get(
                    reverse("works"), {key: "missing"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["result_count"], 0)
                self.assertContains(
                    response, "No projects match the selected filters."
                )
                self.assertContains(response, f"Unknown {key}: missing")

    def test_search_combines_with_discipline(self):
        response = self.client.get(
            reverse("discipline_detail", args=[self.graphic.slug]),
            {"q": "summarytoken"},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse("discipline_detail", args=[self.graphic.slug]),
            {"q": "Gamma"},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_search_combines_with_category(self):
        response = self.client.get(
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"q": "processtoken"},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse(
                "category_detail",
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

    def test_discipline_and_tag_query_filters_combine(self):
        response = self.client.get(
            reverse("works"),
            {"discipline": self.graphic.slug, "tag": self.tag.slug},
        )
        self.assertContains(response, self.alpha.title)
        self.assertNotContains(response, self.beta.title)

        response = self.client.get(
            reverse("works"),
            {"discipline": self.web.slug, "tag": self.tag.slug},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_category_and_tag_query_filters_combine(self):
        response = self.client.get(
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"tag": self.tag.slug},
        )
        self.assertContains(response, self.alpha.title)

        response = self.client.get(
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
            {"tag": self.poster_tag.slug},
        )
        self.assertEqual(response.context["result_count"], 0)

    def test_works_renders_data_driven_filter_controls(self):
        response = self.client.get(reverse("works"))
        self.assertContains(response, 'name="q"')
        self.assertContains(response, 'name="discipline"')
        self.assertContains(response, 'name="category"')
        self.assertContains(response, 'name="tag"')
        self.assertContains(response, self.graphic.slug)
        self.assertContains(response, self.branding.slug)
        self.assertContains(response, self.tag.slug)
        self.assertNotContains(response, "data-filter=")

    def test_result_count_and_clear_filters_are_rendered(self):
        response = self.client.get(reverse("works"), {"q": "Alpha"})
        self.assertEqual(response.context["result_count"], 1)
        self.assertContains(response, "1 project")
        self.assertContains(response, "Clear filters")

    def test_clear_filters_link_resets_to_all_works(self):
        response = self.client.get(
            reverse("discipline_detail", args=[self.graphic.slug]),
            {"q": "Alpha"},
        )
        self.assertContains(response, f'href="{reverse("works")}"')

    def test_detail_links_to_taxonomy_pages(self):
        response = self.client.get(
            reverse("project_detail", args=[self.alpha.slug])
        )
        self.assertContains(
            response,
            reverse("discipline_detail", args=[self.graphic.slug]),
        )
        self.assertContains(
            response,
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertContains(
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
            (reverse("discipline_detail", args=[self.graphic.slug]), {}),
            (
                reverse(
                    "category_detail",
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
            {"discipline": self.graphic.slug},
            {"category": self.branding.slug},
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
            "discipline": self.graphic.slug,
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
            reverse("discipline_detail", args=[self.graphic.slug]),
            reverse(
                "category_detail",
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
        self.assertContains(response, 'href="#contact"')

    def test_about_page_uses_static_image_urls(self):
        response = self.client.get(reverse("about"))
        self.assertContains(response, "/static/images/mee.png")
        self.assertContains(response, "/static/images/me2.png")

    def test_listing_uses_canonical_project_and_taxonomy_links(self):
        response = self.client.get(reverse("works"))
        self.assertContains(
            response, reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(
            response, reverse("tag_detail", args=[self.tag.slug])
        )
        self.assertContains(
            response,
            reverse("discipline_detail", args=[self.graphic.slug]),
        )
        self.assertContains(
            response,
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertNotContains(
            response,
            reverse("project_detail_legacy", args=[self.project.pk]),
        )

    def test_detail_uses_canonical_taxonomy_links(self):
        response = self.client.get(
            reverse("project_detail", args=[self.project.slug])
        )
        self.assertContains(
            response,
            reverse("discipline_detail", args=[self.graphic.slug]),
        )
        self.assertContains(
            response,
            reverse(
                "category_detail",
                args=[self.graphic.slug, self.branding.slug],
            ),
        )
        self.assertContains(
            response, reverse("tag_detail", args=[self.tag.slug])
        )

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

    def test_homepage_only_script_is_guarded_on_other_pages(self):
        home = self.client.get(reverse("home"))
        works = self.client.get(reverse("works"))
        self.assertContains(home, 'id="changing-text"')
        self.assertNotContains(works, 'id="changing-text"')
        self.assertContains(
            works, 'document.getElementById("changing-text")'
        )
        self.assertContains(works, "if (changingText)")

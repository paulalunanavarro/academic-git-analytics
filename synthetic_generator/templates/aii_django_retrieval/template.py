from ..base import ProjectTemplate, TemplateMetadata


class AiiDjangoRetrievalTemplate(ProjectTemplate):
    name = "aii_django_retrieval"
    metadata = TemplateMetadata(
        project_type="django_web_application",
        domain="cultural_events",
        features=(
            "scraping",
            "persistence",
            "search",
            "filtering",
            "recommendations",
        ),
    )

    steps = (
        ("Initial Django project structure", "_initial_project"),
        ("Create catalog application", "_create_catalog"),
        ("Add cultural event model", "_add_event_model"),
        ("Register events in admin", "_register_admin"),
        ("Add configurable record source", "_add_record_source"),
        ("Parse external event records", "_parse_records"),
        ("Persist imported events", "_persist_records"),
        ("Add catalog list view", "_add_list_view"),
        ("Create catalog templates", "_create_templates"),
        ("Add event detail view", "_add_detail_view"),
        ("Implement search helpers", "_implement_search"),
        ("Add title and venue search", "_add_search_to_view"),
        ("Add category filtering", "_add_category_filter"),
        ("Improve search result ordering", "_improve_search"),
        ("Add recommendation service", "_add_recommendations"),
        ("Display related event recommendations", "_display_recommendations"),
        ("Validate scraped records", "_validate_records"),
        ("Handle malformed source records", "_handle_malformed_records"),
        ("Add event model tests", "_add_model_tests"),
        ("Add catalog search tests", "_add_search_tests"),
        ("Improve template navigation", "_improve_navigation"),
        ("Validate catalog search input", "_add_search_form"),
        ("Refactor record normalization", "_refactor_normalization"),
        ("Document setup and import workflow", "_document_workflow"),
        ("Add upcoming event helper", "_add_upcoming_helper"),
        ("Test upcoming event behavior", "_test_upcoming_helper"),
        ("Rank recommendations by relevance", "_rank_recommendations"),
        ("Test recommendation ranking", "_test_recommendations"),
        ("Extract catalog query selectors", "_extract_selectors"),
        ("Show category summaries", "_show_category_summaries"),
        ("Populate category filter choices", "_populate_filter_choices"),
        ("Add search form tests", "_test_search_form"),
        ("Report import results", "_report_import_results"),
        ("Test event import persistence", "_test_import_persistence"),
        ("Add deterministic sample records", "_add_sample_records"),
        ("Test static record source", "_test_static_source"),
        ("Record malformed import issues", "_record_import_issues"),
        ("Test malformed record reporting", "_test_malformed_reporting"),
        ("Improve empty catalog states", "_improve_empty_states"),
        ("Add architecture documentation", "_document_architecture"),
    )

    regression_cases = (
        ("Normalize repeated search whitespace", "query_spaces"),
        ("Keep accented search terms", "query_accents"),
        ("Limit oversized search queries", "query_length"),
        ("Accept mixed case categories", "category_case"),
        ("Ignore empty category filters", "category_empty"),
        ("Validate missing external identifiers", "missing_identifier"),
        ("Validate missing event titles", "missing_title"),
        ("Default missing event categories", "default_category"),
        ("Normalize padded event values", "padded_values"),
        ("Reject invalid start dates", "invalid_date"),
        ("Rank same-category events first", "recommend_category"),
        ("Use venue as a ranking signal", "recommend_venue"),
        ("Exclude the selected event", "recommend_exclusion"),
        ("Respect recommendation limits", "recommend_limit"),
        ("Render an empty search result", "empty_results"),
        ("Preserve query text in forms", "form_query"),
        ("Reject excessively long form queries", "form_length"),
        ("Count imported records accurately", "import_counts"),
        ("Keep source records immutable", "source_immutable"),
        ("Document deterministic development data", "sample_documentation"),
    )

    def apply_step(self, repository_path, step_number):
        if step_number <= len(self.steps):
            message, method_name = self.steps[step_number - 1]
            getattr(self, method_name)(repository_path)
            return message

        regression_number = step_number - len(self.steps)
        if regression_number <= len(self.regression_cases):
            message, case_name = self.regression_cases[regression_number - 1]
            self._add_regression_case(repository_path, case_name)
            return message

        self._append(
            repository_path,
            "docs/maintenance.md",
            f"""
            ## Iteration {regression_number}

            Rechecked catalog ingestion, search, and recommendation behavior after
            the latest maintenance pass.
            """,
        )
        self._append(
            repository_path,
            "catalog/test_regressions.py",
            f"""
            class MaintenanceIteration{regression_number}Tests(TestCase):
                def test_query_normalization(self):
                    self.assertEqual(
                        normalize_query("  city   walk  "),
                        "city walk",
                    )
            """,
        )
        return f"Add maintenance regression coverage {regression_number}"

    def _initial_project(self, root):
        self._write(
            root,
            ".gitignore",
            """
            __pycache__/
            *.py[cod]
            db.sqlite3
            .venv/
            .env
            """,
        )
        self._write(
            root,
            "requirements.txt",
            """
            Django>=5.2,<5.3
            """,
        )
        self._write(
            root,
            "README.md",
            """
            # Cultural Events Explorer

            Synthetic academic Django project for collecting and exploring
            cultural event records.
            """,
        )
        self._write(
            root,
            "manage.py",
            """
            import os
            import sys


            if __name__ == "__main__":
                os.environ.setdefault(
                    "DJANGO_SETTINGS_MODULE", "synthetic_project.settings"
                )
                from django.core.management import execute_from_command_line

                execute_from_command_line(sys.argv)
            """,
        )
        self._write(root, "synthetic_project/__init__.py", "")
        self._write(
            root,
            "synthetic_project/settings.py",
            """
            from pathlib import Path


            BASE_DIR = Path(__file__).resolve().parent.parent
            SECRET_KEY = "synthetic-development-key"
            DEBUG = True
            ALLOWED_HOSTS = []

            INSTALLED_APPS = [
                "django.contrib.admin",
                "django.contrib.auth",
                "django.contrib.contenttypes",
                "django.contrib.sessions",
                "django.contrib.messages",
                "django.contrib.staticfiles",
            ]

            MIDDLEWARE = [
                "django.middleware.security.SecurityMiddleware",
                "django.contrib.sessions.middleware.SessionMiddleware",
                "django.middleware.common.CommonMiddleware",
                "django.middleware.csrf.CsrfViewMiddleware",
                "django.contrib.auth.middleware.AuthenticationMiddleware",
                "django.contrib.messages.middleware.MessageMiddleware",
            ]

            ROOT_URLCONF = "synthetic_project.urls"
            TEMPLATES = [
                {
                    "BACKEND": "django.template.backends.django.DjangoTemplates",
                    "DIRS": [],
                    "APP_DIRS": True,
                    "OPTIONS": {
                        "context_processors": [
                            "django.template.context_processors.request",
                            "django.contrib.auth.context_processors.auth",
                            "django.contrib.messages.context_processors.messages",
                        ],
                    },
                }
            ]
            WSGI_APPLICATION = "synthetic_project.wsgi.application"
            DATABASES = {
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": BASE_DIR / "db.sqlite3",
                }
            }
            LANGUAGE_CODE = "en-us"
            TIME_ZONE = "UTC"
            USE_I18N = True
            USE_TZ = True
            STATIC_URL = "static/"
            DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
            """,
        )
        self._write(
            root,
            "synthetic_project/urls.py",
            """
            from django.contrib import admin
            from django.urls import path


            urlpatterns = [path("admin/", admin.site.urls)]
            """,
        )
        for interface in ("asgi", "wsgi"):
            application_class = interface.upper()
            self._write(
                root,
                f"synthetic_project/{interface}.py",
                f"""
                import os

                from django.core.{interface} import get_{interface}_application


                os.environ.setdefault(
                    "DJANGO_SETTINGS_MODULE", "synthetic_project.settings"
                )
                application = get_{interface}_application()
                """,
            )

    def _create_catalog(self, root):
        self._write(root, "catalog/__init__.py", "")
        self._write(root, "catalog/migrations/__init__.py", "")
        self._write(
            root,
            "catalog/apps.py",
            """
            from django.apps import AppConfig


            class CatalogConfig(AppConfig):
                default_auto_field = "django.db.models.BigAutoField"
                name = "catalog"
            """,
        )
        self._write(
            root,
            "catalog/views.py",
            """
            from django.http import HttpResponse


            def index(request):
                return HttpResponse("Cultural Events Explorer")
            """,
        )
        self._write(
            root,
            "catalog/urls.py",
            """
            from django.urls import path

            from . import views


            app_name = "catalog"
            urlpatterns = [path("", views.index, name="index")]
            """,
        )
        self._replace(
            root,
            "synthetic_project/settings.py",
            '    "django.contrib.staticfiles",\n',
            '    "django.contrib.staticfiles",\n    "catalog",\n',
        )
        self._write(
            root,
            "synthetic_project/urls.py",
            """
            from django.contrib import admin
            from django.urls import include, path


            urlpatterns = [
                path("admin/", admin.site.urls),
                path("", include("catalog.urls")),
            ]
            """,
        )

    def _add_event_model(self, root):
        self._write(
            root,
            "catalog/models.py",
            """
            from django.db import models


            class Event(models.Model):
                external_id = models.CharField(max_length=100, unique=True)
                title = models.CharField(max_length=200)
                description = models.TextField(blank=True)
                category = models.CharField(max_length=100, db_index=True)
                venue = models.CharField(max_length=160, blank=True)
                starts_at = models.DateTimeField(db_index=True)
                source_url = models.URLField(blank=True)
                created_at = models.DateTimeField(auto_now_add=True)
                updated_at = models.DateTimeField(auto_now=True)

                class Meta:
                    ordering = ["starts_at", "title"]

                def __str__(self):
                    return self.title
            """,
        )
        self._write(
            root,
            "catalog/migrations/0001_initial.py",
            """
            from django.db import migrations, models


            class Migration(migrations.Migration):
                initial = True
                dependencies = []
                operations = [
                    migrations.CreateModel(
                        name="Event",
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
                            ("external_id", models.CharField(max_length=100, unique=True)),
                            ("title", models.CharField(max_length=200)),
                            ("description", models.TextField(blank=True)),
                            ("category", models.CharField(db_index=True, max_length=100)),
                            ("venue", models.CharField(blank=True, max_length=160)),
                            ("starts_at", models.DateTimeField(db_index=True)),
                            ("source_url", models.URLField(blank=True)),
                            ("created_at", models.DateTimeField(auto_now_add=True)),
                            ("updated_at", models.DateTimeField(auto_now=True)),
                        ],
                        options={"ordering": ["starts_at", "title"]},
                    )
                ]
            """,
        )

    def _register_admin(self, root):
        self._write(
            root,
            "catalog/admin.py",
            """
            from django.contrib import admin

            from .models import Event


            @admin.register(Event)
            class EventAdmin(admin.ModelAdmin):
                list_display = ("title", "category", "venue", "starts_at")
                list_filter = ("category", "starts_at")
                search_fields = ("title", "description", "venue")
                ordering = ("starts_at",)
            """,
        )

    def _add_record_source(self, root):
        self._write(root, "scraping/__init__.py", "")
        self._write(
            root,
            "scraping/scraper.py",
            """
            from collections.abc import Iterable, Mapping
            from copy import deepcopy


            class StaticRecordSource:
                def __init__(self, records: Iterable[Mapping]):
                    self._records = tuple(deepcopy(record) for record in records)

                def fetch(self):
                    return tuple(deepcopy(record) for record in self._records)
            """,
        )

    def _parse_records(self, root):
        self._append(
            root,
            "scraping/scraper.py",
            """
            def normalize_record(record):
                return {
                    "external_id": str(record["id"]).strip(),
                    "title": str(record["title"]).strip(),
                    "description": str(record.get("description", "")).strip(),
                    "category": str(record.get("category", "General")).strip(),
                    "venue": str(record.get("venue", "")).strip(),
                    "starts_at": record["starts_at"],
                    "source_url": str(record.get("url", "")).strip(),
                }


            def parse_records(source):
                return tuple(normalize_record(record) for record in source.fetch())
            """,
        )

    def _persist_records(self, root):
        self._write(
            root,
            "scraping/importer.py",
            """
            from catalog.models import Event

            from .scraper import parse_records


            def import_records(source):
                imported = 0
                for record in parse_records(source):
                    external_id = record.pop("external_id")
                    Event.objects.update_or_create(
                        external_id=external_id,
                        defaults=record,
                    )
                    imported += 1
                return imported
            """,
        )

    def _add_list_view(self, root):
        self._write(
            root,
            "catalog/views.py",
            """
            from django.http import HttpResponse

            from .models import Event


            def index(request):
                return HttpResponse("Cultural Events Explorer")


            def event_list(request):
                titles = Event.objects.values_list("title", flat=True)
                return HttpResponse("\\n".join(titles), content_type="text/plain")
            """,
        )
        self._write(
            root,
            "catalog/urls.py",
            """
            from django.urls import path

            from . import views


            app_name = "catalog"
            urlpatterns = [
                path("", views.index, name="index"),
                path("events/", views.event_list, name="event-list"),
            ]
            """,
        )

    def _create_templates(self, root):
        self._write(
            root,
            "catalog/templates/catalog/base.html",
            """
            <!doctype html>
            <html lang="en">
            <head>
              <meta charset="utf-8">
              <title>{% block title %}Cultural Events Explorer{% endblock %}</title>
            </head>
            <body>
              <header><h1>Cultural Events Explorer</h1></header>
              <main>{% block content %}{% endblock %}</main>
            </body>
            </html>
            """,
        )
        self._write(
            root,
            "catalog/templates/catalog/list.html",
            """
            {% extends "catalog/base.html" %}
            {% block title %}Event catalog{% endblock %}
            {% block content %}
              <h2>Upcoming events</h2>
              <ul>
                {% for event in events %}
                  <li>{{ event.title }} — {{ event.venue }}</li>
                {% empty %}
                  <li>No events are available.</li>
                {% endfor %}
              </ul>
            {% endblock %}
            """,
        )
        self._replace(
            root,
            "catalog/views.py",
            'from django.http import HttpResponse\n',
            'from django.http import HttpResponse\nfrom django.shortcuts import render\n',
        )
        self._replace(
            root,
            "catalog/views.py",
            '    titles = Event.objects.values_list("title", flat=True)\n    return HttpResponse("\\n".join(titles), content_type="text/plain")',
            '    events = Event.objects.all()\n    return render(request, "catalog/list.html", {"events": events})',
        )

    def _add_detail_view(self, root):
        self._replace(
            root,
            "catalog/views.py",
            'from django.shortcuts import render\n',
            'from django.shortcuts import get_object_or_404, render\n',
        )
        self._append(
            root,
            "catalog/views.py",
            """
            def event_detail(request, pk):
                event = get_object_or_404(Event, pk=pk)
                return render(request, "catalog/detail.html", {"event": event})
            """,
        )
        self._replace(
            root,
            "catalog/urls.py",
            '    path("events/", views.event_list, name="event-list"),\n',
            '    path("events/", views.event_list, name="event-list"),\n'
            '    path("events/<int:pk>/", views.event_detail, name="event-detail"),\n',
        )
        self._write(
            root,
            "catalog/templates/catalog/detail.html",
            """
            {% extends "catalog/base.html" %}
            {% block title %}{{ event.title }}{% endblock %}
            {% block content %}
              <article>
                <h2>{{ event.title }}</h2>
                <p>{{ event.description }}</p>
                <dl>
                  <dt>Category</dt><dd>{{ event.category }}</dd>
                  <dt>Venue</dt><dd>{{ event.venue }}</dd>
                  <dt>Starts</dt><dd>{{ event.starts_at }}</dd>
                </dl>
              </article>
            {% endblock %}
            """,
        )

    def _implement_search(self, root):
        self._write(
            root,
            "catalog/search_index.py",
            """
            from django.db.models import Q


            def normalize_query(value):
                return " ".join(str(value or "").split())[:100]


            def search_events(queryset, query):
                query = normalize_query(query)
                if not query:
                    return queryset
                return queryset.filter(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(venue__icontains=query)
                )
            """,
        )

    def _add_search_to_view(self, root):
        self._replace(
            root,
            "catalog/views.py",
            'from .models import Event\n',
            'from .models import Event\nfrom .search_index import search_events\n',
        )
        self._replace(
            root,
            "catalog/views.py",
            '    events = Event.objects.all()\n    return render(request, "catalog/list.html", {"events": events})',
            '    query = request.GET.get("q", "")\n'
            '    events = search_events(Event.objects.all(), query)\n'
            '    return render(\n'
            '        request, "catalog/list.html", {"events": events, "query": query}\n'
            '    )',
        )
        self._replace(
            root,
            "catalog/templates/catalog/list.html",
            "  <h2>Upcoming events</h2>\n",
            "  <h2>Upcoming events</h2>\n"
            "  <form method=\"get\">\n"
            "    <input name=\"q\" value=\"{{ query }}\" placeholder=\"Search events\">\n"
            "    <button type=\"submit\">Search</button>\n"
            "  </form>\n",
        )

    def _add_category_filter(self, root):
        self._replace(
            root,
            "catalog/views.py",
            '    events = search_events(Event.objects.all(), query)\n',
            '    category = request.GET.get("category", "").strip()\n'
            '    events = search_events(Event.objects.all(), query)\n'
            '    if category:\n'
            '        events = events.filter(category__iexact=category)\n',
        )
        self._replace(
            root,
            "catalog/views.py",
            '{"events": events, "query": query}',
            '{"events": events, "query": query, "category": category}',
        )
        self._replace(
            root,
            "catalog/templates/catalog/list.html",
            '    <button type="submit">Search</button>\n',
            '    <input name="category" value="{{ category }}" placeholder="Category">\n'
            '    <button type="submit">Search</button>\n',
        )

    def _improve_search(self, root):
        self._replace(
            root,
            "catalog/search_index.py",
            '    )\n',
            '    ).distinct().order_by("starts_at", "title")\n',
        )

    def _add_recommendations(self, root):
        self._write(
            root,
            "catalog/recommendations.py",
            """
            def score_event(candidate, selected):
                score = 0
                if candidate.category.casefold() == selected.category.casefold():
                    score += 2
                if candidate.venue and candidate.venue.casefold() == selected.venue.casefold():
                    score += 1
                return score


            def recommend_similar(selected, limit=3):
                candidates = selected.__class__.objects.exclude(pk=selected.pk)
                ranked = sorted(
                    candidates,
                    key=lambda event: (-score_event(event, selected), event.starts_at),
                )
                return ranked[:limit]
            """,
        )

    def _display_recommendations(self, root):
        self._replace(
            root,
            "catalog/views.py",
            'from .models import Event\n',
            'from .models import Event\nfrom .recommendations import recommend_similar\n',
        )
        self._replace(
            root,
            "catalog/views.py",
            '    return render(request, "catalog/detail.html", {"event": event})',
            '    recommendations = recommend_similar(event)\n'
            '    return render(\n'
            '        request,\n'
            '        "catalog/detail.html",\n'
            '        {"event": event, "recommendations": recommendations},\n'
            '    )',
        )
        self._replace(
            root,
            "catalog/templates/catalog/detail.html",
            "  </article>\n",
            "  </article>\n"
            "  <section>\n"
            "    <h3>You may also like</h3>\n"
            "    <ul>\n"
            "      {% for recommendation in recommendations %}\n"
            "        <li>{{ recommendation.title }}</li>\n"
            "      {% empty %}<li>No recommendations yet.</li>{% endfor %}\n"
            "    </ul>\n"
            "  </section>\n",
        )

    def _validate_records(self, root):
        self._replace(
            root,
            "scraping/scraper.py",
            "def normalize_record(record):\n",
            "class RecordValidationError(ValueError):\n"
            "    pass\n\n\n"
            "def normalize_record(record):\n"
            "    if not isinstance(record, Mapping):\n"
            '        raise RecordValidationError("Record must be a mapping.")\n'
            '    if not str(record.get("id", "")).strip():\n'
            '        raise RecordValidationError("Record id is required.")\n'
            '    if not str(record.get("title", "")).strip():\n'
            '        raise RecordValidationError("Record title is required.")\n',
        )

    def _handle_malformed_records(self, root):
        self._replace(
            root,
            "scraping/scraper.py",
            "def parse_records(source):\n    return tuple(normalize_record(record) for record in source.fetch())\n",
            "def parse_records(source):\n"
            "    records = []\n"
            "    errors = []\n"
            "    for index, record in enumerate(source.fetch()):\n"
            "        try:\n"
            "            records.append(normalize_record(record))\n"
            "        except (KeyError, TypeError, ValueError) as exc:\n"
            "            errors.append((index, str(exc)))\n"
            "    return tuple(records), tuple(errors)\n",
        )
        self._replace(
            root,
            "scraping/importer.py",
            "    for record in parse_records(source):\n",
            "    records, _errors = parse_records(source)\n    for record in records:\n",
        )

    def _add_model_tests(self, root):
        self._write(
            root,
            "catalog/tests.py",
            """
            from datetime import datetime, timezone

            from django.test import TestCase

            from .models import Event


            class EventModelTests(TestCase):
                def test_string_representation_uses_title(self):
                    event = Event(
                        external_id="evt-1",
                        title="Open Air Theatre",
                        category="Theatre",
                        starts_at=datetime(2030, 5, 1, tzinfo=timezone.utc),
                    )

                    self.assertEqual(str(event), "Open Air Theatre")
            """,
        )

    def _add_search_tests(self, root):
        self._append(
            root,
            "catalog/tests.py",
            """
            from .search_index import normalize_query, search_events


            class EventSearchTests(TestCase):
                def setUp(self):
                    Event.objects.create(
                        external_id="evt-search",
                        title="Riverside Photography Walk",
                        category="Workshop",
                        venue="North Gallery",
                        starts_at=datetime(2030, 5, 2, tzinfo=timezone.utc),
                    )

                def test_normalizes_query_whitespace(self):
                    self.assertEqual(normalize_query("  photo   walk "), "photo walk")

                def test_searches_event_titles(self):
                    self.assertEqual(search_events(Event.objects.all(), "Photography").count(), 1)
            """,
        )

    def _improve_navigation(self, root):
        self._write(
            root,
            "catalog/templates/catalog/index.html",
            """
            {% extends "catalog/base.html" %}
            {% block content %}
              <h2>Discover local culture</h2>
              <p>Browse workshops, exhibitions, performances, and talks.</p>
              <a href="{% url 'catalog:event-list' %}">Explore the catalog</a>
            {% endblock %}
            """,
        )
        self._replace(
            root,
            "catalog/views.py",
            'from django.http import HttpResponse\n',
            "",
        )
        self._replace(
            root,
            "catalog/views.py",
            '    return HttpResponse("Cultural Events Explorer")',
            '    return render(request, "catalog/index.html")',
        )
        self._replace(
            root,
            "catalog/templates/catalog/base.html",
            "  <header><h1>Cultural Events Explorer</h1></header>\n",
            "  <header>\n"
            "    <h1>Cultural Events Explorer</h1>\n"
            "    <nav>\n"
            "      <a href=\"{% url 'catalog:index' %}\">Home</a>\n"
            "      <a href=\"{% url 'catalog:event-list' %}\">Events</a>\n"
            "    </nav>\n"
            "  </header>\n",
        )

    def _add_search_form(self, root):
        self._write(
            root,
            "catalog/forms.py",
            """
            from django import forms


            class CatalogSearchForm(forms.Form):
                q = forms.CharField(required=False, max_length=100, label="Search")
                category = forms.CharField(required=False, max_length=100)

                def clean_q(self):
                    return " ".join(self.cleaned_data["q"].split())
            """,
        )
        self._replace(
            root,
            "catalog/views.py",
            'from .models import Event\n',
            'from .forms import CatalogSearchForm\nfrom .models import Event\n',
        )
        old = (
            '    query = request.GET.get("q", "")\n'
            '    category = request.GET.get("category", "").strip()\n'
            '    events = search_events(Event.objects.all(), query)\n'
            '    if category:\n'
            '        events = events.filter(category__iexact=category)\n'
            '    return render(\n'
            '        request, "catalog/list.html", {"events": events, "query": query, "category": category}\n'
            '    )'
        )
        new = (
            '    form = CatalogSearchForm(request.GET or None)\n'
            '    events = Event.objects.all()\n'
            '    if form.is_valid():\n'
            '        events = search_events(events, form.cleaned_data["q"])\n'
            '        category = form.cleaned_data["category"]\n'
            '        if category:\n'
            '            events = events.filter(category__iexact=category)\n'
            '    return render(\n'
            '        request, "catalog/list.html", {"events": events, "form": form}\n'
            '    )'
        )
        self._replace(root, "catalog/views.py", old, new)
        self._replace(
            root,
            "catalog/templates/catalog/list.html",
            '    <input name="q" value="{{ query }}" placeholder="Search events">\n'
            '    <input name="category" value="{{ category }}" placeholder="Category">\n',
            "    {{ form.as_p }}\n",
        )

    def _refactor_normalization(self, root):
        self._write(
            root,
            "scraping/normalization.py",
            """
            from datetime import datetime


            def clean_text(value, default=""):
                text = " ".join(str(value or "").split())
                return text or default


            def parse_datetime(value):
                if isinstance(value, datetime):
                    return value
                return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            """,
        )
        self._replace(
            root,
            "scraping/scraper.py",
            "from copy import deepcopy\n",
            "from copy import deepcopy\n\nfrom .normalization import clean_text, parse_datetime\n",
        )
        replacements = {
            'str(record["id"]).strip()': 'clean_text(record["id"])',
            'str(record["title"]).strip()': 'clean_text(record["title"])',
            'str(record.get("description", "")).strip()': 'clean_text(record.get("description"))',
            'str(record.get("category", "General")).strip()': 'clean_text(record.get("category"), "General")',
            'str(record.get("venue", "")).strip()': 'clean_text(record.get("venue"))',
            'record["starts_at"]': 'parse_datetime(record["starts_at"])',
            'str(record.get("url", "")).strip()': 'clean_text(record.get("url"))',
        }
        for old, new in replacements.items():
            self._replace(root, "scraping/scraper.py", old, new)

    def _document_workflow(self, root):
        self._write(
            root,
            "README.md",
            """
            # Cultural Events Explorer

            Cultural Events Explorer is a synthetic academic Django application.
            It imports configurable event records, stores them with the Django ORM,
            and provides catalog search, category filters, and recommendations.

            ## Local setup

            ```bash
            python -m venv .venv
            pip install -r requirements.txt
            python manage.py migrate
            python manage.py runserver
            ```

            The importer uses in-memory or locally supplied records during
            development. Running the project never performs network scraping.
            """,
        )

    def _add_upcoming_helper(self, root):
        self._replace(
            root,
            "catalog/models.py",
            "from django.db import models\n",
            "from django.db import models\nfrom django.utils import timezone\n",
        )
        self._replace(
            root,
            "catalog/models.py",
            "    def __str__(self):\n        return self.title\n",
            "    @property\n"
            "    def is_upcoming(self):\n"
            "        return self.starts_at >= timezone.now()\n\n"
            "    def __str__(self):\n"
            "        return self.title\n",
        )

    def _test_upcoming_helper(self, root):
        self._append(
            root,
            "catalog/tests.py",
            """
            from datetime import timedelta

            from django.utils import timezone as django_timezone


            class EventScheduleTests(TestCase):
                def test_future_event_is_upcoming(self):
                    event = Event(starts_at=django_timezone.now() + timedelta(days=1))
                    self.assertTrue(event.is_upcoming)

                def test_past_event_is_not_upcoming(self):
                    event = Event(starts_at=django_timezone.now() - timedelta(days=1))
                    self.assertFalse(event.is_upcoming)
            """,
        )

    def _rank_recommendations(self, root):
        self._replace(
            root,
            "catalog/recommendations.py",
            "    return score\n",
            "    if candidate.starts_at and candidate.is_upcoming:\n"
            "        score += 1\n"
            "    return score\n",
        )

    def _test_recommendations(self, root):
        self._append(
            root,
            "catalog/tests.py",
            """
            from .recommendations import recommend_similar, score_event


            class RecommendationTests(TestCase):
                def test_shared_category_increases_score(self):
                    selected = Event(category="Exhibition", venue="Central Hall")
                    related = Event(category="Exhibition", venue="Other Hall")
                    unrelated = Event(category="Talk", venue="Other Hall")
                    self.assertGreater(
                        score_event(related, selected),
                        score_event(unrelated, selected),
                    )
            """,
        )

    def _extract_selectors(self, root):
        self._write(
            root,
            "catalog/selectors.py",
            """
            from django.db.models import Count

            from .search_index import search_events


            def filter_events(queryset, query="", category=""):
                queryset = search_events(queryset, query)
                if category:
                    queryset = queryset.filter(category__iexact=category)
                return queryset


            def category_counts(queryset):
                return queryset.values("category").annotate(total=Count("id")).order_by("category")
            """,
        )
        self._replace(
            root,
            "catalog/views.py",
            "from .search_index import search_events\n",
            "from .selectors import filter_events\n",
        )
        self._replace(
            root,
            "catalog/views.py",
            '        events = search_events(events, form.cleaned_data["q"])\n'
            '        category = form.cleaned_data["category"]\n'
            '        if category:\n'
            '            events = events.filter(category__iexact=category)\n',
            '        events = filter_events(\n'
            '            events,\n'
            '            query=form.cleaned_data["q"],\n'
            '            category=form.cleaned_data["category"],\n'
            '        )\n',
        )

    def _show_category_summaries(self, root):
        self._replace(
            root,
            "catalog/views.py",
            "from .selectors import filter_events\n",
            "from .selectors import category_counts, filter_events\n",
        )
        self._replace(
            root,
            "catalog/views.py",
            '    return render(request, "catalog/index.html")',
            '    categories = category_counts(Event.objects.all())\n'
            '    return render(\n'
            '        request, "catalog/index.html", {"categories": categories}\n'
            '    )',
        )
        self._replace(
            root,
            "catalog/templates/catalog/index.html",
            "  <a href=\"{% url 'catalog:event-list' %}\">Explore the catalog</a>\n",
            "  <a href=\"{% url 'catalog:event-list' %}\">Explore the catalog</a>\n"
            "  <ul>\n"
            "    {% for item in categories %}\n"
            "      <li>{{ item.category }}: {{ item.total }}</li>\n"
            "    {% endfor %}\n"
            "  </ul>\n",
        )

    def _populate_filter_choices(self, root):
        self._write(
            root,
            "catalog/forms.py",
            """
            from django import forms

            from .models import Event


            class CatalogSearchForm(forms.Form):
                q = forms.CharField(required=False, max_length=100, label="Search")
                category = forms.ChoiceField(required=False, choices=())

                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    categories = (
                        Event.objects.order_by("category")
                        .values_list("category", flat=True)
                        .distinct()
                    )
                    self.fields["category"].choices = [
                        ("", "All categories"),
                        *((category, category) for category in categories),
                    ]

                def clean_q(self):
                    return " ".join(self.cleaned_data["q"].split())
            """,
        )

    def _test_search_form(self, root):
        self._write(
            root,
            "catalog/test_forms.py",
            """
            from django.test import TestCase

            from .forms import CatalogSearchForm


            class CatalogSearchFormTests(TestCase):
                def test_query_whitespace_is_normalized(self):
                    form = CatalogSearchForm({"q": "  night   market  ", "category": ""})
                    self.assertTrue(form.is_valid())
                    self.assertEqual(form.cleaned_data["q"], "night market")

                def test_empty_form_is_valid(self):
                    self.assertTrue(CatalogSearchForm({}).is_valid())
            """,
        )

    def _report_import_results(self, root):
        self._write(
            root,
            "scraping/importer.py",
            """
            from dataclasses import dataclass

            from catalog.models import Event

            from .scraper import parse_records


            @dataclass(frozen=True)
            class ImportReport:
                created: int
                updated: int
                skipped: int


            def import_records(source):
                records, errors = parse_records(source)
                created = 0
                updated = 0
                for record in records:
                    external_id = record.pop("external_id")
                    _, was_created = Event.objects.update_or_create(
                        external_id=external_id,
                        defaults=record,
                    )
                    if was_created:
                        created += 1
                    else:
                        updated += 1
                return ImportReport(created=created, updated=updated, skipped=len(errors))
            """,
        )

    def _test_import_persistence(self, root):
        self._write(
            root,
            "scraping/tests.py",
            """
            from django.test import TestCase

            from catalog.models import Event

            from .importer import import_records
            from .scraper import StaticRecordSource


            VALID_RECORD = {
                "id": "evt-import",
                "title": "Community Illustration Lab",
                "category": "Workshop",
                "venue": "Creative Centre",
                "starts_at": "2030-05-03T17:00:00Z",
            }


            class EventImportTests(TestCase):
                def test_import_creates_event(self):
                    report = import_records(StaticRecordSource([VALID_RECORD]))
                    self.assertEqual(report.created, 1)
                    self.assertEqual(Event.objects.get().title, VALID_RECORD["title"])

                def test_second_import_updates_existing_event(self):
                    source = StaticRecordSource([VALID_RECORD])
                    import_records(source)
                    report = import_records(source)
                    self.assertEqual(report.updated, 1)
                    self.assertEqual(Event.objects.count(), 1)
            """,
        )

    def _add_sample_records(self, root):
        self._write(
            root,
            "scraping/sample_records.py",
            """
            SAMPLE_RECORDS = (
                {
                    "id": "sample-001",
                    "title": "Neighbourhood Documentary Screening",
                    "description": "A local film followed by a discussion.",
                    "category": "Cinema",
                    "venue": "Civic Auditorium",
                    "starts_at": "2030-06-08T18:30:00Z",
                    "url": "https://events.example.test/sample-001",
                },
                {
                    "id": "sample-002",
                    "title": "Urban Sketching Workshop",
                    "description": "An introductory outdoor drawing session.",
                    "category": "Workshop",
                    "venue": "Riverside Library",
                    "starts_at": "2030-06-10T10:00:00Z",
                    "url": "https://events.example.test/sample-002",
                },
            )
            """,
        )

    def _test_static_source(self, root):
        self._append(
            root,
            "scraping/tests.py",
            """
            class StaticRecordSourceTests(TestCase):
                def test_fetch_returns_an_independent_copy(self):
                    original = {"id": "evt-copy", "title": "Copy Test"}
                    source = StaticRecordSource([original])
                    fetched = source.fetch()
                    fetched[0]["title"] = "Changed"
                    self.assertEqual(source.fetch()[0]["title"], "Copy Test")
            """,
        )

    def _record_import_issues(self, root):
        self._write(
            root,
            "scraping/importer.py",
            """
            from dataclasses import dataclass

            from catalog.models import Event

            from .scraper import parse_records


            @dataclass(frozen=True)
            class ImportIssue:
                position: int
                reason: str


            @dataclass(frozen=True)
            class ImportReport:
                created: int
                updated: int
                issues: tuple[ImportIssue, ...]

                @property
                def skipped(self):
                    return len(self.issues)


            def import_records(source):
                records, errors = parse_records(source)
                created = 0
                updated = 0
                for record in records:
                    external_id = record.pop("external_id")
                    _, was_created = Event.objects.update_or_create(
                        external_id=external_id,
                        defaults=record,
                    )
                    if was_created:
                        created += 1
                    else:
                        updated += 1
                issues = tuple(ImportIssue(*error) for error in errors)
                return ImportReport(created=created, updated=updated, issues=issues)
            """,
        )

    def _test_malformed_reporting(self, root):
        self._append(
            root,
            "scraping/tests.py",
            """
            class MalformedRecordTests(TestCase):
                def test_invalid_record_is_reported_and_skipped(self):
                    report = import_records(StaticRecordSource([{"id": "missing-title"}]))
                    self.assertEqual(report.skipped, 1)
                    self.assertIn("title", report.issues[0].reason.lower())
                    self.assertFalse(Event.objects.exists())
            """,
        )

    def _improve_empty_states(self, root):
        self._replace(
            root,
            "catalog/templates/catalog/list.html",
            "      <li>No events are available.</li>\n",
            "      <li>No events match the current search and category filters.</li>\n",
        )
        self._replace(
            root,
            "catalog/templates/catalog/index.html",
            "    {% endfor %}\n",
            "    {% empty %}\n"
            "      <li>Import sample records to populate the catalog.</li>\n"
            "    {% endfor %}\n",
        )

    def _document_architecture(self, root):
        self._write(
            root,
            "docs/architecture.md",
            """
            # Architecture

            The project keeps retrieval concerns in `scraping`, persistence in the
            `catalog.Event` model, query composition in selectors, and presentation
            in Django views and templates.

            Static record sources make development and tests deterministic. A real
            HTTP adapter could implement the same `fetch()` contract without
            changing normalization or persistence code.
            """,
        )

    def _add_regression_case(self, root, case_name):
        cases = {
            "query_spaces": (
                'self.assertEqual(normalize_query("  night   market  "), "night market")'
            ),
            "query_accents": (
                'self.assertEqual(normalize_query("Música en vivo"), "Música en vivo")'
            ),
            "query_length": 'self.assertEqual(len(normalize_query("x" * 140)), 100)',
            "category_case": (
                'event = _event(external_id="category-case", category="Workshop")\n'
                'event.save()\n'
                'self.assertEqual(filter_events(Event.objects.all(), category="workSHOP").count(), 1)'
            ),
            "category_empty": (
                'event = _event(external_id="category-empty")\n'
                'event.save()\n'
                'self.assertEqual(filter_events(Event.objects.all(), category="").count(), 1)'
            ),
            "missing_identifier": (
                'with self.assertRaises(RecordValidationError):\n'
                '    normalize_record({"title": "No identifier"})'
            ),
            "missing_title": (
                'with self.assertRaises(RecordValidationError):\n'
                '    normalize_record({"id": "evt-no-title"})'
            ),
            "default_category": (
                'record = normalize_record(_record(category=""))\n'
                'self.assertEqual(record["category"], "General")'
            ),
            "padded_values": (
                'record = normalize_record(_record(title="  City   Talk  "))\n'
                'self.assertEqual(record["title"], "City Talk")'
            ),
            "invalid_date": (
                'with self.assertRaises(ValueError):\n'
                '    normalize_record(_record(starts_at="not-a-date"))'
            ),
            "recommend_category": (
                'selected = _event(category="Exhibition")\n'
                'related = _event(category="Exhibition")\n'
                'unrelated = _event(category="Talk")\n'
                'self.assertGreater(score_event(related, selected), score_event(unrelated, selected))'
            ),
            "recommend_venue": (
                'selected = _event(venue="Central Hall")\n'
                'same_venue = _event(venue="Central Hall")\n'
                'other_venue = _event(venue="Riverside Hall")\n'
                'self.assertGreater(score_event(same_venue, selected), score_event(other_venue, selected))'
            ),
            "recommend_exclusion": (
                'selected = _event(external_id="selected"); selected.save()\n'
                'candidate = _event(external_id="candidate"); candidate.save()\n'
                'self.assertNotIn(selected, recommend_similar(selected))'
            ),
            "recommend_limit": (
                'selected = _event(external_id="limit-selected"); selected.save()\n'
                'for index in range(4):\n'
                '    _event(external_id=f"limit-{index}").save()\n'
                'self.assertEqual(len(recommend_similar(selected, limit=2)), 2)'
            ),
            "empty_results": (
                'self.assertFalse(filter_events(Event.objects.none(), query="unknown").exists())'
            ),
            "form_query": (
                'form = CatalogSearchForm({"q": "  catalog  ", "category": ""})\n'
                'self.assertTrue(form.is_valid())\n'
                'self.assertEqual(form.cleaned_data["q"], "catalog")'
            ),
            "form_length": (
                'form = CatalogSearchForm({"q": "x" * 101, "category": ""})\n'
                'self.assertFalse(form.is_valid())'
            ),
            "import_counts": 'self.assertEqual(len(SAMPLE_RECORDS), 2)',
            "source_immutable": (
                'source = StaticRecordSource(SAMPLE_RECORDS)\n'
                'fetched = source.fetch()\n'
                'fetched[0]["title"] = "Changed"\n'
                'self.assertEqual(source.fetch()[0]["title"], SAMPLE_RECORDS[0]["title"])'
            ),
            "sample_documentation": (
                'self.assertTrue(all(\n'
                '    record["url"].startswith("https://events.example.test/")\n'
                '    for record in SAMPLE_RECORDS\n'
                '))'
            ),
        }
        if not (root / "catalog/test_regressions.py").exists():
            self._write(
                root,
                "catalog/test_regressions.py",
                """
                from datetime import timedelta

                from django.test import TestCase
                from django.utils import timezone

                from catalog.forms import CatalogSearchForm
                from catalog.models import Event
                from catalog.recommendations import recommend_similar, score_event
                from catalog.search_index import normalize_query
                from catalog.selectors import filter_events
                from scraping.sample_records import SAMPLE_RECORDS
                from scraping.scraper import (
                    RecordValidationError,
                    StaticRecordSource,
                    normalize_record,
                )


                def _record(**overrides):
                    record = {
                        "id": "regression-1",
                        "title": "Community Talk",
                        "category": "Talk",
                        "starts_at": "2030-05-01T18:00:00Z",
                    }
                    record.update(overrides)
                    return record


                def _event(**overrides):
                    values = {
                        "external_id": "regression-event",
                        "title": "Community Talk",
                        "category": "Talk",
                        "venue": "Civic Hall",
                        "starts_at": timezone.now() + timedelta(days=1),
                    }
                    values.update(overrides)
                    return Event(**values)
                """,
            )
        assertion = cases[case_name]
        indented_assertion = assertion.replace("\n", "\n        ")
        class_name = "".join(part.title() for part in case_name.split("_"))
        content = (
            f"class {class_name}RegressionTests(TestCase):\n"
            "    def test_behavior(self):\n"
            f"        {indented_assertion}\n"
        )
        self._append(root, "catalog/test_regressions.py", content)

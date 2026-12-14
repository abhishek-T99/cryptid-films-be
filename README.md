# Cryptid Films — Backend

REST API for the Cryptid Films studio site. Django + Django REST Framework,
serving the React frontend in [`cryptid-films-fe`](https://github.com/abhishek-T99/cryptid-films-fe).

| | |
|---|---|
| Python | 3.14 |
| Django | 6.1 |
| Django REST Framework | 3.18 |
| Database | PostgreSQL 18 (development **and** production; local one via Docker Compose) |

## Getting started

```bash
git clone git@github.com:abhishek-T99/cryptid-films-be.git
cd cryptid-films-be

python -m venv .venv
source .venv/Scripts/activate      # Windows (Git Bash)
# .venv\Scripts\Activate.ps1       # Windows (PowerShell)
# source .venv/bin/activate        # macOS / Linux

pip install -r requirements-dev.txt   # production deps + shell_plus, ipython, ruff

cp .env.example .env
```

Then open `.env` and set `DJANGO_SECRET_KEY` — it has no default and the
project will not start without it:

```bash
python -c "import secrets,string;a=string.ascii_letters+string.digits;print(''.join(secrets.choice(a) for _ in range(50)))"
```

Set `POSTGRES_PASSWORD` in `.env` (and the same password inside
`DJANGO_DATABASE_URL`), then start PostgreSQL in Docker:

```bash
docker compose up -d --wait db
```

Create the database and a login for the admin:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

| URL | What it is |
|---|---|
| `http://127.0.0.1:8000/api/docs/` | **Swagger UI** — browse and call the API |
| `http://127.0.0.1:8000/api/redoc/` | ReDoc — the same schema, reference layout |
| `http://127.0.0.1:8000/api/schema/` | Raw OpenAPI 3 schema (YAML) |
| `http://127.0.0.1:8000/api/health/` | Health check — returns `{"status": "ok", "database": "ok"}` |
| `http://127.0.0.1:8000/admin/` | Django admin |
| `http://127.0.0.1:8000/api-auth/` | DRF session login, development only |

While `DEBUG` is on, visiting an API URL in a browser gives you the DRF
browsable API. Deployed builds render JSON only.

## API documentation

[drf-spectacular](https://drf-spectacular.readthedocs.io/) generates an
OpenAPI 3 schema from the code — serializers, viewsets and `@extend_schema`
annotations — so the docs can't drift from the implementation the way a
hand-written spec does.

**Swagger UI at `/api/docs/` is where you test endpoints.** Expand an
operation, hit *Try it out*, fill in the parameters and *Execute*. Writes need
a login, so sign in at `/api-auth/login/` first — Swagger shares the browser
session and sends the CSRF token for you.

The UI assets are served by `drf-spectacular-sidecar` out of this project
rather than a CDN, so the docs work offline and don't break if a third party
goes down. That does mean `collectstatic` has to run before deploying, or the
page loads unstyled.

### Documenting new endpoints

ViewSets built on serializers are picked up automatically. Function-based
views need a hint, since there's no serializer to inspect — `core/views.py`
shows the pattern:

```python
@extend_schema(
    tags=["system"],
    summary="Health check",
    responses={200: OpenApiResponse(response=HealthSerializer)},
)
@api_view(["GET"])
def health(request):
    ...
```

Check your work before committing — `python check.py` runs this as its fourth
and final step, and it fails on any warning, so an endpoint the schema can't
describe is caught there rather than showing up blank in the UI. To run it
alone:

```bash
python manage.py spectacular --validate --fail-on-warn --file schema.yaml
```

`core/tests.py` runs the **same command** in-process, so `manage.py test`
catches it too. That test is the fast inner loop; the invocation inside
`check.py` is the authoritative gate. They are deliberately the same check,
not two different ones — see "One command before you push".

### Access in production

Serving the full API surface publicly is a needless disclosure, so
`SERVE_PERMISSIONS` is `AllowAny` while `DEBUG` is on and `IsAdminUser` once
it's off — with `DEBUG=False`, all three doc URLs return 403 unless you're
signed in as staff. To publish them anyway, change `SERVE_PERMISSIONS` in
`SPECTACULAR_SETTINGS`.

## Layout

```
config/            Project configuration
  settings.py        All settings; environment-dependent values read from .env
  urls.py            Root URLconf — every API route is mounted under /api/
core/              Shared app: health check, and the cross-cutting primitives
  models.py          Abstract bases: TimeStamped, Ordered, Publishable
  exceptions.py      JSON on every /api/ error, including 404 and 500
  permissions.py     CsrfProtected — CSRF for anonymous unsafe requests
  signing.py         Signed, short-lived tokens for the public contact form
  serializers.py     Response shapes, which also feed the OpenAPI schema
  views.py
  tests.py           Health endpoint and API docs
  tests_foundations.py   The M0 primitives
  tests_urls.py      Test-only URLconf for the permission/throttle probes
assets/            Media table behind every image the API emits
  models.py          Asset — FileField (not ImageField: Pillow cannot open SVG)
  serializers.py     AssetSerializer {src,alt,width,height} / AssetRefSerializer {src,alt}
contact/           The only write surface — 2 of the 39 routes
  models.py          ContactDesk; one Submission table, desk discriminator
  views.py           CSRF + signed token + throttle + honeypot
  notifications.py   Sent via on_commit(robust=True), never blocking the reply
services/          Eight offerings in two buckets — 8 of the 39 routes
films/             The catalogue — 9 of the 39 routes
  models.py          Movie on three INDEPENDENT axes; MovieStill
  views.py           One ViewSet behind nine routes; ordering_fields is closed
  management/commands/seed_catalogue.py
pages/             The route resolver — 19 of the 39 routes
  models.py          One flat Page table; proxies split the admin by kind
  views.py           GET /api/pages/?path=… — a query param, not a capture
  management/commands/seed_pages.py
chrome/            The two frozen payloads: /api/navigation/ and /api/footer/
  models.py          Eleven small tables; SiteSettings is a pk=1 singleton
  serializers.py     The contract — every key here is consumed by a shipped component
  signals.py         Bumps SiteSettings.version, which backs the ETag
  management/commands/seed_chrome.py
templates/email/   Notification bodies (M6)
docs/BACKEND_PLAN.md   The full implementation plan and its decisions
manage.py
requirements.txt   Production dependencies, pinned
requirements-dev.txt   `-r requirements.txt` plus dev-only tools, pinned
Dockerfile         The production image: gunicorn, non-root, static baked in
gunicorn.conf.py   Server settings, each overridable from the environment
docker/           Container entrypoint (runs migrate) and health check
docker-compose.yml  PostgreSQL, and the API on gunicorn
.env.example       Template listing every variable the project reads
```

Domain apps (films, productions, press, …) go in the project root alongside
`core/` and register themselves in two places: `LOCAL_APPS` in
`config/settings.py`, and `api_urlpatterns` in `config/urls.py`.

```bash
python manage.py startapp films
```

**Give every new app an `app_name` in its `urls.py`**, even one with no
endpoints yet. `config/urls.py` mounts the API under a namespace and every
`reverse()` in the project is namespaced (`"api:core:health"`), so an app
without one breaks `reverse()` for its own views — and only at call time.

### Serving uploaded media

Django serves `/media/` only while `DEBUG` is on. In production the reverse
proxy does it, on the API host:

```nginx
location /media/ {
    alias /srv/cryptid/media/;   # must match DJANGO_MEDIA_ROOT
    expires 30d;
    add_header Cache-Control "public";
}
```

Assets degrade rather than break if that is misconfigured: an `Asset` with no
uploaded file serializes `src_fallback` verbatim — the path the frontend
already serves from its own `public/` directory — so the site falls back to
the shipped placeholder instead of rendering a broken image.

## Configuration

Every environment-dependent value is read from `.env` via
[django-environ](https://django-environ.readthedocs.io/). `.env` is
git-ignored; `.env.example` is committed and documents each variable — **add
any new variable to it** so the next person knows it exists.

The ones you are most likely to touch:

| Variable | Notes |
|---|---|
| `DJANGO_SECRET_KEY` | Required, no default. Use a distinct value per environment. |
| `DJANGO_DEBUG` | `True` locally, never in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated; must list every hostname the API is served on. |
| `DJANGO_CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins, scheme included, no trailing slash. |
| `DJANGO_DATABASE_URL` | Required, no default. `postgres://user:password@host:5432/dbname`. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT` | Read by `docker-compose.yml` to create the local database; must agree with `DJANGO_DATABASE_URL`. |

### Talking to the frontend

The two apps are separate origins, so the frontend origin must be named in
`DJANGO_CORS_ALLOWED_ORIGINS`. It defaults to the Vite dev server
(`http://localhost:5173`), which is why the backend's `.env` and the
frontend's `VITE_PORT` have to agree.

In development you can skip CORS altogether: leave `VITE_API_BASE_URL` empty
on the frontend and its dev server proxies `/api` through to Django, so the
browser only ever sees one origin.

### Authentication and CSRF

`REST_FRAMEWORK` defaults to `SessionAuthentication` with
`IsAuthenticatedOrReadOnly` — reads are open, writes need a login. DRF enforces
CSRF on unsafe methods for session-authenticated requests, so the frontend has
to send a token back.

Django only issues the `csrftoken` cookie for views that ask for it, which is
why `core.views.health` carries `@ensure_csrf_cookie`: the React app calls it
on startup, and from then on has a token for its `POST`/`PATCH`/`DELETE`
requests. `core/tests.py` pins that behaviour — if you remove the decorator,
those tests fail rather than the frontend silently breaking.

Session CSRF only reaches anonymous writes through `core.permissions.CsrfProtected`.
DRF's `SessionAuthentication` returns early for an anonymous request and never
calls its own `enforce_csrf()`, and `APIView.as_view()` is csrf_exempt — so a
public form POST would otherwise face no CSRF check at all.

How much of this survives deployment depends on where the frontend is served
from: see **Deploy topology** below. The contact form's primary protection is
the origin-independent signed token in `core/signing.py`, precisely so the
answer to that question cannot leave the write path unguarded.

## Deploy topology

**The API is deployed at `api.cryptidfilms.com`; the site is served from
`cryptidfilms.com`.** Cross-ORIGIN but same-SITE — they share a registrable
domain, which is the branch where session cookies still work. Recorded here
because several settings only make sense against it, and because it is the
assumption the contact form's protection is sized for.

What that requires, all driven from `.env`:

| Setting | Why |
|---|---|
| `DJANGO_COOKIE_DOMAIN=.cryptidfilms.com` | Without it the csrftoken cookie is host-scoped to the API. The browser still **sends** it, but JavaScript on the site cannot **read** it to echo in `X-CSRFToken` — the cookie looks right and every write fails. |
| `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` | Must name the real frontend origin. CORS is load-bearing in production; the Vite dev proxy only masks it locally. |
| `SameSite=Lax` (both cookies) | These are same-site requests, so Lax does not restrict them. `None` would weaken the protection for nothing. |
| `DJANGO_NUM_PROXIES` | The real hop count. See below. |

`/media/` is served by the reverse proxy on the API host — Django only serves
it while `DEBUG` is on.

**If the frontend moves to a different registrable domain** (a Vercel or
Netlify default domain, say) the requests become cross-SITE, the cookie domain
stops helping, and session auth is unavailable from the browser. The delta is
small and deliberate: drop `DJANGO_COOKIE_DOMAIN`, drop `CsrfProtected` from
the contact POSTs, and the signed submission token in `core/signing.py`
carries the protection alone — it is origin-independent for exactly this
reason. Nothing else moves, because the public API is anonymous and read-only
apart from one POST, and `/admin/` is same-origin on the API host either way.

There is deliberately **no runtime feature flag** for this. A toggle on a
security primitive is indecision, and it doubles the test matrix.

### Rate limiting depends on `DJANGO_NUM_PROXIES`

Left unset, `api_settings.NUM_PROXIES` is `None` and DRF trusts the whole
`X-Forwarded-For` header verbatim — one forged header per request mints a
fresh throttle bucket and defeats the limit entirely. It is set explicitly and
pinned by a test that sends a forged header and asserts the limit still fires.

Set it to the real number of proxies: `0` for direct gunicorn, `1` behind one
nginx. **It is wrong the moment the hop count changes**, so it lives next to
the nginx config in your deployment notes, not only here.

## The chrome contract

`/api/navigation/` and `/api/footer/` are not free-form. Their exact shapes are
already consumed by components that are built and approved, so a renamed key is
a visible break on the site rather than a refactor.

`core/fixtures/chrome_contract.json` is a snapshot of the frontend's own
`src/data/navigation.js` and `src/data/footer.js`, and `chrome/tests.py`
asserts both live payloads against it by deep equality — with exactly two
documented exceptions:

1. **Image `src`** is replaced by a sentinel before comparison, then asserted
   separately. It legitimately changes from `/logo-placeholder.svg` to an
   absolute URL once a file is uploaded.
2. **The footer's additive `brand` key** is popped, then asserted equal to the
   navigation fixture's `brand`. It is duplicated on purpose so the footer does
   not depend on the navigation request having resolved.

Everything else is strict equality: the absent `featured`, the omitted `badge`,
the nested `promo.link`, the plain-string address array.

**What this proves and what it does not.** It proves the BACKEND still emits the
captured shape. It cannot prove the frontend still consumes it — the two repos
have separate CI. When the contract changes on purpose, re-dump and re-commit:

```bash
cd ../cryptid-films-fe
node scripts/dump-chrome-contract.mjs > ../cryptid-films-be/core/fixtures/chrome_contract.json
```

### Seeding

```bash
python manage.py seed_chrome
```

Idempotent, via `update_or_create` on natural keys — M3 runs it a second time
to attach Page foreign keys, so a re-run must not duplicate rows. It reads the
same fixture the gate asserts against, so the seed and the test cannot drift.

Assets are seeded with `src_fallback` set to the literal path the frontend
already serves and no file uploaded, which is what makes the payload exact on
day one.

### Editing navigation

Stock Django admin, no extra packages. That means editing a nav *link* is a
two-level drill: open the Nav item to reach its groups, then open the Nav group
to reach its links. Nested inlines are not something stock admin does, and the
plan declined a third-party package for it.

## Routes and who owns them

39 routes, each owned by exactly one endpoint. Nothing falls through and
nothing is counted twice.

| Count | Owner | Endpoint | Status |
|---|---|---|---|
| 19 | `pages` | `GET /api/pages/?path=…` | **live** |
| 9 | `films` | `GET /api/movies/` | **live** |
| 8 | `services` | `GET /api/services/` | **live** |
| 2 | `contact` | `GET /api/contact/desks/` | **live** |

All 39 are walked by `core/tests_routes.py`, which is the coverage claim: a
route added to the frontend with no owning endpoint fails that test.

### The page resolver takes a query parameter, not a path segment

`GET /api/pages/?path=/legal/privacy`, never `/api/pages/legal/privacy/`.
Three reasons, and the first is the one that would have hurt:

1. Home would have to be `/api/pages//`. nginx ships `merge_slashes on` by
   default and rewrites that to `/api/pages/`, which a capture regex does not
   match — so home would work through Vite's dev proxy (which does not merge
   slashes), pass every local and CI test, and 404 **only on the deployed
   box**.
2. Swagger percent-encodes the slashes inside a path parameter, so the
   endpoint would be undemonstrable in its own docs.
3. The trailing-slash question stops mattering.

### Route ordering is load-bearing on the frontend

The eight reserved segments under `/movies` — `features`, `shorts`,
`documentaries`, `series`, `now-showing`, `in-production`, `development`,
`archive` — are filtered VIEWS of the catalogue, not film slugs. They are
declared before `/movies/:slug` in `src/routes.jsx`, and
`/services/facilities` before `/services/:slug`.

The backend enforces the same reservation from the other side:
`Page.clean()` rejects a page at any of those paths, and rejects one whose
slug collides with an existing film.

### Links are hybrid: a page FK plus an override

Nav and footer links carry a nullable `page` foreign key *and* an
`href_override` string; the serializer emits `href_override or page.path`.
`seed_chrome` attaches the FK wherever a Page owns that path and **clears the
override**, so the href genuinely derives from the page — renaming a page in
the admin moves every link pointing at it. Links to routes no Page owns
(`/movies/features` belongs to films) keep their literal href.

The four legal links keep their `label_override`: the Pages are titled
"Privacy Policy" and "Terms of Service" while the footer shows "Privacy" and
"Terms". Deriving the label from `page.title` would fail the M2 equality gate.

### /services/facilities is an alias, not a redirect

The menu and footer point Facilities at `/about/facilities`; only the services
featured card uses `/services/facilities`. The alias row serves identical
content with a `canonical_path` field. Not a 301: a credentialed cross-origin
redirect needs CORS headers on both hops and makes `response.url` the only way
the client learns where the content really lives.

## The film catalogue is three independent axes

The eight segments under `/movies` are **two axes plus an unfiltered view**,
not one status enum:

| Route | Query | Axis |
|---|---|---|
| `/movies/features` `shorts` `documentaries` `series` | `?film_format=…` | format |
| `/movies/development` `in-production` | `?stage=…` | production lifecycle |
| `/movies/now-showing` | `?now_showing=true` | distribution |
| `/movies/archive` | *no filter*, `?ordering=-release_year` | — |
| `/movies` | *no filter* | — |

A single enum cannot express **"shooting the next one while the last is still
in cinemas"** — `in_production` and `now_showing` would be mutually exclusive
values of one field. For a working studio that is the normal case. The seed
data includes exactly such a film and a test asserts it appears under *both*
routes; that test fails the moment anyone collapses the axes.

`/movies/archive` is not a field and not a filter. It is the unfiltered
queryset ordered by year — the navigation calls `/movies` "Everything we have
made" and `/movies/archive` "Everything since 2014", which is the same set.

### `?film_format=`, not `?format=`

DRF reserves `format` as its content-negotiation override
(`URL_FORMAT_OVERRIDE`), so `?format=feature` is read as a request for a
renderer named "feature" and **404s before the view runs** —
`/api/schema/?format=json` and the browsable API both depend on that. The
filter is renamed rather than the framework reconfigured. The *response* field
is still `format`; only the query parameter moves.

### Ordering is an explicit allowlist

`ordering_fields = ["release_year", "title", "position"]`. Left unset, the
project's global `OrderingFilter` exposes **every serializer field** as a
public sort key, including unindexed text columns — a cheap way for an
anonymous query string to make the database work hard.

### This is the one paginated endpoint

`GET /api/movies/` returns `{count, results}`. Every other endpoint in this
project returns a flat object deliberately, so the frontend unwraps
`.results` at this call site and nowhere else.

### The mega-menu card tracks the catalogue

`NavFeature` links to a `Movie`, and derives its eyebrow, title, meta line,
href and image from it — change a film's production stage and the menu
follows. Each field still has an override, which is how the services card
promotes a facility rather than a film. The M2 contract gate passes unchanged
with the card derived, which is what proves derivation emits exactly the
strings the shipped component already consumes.

## The homepage is one request

`GET /api/home/` returns the whole landing page:

```json
{ "hero": [ …slides… ], "rails": [ { "id": "now-showing", "title": "…", "films": [ … ] } ] }
```

One call, not one per row. The hero and every rail read the *same* catalogue,
so a homepage that fetched per row would spend its first second rendering
empty boxes for data the server already had in hand. It costs **8 queries** —
one for the hero, one for the rail list, one per rail — and that number does
not move when the catalogue grows.

### A backdrop is not a poster

`Movie` carries both. The poster is card art, roughly **2:3** — the proportions
of a printed one-sheet — shown in grids and rails. The backdrop is a **wide**
still for the full-bleed hero, roughly 21:9. They are separate fields rather
than one image used twice because cropping a portrait card to the hero's
letterbox throws away more than two-thirds of its height and puts the
subject's head outside the frame. The gap between the two shapes is what
makes the separate field load-bearing, and 2:3 widens it.

`backdrop` falls back to the poster when nobody has uploaded a wide still, so
promoting a film to the hero never renders a hole — a test pins the fallback,
and another pins that the two really are different images when both exist.

### Two orders, independently controlled

`position` orders the catalogue. `hero_position` orders the reel. They are
separate so an editor can lead the homepage with the newest film without
reshuffling `/movies`. A film joins the reel with the `is_hero` checkbox;
unpublishing it removes it from both.

### Rails are records, not a hardcoded list

`HomeRail` lets the studio reorder the homepage, retitle a row or retire one
for a season without a deploy. The **source is a fixed enum, not a free-form
query**: every value maps to a filter the catalogue already supports and one
of the eight `/movies/*` routes already exposes, so a rail can never show a
set the site has no page to link to. A test asserts the `documentaries` rail
and `?film_format=documentary` return the same slugs — if `see all` ever led
somewhere narrower than the row, it fails.

| Field | What it does |
|---|---|
| `key` | stable id the frontend uses for its React key |
| `source` | one of now_showing · in_production · development · the four formats · latest |
| `limit` | how many films before the "see all" tile |
| `href` | where "see all" goes |
| `position` | row order |
| `is_published` | retire a row without deleting it |

An empty row renders nothing at all rather than a titled empty strip, so a
seasonal rail whose films all went unpublished simply disappears.

## The CMS

`/admin/` is the CMS. It is Django's admin, rebranded and regrouped — not the
stock one, and not a separate application.

**Why extend rather than replace.** The 481 lines of `*/admin.py` in this
project already handle permissions, CSRF, inline formsets, file uploads,
changelist filtering and search. A bespoke CMS would mean rebuilding all of
that as write endpoints plus a frontend, and the public API is deliberately
**read-only** — every viewset is a `ReadOnlyModelViewSet`. Nothing in this
CMS adds a write endpoint, so the API's threat surface is unchanged.

### How the branding is installed

`core/admin_site.py` defines `CryptidAdminSite`, and `CryptidAdminConfig` in
the same module is listed in `INSTALLED_APPS` **instead of**
`django.contrib.admin`. Because every `@admin.register(...)` in the project
registers against `admin.site`, swapping the site class rebrands and regroups
the entire CMS without touching a single `ModelAdmin`.

The config lives beside the site rather than in `core/apps.py`: Django scans
`<app>.apps` for an app's own default config, and two `AppConfig` classes in
that module is a hard error.

### The dashboard is grouped by job, not by app

Django groups the index by app label, which is a fact about the codebase.
"chrome", "films" and "pages" mean nothing to someone who wants to change the
homepage. `SECTIONS` regroups the same models under headings an editor
already has words for — Films, Pages & services, Media, Navigation & footer,
Enquiries, Accounts.

It is built **from** `get_app_list()`, so a model the signed-in user cannot
see never appears. A model missing from `SECTIONS` falls into "Everything
else" rather than vanishing, and a test asserts every registered model
reaches the page — registering a model and forgetting to place it must never
hide the only UI that edits it.

**"Waiting on you"** lists unpublished pages, films and offerings, plus
unread enquiries. The panel is absent, not empty, when there is nothing: an
always-present "0 items" box trains people to ignore the one place that
matters.

### Editing

| | |
|---|---|
| Markdown toolbar | `body` fields only, via `MarkdownBodyMixin`. Not `formfield_overrides` on `TextField`, which would catch synopses and internal notes and imply they are Markdown when the frontend renders them as plain text. |
| View on site | Absolute, built from `DJANGO_SITE_BASE_URL`. Django's default assumes the public page is a path on this host; in production the CMS and the site are different origins, so a bare path would point at the API. |
| Asset "used by" | Walks `_meta.get_fields(include_hidden=True)`. Every FK to `Asset` sets `related_name="+"`, so there is no reverse accessor — but hidden relations are still reported, which means a new FK added later is covered without editing the method. |

There is **no preview flow**. The draft/live split (`is_published`) is clean,
so one can be added later without re-modelling, but today an editor publishes
and uses "View on site".

### Authentication

Django's own, unmodified: session login at `/admin/login/`, `logout`, and
`password_change`. One staff role — anyone who can sign in can edit
everything. There is no 2FA, no self-service password reset and no lockout.

**Create the first account** with `manage.py createsuperuser`. Further
accounts are added in the CMS under Accounts.

> Adding roles later is additive. Groups and per-model permissions already
> exist in Django; splitting editor from administrator needs a Group and
> tests proving an editor is actually blocked, not a change to these models.

### Styling

`static/admin/cms.css` overrides the admin's CSS custom properties rather
than fighting its rules, using the same palette as the public site. The
widget template lives in `core/templates/`, **not** the project `templates/`
dir: form widgets are rendered by a standalone form renderer with `APP_DIRS`
that does not read `TEMPLATES["DIRS"]`.

To look at the CMS without signing in:

```bash
python manage.py test core.tests_preview --tag=preview
# writes static/admin/_preview.html, then open
# http://127.0.0.1:8000/static/admin/_preview.html
```

## One command before you push

```bash
python check.py
```

Four checks, in order, exactly what CI runs:

1. `manage.py check --deploy`
2. `makemigrations --check --dry-run` — a model changed without a migration
3. `manage.py test` — including the 39-route walk
4. `spectacular --validate --fail-on-warn` — **the authoritative schema gate**

Step 4 is authoritative; the equivalent unit test is its fast inner loop. Both
run the same command, so the gate is not silently claimed twice.

## The contact form, and why it has four protections

`/api/contact/enquiry/` and `/api/contact/press/` are the only write surface on
the site, and they are anonymous. Each protection covers a different failure:

| Protection | Covers |
|---|---|
| `CsrfProtected` | a cross-site form POST, while cookies are available |
| Signed submission token | the same attack where cookies are **not** available — it is origin-independent, so the write path stays defensible even if the frontend moves to a different registrable domain |
| `5/hour` scoped throttle | volume. Keyed on `REMOTE_ADDR`, which is only trustworthy because `NUM_PROXIES` is set |
| Honeypot + timing | scripted submissions |

**The token is minted by `GET /api/contact/desks/`, not by `/api/navigation/`.**
The navigation endpoint carries an ETag, and a 304 returns no body — a client
replaying its cached payload would hold a stale token and every revalidated
page load would 400 the form. The desks endpoint is `no-store` for that reason.

**Spam is accepted with 201, never rejected with 400.** A filled honeypot or a
sub-two-second completion is stored with `status="spam"` and sends no mail. A
400 would tell a bot exactly which field to leave blank next time; a silent 201
tells it nothing and costs one row an editor filters out.

**Notification is deferred and non-blocking:**

```python
with transaction.atomic():
    submission = Submission.objects.create(...)
    transaction.on_commit(partial(notify, submission.pk), robust=True)
```

All three parts are load-bearing. Without `atomic()`, `on_commit` runs the
callback **immediately and synchronously** — there is no `ATOMIC_REQUESTS` on
this project. Without `robust=True`, a raising callback is re-raised after
commit and 500s the submitter on a row that is already saved: stored, told it
failed, and likely to resubmit.

Raw IP addresses are never stored — only a `SECRET_KEY`-salted SHA-256.

## Keeping the frontend fallback in step

The backend gates its payloads against `core/fixtures/chrome_contract.json`,
but that only proves the backend still **emits** the captured shape. It cannot
prove the frontend still **consumes** it — separate repos, separate CI.

The other half lives in the frontend:

```bash
npm run sync:chrome && git diff --exit-code src/data/navigation.js src/data/footer.js
```

That regenerates `src/data/navigation.js` and `footer.js` from a running API
and fails if the committed copy has drifted.

## Verified and rejected

Two settings that look missing and are not. Both are pinned by tests in
`core/tests_foundations.py` so they are not re-added later:

- **`MEDIA_URL` does not need a leading slash.** It already resolves to
  `/media/` — Django routes it through `_add_script_prefix`. Hardcoding the
  slash would break a deploy under a `SCRIPT_NAME` subpath.
- **`DEFAULT_AUTO_FIELD` does not need setting.** It is already
  `django.db.models.BigAutoField`; that has been the default since Django 3.2.

## The schema gate

Two checks, and it matters which is which:

- `core/tests.py::test_schema_generates_without_warnings` is the **fast inner
  loop** — it runs `spectacular --validate --fail-on-warn` in-process on every
  `manage.py test`.
- The same command in the M7 check script is **authoritative** for CI.

The test asserts no `CommandError`, because `SchemaGenerationError` and
`SchemaValidationError` both subclass it. An earlier version called
`validate_schema()` directly and asserted nothing about warnings — an endpoint
drf-spectacular could not describe would have passed. The current gate was
proven falsifiable by adding an un-annotated view, watching it fail, and
reverting.

## Database

PostgreSQL is the database in development and production, selected by
`DJANGO_DATABASE_URL`. Connections are kept open for 60 seconds
(`CONN_MAX_AGE`) with health checks, so a request does not pay for a fresh
connection each time.

Locally it runs from `docker-compose.yml`:

```bash
docker compose up -d --wait db   # start (data lives in the pgdata volume)
docker compose down              # stop; data survives
docker compose down -v           # stop and DELETE the data
docker compose exec db psql -U cryptid cryptid_films   # a psql prompt
```

The port is bound to `127.0.0.1` only. The test runner creates and drops its
own `test_cryptid_films` database, so tests never touch your data — but the
container must be running.

There is no SQLite fallback: without `DJANGO_DATABASE_URL` the project
refuses to start, and with the container stopped every request fails with a
connection error. That is deliberate — it can never quietly serve an empty
database.

Data lives in the named Docker volume `pgdata` (mounted at
`/var/lib/postgresql` in the container), so it survives `docker compose down`,
container rebuilds, image upgrades and reboots. Only `docker compose down -v`
or `docker volume rm` deletes it.

When deploying:

- Back the database up on a schedule with `pg_dump`, e.g.
  `docker compose exec db pg_dump -U cryptid -Fc cryptid_films > backup.dump`
  (restore with `pg_restore`). It is consistent against a live database.
- **Snapshot `MEDIA_ROOT` in the same operation.** Uploaded images live on
  disk while the rows that reference them live in the database, so a backup
  of one without the other restores to broken images or orphaned files. Point
  `DJANGO_MEDIA_ROOT` at persistent storage outside the deployment directory
  for the same reason the database file is.

## Running in Docker

The API runs in a container on gunicorn, next to PostgreSQL:

```bash
docker compose up -d --wait --build    # build, then start db + web
docker compose logs -f web             # follow the API's logs
docker compose exec web python manage.py createsuperuser
docker compose down                    # stop (data and media are kept)
```

It listens on `127.0.0.1:8000`, the same address as `runserver`, so the
frontend's Vite proxy works unchanged. Only one of the two can hold the port:
stop `runserver` first, or start the container on another port with
`WEB_PORT=8001 docker compose up -d --wait`.

**For day-to-day coding, keep using `runserver`** against the Postgres
container (`docker compose up -d --wait db`): it reloads on save and supports
`breakpoint()`. Use the container to check that something works the way
production will run it.

What the image does:

- **gunicorn**, 3 sync workers, 30-second timeout, logs to stdout. Tune with
  `GUNICORN_WORKERS`, `GUNICORN_TIMEOUT` and `GUNICORN_LOG_LEVEL` — no rebuild.
- **Static files** (admin CSS, Swagger UI) are collected at build time and
  served by WhiteNoise, hashed, compressed and cached for a year. Gunicorn has
  no static handling of its own.
- **Migrations run on start** (`docker/entrypoint.sh`). Set
  `DJANGO_MIGRATE_ON_START=false` once several containers share the database
  and migrations become a separate deploy step.
- **Runs as an unprivileged `app` user** and ships no dev tools.
- **Health check** hits `/api/health/`, which also checks the database.

Settings come from the same `.env` as `runserver`. Compose overrides only the
database host (`db`, the service name, instead of `127.0.0.1`) and the media
and cache paths inside the image. Uploaded media is a bind mount of `./media`,
so the host and the container see the same files; throttle state lives in the
`cache` volume.

Running the merge gate inside a container needs the frontend repo mounted,
because two asset tests read the logo the site ships from
`../cryptid-films-fe`:

```bash
MSYS_NO_PATHCONV=1 docker compose run --rm   -v "$(cd ../cryptid-films-fe && pwd -W):/cryptid-films-fe:ro" web python check.py
```

(`MSYS_NO_PATHCONV=1` stops Git Bash rewriting the container path; drop it
and `pwd -W` → `pwd` on macOS or Linux.) Running `check.py` on the host, as
usual, needs none of this.

## Commands

```bash
python manage.py runserver            # Development server
python manage.py test                 # Run the test suite
python manage.py makemigrations       # After changing models
python manage.py migrate              # Apply migrations
python manage.py check --deploy       # Production readiness check
python manage.py collectstatic        # Before deploying — includes Swagger UI assets

# Write the OpenAPI schema to a file, failing on anything it can't describe
python manage.py spectacular --validate --fail-on-warn --file schema.yaml
```

Dependencies are split in two pinned files. `requirements.txt` is what the
production image installs; `requirements-dev.txt` starts with
`-r requirements.txt` and adds tools only a developer needs (django-extensions,
ipython, ruff). `django_extensions` is registered in `INSTALLED_APPS` only when
it is installed, so the image runs without it.

After installing or upgrading a package, add its pin to the right file by hand
(`pip freeze | grep -i <name>` prints it). Pin its new sub-dependencies too —
`pip freeze` lists everything, so compare it against both files. Then rebuild
the image: `docker compose build web`.

## Deployment checklist

1. `DJANGO_DEBUG=False`, and a fresh `DJANGO_SECRET_KEY`.
2. Real hostnames in `DJANGO_ALLOWED_HOSTS`; the live frontend origin in
   `DJANGO_CORS_ALLOWED_ORIGINS`.
3. `DJANGO_DATABASE_URL` pointing at the production PostgreSQL, with `pg_dump` backups configured.
4. Build the image (`docker compose build web`). `collectstatic` runs inside
   the build and the entrypoint runs `migrate` on start.
5. `python manage.py check --deploy` clean.
6. Put a reverse proxy (nginx or Caddy) in front of the gunicorn container: it
   terminates TLS, serves `/media/` from the media volume, and buffers slow
   clients. Then set `DJANGO_NUM_PROXIES=1` and `GUNICORN_FORWARDED_ALLOW_IPS`
   to the proxy's address. `runserver` is not for production.

With `DEBUG` off, the settings turn on HTTPS redirects, HSTS and secure
cookies — so terminate TLS at the proxy before you flip it.

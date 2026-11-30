# Cryptid Films — Backend Implementation Plan

> Produced 2026-11-03.
>
> **Progress:** M0–M7 built and verified (2026-11-03). The plan is complete.
> Note: M0's task 1 assumed a same-origin reverse proxy; that was overridden by
> *Confirmed decisions* below and built as the same-site branch instead.

## Confirmed decisions (answered 2026-11-03)

These override the corresponding entries in *Open questions* at the foot of this document.

**1. There IS a non-developer editor.** The eleven chrome tables and the `pages` table are
justified — they are not over-built. Two consequences, both now IN scope rather than deferred:

- An `Editors` auth Group with scoped model permissions ships in M3. Handing a non-developer
  stock superuser access was only acceptable while "developer-only" was still possible.
- The rich-text question is live (see *Still open*, below).

**2. Deploy topology: the API is at `api.cryptidfilms.com`.** This REPLACES the same-origin
reverse-proxy assumption M0 was going to record. It is cross-ORIGIN but same-SITE (shared
registrable domain `cryptidfilms.com`), which is the branch where session cookies still work —
but only with settings the plan had not committed to:

- `CORS_ALLOWED_ORIGINS` must name the real frontend origin; `CORS_ALLOW_CREDENTIALS` stays True.
- `CSRF_TRUSTED_ORIGINS` must name it too, for the admin and any session-authenticated write.
- `CSRF_COOKIE_DOMAIN = '.cryptidfilms.com'` and `SESSION_COOKIE_DOMAIN` likewise. Without the
  cookie domain the token is host-scoped to the API and JavaScript on the site cannot READ it to
  echo in `X-CSRFToken` — the cookie would be sent, but the header could never be set.
- `SESSION_COOKIE_SAMESITE` / `CSRF_COOKIE_SAMESITE` stay `Lax`: these are same-site requests.
- The frontend's `VITE_API_BASE_URL` becomes the absolute API URL, so the Vite dev proxy no
  longer masks CORS. CORS becomes load-bearing in production, not merely configured.
- `/media/` is served from the API host, so M1's reverse-proxy rule belongs to that host.
- The signed submission token was already designed origin-independent, so M6's protection holds
  unchanged. It is the load-bearing protection; `CsrfProtected` is now defence in depth.

**3. Contact submissions: the admin changelist is enough at launch.** M6 ships on the console
email backend. SMTP credentials and the four desk routing addresses are an ops task afterwards,
not a milestone blocker.

**4. Frontend domain: not yet decided.** M0 builds for the SAME-SITE case — frontend on
`cryptidfilms.com`, API on `api.cryptidfilms.com` — because that is the branch that can be walked
back cheaply. The cross-site branch is a settings delta, not a redesign, and M0's README section
documents it explicitly:

- Same-site (built): cookie domains set, `CsrfProtected` active, session auth usable.
- Cross-site (documented): drop the cookie domains, drop `CsrfProtected` from the contact POST,
  and the signed submission token becomes the sole protection. Nothing else moves, because the
  public API is anonymous and read-only apart from one POST, and `/admin/` is served from the API
  host where it is same-origin regardless.

The branch must be settled before the first real deploy, not before M0.

**5. Page bodies: Markdown, with a toolbar widget in the admin.** No HTML is ever stored, so no
server-side sanitiser enters the lockfile — which matters, because a sanitiser is security-critical
and would have to be trusted to have a Python 3.14 wheel.

- Backend: `Page.body` and `ServiceOffering.body` stay `TextField`. The admin gets a toolbar
  (bold / link / list / heading) from a vendored EasyMDE static asset — a static file in the app,
  NOT a Python package, so `requirements.txt` is unchanged by this decision.
- Frontend: this DOES add one npm dependency — `react-markdown`, which renders Markdown with raw
  HTML disabled by default. Named here rather than discovered during M3, alongside the
  `react-router-dom` and test-runner dependencies the plan already lists.
- Trade-off accepted: an editor cannot embed arbitrary HTML or an image mid-paragraph. Images in
  page bodies are already in *Deferred*; if that becomes a real need, it is a hero/gallery field
  on `Page`, not a change to how the body is stored.

## Approach

Normalised chrome tables and a real film catalogue behind the two frozen payloads — /api/navigation/ and /api/footer/ go live in M2 with zero relational columns so they cannot be blocked by later apps, gated by a two-exception equality test against the shipped modules, with every one of the 39 real routes mapped to a named owning endpoint or an explicit deferral.

## Apps

### `core (existing — extended, no new tables)`

Keeps /api/health/ byte-identical (GET-only; core/tests.py:145-155 pins POST at 405, so nothing is added to that view, and it remains a CSRF seed alongside /api/navigation/). Gains the abstract bases every app inherits, the JSON error contract api.js depends on, the CSRF permission class that makes anonymous writes actually safe, and the signed submission token.

- TimeStampedModel (abstract) — created_at, updated_at
- OrderedModel (abstract) — position PositiveSmallIntegerField(default=0, db_index=True), Meta.ordering = ['position', 'pk']. NEVER serialized: no field in either frozen payload carries a position, so authored order must live in a column the client never sees.
- PublishableModel (abstract) — is_published BooleanField(default=True), published_at; PublishedQuerySet.live() is what every public view calls. Inherited by Page, Movie and ServiceOffering; deliberately NOT by the chrome models (see risks).
- core/permissions.py: CsrfProtected — a DRF BasePermission whose has_permission calls SessionAuthentication().enforce_csrf(request) on unsafe methods and raises DRF PermissionDenied, so the 403 renders through JSONRenderer. Required because APIView.as_view() is csrf_exempt (rest_framework/views.py:149) and SessionAuthentication.authenticate returns None for an anonymous request before it ever reaches enforce_csrf.
- core/exceptions.py: json_exception_handler (DRF), plus handler404/handler500 in config/urls.py AND a catch-all `re_path(r'^api/.*$', api_not_found)` appended after the api include. The catch-all resolves to a real view, so unmatched /api/ URLs are JSON under DEBUG=True as well — handler404 alone is bypassed entirely while DEBUG is on.
- core/signing.py: issue_submission_token() / verify_submission_token() over django.core.signing.TimestampSigner. Origin-independent, so it protects the contact POST in every deploy topology including the fully cross-site one; carries the issue timestamp the sub-two-second completion check reads.
- core/serializers.py: a FieldSubset mixin, and a ContextMixin guaranteeing `request` reaches every serializer so build_absolute_uri always works.

### `assets`

One media table behind every image the API emits. FileField, not ImageField — ImageField validates uploads through Pillow, which cannot open SVG, and all three shipped assets (public/logo-placeholder.svg, placeholder-poster.svg, favicon.svg) are SVG.

- Asset — file (FileField, upload_to='assets/%Y/%m/', null=True, blank=True), src_fallback (CharField, blank — the literal frontend-served path such as '/logo-placeholder.svg', so the M2 gate is exact before anything is uploaded), kind (raster|vector), alt (CharField, blank=True, default='', NOT NULL — React drops a null alt attribute from the DOM entirely, and both shipped featured images use alt: ''), width (PositiveSmallInteger, null), height (PositiveSmallInteger, null), title, credit, created_at.
- An explicit extension + content-type validator, because FileField ships none: svg, png, jpg, jpeg, webp, avif. Raster uploads get width/height auto-filled by Pillow on save; vector uploads require the editor to type them, since Header.jsx:94-95 passes brand.logo.width/height straight to <img>.
- TWO serializer variants, not one. AssetSerializer emits {src, alt, width, height} — brand.logo, movie posters, page heroes. AssetRefSerializer emits exactly {src, alt} — NavFeature.image only, matching navigation.js:110-113 where MegaPanel.jsx:115-116 hardcodes the dimensions. src = request.build_absolute_uri(file.url) when a file exists, else src_fallback verbatim.

### `chrome`

The two frozen payloads, from editable rows, at exactly three nav levels because MegaPanel.jsx and MobileMenu.jsx physically cannot render a fourth. SHIPS IN M2 WITH NO RELATIONAL COLUMNS — every link carries href_override only; the nullable page/movie FKs arrive as AddField migrations in M3 and M4.

- SiteSettings (singleton, pk=1) — brand_name, brand_suffix, brand_href (default '/'), brand_logo (FK Asset), cta_label, cta_href, promo_eyebrow, promo_title, promo_link_label, promo_link_href, social_title (default 'Follow'), studio_name, studio_blurb, studio_email, studio_phone (blank=False — Footer.jsx:88 calls .replace() on it and a null kills the whole footer subtree), version (PositiveInteger). version is bumped by a post_save receiver connected PER SENDER to the other ten models and NEVER to SiteSettings itself, and the bump is `SiteSettings.objects.filter(pk=1).update(version=F('version') + 1)` — a queryset update emits no signal, so the recursion the draft would have hit cannot occur.
- StudioAddressLine — settings (FK), position, text. clean() rejects duplicates within a settings row because Footer.jsx:78 uses the line string itself as the React key. Serializes as a flat list of PLAIN STRINGS: studio.address = ['Jhamsikhel, Lalitpur', 'Kathmandu 44600, Nepal'].
- NavItem — slug (SlugField, unique, serialized as `id`), label, href_override, description, position, page (FK pages.Page, null — ADDED IN M3)
- NavGroup — item (FK, related_name='groups'), key (SlugField, serialized as `id`), title, position; unique_together ('item','key')
- NavLink — group (FK, related_name='links'), key, label, href_override, description, position, page (FK Page, null — ADDED IN M3); unique_together ('group','key'). label/href/description are authored PER PLACEMENT and never derived from the target: footer.js:45 labels /services/editorial 'Post-Production' while navigation.js:160 labels the same offering 'Editorial'.
- NavFeature — item (OneToOne; the ABSENCE of a row serializes featured: null, which is what MegaPanel.jsx:40 branches its 3-column vs 2-column grid on), eyebrow_override, title_override, meta_override, href_override, image (FK Asset, null, serialized through AssetRefSerializer as exactly {src, alt}), movie (FK films.Movie, null — ADDED IN M4; overrides win per field when present).
- FooterColumn — key (unique, serialized as `id`), title, position
- FooterLink — column (FK, related_name='links'), key, label, href_override, badge (CharField, blank — the key is OMITTED from the payload entirely when empty, matching the optional-key contract Footer.jsx:111 guards), position, page (FK Page, null — ADDED IN M3); unique_together ('column','key')
- SocialLink — key (unique, serialized as `id`), label, handle, url (URLField, SERIALIZED AS `href` via source='url' — Footer.jsx:131 reads item.href), icon (CharField, choices locked to exactly instagram|youtube|vimeo|letterboxd|linkedin|x; SocialIcon.jsx:62-63 is `if (!glyph) return null`, so a seventh platform silently renders a label with no glyph — this is a database constraint, not documentation), position
- LegalLink — key (unique), label_override, href_override, position, page (FK pages.Page, null=True, limit_choices_to={'kind':'legal'} — ADDED IN M3). NULLABLE, unlike the draft: M2 must be able to seed all four legal links before any Page exists. label = label_override or page.title, href = href_override or page.path. The four overrides ('Privacy','Terms','Cookies','Accessibility') are seeded in M2 and KEPT in M3, because the legal Pages are titled 'Privacy Policy' and 'Terms of Service' and bare derivation would fail the regression gate.
- FIELD-TO-PAYLOAD-KEY MAP (the actual contract, which the draft left for the gate to discover): slug|key → id · url → href · href_override or page.path → href · label_override or page.title → label · badge omitted when blank · featured absent → null · position never emitted.

### `pages`

One flat table covering 20 of the 39 routes: the home row, four section roots, four about singletons, four deferred-collection copy pages, four legal documents, two informational contact pages, and one alias. Flat, not a block spine — no PageBlock, no registry, no query-spec-in-JSONField.

- Page — parent (self FK, null), slug, path (CharField, unique, db_index — stored EXACTLY as the frontend emits it: leading slash, no trailing slash, '/' for home, e.g. '/movies/features', '/legal/privacy'), kind (home|section|collection|document|legal), title, intro, body (TextField, Markdown), hero (FK Asset, null), effective_date (DateField, null — the 'last updated' line legal documents need), seo_title, seo_description, alias_of (self FK, null), is_published, position, created_at, updated_at
- ADDRESSED BY QUERY PARAM, NOT PATH SEGMENT: GET /api/pages/?path=/legal/privacy. This replaces the draft's re_path capture and kills three defects at once — nginx's default merge_slashes rewrites '/api/pages//' to '/api/pages/' so the home route would 404 in production while passing every local test (Vite's proxy does not merge slashes); drf-spectacular renders the capture as one opaque string that Swagger's 'Try it out' percent-encodes into a 404; and the trailing-slash contract stops mattering.
- alias_of resolves the facilities duplication: /services/facilities is an alias row pointing at /about/facilities, and both return 200 with an identical payload plus canonical_path. Not a 301 — a credentialed cross-origin redirect needs CORS headers on both hops and makes response.url the only way the client learns the canonical path.
- Path/slug collision validation lives in clean(), with full_clean() called from save() — NOT a django.core.exceptions.ValidationError raised from save(), which DRF's handler does not convert and which would render as a 500 through the very JSON contract M0 establishes. Page.path's unique constraint carries the Page↔Page case at the DB level; clean() carries Page↔Movie in both directions.

### `films`

The one collection the frontend actually filters on — 9 of the 39 routes — and the source of the mega-menu's featured card.

- Movie — slug (unique), title, format (TextChoices feature|short|documentary|series — the format axis, 4 routes), production_stage (TextChoices development|in_production|completed — the lifecycle axis, 2 routes), is_now_showing (BooleanField, db_index — the distribution axis, 1 route, INDEPENDENT of stage so 'shooting the next one while the last is in cinemas' stays representable), release_year (PositiveSmallInteger, null, db_index), release_window (CharField, blank — the authored 'Winter 2027' string), logline, synopsis, poster (FK Asset, null), runtime_minutes (null), is_published, published_at, position, created_at
- /movies/archive is NOT a field and not a filter: it is the unfiltered queryset ordered -release_year. navigation.js:42 ('Everything we have made') and :100 ('Everything since 2014') describe the same set.
- The 'Feature · Winter 2027' meta line is composed in the serializer from get_format_display() + release_window, so an editor cannot drift it out of sync with the fields it summarises.
- MovieStill — movie (FK, related_name='stills'), asset (FK Asset), caption, position
- NO Credit and NO Person model — deferred together, deliberately (see decisions).

### `services`

8 of the 39 routes. Modelled now rather than deferred because the content already exists verbatim: navigation.js:122-181 carries all eight labels, all eight one-line descriptions and the two presentation buckets.

- ServiceBucket — key ('production' | 'post'), title, position. A model rather than a choices field because the mega-menu renders buckets as NavGroups and retitling one should not be a migration.
- ServiceOffering — slug, label, summary (the authored menu one-liner, e.g. 'Grading suite and mastering'), body (TextField, blank — ships EMPTY on all eight; no long-form service copy exists anywhere in the repo), bucket (FK), hero (FK Asset, null), is_published, position
- slug IS DERIVED FROM THE LAST SEGMENT OF THE NAV LINK'S href, NEVER FROM ITS id. navigation.js:126-131 is `{ id: 'full-service', … href: '/services/production' }`, so a literal id transcription (which the draft instructed) would produce /services/full-service — not one of the 39 routes — and the M5 FK backfill would then silently match nothing for that row. The eight slugs are exactly {production, line-production, cinematography, locations, editorial, colour, sound, vfx} and a test pins that set.
- No Facility model — one size string ('12,000 sq ft · Kathmandu') on one featured card is not a collection. /about/facilities is a Page; /services/facilities is its alias.

### `contact`

The four desks and the only write surface on the site. One app so the entire auth/CSRF/token/throttle/spam story is auditable in one place.

- ContactDesk — key (enquiry|press|submissions|visit), title, description, body, routing_email (EmailField), is_form (BooleanField), position. submissions and visit are is_form=False: 'Via accredited agents' is not an open window, and api.js sets Content-Type: application/json on every body so an upload is not expressible through the shipped transport at all.
- Submission — desk (TextChoices enquiry|press), name, email, organisation (blank), phone (blank), message, consent (BooleanField), project_type/budget_range/timeline (blank — enquiry only), outlet/request_type/title_of_interest/deadline (blank/null — press only), movie (FK films.Movie, null — 'title of interest' resolved against the catalogue rather than free text), status (new|read|replied|spam, default new), received_at, remote_ip_hash (salted hash, never a raw IP), user_agent. One table with a desk discriminator and two per-desk serializers: the forms share most fields and the studio wants one inbox with a filter.
- The honeypot and the signed submission token are write_only serializer fields, never columns.

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/health/` | AllowAny (explicit override already in core/views.py) | UNCHANGED — not touched. 200 {status, database} / 503, GET-only, @ensure_csrf_cookie. core/tests.py:145-155 pins POST at 405, so no method is added. Remains a CSRF seed; /api/navigation/ becomes a second one. No envelope. |
| `GET` | `/api/navigation/` | AllowAny, read-only. No envelope (asserted). | The frozen payload: a FLAT object with exactly {brand, cta, menu}. Bare APIView — not a generic with pagination_class=None, because a generic still attaches the global OrderingFilter and SearchFilter. The {count,next,previous,results} wrapper is structurally impossible, which matters because api.js:70 returns the body verbatim and Header.jsx would destructure undefined and crash on .map(). DECORATOR ORDER IS LOAD-BEARING AND PINNED: @method_decorator(ensure_csrf_cookie, name='dispatch') OUTERMOST, conditional ETag handling inside it — I drove both orderings and condition()-outermost returns `304 csrftoken=False` while ensure_csrf_cookie-outermost returns `304 csrftoken=True`. Sends Cache-Control: private, no-cache so the browser always revalidates (no-cache means revalidate, not don't-store) rather than reusing a heuristically-fresh copy for weeks and never reaching Django at all. ETag from SiteSettings.version. |
| `GET` | `/api/footer/` | AllowAny, read-only. No envelope (asserted). | The frozen payload PLUS one additive `brand` key: {brand, promo, columns, social, socialTitle, studio, legal}. Footer.jsx:1 imports brand from navigation.js today; a JS destructure ignores extra keys, so adding it breaks nothing and removes the cross-endpoint render dependency. EXPLICIT EMITTED SHAPES, because 'mirrors the render shape' was not true of two of them in the draft: promo = {eyebrow, title, link: {label, href}} (NESTED — Footer.jsx:31 reads promo.link.href); studio.address = a list of PLAIN STRINGS (Footer.jsx:78 maps to <span key={line}>); socialTitle is a bare top-level string; columns[].links[].badge is OMITTED when empty, never null; social[].href, not url. Same ensure_csrf_cookie-outermost + Cache-Control: private, no-cache + ETag treatment. |
| `GET` | `/api/pages/?path=/legal/privacy` | AllowAny, read-only. No envelope (asserted). | The universal route resolver, addressed by QUERY PARAM not path segment — this is what makes '/' expressible (?path=/), survives nginx's default merge_slashes, and lets Swagger's 'Try it out' actually exercise it. Returns {path, canonical_path, kind, title, intro, body, hero, effective_date, seo}. An alias row returns the canonical page's payload with canonical_path pointing elsewhere. Unknown, unpublished or missing path → 404 as JSON. Bare APIView. |
| `GET` | `/api/movies/` | AllowAny read via the global IsAuthenticatedOrReadOnly; ReadOnlyModelViewSet, so no write surface exists. PAGINATED at the global PAGE_SIZE 20 — the frontend unwraps .results at this call site and only this one. | One endpoint behind nine React routes. Facets are query params, not paths: ?format=feature\|short\|documentary\|series, ?stage=development\|in_production\|completed, ?now_showing=true, plus ?ordering= and ?search=. /movies/features is ?format=feature; /movies/archive is NO filter with ?ordering=-release_year. Three hand-rolled conditions in get_queryset() each declared via @extend_schema(parameters=[OpenApiParameter(enum=[...])]) — no django-filter for three params against a pip-freeze lockfile. ordering_fields is set EXPLICITLY to ['release_year','title','position']; left unset, the global OrderingFilter exposes every serializer field as a public sort key. |
| `GET` | `/api/movies/{slug}/` | AllowAny, read-only. No envelope. | Detail: full record, stills, absolute poster URL. Satisfies /movies/the-hollow-season and every other slug — the frontend enumerating one detail link is a content fact, not a schema limit. 404 as JSON. |
| `GET` | `/api/services/` | AllowAny, read-only. No envelope (asserted). | The eight published ServiceOfferings with their bucket, in authored order. ?bucket=production\|post. pagination_class = None EXPLICITLY — eight rows is a closed set the mega-menu reads whole, and inheriting the global PageNumberPagination would both hand the frontend an envelope to .map() over and silently truncate at 20. The draft reasoned about the envelope only for movies and left this one to inherit it. |
| `GET` | `/api/services/{slug}/` | AllowAny, read-only. No envelope. | One offering: label, summary, body, hero, bucket. Serves the eight /services/* child routes. |
| `GET` | `/api/contact/desks/` | AllowAny, read-only. No envelope (asserted). | The four ContactDesks with title, description, body, routing copy and is_form — serves /contact, /contact/submissions and /contact/visit. ALSO MINTS THE SIGNED SUBMISSION TOKEN consumed by the two POSTs, and therefore sends Cache-Control: no-store. The token was in /api/navigation/ in the draft, which collides with that endpoint's ETag: a 304 carries no body, so the client would replay a cached payload holding a stale token and every revalidated page load would 400 the form. pagination_class = None explicitly. |
| `POST` | `/api/contact/enquiry/` | permission_classes=[AllowAny, CsrfProtected] under the M0-recorded same-origin assumption. CsrfProtected calls SessionAuthentication().enforce_csrf() and raises DRF PermissionDenied (JSON 403) — necessary because APIView.as_view() is csrf_exempt and SessionAuthentication skips enforce_csrf for anonymous users, so a plain AllowAny POST has literally zero CSRF enforcement. throttle_classes=[ScopedRateThrottle], throttle_scope='contact', 5/hour, on a shared FileBasedCache with NUM_PROXIES set. | The primary conversion target — both the header CTA and the footer promo point here. Requires the signed submission token (origin-independent, so it protects this endpoint in EVERY deploy topology including the fully cross-site one); validates consent=True; runs a write_only honeypot; saves inside `with transaction.atomic():` and then `transaction.on_commit(partial(notify, submission), robust=True)`. robust=True is the actual protection — a non-robust callback is re-raised after commit, which 500s the submitter on a row that is already saved. 201 {status:'received', reference}. @extend_schema documents 201, 400 and 429 explicitly; all three bodies must be JSON because api.js parses before checking response.ok. |
| `POST` | `/api/contact/press/` | Identical stack: AllowAny + CsrfProtected + ScopedRateThrottle('contact') + mandatory signed token | Press desk: outlet, request_type=interview\|screener, optional movie slug resolved against the catalogue, deadline, message. Identical token, honeypot, atomic+on_commit(robust=True) notification and documented 201/400/429. |
| `GET` | `/api/schema/ · /api/docs/ · /api/redoc/` | SERVE_PERMISSIONS: AllowAny when DEBUG, IsAdminUser otherwise — unchanged | UNCHANGED — still outside the api namespace with bare names schema/swagger-ui/redoc. Every ViewSet is introspected automatically; the five dict-building GET APIViews (navigation, footer, pages, services list, contact desks) and BOTH POST request bodies declare explicit serializers via @extend_schema, so the docs render real shapes rather than blank objects. The draft named 'four dict-building APIViews' and never named the POST request serializers at all. |

## Milestones

### M0 — Foundations — correctness fixes, the deploy decision, and the primitives every later milestone assumes

**Goal.** Close the integration holes that are live from the first endpoint, record the topology assumption M6 depends on, and build the four primitives (JSON errors everywhere, working CSRF, a shared cache, a signed token) nothing later can be correct without. No new apps, no models.

**Tasks**

- RECORD THE DEPLOY TOPOLOGY as a decision in the README before anything else: the assumption is SAME-ORIGIN via a reverse-proxy path, which is what vite.config.js already does in dev and the only branch where the shipped api.js works unchanged. The two alternatives are documented as a settings delta, not as code: (b) shared parent domain → CSRF_COOKIE_DOMAIN='.cryptidfilms.com', SESSION_COOKIE_DOMAIN to match, SAMESITE='None' + Secure; (c) genuinely cross-site → drop CsrfProtected from the two contact POSTs and rely on the signed token alone, which changes nothing in api.js. NO runtime feature flag: a toggle on a security primitive is indecision and doubles the test matrix.
- core/exceptions.py: a DRF exception handler forcing JSON on every DRF error (preserving status codes, so the existing 401/403 assertions still hold), handler404/handler500 in config/urls.py for production, AND a catch-all `re_path(r'^api/.*$', api_not_found)` appended after the api include. The catch-all is the part that matters in development: .env sets DJANGO_DEBUG=True and Django routes Http404 to technical_404_response whenever DEBUG is on, so handler404 alone would leave every API 404 as HTML for the entire build.
- FRONTEND, same milestone: wrap the parse in src/lib/api.js:60-61 in try/catch so a non-JSON body surfaces as an ApiError carrying the raw text instead of a SyntaxError that bypasses every handler. Two lines. The backend contract is the right fix for the server's own errors; it cannot cover a proxy error page or a gateway timeout, and the draft treated a frontend bug as backend-only.
- core/permissions.py: CsrfProtected. NOT django's csrf_protect — CSRF_FAILURE_VIEW is django.views.csrf.csrf_failure, which renders HTML outside DRF's renderer pipeline and would reproduce the exact JSON.parse crash the handler above exists to prevent.
- core/signing.py: issue_submission_token/verify_submission_token over TimestampSigner, with the issue timestamp embedded for the sub-two-second completion check.
- CACHES = FileBasedCache at a path outside the repo, from a new DJANGO_CACHE_DIR env var. settings.CACHES prints the per-process LocMemCache default today, so any throttle bucket would be 5×N/hour across workers and reset on every reload.
- DEFAULT_THROTTLE_CLASSES = ['rest_framework.throttling.ScopedRateThrottle'] plus a 'contact': '5/hour' rate alongside the existing inert anon/user rates. Verified safe for reads: ScopedRateThrottle.allow_request returns True when a view has no throttle_scope, so only the contact POSTs ever touch the cache.
- REST_FRAMEWORK['NUM_PROXIES'] set explicitly to the real hop count (0 for direct gunicorn, 1 behind one nginx). api_settings.NUM_PROXIES prints None today, and throttling.py:33-40 then trusts the raw X-Forwarded-For header verbatim — one forged header per request defeats the 5/hour limit entirely. Document the value next to the nginx config, because it is wrong the moment the hop count changes.
- Replace core/tests.py's test_schema_generates_without_warnings with: call_command('spectacular','--validate','--fail-on-warn','--file',os.devnull,stdout=StringIO()) asserting no CommandError — SchemaGenerationError and SchemaValidationError both subclass CommandError, so the draft's 'assert no SystemExit' asserted nothing — with reset_generator_stats() in setUp because GENERATOR_STATS is a module-level singleton shared with drf-spectacular's own deploy check. KEEP the existing assertIn('/api/health/', schema['paths']) as a separate test rather than dropping it. The spectacular command in M7's check script is the AUTHORITATIVE gate and this test is the fast inner loop; the README says which is which.
- Create BASE_DIR/'templates' (TEMPLATES['DIRS'] at settings.py:90 points at a path that does not exist) with templates/email/ for M6.
- core/models.py abstract bases: TimeStampedModel, OrderedModel (position, never serialized), PublishableModel + PublishedQuerySet.
- Update .env.example with DJANGO_CACHE_DIR and DJANGO_MEDIA_ROOT — its own header calls it the committed list of every variable the project reads, and the draft added two settings without touching it.
- DROP two items every original proposal listed, and record both in the README as verified-and-rejected. MEDIA_URL already prints '/media/' (routed through _add_script_prefix); hardcoding the slash would break a SCRIPT_NAME subpath deploy. DEFAULT_AUTO_FIELD already prints django.db.models.BigAutoField.

**Verification.** `python manage.py check` clean and all 14 existing core tests still green — nothing goes near the health view, ScopedRateThrottle is inert on every existing view, the JSON handler preserves status codes, and no existing test requests an unmatched URL. The new schema gate is proven real by adding an un-annotated function view, confirming the test FAILS, then reverting. TWO 404 tests, not one curl: `self.client.get('/api/nope/')` asserts Content-Type application/json under the committed DEBUG=True AND under override_settings(DEBUG=False) — the draft's single curl against the dev server would have printed text/html and been seen to fail. A unit test drives CsrfProtected with APIRequestFactory against a throwaway AllowAny POST view: no token → 403 with a JSON body, valid token → 200. A throttle test sends a forged X-Forwarded-For and asserts the limit still fires. `manage.py shell -c "from django.conf import settings; print(settings.MEDIA_URL, settings.DEFAULT_AUTO_FIELD, settings.CACHES['default']['BACKEND'])"` confirms the two no-ops and the FileBasedCache. A round-trip test on issue/verify_submission_token, including expiry.

**Frontend impact.** Nothing renders differently, but api.js's unguarded JSON.parse stops being a latent crash from both ends: every backend error body is JSON, and the frontend's own try/catch covers the bodies the backend does not control. The frontend can start writing real error branches against ApiError.status and .data instead of only catching AbortError (Home.jsx:31).

### M1 — assets — one media table, SVG-safe, two serializer variants

**Goal.** Establish the single image component every payload emits, with an upload path that accepts the asset format the site actually uses today.

**Tasks**

- startapp assets; add to LOCAL_APPS and give its urls.py an app_name — config/urls.py:23 mounts the api namespace and core/tests.py reverses 'api:core:health', so a missing app_name breaks reverse() for every new app. Neither the draft nor the existing README states this constraint.
- Asset model with FileField (nullable), src_fallback, kind, alt (blank=True default='', never null), width, height, title, credit.
- Explicit extension + content-type validator, because FileField ships none unlike ImageField. Accept svg, png, jpg, jpeg, webp, avif.
- Pillow 13.0.0 added; requirements.txt re-frozen with `pip freeze > requirements.txt` (README.md:119 — it is a lockfile, not a hand-edited list). Raster uploads auto-fill width/height on save; vector uploads require the editor to type them, because Header.jsx:94-95 passes them straight to <img>.
- TWO serializers, not one: AssetSerializer {src, alt, width, height} and AssetRefSerializer {src, alt}. src = request.build_absolute_uri(file.url) if file else src_fallback, via a context mixin guaranteeing `request` reaches every serializer in the project.
- Admin with a thumbnail preview and helptext explaining that src_fallback is for assets still served by the frontend's public/ directory.
- DJANGO_MEDIA_ROOT env var (already in .env.example from M0) so media lives outside the repo in production. README gains the nginx /media/ location rule and a note that media/ must be snapshotted together with the database — AMENDING the existing Database section, which already documents `sqlite3 .backup`, rather than adding a second one.

**Verification.** Wheel availability already executed, not assumed: `pip download Pillow --no-deps` fetched pillow-13.0.0-cp314-cp314-win_amd64.whl on this CPython 3.14 interpreter. Upload cryptid-films-fe/public/logo-placeholder.svg through the admin and confirm it SAVES — the single check that would have failed on an ImageField, since Pillow cannot open SVG and Django's ImageField validator rejects it with 'Upload a valid image'. Upload a JPEG and assert width/height auto-filled. Tests assert: src starts with http when a file is present; src equals src_fallback verbatim when it is not; alt serializes as '' rather than null when blank (React drops a null alt from the DOM entirely); and set(AssetRefSerializer(instance).data) == {'src','alt'} exactly while set(AssetSerializer(instance).data) == {'src','alt','width','height'} exactly — the two-key assertion is what makes M2's featured.image structurally correct instead of a gate exception.

**Frontend impact.** None — stated honestly, this milestone ships no endpoint. Its value is that the logo and poster upload path is proven against the real SVG assets before eleven chrome models depend on it.

### M2 — chrome — /api/navigation/ and /api/footer/ go live, with no relational columns

**Goal.** The payoff milestone. Both frozen payloads served from editable rows, gated by equality against the shipped modules, and buildable on day one because nothing in it references an app that does not exist yet.

**Tasks**

- Capture the baseline FIRST, before writing a model: a node script in the FRONTEND repo dumps src/data/navigation.js and src/data/footer.js to JSON, and the result is committed into the BACKEND at core/fixtures/chrome_contract.json. The backend owns it as a frozen contract snapshot — one repo, one CI job, no cross-checkout. See risks for exactly what this does and does not detect.
- startapp chrome (app_name set); the eleven models above WITH NO FOREIGN KEYS TO pages OR films — links carry href_override only. Verified necessary: a model declaring ForeignKey('pages.Page', null=True) returns `fields.E300 | Field defines a relation with model 'pages.Page', which is either not installed, or is abstract` from Model.check(), so `makemigrations chrome` cannot run while those apps are absent. LegalLink.page likewise does not exist yet, and LegalLink seeds from label_override/href_override.
- unique_together on ('item','key'), ('group','key'), ('column','key'); unique=True on NavItem.slug, FooterColumn.key, SocialLink.key, LegalLink.key. These are what make the seeder's natural keys real — the draft specified update_or_create nowhere and uniqueness on almost nothing.
- Every Asset seeded with src_fallback set to the literal shipped string ('/logo-placeholder.svg', '/placeholder-poster.svg') and NO file uploaded, so day one is exact.
- `python manage.py seed_chrome` — IDEMPOTENT via update_or_create on those natural keys, because M3 runs it a second time to attach FKs. Loads the exact current contents of both modules, including featured absent for the about and contact items, badge 'Hiring' on exactly the careers link, and all four LegalLink label_overrides ('Privacy','Terms','Cookies','Accessibility').
- Two bare APIViews (not generics — a generic still attaches the global OrderingFilter and SearchFilter after pagination_class=None). AllowAny. @method_decorator(ensure_csrf_cookie, name='dispatch') OUTERMOST with conditional ETag handling inside it, plus Cache-Control: private, no-cache. ETag from SiteSettings.version, bumped by a per-sender post_save receiver connected to the other ten models only, writing `SiteSettings.objects.filter(pk=1).update(version=F('version')+1)` — a queryset update emits no signal, so the receiver cannot recurse on SiteSettings itself.
- Response serializers doing double duty: the @extend_schema response AND the admin save-time validator. They encode the verified crash contracts: studio.phone non-null; address lines unique and emitted as plain strings; promo emitted as {eyebrow, title, link:{label, href}}; brand.logo non-null with all four keys; featured.image exactly two keys with alt a string that may be '' but never null; menu[].id a DOM-id-safe unique slug (MobileMenu.jsx:84 puts it in aria-controls); social icon in exactly the six names SocialIcon.jsx defines.
- Admin: NavGroup inline under NavItem, NavLink inline under NavGroup, NavFeature stacked inline, FooterLink inline under FooterColumn, position as list_editable. Stock admin only — no nested_admin, no sortable package. Stated honestly: editing a nav link is a two-level drill (open the item, save the group, open the group), which is stock Django's limit.
- FRONTEND: add react-router-dom v7, vitest and @testing-library/react (package.json has react and react-dom and no test runner at all today, while ChromeProvider is this plan's own highest-rated risk). Build ChromeProvider.

**Verification.** THE GATE: fetch both live endpoints and assert deep equality against core/fixtures/chrome_contract.json with EXACTLY TWO documented exceptions — (1) every image `src` is replaced by a sentinel before comparison and asserted separately as equal to the src_fallback string today and as absolute-and-200 once a file is uploaded; (2) /api/footer/ is compared after popping the additive `brand` key, which is then asserted equal to the navigation fixture's brand object. Everything else is strict equality: absent featured, the omitted badge key, the nested promo.link, the plain-string address array, social[].href. (The draft needed a third exception for featured.image's shape; the two serializer variants make it structurally correct instead.) FOUR more named cases: neither response contains 'count' or 'results'; GET /api/navigation/ sets the csrftoken cookie; a SECOND GET with If-None-Match returns 304 AND STILL SETS csrftoken — I drove both decorator orderings and condition()-outermost gives `304 csrftoken=False` while ensure_csrf_cookie-outermost gives `304 csrftoken=True`, so this test is the only thing holding the order in place; saving a SiteSettings with phone='' raises ValidationError. IDEMPOTENCY: run seed_chrome TWICE and assert row counts unchanged and the equality gate still green. QUERY CEILING: measure the real count on the nav tree with assertNumQueries once the serializers land, then pin that measured number plus two — the draft's ceiling of 7 was a figure nobody had measured and would either fail on day one or pass vacuously. FRONTEND: three vitest cases — chrome renders from a mocked API response; chrome renders the frozen fallback when the fetch rejects; Footer renders a link with no `badge` key without crashing. `spectacular --validate --fail-on-warn` exits 0 and /api/docs/ shows the nested navigation shape.

**Frontend impact.** THE MILESTONE THE PLAN EXISTS FOR, stated accurately: this is NOT a one-line swap. Header.jsx:3 and Footer.jsx:1-2 import their data synchronously at module scope and render on the first pass with no loading or error branch. A ChromeProvider fetches /navigation/ and /footer/ once at app mount, holds the shipped modules as a frozen fallback, and renders chrome from context. Header, MegaPanel, MobileMenu and Footer stop importing src/data/*.js, and Footer drops `import { brand } from '@/data/navigation'` because brand now arrives in the footer payload. NotFound.jsx KEEPS its static import by deliberate design (NotFound.jsx:5-10 — an error page that depends on a fetch can fail to render), so the honest success metric is 'Header and Footer stop reading the placeholders', not 'the files are deleted'. The csrftoken cookie now seeds on every route instead of only '/'.

### M3 — pages — 20 routes resolve, the chrome FK columns arrive, and the router is installed

**Goal.** Every pages-owned route has a payload, the facilities duplication is resolved as data, and nav/footer links become referential instead of typed strings.

**Tasks**

- startapp pages (app_name set); Page model with path stored EXACTLY as the frontend emits it — leading slash, no trailing slash, '/' for home. A test pins the shape against the real hrefs in navigation.js, because deriving 'movies/features/' instead of '/movies/features' is the defect that would break all 28 nav and 16 footer links and render <a href=""> for the brand.
- GET /api/pages/?path=… as a QUERY PARAM, not a path capture. Changed from the draft and it fixes three things at once: nginx's default merge_slashes rewrites '/api/pages//' to '/api/pages/', which the capture regex does not match, so home would pass every local and CI test (Vite's proxy does not merge slashes) and 404 only on the deployed box; Swagger's 'Try it out' percent-encodes a slash inside a path parameter and cannot exercise the endpoint; and the trailing-slash contract stops mattering. alias_of returns the canonical payload plus canonical_path.
- Collision validation in clean() with full_clean() called from save() — NOT a django ValidationError raised from save(), which DRF does not convert and which would render as a 500 through the very JSON contract M0 built.
- `python manage.py seed_pages`, idempotent on path, creating exactly 20 rows: / (home) · /movies /services /about /contact (section roots, carrying the real editorial strings from navigation.js:42,:120,:198,:267) · /about/story /about/approach /about/sustainability /about/facilities · /about/team /about/press /about/journal /about/careers (deferred-collection copy pages) · /legal/privacy /legal/terms /legal/cookies /legal/accessibility (with effective_date) · /contact/submissions /contact/visit · /services/facilities as an alias of /about/facilities.
- chrome/migrations/0002_link_page_fks.py, dependencies=[('pages','0001_initial')], adding nullable page FKs to NavItem, NavLink, FooterLink and LegalLink (the last with limit_choices_to={'kind':'legal'}). On SQLite a nullable-FK add is an automatic table rebuild and the row counts are trivial.
- Re-run the idempotent seed_chrome to attach page FKs wherever an href matches a Page.path. The four LegalLink label_overrides STAY — the legal Pages are titled 'Privacy Policy' and 'Terms of Service' while the footer says 'Privacy' and 'Terms', so bare derivation from page.title would fail the regression gate the draft relied on.
- Proxy-model admin changelists split by kind, so an editor sees 'Legal documents' and 'About pages' rather than one undifferentiated Page list.
- FRONTEND: install the router. Route-ordering rule, documented in the README table and in the route module: the eight reserved /movies/* segments are declared BEFORE /movies/:slug, and /services/facilities before /services/:slug, or 'features' resolves as a film slug.

**Verification.** A parametrised test walks THE 20 PAGES-OWNED ROUTES — not 39 — and asserts 200 with a non-empty title. The draft asserted all 38 here, which is false by construction: 19 routes are owned by /api/movies/ and /api/services/, which do not exist until M4 and M5. The full 39-route walk is M7's, where it can actually pass. Further: /api/pages/?path=/services/facilities and ?path=/about/facilities return identical payloads with canonical_path '/about/facilities'; ?path=/ resolves home with path '/'; an unknown path returns 404 with a JSON body; creating a Page at /movies/features when a Movie slugged 'features' exists raises ValidationError from full_clean(), and the reverse too. THE REGRESSION GATE: the M2 equality test passes UNCHANGED after the FK backfill — that is what proves derived hrefs emit the same strings the shipped components already consume. seed_pages and seed_chrome each run twice with unchanged row counts.

**Frontend impact.** Routing is installed; App.jsx stops switching on window.location.pathname. The 20 pages-owned routes render from GET /api/pages/?path= — /legal/* and /about/{story,approach,sustainability} get real editable copy, the four section roots take their title and description from one source instead of being retyped from the menu, and /about/{team,press,journal,careers,facilities} render as prose pages. The other 19 routes are wired in M4 and M5; until then the router resolves them to a not-yet-available state, which is a listed gap rather than a silent 404. Renaming a page slug in the admin now moves every nav and footer link that points at it.

### M4 — films — the catalogue, the three axes, and the featured card

**Goal.** Resolve the hardest modelling question in the route surface and make the mega-menu's featured card a real record instead of a retyped string. Nine routes.

**Tasks**

- startapp films (app_name set); Movie and MovieStill. format, production_stage and is_now_showing as three INDEPENDENT fields, not one status enum: the four status routes span production lifecycle, distribution state, and no predicate at all.
- ReadOnlyModelViewSet, lookup_field='slug', three hand-rolled query params in get_queryset() each declared with OpenApiParameter(enum=[...]), and ordering_fields set EXPLICITLY to ['release_year','title','position'] so the global OrderingFilter does not expose every serializer field as a public sort key — the draft mentioned ordering_fields without saying it was restrictive.
- Serializer composes the 'Feature · Winter 2027' meta line from get_format_display() + release_window; absolute poster URLs via M1's AssetSerializer.
- chrome/migrations/0003_navfeature_movie.py, dependencies=[('films','0001_initial')], adding NavFeature.movie (nullable). eyebrow/title/meta/href/image then resolve from the linked Movie with per-field overrides winning. Seed it against 'The Hollow Season'.
- Admin with list_filter on format/production_stage/is_now_showing, prepopulated slug, MovieStill inline.
- `python manage.py seed_catalogue` — idempotent on slug; a demo set covering all four formats and all three stages so the frontend can build the nine movie routes against real data.

**Verification.** The falsifiable proof the axes are independent: a fixture Movie with production_stage='in_production' AND is_now_showing=True, asserted present in BOTH ?stage=in_production and ?now_showing=true — the case a single enum makes unrepresentable. Further: ?format=feature returns only features; the bare list and ?ordering=-release_year return the same SET, proving /movies and /movies/archive share one queryset and differ only in order; ?ordering=synopsis is rejected, proving ordering_fields is closed; an unpublished movie is absent from list and detail; /api/movies/{unknown}/ returns 404 with a JSON body; the detail poster src starts with http. The M2 equality gate still passes with NavFeature now deriving from the Movie row rather than from overrides. `spectacular --validate --fail-on-warn` exits 0 and /api/docs/ shows all three enum parameters.

**Frontend impact.** The /movies index, the eight filter routes and the detail page wire to /api/movies/ through a route-to-query-param table the frontend owns (features→?format=feature, now-showing→?now_showing=true, archive→no filter + ?ordering=-release_year). This is the ONE list endpoint where the caller unwraps .results — every other endpoint in the plan is explicitly unenveloped. The mega-menu's featured card stops being a hardcoded string and tracks the catalogue: changing a film's stage updates the menu.

### M5 — services — eight routes, and the proof that deferral is reversible

**Goal.** Promote the one deferred collection whose content already exists verbatim in the repo, and demonstrate that promoting a collection from page copy to a model breaks no route.

**Tasks**

- startapp services (app_name set); ServiceBucket (two rows) and ServiceOffering (eight), with all labels, summaries and buckets transcribed from navigation.js:122-181.
- slug COMES FROM THE LAST SEGMENT OF THE href, NEVER FROM THE NAV LINK'S id. navigation.js:126-131 is `{ id: 'full-service', … href: '/services/production' }`, so the draft's literal id transcription would have produced /services/full-service — not one of the 39 routes — and the FK backfill would then silently match nothing for that row. The ids are per-placement React keys, exactly as the plan already argues for labels (footer.js:44-45 uses 'production' and 'post' for the same two targets).
- body ships EMPTY on all eight. No long-form service copy exists anywhere in the repo; inventing it is not a backend task.
- GET /api/services/ with ?bucket=production|post and GET /api/services/{slug}/, both with pagination_class = None set explicitly.
- `python manage.py seed_services`, idempotent on slug — a real command, not the draft's prose instruction to create eight rows by hand.
- Retire or repoint the eight /services/* Page rows if any were created; the section root /services stays a Page. Backfill NavLink.page where a nav link now points at a service route; the per-placement label stays on the link, so the footer keeps saying 'Post-Production' while the menu says 'Editorial'.

**Verification.** Tests assert the eight slugs are EXACTLY {production, line-production, cinematography, locations, editorial, colour, sound, vfx}; all eight are returned in authored order with no 'count' or 'results' key; ?bucket=post returns exactly four; /api/services/editorial/ resolves. THE PROMOTION PROOF: the M2 equality gate and the M3 20-route walk both still pass after the conversion — which is the entire argument for deferring the remaining collections. seed_services run twice leaves row counts unchanged.

**Frontend impact.** The eight /services/* routes stop rendering prose and render structured offerings with their bucket grouping; /services renders a real index. One ServiceCard component replaces eight page bodies.

### M6 — contact — the public write surface, with protections that survive the deploy

**Goal.** Ship the only anonymous write path on the site, with notification and anti-forgery that work in the topology recorded in M0 and degrade correctly in the two alternatives.

**Tasks**

- startapp contact (app_name set); ContactDesk (four rows via an idempotent `seed_contact` command, is_form True for enquiry and press only) and Submission (one table, desk discriminator, two per-desk serializers).
- GET /api/contact/desks/ — pagination_class=None, Cache-Control: no-store, and it MINTS THE SIGNED SUBMISSION TOKEN. The token moved here from /api/navigation/ because that endpoint carries an ETag and a 304 returns no body: the client would replay a cached payload holding a stale token and every revalidated page load would 400 the form.
- Two POST endpoints with permission_classes=[AllowAny, CsrfProtected], throttle_scope='contact', and a MANDATORY signed token. The token is the origin-independent half — it is what makes this endpoint defensible in topology (c), where cookie CSRF cannot work at all because api.js:43 cannot read a cookie set by a different registrable domain and SameSite=Lax would not send it anyway.
- Honeypot plus the token's embedded timestamp: a filled honeypot or a sub-two-second completion is accepted with 201 and written status='spam', never rejected with 400 — a 400 tells a bot exactly which field to leave blank.
- consent validated as required-True; press request_type enum; optional movie slug resolved against the catalogue.
- Notification: `with transaction.atomic(): submission = serializer.save(); transaction.on_commit(partial(notify, submission), robust=True)`. All three parts are load-bearing. Without atomic(), on_commit runs the callback IMMEDIATELY and synchronously — I confirmed connection.in_atomic_block is False outside a block and that DATABASES carries no ATOMIC_REQUESTS. Without robust=True, a raising callback is re-raised after commit and 500s the submitter on a row that is already saved, which is the worst outcome (stored, told it failed, likely resubmits). MAILERS OPTIONS gains a socket timeout, because even deferred the send is in-process and a hanging SMTP host ties up a worker. Rendered from templates/email/, console backend in DEBUG.
- Admin inbox: one changelist filtered by desk and status, a bulk 'mark spam' action, add permission DISABLED and every field read-only except status, since rows arrive only via the API.
- @extend_schema documenting 201, 400 and 429 on both POSTs, with explicit REQUEST serializers as well as responses.

**Verification.** Tests with APIClient(enforce_csrf_checks=True). (1) Anonymous POST with no X-CSRFToken returns 403 WITH A JSON BODY — the test that would have returned 201 under every original proposal, because APIView.as_view() is csrf_exempt (views.py:149) and SessionAuthentication returns None for anonymous before enforce_csrf. (2) With a csrf token from GET /api/navigation/ and a submission token from GET /api/contact/desks/: 201 and one row. (3) Missing consent → 400 JSON. (4) Sixth POST inside the hour → 429 JSON (override_settings on the rate, cache cleared in setUp), and a forged X-Forwarded-For does NOT reset the bucket. (5) THE CACHE ASSERTION REPLACING THE DRAFT'S VACUOUS ONE: assertEqual(settings.CACHES['default']['BACKEND'], 'django.core.cache.backends.filebased.FileBasedCache') — two LocMemCache handles share a module-level `_caches` dict, so the 'two separate clients' test the draft specified would have passed identically under the default it was meant to detect. (6) THE TOKEN/304 INTERACTION: GET desks → POST (201) → GET navigation with If-None-Match (304) → POST again, asserting the second POST is still 201. (7) Honeypot filled → 201, status='spam', no mail. (8) Clean submission: `with self.captureOnCommitCallbacks(execute=True):` around the POST, then len(mail.outbox)==1 — without the context manager TestCase's atomic wrapper rolls the callbacks back and the draft's assertion would have seen 0. (9) A POST with NO cookie jar at all, pinning the cross-origin branch's behaviour against the M0-recorded assumption.

**Frontend impact.** /contact/enquiry and /contact/press become working forms — the header CTA and the footer promo finally lead somewhere that does something. /contact, /contact/submissions and /contact/visit render desk routing copy from /api/contact/desks/. api.js needs no changes UNDER THE M0-RECORDED SAME-ORIGIN ASSUMPTION; the draft asserted that unconditionally while leaving the topology an open question, which is false for a cross-site deploy where readCookie('csrftoken') returns null by construction.

### M7 — Hardening, the full 39-route walk, and one check command

**Goal.** Make the gates automatic and the deploy reproducible, and run the coverage proof at the only point where it can pass.

**Tasks**

- A single `make check` / check script running, in order: manage.py check --deploy · makemigrations --check --dry-run · test · spectacular --validate --fail-on-warn --file schema.yaml. Wired into CI as the merge gate; the README names the spectacular command as the authoritative schema gate and the unit test as its fast inner loop, so the same gate is not silently claimed twice.
- THE 39-ROUTE WALK, here and only here: a parametrised test over the full owner table asserting each route's owning endpoint returns 200 with usable content — 20 via /api/pages/?path=, 8 via /api/movies/ with its query param, 1 via /api/movies/{slug}/, 8 via /api/services/{slug}/, 2 via /api/contact/desks/ plus the POST endpoints. Every owner exists by now; this is the first milestone where the test is honest.
- README: the app registry and the two registration points, INCLUDING the constraint neither the draft nor the existing README states — every new app's urls.py needs an app_name, because config/urls.py:23 mounts the api namespace and core/tests.py reverses 'api:core:health'. Plus the 39-route owner table, the movies route-to-query-param table, the three-axis decision, the reserved-slug rule, NUM_PROXIES next to the nginx hop count, the FileBasedCache path, the two verified-and-rejected no-ops, and a correction to README.md:98's claim about what the test suite catches.
- Verify collectstatic under DEBUG=False (ManifestStaticFilesStorage makes it mandatory) and document the nginx /media/ rule, since Django serves media only when DEBUG.
- Amend the README's existing Database section so the media snapshot is taken together with `sqlite3 .backup`; do not add a second backup section, as both M1 and M7 did in the draft.
- Re-freeze requirements.txt and confirm a clean venv installs on Python 3.14 from the lockfile alone.
- FRONTEND: `npm run sync:chrome` regenerates src/data/navigation.js and footer.js from a running API, gated in FE CI by `git diff --exit-code`. This is the half of the drift story the backend cannot own — see risks.

**Verification.** The single check command exits 0 end to end on a clean checkout. `DJANGO_DEBUG=False python manage.py check --deploy` reports no new warnings. The 39-route walk passes. A test forces a 500 and asserts the body parses as JSON. The M2 equality gate, the M3 20-route walk, the M4 independence test and every seeder idempotency test pass together. Final end-to-end: run the frontend against the live backend, change a nav label and the studio phone number in the Django admin, hard-reload, and see both change — no build, no deploy.

**Frontend impact.** No new endpoints. The frontend can rely on the API shape being CI-gated: a backend change that breaks either frozen payload, drops a route, or emits a non-JSON error fails the merge rather than reaching a browser.

## Decisions

### Which endpoint owns each of the 39 routes? (The brief and the draft both said 38; the enumerated count is 39.)

**Recommendation.** 20 pages · 9 films · 8 services · 2 contact. Nothing falls through, and no route is counted twice.

PAGES — GET /api/pages/?path=… (20): / (home) · /movies · /services · /about · /contact (section roots) · /about/story · /about/approach · /about/sustainability · /about/facilities · /about/team · /about/press · /about/journal · /about/careers (the four deferred collections, as copy pages) · /legal/privacy · /legal/terms · /legal/cookies · /legal/accessibility · /contact/submissions · /contact/visit · /services/facilities (alias of /about/facilities). FILMS (9): /movies/features → ?format=feature · /movies/shorts → ?format=short · /movies/documentaries → ?format=documentary · /movies/series → ?format=series · /movies/now-showing → ?now_showing=true · /movies/in-production → ?stage=in_production · /movies/development → ?stage=development · /movies/archive → no filter + ?ordering=-release_year · /movies/the-hollow-season → /api/movies/{slug}/. SERVICES (8): /services/{production, line-production, cinematography, locations, editorial, colour, sound, vfx} → /api/services/{slug}/. CONTACT (2): /contact/enquiry → POST /api/contact/enquiry/ · /contact/press → POST /api/contact/press/ (both also read GET /api/contact/desks/). 20+9+8+2 = 39. /contact/submissions, /contact/visit and /services/facilities are each counted once, under pages. The homepage resolves for SEO, title and intro; its hero composition is an explicit deferral, not an omission — the draft left the single highest-traffic route falling between modelled and deferred.

### How does chrome ship in M2 when its links point at apps that do not exist until M3 and M4?

**Recommendation.** With no relational columns at all. href_override CharFields only; the nullable FKs arrive as AddField migrations owned by M3 and M4.

The draft claimed 'M2 has NO dependency on M3' and that was true for seed data and false for schema — I reproduced the failure against this project's settings: ForeignKey('pages.Page', null=True) returns fields.E300 from Model.check(), so makemigrations cannot run. This was the one defect that stopped the flagship milestone from starting at all. The hybrid-FK decision survives and now compiles: chrome/migrations/0002 (depends on pages 0001) adds the four page FKs, 0003 (depends on films 0001) adds NavFeature.movie. M2 is exact on literal strings with genuinely zero dependency on M3, and the unchanged M2 gate after the M3 backfill is what proves derivation emits identical strings. LegalLink.page also becomes nullable with label_override — as drafted it was required, which would have left M2's own footer `legal` array empty and failed the milestone's only gate.

### Normalised chrome tables, or a single JSON payload row?

**Recommendation.** Normalised — eleven small tables.

The blob's own argument defeats it: its claimed advantage is that a staff user fixes the /services/facilities href 'without a release', but that field is payload.menu[1].featured.href inside a ~300-line JSON textarea with no form, no label, and a clean() error that surfaces as a string of nested dict indices. A blob also cannot derive the featured card from a Movie or validate that an href points anywhere real — which is precisely how /services/facilities and /about/facilities drifted apart in the first place. The blob preserves array order for free; OrderedModel's never-serialized `position` matches that for one field per table.

### A Page + PageBlock block spine, or a flat Page with a Markdown body?

**Recommendation.** Flat Page. No PageBlock, no block registry, no BlockPin, no query-spec-in-JSONField.

A block spine is a hand-rolled query language over a column SQLite cannot index, built for an eighth about-page nobody has asked for, and its editing surface is a raw JSON textarea — the same ergonomic failure the blob proposal was rightly attacked for. I keep the part that earns its keep (one table serving every document route, so the singletons and the deferred collections cost zero models) and drop the machinery. If free-form page composition becomes a real need, that is a block editor built against this API, not a schema change.

### How is the page resolver addressed — a path capture, or a query parameter?

**Recommendation.** A query parameter: GET /api/pages/?path=/legal/privacy. Changed from the draft.

The draft encoded home as an empty path capture, so the client had to request '/api/pages//'. nginx ships merge_slashes on by default and would normalise that to '/api/pages/', which the regex does not match — home would resolve through Vite's dev proxy (which does not merge slashes), pass every local and CI test, and 404 only on the deployed box. A query param also lets Swagger's 'Try it out' exercise the endpoint, where a slash inside a path parameter is percent-encoded into a 404, and it retires the trailing-slash question entirely. One shape change, three defects gone.

### Which collections get real models now, and which ship as page copy?

**Recommendation.** Films and Services now. Team, Press, Journal, Careers and Facilities as Page rows, promoted when real records exist.

Drawn on evidence, not taste. Services has eight authored labels, eight one-line descriptions and two buckets sitting in navigation.js:122-181 — real content the model transcribes. Films is the only thing the frontend actually filters on, across nine routes. The other five have exactly one line of nav description each and no page component to constrain a field list, so modelling them now means guessing and re-migrating. M5's verification proves promotion is additive and breaks no route, which makes deferral reversible at any time.

### Ship Credit with a free-text name, since Person is deferred?

**Recommendation.** No — defer Credit and Person together, and ship Credit with the FK when team lands.

Free text guarantees drift the first time one director is credited twice; a Person model now is a guessed schema. Deferring them as a pair avoids both errors rather than picking one. Movie detail ships without credits until there is a real roster to point at.

### What protects the anonymous contact POST, given the deploy topology is not finally settled?

**Recommendation.** A mandatory signed submission token in every topology, plus CsrfProtected under the M0-recorded same-origin assumption. No runtime feature flag.

CsrfProtected is necessary and not sufficient. Necessary: rest_framework/views.py:149 is `return csrf_exempt(view)` and SessionAuthentication.authenticate returns None for an anonymous request before reaching enforce_csrf, so a plain AllowAny POST has zero CSRF enforcement and the obvious 'no token → 403' test would get 201. Not sufficient: under a genuinely cross-site deploy the csrftoken cookie is neither sent (SAMESITE resolves to Lax on both cookies, verified) nor readable by api.js:43, so cookie CSRF cannot work at all. The signed token is origin-independent, which is what makes M6 shippable before the topology question is finally answered. A CONTACT_REQUIRE_CSRF setting was considered and rejected: a toggle on a security primitive reads as indecision and doubles the test matrix. The two alternative topologies are a documented settings delta, not code. And csrf_protect is used nowhere, because CSRF_FAILURE_VIEW is django.views.csrf.csrf_failure — HTML outside DRF's renderers, the exact JSON.parse crash M0 exists to prevent.

### Where is the anti-bot / timing token minted?

**Recommendation.** GET /api/contact/desks/, with Cache-Control: no-store. Changed from the draft, which put it in /api/navigation/.

No critic caught this; it is a collision between two of the plan's own decisions. /api/navigation/ carries an ETag, and a 304 returns no body — the client reuses the CACHED payload and its stale token. With a TTL short enough for a two-second completion check to mean anything, every revalidated page load would hand the form an expired token and 400. The desks endpoint is fetched by the contact page anyway, is small, and has no caching requirement. M6's verification drives GET → POST → 304 → POST to pin it.

### Which cache backend for throttle state?

**Recommendation.** FileBasedCache at a path outside the repo, from DJANGO_CACHE_DIR. DatabaseCache is the reasonable alternative.

Something is required: settings.CACHES prints the per-process LocMemCache default, so a 5/hour limit would be 5×N/hour across workers and reset on reload. FileBasedCache is shared across workers and keeps throttle bookkeeping off the production SQLite file that holds the content. Low stakes either way, because ScopedRateThrottle returns True on views without a throttle_scope, so reads never touch the cache. The draft's test for this was vacuous — LocMemCache's `_caches` is a module-level dict, so two handles share one store and the 'two separate cache clients' test would have passed under the very backend it was meant to rule out; it is replaced with a settings assertion plus a behavioural throttle test.

### Two contact tables or one with a discriminator?

**Recommendation.** One Submission table, desk discriminator, two per-desk serializers.

The enquiry and press forms share most of their fields and the studio wants one inbox with a filter, not two changelists. Per-desk serializers selected by URL mean each form still validates its own required fields. /contact/submissions and /contact/visit get no write endpoint: 'Via accredited agents' is not an open submissions window, api.js sets Content-Type: application/json on every body so multipart is not expressible through the shipped transport, and 'Kathmandu, Nepal' reads as an address page.

### Nav/footer hrefs derived from a Page FK, or stored as strings?

**Recommendation.** Both — a nullable page FK plus an href_override, serializer emits `href_override or page.path`.

Pure derivation gives the real win (renaming a slug moves every link) and brings two costs: the wrong slash shape (a path stored as 'movies/features/' emits a broken string for all 28 nav and 16 footer links and renders <a href=""> for the header wordmark) and an ordering trap where chrome cannot seed until every Page exists. The hybrid takes the win without either: path is stored exactly as the frontend emits it with a test pinning the shape, M2 seeds literal strings with zero dependency on M3, M3 backfills the FKs, and the unchanged fixture gate is what proves the two agree.

### Does the equality gate survive images moving server-side, and how many exceptions does it really need?

**Recommendation.** Two exceptions, not one and not three. src_fallback plus two Asset serializer variants.

brand.logo.src is '/logo-placeholder.svg' served from Vite's public/ dir; the moment it is a backend FileField it becomes an absolute /media/ URL and byte-equality fails at seed time. src_fallback lets day one serialize the literal shipped string with no file uploaded while the upload path exists for editors. A reviewer asked for a third exception comparing featured.image 'against a two-key shape'; two serializer variants is better — AssetRefSerializer emits exactly {src, alt} for NavFeature.image (navigation.js:110-113 has exactly those two, and MegaPanel hardcodes 320×200) while AssetSerializer emits all four for brand.logo. The shape becomes structurally correct instead of excused, leaving only image src VALUES and the footer's additive brand key.

### /services/facilities vs /about/facilities — which is canonical, and what serves the other?

**Recommendation.** /about/facilities is canonical; /services/facilities is a Page alias returning 200 with an identical payload plus canonical_path. No 301.

The menu and the footer both point Facilities at /about/facilities; only the services featured card points at /services/facilities, so the weight of evidence is clear. A credentialed cross-origin redirect needs CORS headers on both hops and makes response.url the only way the client learns the canonical path. An alias row answers the same question with no transport risk, and an editor retires it with one field.

### Should a third /api/chrome/ union endpoint exist?

**Recommendation.** No. Two endpoints, with brand duplicated into the footer payload.

The two frozen contracts are already specified, and a third endpoint returning their union is a third thing to keep in sync with them. Duplicating the four-field brand object into /footer/ is additive (a JS destructure ignores extra keys), removes Footer's cross-endpoint import, and costs one small repeated object. The CSRF-seeding job is done by ensure_csrf_cookie on /api/navigation/, which every route fetches.

## Dependencies

- Pillow==13.0.0 (BACKEND, M1) — the only new Python runtime dependency. Auto-fills width/height on raster uploads, which Header.jsx:94-95 passes straight to <img>. Wheel availability VERIFIED by execution, not assumed: `pip download Pillow --no-deps` fetched pillow-13.0.0-cp314-cp314-win_amd64.whl on this CPython 3.14 interpreter, so no URLField fallback is needed. Metadata only — the FileField holding SVGs never goes through Pillow.
- requirements.txt re-frozen with `pip freeze > requirements.txt` (README.md:119 — it is a pip-freeze lockfile, not a hand-edited list), which produces a whole-file diff even for one package.
- react-router-dom v7 (FRONTEND, M2/M3) — the draft said 'routing can now be installed' while adjudicating six Python declines in detail and never naming the one npm dependency the 39-route surface requires. package.json today has react ^19.3.1 and react-dom ^19.3.1 only, and App.jsx:21 still switches on window.location.pathname.
- vitest + @testing-library/react (FRONTEND, M2) — package.json has no `test` script and no runner at all, while ChromeProvider is this plan's own highest-rated risk and M2/M3 are the frontend-heaviest milestones. Three named tests in M2's verification depend on this.
- DECLINED, each for a stated reason: django-filter (three query params do not justify a lockfile entry; a hand-rolled get_queryset with OpenApiParameter is less code and cannot silently expose an unintended filterable field), nested_admin / django-admin-sortable2 (would fix the two-level nav drill; declined on dependency grounds and named in risks as the first thing to revisit), Wagtail or django-cms (would replace every decision this project has already made, including the drf-spectacular investment, and fights the two byte-exact payload shapes rather than helping), celery / redis (no broker exists; atomic + on_commit(robust=True) sends four emails a week fine), any rich-text editor or HTML sanitiser (deferred — see openQuestions), pytest / pytest-django / factory_boy (the runner is manage.py test and core/tests.py's house style is good; a parallel toolchain contradicts the lockfile for no coverage gain).

## Risks

- **The M2 frontend swap is larger than it looks. Header.jsx:3 and Footer.jsx:1-2 import data synchronously at module scope and render it on the first pass with no loading or error branch, so 'point the modules at api.get()' does not work — a top-level await re-export parses under Vite but blocks the module graph and still leaves no error path, meaning the site chrome vanishes on any API hiccup.**
  - *Mitigation:* Budgeted explicitly in M2: a ChromeProvider that fetches once at mount, renders from context, and falls back to the frozen shipped modules on error or while in flight, with vitest and @testing-library/react added in the same milestone and three named tests in its verification. The modules shrink to a fallback rather than being deleted, and NotFound.jsx keeps its static import by design (NotFound.jsx:5-10).
- **The frozen contract is a cross-repo artifact and the two repos have separate origins and separate CI, so a backend-only gate can only ever prove the backend matches a snapshot of the frontend as it was the day the snapshot was cut. A later edit to navigation.js diverges silently, and the draft's claim that a backend `make check` would catch it was not implementable from inside either repo alone.**
  - *Mitigation:* Named halves instead of an unimplementable claim. The BACKEND owns core/fixtures/chrome_contract.json and gates the API against it in one CI job with no cross-checkout. The FRONTEND owns `npm run sync:chrome`, which regenerates both modules from a running API and is gated by `git diff --exit-code` in FE CI. If only the first half is built, the honest statement — recorded in the README — is that FE→contract drift is not detected automatically.
- **The eight path segments under /movies (features, shorts, documentaries, series, now-showing, in-production, development, archive) are permanently reserved against Movie slugs in both directions — a film slugged 'archive' would be shadowed, and adding a ninth child page later would retroactively hide an existing film.**
  - *Mitigation:* Page.clean() and Movie.clean() both validate against the sibling set via full_clean(), so the collision raises at authoring time in whichever order it occurs and the admin surfaces it as a field error rather than a 500 (the draft put this in save(), where a Django ValidationError escaping a DRF view renders as a 500 through the very JSON contract M0 builds). M3 ships the test for both directions. The frontend's route-to-query-param table and the declare-reserved-segments-before-:slug rule live in the README and in one frontend module.
- **A 5/hour IP throttle is weak against a distributed bot and will occasionally block a shared office NAT. It is also only as good as NUM_PROXIES, which is wrong the moment the proxy hop count changes — and with the default of None, DRF trusts the raw X-Forwarded-For header, so a single machine defeats the limit entirely.**
  - *Mitigation:* NUM_PROXIES is set explicitly in M0 and pinned by a forged-header test; its value is documented next to the nginx config because that is where it goes stale. The real defence is the signed token plus the honeypot plus a spam quarantine (accepted as 201, written status='spam', no email), so a determined spammer reaches a moderation queue rather than the inbox. If volume becomes real the next step is a captcha, not a tighter rate.
- **Media in production depends on reverse-proxy configuration outside this repo — Django serves /media/ only under DEBUG — so a misconfigured proxy breaks every poster and the brand logo at once.**
  - *Mitigation:* Asset.src_fallback means a missing file degrades to the frontend-served placeholder rather than a broken image. M1 documents the nginx location rule, M7 verifies it, and the backup procedure snapshots media/ and the WAL database together.
- **SQLite is the production database and WAL absorbs the read volume for two uncached chrome queries on every page load. There is no response caching layer; CACHES exists only for throttle state.**
  - *Mitigation:* ETag from SiteSettings.version (bumped by a per-sender post_save receiver using a queryset update, so it cannot recurse on SiteSettings itself) together with Cache-Control: private, no-cache means repeat visitors pay only a 304 and an editor's save is visible on the next reload rather than after a TTL — without the explicit header, a response carrying ETag and Last-Modified is heuristically cacheable and may never reach Django again. The assertNumQueries ceiling on the nav tree is set from a MEASURED count once the serializers land, plus two, rather than the draft's guessed 7 which would either fail on day one or pass vacuously.
- **Eleven chrome models mean any change to the SHAPE of the chrome — a second featured slot, a new kind of group — is a migration and a deploy, and stock Django admin nests inlines only one level, so editing a nav link is a two-level drill (open the item, save the group, open the group).**
  - *Mitigation:* Accepted and stated rather than hidden. The shipped components fix the nav at exactly three levels, so the flexibility a blob would buy is flexibility MegaPanel physically cannot render. If the drill proves painful in practice, adding django-admin-sortable2 or nested_admin is the first dependency decision to revisit.
- **ACCEPTED, NOT FIXED (raised as a minor by a reviewer): no chrome model inherits PublishableModel, so there is no draft state for navigation — every admin save is live to every visitor immediately, amplified by the version-bump ETag invalidation that exists specifically to make saves visible at once. A studio adding a menu section ahead of an announcement has no staging.**
  - *Mitigation:* Accepted deliberately: a draft/live split on chrome doubles every serializer path and the editor count is one. Page, Movie and ServiceOffering all carry is_published, so the CONTENT behind a link can be staged even though the link itself cannot. Revisit together with the editor question in openQuestions.
- **ACCEPTED, NOT FIXED (raised as a gap by a reviewer): ETag is not added to CORS_EXPOSE_HEADERS, so JavaScript on a cross-origin frontend cannot read the header.**
  - *Mitigation:* Accepted because it changes nothing that matters: the browser's HTTP cache issues If-None-Match and handles the 304 transparently without JS ever touching the header, so revalidation and the bandwidth saving both work as designed. Stated here rather than left silent, since a reader will otherwise assume it was missed. Add CORS_EXPOSE_HEADERS=['ETag'] only if application code ever needs to read it directly.
- **ACCEPTED, NOT FIXED: even with atomic + on_commit(robust=True), the notification send is still in-process, so a hanging SMTP host ties up a worker for the duration of the socket timeout.**
  - *Mitigation:* A socket timeout is set in the MAILERS OPTIONS dict so the worst case is bounded rather than indefinite, and robust=True means a failure is logged rather than 500-ing a submitter whose row is already committed. A broker is declined for four emails a week; if volume ever justifies one, the on_commit call site is the single place that changes.

## Deferred (explicitly out of scope)

> **Superseded, 2026-11-07 — movie detail extras.** Credits, accolades,
> technical specs and trailers are now built. The deferral below was never
> "no time"; it was "no data to shape a schema around", and that condition
> expired when real films went into the CMS. Two of its calls were kept and
> one was overturned, on purpose:
>
> - **Credit ships with a free-text `name` and no Person model.** The drift
>   this section warns about is real and accepted. The alternative asks an
>   editor to create a Person row for every grip before crediting one, and
>   the repair stays additive — a nullable `person` FK, backfilled by name.
> - **Accolades are structured** (`body`, `award`, `category`, `year`,
>   `outcome`), because film awards turned out to have a standard shape after
>   all. The "unknowable until items are entered" caution held right up until
>   items were entered.
> - **Technical specs are named columns, not key/value rows** — a new spec
>   costs a migration, in exchange for every film describing the same things
>   in the same words.
> - **Trailers are embeds, never uploads.** See `MovieVideo`: the URL is
>   parsed to a provider and id and rebuilt against a host chosen in the
>   model, so the only thing the page can frame is a URL this project
>   constructed.
>
> Still deferred, unchanged: Person, Team, Press as a collection, Journal.


- Homepage COMPOSITION — / resolves as a Page for SEO, title and intro, but the hero, featured reel and CTA stay the hardcoded React in Home.jsx (which is self-declared placeholder markup whose only live data is the /api/health/ banner). A Homepage singleton with a hero asset, headline and ordered featured-Movie FKs is the obvious next model. This is a stated scope cap, not coverage — the draft left the single highest-traffic route falling between modelled and deferred.
- Team / Person / Department — no model. /about/team ships as a Page. Every field (name, role, department, photo, bio) is inferred from the single nav line 'Directors, producers and crew' with no page component to constrain it. Promote when a real roster exists.
- Credit — deferred WITH Person, deliberately, rather than shipping with a free-text name that drifts the first time one director is credited twice. Movie detail ships without credits.
- Press / awards / festival selections — no model. /about/press ships as a Page. The one-line evidence is 'Coverage and festival runs'; whether outlet, headline, result and festival_name are the right columns is unknowable until items are entered.
- Journal — no model, and no committed URL shape. /about/journal ships as a Page. The per-post route /about/journal/{slug} is not among the 39 the frontend enumerates, so the backend declines to invent it.
- Careers / JobOpening — no model, and consequently the footer's 'Hiring' badge stays an editable CharField rather than a derived open-roles count. Deriving it would hard-couple /api/footer/ to a table that does not exist; the field supports derivation later as an opt-in per row.
- Facility — no model. One size string on one featured card is not a collection. /about/facilities is a Page and /services/facilities is its alias.
- Long-form service copy — ServiceOffering.body ships empty on all eight rows. No such copy exists anywhere in the repo and writing it is not a backend task; the field is there for an editor to fill.
- Rich text and HTML sanitisation — body fields are Markdown TextFields rendered client-side. No editor, no sanitiser, no image-in-body story. This is the single place a CMS-shaped answer is plainly ahead, and it is contingent on the editor question above.
- Response caching — CACHES exists solely for throttle state. No cached chrome responses; ETag off a version counter instead, because a cache round trip is not obviously cheaper than a handful of local WAL reads.
- File upload on /contact/submissions — api.js sets Content-Type: application/json on every body, so multipart is not expressible through the shipped transport without a frontend change, and accepting unsolicited scripts is a malware and retention surface nobody has asked to staff.
- A combined /api/chrome/ endpoint, a standalone /api/brand/, and token/JWT auth — all rejected with reasons recorded in decisions rather than left open.
- Draft/publish workflow beyond is_published, scheduled publishing, revision history, i18n, and sitemap/robots endpoints — no evidence in the frontend for any of them.
- Movie detail extras: cast, crew, runtime display, trailers, festival selections, related press. Only title, format, release window and poster are evidenced by the one detail link the frontend actually renders.
- A staff group / permission model for the 'editor' — the admin ships with stock superuser access. Scoped editor permissions are contingent on the editor question in openQuestions; if the answer is 'no non-developer editor', the group never needs to exist.

## Open questions — these need your answer

1. Confirm or override the M0-recorded deploy assumption: the API is same-origin from the browser's point of view, via a reverse-proxy path. That is what vite.config.js already does in dev and the only branch where the shipped api.js works unchanged, so M6 is sequenced behind a recorded answer rather than an open one — but .env.example documents an absolute https://api.cryptidfilms.com as an option, and if that is the real plan the README's branch (b) or (c) settings delta applies instead. The same answer decides whether /admin/ is publicly reachable and whether a reverse proxy serves /media/ at all.

2. Is there a non-developer editor, or is this site edited by you? If nobody but a developer will ever open /admin/, M2's eleven chrome tables and M3's Page rows are over-built and the same endpoints could be served from Python constants — the API shape and all the frontend work would be identical. It also decides whether Page.body staying a Markdown textarea is acceptable or whether a rich-text editor plus an HTML sanitiser needs to enter the lockfile. This gates architecture, not just ergonomics, so it wants an answer before M2 rather than at the end.

3. Must contact submissions reach a real mailbox at launch, or is the admin inbox enough initially? If real SMTP is needed at M6, the MAILERS credentials and the four desk routing addresses are a blocker for that milestone; if the changelist suffices, M6 ships on the console backend and SMTP becomes an ops task.

## Rationale and verification notes

THE SPINE IS UNCHANGED AND THE REASONING STANDS. Catalogue-First, narrowed: eleven small chrome tables, one flat Page table, a real Movie catalogue on three independent axes, eight transcribed ServiceOfferings, one Submission table. Nothing about that survived the critiques damaged — all three reviewers attacked sequencing and acceptance criteria, not shape, and two said so explicitly. What follows is what changed, what I verified myself, and the two places a critic was wrong.

THE ONE BLOCKING DEFECT, AND THE FIX. Both stack reviewers found the same thing and they are right: M2's chrome models declared ForeignKey('pages.Page') and ForeignKey('films.Movie') while pages ships in M3 and films in M4. I reproduced it against this project's own settings — a model with ForeignKey('pages.Page', null=True) returns `fields.E300 | Field defines a relation with model 'pages.Page', which is either not installed, or is abstract.` from Model.check(). Nullability is irrelevant; the target app must be in INSTALLED_APPS at makemigrations/migrate/check time. My draft's claim that 'M2 has NO dependency on M3' was true for seed data and false for schema, and I conflated the two. FIX: M2's chrome migration carries NO relational columns — every link holds only href_override, a plain CharField. chrome/migrations/0002_link_page_fks.py (written in M3, dependencies=[('pages','0001_initial')]) adds the four nullable page FKs; chrome/migrations/0003_navfeature_movie.py (written in M4, depends on films 0001) adds NavFeature.movie. The hybrid-FK decision survives intact and now actually compiles: M2 is exact on literal strings, M3/M4 make the links referential, and the unchanged M2 gate is what proves derivation emits identical strings. LegalLink.page also becomes null=True with label_override and href_override like every other link type — as drafted it was non-nullable, which would have made M2's own footer `legal` array unseedable and failed the milestone's only gate.

THE SECOND BLOCKING DEFECT: THE M3 ACCEPTANCE GATE. 'Walks all 38 paths and asserts 200' against /api/pages/ is false by construction — pages owns 20 of the 39 routes and by design never owns the other 19. That is exactly the defect I rejected P2 for, reproduced. FIX: the route-to-owner table is now a first-class deliverable (decisions, 'Which endpoint owns each of the 39 routes?'), M3's gate is narrowed to the 20 pages-owned routes, and the full 39-route walk moves to M7 where every owner exists. That is the only milestone where it can pass.

THE COUNT IS 39, NOT 38. Enumerated from the two data modules: `grep -ohE "href: '[^']*'" data/navigation.js data/footer.js | grep -v '^https' | sort -u | wc -l` returns 39. The brief and my draft both said 38. Stated once; 39 is used everywhere below.

FOUR MORE FIXES FROM EVIDENCE I RE-RAN MYSELF, NOT FROM PROSE. (1) transaction.on_commit: DATABASES['default'] has no ATOMIC_REQUESTS and I confirmed connection.in_atomic_block is False outside a block and that on_commit then runs the callback immediately — so the draft's 'a dead SMTP server costs a delayed email and never a lost enquiry' was simply false. The view now wraps the save in transaction.atomic(), passes robust=True (the actual protection — a non-robust callback is re-raised after commit and 500s the submitter on a row that is already saved), sets fail_silently and an SMTP socket timeout, and the test uses captureOnCommitCallbacks. (2) ETag vs the CSRF cookie: I built both decorator orderings and drove them. With condition() outermost the revalidation returns `304 csrftoken=False`; with ensure_csrf_cookie outermost it returns `304 csrftoken=True`. The order is load-bearing and the draft never stated it. Both chrome endpoints pin ensure_csrf_cookie outermost and send Cache-Control: private, no-cache, and a test asserts the 304 still carries Set-Cookie. (3) NUM_PROXIES: api_settings.NUM_PROXIES prints None, and throttling.py:33-40 then returns the raw X-Forwarded-For header verbatim — one `curl -H 'X-Forwarded-For: <random>'` per request defeats the 5/hour limit entirely. Set explicitly in M0 and pinned by a forged-header test. (4) handler404 under DEBUG: .env sets DJANGO_DEBUG=True and Django routes Http404 to technical_404_response whenever DEBUG is on, so the draft's own M0 curl check could not pass and every frontend developer would keep hitting the unguarded JSON.parse all build long. A catch-all `re_path(r'^api/.*$', api_not_found)` resolves to a real view and is therefore JSON under both DEBUG states, and api.js gets the two-line try/catch that is the actual fix — the draft treated a frontend problem as backend-only.

WHERE I IMPROVED ON A CRITIQUE RATHER THAN COMPLYING WITH IT. Reviewer 1 asked for a three-entry exception list on the M2 gate, including comparing featured.image 'against a two-key shape'. Two serializer variants is strictly better than an exception: AssetSerializer emits {src, alt, width, height} for brand.logo (navigation.js:16-21 carries all four) and AssetRefSerializer emits exactly {src, alt} for NavFeature.image (navigation.js:110-113 carries exactly two, and MegaPanel.jsx:115-116 hardcodes width=320 height=200). The shape is then structurally correct rather than excused, and the exception list collapses to two entries: image `src` VALUES (absolute-and-resolvable instead of equality) and the footer's deliberately additive `brand` key (popped, then asserted against the navigation fixture's brand). Everything else — absent featured, the omitted badge key, the nested promo.link, the plain-string address array — is strict equality.

A SELF-INFLICTED COLLISION NO CRITIC CAUGHT. The draft minted the anti-bot timing token inside the /api/navigation/ payload while also putting ETag revalidation on that endpoint. A 304 carries no body, so the client replays the CACHED body and its stale token — every revalidated page load would hand the contact form an expired token and 400. The token now ships from GET /api/contact/desks/, which the contact page fetches anyway and which is Cache-Control: no-store. The M6 test drives GET → POST → GET-with-If-None-Match (304) → POST and asserts the second POST is 201.

TWO PLACES A CRITIC IS WRONG, AND I AM KEEPING MY POSITION. (a) Reviewer 1 files the footer's additive `brand` key as part of a blocking gate defect. The key is additive on purpose and documented as such: Footer.jsx:1 imports brand from '@/data/navigation' today, a JS destructure ignores extra keys, and duplicating a four-field object removes a cross-endpoint render dependency. It is a gate-specification gap, not a design error, and the fix is one line in the exception list — not a change to the payload. (b) Two reviewers call the 'two separate cache clients' test vacuous and they are right about the test; locmem.py has `_caches = {}` at module scope with `self._cache = _caches.setdefault(name, OrderedDict())`, so two handles share one dict. But both then imply the cache DECISION needs re-justifying. It does not — settings.CACHES prints the LocMemCache default, so a 5/hour bucket really is per-worker and reset on reload. The decision stands; only its evidence is replaced, with a settings assertion plus a behavioural override_settings throttle test.

ALSO STILL TRUE, AND STILL DROPPED. MEDIA_URL prints '/media/' from the live settings (routed through _add_script_prefix), and DEFAULT_AUTO_FIELD prints django.db.models.BigAutoField with nothing set in the project. All three original proposals wanted to 'fix' both. Both remain no-ops, both are recorded in the README as verified-and-rejected, and hardcoding the MEDIA_URL slash would actively break a SCRIPT_NAME subpath deploy.

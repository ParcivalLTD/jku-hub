# myJKU (https://my.jku.at) - static, unauthenticated recon

Date: 2026-11-27 (requests made 13:32-13:38 UTC). Purpose: map the myJKU backend before the authenticated HAR capture for JKU Hub.
Raw artefacts (outside the project): `R:\claude-tmp\claude\4ca96dec70eff789\4561bd79-f2a4-417e-93be-77eee17dd567\scratchpad\myjku-static\`

## Evidence labels

| Label | Meaning |
|---|---|
| **VERIFIED-LIVE** | A GET I sent today. The URL and status are given. |
| **FROM-BUNDLE** | Found in the live JS bundle. **No claim has this label**, because the bundle is behind login (see below). |
| **UNVERIFIED** | Inference or indirect evidence. A sub-tag says where it comes from: |
| - ARCHIVE-INDEX | Wayback Machine CDX index of `my.jku.at/*`. It gives the URL, capture time, and the HTTP status/MIME the crawler saw in 2022-2024. Only the index was read. The archived file contents were **not** downloaded (see "Gaps"). |
| - PRIOR-ART | Third-party open-source client `jku-notion-sync` (commits 2026-04-28 to 2026-11-14). It calls the live myJKU API with a logged-in Playwright browser. File and snippet are quoted. It is current, but I did not check it myself. |
| - PUBLIC-DOC | Official JKU pages (help.jku.at FAQ, jku.at/studium/studierende/myjku). |
| - INFERENCE | My reasoning. |

## 1. Summary

- **Everything on `my.jku.at` is behind login, except `/manifest.webmanifest` and the Shibboleth SP handlers.** This includes the HTML shell, every JS bundle, `/robots.txt` and `/favicon.ico`. A request without a session gets a `302` to the JKU Shibboleth IdP (SAML 2.0). The live bundle cannot be read without logging in, so there are no FROM-BUNDLE results.
- **Auth is SAML2 / Shibboleth with a cookie session, not OIDC/OAuth2.** The SP entityID is `https://my.jku.at/shibboleth-sp` and the IdP is `https://shibboleth.im.jku.at/idp`. No bearer tokens or JWTs were seen anywhere.
- **The API is same-origin JSON under `/api2/...`** (current, PRIOR-ART). Older builds used `/api/secure/...` (2022, ARCHIVE-INDEX). An unauthenticated API GET gets a **302 to the IdP, not a 401**, even with `Accept: application/json` (VERIFIED-LIVE). Session expiry therefore has to be detected from the redirect or an HTML content-type.
- **Framework: Angular CLI build (high confidence for 2022-2024 builds, INFERENCE for the current build).** The evidence is the file naming `main-es2015.<hash>.js` (2022) and then `main.<16hex>.js` / `runtime.*` / `polyfills.*` / `common.*` / numeric lazy chunks (2023-2024), plus `manifest.webmanifest` and the `assets/` layout. It is a PWA with web push.
- **Endpoints found: 7 app endpoints** (2 current `/api2`, 4 legacy `/api/secure`, 1 config JSON), plus 6 Shibboleth/infra endpoints and **19 SPA routes**. The endpoints for week, grades, ECTS, documents, push subscription and calendar subscription are not yet known. The capture checklist in section 8 is built to trigger them.

## 2. What is reachable without auth (redirect chain)

| # | Request | Result | Evidence |
|---|---|---|---|
| 1 | `GET https://my.jku.at/` | `302` -> `https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO?SAMLRequest=...&RelayState=ss:mem:<sha256>&SigAlg=rsa-sha256&Signature=...`. Headers: `server: istio-envoy`, `Set-Cookie: _opensaml_req_ss:mem:<hash>=...; secure; HttpOnly; SameSite=None`, `cache-control: private,no-store` | VERIFIED-LIVE (302) |
| 2 | IdP `.../SAML2/Redirect/SSO?SAMLRequest=...` | `302` -> `/idp/profile/SAML2/Redirect/SSO?execution=e1s1`, `Set-Cookie: __Host-JSESSIONID=...`, `Server: Apache`, CSP `frame-ancestors jku.at *.jku.at` | VERIFIED-LIVE (302) |
| 3 | IdP `...?execution=e1s1` | `500` "JKU Login Service - Stale Request". curl does not keep cookies across hops. A real browser would get the login form here. | VERIFIED-LIVE (500) |
| - | `/robots.txt`, `/favicon.ico`, `/manifest.json`, `/ngsw.json`, `/version.json`, `/assets/config.json`, `/assets/config/feature-flags.json`, `/api2/version` | all `302` to the IdP (same as #1). The 302 body is an Apache "302 Found / The document has moved" page in iso-8859-1. | VERIFIED-LIVE (302 each) |
| - | `/manifest.webmanifest` | **`200`** (`application/octet-stream`, 2640 B). Browsers fetch the manifest without credentials, so it is exempt from login. | VERIFIED-LIVE (200) |
| - | `/Shibboleth.sso/Metadata` | **`200`** (`application/samlmetadata+xml`) | VERIFIED-LIVE (200) |

The decoded `SAMLRequest` (AuthnRequest) says: `AssertionConsumerServiceURL="https://my.jku.at/Shibboleth.sso/SAML2/POST"`, `Issuer=https://my.jku.at/shibboleth-sp`, `ProtocolBinding=HTTP-POST`, `NameIDPolicy AllowCreate="1"`. Source: VERIFIED-LIVE (the Location header of #1).

**How this changed over time.** In 2022-2024 the SPA shell was served publicly. The SPA then sent the user to `/Shibboleth.sso/Login?target=<route>` itself, and the API answered `401`. ARCHIVE-INDEX examples: `https://my.jku.at/calendar 20231130222342 200 text/html`, `https://my.jku.at/Shibboleth.sso/Login?target=%2Fcalendar ... 302`, `https://my.jku.at/api/secure/student 20221009120629 401`. The last public shell in the archive is from 2024-12-02 (`/course/search`, `main.f50b7cedbf96ceb2.js`). Today the login gate sits at the edge (Envoy + mod_shib) for every path.

## 3. Framework and hosting facts

| Fact | Detail | Evidence |
|---|---|---|
| Edge | Istio service mesh (Kubernetes): `server: istio-envoy`, `x-envoy-upstream-service-time` | VERIFIED-LIVE |
| SP | Shibboleth SP 3.x (mod_shib on Apache httpd behind Envoy). Signs: the `_opensaml_req_ss:mem:` relay-state cookie, the Apache-style 302 body, and the `/Shibboleth.sso/*` handlers | VERIFIED-LIVE (headers + metadata) |
| IdP | Shibboleth IdP (Spring Web Flow `execution=e1s1`, `__Host-JSESSIONID`) at `shibboleth.im.jku.at`. The login form is reportedly the "JKU Access" page with fields `#Ecom_User_ID`, `#Ecom_Password` and `#loginButton2` (a span, not a submit button). These are NetIQ-style names. | VERIFIED-LIVE (IdP) / PRIOR-ART `src/auth.ts`: `const username = page.locator('#Ecom_User_ID')` |
| Framework | Angular CLI output naming: `main-es2015.888d7608a00c9f0bce4e.js` and `runtime-es2015.*` (2022, CLI <= 11 differential loading). Then `main.f50b7cedbf96ceb2.js`, `runtime.45711a24de4052c8.js`, `polyfills.*.js`, `common.*.js`, `styles.*.css`, and numeric lazy chunks such as `469.ab86cd658f6e5382.js` (2023-2024, CLI 12+/webpack 5). There were about 25 lazy chunk IDs, which fits about one chunk per routed feature module. | ARCHIVE-INDEX (inferred from naming) |
| Current build | Unknown. It could still be webpack, or the Angular esbuild builder (`main-<HASH>.js`, `chunk-<HASH>.js`). | UNVERIFIED |
| Routing | Hash routing in 2022 to 2023-09 (`/Shibboleth.sso/Login?target=%2F%23%2Fhome`). Path routing from 2023-11 on (`target=%2Fcalendar`). Unknown paths fell back to `index.html`: the archived `/.well-known/openid-configuration` and `/.well-known/assetlinks.json` were `200 text/html`, i.e. the SPA shell and not real documents. | ARCHIVE-INDEX |
| PWA manifest | `"name":"myJKU"`, `"id":"/"`, `"start_url":"/"`, `"display":"standalone"`, `"display_override":["window-controls-overlay"]`, `"launch_handler":{"client_mode":"navigate-existing"}`, `"scope_extensions":[{"origin":"https://*shibboleth.im.jku.at"}]`, icons under `assets/icons/pwa/myJKU_app_yellow*.{svg,png}` | VERIFIED-LIVE (`/manifest.webmanifest` 200) |
| Service worker | Must exist, because web push is a feature. Its file name is unknown: `/ngsw.json` returns 302 (behind login), which neither confirms nor rules out Angular's SW. | UNVERIFIED |
| Runtime config | `assets/config/feature-flags.json` existed in 2022 (`200 application/json`). Today it is behind login (302). No `env.js` or `config.json` was found. | ARCHIVE-INDEX + VERIFIED-LIVE (302) |
| Fonts/styling | Montserrat (`assets/fonts/static/Montserrat-Regular.ttf`, `Montserrat-Medium.*.ttf`) | ARCHIVE-INDEX |

## 4. Auth flow

1. Browser opens `https://my.jku.at/<anything>`. With no `_shibsession_*` cookie, Envoy/mod_shib answers `302` with a signed SAML AuthnRequest (HTTP-Redirect binding) to `shibboleth.im.jku.at`. It also sets `_opensaml_req_ss:mem:<hash>`, which keeps the original URL server-side. *VERIFIED-LIVE*
2. The IdP shows the JKU login form (k-number + password, possibly MFA). The IdP keeps its own session (`__Host-JSESSIONID`, and probably `shib_idp_session`). *VERIFIED-LIVE for `__Host-JSESSIONID`; the rest is UNVERIFIED*
3. The IdP POSTs a SAMLResponse to `https://my.jku.at/Shibboleth.sso/SAML2/POST`. The SP then sets the session cookie (standard name `_shibsession_<hash>`, HttpOnly/Secure) and 302s back to the RelayState URL. *ACS URL is VERIFIED-LIVE (metadata/AuthnRequest); the cookie name is UNVERIFIED (Shibboleth default)*
4. The SPA calls `/api2/...` same-origin and the browser attaches the cookie automatically. PRIOR-ART loads API URLs directly in a logged-in Playwright context with no extra headers. *PRIOR-ART `src/jku.ts`: ``const url = `${JKU_BASE}/api2/calendar/cockpit/moodle/calendar?fromDate=...``*
5. When the session has expired, API calls return `302` to the IdP (HTML), not `401`. PRIOR-ART detects expiry from the content-type: `const isJson = contentType.includes('json')`. *VERIFIED-LIVE (`/api2/version` + `Accept: application/json` gives 302) + PRIOR-ART*

The following were **not** observed: OIDC/OAuth2 (no issuer, client_id, scopes, PKCE or `/.well-known/openid-configuration`), JWT bearer tokens, or tokens in local/session storage. *VERIFIED-LIVE that the paths are behind login; for 2024, ARCHIVE-INDEX shows `.well-known/openid-configuration` was just the SPA shell.*

Open questions for the capture:
- Does the app also set its own cookie (e.g. `JSESSIONID`/`SESSION`)?
- Is there a CSRF token pair (`XSRF-TOKEN` cookie plus `X-XSRF-TOKEN` header, the Angular `HttpClientXsrfModule` + Spring default) on writes?
- Session lifetime: the Shibboleth SP defaults are 8 h lifetime and 1 h idle timeout, and the IdP default is 60 min idle. All of these are *UNVERIFIED* for JKU.

**Headless option (UNVERIFIED, investigate later):** the SP metadata lists an **ECP/PAOS ACS**, `https://my.jku.at/Shibboleth.sso/SAML2/ECP`. If the IdP allows SAML ECP (`/idp/profile/SAML2/SOAP/ECP`), a non-browser client could log in. MFA or an IdP policy may block this. Otherwise, reuse a persistent browser profile, as PRIOR-ART does.

Other SP handlers (VERIFIED-LIVE from metadata): `/Shibboleth.sso/Login` (RequestInitiator), `/Shibboleth.sso/SAML2/POST-SimpleSign`, `/Shibboleth.sso/SAML2/Artifact`, `/Shibboleth.sso/Artifact/SOAP`, and `/Shibboleth.sso/SLO/{SOAP,Redirect,POST,Artifact}`. The standard logout `/Shibboleth.sso/Logout` is *UNVERIFIED*.

## 5. Endpoint table

Base: same origin `https://my.jku.at`. There is no separate API host, no KUSSS bridge host and no GraphQL in anything I could see. Moodle deep links come back inside the data (`moodleUrl`).

| Method | Path | Feature | Purpose guess | Evidence |
|---|---|---|---|---|
| GET | `/api2/calendar/cockpit/moodle/calendar?fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD` | Cockpit / calendar / Moodle | Moodle calendar items (assignment due dates, quizzes) shown in the Cockpit and calendar. Returns a JSON **array**. Known fields: `id`, `courseClassVariantTitle`, `courseClassVariantTitleMoodle`, `begin` (Europe/Vienna local time, no offset), `eventType` (e.g. `DUE`), `groupType` (e.g. `ASSIGN`), `moodleUrl`, `courseNr`, `courseSubtitle` | UNVERIFIED (PRIOR-ART `src/jku.ts`, `src/auth.ts`) |
| GET | `/api2/exam/course?selected=CURRENT` | Exams | The user's exams/registrations for the current term. Deeply nested JSON whose exact shape is unknown. PRIOR-ART has to search nested arrays for `examDate*`, `courseNr`, `courseClassVariantTitle`. `selected` probably also takes other term selectors. | UNVERIFIED (PRIOR-ART `src/exams.ts`: `const EXAMS_URL = 'https://my.jku.at/api2/exam/course?selected=CURRENT'`) |
| GET | `/api/secure/student` | User/profile | Student master data (name, matriculation number, studies). 2022 path, may now live under `/api2`. | UNVERIFIED (ARCHIVE-INDEX 2022-10-09, `401`) |
| GET | `/api/secure/essentials/messages?page=0&size=20` | Notifications | Paged notification list (Spring-style `page`/`size`) | UNVERIFIED (ARCHIVE-INDEX 2022-12-16, `401`) |
| GET | `/api/secure/essentials/messageCount?muteStates=UNREAD` | Notifications | Unread count for the bell badge. Messages have a read/mute state, so writes probably exist (mark read). Likely polled. | UNVERIFIED (ARCHIVE-INDEX 2022-12-16, `401`) |
| GET | `/api/secure/essentials/notificationUserSettings` | Notifications / settings | The user's notification/push preferences. A write counterpart is likely. | UNVERIFIED (ARCHIVE-INDEX 2022-10-11, `401`) |
| GET | `/assets/config/feature-flags.json` | Config | Static feature flags loaded at app start | UNVERIFIED (ARCHIVE-INDEX 2022-12-16 `200 application/json`); now behind login: VERIFIED-LIVE 302 |
| GET | `/api2/version` | (probe) | A guessed version endpoint. It is behind login, so whether it exists is unknown. | VERIFIED-LIVE 302 |
| GET | `/manifest.webmanifest` | PWA | Web app manifest | VERIFIED-LIVE 200 |
| GET | `/Shibboleth.sso/Metadata` | Auth | SP SAML metadata | VERIFIED-LIVE 200 |
| GET | `/Shibboleth.sso/Login?target=<url-encoded route>` | Auth | Starts an SSO session. The SPA used it until 2024. | UNVERIFIED (ARCHIVE-INDEX, `302`) + VERIFIED-LIVE (in metadata) |
| POST | `/Shibboleth.sso/SAML2/POST` | Auth | SAML ACS (IdP -> SP). Browser only; never script it. | VERIFIED-LIVE (metadata, AuthnRequest) |

**Expected but not yet seen** (all UNVERIFIED/INFERENCE; the naming is guessed from the `/api2/<domain>/...` pattern). These are the targets for the capture:

| Feature | Expect something like | Trigger page |
|---|---|---|
| My Week / timetable | `/api2/calendar/cockpit/...` (course appointments with room, time and changes), or `/api2/calendar/...?fromDate&toDate` | Cockpit "Meine Woche", `/calendar` |
| Semester progress | a Cockpit widget endpoint (weeks elapsed) | Cockpit |
| Courses | `/api2/course/assigned?term=2026W`, `/api2/course/detail/{courseId}/{term}`, `/api2/course/search?...` | `/course/assigned`, `/course/detail/:id/:term`, `/course/search` |
| Grades | `/api2/grade...` | `/grades` |
| ECTS / curriculum | `/api2/subject...` or `/api2/study...` (ECTS per subject, StEOP) | `/subject`, Cockpit progress |
| Documents | `/api2/document/...` (PDF generation) | `/myDocuments/*` |
| Fees | `/api2/fee...` | `/fee` |
| News | `/api2/news?...`, `/api2/news/{id}` | `/news`, `/news/details/:id` |
| Notifications | `/api2/...messages`, `...messageCount` (the `/api2` versions of the `essentials` endpoints) | bell icon |
| Push | the VAPID public key fetch, plus subscription register/unregister (holds the browser `PushSubscription` endpoint, e.g. `fcm.googleapis.com/...`), plus an iOS device registration for the "myJKU Push Benachrichtigungen" app | bell -> gear |
| Calendar export | `/api2/calendar/abo...`, which returns or creates a tokenised iCal URL | `/calendarAbo` |
| Settings | `/api2/settings/...` for email topics, preferred study, study extent | `/settings/*` |

## 6. State-changing calls (gate behind explicit confirmation; JKU Hub should never call them)

None of these is confirmed yet. All are INFERENCE, with evidence noted. JKU Hub is read-only and should keep a deny-list for every non-GET method plus the items below.

| Action | Why it probably exists | Evidence |
|---|---|---|
| Mark notification(s) read / mute | The `muteStates=UNREAD` filter implies per-message state. **Opening the bell panel may mark items read automatically.** | ARCHIVE-INDEX + INFERENCE |
| Update notification preferences | `notificationUserSettings` GET implies a PUT/POST | ARCHIVE-INDEX + INFERENCE |
| Push subscribe / unsubscribe (per device) | FAQ: bell -> gear -> enable push, on each device | PUBLIC-DOC |
| Settings writes: `emailTopics`, `preferredStudy`, `studyExtent` | Settings routes exist | ARCHIVE-INDEX routes |
| Create / reset calendar subscription link | `/calendarAbo` route; such a link is usually a secret token URL | ARCHIVE-INDEX + INFERENCE |
| Exam registration / deregistration | The FAQ says KUSSS is *preferred* for registration, but lists checks myJKU performs (exam attempts, StEOP, re-sit window, enrolment status). These checks suggest myJKU can register too. | PUBLIC-DOC + INFERENCE |
| Course registration (from course search) | `/course/search` route | ARCHIVE-INDEX + INFERENCE |
| Attendance check-in via QR (MedUni/Cardea courses) | FAQ: scanning the QR opens myJKU and you confirm attendance | PUBLIC-DOC |
| Course evaluation submit ("E" marker) | FAQ: "E" = participant evaluation available | PUBLIC-DOC + INFERENCE |
| Document generation (`/myDocuments/*`) | Probably a GET, but it may issue or log an official document | INFERENCE |
| Logout / SLO | `/Shibboleth.sso/SLO/*`; it ends the session | VERIFIED-LIVE (metadata) |

## 7. SPA route list

From ARCHIVE-INDEX (2023-11 to 2024-12 builds) and PUBLIC-DOC menu names. The current 2026 build may have renamed routes; confirm in the capture.

| Route | Page | Evidence |
|---|---|---|
| `/home` | Cockpit (start page: Meine Woche, Semesterfortschritt, notifications) | ARCHIVE-INDEX 2023-11-27 + PUBLIC-DOC |
| `/calendar` | Kalender (courses, exams, Moodle assignments/quizzes) | ARCHIVE-INDEX 2023-11-30 + PUBLIC-DOC |
| `/calendarAbo` | Calendar subscription / iCal export | ARCHIVE-INDEX 2024-03-31 |
| `/course/assigned` and `?term=2022W/2022S/2023S` | My courses (LVA) per term | ARCHIVE-INDEX 2023-12/2024-01 |
| `/course/detail/:courseId/:term` (`?tab=1` etc.) | Course detail with tabs (e.g. "Unterlagen"), Moodle "M" icon. Example: `/course/detail/343308/2022W` | ARCHIVE-INDEX 2024-01-19 + PUBLIC-DOC |
| `/course/search` | Course search | ARCHIVE-INDEX 2024-12-02 |
| `/exam` | Prüfungen | ARCHIVE-INDEX 2023-12-03 |
| `/grades` | Noten | ARCHIVE-INDEX 2023-12-03 |
| `/subject` | Subjects / curriculum (probably ECTS per subject) | ARCHIVE-INDEX 2023-12-03 |
| `/fee` | Tuition/ÖH fee | ARCHIVE-INDEX 2024-03-31 |
| `/news`, `/news/details/:id` | University news | ARCHIVE-INDEX 2024-01/03 |
| `/myDocuments/studySheet` | Studienblatt | ARCHIVE-INDEX 2023-11-30 |
| `/myDocuments/studyConfirmation` | Studienbestätigung | ARCHIVE-INDEX 2023-11-30 |
| `/myDocuments/academicSuccess` | Studienerfolgsnachweis | ARCHIVE-INDEX 2023-12-03 |
| `/myDocuments/selectiveStudySuccess` | Selective success record | ARCHIVE-INDEX 2024-01-21 |
| `/settings/emailTopics` | Email notification topics | ARCHIVE-INDEX 2023-12-03 |
| `/settings/preferredStudy` | Preferred study programme | ARCHIVE-INDEX 2023-12-03 |
| `/settings/studyExtent` | Study extent settings | ARCHIVE-INDEX 2023-12-03 |
| (legacy) `/#/home`, `/#/course?term=2023S` | 2022-2023 hash routes | ARCHIVE-INDEX |
| (unknown path) | Attendance QR landing (MedUni) | PUBLIC-DOC |

## 8. Click-through checklist for the authenticated capture

**Setup:**
- Use Chrome/Edge DevTools on the Network tab. Turn on "Preserve log" and "Disable cache", and choose filter "All", so you catch Doc, Fetch/XHR, WS and the redirects.
- Log in by hand. Capture from the very first `my.jku.at` request so you see the `Shibboleth.sso/SAML2/POST` and `Set-Cookie` names.
- Export with **"Export HAR (sanitized)"**, or strip `Cookie`/`Set-Cookie`/`SAMLResponse` before saving anything into the project.
- Do **not** click anything in section 6.

1. **Login landing / Cockpit** (`/home` or `/`): note the first API burst (profile, cockpit, Meine Woche, Semesterfortschritt, notifications count, feature flags/config).
2. **Meine Woche**: go to the previous and next week. Capture the date-range parameters. Open one course appointment, look at the "zu Moodle wechseln" link target, but don't follow it.
3. **Bell icon**: open the notification list. Watch for any automatic POST/PUT/PATCH (mark-read). Scroll to trigger pagination.
4. **Bell -> gear (push settings)**: view only. Note the GET for settings and any VAPID key request. **Do not toggle.**
5. **Application tab**:
   - Service Workers: record the script URL and scope.
   - Manifest.
   - Storage: list the localStorage/sessionStorage/IndexedDB keys only, not their values.
   - Cookies: list names and attributes only (`_shibsession_*`, any `XSRF-TOKEN`/`JSESSIONID`).
   - Push messaging: check whether a subscription already exists.
6. **Kalender** (`/calendar`): switch month and week views and move forward one month. Check whether Moodle items come from `/api2/calendar/cockpit/moodle/calendar`.
7. **Kalender-Abo** (`/calendarAbo`): view only. Note whether the iCal URL is shown via a GET. **Do not create or reset it.**
8. **LVA / my courses** (`/course/assigned`): switch the term dropdown to a past semester.
9. **Course detail** (`/course/detail/:id/:term`): click **every tab** (Termine, Unterlagen, Prüfungen, ...). Note how the Moodle "M" link is built.
10. **Course search** (`/course/search`): run one search. **Don't register.**
11. **Prüfungen** (`/exam`): look at the list and one exam detail. Compare with `/api2/exam/course?selected=CURRENT`. Try other term selectors in the UI. **Don't click Anmelden/Abmelden.**
12. **Noten** (`/grades`): list, and the detail view if there is one.
13. **ECTS / Studienfortschritt / Fächer** (`/subject` and any progress page): capture the ECTS totals and the per-subject structure.
14. **Meine Dokumente** (`/myDocuments/*`): open each page. For PDFs, note the request URL and content-type. You don't need to save the PDFs.
15. **Studienbeitrag** (`/fee`), **News** (`/news` plus one detail).
16. **Settings** (`/settings/*`, profile/user menu): view only.
17. **Idle test**: leave the Cockpit open and focused for about 10 minutes. Record any periodic calls (polling interval), WebSocket (`WS` filter) or `text/event-stream` (SSE).
18. **Expiry test (optional)**: in a private window, call one `/api2/...` URL without cookies. Confirm the 302-to-IdP behaviour seen here, and look for any `401` JSON shape.
19. **Logout**: note the logout URL and whether SLO runs. Do this last.

What to record for each endpoint:
- method, full path and query
- request headers beyond cookies (`X-XSRF-TOKEN`, `Authorization`, custom `X-*`)
- status, content-type, a short JSON shape (keys only)
- which UI action triggered it

## 9. Gaps and how they could be closed

- **Live bundle not analysable:** every JS/HTML file is behind login (VERIFIED-LIVE 302), so there are no FROM-BUNDLE findings.
- **Archived bundle not downloaded:** the Wayback Machine has public copies of older bundles, e.g. `main.f50b7cedbf96ceb2.js` and `runtime.45711a24de4052c8.js` captured on 2024-12-02, and `main.976722eb17fcb79e.js` from 2024-03-31. My attempt to download them was **blocked by the session's permission classifier**, so I stopped. If you approve, a grep of the 2024-12 `main` and `common` chunks would give the full 2024 endpoint list, route config and push/VAPID code. It would be partly outdated compared with today's `/api2`.
- **Not executed:** no login, no form submission, and no discovered API endpoint called. In total I sent 11 GETs to `my.jku.at` (1 shell + 10 probes, including the 3 config/version probes), plus 2 to the IdP from following the first redirect, and 2 Wayback CDX index queries (one returned 503).

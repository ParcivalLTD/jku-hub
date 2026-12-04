# Prior art: open-source clients for KUSSS, myJKU, Moodle and Mensa (JKU Linz)

Desk research for JKU Hub, done 2026-11-27. Repositories were cloned with `git clone --depth 50` into a scratch folder and only **read**: nothing was built, installed, imported or run. Live checks were plain GETs without credentials, at most one per distinct URL and at least 3 s apart per host. Each GET was sent without cookies, except for the one IdP step noted in the appendix. No form was POSTed and nothing was logged into.

**Evidence tags used throughout**

| Tag | Meaning |
|---|---|
| `FROM-CODE` | Read in a repo. Cited as `repo/path:line` at the commit listed in section 1. |
| `VERIFIED-LIVE` | Seen in a live response on 2026-11-27. The URL, status and UTC time are in the appendix (section 8). |
| `UNVERIFIED` | Claimed by a README, a PR description, a search snippet or my own inference, and not confirmed. |

**Path abbreviations in citations**

- `anewjkuapp/…` means `marunjar/anewjkuapp:app/src/main/java/org/voidsink/anewjkuapp`. This is the upstream repo. The oeh-tnf repo is a stale fork of it.
- `anewjkuapp(oeh-tnf)/…` means the same path in the `oeh-tnf/anewjkuapp` fork.
- `jkumensaparser/…` means `src/main/java/me/nithanim/mensaparser`.
- `mensaparser/…` means `src/main/java/jkumensa/parser`.

Credentials and tokens found in repos are shown as `<redacted>`. That covers a store-review dummy login in anewjkuapp. CSRF tokens, SAML requests and sesskeys from live responses are also never reproduced here.

---

## 1. Repositories

| Repo | Exists? | HEAD studied / last commit | License (reuse) | Language | Covers | Staleness |
|---|---|---|---|---|---|---|
| [HasiKing007/Studo-](https://github.com/HasiKing007/Studo-) ("Studo+") | **No.** Clone gives "Repository not found". `github.com/HasiKing007/Studo-` and `/pull/7` return 404, and the profile shows 0 public repos (`VERIFIED-LIVE`). It was deleted or made private. Web-search snippets of its PRs are still indexed. | Not available. Indexed PRs #21 and #23 say "merged 2026-10-14" (`UNVERIFIED`). | Unknown | JS (Cloudflare Worker) + Python FastAPI (`UNVERIFIED`, snippet) | JKU Shibboleth login over plain `fetch`, KUSSS iCal link via `ical-multi-form-sz.action`, KUSSS "Prüfungen" page, Moodle calendar link, Mensa via OpenMensa | Code can't be inspected. All its claims below are `UNVERIFIED`. |
| [LeLunZ/pymoodle-jku-linz](https://github.com/LeLunZ/pymoodle-jku-linz) (PyPI `pymoodle-jku`) | Yes | `b25ce8d`, 2022-07-05. PyPI latest is 1.2.0, uploaded 2022-07-03 (`VERIFIED-LIVE`). | BSD-3-Clause (permissive, attribution) | Python | Moodle: Shibboleth login over HTTP, courses, grades, calendar, file/folder/stream/quiz download | **Broken.** Every URL uses `/jku/…`, which now returns 404 (`VERIFIED-LIVE`). |
| [oeh-tnf/anewjkuapp](https://github.com/oeh-tnf/anewjkuapp) | Yes. It is a **fork** (GitHub API `fork:true`). | `af94e87`, 2021-07-30 | GPL-3.0 | Java (Android) | Same as upstream, at its 2021 state | Stale. Use upstream. |
| ↳ upstream [marunjar/anewjkuapp](https://github.com/marunjar/anewjkuapp) (added) | Yes | `be936a3`, 2026-06-23. These are build and dependency updates. The KUSSS code was last touched 2023-12-26 within the cloned window. | GPL-3.0 (copyleft: don't copy code into a non-GPL project; re-implement from facts) | Java (Android) | KUSSS: SAML login, courses, grades, exams, curricula, iCal. Mensa scrapers, campus POIs/map, ÖH info. | Maintained for builds only. KUSSS logic is at least 3 years old. |
| [gciatto/moodlectl](https://github.com/gciatto/moodlectl) | Yes | `be2b50a`, 2026-10-16 (GitHub `pushed_at` 2026-11-21) | MIT per LICENSE file (GitHub reports NOASSERTION) | Python + Playwright | Generic Moodle 4.x/5.x CLI. Browser SSO/MFA login, AJAX via session, optional REST `wstoken`, forums, resources. Built for Unibo. **No JKU specifics.** | Active |
| [nithanim/jkumensaparser](https://github.com/nithanim/jkumensaparser) | Yes | `81357d5`, 2015-10-08 | LGPL-3.0 | Java | Mensa Classic/Choice (menu.mensen.at RSS/HTML), KHG, Raab (sommerhaus-hotel.at) | Dead. Sources moved or are gone. |
| ↳ [nithanim/mensaparser](https://github.com/nithanim/mensaparser) (same author) | Yes | `c9ef389`, 2019-02-25 | Apache-2.0 | Java | Newer JKU (menu.mensen.at) and KHG parsers, allergen codes | Dead |
| ↳ [nithanim/mensaapi](https://github.com/nithanim/mensaapi) | Yes | `b4fc951`, 2019-02-03 | Apache-2.0 | Java | Data model and JSON serialization for the above | Dead |
| [paul-b-at/jku-notion-sync](https://github.com/paul-b-at/jku-notion-sync) (found while searching) | Yes | `a6f9d05`, 2026-11-14. The login selectors were changed 2026-10-28. | MIT | TypeScript (Bun) + Playwright | **The most current reference.** myJKU `/api2/` JSON (Moodle deadlines, exams), Moodle session AJAX, Opencast via LTI, JKU login selectors as of late Oct 2026 | Active |
| [rechen-werk/Kilian](https://github.com/rechen-werk/Kilian) (found while searching) | Yes. **Archived.** | `65caa99`, 2023-03-31 | MIT | Python | Discord bot. KUSSS `published-calendar.action?token=` ICS, public course catalogue scraping. | Archived, but useful for the ICS format |

Other leads, not studied: the official commercial Studo app (closed source). jku-notion-sync mentions a sibling repo, "lecture-rip", that shares `src/moodle.ts`.

---

## 2. JKU SSO (Shibboleth)

### 2.1 Hosts and SPs (all `VERIFIED-LIVE`)

There is **one IdP, `shibboleth.im.jku.at`**. All three services are separate Shibboleth SPs. Each one redirects an anonymous protected request to `https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO?SAMLRequest=…&RelayState=…` with SAML2 HTTP-Redirect.

The AuthnRequests below were decoded locally:

| SP | entityID (Issuer) | ACS (SAMLResponse is POSTed here, HTTP-POST binding) | Entry that triggers SSO |
|---|---|---|---|
| KUSSS | `https://www.kusss.jku.at/shibboleth` | `https://www.kusss.jku.at/Shibboleth.sso/SAML2/POST` | `GET /Shibboleth.sso/Login` → 302 IdP. Any protected `.action` (e.g. `ical-multi-form-sz.action`) → 302 IdP. The page button is `GET /kusss/login.action?log=1`, seen in the index HTML (`#login_out form[name=loginform]`). |
| myJKU | `https://my.jku.at/shibboleth-sp` | `https://my.jku.at/Shibboleth.sso/SAML2/POST` | `GET https://my.jku.at/` → 302 IdP. `GET /api2/...` also → 302 IdP. |
| Moodle | `https://moodle.jku.at/shibboleth` | `https://moodle.jku.at/Shibboleth.sso/SAML2/POST` | `GET /login/index.php` → **303** `/auth/shibboleth/index.php` → 302 IdP |

Before the redirect, each SP sets a request-state cookie named `_opensaml_req_ss%3Amem%3A<hash>` (`VERIFIED-LIVE`).

A second host, `access.jku.at`, exists. It is a **NetIQ/Novell Access Manager** ("nidp"; cookies `JSESSIONID` and `UrnNovellNidpClusterMemberId`). `GET /nidp/app/login?locale=de` returns a **device-fingerprinting "recon" form**, `form#deviceRecon`, that auto-POSTs `deviceAttributes`, `fingerprint` and `firstTimeFingerprint` and loads `/nidp/javascript/deviceFingerprinting/…namFingerprint.min.js`. Only after that does it show the login (`VERIFIED-LIVE`). Search-indexed URLs on that host include `id=mfalogin` and `id=AAJKUMFA` (`UNVERIFIED`; MFA infrastructure exists, but whether it is enforced for students is unknown).

### 2.2 Login flow, step by step

| # | Request | Result / fields | Evidence |
|---|---|---|---|
| 0 | `GET https://www.kusss.jku.at/kusss/index.action` | 200, sets `JSESSIONID` and `language`. anewjkuapp does this "so you get a proper cookie". | `VERIFIED-LIVE`. `FROM-CODE anewjkuapp/…/kusss/KusssHandler.java:221-222` |
| 1 | `GET https://www.kusss.jku.at/Shibboleth.sso/Login` | 302 → `https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO?SAMLRequest=…&RelayState=…` | `VERIFIED-LIVE`. `FROM-CODE …/KusssHandler.java:89,225` |
| 2 | `GET` IdP `…/SAML2/Redirect/SSO?SAMLRequest=…` | 302 → `/idp/profile/SAML2/Redirect/SSO?execution=e1s1` (relative Location). Sets **`__Host-JSESSIONID`** (the IdP flow session). | `VERIFIED-LIVE` |
| 3 | `GET …/SSO?execution=e1s1`, **sending `__Host-JSESSIONID`** | 200, title "JKU Login Service - Loading Session Information". `<form name="form1" method="post" action="/idp/profile/SAML2/Redirect/SSO?execution=e1s1">` with hidden inputs `csrf_token`, `shib_idp_ls_exception.shib_idp_session_ss`, `shib_idp_ls_success.shib_idp_session_ss`, `shib_idp_ls_value.shib_idp_session_ss`, `shib_idp_ls_exception.shib_idp_persistent_ss`, `shib_idp_ls_success.shib_idp_persistent_ss`, `shib_idp_ls_value.shib_idp_persistent_ss`, `shib_idp_ls_supported`, `_eventId_proceed`. This is the Shibboleth IdP v4/v5 localStorage-read page. A browser auto-submits it with JS. | `VERIFIED-LIVE` |
| 4 | `POST` that form with `csrf_token`, `shib_idp_ls_success.*=true`, the others empty, `shib_idp_ls_supported=true`, `_eventId_proceed=""` | Next view (e1s2) is the credential page | `FROM-CODE …/KusssHandler.java:233-243`. Not checked live (no POSTs allowed). |
| 5 | `POST` credential page (`doc.location()`) with `j_username=<k-number>`, `j_password`, `_eventId_proceed=Login`, `csrf_token` (new token from step 4's page) | A localStorage-write page (e1s3) | `FROM-CODE …/KusssHandler.java:245-250`. **`UNVERIFIED` today, see 2.3.** |
| 6 | `POST` with `shib_idp_ls_exception.shib_idp_session_ss=""`, `shib_idp_ls_success.shib_idp_session_ss=false`, `_eventId_proceed=""`, `csrf_token` | An auto-submit page with `<form action=ACS>` containing `RelayState` and `SAMLResponse` | `FROM-CODE …/KusssHandler.java:252-263` |
| 7 | `POST` ACS (`form@action`, i.e. `https://<sp>/Shibboleth.sso/SAML2/POST`) with `RelayState` and `SAMLResponse` | SP sets its session cookie (`_shibsession_<hash>`) and redirects to the RelayState target. KUSSS then has an authenticated `JSESSIONID`. | `FROM-CODE …/KusssHandler.java:265-269`. The ACS URL is `VERIFIED-LIVE` from the AuthnRequest. |

Username normalisation: input is upper-cased, and if it is numeric it gets a `k` prefix (`FROM-CODE …/KusssHandler.java:214-217`). The 2021 code instead prefixed `k` whenever the first character was not `k` (`FROM-CODE anewjkuapp(oeh-tnf)/…/kusss/KusssHandler.java:206-210`).

Older flow (2021) for comparison: GET `Shibboleth.sso/Login`, then a single POST of `j_username`, `j_password` and `_eventId_proceed=login`, then POST of SAMLResponse/RelayState. It had no CSRF and no localStorage steps (`FROM-CODE anewjkuapp(oeh-tnf)/…/kusss/KusssHandler.java:215-232`). The IdP has gained CSRF and localStorage steps since then.

pymoodle's equivalent for the Moodle SP:

1. `POST /jku/login/index.php`.
2. Generic "PreLoginPage": take the first `form@action` and every `form/input` name/value and POST them. This was probably the SAMLRequest or localStorage form.
3. "LoginPage": POST its form inputs plus `j_username`/`j_password`.
4. "PostLoginPage": `form/div/input`, i.e. SAMLResponse/RelayState, POSTed to `form@action`.
5. MyPage.

Citations: `FROM-CODE pymoodle/pymoodle_jku/client/client.py:104-141` and `pymoodle/pymoodle_jku/client/html_parser.py:197-287`. The generic "submit whatever form you get" pattern is more robust than hard-coding fields.

### 2.3 Conflict: Shibboleth form or access.jku.at (NetIQ)?

- **jku-notion-sync, 2026-10-28**, commit "fix: update JKU Access login selectors": logging into my.jku.at now lands on an **access.jku.at** form. Username is `#Ecom_User_ID`, password is `#Ecom_Password`, and submit is `#loginButton2` ("a span, not a native submit button") (`FROM-CODE jku-notion-sync/src/auth.ts:40-55`). The code comment says "JKU SSO redirects through Shibboleth to the access.jku.at login form" (`auth.ts:42`). The previous selectors were `input[name="j_username"], #username` (git diff of commit `0bc4278`).
- **The same repo, 2026-10-14**, for the Moodle SP, still waits for `#username, input[name="j_username"]` / `#password, input[name="j_password"]`, unchecks `#donotcache`, and clicks `button[name="_eventId_proceed"]` (`FROM-CODE jku-notion-sync/src/moodle.ts:116-133,173-181`). Its diagnostics allow-list the host `shibboleth.im.jku.at` (`moodle.ts:139`).
- **Live:** the IdP's e1s1 page is the standard Shibboleth localStorage page (`VERIFIED-LIVE`). access.jku.at serves a JS device-fingerprint recon step before its login (`VERIFIED-LIVE`).

**Interpretation (`UNVERIFIED`):** between mid- and late October 2026 the Shibboleth IdP either started delegating authentication to the NetIQ Access Manager on access.jku.at (via external auth or MFA flow), or it does so only for some SPs. If so, the anewjkuapp-style plain-HTTP POST of `j_username`/`j_password` would no longer reach a credential form. NetIQ's JS fingerprint step also makes a browserless login brittle. **This is the most important thing to check in the authenticated capture.**

### 2.4 Cookies

- KUSSS: `JSESSIONID` is the session that anewjkuapp stores and uses as the "session id" (`FROM-CODE …/KusssHandler.java:143-158`). `language` is also set (`VERIFIED-LIVE`).
- IdP: `__Host-JSESSIONID` is the flow session (`VERIFIED-LIVE`). `shib_idp_session` is the IdP SSO session (`FROM-CODE pymoodle/pymoodle_jku/client/client.py:138`).
- SP: `_opensaml_req_ss:mem:*` before login (`VERIFIED-LIVE`). `_shibsession_*` after login. pymoodle hand-builds a `_shibsession_<shib_idp_session>` cookie (`client.py:138`), which looks wrong. Don't copy it.
- Moodle: `MoodleSessionjkuSessionCookie` (`VERIFIED-LIVE`; `FROM-CODE pymoodle/…/client.py:137`). moodle.risc.jku.at uses plain `MoodleSession` (`VERIFIED-LIVE`).
- Cookie-jar quirk: anewjkuapp re-GETs `Shibboleth.sso/Login` until a page with `input[name=csrf_token]` appears ("mostly works on the third request. I guess some cookie issue", `FROM-CODE …/KusssHandler.java:225-228`). The loop guard `== null || i >= 5` is buggy: it never stops at 5.

  Likely cause (`UNVERIFIED`, but consistent with step 3 above): the IdP sets `__Host-JSESSIONID` on the 302. Jsoup follows the redirect with a fixed cookie map, so the `e1s1` GET goes out without the cookie. **Use a real cookie jar that applies cookies set on intermediate redirects, or handle redirects manually.** Studo+ reportedly did exactly that: "cookie jar, manual redirects" in `worker/src/jku.js` (`UNVERIFIED`, PR #3 snippet).

### 2.5 MFA, expiry, logout

- **MFA/TOTP is not handled in any repo.** jku-notion-sync says: if JKU requires interactive MFA, stop and don't bypass it (`FROM-CODE jku-notion-sync/docs/moodle-rollout.md:21`). moodlectl relies on the user finishing SSO/MFA in a visible browser, or prompts for each SSO page's fields in the terminal (`FROM-CODE moodlectl/README.md:70-87`, `moodlectl/src/moodlectl/browser.py:381-430`).
- Expired-session detection:
  - KUSSS: logged in if `#login_out` text contains "Logout Info" (`FROM-CODE …/KusssHandler.java:95,319-325`). `#login_out` exists on the anonymous page and contains the login form (`VERIFIED-LIVE`). Protected actions return 302 to the IdP when anonymous (`VERIFIED-LIVE`).
  - myJKU: probe `/api2/calendar/cockpit/moodle/calendar?...`. Content-Type JSON means valid; anything else means re-login (`FROM-CODE jku-notion-sync/src/auth.ts:18-29`). Anonymous requests get 302 to the IdP (`VERIFIED-LIVE`).
  - Moodle: **guest access is enabled**, so an anonymous `/my/` returns **200 "Dashboard (Guest) | JKU Moodle"** with `M.cfg.userId = 1` instead of a redirect (`VERIFIED-LIVE`). Detect auth with `M.cfg.sesskey` present, `userId > 1`, and no `a[href*="/login/index.php"]` (`FROM-CODE jku-notion-sync/src/moodle.ts:99-112`). pymoodle's check on the title `jku: Dashboard (Guest)` (`client.py:298`) is stale because the title has changed. An AJAX error returns `[{"error":true,...}]` (`client.py:290-294`).
- Logout: KUSSS has "no logout button any more, just delete cookies" (`FROM-CODE …/KusssHandler.java:290-293`).

### 2.6 Session reuse in prior art

- pymoodle encrypts `(cookies, sesskey, userid)` to disk and keeps the password in the OS keyring (`FROM-CODE pymoodle/pymoodle_jku/utils/login.py:51-58,112,149`).
- moodlectl uses a persistent Playwright profile and also saves session-only cookies (`expires == -1`) to a 0600 JSON file, because browsers drop them on close (`FROM-CODE moodlectl/src/moodlectl/browser.py:309-321`).
- jku-notion-sync uses a persistent Chromium profile in `.session/` (`FROM-CODE jku-notion-sync/src/auth.ts:5,13-15`).
- A reused IdP session "can skip the credential form entirely" for another SP (`FROM-CODE jku-notion-sync/src/moodle.ts:115`). Silent SSO across SPs is therefore expected but `UNVERIFIED` at JKU.

---

## 3. KUSSS

**Base:** `https://www.kusss.jku.at/kusss/`. Pages are Struts `*.action`, encoded **ISO-8859-1** (`Content-Type: text/html;charset=ISO-8859-1`) with `lang="de"` by default (`VERIFIED-LIVE`). The server sets a `language` cookie (`VERIFIED-LIVE`). Pages are table layouts in `body.intra … td.contentcell > div.contentcell` (`FROM-CODE …/KusssHandler.java:93-101`).

### 3.1 Pages and actions in prior art

All citations are `FROM-CODE anewjkuapp/…/kusss/KusssHandler.java` unless noted.

| Purpose | URL / method / params | Selector and parsing | Cite |
|---|---|---|---|
| Home / login check | `GET index.action` | `#login_out` text contains "Logout Info" | :83, :319-325 |
| Term list | `GET listmystudentlvas.action` | `#term` → `.dropdownentry` (`value` = term such as `2026W`) | :85, :471-494 |
| **Select term** (server-side session state) | `POST select-term.action` with `term=2026W`, `previousQueryString=`, `reloadAction=coursecatalogue-start.action` | Success not checked (TODO). Afterwards, `#term option[selected]` is verified on the next page. | :92, :496-514, :564-592 |
| My courses ("LVA-Anmeldungen/Ergebnisse") | `GET assignment-results.action` (after select-term) | `body.intra > table > tbody > tr > td > table > tbody > tr > td.contentcell > div.contentcell > table > tbody > tr:has(td)`. Rows need ≥11 `td`. col9 has `.assignment-active`; col6 is the LVA-Nr `\d{3}\.\w{3}`; col5 title; col4 type (VL/UE…); col7 lecturer; col2 curriculum id; col8 ECTS (decimal comma); col3 code. | :84, :93, :516-562; `…/kusss/Course.java:59-80` |
| **Grades ("Notenauskunft")** | `GET gradeinfo.action?months=0` (0 = all) | `…div.contentcell > *`. Each `h3` sets the type (DE/EN headings such as "vorläufige Lehrveranstaltungsbeurteilungen", "Lehrveranstaltungsbeurteilungen", "Prüfungen", "anerkannte …"). Each `table` → `tbody > tr[class]:has(td)`. col0 date `dd.MM.yyyy`; col1 title with `(LVA-Nr,Term)` such as `(123ABC,2026W)`; col2 grade text ("sehr gut" … "nicht genügend", "mit Erfolg teilgenommen", "bestanden", "mit Auszeichnung bestanden"); col3 code; col4 type; col5 `ECTS/SWS` with comma; col6 curriculum id. | :88, :94, :594-628; `…/kusss/Assessment.java:81-155`; `…/kusss/AssessmentType.java:70-89`; `…/kusss/Grade.java:55-74` |
| Exams open for registration ("Prüfungen") | `GET szsearchexam.action?search=true&searchType=mylvas`. Per course: `POST szsearchexam.action` with `search=true`, `searchType=specific`, `searchDateFrom`/`searchDateTo` (`dd.MM.yyyy`), `searchLvaNr`, `searchLvaTitle=`, `searchCourseClass=` | `…div.tabcontainer > div.tabcontent > div.sidetable > form > table > tbody > tr:has(td)`. A row with a radio `input` in col0 is a new exam. Following rows with the same `class` hold extra info. col1 is title plus `(LVA-Nr,Term)`; col2 date; col3 is `time / location`, split on `/`. | :90, :98, :630-671, :731-784; `…/kusss/Exam.java:67-98,241-256` |
| Registered exams | `GET szexaminationlist.action` | `…div.tabcontent > table > tbody > tr > td > form > table > tbody > tr:has(td)`. col0 title; col1 date; col2 time/location; col4 has an input. Registered if col0 has no `.assignment-inactive`. | :91, :99, :786-814; `…/kusss/Exam.java:103-131` |
| Studies / curricula ("Studien") | `GET studentsettings.action?set.studentsettings.tabbedPanel.selectedTab=studies` | `…div.tabcontent > form > table > tbody > tr[class]:has(td)`. col0 checked means default study; col1 Studienkennzahl; col2 title; col3 STEOP ("abgeschlossen"/"completed"); col4 status ("aktiv"); col5 university; col6/col7 start/end `dd.MM.yyyy`. | :100-101, :816-841; `…/kusss/Curriculum.java:53-70,104-110` |
| Public course catalogue (no login) | `GET coursecatalogue-search-lvas.action?`. Current semester = first `<option>` of `GET coursecatalogue-start.action`. | The 6th `<table>` (index 5): col0 LVA-Nr plus detail link `a@href` (relative to `/kusss/`); col1 names (lines 2–3); col2 type; col4 lecturers `a`; col5 semester. Course detail page: 7th table (index 6), rows `[1:-1:2]`, col1 date `dd.mm.yy`, col2 `HH:MM – HH:MM` (en dash), col3 room. | `FROM-CODE Kilian/kusss.py:74-93,119-140,194-197` |

**Not covered by any prior art:** Studienhandbuch, course documents, personal data / Stammdaten, Studienplan *version*, the timetable as HTML, and exam registration or cancellation actions. All repos are read-only. Studo+ reportedly parsed the KUSSS "Prüfungen" page by **header names** rather than positions and used "the last date in the registration column" as the deadline. Its author said they could not see the real page layout (`UNVERIFIED`, PR #23 snippet).

### 3.2 iCal / calendar

Three mechanisms:

1. **Session-bound download (anewjkuapp).**
   - `select-term` first.
   - `GET ical-multi-form-sz.action` to confirm the term is selectable/selected.
   - Then **`POST ical-multi-sz.action`** with `selectAll=ical.category.mycourses` (courses) or `selectAll=ical.category.examregs` (exam registrations).
   - The response must have `Content-Type` containing `text/calendar`.
   - Citations: `FROM-CODE …/KusssHandler.java:86-87,365-390,407-450`. One call per term. The current term plus the next term is fetched if it starts within 4 weeks (`:343-363`).
2. **Tokenized subscription URL (Kilian).**
   - `https://www.kusss.jku.at/kusss/published-calendar.action?token=<redacted>&lang=de` (`FROM-CODE Kilian/kusss.py:145-154`). Kilian accepts only host `www.kusss.jku.at` and path `/kusss/published-calendar.action`.
   - An empty body means "token malformed or deprecated" (`kusss.py:156-158`). The user gets the link from `ical-multi-form-sz.action` (`kusss.py:18`).
   - Live: `published-calendar.action` **without** a token returns **404 with an empty body** and sets `JSESSIONID` and `language` (`VERIFIED-LIVE`).
   - `lang` takes `de`; `en` is presumably accepted (`UNVERIFIED`).
3. **Create or fetch the subscription link (Studo+).** "Logs in through the JKU Shibboleth SSO with plain fetch … and opens `ical-multi-form-sz.action`", and "fetches the KUSSS calendar subscription link on its own, creating one if needed" (`UNVERIFIED`, PR #3/#7 snippets). Whether creation is a POST, its parameter names, whether it needs CSRF, and whether re-creating revokes the old token are **all unknown**. `ical-multi-form-sz.action` needs login (302 to the IdP when anonymous, `VERIFIED-LIVE`).

**ICS content as parsed by prior art:**

- `SUMMARY` is `Title / Lecturer / (LVA-Nr/Term)`, e.g. `… / … / (123456/2026W)`.
  - Kilian takes `summary.split(" / ")`, then `[2][1:7]` = LVA-Nr and `[8:13]` = term (`FROM-CODE Kilian/kusss.py:163-177`).
  - **Exam events have an extra leading tag**, so they split into 4 parts (`kusss.py:167-169`).
  - anewjkuapp's "V2" parser treats it as `Lecture / Lecturer / courseId` and moves lecturer and `(courseId/term)` into the description (`FROM-CODE anewjkuapp/…/worker/ImportCalendarWorker.java:519-541`).
  - The "V1" fallback handles an older format with `Lva-LeiterIn:` (`:88-91,484-517`). Literal `\n` sequences in SUMMARY are replaced (`:510,520-521`).
- `UID` prefixes are `at-jku-kusss-coursedate-` (courses) and `at-jku-kusss-exam-` (exams) (`FROM-CODE …/KusssHandler.java:332-341`). UIDs are the sync key, matched by prefix (`ImportCalendarWorker.java:208-221,283,349`).
- `LOCATION` is a room name. Building is inferred from prefixes: `PE 00…` = Petrinum (Petrinumstraße 12), `KEP …` = Altenbergerstraße 74, `KHG …` = Mengerstraße 23, `ESH …` = Julius-Raab-Straße 1-3, anything else = main campus at Altenbergerstraße 69 (`FROM-CODE ImportCalendarWorker.java:579-641`).
- `STATUS:CANCELLED` and `SEQUENCE`: **no repo reads them**. anewjkuapp marks every inserted event TENTATIVE (`ImportCalendarWorker.java:384`). Whether KUSSS emits them is `UNVERIFIED`.
- Events are filtered to the term's date range (`ImportCalendarWorker.java:214-218`). Term boundaries: summer from 1 March, winter from 1 October (`FROM-CODE …/kusss/Term.java:49-66`). Term string is `%d%s`, e.g. `2026W` (`Term.java:188-189`).

### 3.3 Quirks

- Jsoup mis-parses some KUSSS responses, so anewjkuapp always parses `response.body()` itself (`FROM-CODE …/KusssHandler.java:160-199`, referencing anewjkuapp issue #139 and jsoup #1218).
- Timeouts: login 15 s, exam search 15 s, iCal 15 s (`…/KusssHandler.java:103-105`).
- The course list returning 0 courses is treated as an error ("a student without courses is quite impossible") (`:553-556`).
- Maintenance windows and rate limits are not handled anywhere (`UNVERIFIED`).
- `select-term.action` changes server-side session state, the selected term. It is not user data, but a "strictly read-only" client should avoid it unless needed.

---

## 4. myJKU (my.jku.at)

Only jku-notion-sync uses it:

- Base `https://my.jku.at`, SP `https://my.jku.at/shibboleth-sp` (`VERIFIED-LIVE`).
- **JSON API under `/api2/`**, called from an authenticated browser context:
  - `GET /api2/calendar/cockpit/moodle/calendar?fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD` returns an array of `{id, courseClassVariantTitle, courseClassVariantTitleMoodle, begin (Vienna local time, no offset), eventType ("DUE"), groupType ("ASSIGN"), moodleUrl, courseNr, courseSubtitle?}`. It is used for Moodle assignment deadlines and as the session probe (`FROM-CODE jku-notion-sync/src/jku.ts:17-58`, `src/auth.ts:18`).
  - `GET /api2/exam/course?selected=CURRENT` returns exams. The author **did not know the JSON shape**: the parser hunts nested arrays and guesses ~15 date keys and ~10 id keys (`FROM-CODE jku-notion-sync/src/exams.ts:14-123,157-225`). A `--debug` flag dumps `debug-exams.json` (`exams.ts:238-240`).
- Anonymous `/api2/...` returns 302 to the IdP rather than 401 (`VERIFIED-LIVE`).

The existing `docs/research/myjku-static.md` covers the static myJKU side. This section only adds what the prior art uses.

---

## 5. Moodle

### 5.1 Instance facts

`GET /lib/ajax/service-nologin.php?info=tool_mobile_get_public_config&args=[…]`, `VERIFIED-LIVE`:

- **`wwwroot` is `https://moodle.jku.at`, not `/jku`.** `GET /jku/login/index.php` returns 404 (`VERIFIED-LIVE`). pymoodle's hard-coded `https://moodle.jku.at/jku/...` URLs are therefore dead.
- `sitename` "JKU Moodle", `guestlogin: 1`, `typeoflogin: 2` (browser SSO), `identityproviders: [{name: "JKU Single Sign On", url: "https://moodle.jku.at/auth/shibboleth/index.php"}]`, `launchurl: …/admin/tool/mobile/launch.php`, `enablewebservices: 1`, **`enablemobilewebservice: 0`**, `maintenanceenabled: 0`, `lang: en` with `autolang: 1`. Theme is `boost_union_jku`, from `M.cfg` on `/my/`.
- `GET /login/token.php?service=moodle_mobile_app` (no credentials) returns JSON `missingparam (username)` (`VERIFIED-LIVE`). The endpoint exists, but with the mobile service disabled a token is unlikely to be issued. With SSO-only accounts, `token.php` would not work anyway (`UNVERIFIED`).
- Oddity: `GET https://moodle.jku.at/` returned a 200 page titled "Research Institute for Symbolic Computation (RISC)" with static-mirror style links (`course/category.php%3Fid=10.html`). `/my/` is the real JKU Moodle (`VERIFIED-LIVE`). **Never use `/` as a probe; use `/my/`.**
- A separate instance exists: `https://moodle.risc.jku.at` (wwwroot confirmed, cookie `MoodleSession`, title "Home | RISC", `VERIFIED-LIVE`). Its login method was not checked.

### 5.2 Access methods in prior art

| Repo | Auth | Data access | Notes |
|---|---|---|---|
| pymoodle (2022) | Plain-HTTP Shibboleth form chain (2.2). `sesskey` is scraped from `…/login/logout.php?sesskey=` or the first quoted value after `sesskey`. `userid` comes from `user/profile.php?id=` (`FROM-CODE pymoodle/pymoodle_jku/client/html_parser.py:300-334`). | **Session cookie + `POST /lib/ajax/service.php?sesskey=…`** with a JSON array body. Plus HTML scraping. | `MoodleSessionjkuSessionCookie`. Retry adapter, 5 retries (`client.py:24-48`). |
| jku-notion-sync (2026) | Playwright. Fills the IdP form if shown (2.3). | **In-page `fetch('/lib/ajax/service.php?' + {sesskey, info: method})`**, `POST` `[{index:0, methodname, args}]`, 30 s timeout. Errors read `result.exception.errorcode` (`FROM-CODE jku-notion-sync/src/moodle.ts:194-207`). | Explicitly: "No Moodle REST token is needed: requests use the signed-in session AJAX API" (`docs/moodle-rollout.md:5`). |
| moodlectl (2026, generic) | User completes SSO/MFA in a visible browser. A login is detected as required on redirect to another host or `/login/`/`/auth/`, or when `form#login, input[name="password"]` is present (`FROM-CODE moodlectl/src/moodlectl/browser.py:331-345`). | Same AJAX via `M.cfg.wwwroot + '/lib/ajax/service.php?sesskey=' + M.cfg.sesskey` (`browser.py:104-110`). Optional REST: `POST {site}/webservice/rest/server.php` with `wstoken`, `wsfunction`, `moodlewsrestformat=json` and bracket-flattened params (`FROM-CODE moodlectl/src/moodlectl/rest.py:13-75`). | "SSO cookies are not a REST `wstoken`" (`moodlectl/README.md:337-339`). WebKit loops on Shibboleth cookies (`README.md:99-100`). |

**AJAX / WS function names used**

| Function | Args | Cite |
|---|---|---|
| `core_course_get_enrolled_courses_by_timeline_classification` | pymoodle: `{offset:0, limit:0, classification:"all"\|"hidden", sort:"fullname"}`. jku-notion-sync: `{classification:"allincludinghidden", limit:50, offset, sort:"fullname"}` paginated by `nextoffset` ("nextoffset counts processed source rows"). | `FROM-CODE pymoodle/…/client.py:207-218`; `jku-notion-sync/src/moodle.ts:209-224`; `moodlectl/…/browser.py:44-55` |
| `core_calendar_get_action_events_by_timesort` | pymoodle: `{limitnum, timesortfrom, limittononsuspendedevents:true}`. jku-notion-sync: `{timesortfrom, timesortto, aftereventid, limitnum:50}` paginated by `lastid`. | `client.py:251-276`; `moodle.ts:226-237` |
| `core_calendar_get_calendar_monthly_view` | `{year, month, courseid, includenavigation:false, mini:false}` | `moodle.ts:239-241` |
| `mod_forum_get_discussion_posts` (+ write functions `mod_forum_set_*`, `core_course_edit_module`, `core_courseformat_update_course`) | – | `moodlectl/…/browser.py:676,967,1009,1249-1266` |
| REST only: `core_webservice_get_site_info`, `core_course_get_contents`, `mod_url_get_urls_by_courses`, `core_enrol_get_users_courses` | – | `moodlectl/…/rest.py:77-88` |

Task filtering in jku-notion-sync:

- `modulename ∈ {assign, quiz, checkmark, lesson, workshop}` and `eventtype ∈ {due, close, submissionend, assessmentend}` (`FROM-CODE jku-notion-sync/src/moodle-tasks.ts:17-19`).
- Course numbers are parsed from course `fullname`/`shortname` (formats like `340.320-33`, `344.021/2/3/W01`). The semester label is `\d{4}[WS]` (`moodle.ts:19-68`).

**HTML scraping (pymoodle).** The paths are stale because of the `/jku` prefix:

- `grade/report/overview/index.php` overview (`client.py:148`). Parsed by `div#region-main-box table/tbody/tr/td` (`html_parser.py:337-349`).
- `course/user.php?mode=grade&id={course}&user={userid}` per course, using `th#grade` and `th#range` (`client.py:160-161`, `html_parser.py:352-385`).
- Course page links: `region-main-box a/img` parents whose path contains `/mod/<type>/` (`html_parser.py:153-195`).
- Module types: streamurl, resource, assign, url, folder, zoom, page, quiz, choice, grouptool, forum, checkmark, wiki, feedback, book, chat (`FROM-CODE pymoodle/pymoodle_jku/classes/course_data.py:5-25`).

### 5.3 Files and streams

- Resources: append `forcedownload=1&redirect=1`, follow redirects (YouTube links go through pytube), and take the filename from `Content-Disposition` (`FROM-CODE pymoodle/pymoodle_jku/client/download_manager.py:228-272`).
- Folders: `POST /mod/folder/download_folder.php` with `id` and `sesskey` returns a zip (`download_manager.py:67-77`, with the `/jku` prefix).
- JKU "streamurl" module: fetch the page, take the first non-script element with `src` and either `type` or `<video>`, and download HLS (`.m3u8`) with **ffmpeg** (`download_manager.py:295-320`).
- **Opencast** (jku-notion-sync):
  - `/mod/opencast/view.php` activities, and episodes with an `e` query param.
  - LTI iframes `/filter/opencast/ltilaunch.php` launch onto **`media.jku.at` / `stream.jku.at`**.
  - Metadata comes from `window.episode` (parsed as JSON, never evaluated) or from `GET /search/episode.json?id=…` on the media host. MP4 tracks are taken from the mediapackage.
  - Downloads use manual redirects restricted to those two hosts, with cookies attached per host.
  - Citations: `FROM-CODE jku-notion-sync/src/moodle.ts:5,70-86,243-317`.

### 5.4 Calendar export

Studo+ had users paste "the calendar link from Moodle" once (`UNVERIFIED`, PR #21 snippet). That is presumably Moodle core's tokenized export, `calendar/export_execute.php?userid=…&authtoken=…&preset_what=…&preset_time=…` (`UNVERIFIED` that it is enabled at JKU). It would be a no-session, read-only source for deadlines.

### 5.5 Multiple instances

None of the JKU repos support more than one instance: pymoodle and jku-notion-sync hard-code moodle.jku.at (`jku-notion-sync/src/moodle.ts:4`). moodlectl is the only design that is site-agnostic, with `--site` and `--profile` (`FROM-CODE moodlectl/README.md:62-63,198`). For JKU Hub, cookie names differ per instance (`MoodleSessionjkuSessionCookie` vs `MoodleSession`), so the session cookie name must not be hard-coded.

---

## 6. Mensa

| Source | Used by | Format | Status 2026-11-27 |
|---|---|---|---|
| `https://www.mensen.at/` with cookies `mensenCookieHintClosed=1`, `mensenExtLocation=1`, `selectedLocation=1`. Selectors: `div.menu-nav div.weekdays.desktop li.nav-item[data-index] .date`, then `div.menu-plan div.menu-item.menu-item-{idx}`, `h2` category ("CLASSIC", "CHOICE"/"WOCHENANGEBOT", "TAGESTELLER"), `p` meals, price regex `\d+,\d{2}` | anewjkuapp (`FROM-CODE anewjkuapp/…/mensa/MensenMenuLoader.java:44-90`, `ClassicMenuLoader.java:79`, `ChoiceMenuLoader.java:81`, `TagestellerMenuLoader.java:67`; URL `…/utils/Consts.java:94`) | HTML | **Broken for scraping.** 200, but it is now a Nuxt SPA: 0 matches for the old selectors and no "Linz"/"JKU" text in the server HTML. It has `/mensen-standorte/` and `/speiseplan-abo/` (`VERIFIED-LIVE`). The menu probably loads client-side from an API (`UNVERIFIED`). |
| `http(s)://menu.mensen.at/index/index/locid/1`, `/index/rss/locid/1`, `/index/print/locid/1` | jkumensaparser (`…/jku/JkuClassicSourceFactory.java:10`, `JkuChoiceSourceFactory.java:8`); mensaparser test mains; anewjkuapp constants (`Consts.java:95-97`, not used by its loaders) | RSS / HTML (`#speiseplan.desktop #week #days > .day`, `.category-title`, `.category-content`, `.category-price`, `mensaparser/…/jku/JkuMensaParser.java:22-50`) | **Dead.** DNS resolves (80.64.137.16), but there is no HTTP response over https or http (status 000) (`VERIFIED-LIVE`). |
| KHG: `https://www.dioezese-linz.at/institution/807510/essen/menueplan` | anewjkuapp (`Consts.java:98`). Selector `div.contentSection div.listContent table tr`; 4-column rows start a day, 3-column rows add a menu; prices use FRENCH number format (`…/mensa/KHGMenuLoader.java:43-110`). | HTML | 301 → **`https://www.dioezese-linz.at/khg/mensa/menueplan`**: 200, "KHG Mensa Linz: Menüplan", "Speiseplan KW 49 vom 30. November - 4. Dezember 2026". `table.sweTable1`: a 1-cell weekday row, then rows `[meal, price1, price2]` (e.g. 5,00 / 7,80), with "Kuchen" rows. The old `contentSection/listContent` selector is gone (`VERIFIED-LIVE`). |
| KHG old: `…/institution/8075/essen/menueplan` (dioezese-linz.at and khg-linz.at) | mensaparser (`.modTeaser .swslang`, `…/khg/KhgMensaParser.java:35`), jkumensaparser (`…/khg/KhgSourceFactory.java:8`) | HTML | 301 → `/khg/leben`, the wrong page (`VERIFIED-LIVE`) |
| Raab: `https://www.mittag.at/w/raabmensa` | anewjkuapp (`Consts.java:99`). Selector `div.content dl > *`; `dt` "Montag, 23.11." is split on `,`; `MENÜ\s*\d` grouping (`…/mensa/RaabMenuLoader.java:49,92-130`). | HTML | **Live.** 200, title "Speiseplan - RaabMensa - mittag.at". The `<dl><dt>Montag, 23.11.</dt><dd>…</dd>` structure is present with this week's meals (`VERIFIED-LIVE`). |
| Raab old: `http://www.sommerhaus-hotel.at/de/linz`, `#speiseplan_text > p` | jkumensaparser (`…/raab/RaabSourceFactory.java:8`, `RaabFactory.java:34`) | HTML | 200, "Sommerhaus Hotel \| Linz". `#speiseplan_text` is still present (1 match) (`VERIFIED-LIVE`). Whether it is still the Raab Mensa menu is `UNVERIFIED`. |
| **OpenMensa API v2** | Studo+ ("JKU (Linz) and Salzburg IDs, cached 30 min"; it later dropped the separate Mensarei view because OpenMensa returned the same plan, `UNVERIFIED`, PR #21/#24 snippets) | JSON | **Live.** Canteens near the campus: **1092 "Linz, JKU Mensa"**, **1141 "Linz, JKU Die Mensarei"**, **1129 "Linz, JKU Science-Cafe"**. `GET /api/v2/canteens/1092/days` lists 2026-11-27 and 2026-11-30 … 2026-12-04, all `closed:false` (`VERIFIED-LIVE`). The meals endpoint `/canteens/{id}/days/{date}/meals` was not probed. The feed maintainer is unknown. |
| JKU page `https://www.jku.at/mensa` | – | HTML | 301 → `/campus/freizeit/essen-trinken/jku-mensa/` (200). It says the operator is still the Österreichische Mensen Betriebsgesellschaft (ÖMBG), mentions "Mensa 2030", Ch@t-Café, Science-Café and `like.mensen.at`. It has **no machine-readable menu link** (`VERIFIED-LIVE`). |

Campus outlets that prior art knows: Mensa (lines Classic, Choice, Tagesteller), KHG Mensa, Raab Mensa. OpenMensa adds Die Mensarei and Science-Café. The allergen code table A–R comes from `mensaparser/src/main/resources/allergycode.ger.txt` (`FROM-CODE`).

---

## 7. Other findings (anewjkuapp extras, Studo+)

- **Exam registration:** anewjkuapp is read-only. It lists bookable exams and registered exams, sets `isRegistered`, and filters out courses with a positive grade in the last 6 months (`FROM-CODE …/KusssHandler.java:673-729`). It sends no register or cancel POST.
- **Grades:** see 3.1. It also builds ECTS statistics (`StatFragment`) from the same data.
- **Curriculum:** see 3.1. It doesn't parse a Studienhandbuch.
- **Room and building mapping:**
  - `app/src/main/assets/JKU.gpx`: 125 GPX waypoints from 2014 (Locus export) with names such as `HS 1`…`HS 19`, `S2 044`, `S3 057`, `K 001A`, `MT 132`, `BA 9907`, `HF 9904`, `T 405`, `P 215`, `MZ 003A`, `SZ I–IV`, `KEP 1/3`, `KHG I/II`, `ESH 1–3`, `PE 001–003`, `Repräsentationsraum A–H`, plus Mensa and ÖH rooms. `desc` holds the long name, e.g. "Raiffeisensaal, K 041B".
  - The file is imported with XPath `//gpx/wpt[name][@lat][@lon]` (`FROM-CODE anewjkuapp/…/worker/ImportPoiWorker.java:121-132`).
  - Offline mapsforge maps: `campus.map`, `linz.map`, `medcampus.map`, `petrinum.map`, `lifesciencecampus.map`, `softwareparkhagenberg.map`.
  - The data is 12 years old. Check it against current room names.
- **Campus map links:** Google Maps `http://maps.google.com/maps?q=loc:<lat>,<lon>+(<name>)&z=19` (`FROM-CODE …/worker/ImportCalendarWorker.java:641`).
- **Store-review dummy account:** the Google flavor ships a hard-coded "google" / `<redacted>` login that fakes a `JSESSIONID` (`anewjkuapp/app/src/google/java/org/voidsink/anewjkuapp/mock/DummyLogin.java`). It is irrelevant to JKU Hub. It is listed only because it is a credential in a repo.
- **Studo+ (`UNVERIFIED`, search snippets only):**
  - Cloudflare Worker plus an older FastAPI variant.
  - Syncs against KUSSS every 30 min.
  - Stores only the iCal link and a PBKDF2 password hash, never the password.
  - Push notifications 24 h before Moodle deadlines.
  - "Salzburg-Test über Keycloak" (PR #25).

---

## 8. Appendix: live checks

All requests were plain GETs, sent once each, with a generic UA, no redirects followed and no credentials. Times are UTC on 2026-11-27.

| # | URL | Status | Notes |
|---|---|---|---|
| 1 | `https://www.kusss.jku.at/kusss/index.action` | 200 | ISO-8859-1. Sets `JSESSIONID`, `language`. `#login_out` contains `form[name=loginform][action=login.action]` with `log=1`. 13:38:50 |
| 2 | `https://moodle.jku.at/` | 200 | "RISC" static-looking page. Sets `MoodleSessionjkuSessionCookie`. 13:38:53 |
| 3 | `https://my.jku.at/` | 302 | → shibboleth.im.jku.at (SP `https://my.jku.at/shibboleth-sp`). 13:38:56 |
| 4 | `https://www.kusss.jku.at/Shibboleth.sso/Login` | 302 | → shibboleth.im.jku.at (SP `https://www.kusss.jku.at/shibboleth`). 13:39:00 |
| 5 | `https://moodle.jku.at/jku/login/index.php` | 404 | 13:39:03 |
| 6 | `https://my.jku.at/api2/calendar/cockpit/moodle/calendar?fromDate=…&toDate=…` | 302 | → IdP. 13:39:06 |
| 7 | `https://www.kusss.jku.at/kusss/ical-multi-form-sz.action` | 302 | → IdP. 13:39:10 |
| 8 | `https://moodle.jku.at/login/index.php` | 303 | → `/auth/shibboleth/index.php`. 13:39:13 |
| 9 | `https://www.kusss.jku.at/kusss/published-calendar.action` (no token) | 404 | Empty body. 13:39:17 |
| 10 | `https://moodle.jku.at/login/token.php?service=moodle_mobile_app` | 200 | JSON `missingparam`. 13:39:20 |
| 11 | `https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO?SAMLRequest=…` | 302 | → `?execution=e1s1`. Sets `__Host-JSESSIONID`. 13:40:01 |
| 12 | `https://moodle.jku.at/my/` | 200 | "Dashboard (Guest) \| JKU Moodle", `userId: 1`, `wwwroot` moodle.jku.at. 13:40:04 |
| 13 | `https://moodle.jku.at/lib/ajax/service-nologin.php?info=tool_mobile_get_public_config&args=…` | 200 | JSON public config (5.1). 13:40:08 |
| 14 | `https://shibboleth.im.jku.at/idp/profile/SAML2/Redirect/SSO?execution=e1s1` | 200 | Sent only the IdP-issued `__Host-JSESSIONID` back. "Loading Session Information" form (2.2 step 3). 13:40:29 |
| 15 | `https://access.jku.at/nidp/app/login?locale=de` | 200 | NetIQ device-recon form plus fingerprint JS. 13:40:52 |
| 16 | `https://www.mensen.at/` | 200 | Nuxt SPA, old selectors absent. 13:40:56 |
| 17 | `https://menu.mensen.at/index/index/locid/1` | 000 | No HTTP response. 13:41:01 |
| 18 | `https://www.dioezese-linz.at/institution/807510/essen/menueplan` | 301 | → `/khg/mensa/menueplan`. 13:41:05 |
| 19 | `https://www.mittag.at/w/raabmensa` | 200 | `dl/dt/dd` menu. 13:41:09 |
| 20 | `https://www.jku.at/mensa` | 301 | → `/campus/freizeit/essen-trinken/jku-mensa/`. 13:41:12 |
| 21 | `https://menu.mensen.at/index/rss/locid/1` | 000 | No HTTP response. 13:41:18 |
| 22 | `https://www.dioezese-linz.at/institution/8075/essen/menueplan` | 301 | → `/khg/leben`. 13:41:21 |
| 23 | `http://www.sommerhaus-hotel.at/de/linz` | 200 | `#speiseplan_text` present. 13:41:25 |
| 24 | `https://openmensa.org/api/v2/canteens?near[lat]=48.3369&near[lng]=14.3197&near[dist]=3` | 200 | Canteens 1092, 1141, 1129 (+1 unrelated). 13:41:28 |
| 25 | `http://www.khg-linz.at/institution/8075/essen/menueplan` | 301 | → dioezese-linz.at `/khg/leben`. 13:41:32 |
| 26 | `https://www.dioezese-linz.at/khg/mensa/menueplan` | 200 | `table.sweTable1`, KW 49. 13:41:54 |
| 27 | `https://openmensa.org/api/v2/canteens/1092/days` | 200 | 6 open days. 13:41:58 |
| 28 | `https://www.jku.at/campus/freizeit/essen-trinken/jku-mensa/` | 200 | Operator ÖMBG, no menu feed link. 13:42:01 |
| 29 | `http://menu.mensen.at/index/index/locid/1` | 000 | No HTTP response. 13:42:07 |
| 30 | `https://moodle.jku.at/auth/shibboleth/index.php` | 302 | → IdP (SP `https://moodle.jku.at/shibboleth`). 13:43:54 |
| 31 | `https://moodle.risc.jku.at/` | 200 | `wwwroot` moodle.risc.jku.at, cookie `MoodleSession`. 13:46:05 |

Also checked: GitHub repo pages and API metadata (one call per repo) and PyPI `pymoodle-jku` JSON.

---

## 9. Recommended approach per system

**SSO**
- Use an **assisted browser login**, not a stored-password HTTP replay. Open a dedicated, persistent, headed Playwright profile, the way moodlectl and jku-notion-sync do. The user completes JKU login there, including any NetIQ device check or MFA.
- All three SPs share the one IdP, so let them pick up the IdP session silently. Visit `https://www.kusss.jku.at/kusss/login.action?log=1`, `https://my.jku.at/` and `https://moodle.jku.at/login/index.php`, then export each SP's cookies into an `httpx` client for plain read-only requests. Persist session cookies explicitly, as moodlectl does (`browser.py:309-321`).
- Never store the password. If unattended refresh is wanted later, add it only after section 10 confirms the credential page shape, with the password kept in the OS keyring.
- Expiry detection:
  - KUSSS: 302 to `shibboleth.im.jku.at`, or `#login_out` without "Logout Info".
  - myJKU: non-JSON response or 302.
  - Moodle: `M.cfg.userId <= 1`, or an AJAX `error`.
- On expiry, first retry silently through the browser profile, which may still hold an IdP session. Otherwise prompt the user.
- If a plain-HTTP flow is ever built: use a real cookie jar, follow redirects manually, and submit forms generically by posting every `input` plus the credential fields, as pymoodle does. Don't hard-code the localStorage field names. Expect `csrf_token` to rotate on every view.

**KUSSS**
- Primary schedule source: the **tokenized `published-calendar.action?token=…&lang=…` ICS**. No session is needed after setup, so it is cheap and stable. For v1, have the user paste the link from `ical-multi-form-sz.action`. Automate fetch or creation only after verifying the form (section 10).
- Store the token like a secret: it grants read access to the timetable without login. Key events by `UID` (`at-jku-kusss-coursedate-…` / `at-jku-kusss-exam-…`). Parse `SUMMARY` as `Title / Lecturer / (LVA-Nr/Term)`, which has an extra leading tag for exams.
- Grades, exams and studies: scrape the HTML with the session cookie. Decode ISO-8859-1. Detect columns by **header text, DE and EN**, rather than the positional indexes anewjkuapp and Kilian use.
- Prefer `gradeinfo.action?months=0`, `szexaminationlist.action`, `szsearchexam.action?search=true&searchType=mylvas` and `studentsettings.action?…selectedTab=studies`. Avoid `select-term.action` unless a page truly depends on it.

**myJKU**
- Use the `/api2/` JSON endpoints with the my.jku.at session cookies. This is likely the cleanest structured source, for Moodle deadlines and possibly exams and timetable. Record real response shapes during the capture; jku-notion-sync had to guess.

**Moodle**
- wwwroot is `https://moodle.jku.at`. Use the session cookie `MoodleSessionjkuSessionCookie` plus `sesskey`, read from `M.cfg` on `/my/`. Then call `POST /lib/ajax/service.php?sesskey=…&info=<fn>` for:
  - `core_course_get_enrolled_courses_by_timeline_classification` (`allincludinghidden`, paginated)
  - `core_calendar_get_action_events_by_timesort` (paginated by `aftereventid`)
  - `core_calendar_get_calendar_monthly_view`
- Use HTML for the grade reports: `/grade/report/overview/index.php` and `/course/user.php?mode=grade&id=…&user=…`.
- Don't plan on `login/token.php` or `admin/tool/mobile/launch.php`: `enablemobilewebservice` is 0.
- Consider the Moodle calendar export URL as a no-session deadline feed (verify it first).
- Files: link out to Moodle by default. Download `pluginfile.php` only on demand. Treat Opencast (LTI to media.jku.at/stream.jku.at) as out of scope for v1.
- Make the instance configurable (moodle.risc.jku.at exists, with a different cookie name).

**Mensa**
- Main Mensa: **OpenMensa JSON**. Canteen 1092 is the main Mensa, 1141 is Die Mensarei, 1129 is Science-Café. It is the simplest and the only live structured source found. Cache it and attribute the source.
- KHG: scrape `https://www.dioezese-linz.at/khg/mensa/menueplan` (`table.sweTable1`).
- Raab: scrape `https://www.mittag.at/w/raabmensa` (`div.content dl` dt/dd).
- Investigate mensen.at's SPA data API as an alternative for the main Mensa. Drop every menu.mensen.at and khg-linz.at URL.

**Licensing**
- anewjkuapp is GPL-3.0 and jkumensaparser is LGPL-3.0: take facts (URLs, field names, selectors) and re-implement, but don't copy code unless JKU Hub is GPL.
- pymoodle (BSD-3), moodlectl and jku-notion-sync (MIT), mensaparser/mensaapi (Apache-2.0) and Kilian (MIT) allow reuse with attribution.
- Studo+ has an unknown license and is no longer available.

---

## 10. Open questions to verify during the authenticated capture

Record every request with method, URL, status, Location, Set-Cookie names, and form `action` and `input` names. Redact values.

**SSO**
1. After POSTing the e1s1 localStorage form (`/idp/profile/SAML2/Redirect/SSO?execution=e1s1`), what is the next page?
   - Still on `shibboleth.im.jku.at` with `j_username`, `j_password`, `_eventId_proceed`, `csrf_token` (and `donotcache`)?
   - Or a hand-off to `access.jku.at/nidp/...` with `Ecom_User_ID`, `Ecom_Password`, `#loginButton2` and the `deviceRecon` POST?
   - Capture the full redirect chain between the IdP and access.jku.at, including any SAML or WS-Fed hop.
2. Is there an MFA step for this account? Note the page URL, the factor type (TOTP or push) and the field names, and whether there is a "remember this device" cookie (name and lifetime).
3. Is there an attribute-release or consent page (`_shib_idp_consentIds`, `_eventId_AttributeReleaseRejected`)?
4. Final page: confirm that `form@action` equals each SP's ACS (`https://<sp>/Shibboleth.sso/SAML2/POST`) and that the inputs are exactly `RelayState` and `SAMLResponse`.
5. Cookies:
   - IdP: names and lifetimes for `__Host-JSESSIONID`, `shib_idp_session`, and any `shib_idp_persistent_ss` localStorage.
   - access.jku.at: `JSESSIONID`, `UrnNovellNidpClusterMemberId`, and others.
   - SPs: `_shibsession_*` for KUSSS, myJKU and Moodle.
6. After logging into one SP, does visiting the other two complete silently? Measure the idle and absolute timeout per SP and for the IdP session.

**KUSSS**

7. `GET /kusss/login.action?log=1`: where does it redirect, and what is the target/RelayState?
8. Logged-in markers: the exact text in `#login_out` ("Logout Info"?) and where the user's name or k-number appears. Don't store it.
9. `ical-multi-form-sz.action` when logged in:
   - Is an existing `published-calendar.action?token=` link shown?
   - What are the create or regenerate controls (button `name`/`value`, method, hidden fields, CSRF)?
   - Which category options are offered (`ical.category.mycourses`, `ical.category.examregs`, others)?
   - Is the link per term or global, and does regenerating revoke the old token? Don't click create during the capture unless no link exists.
10. `published-calendar.action?token=<redacted>&lang=de` and `&lang=en`:
    - Content-Type and charset.
    - Which terms and categories are included.
    - `UID` pattern, `SUMMARY` format (courses vs exams), `LOCATION` format (room and building codes, online), `DESCRIPTION`.
    - Whether `STATUS:CANCELLED` or `SEQUENCE` appear, and whether `DTSTAMP`/`LAST-MODIFIED` change.
    - `VTIMEZONE`/`TZID`, `RRULE`/`EXDATE`.
11. Compare it with `POST ical-multi-sz.action` (`selectAll=…`): same content?
12. `gradeinfo.action?months=0`: `h3` headings and the table header row (DE and EN). Confirm the column order: date, title with `(LVA-Nr,Term)`, grade, code, type, ECTS/SWS, curriculum id.
13. `szexaminationlist.action` and `szsearchexam.action?search=true&searchType=mylvas`:
    - Header names, the registration-period column (start and end), exam date, time/location format.
    - The registered marker (`assignment-inactive`).
    - Any form tokens (read only; don't submit).
14. `assignment-results.action` and `listmystudentlvas.action`: column headers, the `#term` option format, and whether a term can be selected with a GET parameter instead of `select-term.action`.
15. `studentsettings.action?set.studentsettings.tabbedPanel.selectedTab=studies`: columns, and where the **Studienplan version** is shown.
16. Find and record URLs for pages prior art doesn't cover:
    - Course detail (from the catalogue or from my courses)
    - Course documents
    - Personal data / Stammdaten
    - Studienhandbuch link(s)
    - Timetable HTML
17. Session timeout length, the maintenance-notice markup, and any 429 or "too many requests" behaviour.

**myJKU**

18. Use DevTools to list every `/api2/...` endpoint the SPA calls: timetable, courses, grades, exams, Moodle cockpit. For each, record method, query params, auth (cookie only? CSRF or XSRF header?), and a redacted sample response. Especially `/api2/calendar/cockpit/moodle/calendar` and `/api2/exam/course?selected=CURRENT`.

**Moodle**

19. After login, record `M.cfg.sesskey` presence, `M.cfg.userId > 1`, `M.cfg.wwwroot`, the Moodle release if the HTML shows it, and the cookie name and lifetime.
20. Call each AJAX function and record success or error code: `core_course_get_enrolled_courses_by_timeline_classification`, `core_calendar_get_action_events_by_timesort`, `core_calendar_get_calendar_monthly_view`. Also test grade candidates such as `gradereport_user_get_grade_items` and `gradereport_overview_get_course_grades`, and whether they are AJAX-enabled.
21. `/grade/report/overview/index.php` and `/course/user.php?mode=grade&id=…&user=…`: confirm the table ids `th#grade`/`th#range`.
22. `/calendar/export.php`: is export enabled? What is the shape of the `export_execute.php` URL (`userid`, `authtoken`, `preset_what`, `preset_time`)? What does the ICS contain?
23. Files: a `pluginfile.php` download (redirects, `Content-Disposition`); whether `/mod/folder/download_folder.php` is still POST with `id` and `sesskey`; whether any course still uses `mod/streamurl` or only `mod/opencast`.
24. Check `https://moodle.risc.jku.at` (and any other JKU Moodle you use): login method (Shibboleth or local) and cookie name.

**Mensa**

25. `https://www.mensen.at/`: which XHR returns the JKU location menu (JSON?) and its URL, parameters and location id. Also what `/speiseplan-abo/` offers.
26. `https://openmensa.org/api/v2/canteens/1092/days/<date>/meals` (and 1141, 1129): fields (name, category, prices for students/employees/others, notes or allergens), freshness compared with the counter, and who maintains the feed.
27. KHG `table.sweTable1`: what the two price columns mean (student vs. normal?), and the format of week headers and holidays.
28. Raab (mittag.at): the `dd` structure (multiple menus run together without separators in the HTML), prices, and whether "MENÜ n" markers still exist. Also whether sommerhaus-hotel.at is still related.

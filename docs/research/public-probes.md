# JKU Hub: public reconnaissance without login

Date of all live probes: **2026-11-27** (UTC 13:33 to 13:50). Nothing was logged in, no login form was submitted, and no credentials or personal data were sent.

**Method**
- All requests were GETs, except two Moodle public-config POSTs (`moodle.jku.at`, `moodle.risc.jku.at`).
- 36 requests to JKU and menu-provider hosts, two of which were connection timeouts. No host got more than 7, with at least 4 s between requests to the same host. A few extra GETs went to third parties: crt.sh, and the GitHub API and raw files for prior-art code.
- User-Agent: a desktop Chrome string. Redirects were followed by hand, one request at a time.
- Raw headers and bodies: `R:\claude-tmp\claude\4ca96dec70eff789\4561bd79-f2a4-417e-93be-77eee17dd567\scratchpad\public-probes\`. `requests.log` there lists every request with its status.
- Hostnames were also checked against public Certificate Transparency logs (crt.sh). That is third-party data and shows only that a hostname exists.

**Evidence tags**
- **VERIFIED-LIVE**: seen in a live response today (URL and status given).
- **FROM-DOCS**: from an official JKU page or document (URL given).
- **UNVERIFIED**: an inference, third-party information, or not checked.

---

## 0. Key findings at a glance

| Topic | Finding | Tag |
|---|---|---|
| Policy | No JKU rule found that forbids a personal, read-only, single-user tool. The binding limits are: keep your credentials to yourself, study purposes only, don't disrupt operations, and don't pass on materials or other people's data. KUSSS `robots.txt` disallows `/kusss/`. | FROM-DOCS + VERIFIED-LIVE |
| Moodle wwwroot | `https://moodle.jku.at`, not `/jku`. Moodle **5.1** (error page links to `docs.moodle.org/501`), PHP 8.2.36, theme `boost_union_jku` | VERIFIED-LIVE |
| Moodle mobile services | `enablewebservices=1` but `enablemobilewebservice=0`, `typeoflogin=2` (browser). `launch.php` replies **"servicenotavailable"** (HTTP 404). The mobile-app SSO token flow is **closed**. | VERIFIED-LIVE |
| SSO | Shibboleth IdP `https://shibboleth.im.jku.at/idp/shibboleth`, shared by Moodle, KUSSS and myJKU (all Shibboleth SPs, SAML2 HTTP-Redirect). No ECP endpoint. | VERIFIED-LIVE |
| Login form | The first IdP page is the Shibboleth "Loading Session Information" localStorage step (`csrf_token`, `shib_idp_ls_*`, `_eventId_proceed`). The username/password page is one POST further and was **not** reached. Field names are probably `j_username`/`j_password`. | VERIFIED-LIVE / UNVERIFIED |
| MFA | MFA exists: NetIQ/OpenText Advanced Authentication, enrolment at `mfa.jku.at`, NetIQ Access Manager at `access.jku.at`. The public docs cover **staff and partner accounts** (e.g. EWORK). No public statement says MFA is mandatory for students or enforced on KUSSS/Moodle/myJKU. The SAML requests ask for no MFA context. | FROM-DOCS + VERIFIED-LIVE |
| Mensa | JKU Mensa: Österreichische Mensen site, backed by an **unauthenticated GraphQL GET API** (`backend.mensen.at/api`) that returns weekly JSON plus a PDF link. KHG Mensa and Raab Mensa: plain HTML pages. | VERIFIED-LIVE |
| Rooms | No public room finder. There are building pages and per-building PDF plans. Room codes follow `<building prefix> <number><wing letter>`. A static lookup table is needed. | FROM-DOCS |
| Video | Moodle's CSP whitelists `opencast.jku.at`, `stream.jku.at`, `media.jku.at`, `download.jku.at`, `access.jku.at` | VERIFIED-LIVE |

---

## 1. IT usage rules and policy

### 1.1 Findings

| Source | Relevant clause (paraphrased) | Tag |
|---|---|---|
| **Moodle Nutzungsbedingungen** (dated "Stand: August 2022"), https://moodle.jku.at/admin/tool/policy/viewall.php | **2.1**: the platform may only be used after the terms of use and privacy notice have been acknowledged. **2.2**: breaches can mean immediate loss of access or legal sanctions. | VERIFIED-LIVE (200) |
| same | **3.1 / 3.3**: for the duration and purposes of study or employment. Any other use, explicitly including *private* use, is not permitted. | VERIFIED-LIVE |
| same | **3.4**: anyone who disrupts operation, or uses the platform in a harmful or unlawful way, can be cut off without notice. | VERIFIED-LIVE |
| same | **4.2.1**: access data and passwords must be kept secret and not given to third parties. Any leak must be reported to IM. The **JKU password policy** applies to all IT services. | VERIFIED-LIVE |
| same | **4.2.2**: other users' personal data is confidential and may only be used within the course. | VERIFIED-LIVE |
| same | **4.2.4 / 4.2.5**: users must back up their own data. Courses may be deleted 4 semesters after they start. The platform is not an archive. | VERIFIED-LIVE |
| same | **4.4.1**: other people's works, especially teaching materials, may only be used for the course and must not be passed on. | VERIFIED-LIVE |
| **Moodle Datenschutzerklärung** (same page, Aug 2022) | Every access is logged: who, when, which offering or action. Lecturers can see activity overviews for their courses. The named cookies are `MoodleSession` and `MoodleID`. | VERIFIED-LIVE |
| **Betriebs- und Benützungsordnung des ZID**, Senate 22 Jun 1999, Mitteilungsblatt 6 Oct 1999. Still listed as in force ("Stand 6.10.1999") at https://jku.at/rechtsabteilung/mtb-satzung-co. PDF: https://www.jku.at/fileadmin/gruppen/61/Satzung___Co/Betriebs-_und_Benuetzungsordnung_ZID/Betriebs-_und_Benuetzungsordnung_ZID.pdf | **§5(1)**: services may be used for one's university tasks. **§5(3)**: network access may not be opened to third parties, which includes running information services for third parties on university IT. **§5(5)**: copyright and data-protection duties apply. **§7(2)**: IM sets resource caps (CPU, storage, bandwidth). **§11(1)**: authorisation can be withdrawn for misuse, *including use of resources in a way that disrupts overall operation*. **§11(2)**: exclusion for 2 weeks to 1 semester. The text cites the old UOG 1993. | FROM-DOCS |
| KUSSS `robots.txt` (Last-Modified 2006) | `User-agent: *` / `Disallow: /kusss/` | VERIFIED-LIVE (https://www.kusss.jku.at/robots.txt, 200) |
| Moodle `robots.txt` | none (404) | VERIFIED-LIVE |
| myJKU `robots.txt` | behind SSO (302 to the IdP) | VERIFIED-LIVE |
| Hausordnung V17 (08.10.2026), https://www.jku.at/fileadmin/gruppen/61/Satzung___Co/Hausordnung/2116_Hausordnung_V17_2026_10_08.pdf | No IT-usage clauses. It covers buildings, rooms and private electrical devices. | FROM-DOCS |
| Student privacy notice, https://www.jku.at/datenschutz/studierende | Describes myJKU data processing (Matomo with consent, FCM/APNs push). Nothing about automation, APIs or user duties. | FROM-DOCS |
| JKU "Passwortrichtlinie" | Referenced by the Moodle ToU and the account pages, but no public copy was found. | UNVERIFIED |
| Statements on bots, scripts, scraping, API use or personal automation | **None found** on jku.at, help.jku.at, the Moodle policies or the KUSSS pages. This is absence of evidence only. | UNVERIFIED |
| KUSSS or myJKU terms of use | None published. KUSSS links only to the privacy notice and imprint. | VERIFIED-LIVE (KUSSS index page) |

### 1.2 Assessment

**Verdict:** a single-user, read-only, locally running dashboard is **plausibly within the rules**, but nothing explicitly permits it. Conditions: it logs in with the student's own account, the student authenticates personally, it rate-limits and caches, and it is used for the student's own studies.

None of the published rules forbid personal automation. All of them restrict credential sharing, use beyond study purposes, disruptive load and redistribution. The real risks are:

- (a) handling credentials in a way that amounts to passing them on;
- (b) generating load or log noise that looks like misuse;
- (c) leaking course materials or other people's data;
- (d) turning it into a service for other students. That would mean third-party credentials (ToU 4.2.1) and an "information service for third parties" (ZID §5(3)).

### 1.3 Constraints this implies for JKU Hub

1. **Credentials**
   - Own account only. Never store the password in plain text, and preferably never at all: let the student log in through a real browser window and keep only session cookies.
   - Never send credentials or cookies to any server other than JKU's.
   - No multi-user or hosted mode, and no "log in for a friend".
2. **Read-only and no side effects**
   - Never register, submit, post or acknowledge anything.
   - **Do not auto-accept** the Moodle site policies, the Turnitin EULA or consent screens. The student does that once, personally.
3. **Load**
   - Behave like one human: a small number of sequential requests and roughly ≥3 s between requests per host.
   - Background sync at most every 30 to 60 minutes, with ETag/time-based caching.
   - Back off on 4xx/5xx and avoid Moodle's maintenance windows (February and August, see §2).
4. **No crawling:** honour KUSSS `robots.txt`. Don't spider the public course catalogue; fetch only the user's own pages.
5. **Logging side effects**
   - Moodle logs every access, and lecturers see activity reports.
   - Avoid opening activity pages (`mod/*/view.php`) automatically. They create "viewed" events and can tick view-based completion.
   - Prefer calendar exports and dashboard data.
6. **No redistribution**
   - Cached course files and other students' data (participant lists, forum posts) stay local and private. No cloud sync by default.
   - Clear the cache when the semester ends or the account ends.
7. **Never bypass authentication or MFA.**
8. Optional but good practice:
   - Send a short heads-up to IM (servicedesk@jku.at, kusss@jku.at, support_my@jku.at) describing the tool.
   - Prefer official exports: the KUSSS iCal subscription and the Moodle calendar export.

---

## 2. Moodle public configuration

### 2.1 Instances found

| Instance | wwwroot | How found | Public config | Tag |
|---|---|---|---|---|
| JKU Moodle (main) | `https://moodle.jku.at` (`M.cfg.wwwroot`) | search, front page | POST done | VERIFIED-LIVE (GET / 200, POST 200) |
| RISC Moodle | `https://moodle.risc.jku.at` | search, CT log | POST done | VERIFIED-LIVE (GET / 200, POST 200) |
| RISC old Moodle | `https://www3.risc.jku.at/education/oldmoodle/` | search | **No POST sent.** It is a static HTML snapshot (Last-Modified 2008, Moodle 1.9-era theme `standard`), so it has no PHP endpoint. | VERIFIED-LIVE (200) |
| medmoodle.zml.jku.at (medical faculty?) | ? | CT log | Connection timed out from outside, probably campus-only. Not probed further. | VERIFIED-LIVE (connect timeout) |
| q-moodle / t-moodle.jku.at, q-prmoodle / t-prmoodle.zml.jku.at | ? | CT log only | Test/QA instances, deliberately not probed | UNVERIFIED |

### 2.2 JKU Moodle (`moodle.jku.at`): `tool_mobile_get_public_config`

Request: `POST https://moodle.jku.at/lib/ajax/service-nologin.php?info=tool_mobile_get_public_config`, body `[{"index":0,"methodname":"tool_mobile_get_public_config","args":{}}]`. Result: **200, `error:false`** (VERIFIED-LIVE).

| Field | Value | Meaning |
|---|---|---|
| wwwroot / httpswwwroot | `https://moodle.jku.at` | no `/jku` path |
| sitename | `JKU Moodle` | |
| release / version | *not part of this API* | see "Version" below |
| enablewebservices | **1** | web services are on globally |
| enablemobilewebservice | **0** | the `moodle_mobile_app` service is **disabled** |
| typeoflogin | **2** | via browser (1=app, 2=browser, 3=embedded) |
| launchurl | `https://moodle.jku.at/admin/tool/mobile/launch.php` | |
| identityproviders | `[{name:"JKU Single Sign On", url:"https://moodle.jku.at/auth/shibboleth/index.php", iconurl:".../auth_shibboleth/logo/k.png"}]` | auth_shibboleth |
| tool_mobile_qrcodetype | 2 | QR login configured, but has no effect while the mobile service is off |
| tool_mobile_disabledfeatures | `""` | |
| tool_mobile_iosappid / androidappid | `633359593` / `com.moodle.moodlemobile` | official app, no custom-branded app |
| autolang / lang / langmenu | 1 / `en` / 1 | the browser's Accept-Language wins |
| guestlogin | 1 | guest button shown |
| showloginform | 1 | |
| rememberusername | 2 | optional |
| authloginviaemail / registerauth / authnoneenabled | 0 / `""` / 0 | no self-registration |
| forgottenpasswordurl | `https://help.jku.at/x/hYMf` | |
| maintenanceenabled / maintenancemessage | 0 / `""` | |
| supportavailability | 1 | support page for logged-in users |
| SSO-related, other | No `tool_mfa_enabled` or reCAPTCHA keys in this response. (RISC's response does include them, see below.) | |

**Version:** **5.1** (VERIFIED-LIVE). The `launch.php` error page links to `http://docs.moodle.org/501/en/error/webservice/servicenotavailable`. Other signals: `M.cfg.apibase=https://moodle.jku.at/api` (the router added in 4.5+), `X-Powered-By: PHP/8.2.36`, `Server: Apache`. Theme `boost_union_jku`.

**Live check of the token flow:** `GET https://moodle.jku.at/admin/tool/mobile/launch.php?service=moodle_mobile_app&passport=…&urlscheme=moodlemobile` returned **404** with the Moodle error "Der WebService ist nicht verfügbar (existiert nicht oder ist gesperrt)." (errorcode `servicenotavailable`). VERIFIED-LIVE. Moodle checks this *before* `require_login`, so the result is conclusive without logging in.

**Other front-end facts** (VERIFIED-LIVE, https://moodle.jku.at/ 200):
- Session cookie name: **`MoodleSessionjkuSessionCookie`** (Secure, SameSite=Lax).
- `M.cfg.sessiontimeout = 14400` (4 h), warning at 1200 s.
- `/login/index.php` returns 303 to `/auth/shibboleth/index.php`, which returns 302 to the IdP.
- CSP `form-action`/`frame-src` allow `mystudylist.jku.at`, `opencast.jku.at`, `stream.jku.at`, `media.jku.at`, `download.jku.at`, `shibboleth.im.jku.at`, `jku.zoom.us`, `access.jku.at`, `app.sli.do` and others.
- `X-Frame-Options: sameorigin` and `frame-ancestors 'self'`: Moodle cannot be iframed.
- Front-page notes: Moodle pauses twice a year, in **February and August**. Maintenance news appears on the front page and at `ekg.jku.at`, which is campus network only. There is also a streaming notice about Chrome/Edge.

### 2.3 RISC Moodle (`moodle.risc.jku.at`)

Public config via POST, 200 (VERIFIED-LIVE):

| Field | Value |
|---|---|
| sitename | Research Institute for Symbolic Computation (RISC) |
| enablewebservices / enablemobilewebservice | **1 / 1** |
| typeoflogin | **1** (in app) |
| identityproviders | none (local accounts) |
| registerauth | `email` (self-registration) |
| guestlogin / autolang | 1 / 0 |
| tool_mfa_enabled / enableloginrecaptcha | false / false |
| maintenancemessage | stale text about an upgrade ending 30 July 2026 (maintenance flag = 0) |

The theme is `boost` and `apibase` is present, so it is Moodle ≥4.5. Its accounts are **separate from JKU SSO**.

### 2.4 What this means for JKU Hub (Moodle)

- **The standard Moodle-app SSO token flow is unavailable on moodle.jku.at.** That flow is `launch.php` returning a `moodlemobile://token=` URL. `login/token.php` will not work either: the mobile service is disabled, and SSO users have no Moodle password.
- Options, in order of preference (all need checking during the authenticated capture):
  1. **Calendar export (iCal).** Calendar, then Export, gives an `export_execute.php?userid=…&authtoken=…` URL. It is cheap, token-based, has no session and does not change state. Check that the feature is enabled.
  2. **Session-based AJAX, the same calls the Moodle web UI makes.**
     - After the student logs in through a real browser window, keep the `MoodleSessionjkuSessionCookie` and read `sesskey` from `M.cfg`.
     - Call `/lib/ajax/service.php?sesskey=…&info=…` only for read functions marked `ajax=>true`, e.g. `core_course_get_enrolled_courses_by_timeline_classification` and `core_calendar_get_action_events_by_timesort`.
     - The session lasts 4 h. This is a POST, but the functions called are read-only. UNVERIFIED until captured.
  3. HTML parsing of `/my/courses.php` and course pages: last resort, brittle, and it creates "viewed" log entries.
  4. Check *Preferences, then Security keys* (`/user/managetoken.php`) for any user-visible service tokens. `enablewebservices=1` means some services may exist.
- Do not iframe Moodle (`frame-ancestors 'self'`).
- RISC Moodle would allow the normal app token flow (`login/token.php`) with local RISC credentials. That only matters if the student has a RISC account. UNVERIFIED.

---

## 3. KUSSS

### 3.1 Findings

| Item | Value | Tag |
|---|---|---|
| Final URL | `https://www.kusss.jku.at/` returns **302** to `/kusss/index.action` (200). `/kusss/` also returns **302** to `/kusss/index.action`. | VERIFIED-LIVE |
| Login start | `<form name="loginform" action="login.action" method="get">` with hidden `log=1`. `GET /kusss/login.action?log=1` returns **302** to the IdP (SAML2 HTTP-Redirect, signed AuthnRequest). **A Shibboleth SP, not a direct password form.** | VERIFIED-LIVE |
| SP entityID / ACS | `https://www.kusss.jku.at/shibboleth` / `https://www.kusss.jku.at/Shibboleth.sso/SAML2/POST` (decoded AuthnRequest; no `RequestedAuthnContext`) | VERIFIED-LIVE |
| Cookies (names only) | `JSESSIONID` (Secure, HttpOnly; the value ends in route suffix `.www`), `language` (1 year). Login adds `_opensaml_req_ss%3Amem%3A<hash>` (Shibboleth SP). After login, `_shibsession_*` is expected (UNVERIFIED). | VERIFIED-LIVE |
| Cache headers | `index.action`: `Cache-Control: no-cache`, `Pragma: No-cache`, `Expires: Thu, 01 Jan 1970`, plus meta no-cache. Login redirect: `Cache-Control: private,no-store,no-cache,max-age=0`. | VERIFIED-LIVE |
| Charset | **ISO-8859-1** (header and `<meta>`) | VERIFIED-LIVE |
| Server stack | `Server: Apache` (no version). Footer shows **"KUSSS2 Version 1.1.438"**. The `.action` URLs suggest Apache Struts 2 on a Java app server. | VERIFIED-LIVE / stack UNVERIFIED |
| Maintenance notices | None on `index.action` or the public newsboard (`read-global-messageboard.action`). The newsboard has 3 entries, all about semester dates. | VERIFIED-LIVE |
| Public areas | Course catalogue (`coursecatalogue-start.action`), "Kundmachung", news, guest rooms. `robots.txt` disallows all of `/kusss/`. | VERIFIED-LIVE |
| Calendar export | KUSSS has an "Export" menu: an iCal subscription or a one-off import of your dates. The URL format is not public. | FROM-DOCS https://www.jku.at/studium/studierende/kusss/kusss-faq/terminexport/ |
| Future | myJKU is to replace KUSSS "in the medium term". KUSSS stays for master-data changes and course/exam registration. | FROM-DOCS https://www.jku.at/studium/studierende/myjku/ |
| Mobile hosts (CT log only) | `mkusss.kusss.jku.at`, `qkusss`/`tkusss.kusss.jku.at` (test) | UNVERIFIED |

### 3.2 What this means for JKU Hub (KUSSS)

- Login is SAML: one IdP session gives KUSSS, Moodle and myJKU sessions. Handle cookies per SP host.
- Decode ISO-8859-1 explicitly.
- Prefer the **KUSSS iCal subscription** for timetable and exam dates: one URL, low load, no session. Use HTML only for data iCal lacks (grades, registrations), and fetch those rarely.
- Don't touch the public catalogue in bulk (robots.txt).

---

## 4. SSO / IdP and MFA

### 4.1 Findings

| Item | Value | Tag |
|---|---|---|
| IdP host / entityID | `https://shibboleth.im.jku.at/idp/shibboleth` (scope `jku.at`) | VERIFIED-LIVE (metadata 200) |
| Software | **Shibboleth IdP** (`/idp/profile/SAML2/...`, `execution=e1s1` webflow, `__Host-JSESSIONID`). The `csrf_token` field suggests v4 or later. The exact version is not exposed. Fronted by Apache; the status line reads oddly as `HTTP/1.1 200 200`. | VERIFIED-LIVE / version UNVERIFIED |
| Metadata endpoints | SSO: SAML2 Redirect, POST, POST-SimpleSign; Shibboleth 1.x AuthnRequest. SLO: Redirect, POST, SOAP. NameID: transient, persistent, shibboleth-1.0. **No ECP (`SAML2/SOAP/ECP`) endpoint**, so there is no non-browser SAML login. | VERIFIED-LIVE |
| SPs observed | Moodle `https://moodle.jku.at/shibboleth`, KUSSS `https://www.kusss.jku.at/shibboleth`, myJKU `https://my.jku.at/shibboleth-sp`. ACS for each is `https://<host>/Shibboleth.sso/SAML2/POST`. None sends `RequestedAuthnContext`. | VERIFIED-LIVE (decoded AuthnRequests) |
| First login page (`?execution=e1s1`) | Title "JKU Anmeldedienst - Loading Session Information". `<form name="form1" action="/idp/profile/SAML2/Redirect/SSO?execution=e1s1" method="post">` with fields `csrf_token`, `shib_idp_ls_exception.shib_idp_session_ss`, `shib_idp_ls_success.shib_idp_session_ss`, `shib_idp_ls_value.shib_idp_session_ss`, `shib_idp_ls_exception.shib_idp_persistent_ss`, `shib_idp_ls_success.shib_idp_persistent_ss`, `shib_idp_ls_value.shib_idp_persistent_ss`, `shib_idp_ls_supported`, `_eventId_proceed`. It is auto-submitted by JS. | VERIFIED-LIVE (200) |
| Username/password page (`e1s2`) | Needs that POST, so **not fetched**. Shibboleth defaults are `j_username`, `j_password`, `_eventId_proceed`, `csrf_token`, and possibly `donotcache` and `_shib_idp_revokeConsent`. | UNVERIFIED |
| Framing | IdP CSP `frame-ancestors jku.at *.jku.at`: the login page cannot be embedded in a non-JKU iframe | VERIFIED-LIVE |
| myJKU front | `my.jku.at` (even `/robots.txt`) returns 302 straight to the IdP. Served by `istio-envoy` (Kubernetes/Istio). | VERIFIED-LIVE |
| Second login stack | `access.jku.at` returns 302 to `/nidp/portal`, a **NetIQ/OpenText Access Manager** IdP (cookies `JSESSIONID` path `/nidp`, `UrnNovellNidpClusterMemberId`; JS UI `ospui`). `access.students.jku.at` returns 302 to the same portal. `login.jku.at` exists in CT logs but did not answer (connect timeout). | VERIFIED-LIVE |
| MFA product | Enrolment at **`mfa.jku.at`** (NetIQ Advanced Authentication). Methods include TOTP, NetIQ smartphone push, FIDO2/passkeys, Windows Hello, HOTP, SMS OTP, card and emergency password. There is a "UI-less MFA password" for IMAP/VPN. The docs list the methods for **staff ("Mitarbeiter\*innen") and partner accounts**. | FROM-DOCS https://help.jku.at/im/de/jku-account/multifaktor-login-mfa, https://help.jku.at/x/MAXRCg |
| Where MFA is enforced (docs) | Example login on **EWORK** (`ework.jku.at`, "JKU Access Login") and mentions of `wework.jku.at`, IMAP and VPN | FROM-DOCS https://help.jku.at/im/en/jku-account/multifaktor-login-mfa/anmeldung-mit-mfa-beispiel |
| Students | The student-facing pages (activation, JKU account, SSO help) **do not mention MFA as required**. "Mobile App Authentication" (TOTP app) at `account.jku.at` (NetIQ SSPR, `/sspr/public/activate`) is described for password self-service, and students may reset by e-mail instead. No public statement found that KUSSS, Moodle or myJKU require MFA for k-accounts. | FROM-DOCS https://help.jku.at/im/en/jku-account, https://www.jku.at/studium/studierende/dein-studienstart/aktivierung-der-jku-it-services/ / enforcement UNVERIFIED |

### 4.2 What this means for JKU Hub (SSO/MFA)

- Build login as an **interactive top-level browser window**, such as a system browser or a non-iframed webview. Iframes are blocked, and there is no ECP for headless SAML.
- Capture the SP session cookies after the student finishes login. The tool then does not need to see or store the password, and it keeps working if MFA is added later.
- One IdP session covers all three SPs. Re-authenticate only when an SP session expires (Moodle: 4 h idle).
- Plan for an MFA step that may appear for students in future, possibly via NetIQ/`access.jku.at`. Never automate the second factor.

---

## 5. Mensa menus

### 5.1 Sources

| Mensa | Official link (from jku.at) | Data source | Format | Auth | Cadence | Tag |
|---|---|---|---|---|---|---|
| **JKU Mensa** (Uni-Center; ÖMBG / Österreichische Mensen) | https://www.mensen.at/standort/mensa-jku/ (Nuxt SPA, menu rendered client-side) | **`https://backend.mensen.at/api`** (WPGraphQL). Works via **GET** `?query=…&variables=…`. `Access-Control-Allow-Origin: *`, `Cache-Control: max-age=300`. | JSON. Field `Location.menuplanCurrentWeek` / `menuplanNextWeek` is a **JSON-encoded string**, plus a **PDF** link. | none | weekly (calendar week). On Friday the current-week object only had weekday `5`, so past days are probably dropped. | VERIFIED-LIVE (page 200, API 200). The API is the site's own backend and is **not documented** as public. |
| JKU Mensarei / Ch@t-Café / Science-Café (also ÖMBG) | `mensen.at/standort/cht-cafe/`, `/standort/science-cafe/`, `mensen.at` | same GraphQL, `nodeByUri("standort/<slug>")` | JSON | none | weekly | FROM-DOCS (jku.at food page) / API for these UNVERIFIED |
| **KHG Mensa** (Mengerstraße 23) | https://www.dioezese-linz.at/institution/807510/essen/menueplan returns **301** to **https://www.dioezese-linz.at/khg/mensa/menueplan** | the CMS page (siteswift) | HTML table | none | weekly. On Friday it already showed **next** week (KW 49). | VERIFIED-LIVE (301, 200) |
| **Raab Mensa** (Julius-Raab-Straße 10; Studentenwerk / Sommerhaus Hotel) | http://www.sommerhaus-hotel.at/de/linz#speiseplan | the same page, section `#speiseplan` | HTML (plain HTTP) | none | weekly, Mon to Fri (showed 23 to 27 Nov 2026) | VERIFIED-LIVE (200) |
| `menu.jku.at` "Digitales Menü - JKU" | not linked publicly | JHipster/Angular SPA (`webpackChunkjku_digital_menu`). The JS shows `/api/restaurants`, `/api/menu/{id}/dish-templates`, `/api/restaurant/{id}/dish-templates[/paged]`, `/api/allergens`, `/api/authenticate` (JWT login), and routes `login`, `admin`, `preview`, `dish-list`, `restaurant-info`. Dish model: `name, sides, category, type, allergens[], prices[]`. | JSON API | **probably** login (`api/authenticate`). The API was not probed. | ? | VERIFIED-LIVE (static assets only). Purpose and operator UNVERIFIED; it looks like an authoring tool for digital menu boards. **Do not use without permission.** |
| Legacy `menu.mensen.at/index/index/locid/1` | used by old third-party scrapers | n/a | n/a | n/a | n/a | UNVERIFIED (probably obsolete, not probed) |
| Mensa "Speiseplan Abo" | https://www.mensen.at/speiseplan-abo/ | e-mail subscription | e-mail | sign-up | weekly | VERIFIED-LIVE (link present in page data) |

### 5.2 Structural samples (field names only)

**mensen.at GraphQL** (one GET, VERIFIED-LIVE):
```
GET https://backend.mensen.at/api?query=query Location($u:String!){nodeByUri(uri:$u){... on Location{menuplanCurrentWeek}}}&variables={"u":"standort/mensa-jku"}
→ {"data":{"nodeByUri":{"menuplanCurrentWeek":"<JSON string>"}}}
<JSON string> = {
  week:"48", year:2026, first_day:"2026-11-23", last_day:"2026-11-29",
  url_pdf:"https://backend.mensen.at/menuplan/Menuplan-402002-48-2026.pdf",
  available:true,
  menus:[ { name:"<category>", print:bool, showprice:bool,
            menus:{ "<weekday 1..5>":[ { title_de, price:"x.xx", price_reduced:"x.xx",
                                         mensa_2030:bool, category_id:int,
                                         allergens:{ "<letter>":"<description>" },
                                         informations:{ "<code>":{ name, description, icon:"data:image/png;base64,…" } } } ] } } ]
}
```
- Categories seen: Suppe; Menü Vegan (inkl. Suppe und Salat); Menü Traditionell (inkl. Suppe und Salat); Tagesgerichte.
- Weekday keys are numbers relative to `first_day`.
- The `icon` fields are large base64 PNGs (about 50 KB per response). Strip them and cache.
- A third-party OpenMensa parser (`github.com/cvzi/mensa`, folder `mensenat/`, updated Oct 2026) uses the same endpoint and query. Its locations query also lists *Linz, JKU Science-Cafe*, *Die Mensarei* and *Ch@t Café*. UNVERIFIED (third party).

**KHG Mensa HTML** (VERIFIED-LIVE):
```
<div class="hbtext">Speise plan KW <n></div>
<h4>…Speiseplan KW <n> vom <date range></h4>
<table class="sweTable1">
  <tr class="sweTableRow1"><td colspan="3"><strong><Wochentag></strong></td></tr>
  <tr><td><dish text></td><td><price A></td><td><price B></td></tr>   (A/B meaning not labelled; maybe student/regular)
  <tr><td>Kuchen</td><td></td><td><price></td></tr>
```

**Raab Mensa HTML** (VERIFIED-LIVE):
```
<div id="speiseplan"> … <div class="speiseplan-item">
   <h4><Wochentag>, dd.mm.yyyy</h4>
   <table><tr><td><strong>MENÜ 1</strong><p><dish><br/>…</p></td>
              <td><strong>MENÜ 2</strong><p>…</p></td></tr></table>
```
No prices or allergens. "Restaurant geschlossen" appears as dish text.

### 5.3 What this means for JKU Hub (Mensa)

- JKU Mensa: use the GraphQL GET at most a few times per day (the server says `max-age=300`). Cache per calendar week, and link the `url_pdf` as a fallback. It is an undocumented backend, so code defensively and drop it if ÖMBG objects.
- KHG and Raab: parse HTML at most once a day and tolerate free-form text. Raab is HTTP-only.
- Opening hours (jku.at food page, FROM-DOCS: https://www.jku.at/campus/freizeit/essen-trinken/):
  - Mensa menu line: Mo–Fr 11:00–13:30.
  - KHG: Mo–Fr 11:00–13:00. The KHG page itself says 11:00–13:15.
  - Raab: lunch included in a Mo–Do 06:30–23:30 schedule.

---

## 6. Rooms, map, streaming

### 6.1 Findings

| Item | Value | Tag |
|---|---|---|
| Room finder | No public interactive room finder or campus map found. jku.at's "Campus Map" quicklink goes to the **building index**. | FROM-DOCS https://www.jku.at/campus/der-jku-campus/gebaeude/ (EN `/en/campus/the-jku-campus/buildings/`) |
| Lecture-hall table | Hörsaal → building → room number, e.g. HS 1 = **K 041B** (Keplergebäude, 425 seats), HS 2 = HT 182E, HS 4 = HT 179F, HS 8 = P 013, HS 9 = HG 001, HS 11 = T 005, HS 15 = MZ 001A, HS 18 = S3 Z17 | FROM-DOCS https://jku.at/en/campus/the-jku-campus/lecture-halls-and-seminar-rooms |
| Building prefixes | K Keplergebäude; KG Kopfgebäude; T TNF-Turm; HT Hörsaaltrakt; HG Hörsaalgebäude; MT Science Park 1 (Mechatronik); S2–S5 Science Park 2–5; P Physik; TE Technikum; J Juridicum; MZ Management Center; UC Uni-Center (Mensa); B Bibliothek; BA Bankengebäude; HF Hochschulfonds; H1 House of Schools 1; LC/LP Life Science Center/Park; MI Mikroelektronik; HP Halbleiterphysik; HA/U Hagenberg; LAB/ADM/BIB/LEH MED Campus | FROM-DOCS (same page) |
| Room code grammar | `<prefix> <3-digit number><optional wing letter>`, e.g. `K 034D` (Keplergebäude lists K 034D, not "K 034"), `S3 048`. "TNF" corresponds to prefix `T`. "MT" is Science Park 1. **"LIT" and "SP" are not in the building table.** LIT may be the LIT Open Innovation Center; "SP" may be shorthand for Science Park S2–S5. | FROM-DOCS / LIT and SP UNVERIFIED |
| URL scheme | **No per-room URL.** There is a per-building CMS page `/campus/der-jku-campus/gebaeude/<slug>/`, and a PDF floor plan `/fileadmin/bilderpool/Gebaeude/Campusplan_Gebaeude_PDF/jku-campusplan-<slug>.pdf` (example `jku-campusplan-keplergebaeude.pdf`). Section anchors are CMS ids (`#c33989`), so they are not predictable. Whole-campus PDF: https://jku.at/fileadmin/gruppen/89/jku-campusplan-gesamt-legende.pdf | FROM-DOCS (slug pattern for other buildings UNVERIFIED) |
| Room booking / occupancy | `raumbelegung.jku.at` returns **403** ("JKU Access Info", no index). `erooman.jku.at` exists in CT logs, not probed. | VERIFIED-LIVE / UNVERIFIED |
| Streaming / Opencast hosts | Moodle CSP: `opencast.jku.at`, `stream.jku.at`, `media.jku.at`, `download.jku.at`, `access.jku.at` (media-src and form-action), `mystudylist.jku.at`, `jku.zoom.us`. CT also lists `oc-stream-test.jku.at` and `q-video.jku.at` (test). | VERIFIED-LIVE (CSP header on https://moodle.jku.at/, 200) |
| Moodle video integration | "Opencast Videos" block in courses. The StreamURL activity supports Video Manager links (`download.jku.at/screencast/…`, `streamcfg://download.jku.at/…`), on-demand, and **Live** lecture-hall streams chosen by room. | FROM-DOCS https://help.jku.at/im/en/it-systeme/moodle-lern-und-pruefungsplattform/knowledge-base-fuer-bedienstete/multimedia-inhalte/streamurl |

### 6.2 What this means for JKU Hub (rooms/video)

- Keep a **hand-curated table**: prefix → building name, building page and PDF plan. Normalise room strings from KUSSS/myJKU, e.g. `"HS 1"` to `K 041B` and `"S3 048"` to `S3` + `048`. Link to the building page or PDF, not to a room.
- Treat video links as pointers. Don't download or re-host recordings (Moodle ToU 4.4.1).

---

## 7. Other hostnames from the CT log (existence only, not probed unless listed above)

`app.my.jku.at`, `myq/myt.jku.at` (myJKU test), `api.jku.at`, `semesterplaner.jku.at`, `examroster.jku.at`, `studienhandbuch.jku.at`, `mystudylist.jku.at`, `events.services.im.jku.at`, `gwcal.jku.at`, `account.jku.at`, `accounttest.jku.at`, `mfa.jku.at`, `access.jku.at`, `access.students.jku.at`, `menu.jku.at` (+ q/t), `raumbelegung.jku.at`, `erooman.jku.at`. UNVERIFIED as to purpose.

---

## 8. Open questions for the authenticated capture

1. **IdP:**
   - Field names on the real login page (`e1s2`), and whether a "don't cache"/remember option exists.
   - IdP and SP session lifetimes.
   - Whether a **k-account login ever shows an MFA step**, and on which SP.
   - Whether Shibboleth hands off to NetIQ `access.jku.at`.
2. **Moodle:**
   - Is the **calendar export / iCal authtoken URL** enabled, and what URL does it produce?
   - Which `lib/ajax/service.php` calls do the dashboard and "My courses" make? Record method names and payloads.
   - Does *Security keys* (`/user/managetoken.php`) list any service?
   - How are files served (`pluginfile.php`, `forcedownload`)?
   - Is Opencast embedded via LTI or via direct `opencast.jku.at` links?
   - Is there a site-policy acceptance prompt on first login, and is the 4 h session timeout confirmed in practice?
3. **KUSSS:**
   - The **iCal subscription URL** format, whether it contains a token, its lifetime and what it includes (courses, exams).
   - URLs and HTML structure of timetable, exam registrations and grades pages.
   - Post-login cookies (`_shibsession_*`, `JSESSIONID`) and the session timeout.
   - How room strings are displayed and whether rooms are linked.
4. **myJKU:**
   - API host(s) (e.g. `app.my.jku.at`, `api.jku.at`).
   - Auth model (cookie vs bearer token, token lifetime).
   - Endpoints for courses, exams, grades, calendar and documents, and whether a calendar export exists.
   - Room or map links.
5. **MFA for students:** can or must students enrol at `mfa.jku.at`? What does `account.jku.at` show a student?
6. **Policy:** is there a JKU password policy document, and does IM have any written stance on personal API/automation use? Optionally ask servicedesk@jku.at.
7. **Mensa:** check on a Monday whether `menuplanCurrentWeek` holds all five weekdays. Find out what the two KHG price columns mean.

# Deploy on your own server (Coolify)

JKU Hub runs on your own server as one container built from the repository's `Dockerfile`.
This keeps ground rule 1: your JKU login and data stay on a machine you control, and go only to JKU.

The image switches on server mode: it listens on `0.0.0.0:8321`, keeps everything in `/data`,
logs in to JKU in the background (no window), and sends the login cookie only over HTTPS.

## What you need

- A server with [Coolify](https://coolify.io) and a domain (or subdomain) pointing to it, e.g.
  `hub.example.com`. Coolify's proxy provides HTTPS.
- On your laptop, the JKU Hub folder with its `.venv` (README, "Setup"), to create the key.

## 1. Create the key (on your laptop)

```powershell
.venv\Scripts\jku-hub.exe new-master-key
```

It prints a key and saves nothing. The server encrypts your JKU login, the JKU session and other
secrets with it. Put a copy in your password manager: without it the secrets on the server cannot
be read (the timetable and other data are kept; you would set the passwords and log in again).

## 2. Create the application in Coolify

1. *Projects* → your project → *+ New* → *Public Repository* (or *Private Repository (with
   GitHub App)* for a private repository). URL: `https://github.com/ParcivalLTD/jku-hub`, branch `main`.
2. *Build Pack*: **Dockerfile**. *Base Directory* `/`, *Dockerfile Location* `/Dockerfile`.
3. *Ports Exposes*: **8321**.
4. *Domains*: `https://hub.example.com` (your domain).

## 3. Storage (before the first deploy)

*Configuration* → *Persistent Storage* → *+ Add*:

| Kind | Destination Path | Content |
|---|---|---|
| **Volume Mount** | `/data` | – (database, encrypted secrets, downloaded Moodle files) |
| **File Mount** | `/run/secrets/jku_hub_master_key` | the key from step 1, one line |

Without the volume, everything is lost on the next deploy (the log then says "the data folder
/data is not a volume"). Without the key file the app does not start and the log says why.
When you delete the application, Coolify deletes its volumes by default.

## 4. Environment variables

*Configuration* → *Environment Variables*:

| Name | Value |
|---|---|
| `JKU_HUB_ALLOWED_HOSTS` | `["hub.example.com"]` (your domain, with the brackets and quotes) |

Never put the key or any password here: environment variables show up in `docker inspect`.
Optional features (README, "Optional features") use the same variables as on the laptop.

## 5. Deploy, then set up once

1. *Deploy*. Leave Coolify's own *Healthcheck* off: the image has a health check
   (`/api/health` every minute) that Docker runs while Coolify's is off.
2. Open the application's *Terminal* in Coolify and run, one at a time (each asks for a
   password; nothing is shown or logged):

   | Command | What it does |
   |---|---|
   | `jku-hub set-ui-password` | password for the web page: use a long one, the page is on the internet |
   | `jku-hub set-credentials` | your JKU login, stored encrypted in `/data` with the key file |
   | `jku-hub login` | logs in to JKU in the background (about a minute) |
   | `jku-hub set-anthropic-key` | optional: your Anthropic API key for the chat, checked with Anthropic and stored encrypted in `/data` |

3. Open `https://hub.example.com` and log in. The first syncs start on their own.

If the terminal cannot ask for passwords, restart the container from Coolify and try the
terminal again; the commands never take passwords as arguments, on purpose.

## Updates

Push to `main`, then *Redeploy* in Coolify (or turn on automatic deploys). On start, the database
is upgraded when needed, with a backup next to it in `/data` first.

## What is different from the laptop

- **JKU login**: always in the background with the stored login. "Log in to JKU again" in the web
  page (and `jku-hub login`) tries once. If JKU shows something unexpected (a new question, a
  wrong password), it stops and the page says so; automatic logins stay paused until you try again.
  JKU sees logins and requests from your server's address instead of your laptop's.
- **Moodle files** are saved on the server in `/data/Uni/<term>/<course>` (inside the volume), not
  on your laptop. Getting them from the web page is not built yet.
- **Chat with Claude**: off until you run `jku-hub set-anthropic-key` in the terminal. The server
  then talks to `api.anthropic.com` as well as JKU; what is sent is listed in the README. The old
  `JKU_HUB_AI*` variables are ignored and can be removed.
- **Phone and calendar app**: work now, over HTTPS. Install the page as an app from the phone's
  browser; the calendar feed link from *Settings* can be added to any calendar app.
- The server starts with an empty database and fills it with its own syncs; nothing is copied
  from the laptop.

## Safety

- The web page is on the internet. It answers only for your domain (and `127.0.0.1` inside the
  container, for the health check). After 5 wrong passwords in 5 minutes, logins pause.
- The calendar feed link works without a login by design: treat it like a password; a new link in
  *Settings* revokes the old one.
- The repository holds no secrets or personal data: data, keys, sessions and `.env` are in
  `.gitignore`. Keep it that way.

## Plain Docker instead of Coolify

`docker-compose.yml` runs the same image reachable only from the machine itself
(`http://127.0.0.1:8321`): put the key into `secrets/master.key`, then `docker compose up -d --build`
and run the three commands above with `docker compose exec jku-hub jku-hub <command>`.

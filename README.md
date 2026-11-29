# Web Genie

A Flask website builder with accounts and guest sessions, offline demo generation, an isolated live preview, source tabs, ZIP export, and MongoDB project history.

## Windows PowerShell

Install Python 3.11 or later with the Windows Python launcher. Save web-genie.zip to Downloads, then run:

```powershell
cd "$HOME\Downloads"
Expand-Archive .\web-genie.zip -DestinationPath .\web-genie
cd .\web-genie
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; from dotenv import set_key; set_key('.env','FLASK_SECRET_KEY',secrets.token_hex(32))"
.\.venv\Scripts\python.exe -m flask --app app run
```

Visit http://127.0.0.1:5001. Keep the generated secret stable across restarts. The session cookie expires after 30 days of inactivity. Clearing it loses access to that browser's history. An empty secret uses a temporary per-process key for development.

## Production deployment

Build the Linux container from the repository root. It runs Gunicorn as a non-root user and listens on port 8000 by default. If your host assigns a `PORT`, Gunicorn and the container health check use that port.

```powershell
docker build -t web-genie .
```

Set the following in your hosting service's environment or secret manager. For local Docker, put the same settings in a dedicated, ignored `.env.production` file and start the container as shown below.

| Variable | Value |
| --- | --- |
| `FLASK_SECRET_KEY` | A stable random secret shared by all replicas. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `MONGODB_URI` | A connection string with access to the application database. Use a host reachable from the container and include the database name, such as `web_genie`. For MongoDB running on Docker Desktop with its port published on the host, use `mongodb://host.docker.internal:27017/web_genie` if the port is accessible there. |
| `DEMO_MODE` | Set to `1` for the bundled demo. Set to `0` for live generation. |
| `AI_PROVIDER` and provider credentials | For live OpenAI generation, set `AI_PROVIDER=openai`, `OPENAI_API_KEY` and `OPENAI_MODEL`. For Gemini, set `AI_PROVIDER=gemini`, `GEMINI_API_KEY` and `GEMINI_MODEL`. |

```powershell
docker run --rm -d --name web-genie --env-file .env.production -p 127.0.0.1:8000:8000 web-genie
curl.exe --fail --retry 10 --retry-connrefused http://127.0.0.1:8000/healthz
```

For a local smoke test, expect `{"status":"ok"}`. Use `docker logs web-genie` to inspect the running container and `docker stop web-genie` when finished. The commands assume the default container port.

Point your hosting service or HTTPS reverse proxy at the container's listening port. Production mode reads settings from the process environment, requires a stable session secret, and sets secure cookies. If live generation is enabled, missing provider settings stop startup. `GET /healthz` checks the web process without calling MongoDB or an AI provider. If enabling paid generation, restrict access or rate-limit `POST /api/generate` at the proxy because guests can generate sites. Give the proxy enough time for generation requests to finish.

On the deployed HTTPS URL, verify guest generation and ZIP download, then register, sign in and save a project. Restart the service and reopen the saved project to check MongoDB persistence and session continuity.

## MongoDB

For a local database with Docker Desktop running, use a second PowerShell window:

```powershell
docker run --name web-genie-mongo -p 127.0.0.1:27017:27017 -v web-genie-data:/data/db -d mongo:8
```

The default URI in .env matches this container. On subsequent starts use `docker start web-genie-mongo`. Alternatively, install MongoDB Community Server as a Windows service and start the MongoDB service. For Atlas, create a database user, allow your client IP and put your connection string with the web_genie database in MONGODB_URI. Restart Flask after configuration changes. MongoDB backs accounts and saved projects.

## Generation modes

DEMO_MODE=1 (the example configuration default) returns the same bundled Studio North website for every prompt. Generation, preview and download work without MongoDB or an API key. For live generation edit .env, set DEMO_MODE=0, OPENAI_API_KEY and OPENAI_MODEL to a model available to your account supporting structured output on the Responses API. Restart Flask. The server sends your brief to OpenAI. The output contract requires title, html, css and javascript. Empty JavaScript is valid.

## Try the flow

Choose Portfolio, Restaurant or Product, edit the brief, and generate. Switch Desktop/Mobile, inspect the source, and download the ZIP. Extract all three files together and open index.html. Save Project records the original generation prompt even if you subsequently edit the textarea. Open Project history to reopen, rename or delete. A failed generation keeps the previous result.

## Layout and endpoints

- app.py — configuration, session, CSRF protection, generation and download routes.
- website.py — official OpenAI SDK, structured response validation, preview assembly and export.
- history.py — PyMongo project routes and per-owner queries.
- templates/ and static/ — HTML, CSS and vanilla JavaScript builder.
- demo/ — offline example website. tests/ — Flask integration test.

POST /api/generate and POST /api/download accept JSON. GET/POST /api/projects list/create. GET/PATCH/DELETE /api/projects/<id> reopen, rename or delete. API requests use the page's CSRF token and signed session cookie. Generated source is shown with textContent. The preview uses an opaque-origin iframe with allow-scripts and a resource-restricting CSP. Opening exported files runs them outside the builder sandbox.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The integration tests cover account sign-in, demo generation, sandbox markup, preview CSP, ZIP export, project CRUD, owner isolation, and error responses using a MongoDB test double. Production configuration tests cover startup validation, secure cookies, and liveness. Live OpenAI output needs a funded key and supported model. Real database persistence needs a running MongoDB service or Atlas credentials.

The private Sites edition is a static demo. It uses the bundled sample and stores history in the current browser. The downloadable project runs Flask and uses MongoDB for history.

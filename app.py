import json
import os
from secrets import compare_digest, token_hex

from dotenv import load_dotenv
from flask import Flask, redirect, jsonify, render_template, request, send_file, session
from openai import OpenAIError
from werkzeug.exceptions import HTTPException

from website import generate_site, render_html, site_zip, validate_site


def create_app(config=None):
    production = os.getenv("WEB_GENIE_PRODUCTION") == "1"
    if not production:
        load_dotenv()

    secret_key = os.getenv("FLASK_SECRET_KEY")
    mongodb_uri = os.getenv("MONGODB_URI")
    demo_mode = os.getenv("DEMO_MODE", "1")
    if production:
        if len((secret_key or "").strip()) < 32:
            raise RuntimeError("Set FLASK_SECRET_KEY to a stable random value of at least 32 characters.")
        if not (mongodb_uri or "").startswith(("mongodb://", "mongodb+srv://")):
            raise RuntimeError("Set MONGODB_URI to a MongoDB connection URI.")
        if demo_mode not in {"0", "1"}:
            raise RuntimeError("Set DEMO_MODE to 0 or 1.")

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secret_key or token_hex(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production or os.getenv("FLASK_SECURE_COOKIE") == "1",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,
        MAX_CONTENT_LENGTH=2_000_000,
        DEMO_MODE=demo_mode == "1",
        AI_PROVIDER=(os.getenv("AI_PROVIDER") or "openai").strip().lower(),
        OPENAI_API_KEY=os.getenv("OPENAI_API_KEY"),
        OPENAI_MODEL=os.getenv("OPENAI_MODEL"),
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY"),
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", None if production else "gemini-3.6-flash"),
        MONGODB_URI=mongodb_uri,
    )
    if config:
        app.config.update(config)

    provider = app.config["AI_PROVIDER"]
    provider_prefix = "GEMINI" if provider == "gemini" else "OPENAI"
    api_key_setting = f"{provider_prefix}_API_KEY"
    model_setting = f"{provider_prefix}_MODEL"
    if production and not app.config["DEMO_MODE"]:
        if provider not in {"openai", "gemini"}:
            raise RuntimeError("Set AI_PROVIDER to openai or gemini for live generation.")
        if not all((app.config[setting] or "").strip() for setting in (api_key_setting, model_setting)):
            raise RuntimeError(f"Set {api_key_setting} and {model_setting}, or enable demo mode.")

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/")
    def landing():
        return redirect("/builder" if session.get("owner_id") else "/login")

    @app.get("/builder")
    def builder():
        if "owner_id" not in session:
            session.update(owner_id=token_hex(24), csrf=token_hex(32))
            session.permanent = True
        return render_template("builder.html", demo=app.config["DEMO_MODE"], csrf=session["csrf"])

    @app.after_request
    def response_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.before_request
    def protect_api():
        if request.path.startswith("/api/"):
            token = session.get("csrf", "")
            supplied = request.headers.get("X-CSRF-Token", "")
            if not session.get("owner_id") or not token or not supplied.isascii() or not compare_digest(token, supplied):
                return jsonify(error="Reload the builder to start or restore your session."), 403

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code
        return error

    @app.post("/api/generate")
    def generate():
        try:
            prompt = clean_prompt(json_body().get("prompt"))
        except ValueError as error:
            return jsonify(error=str(error)), 400

        demo = app.config["DEMO_MODE"]
        try:
            site = generate_site(prompt + "\nDesign direction: Create expressive motion that suits the brief: a "
                                 "choreographed hero entrance, a slowly moving abstract background, "
                                 "and responsive hover/focus effects. Prefer transforms and opacity. "
                                 "Respect prefers-reduced-motion, keep content visible without JS, "
                                 "avoid flashing and respect any request for minimal or no motion.",
                                 demo, app.config[api_key_setting], app.config[model_setting], provider=provider)
        except json.JSONDecodeError:
            return jsonify(error="The AI returned unreadable website data. Please try again."), 502
        except ValueError as error:
            return jsonify(error=str(error)), 502
        except RuntimeError as error:
            return jsonify(error=str(error)), 503
        except OpenAIError:
            return jsonify(error="OpenAI could not generate the website. Check your API settings or try again."), 502

        return jsonify(site=site, demo=demo, preview=render_html(site, preview=True))

    @app.post("/api/download")
    def download():
        try:
            site = validate_site(json_body().get("site"))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return send_file(site_zip(site), mimetype="application/zip", as_attachment=True,
                         download_name="web-genie-website.zip")

    from accounts import install_accounts
    install_accounts(app)
    from history import install_history
    install_history(app, json_body, clean_prompt)
    return app


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Send a JSON object.")
    return data


def clean_prompt(prompt):
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 4000:
        raise ValueError("Enter a website description between 1 and 4,000 characters.")
    return prompt.strip()

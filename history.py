from datetime import datetime, timezone
from uuid import uuid4

from flask import abort, jsonify, request, session
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from website import render_html, validate_site


def install_history(app, json_body, clean_prompt):
    collection = app.config.get("PROJECT_COLLECTION")
    def records():
        nonlocal collection
        if collection is None:
            uri = app.config.get("MONGODB_URI")
            if not uri:
                abort(503, "Configure MONGODB_URI to use project history.")
            client = MongoClient(uri, serverSelectionTimeoutMS=3000, timeoutMS=5000)
            collection = client.get_default_database("web_genie").projects
        return collection

    @app.errorhandler(PyMongoError)
    def database_error(error):
        return jsonify(error="MongoDB is unavailable. Check MONGODB_URI and the database service."), 503

    @app.errorhandler(ValueError)
    def bad_data(error):
        return jsonify(error=str(error)), 400

    @app.route("/api/projects", methods=["GET", "POST"])
    def projects():
        owner = session["owner_id"]
        if request.method == "GET":
            rows = records().find({"owner_id": owner}, {"title": 1, "updated_at": 1}).sort("updated_at", -1)
            return jsonify(projects=list(rows))
        data = json_body()
        site = validate_site(data.get("site"))
        now = datetime.now(timezone.utc)
        row = dict(_id=uuid4().hex, owner_id=owner, site=site, title=site["title"],
                   prompt=clean_prompt(data.get("prompt")), demo=data.get("demo") is True,
                   created_at=now, updated_at=now)
        records().insert_one(row)
        return jsonify(id=row["_id"]), 201

    @app.route("/api/projects/<project_id>", methods=["GET", "PATCH", "DELETE"])
    def project(project_id):
        query = {"_id": project_id, "owner_id": session["owner_id"]}
        if request.method == "GET":
            row = records().find_one(query, {"owner_id": 0})
            if row:
                row["site"] = validate_site(row["site"])
                row["preview"] = render_html(row["site"], preview=True)
                return jsonify(row)
        elif request.method == "PATCH":
            title = json_body().get("title")
            if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
                abort(400, "Enter a project name of 1 to 100 characters.")
            if records().update_one(query, {"$set": {"title": title.strip(), "updated_at": datetime.now(timezone.utc)}}).matched_count:
                return jsonify(ok=True)
        elif records().delete_one(query).deleted_count:
            return jsonify(ok=True)
        abort(404, "Project not found.")

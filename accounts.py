import re
from secrets import compare_digest, token_hex
from uuid import uuid4

from flask import abort, redirect, render_template, request, session
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.security import check_password_hash, generate_password_hash


def install_accounts(app):
    accounts = app.config.get("ACCOUNT_COLLECTION")

    def users():
        nonlocal accounts
        if accounts is None:
            client = MongoClient(app.config.get("MONGODB_URI") or "mongodb://127.0.0.1:27017",
                                 serverSelectionTimeoutMS=3000, timeoutMS=5000)
            accounts = client.get_default_database("web_genie").users
        return accounts

    def verify_form():
        token = session.get("csrf", "")
        value = request.form.get("csrf", "")
        if not token or not value.isascii() or not compare_digest(value, token):
            abort(403, "Refresh the page and try again.")

    @app.route("/login", methods=["GET", "POST"])
    @app.route("/register", methods=["GET", "POST"])
    def account():
        register = request.path == "/register"
        session.setdefault("csrf", token_hex(32))
        error, email = "", ""
        if request.method == "POST":
            verify_form()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                error = "Enter a valid email address."
            elif not 1 <= len(password) <= 256 or (register and len(password) < 8):
                error = "Use a password between 8 and 256 characters." if register else "Check your email and password."
            else:
                try:
                    if register:
                        user = {"_id": email, "owner_id": uuid4().hex, "hash": generate_password_hash(password)}
                        users().insert_one(user)
                    else:
                        user = users().find_one({"_id": email})
                        if not user or not check_password_hash(user["hash"], password):
                            error = "Check your email and password."
                    if not error:
                        guest = session.get("guest_owner") or (session.get("owner_id") if not session.get("email") else None)
                        session.clear()
                        session.update(owner_id=user["owner_id"], email=email, guest_owner=guest, csrf=token_hex(32))
                        session.permanent = True
                        return redirect("/builder")
                except DuplicateKeyError:
                    error = "This email already has an account. Sign in below."
                except PyMongoError:
                    error = "Accounts need MongoDB. Start the database or continue as a guest."
        return render_template("account.html", register=register, email=email, error=error)

    @app.post("/logout")
    def logout():
        verify_form()
        guest = session.get("guest_owner")
        session.clear()
        if guest:
            session.update(owner_id=guest, csrf=token_hex(32))
            session.permanent = True
        return redirect("/login")

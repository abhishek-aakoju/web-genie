import json
import re
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from bs4 import BeautifulSoup
import os
from openai import OpenAI, OpenAIError

FIELDS = {"title": 100, "html": 140_000, "css": 100_000, "javascript": 80_000}
DEMO_DIR = Path(__file__).parent / "demo"
PREVIEW_POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "img-src data: blob:; font-src data:; media-src data: blob:; "
    "base-uri 'none'; form-action 'none'"
)


def validate_site(data):
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise ValueError("The website response is missing required fields.")
    site = {}
    for field, limit in FIELDS.items():
        value = data[field]
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"The generated {field} is invalid or too long.")
        site[field] = value.strip()
        if field != "javascript" and not site[field]:
            raise ValueError(f"The generated {field} is empty.")

    html = site["html"]
    for tag in ("html", "head", "body"):
        if not re.search(rf"<{tag}(?:\s[^>]*)?>", html, re.I) or not re.search(rf"</{tag}\s*>", html, re.I):
            raise ValueError("The generated HTML must contain a complete page.")
    page = BeautifulSoup(html, "html.parser")
    if not page.html or not page.head or not page.body or not page.body.contents:
        raise ValueError("The generated HTML must contain a complete page with content.")
    if page.find(["script", "style", "link", "base"]):
        raise ValueError("The generated page must keep CSS and JavaScript in separate fields.")
    return site


def generate_site(prompt, demo, api_key, model):
    if demo:
        return validate_site({
            "title": "Studio North",
            "html": (DEMO_DIR / "index.html").read_text(encoding="utf-8"),
            "css": (DEMO_DIR / "style.css").read_text(encoding="utf-8"),
            "javascript": (DEMO_DIR / "script.js").read_text(encoding="utf-8"),
        })

    if os.getenv("AI_PROVIDER", "").lower() == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY in .env and restart Flask.")
        client = OpenAI(
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            timeout=90,
            max_retries=0,
        )
        try:
            result = client.chat.completions.create(
                model=os.getenv("GEMINI_MODEL", "gemini-3.6-flash"),
                messages=[
                    {"role": "system", "content": (
                        "Build a complete responsive static website for the user's brief. "
                        "Return title, html, css and javascript as strings. Include explicit "
                        "html, head and body tags with closing tags. Keep all CSS and JS "
                        "in their separate fields. No script, style, link or base tags in "
                        "the HTML. Use no external dependencies. JavaScript may be empty."
                    )},
                    {"role": "user", "content": prompt},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "website",
                        "schema": {
                            "type": "object",
                            "properties": {f: {"type": "string"} for f in FIELDS},
                            "required": list(FIELDS),
                            "additionalProperties": False,
                        },
                    },
                },
            )
        except OpenAIError as error:
            status = getattr(error, "status_code", None)
            messages = {
                400: "Gemini rejected the request. Check the key and model settings.",
                401: "Gemini could not authenticate your API key.",
                403: "Gemini denied access. Check your project's API permissions.",
                404: "The Gemini model was not found. Check GEMINI_MODEL in .env.",
                429: "Gemini's quota or rate limit was reached. Check usage in AI Studio.",
            }
            raise RuntimeError(messages.get(status, "Could not reach Gemini. Try again.")) from error
        if not result.choices or result.choices[0].finish_reason != "stop":
            raise ValueError("Gemini did not finish the website. Try a shorter brief.")
        content = result.choices[0].message.content
        if not content:
            raise ValueError("Gemini returned an empty website.")
        return validate_site(json.loads(content))

    if not api_key or not model:
        raise RuntimeError("Set OPENAI_API_KEY and OPENAI_MODEL, or enable demo mode.")

    client = OpenAI(api_key=api_key, timeout=90, max_retries=1)
    response = client.responses.create(
        model=model,
        instructions=(
            "Build one responsive static website for the user's brief. Return a short title, "
            "a full HTML document with html, head, body, and viewport, separate CSS, and "
            "separate vanilla JavaScript (empty if unused). Include no script, style, link, "
            "or base tags in HTML. Use no external dependencies or network requests. "
            "Use semantic HTML and accessible controls. Use CSS for decorative graphics."
        ),
        input=prompt,
        text={"format": {
            "type": "json_schema",
            "name": "generated_website",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {field: {"type": "string"} for field in FIELDS},
                "required": list(FIELDS),
                "additionalProperties": False,
            },
        }},
        max_output_tokens=12000,
    )
    if response.status != "completed" or not response.output_text:
        raise ValueError("The AI did not return a complete website. Try a simpler brief.")
    return validate_site(json.loads(response.output_text))


def render_html(site, *, preview):
    page = BeautifulSoup(site["html"], "html.parser")
    for meta in page.find_all("meta", attrs={"http-equiv": True}):
        meta.decompose()

    viewport = page.head.find("meta", attrs={"name": re.compile("^viewport$", re.I)})
    if viewport is None:
        viewport = page.new_tag("meta", attrs={"name": "viewport"})
        page.head.append(viewport)
    viewport["content"] = "width=device-width, initial-scale=1"
    charset = page.new_tag("meta", charset="utf-8")
    page.head.insert(0, charset)

    if preview:
        policy = page.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy", "content": PREVIEW_POLICY})
        page.head.insert(1, policy)
        style = page.new_tag("style")
        style.string = re.sub(r"</style", lambda _: r"<\2f style", site["css"], flags=re.I)
        page.head.append(style)
        script = page.new_tag("script")
        # Base64 keeps generated JavaScript out of the HTML parser's script context.
        from base64 import b64encode
        encoded = b64encode(site["javascript"].encode()).decode("ascii")
        script.string = (
            "const code = new TextDecoder().decode(Uint8Array.from("
            f"atob('{encoded}'), c => c.charCodeAt(0)));"
            "const js = document.createElement('script');"
            "js.textContent = code; document.body.append(js);"
        )
    else:
        page.head.append(page.new_tag("link", rel="stylesheet", href="style.css"))
        script = page.new_tag("script", src="script.js")
    page.body.append(script)
    return str(page) if page.find(string=lambda item: type(item).__name__ == "Doctype") else f"<!doctype html>\n{page}"


def site_zip(site):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("index.html", render_html(site, preview=False))
        archive.writestr("style.css", site["css"])
        archive.writestr("script.js", site["javascript"])
    buffer.seek(0)
    return buffer

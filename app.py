import re
import threading
import time
from collections import defaultdict, deque

from flask import Flask, jsonify, request, send_from_directory

import detector
import sarvam

sarvam.load_env()
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
MAX_TEXT = 4000

# The API key has limited credit, so cap both each visitor and the whole site.
PER_VISITOR, SITE_WIDE, WINDOW = 60, 600, 3600
_hits, _lock = defaultdict(deque), threading.Lock()


class BadRequest(Exception):
    pass


def allowed(visitor, now=None):
    now = now or time.time()
    with _lock:
        for key in [k for k, q in _hits.items() if q and q[-1] < now - WINDOW]:
            del _hits[key]
        for key, limit in ((visitor, PER_VISITOR), ("*", SITE_WIDE)):
            q = _hits[key]
            while q and q[0] < now - WINDOW:
                q.popleft()
            if len(q) >= limit:
                return False
        _hits[visitor].append(now)
        _hits["*"].append(now)
    return True


@app.before_request
def limit():
    if request.path.startswith("/api/"):
        # Render puts the visitor first, then its own proxies. A visitor can fake this, so SITE_WIDE is the real cap.
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        if not allowed(forwarded or request.remote_addr):
            return jsonify(error="busy"), 429


@app.after_request
def headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; media-src 'self' data: blob:; img-src 'self' data: blob:; frame-ancestors 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.errorhandler(BadRequest)
def bad_request(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="too_large"), 413


@app.errorhandler(sarvam.SarvamError)
def sarvam_failed(e):
    app.logger.error("Sarvam %s: %s", e.status, e)
    return jsonify(error="busy" if e.status in (429, 503) else "failed"), 503 if e.status in (429, 503) else 502


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest("failed")
    return data


def text_from(data, key="text", limit=MAX_TEXT):
    text = data.get(key)
    if not isinstance(text, str) or not text.strip():
        raise BadRequest("empty")
    return text.strip()[:limit]


def language_from(data):
    language = str(data.get("language"))
    if language not in sarvam.LANGUAGES:
        raise BadRequest("failed")
    return language


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.post("/api/check")
def check():
    return jsonify(detector.analyse(text_from(body())))


@app.post("/api/explain")
def explain():
    data = body()
    text, language = text_from(data), language_from(data)
    if data.get("verdict") not in (detector.SCAM, detector.SUSPICIOUS, detector.CLEAR):
        raise BadRequest("failed")
    sent = data.get("flags") if isinstance(data.get("flags"), list) else []
    flags = [f for f in detector.FLAGS if f in sent]
    return jsonify(detector.explain(text, language, data["verdict"], str(data.get("category")), flags,
                                    detector.find_links(text)))


@app.post("/api/speak")
def speak():
    data = body()
    return jsonify(audio=sarvam.speak(text_from(data, limit=1200), language_from(data)))


@app.post("/api/transcribe")
def transcribe():
    f = request.files.get("audio")
    if not f:
        raise BadRequest("empty")
    return jsonify(sarvam.transcribe(f.filename or "audio.webm", f.stream, (f.mimetype or "audio/webm")))


@app.post("/api/read-image")
def read_image():
    image = body().get("image")
    if not isinstance(image, str) or not re.match(r"data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+\Z", image):
        raise BadRequest("failed")
    return jsonify(text=sarvam.read_image(image))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)

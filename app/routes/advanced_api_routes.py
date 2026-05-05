"""Advanced API v2 — /api/v2/..."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Blueprint, request, jsonify, send_file, current_app
from app.services.groq_service import generate_story
from app.services.image_service import generate_panel_image
from app.services.advanced_story_service import StoryStyle, StoryTone, analyze_sentiment, summarize_text
from app.services.database import get_db
from app.services.export_service import export_to_markdown, export_to_html, export_to_pdf
import os

advanced_api_bp = Blueprint("advanced_api", __name__)


def _fetch_panels_with_images(panels: list) -> list:
    def fetch(p):
        p["image_url"] = generate_panel_image(
            p["image_search_query"],
            p["panel"],
            p.get("style", ""),   # style for SD prompt boost
        )
        return p

    # Max 4 workers — HF Inference API needs breathing room between requests
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = [ex.submit(fetch, p) for p in panels]
        results = [f.result() for f in as_completed(futures)]

    results.sort(key=lambda x: x["panel"])
    return results


@advanced_api_bp.route("/generate-styled", methods=["POST"])
def generate_styled():
    data       = request.get_json(silent=True) or {}
    prompt     = (data.get("prompt") or "").strip()
    num_panels = int(data.get("panels", 6))
    style      = data.get("style", "epic")
    tone       = data.get("tone",  "formal")

    if not prompt:
        return jsonify({"success": False, "error": "prompt is required"}), 400

    # Clamp panels to safe range
    num_panels = max(4, min(20, num_panels))

    try:
        panels = generate_story(prompt, num_panels, style, tone)
    except Exception as exc:
        current_app.logger.error("Story generation error: %s", exc)
        msg = str(exc)
        if "timeout" in msg.lower() or "timed out" in msg.lower():
            msg = f"Request timed out generating {num_panels} panels. Try fewer panels or a shorter prompt."
        return jsonify({"success": False, "error": msg}), 500

    try:
        panels = _fetch_panels_with_images(panels)
    except Exception as exc:
        current_app.logger.error("Image fetch error: %s", exc)
        # Don't fail the whole request — return panels without images
        for p in panels:
            if "image_url" not in p:
                p["image_url"] = ""

    # Save to DB
    story_id = None
    try:
        story_id = get_db().save_story(prompt, panels, style, tone)
    except Exception as exc:
        current_app.logger.warning("DB save failed: %s", exc)

    return jsonify({
        "success":  True,
        "story_id": story_id,
        "style":    style,
        "tone":     tone,
        "panels":   panels,
    })


@advanced_api_bp.route("/stories", methods=["GET"])
def list_stories():
    try:
        limit  = int(request.args.get("limit",  50))
        offset = int(request.args.get("offset",  0))
        db     = get_db()
        return jsonify({"success": True, "stories": db.list_stories(limit, offset), "stats": db.get_stats()})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@advanced_api_bp.route("/stories/search", methods=["GET"])
def search_stories():
    try:
        q  = request.args.get("q", "").strip()
        db = get_db()
        return jsonify({"success": True, "results": db.search_stories(q)})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@advanced_api_bp.route("/stories/<int:story_id>", methods=["GET"])
def get_story(story_id):
    try:
        story = get_db().get_story(story_id)
        if not story:
            return jsonify({"success": False, "error": "not found"}), 404
        return jsonify({"success": True, "story": story})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@advanced_api_bp.route("/stories/<int:story_id>", methods=["PUT"])
def update_story(story_id):
    try:
        data = request.get_json(silent=True) or {}
        get_db().update_story(story_id, **data)
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@advanced_api_bp.route("/stories/<int:story_id>", methods=["DELETE"])
def delete_story(story_id):
    try:
        get_db().delete_story(story_id)
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@advanced_api_bp.route("/stories/<int:story_id>/export/<fmt>", methods=["GET"])
def export_story(story_id, fmt):
    story = get_db().get_story(story_id)
    if not story:
        return jsonify({"error": "not found"}), 404

    try:
        if fmt == "markdown":
            path = export_to_markdown(story)
            path = os.path.abspath(path)
            return send_file(path, as_attachment=True,
                             download_name=os.path.basename(path))

        elif fmt == "html":
            path = export_to_html(story)
            path = os.path.abspath(path)
            return send_file(path, as_attachment=True,
                             download_name=os.path.basename(path))

        elif fmt == "pdf":
            path = export_to_pdf(story)
            if not path:
                return jsonify({"error": "PDF export failed. Run: pip install reportlab==4.2.2"}), 500
            path = os.path.abspath(path)
            if not os.path.exists(path):
                return jsonify({"error": f"PDF file not found at: {path}"}), 500
            return send_file(path, as_attachment=True,
                             download_name=os.path.basename(path),
                             mimetype="application/pdf")

        else:
            return jsonify({"error": f"Unknown format: {fmt}"}), 400

    except Exception as exc:
        current_app.logger.error("export error fmt=%s story=%s: %s", fmt, story_id, exc)
        return jsonify({"error": str(exc)}), 500


@advanced_api_bp.route("/analyze/sentiment", methods=["POST"])
def sentiment():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text required"}), 400
    result  = analyze_sentiment(text)
    summary = summarize_text(text)
    return jsonify({"text": text[:100], "sentiment": result, "summary": summary})


@advanced_api_bp.route("/styles", methods=["GET"])
def get_styles():
    return jsonify({
        "styles": [s.value for s in StoryStyle],
        "tones":  [t.value for t in StoryTone],
    })


@advanced_api_bp.route("/cache/clear", methods=["POST"])
def clear_cache():
    from app.services.image_service import _mem_cache
    _mem_cache.clear()
    return jsonify({"success": True, "message": "Cache cleared"})


@advanced_api_bp.route("/stats", methods=["GET"])
def stats():
    from datetime import datetime
    return jsonify({"database": get_db().get_stats(), "timestamp": datetime.now().isoformat()})
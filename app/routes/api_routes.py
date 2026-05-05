"""Legacy API v1 — /api/generate and /api/retry-image"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Blueprint, request, jsonify, current_app
from app.services.groq_service import generate_story
from app.services.image_service import generate_panel_image

api_bp = Blueprint("api", __name__)


@api_bp.route("/generate", methods=["POST"])
def generate():
    data       = request.get_json(silent=True) or {}
    prompt     = (data.get("prompt") or "").strip()
    num_panels = int(data.get("panels", 4))
    style      = data.get("style", "epic")
    tone       = data.get("tone", "formal")

    if not prompt:
        return jsonify({"success": False, "error": "prompt is required"}), 400
    if not (1 <= num_panels <= 6):
        num_panels = 4

    try:
        panels = generate_story(prompt, num_panels, style, tone)
    except Exception as exc:
        current_app.logger.error("Story generation failed: %s", exc)
        return jsonify({"success": False, "error": str(exc)}), 500

    # Fetch images in parallel
    def fetch(p):
        p["image_url"] = generate_panel_image(p["image_search_query"], p["panel"])
        return p

    with ThreadPoolExecutor(max_workers=min(num_panels, 6)) as ex:
        futures = {ex.submit(fetch, p): p for p in panels}
        result  = []
        for fut in as_completed(futures):
            result.append(fut.result())

    result.sort(key=lambda x: x["panel"])
    return jsonify({"success": True, "panels": result})


@api_bp.route("/retry-image", methods=["POST"])
def retry_image():
    data  = request.get_json(silent=True) or {}
    query = (data.get("image_prompt") or data.get("query") or "").strip()
    index = int(data.get("panel_index", 0))
    style = (data.get("style") or "").strip()

    if not query:
        return jsonify({"success": False, "error": "image_prompt required"}), 400

    # Use a different offset so we get a different image (bypass cache)
    img = generate_panel_image(f"{query} variation {index}", index + 10, style)
    return jsonify({"success": True, "image_url": img})
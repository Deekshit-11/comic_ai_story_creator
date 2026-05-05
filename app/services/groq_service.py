"""
groq_service.py
Generates rich multi-panel comic stories using Groq LLaMA.
TOKEN-OPTIMISED: stays well under 12 000 TPM on free tier.

IMPORTANT — also change GROQ_MODEL in config.py to:
    "llama-3.1-8b-instant"   ← 6,000,000 TPM (free tier)
instead of:
    "llama-3.3-70b-versatile" ← 12,000 TPM (always hits limit)
"""

import json
import re
import requests as _requests
from flask import current_app

MAX_PANELS       = 6     # hard cap — more panels = more tokens
MAX_PROMPT_CHARS = 180   # trim user prompt before sending to Groq

STYLE_HINTS = {
    "epic":      "grand heroic battles legendary stakes world-building",
    "romantic":  "intimate love longing sacrifice heartfelt connection",
    "horror":    "dread shadow psychological shock mounting terror",
    "scifi":     "futuristic AI cosmic civilizations advanced tech",
    "fantasy":   "magic creatures lore sorcery enchanted realms",
    "comedy":    "witty absurd misunderstandings sharp comic timing",
    "mystery":   "suspense clues unreliable narrators jaw-dropping reveal",
    "adventure": "action exotic locations life-or-death daring heroes",
    "drama":     "moral dilemmas sacrifice failure redemption raw emotion",
    "noir":      "corruption rain-soaked streets fatalistic dark atmosphere",
}

TONE_HINTS = {
    "formal":        "literary sophisticated vocabulary complex sentences",
    "casual":        "warm conversational accessible like a friend",
    "lyrical":       "poetic musical sensory imagery rhythm metaphor",
    "ironic":        "sharp irony dark wit satirical subverted expectations",
    "inspirational": "uplifting hopeful courage transformation resilience",
}


def _build_system(style: str, tone: str, num_panels: int) -> str:
    s = STYLE_HINTS.get(style, "cinematic vivid engaging storytelling")
    t = TONE_HINTS.get(tone,   "clear engaging prose")
    return (
        f"You are a comic writer. Genre:{style}({s}). Tone:{t}.\n"
        f"Output ONLY a JSON array of exactly {num_panels} objects. No markdown, no fences.\n"
        f"Each object needs exactly these 8 keys:\n"
        f" panel(int), title(str 4-6 words), story(str 3-5 sentences no newlines),\n"
        f" image_search_query(str 5-8 words: subject+setting+action+mood),\n"
        f" dialogue(str or ''), caption(str 1 sentence), panel_type(wide|portrait|square),\n"
        f" mood(one word), sound_effect(str or '')\n"
        f"Arc: panel1=setup middle=conflict last=resolution. Return valid JSON only."
    )


def _build_user(prompt: str, style: str, tone: str, num_panels: int) -> str:
    p = prompt[:MAX_PROMPT_CHARS]
    return f"Topic:{p}. Style:{style}. Tone:{tone}. Make {num_panels} panels. JSON array only."


def _clean_json(raw: str) -> str:
    raw = re.sub(r"```(?:json)?", "", raw).strip()
    s, e = raw.find("["), raw.rfind("]")
    if s == -1 or e == -1:
        raise ValueError("No JSON array found")
    raw = raw[s:e+1]
    raw = raw.replace("\u2018","'").replace("\u2019","'")
    raw = raw.replace("\u201c",'"').replace("\u201d",'"')
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", raw)
    raw = re.sub(r'"[^"\\]*(?:\\.[^"\\]*)*"',
                 lambda m: m.group(0).replace("\n"," ").replace("\r"," "),
                 raw, flags=re.DOTALL)
    return raw


def _fallback_parse(raw: str, num_panels: int) -> list:
    panels  = []
    objects = re.findall(r'\{[^{}]+\}', raw, re.DOTALL)
    for i, obj in enumerate(objects[:num_panels]):
        def _g(f):
            m = re.search(rf'"{f}"\s*:\s*"([^"]+)"', obj)
            return m.group(1) if m else ""
        panels.append({
            "panel":              i+1,
            "title":              _g("title") or f"Panel {i+1}",
            "story":              _g("story") or "The story continues.",
            "image_search_query": _g("image_search_query") or "dramatic cinematic scene",
            "dialogue":           _g("dialogue"),
            "caption":            _g("caption"),
            "panel_type":         _g("panel_type") or "wide",
            "mood":               _g("mood") or "epic",
            "sound_effect":       _g("sound_effect") or "",
        })
    return panels


def _call_groq_http(api_key, model, messages, max_tokens, temperature):
    resp = _requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages,
              "max_tokens": max_tokens, "temperature": temperature},
        timeout=90,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def _call_groq_sdk(api_key, model, messages, max_tokens, temperature):
    from groq import Groq
    r = Groq(api_key=api_key).chat.completions.create(
        model=model, messages=messages,
        max_tokens=max_tokens, temperature=temperature,
    )
    return r.choices[0].message.content.strip()


def _call_groq(api_key, model, messages, max_tokens, temperature):
    try:
        return _call_groq_sdk(api_key, model, messages, max_tokens, temperature)
    except Exception as e:
        if "proxies" in str(e) or "unexpected keyword" in str(e):
            return _call_groq_http(api_key, model, messages, max_tokens, temperature)
        raise


def generate_story(
    prompt:     str,
    num_panels: int = 4,
    style:      str = "epic",
    tone:       str = "formal",
) -> list:
    api_key = current_app.config["GROQ_API_KEY"]

    # ── IMPORTANT: Use llama-3.1-8b-instant for 6M TPM instead of 12K ──────
    # Change GROQ_MODEL in config.py to "llama-3.1-8b-instant"
    model = current_app.config.get("GROQ_MODEL", "llama-3.1-8b-instant")

    # Hard caps to prevent token blowout
    num_panels = max(2, min(MAX_PANELS, num_panels))
    prompt     = prompt[:MAX_PROMPT_CHARS].strip()

    # Response budget: ~140 tokens per panel + 150 overhead
    max_tokens = min(140 * num_panels + 150, 1500)

    system_prompt = _build_system(style, tone, num_panels)
    user_msg      = _build_user(prompt, style, tone, num_panels)

    est = (len(system_prompt + user_msg) // 4) + max_tokens
    current_app.logger.info(
        "[Groq] model=%s panels=%s est_tokens≈%s", model, num_panels, est
    )

    raw = _call_groq(
        api_key, model,
        [{"role": "system", "content": system_prompt},
         {"role": "user",   "content": user_msg}],
        max_tokens,
        temperature=0.75,
    )

    try:
        panels = json.loads(_clean_json(raw))
    except Exception:
        panels = _fallback_parse(raw, num_panels)

    if not panels:
        raise ValueError("LLM returned no panels — check API key and prompt")

    # Keyword seed from prompt (for enriching short image queries)
    stop = {'a','an','the','and','or','but','in','on','at','to','for',
            'of','with','by','from','is','was','are','were','be','been',
            'have','has','had','will','would','could','should','that',
            'this','it','its','as','if','so','than','then','into','about'}
    seed = " ".join([
        w.strip('.,!?;:()[]"\'').lower()
        for w in prompt.split()
        if len(w) > 3 and w.lower() not in stop
    ][:3])

    result = []
    for i, p in enumerate(panels[:num_panels]):
        q     = str(p.get("image_search_query", "")).strip()
        words = q.split()
        if len(words) < 4 and seed:
            q = f"{seed} {q}".strip()
        # Deduplicate, cap at 8 words
        seen, deduped = set(), []
        for w in q.split()[:10]:
            if w.lower() not in seen:
                seen.add(w.lower())
                deduped.append(w)
        final_q = " ".join(deduped[:8]) or prompt[:60]

        result.append({
            "panel":              i+1,
            "title":              str(p.get("title",        f"Panel {i+1}")).replace('"',"'").strip(),
            "story":              str(p.get("story",        "The story unfolds.")).replace('"',"'").strip(),
            "image_search_query": final_q,
            "dialogue":           str(p.get("dialogue",    "")).replace('"',"'").strip(),
            "caption":            str(p.get("caption",     "")).replace('"',"'").strip(),
            "panel_type":         str(p.get("panel_type",  "wide")).strip(),
            "mood":               str(p.get("mood",        "epic")).strip(),
            "sound_effect":       str(p.get("sound_effect","")).strip().upper(),
            "style":              style,
        })
    return result
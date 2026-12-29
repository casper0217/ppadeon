"""Optional manual review. No automatic network calls."""
import os, io, base64, json, urllib.request
from PIL import Image, ImageOps

QUESTIONS = {
    "hanger": "Is any part of a hanger or clamp visible?",
    "background": "Is studio equipment or a room visible outside the garment?",
    "stretch": "Is there a rectangular streak of stretched pixels near the waistband or neckline?"
}

def prepare(path):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGBA")
        im.thumbnail((1400,1400))
        rgb = Image.new("RGB", im.size, "white")
        rgb.paste(im, mask=im.getchannel("A"))
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=90)
    return dict(model="gemini-decision-2",
                input=[dict(type="image", data=base64.b64encode(buf.getvalue()).decode(), mime_type="image/jpeg")],
                questions={k:dict(type="noul", instructions=v) for k,v in QUESTIONS.items()})

def review(path, *, approved=False, transport=None):
    if not approved:
        raise PermissionError("외부 전송 미승인")
    payload = prepare(path)
    if transport:
        result = transport(payload)
    else:
        req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/decisions",
            json.dumps(payload).encode(), {"Content-Type":"application/json","x-goog-api-key":os.environ["GEMINI_API_KEY"]})
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.load(response)
    scores = {k:float(result["answers"][k]["noul"]) for k in QUESTIONS}
    if not all(0 <= v <= 1 for v in scores.values()):
        raise ValueError("invalid probability")
    return scores, result.get("usage", {})

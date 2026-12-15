"""Find the @typesafeai logo in Zach's puzzle with Jev.

  pip install opencv-python-headless numpy
  export TYPESAFE_API_KEY=...        # from https://console.typesafe.ai/
  python find_logo.py HZicDELakAAsa1W.jpg --mark found.png

Local template matching against TypeSafe's own icon proposes a few candidate
glyphs; Jev then makes the final call by comparing each candidate crop with the
reference logo (a visual Choice question). Coordinates are pixels from the top left.
"""
import argparse, base64, json, os, sys, urllib.error, urllib.request
import cv2, numpy as np

ICON_URL = "https://framerusercontent.com/images/kcuF2BEp5XaVfkmFB634IPRKQH0.png"  # typesafe.ai apple-touch icon
API = "https://api.typesafe.ai/v1/systemone"


def reference_mask(path=None):
    if path:
        img = cv2.imread(str(path))
    else:
        with urllib.request.urlopen(ICON_URL, timeout=30) as r:
            img = cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
    _, m = cv2.threshold(img[:, :, 2], 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)  # dark glyph on pink
    x, y, w, h = cv2.boundingRect(m)
    return m[y:y + h, x:x + w]


def candidates(board, ref, k=5):
    red = board[:, :, 2]
    found = []
    for h in range(20, 44):  # logo is ~30px tall in the 1671x941 puzzle
        w = max(2, round(h * ref.shape[1] / ref.shape[0]))
        s = cv2.matchTemplate(red, cv2.resize(ref, (w, h), interpolation=cv2.INTER_AREA), cv2.TM_CCOEFF_NORMED)
        for _ in range(3):
            _, score, _, (x, y) = cv2.minMaxLoc(s)
            found.append((score, x, y, w, h))
            s[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1
    picked = []
    for c in sorted(found, reverse=True):
        if any(abs(c[1] - p[1]) < 15 and abs(c[2] - p[2]) < 15 for p in picked):
            continue
        picked.append(c)
        if len(picked) == k:
            break
    return picked


def tile(mask):
    """Fit a glyph mask into a 280x280 black tile, upscaled, as a base64 PNG asset."""
    scale = 224 / max(mask.shape)
    g = cv2.resize(mask, (max(1, round(mask.shape[1] * scale)), max(1, round(mask.shape[0] * scale))))
    t = np.zeros((280, 280), np.uint8)
    y, x = (280 - g.shape[0]) // 2, (280 - g.shape[1]) // 2
    t[y:y + g.shape[0], x:x + g.shape[1]] = g
    return {"type": "image", "format": "png", "data_base64": base64.b64encode(cv2.imencode(".png", t)[1]).decode()}


def ask_jev(key, ref, board, opts):
    assets = {"img-ref": tile(ref)}
    criteria = {}
    for name, (_, x, y, w, h) in opts.items():
        assets["img-" + name] = tile(board[y:y + h, x:x + w, 2])
        criteria[name] = "img-" + name
    body = {
        "model": "jev-1.14.0",
        "state": {"reference_logo": "img-ref"},
        "assets": assets,
        "questions": {"match": {
            "type": "choice",
            "instructions": "Which option shows the same symbol as `reference_logo`? Compare the outline, "
                            "the junctions and the inner holes. Ignore blur and size.",
            "criteria": criteria}},
    }
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json",
        "TypeSafe-Danger-Zone-Images": "true"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["answers"]["match"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzle")
    ap.add_argument("--reference", help="local copy of the TypeSafe icon")
    ap.add_argument("--mark", help="save the puzzle with the logo circled")
    a = ap.parse_args()
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        sys.exit("Set TYPESAFE_API_KEY (create one at https://console.typesafe.ai/).")
    board = cv2.imread(a.puzzle)
    ref = reference_mask(a.reference)
    # reading order, so Jev can't infer anything from the candidate ranking
    opts = dict(zip("ABCDE", sorted(candidates(board, ref), key=lambda c: (c[2], c[1]))))
    ans = ask_jev(key, ref, board, opts)
    score, x, y, w, h = opts[ans["choice"]]
    print(json.dumps({"center_px": [x + w // 2, y + h // 2], "box_xywh": [x, y, w, h],
                      "template_score": round(score, 4), "jev": ans,
                      "candidates": {n: [c[1] + c[3] // 2, c[2] + c[4] // 2] for n, c in opts.items()}}, indent=2))
    if a.mark:
        cv2.circle(board, (x + w // 2, y + h // 2), max(w, h) // 2 + 8, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.imwrite(a.mark, board)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read(400).decode(errors='replace')}")

"""Let Jev search Zach's puzzle for the @typesafeai logo (no local template matching).

  export TYPESAFE_API_KEY=...
  python jev_search.py HZicDELakAAsa1W.jpg --mark found_jev_search.png --log jev_search_log.json

Follows the pattern in https://docs.typesafe.ai/images (Patterns: "Search a large image"):
cut the image into tiles, ask a Choice whose options are the tiles, and repeat on the
chosen tile. Then a Box question locates the logo, and two confirmation questions check it.
Every request sends the TypeSafe-Danger-Zone-Images: true header (docs: Turning on images).
"""
import argparse, base64, json, os, sys, time, urllib.error, urllib.request
import cv2, numpy as np

ICON_URL = "https://framerusercontent.com/images/kcuF2BEp5XaVfkmFB634IPRKQH0.png"
API = "https://api.typesafe.ai/v1/systemone"
LOG = []


def call(state, assets, questions):
    body = {"model": "jev-1.14.0", "state": state, "assets": assets, "questions": questions}
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"],
        "Content-Type": "application/json", "TypeSafe-Danger-Zone-Images": "true"})
    with urllib.request.urlopen(req, timeout=90) as r:
        resp = json.load(r)
    LOG.append({"questions": questions, "response": resp})
    return resp["answers"]


def asset(img, min_side=280):
    h, w = img.shape[:2]
    s = max(1.0, min_side / min(h, w), (78400 / (h * w)) ** 0.5)
    if s > 1:
        img = cv2.resize(img, (int(np.ceil(w * s)), int(np.ceil(h * s))), interpolation=cv2.INTER_CUBIC)
    return {"type": "image", "format": "png", "data_base64": base64.b64encode(cv2.imencode(".png", img)[1]).decode()}


def reference():
    with urllib.request.urlopen(ICON_URL, timeout=30) as r:
        icon = cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
    return asset(icon)


def tiles(rect, cols, rows, overlap=0.12):
    x0, y0, x1, y1 = rect
    tw, th = (x1 - x0) / cols, (y1 - y0) / rows
    ox, oy = tw * overlap, th * overlap
    out = []
    for r in range(rows):
        for c in range(cols):
            out.append((max(x0, int(x0 + c * tw - ox)), max(y0, int(y0 + r * th - oy)),
                        min(x1, int(np.ceil(x0 + (c + 1) * tw + ox))), min(y1, int(np.ceil(y0 + (r + 1) * th + oy)))))
    return out


def choose_tile(board, ref, rect, cols, rows, label):
    ts = tiles(rect, cols, rows)
    assets = {"img-ref": ref}
    criteria = {}
    for i, (a, b, c, d) in enumerate(ts):
        assets[f"img-{label}{i}"] = asset(board[b:d, a:c])
        criteria[f"T{i}"] = f"img-{label}{i}"
    ans = call({"reference_logo": "img-ref"}, assets, {"tile": {
        "type": "choice",
        "instructions": "Each option is a crop of a puzzle full of small pink glyphs. Which crop contains "
                        "the symbol shown in `reference_logo` (a tall wireframe S of linked blocks)? "
                        "Match the outline, junctions and inner shapes, ignoring color and size.",
        "criteria": criteria}})["tile"]
    return ts[int(ans["choice"][1:])], ans, ts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzle")
    ap.add_argument("--mark")
    ap.add_argument("--log")
    a = ap.parse_args()
    if not os.environ.get("TYPESAFE_API_KEY"):
        sys.exit("Set TYPESAFE_API_KEY (create one at https://console.typesafe.ai/).")
    t0 = time.time()
    board = cv2.imread(a.puzzle)
    H, W = board.shape[:2]
    ref = reference()

    # 1-2. Jev narrows the search: whole board -> one of 12 tiles -> one of 4 sub-tiles.
    rect1, c1, ts1 = choose_tile(board, ref, (0, 0, W, H), 4, 3, "a")
    rect2, c2, ts2 = choose_tile(board, ref, rect1, 2, 2, "b")

    # 3. Box question on the chosen sub-tile, with the reference logo in the instructions.
    x0, y0, x1, y1 = rect2
    ans = call({"crop": "img-crop"}, {"img-crop": asset(board[y0:y1, x0:x1]), "img-ref": ref}, {
        "present": {"type": "noul", "instructions": "Does `crop` contain the symbol shown in this picture: img-ref?"},
        "logo": {"type": "box", "instructions": "the symbol in `crop` that matches this picture: img-ref"}})
    b = ans["logo"]["box"]
    L, T = x0 + b["left"] * (x1 - x0), y0 + b["top"] * (y1 - y0)
    R, B = x0 + b["right"] * (x1 - x0), y0 + b["bottom"] * (y1 - y0)
    cx, cy = (L + R) / 2, (T + B) / 2

    # 4. Confirm: compare a close-up of the pick with the reference, then hide the pick and ask again.
    m = 45
    vx0, vy0 = max(0, int(cx - m)), max(0, int(cy - m))
    vx1, vy1 = min(W, int(cx + m)), min(H, int(cy + m))
    view = board[vy0:vy1, vx0:vx1].copy()
    hidden = view.copy()
    cv2.rectangle(hidden, (int(L - vx0) - 3, int(T - vy0) - 3), (int(R - vx0) + 3, int(B - vy0) + 3), (0, 0, 0), -1)
    conf = call({"closeup": "img-view", "closeup_with_pick_hidden": "img-hidden"},
                {"img-view": asset(view), "img-hidden": asset(hidden), "img-ref": ref}, {
        "pick_is_logo": {"type": "noul", "instructions": "Is there a symbol in `closeup` that matches this picture: img-ref?"},
        "logo_still_visible": {"type": "noul", "instructions": "Is there a symbol in `closeup_with_pick_hidden` that matches this picture: img-ref?"}})

    tokens = sum(e["response"].get("usage", {}).get("input_tokens", 0) for e in LOG)
    result = {
        "center_px": [round(cx), round(cy)],
        "box_xyxy": [round(L), round(T), round(R), round(B)],
        "round1_tile": {"rect": rect1, "choice": c1["choice"], "confidence": c1["confidence"]},
        "round2_tile": {"rect": rect2, "choice": c2["choice"], "confidence": c2["confidence"]},
        "box_answer": ans,
        "confirm": conf,
        "jev_calls": len(LOG), "input_tokens": tokens,
        "cost_usd": round(tokens * 0.042 / 1e6, 6), "seconds": round(time.time() - t0, 1),
    }
    print(json.dumps(result, indent=2))
    if a.log:
        json.dump({"result": result, "calls": LOG}, open(a.log, "w"), indent=2)
    if a.mark:
        cv2.rectangle(board, (round(L), round(T)), (round(R), round(B)), (0, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(board, (round(cx), round(cy)), 26, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.imwrite(a.mark, board)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read(600).decode(errors='replace')}")

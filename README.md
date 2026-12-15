# Finding the @typesafeai logo with Jev

Entry for Zach's contest: ["Use Jev to find the @typesafeai logo"](https://x.com/prodnotgod/status/2132626327610278035).
The puzzle is the image attached to that post (`HZicDELakAAsa1W.jpg`, 1671×941): hundreds of small pink glyphs on black, with the TypeSafe logo hidden among them.

[Jev](https://typesafe.ai/) is TypeSafe AI's model for typed decisions with calibrated confidence. It accepts images and bounding-box questions when a request sends the `TypeSafe-Danger-Zone-Images: true` header ([docs](https://docs.typesafe.ai/images#turning-on-images)). Both scripts send that header and use `jev-1.14.0`.

![Puzzle with the logo Jev found circled](found_jev_search.svg)

## Approach: `jev_search.py` (Jev does the search)

This follows the "Search a large image" pattern in the [Jev image docs](https://docs.typesafe.ai/images): cut the image into tiles, ask a Choice with the tiles as options, and repeat on the chosen tile. There is no local template matching.

1. **Tiles.** Cut the board into 12 overlapping tiles. A Jev **Choice**, with TypeSafe's site icon as the reference logo in the state, picks the tile that contains the logo.
2. **Zoom.** Split that tile into 4 overlapping sub-tiles and let a Jev Choice pick again.
3. **Locate.** On the chosen sub-tile, a **Noul** (yes/no probability) asks whether the logo is present, and a **Box** question returns a tight box around it.
4. **Confirm.** Score a close-up of the pick against the reference logo, then black out the pick and score again. If the pick really is the logo, the score should drop.

### Result (Dec 14, 2026)

| | |
| --- | --- |
| Center | **(1189, 612)** px from the top left |
| Box | [1179, 597, 1199, 627] |
| Round 1 tile choice | T10, confidence 0.32 (top two tiles were close: 0.38 vs 0.36) |
| Round 2 tile choice | T1, confidence 0.79 |
| Logo present in sub-tile | 0.82 |
| Box confidence | 0.71 |
| Confirmation, pick visible | 0.77 |
| Confirmation, pick hidden | 0.29 |
| Cost | 4 Jev calls, 11,972 input tokens, about $0.0005, 0.7 s |

Full output: [`jev_search_output.json`](jev_search_output.json).

The marked image is [`found_jev_search.svg`](found_jev_search.svg), an SVG that wraps the marked PNG.

## Simple version: `find_logo.py`

Local template matching against TypeSafe's icon shortlists 5 candidate glyphs. One Jev visual **Choice** then compares the 5 crops (shown in reading order) with the reference logo and picks the match.

Result: Jev chose D with confidence 1.0, center **(1186, 614)**, box [1176, 599, 21×30]. 1 Jev call, 1,592 input tokens.

## Run

```sh
pip install -r requirements.txt
export TYPESAFE_API_KEY=...   # from https://console.typesafe.ai/
curl -sSLO https://pbs.twimg.com/media/HZicDELakAAsa1W.jpg   # the puzzle

python jev_search.py HZicDELakAAsa1W.jpg --mark found_jev_search.png --log jev_search_log.json
python find_logo.py  HZicDELakAAsa1W.jpg --mark found_simple.png
```

Coordinates are pixels from the top-left corner of the puzzle.

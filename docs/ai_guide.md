# RadarLink AI guide (format `radarlink-ai/1`)

RadarLink by LCDR (L) WKMND Bandara
© 2026 LCDR (L) WKMND Bandara. All rights reserved.

This guide is for the person who makes an AI for RadarLink. The AI looks at the radar picture and **suggests**
targets. An operator accepts or rejects each one. Tracking never depends on the AI.

## 1. Where it goes
Put everything in the folder `ai` beside RadarLink (`RadarLink.exe` or `radarlink_gui.py`). The admin opens the
**AI** tab, presses **Approve…** and switches on **Show AI suggestions**. Replacing the AI needs no RadarLink update:
change the folder, then approve it again.

- RadarLink keeps a fingerprint of every file in the folder. When any file changes, the AI stops until it is
  approved again. Only the subfolder `work` may change (for logs or temporary files).
- **Put example** in the AI tab writes a small example (not a trained AI) to show the format.

## 2. The settings file `ai.json`
```json
{"format": "radarlink-ai/1", "name": "Harbour detector", "version": "0.3", "kind": "onnx",
 "every_s": 2, "timeout_s": 10, "note": "Trained on 400 pictures from Site A",
 "model": "detector.onnx",
 "input":  {"width": 640, "height": 640, "colour": "rgb", "scale": 0.003921569, "mean": [0, 0, 0], "letterbox": true},
 "output": {"box": "cxcywh", "classes": ["ship", "clutter", "land"], "class_start": 4, "score_index": null,
            "transpose": false, "normalized": false, "threshold": 0.3, "nms": 0.45}}
```
| Field | Meaning |
|---|---|
| `format` | Always `radarlink-ai/1` |
| `name`, `version` | Shown to the operators and saved with every track the AI suggested |
| `kind` | `onnx` (model file) or `program` (own program) |
| `every_s` | Seconds between runs (0.2 to 600). RadarLink waits longer if the AI is slow |
| `timeout_s` | The longest one run may take (0.5 to 120). Longer counts as a fault |
| `note` | Shown to the admin when approving |

## 3. Kind `onnx`: a model file
RadarLink runs the model with the OpenCV library inside it (no extra software needed). Not every model will work:
**Approve…** loads it first and says if it cannot. Export it with a fixed input size; a detection model in the
common YOLO layout (v5 or v8) can then be described with the fields below. Try it with **Test AI on them** first.

`input`: the picture is resized to `width` x `height` (with black bars if `letterbox` is true, keeping its shape),
turned to `rgb`, `bgr` or `gray`, then `(value - mean) * scale` is fed in as `[1, channels, height, width]`.

`output`: one row per box. `box` says how the first four numbers are given (`cxcywh` = centre and size, `xyxy` =
corners), in input pixels, or as parts of the input size if `normalized` is true. Then come the class scores from
`class_start`. `score_index` is the column of a separate object score (YOLOv5 style), or `null` (YOLOv8 style).
If the model gives `[1, numbers, rows]` instead of `[1, rows, numbers]`, set `transpose` to true. `threshold` and
`nms` drop weak and overlapping boxes. Class names `ship`, `clutter` and `land` are understood; only `ship` is shown.

## 4. Kind `program`: your own program
Any language. It must include all it needs to run on an offline PC.
```json
{"format": "radarlink-ai/1", "name": "My AI", "version": "1.0", "kind": "program",
 "command": ["detect.exe", "--fast"], "every_s": 3, "timeout_s": 10}
```
The program is started in the AI folder and kept running. Communication is only through its standard input and
output on the same PC; nothing goes over the network. For every picture:

1. RadarLink writes **one line** of JSON, then the picture: `bytes` bytes, 8-bit BGR, row after row.
```json
{"format": "radarlink-ai/1", "t": 1797068659.8, "width": 1280, "height": 1024, "encoding": "bgr8", "bytes": 3932160,
 "geometry": {"cx": 640, "cy": 512, "r": 480, "range_nm": 6, "orientation": "N", "north_corr": 0},
 "own": {"hdg": 45.0},
 "tracks": [{"id": "T3", "x": 812.5, "y": 300.1, "state": "tracking"}]}
```
2. The program answers with **one line** of JSON:
```json
{"format": "radarlink-ai/1", "targets": [
  {"x": 700.5, "y": 410.0, "w": 14, "h": 12, "sure": 82, "kind": "ship"},
  {"x": 812.0, "y": 301.0, "w": 10, "h": 10, "sure": 90, "kind": "ship", "track": "T3"}]}
```
| Field | Meaning |
|---|---|
| `x`, `y` | Centre of the target on the picture, in pixels |
| `w`, `h` | Its size in pixels |
| `sure` | How sure the AI is, 0 to 100 |
| `kind` | `ship`, `clutter` or `land`. Only `ship` is shown |
| `track` | Optional: the track this echo belongs to. Not shown as a new suggestion |

- Lines that do not start with `{` are ignored, so the program may print other text.
- To report a problem: `{"format": "radarlink-ai/1", "error": "no camera model"}`. It is shown in the AI tab.
- What the program writes to its error output goes to `work/ai_log.txt`.
- If it stops or gives no answer within `timeout_s`, RadarLink restarts it and says so. When the input ends, the
  program should end.

**Approve only a program you trust.** It can do anything the Windows user can.

## 5. What the operators see
- A suggestion is a dashed cyan square with "AI 82%". Suggestions below the admin's limit (default 50 %) are not shown.
- None is shown on a ship that already has a track, or where one was rejected in the last 5 minutes.
- Right-click in the window (or tap on the web page): **Accept** starts a normal track and opens its label;
  **Reject** removes it. Both are written to `track_history.csv`, a useful list for training.
- The AI's name, version and how sure it was are kept with the track (`ai` in the OceanEye data).
- The AI never sets the identity (friendly, hostile...), and nothing is accepted automatically.

## 6. Testing and training data (AI tab)
- **Test AI on them**: runs the approved AI on recorded pictures between two times. Live tracks are not touched.
  It reports how many tracked ships the AI found, how many other suggestions it made (some may be real ships
  nobody tracked) and its time per picture, with a CSV for Excel.
- **Export training data**: the recorded pictures with the operators' tracks, in the common YOLO layout:
  `images/*.png`, `labels/*.txt` (`0 cx cy w h`, as parts of the picture size) and `tracks.csv`.
  **Ships nobody tracked are missing from it.** Check every picture and add them before training.
  Recorded pictures may be few-colour PNG or JPEG, like the pictures that are sent; train with the same settings.

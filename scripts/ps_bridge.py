#!/usr/bin/env python3
import argparse
import json
import subprocess
import tempfile
from pathlib import Path


def js_string(value):
    return json.dumps(str(value), ensure_ascii=False)


def js_color(hex_value):
    value = str(hex_value).lstrip("#")
    return (
        "var c = new SolidColor();\n"
        f"c.rgb.hexValue = {js_string(value)};\n"
        "c"
    )


def normalize_path_points(points):
    normalized = []
    for point in points:
        if isinstance(point, dict):
            anchor = point.get("anchor")
            if not anchor:
                raise ValueError("Path point objects require an anchor")
            normalized.append(
                {
                    "anchor": [float(anchor[0]), float(anchor[1])],
                    "left": [float(v) for v in point.get("left", anchor)],
                    "right": [float(v) for v in point.get("right", anchor)],
                    "smooth": bool(point.get("smooth", False)),
                }
            )
        else:
            normalized.append(
                {
                    "anchor": [float(point[0]), float(point[1])],
                    "left": [float(point[0]), float(point[1])],
                    "right": [float(point[0]), float(point[1])],
                    "smooth": False,
                }
            )
    return normalized


def js_points(points):
    return json.dumps(normalize_path_points(points))


def layer_js(layer, indent=""):
    layer_type = layer.get("type", "rect")
    name = layer.get("name", "Layer")
    opacity = float(layer.get("opacity", 100))

    if layer_type == "group":
        lines = [
            f"{indent}var group = doc.layerSets.add();",
            f"{indent}group.name = {js_string(name)};",
        ]
        for child in layer.get("children", []):
            lines.append(layer_js(child, indent))
            lines.append(f"{indent}doc.activeLayer.move(group, ElementPlacement.INSIDE);")
        return "\n".join(lines)

    if layer_type == "text":
        color_expr = js_color(layer.get("color", "#000000"))
        font = layer.get("font")
        justification = str(layer.get("justification", "left")).lower()
        just_map = {
            "left": "Justification.LEFT",
            "center": "Justification.CENTER",
            "right": "Justification.RIGHT",
        }
        lines = [
            f"{indent}var textLayer = doc.artLayers.add();",
            f"{indent}textLayer.name = {js_string(name)};",
            f"{indent}textLayer.kind = LayerKind.TEXT;",
            f"{indent}textLayer.opacity = {opacity};",
            f"{indent}textLayer.textItem.contents = {js_string(layer.get('text', ''))};",
            f"{indent}textLayer.textItem.position = [{float(layer.get('x', 0))}, {float(layer.get('y', 0))}];",
            f"{indent}textLayer.textItem.size = {float(layer.get('size', 48))};",
            f"{indent}textLayer.textItem.color = (function(){{ {color_expr}; return c; }})();",
            f"{indent}textLayer.textItem.justification = {just_map.get(justification, 'Justification.LEFT')};",
        ]
        if font:
            lines.append(f"{indent}try {{ textLayer.textItem.font = {js_string(font)}; }} catch(e) {{}}")
        return "\n".join(lines)

    if layer_type == "image":
        path = Path(layer["path"]).expanduser().resolve()
        x = float(layer.get("x", 0))
        y = float(layer.get("y", 0))
        w = layer.get("w")
        h = layer.get("h")
        resize = ""
        if w or h:
            resize = (
                f"{indent}fitLayerToSize(placed, "
                f"{'null' if w is None else float(w)}, "
                f"{'null' if h is None else float(h)});\n"
            )
        lines = [
                f"{indent}var srcFile = new File({js_string(path)});",
                f"{indent}var srcDoc = app.open(srcFile);",
                f"{indent}srcDoc.activeLayer.name = {js_string(name)};",
                f"{indent}var placed = srcDoc.activeLayer.duplicate(doc, ElementPlacement.PLACEATBEGINNING);",
                f"{indent}srcDoc.close(SaveOptions.DONOTSAVECHANGES);",
                f"{indent}doc.activeLayer = placed;",
                f"{indent}placed.name = {js_string(name)};",
                f"{indent}placed.opacity = {opacity};",
                resize.rstrip(),
                f"{indent}moveLayerTo(placed, {x}, {y});",
        ]
        if "visible" in layer:
            visible = "true" if layer.get("visible") else "false"
            lines.append(f"{indent}placed.visible = {visible};")
        return "\n".join(lines)

    if layer_type == "set-layer":
        target = layer.get("target")
        if not target:
            raise ValueError(f"{name}: set-layer requires target")
        lines = [
            f"{indent}var targetLayer = findLayerByName(doc, {js_string(target)});",
            f"{indent}if (!targetLayer) throw new Error('Missing target layer: ' + {js_string(target)});",
        ]
        if "opacity" in layer:
            lines.append(f"{indent}targetLayer.opacity = {float(layer.get('opacity'))};")
        if "visible" in layer:
            visible = "true" if layer.get("visible") else "false"
            lines.append(f"{indent}targetLayer.visible = {visible};")
        return "\n".join(lines)

    if layer_type in ("path", "path-fill", "path-cutout"):
        points = layer.get("points", [])
        if len(points) < 3:
            raise ValueError(f"{name}: path layers need at least 3 points")
        path_name = layer.get("path_name", name + "-path")
        feather = float(layer.get("feather", 0))
        anti_alias = "true" if layer.get("anti_alias", True) else "false"
        closed = "true" if layer.get("closed", True) else "false"
        lines = [
            f"{indent}var pathItem = createBezierPath({js_string(path_name)}, {js_points(points)}, {closed});",
        ]
        if layer_type == "path":
            return "\n".join(lines)

        if layer_type == "path-fill":
            color_expr = js_color(layer.get("color", "#000000"))
            lines.extend(
                [
                    f"{indent}var fillLayer = doc.artLayers.add();",
                    f"{indent}fillLayer.name = {js_string(name)};",
                    f"{indent}fillLayer.opacity = {opacity};",
                    f"{indent}pathItem.makeSelection({feather}, {anti_alias}, SelectionType.REPLACE);",
                    f"{indent}doc.selection.fill((function(){{ {color_expr}; return c; }})(), ColorBlendMode.NORMAL, 100, false);",
                    f"{indent}doc.selection.deselect();",
                ]
            )
            return "\n".join(lines)

        source_layer = layer.get("source_layer")
        if not source_layer:
            raise ValueError(f"{name}: path-cutout requires source_layer")
        lines.extend(
            [
                f"{indent}var sourceLayer = findLayerByName(doc, {js_string(source_layer)});",
                f"{indent}if (!sourceLayer) throw new Error('Missing source layer: ' + {js_string(source_layer)});",
                f"{indent}var cutLayer = sourceLayer.duplicate();",
                f"{indent}doc.activeLayer = cutLayer;",
                f"{indent}cutLayer.name = {js_string(name)};",
                f"{indent}cutLayer.visible = true;",
                f"{indent}pathItem.makeSelection({feather}, {anti_alias}, SelectionType.REPLACE);",
                f"{indent}doc.selection.invert();",
                f"{indent}doc.selection.clear();",
                f"{indent}cutLayer.opacity = {opacity};",
                f"{indent}doc.selection.deselect();",
            ]
        )
        return "\n".join(lines)

    x = float(layer.get("x", 0))
    y = float(layer.get("y", 0))
    w = float(layer.get("w", 100))
    h = float(layer.get("h", 100))
    color_expr = js_color(layer.get("color", "#000000"))
    return "\n".join(
        [
            f"{indent}var rectLayer = doc.artLayers.add();",
            f"{indent}rectLayer.name = {js_string(name)};",
            f"{indent}rectLayer.opacity = {opacity};",
            f"{indent}doc.selection.select([[{x}, {y}], [{x + w}, {y}], [{x + w}, {y + h}], [{x}, {y + h}]]);",
            f"{indent}doc.selection.fill((function(){{ {color_expr}; return c; }})(), ColorBlendMode.NORMAL, 100, false);",
            f"{indent}doc.selection.deselect();",
        ]
    )


def build_jsx(spec):
    doc = spec.get("document", {})
    width = float(doc.get("width", 1200))
    height = float(doc.get("height", 1600))
    resolution = float(doc.get("resolution", 150))
    name = doc.get("name", "Codex Photoshop Document")
    save_as = Path(spec.get("save_as", Path.cwd() / "codex-output.psd")).expanduser().resolve()

    lines = [
        "#target photoshop",
        "app.bringToFront();",
        "var oldUnits = app.preferences.rulerUnits;",
        "app.preferences.rulerUnits = Units.PIXELS;",
        "function boundsPx(layer) {",
        "  var b = layer.bounds;",
        "  return [b[0].value, b[1].value, b[2].value, b[3].value];",
        "}",
        "function moveLayerTo(layer, x, y) {",
        "  var b = boundsPx(layer);",
        "  layer.translate(x - b[0], y - b[1]);",
        "}",
        "function fitLayerToSize(layer, targetW, targetH) {",
        "  var b = boundsPx(layer);",
        "  var w = b[2] - b[0];",
        "  var h = b[3] - b[1];",
        "  if (w <= 0 || h <= 0) return;",
        "  var sx = targetW ? (targetW / w * 100) : null;",
        "  var sy = targetH ? (targetH / h * 100) : null;",
        "  if (sx && sy) layer.resize(sx, sy, AnchorPosition.TOPLEFT);",
        "  else if (sx) layer.resize(sx, sx, AnchorPosition.TOPLEFT);",
        "  else if (sy) layer.resize(sy, sy, AnchorPosition.TOPLEFT);",
        "}",
        "function findLayerByName(container, name) {",
        "  for (var i = 0; i < container.artLayers.length; i++) {",
        "    if (container.artLayers[i].name == name) return container.artLayers[i];",
        "  }",
        "  for (var j = 0; j < container.layerSets.length; j++) {",
        "    if (container.layerSets[j].name == name) return container.layerSets[j];",
        "    var found = findLayerByName(container.layerSets[j], name);",
        "    if (found) return found;",
        "  }",
        "  return null;",
        "}",
        "function createBezierPath(name, points, closed) {",
        "  var subPath = new SubPathInfo();",
        "  subPath.closed = closed;",
        "  subPath.operation = ShapeOperation.SHAPEADD;",
        "  var pathPoints = [];",
        "  for (var i = 0; i < points.length; i++) {",
        "    var src = points[i];",
        "    var p = new PathPointInfo();",
        "    p.kind = src.smooth ? PointKind.SMOOTHPOINT : PointKind.CORNERPOINT;",
        "    p.anchor = src.anchor;",
        "    p.leftDirection = src.left;",
        "    p.rightDirection = src.right;",
        "    pathPoints.push(p);",
        "  }",
        "  subPath.entireSubPath = pathPoints;",
        "  return doc.pathItems.add(name, [subPath]);",
        "}",
        f"var doc = app.documents.add({width}, {height}, {resolution}, {js_string(name)}, NewDocumentMode.RGB, DocumentFill.TRANSPARENT);",
    ]

    bg = doc.get("background")
    if bg:
        lines.append(
            layer_js(
                {
                    "type": "rect",
                    "name": "background",
                    "x": 0,
                    "y": 0,
                    "w": width,
                    "h": height,
                    "color": bg,
                }
            )
        )

    for layer in spec.get("layers", []):
        lines.append(layer_js(layer))

    lines.extend(
        [
            f"var outFile = new File({js_string(save_as)});",
            "var psdOptions = new PhotoshopSaveOptions();",
            "psdOptions.layers = true;",
            "doc.saveAs(outFile, psdOptions, true, Extension.LOWERCASE);",
            "app.preferences.rulerUnits = oldUnits;",
        ]
    )
    return "\n\n".join(line for line in lines if line is not None)


def run_jsx(app_name, jsx_path):
    script = f'''
tell application "{app_name}"
    activate
    do javascript file "{jsx_path}"
end tell
'''
    return subprocess.run(["osascript", "-e", script], text=True, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description="Send layered document specs to Adobe Photoshop.")
    parser.add_argument("spec", help="Path to a JSON layer spec.")
    parser.add_argument("--app", default=None, help='Photoshop app name, for example "Adobe Photoshop 2020".')
    parser.add_argument("--dry-run", action="store_true", help="Only write JSX and do not launch Photoshop.")
    parser.add_argument("--jsx-out", default=None, help="Optional path to write generated JSX.")
    args = parser.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    app_name = args.app or spec.get("photoshop_app", "Adobe Photoshop 2020")
    jsx = build_jsx(spec)

    if args.jsx_out:
        jsx_path = Path(args.jsx_out).expanduser().resolve()
        jsx_path.write_text(jsx, encoding="utf-8")
    else:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".jsx", delete=False, encoding="utf-8")
        tmp.write(jsx)
        tmp.close()
        jsx_path = Path(tmp.name)

    print(f"JSX: {jsx_path}")
    if args.dry_run:
        return

    result = run_jsx(app_name, jsx_path)
    if result.stdout:
        print(result.stdout)
    if result.returncode:
        if result.stderr:
            print(result.stderr)
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()

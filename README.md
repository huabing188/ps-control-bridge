# PS Control Bridge

PS Control Bridge is a small local automation tool that converts a JSON layer
specification into Adobe Photoshop ExtendScript (`.jsx`) and optionally sends it
to Photoshop through AppleScript.

It is designed for experiments where designers or developers want to create
editable PSD documents from structured data: poster layouts, product labels,
presentation mockups, or repeatable design production tasks.

## Features

- Create Photoshop PSD files from JSON.
- Generate editable text layers.
- Create raster rectangle layers.
- Place image layers from local files.
- Create layer groups.
- Create Bezier paths, filled path layers, and path cutouts.
- Export generated JSX without launching Photoshop.

## Requirements

- macOS
- Python 3.9+
- Adobe Photoshop with AppleScript support

The default Photoshop application name is `Adobe Photoshop 2020`. You can
override it with `--app`.

## Quick Start

Generate JSX without opening Photoshop:

```bash
python3 scripts/ps_bridge.py examples/simple-poster.json --dry-run --jsx-out /tmp/simple-poster.jsx
```

Run the spec in Photoshop:

```bash
python3 scripts/ps_bridge.py examples/simple-poster.json --app "Adobe Photoshop 2020"
```

## JSON Spec

A minimal document looks like this:

```json
{
  "document": {
    "name": "Simple Poster",
    "width": 1200,
    "height": 1600,
    "resolution": 150,
    "background": "#F4F1EA"
  },
  "save_as": "/tmp/simple-poster.psd",
  "layers": [
    {
      "type": "text",
      "name": "Title",
      "text": "Layered Poster",
      "x": 120,
      "y": 200,
      "size": 80,
      "color": "#1F2933"
    }
  ]
}
```

Supported layer types:

- `rect`
- `text`
- `image`
- `group`
- `path`
- `path-fill`
- `path-cutout`
- `set-layer`

See `examples/` for complete sample specs.

## Current Limitations

- Rectangle layers are raster layers, not Photoshop vector shape layers.
- Font matching depends on fonts installed on the local machine.
- Image layers require local file paths.
- Advanced Photoshop effects, masks, smart objects, and adjustment layers are
  not implemented yet.

## Why This Exists

Design automation often needs to keep final files editable for handoff. This
tool provides a compact bridge between code-generated layout data and Photoshop
PSD output, without requiring a full Photoshop plugin.

## License

MIT

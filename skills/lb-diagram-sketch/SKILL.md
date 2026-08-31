---
name: lb-diagram-sketch
description: >
  Produce a hand-drawn style sketch on the shared Excalidraw server on the LAN and return a
  URL that opens it ready to edit. Use for whiteboard-style pictures, rough concept sketches,
  workshop artefacts and anything a human is expected to rearrange by hand afterwards.
  Keywords: sketch, whiteboard, excalidraw, hand drawn, rough diagram, concept sketch,
  brainstorm diagram, workshop, wireframe sketch, editable diagram, drawing.
---

## Instructions

Build an Excalidraw scene as JSON and publish it with the `publish_excalidraw` MCP tool. The
tool returns a URL that opens the scene, editable, in the self-hosted Excalidraw.

### When to use

- A deliberately informal picture: a workshop output, a concept on a whiteboard.
- Something the user will drag around, annotate and reshape themselves.
- A rough layout where precision would be false confidence.

### When NOT to use

- A formal UML or architecture diagram → `lb-diagram-uml` or `lb-diagram-c4`. Those generate
  layout automatically; here you must position every box yourself.
- More than roughly 25 elements. Hand-positioning does not scale, and the result looks worse
  than a generated layout. Above that, generate it with PlantUML instead.

### Workflow

1. Sketch the layout on a grid first, in your head or in a comment: decide x/y for each box
   before writing JSON. Excalidraw does **no** automatic layout.
2. Build the element list.
3. Call `publish_excalidraw` with `elements` and a `name`.
4. Give the user the `open_url`, and say that the scene lives in their browser once opened -
   Excalidraw stores drawings in browser storage, so they should export anything they want
   to keep.

### Element format

Every element needs the full set of fields below. Excalidraw is strict; a missing field
makes the element vanish silently.

```json
{
  "id": "box1",
  "type": "rectangle",
  "x": 100, "y": 100, "width": 220, "height": 100,
  "angle": 0,
  "strokeColor": "#1e1e1e",
  "backgroundColor": "#a5d8ff",
  "fillStyle": "solid",
  "strokeWidth": 2,
  "strokeStyle": "solid",
  "roughness": 1,
  "opacity": 100,
  "groupIds": [],
  "frameId": null,
  "roundness": {"type": 3},
  "seed": 1,
  "version": 1,
  "versionNonce": 1,
  "isDeleted": false,
  "boundElements": [],
  "updated": 1,
  "link": null,
  "locked": false
}
```

Text elements need these extra fields:

```json
{
  "type": "text",
  "text": "Payments API",
  "originalText": "Payments API",
  "fontSize": 20,
  "fontFamily": 1,
  "textAlign": "left",
  "verticalAlign": "top",
  "containerId": null,
  "lineHeight": 1.25,
  "roundness": null
}
```

Arrows need `points`, a list of offsets from the arrow's own x/y:

```json
{
  "type": "arrow",
  "x": 330, "y": 150, "width": 120, "height": 0,
  "points": [[0, 0], [120, 0]],
  "roundness": {"type": 2},
  "startBinding": null,
  "endBinding": null,
  "startArrowhead": null,
  "endArrowhead": "arrow"
}
```

### Layout guidance

- Give each box **220 x 100** and leave **120 px** of gap. Anything tighter reads as clutter.
- Lay columns out on a 340 px pitch, rows on a 220 px pitch.
- Put text at `box.x + 25`, `box.y + (box.height / 2) - 12` to sit it roughly centred.
- `fontFamily: 1` is the hand-drawn font, `2` is normal, `3` is monospace. Use 1 - the whole
  point of this engine is that the result looks provisional.
- Useful fills: `#a5d8ff` blue, `#b2f2bb` green, `#ffec99` yellow, `#ffc9c9` red,
  `#d0bfff` purple, `transparent`.

Keep ids unique and human-readable (`api`, `db`, `arrow-api-db`); it makes the scene easy to
edit by hand afterwards.

See `references/excalidraw-scene-example.json` for a complete, working three-box scene.

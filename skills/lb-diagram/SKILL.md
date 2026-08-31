---
name: lb-diagram
description: >
  Entry point for producing any rendered diagram using the shared diagram server on the LAN
  (PlantUML, Structurizr and Excalidraw running on the shared server machine). Picks the right engine
  for the job, writes the diagram source, renders it to a real image file, and reports where
  it landed. Use whenever a diagram, chart or picture of a system is wanted as an actual file
  rather than as text. Keywords: diagram, draw, render, picture, visualise, visualize, chart,
  architecture diagram, sequence diagram, class diagram, flow diagram, c4, uml, sketch,
  whiteboard, plantuml, structurizr, excalidraw, export diagram, png, svg.
---

## Instructions

This skill turns a request for a picture into a rendered image file, using the diagram
server on the local network. Nothing is installed locally: the `lb-diagrams` MCP server
sends the source over the LAN and writes the result back to disk here.

### Step 1 - check the server is reachable

Call `diagram_server_health` once at the start of a diagram task. If it fails, stop and
report the exact message to the user - it names the likely cause (laptop asleep, API not
running, firewall). Do not fall back to ASCII art without saying so.

### Step 2 - pick the engine

| The user wants | Engine | Skill to follow |
|---|---|---|
| A UML diagram: sequence, class, component, state, activity, deployment | PlantUML | `lb-diagram-uml` |
| An entity-relationship model, mindmap, gantt or wireframe | PlantUML | `lb-diagram-uml` |
| One quick C4 picture, standalone | PlantUML with the C4 stdlib | `lb-diagram-uml` |
| A C4 architecture **model** that must yield several consistent views | Structurizr | `lb-diagram-c4` |
| Architecture-as-code kept in the repo and re-rendered as it changes | Structurizr | `lb-diagram-c4` |
| A rough sketch, a whiteboard picture, something a human will redraw | Excalidraw | `lb-diagram-sketch` |

Two rules settle most cases:

- **One picture, one shot → PlantUML.** It is the fastest path and needs no model.
- **One model, many views → Structurizr.** Choose it only when context, container and
  component views must stay consistent with each other. Otherwise it is overkill.

If the user names an engine, use that engine.

### Step 3 - render

Follow the engine's own skill for the syntax. Then call the matching tool:

| Goal | Tool |
|---|---|
| PlantUML source → image file | `render_plantuml` |
| Structurizr DSL → one image per view | `render_structurizr` |
| Structurizr DSL → interactive model in a browser | `publish_structurizr` |
| Excalidraw scene → editable URL | `publish_excalidraw` |

Save images next to the document that will use them. Pass `output_dir` explicitly when the
target is a `docs/` or `diagrams/` folder in the repo; otherwise the server's default
directory is used.

Prefer **SVG** for anything going into a document that may be zoomed or printed. Use **PNG**
for a quick look, for chat, or where the consumer cannot handle SVG.

### Step 4 - report back

Give the user:

1. The path of each file written.
2. A one-line description of what the diagram shows.
3. The source, in a fenced code block, so it can be edited and re-rendered.

Always keep the source. A diagram whose source was thrown away cannot be maintained - store
it in the repo alongside the image (`docs/diagrams/<name>.puml` or `.dsl`).

### When NOT to use this skill

- The user wants Mermaid for a README or a GitHub comment → write Mermaid directly, the
  platform renders it. This server is not needed.
- The user wants the diagram *source only*, no image → write the source and stop.
- Infrastructure diagrams generated from live cloud state → use the cloud provider's tooling.

### Failure handling

The tools return the server's own error text. Structurizr and PlantUML both report the line
that broke. Read it, fix the source, and retry - do not silently give up or substitute a
different engine without telling the user.

If the server is unreachable, say so plainly and offer the source as text. Do not pretend a
file was written.

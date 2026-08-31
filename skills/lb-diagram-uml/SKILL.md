---
name: lb-diagram-uml
description: >
  Produce UML and general-purpose diagrams as rendered PNG or SVG files by writing PlantUML
  source and sending it to the shared PlantUML server on the LAN. Covers sequence, class,
  component, state, activity, deployment, use-case, entity-relationship, mindmap, gantt,
  JSON and wireframe diagrams, plus standalone C4 diagrams via the bundled C4 standard
  library. Keywords: uml, plantuml, sequence diagram, class diagram, component diagram,
  state machine, activity diagram, deployment diagram, use case, ERD, entity relationship,
  mindmap, gantt, wireframe, salt, c4 diagram, render diagram, png, svg.
---

## Instructions

Write PlantUML source, then render it with the `render_plantuml` MCP tool. The tool posts
the source to the PlantUML server on the LAN and writes the resulting image to disk here.

### When to use

- Any classic UML diagram.
- A quick, standalone C4 diagram that does not need a reusable model.
- Entity-relationship models, mindmaps, gantt charts, wireframes.
- Re-rendering or editing an existing `.puml` file.

### When NOT to use

- A C4 model that must produce several consistent views → use `lb-diagram-c4`.
- A hand-drawn look, or something the user will redraw → use `lb-diagram-sketch`.
- Mermaid in a README → write Mermaid directly, no server needed.

### Workflow

1. **Understand the subject before drawing.** Ask what the diagram must let the reader
   decide. A diagram that shows everything shows nothing. If the answer is not obvious from
   the conversation, ask one clarifying question, not five.
2. **Pick the diagram type** from the table below.
3. **Write the source.** Always open with `@startuml` (or the type-specific tag) and close
   with the matching `@end...`. Give the diagram a `title`.
4. **Render** with `render_plantuml`, passing a descriptive `filename` and, when the target
   folder matters, an `output_dir`.
5. **Save the source** next to the image, as `<name>.puml`, so it can be maintained.
6. **Report** the file path, one line on what it shows, and the source in a code block.

### Choosing the diagram type

| Question the reader has | Diagram | Opening tag |
|---|---|---|
| In what order do these parties talk? | sequence | `@startuml` |
| What talks to what, and over which protocol? | component | `@startuml` |
| What are the data types and how do they relate? | class | `@startuml` |
| What states can this thing be in? | state | `@startuml` |
| What are the steps, branches and loops? | activity | `@startuml` |
| What runs where? | deployment | `@startuml` |
| What tables and keys exist? | entity-relationship | `@startuml` with `entity` |
| How do these ideas break down? | mindmap | `@startmindmap` |
| When does each piece of work happen? | gantt | `@startgantt` |
| What does the screen look like? | wireframe | `@startsalt` |

### Rendering rules

- **Format**: SVG for documents and anything that may be zoomed or printed; PNG for a quick
  look or for chat.
- **Long sources are fine.** The source travels in the request body, so there is no URL
  length limit.
- **Errors come back with a line number.** PlantUML returns an image containing the error
  text and the tool reports the failure. Read the message, fix the line, retry.

### C4 with PlantUML

The server carries the C4 standard library offline. Include it directly - do not use a
`https://` include, which would need internet access on the server:

```
@startuml
!include <C4/C4_Container>
title Payments - Container view

Person(customer, "Customer", "Pays for orders")
System_Boundary(payments, "Payments platform") {
  Container(api, "Payments API", "Go", "Takes payment requests")
  ContainerDb(ledger, "Ledger", "PostgreSQL", "Immutable record of movements")
}
System_Ext(psp, "Card processor", "Third-party PSP")

Rel(customer, api, "Pays with", "HTTPS")
Rel(api, ledger, "Records movements", "SQL")
Rel(api, psp, "Authorises cards", "HTTPS")
@enduml
```

Available includes: `<C4/C4_Context>`, `<C4/C4_Container>`, `<C4/C4_Component>`,
`<C4/C4_Deployment>`, `<C4/C4_Dynamic>`.

### Style conventions

Keep diagrams readable rather than complete:

- One diagram answers one question. Split rather than crowd.
- Name things as the business names them, not as the code does.
- Label every arrow with what actually crosses it, plus the protocol where it matters.
- Twenty boxes is the practical ceiling. Beyond that, raise the altitude and draw the
  detail in a second diagram.
- Do not apply a custom skin unless the user asks. The default is legible everywhere.

See `references/plantuml-cheatsheet.md` for worked examples of each diagram type.

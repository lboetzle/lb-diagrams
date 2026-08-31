---
name: lb-diagram-c4
description: >
  Build a C4 architecture model as code with the Structurizr DSL and render it on the shared
  diagram server on the LAN. One model produces several consistent views - system landscape,
  system context, container, component, dynamic and deployment - either as image files or as
  an interactive model a human can browse in a browser. Use for architecture-as-code that is
  kept in the repo and re-rendered as the system changes. Keywords: c4, c4 model, structurizr,
  dsl, architecture as code, system context, container diagram, component diagram, deployment
  diagram, architecture model, software architecture, hld, solution design, architecture views.
---

## Instructions

Write a Structurizr DSL workspace, then render or publish it with the `lb-diagrams` MCP tools.

### When to use

- The architecture must be described **once** and shown at several levels of zoom.
- The diagrams live in the repo and are re-rendered as the code changes.
- A high-level design document needs context + container + component views that agree with
  each other.

### When NOT to use

- A single standalone picture → `lb-diagram-uml` with the C4 stdlib is faster.
- The subject is not a software system (a process, a data model, a screen) → `lb-diagram-uml`.

### Two tools, two purposes

| Goal | Tool | Result |
|---|---|---|
| Image files for a document or the repo | `render_structurizr` | One PNG/SVG per declared view, written to disk here |
| A model a human explores in a browser | `publish_structurizr` | A URL; the reader pans, zooms and moves between views |

`publish_structurizr` replaces whatever model was loaded - the server holds **one at a
time**. Say so when handing over the URL. `render_structurizr` has no such limit; use it by
default and publish only when someone will actually browse.

### Workflow

1. **Establish the boundary first.** What is inside the system being described, what is a
   third party, who are the people? Get this wrong and every view is wrong.
2. **Write the model, then the views.** The `model` block declares reality once. The `views`
   block decides what gets shown.
3. **Render** with `render_structurizr`, passing a short `name` used in the file names.
4. **Save the DSL** in the repo (`docs/architecture/workspace.dsl`). The DSL is the source
   of truth; the images are output.
5. **Report** each file written, and what each view answers.

### Skeleton

```
workspace "Payments Platform" "How payments are taken and recorded" {

    model {
        customer = person "Customer" "Buys things"
        support  = person "Support agent" "Investigates failed payments"

        payments = softwareSystem "Payments Platform" "Takes and records payments" {
            web    = container "Web checkout" "React" "Collects card details"
            api    = container "Payments API" "Go" "Authorises and records payments"
            ledger = container "Ledger" "PostgreSQL" "Immutable record of movements"
        }

        psp = softwareSystem "Card processor" "Third-party PSP" {
            tags "External"
        }

        customer -> web "Pays through"
        web -> api "Submits payment to" "HTTPS/JSON"
        api -> ledger "Records movements in" "SQL"
        api -> psp "Authorises cards with" "HTTPS"
        support -> api "Queries payments through"
    }

    views {
        systemContext payments "Context" {
            include *
            autolayout lr
        }

        container payments "Containers" {
            include *
            autolayout lr
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "External" {
                background #999999
                color #ffffff
            }
        }
    }
}
```

### Hard rules learned the hard way

- **The DSL is whitespace-significant in practice.** Every block must open and close on its
  own line. A one-line `views { systemContext s { include * autolayout lr } }` is rejected
  with "Too many tokens".
- **Every view needs `include *`.** Without it the view is empty.
- **`autolayout`** saves you from positioning boxes by hand. Use `lr` (left to right) for
  flows, `tb` (top to bottom) for hierarchies.
- **Do not use `theme default`.** It fetches a theme over the internet from a service that
  is being retired; the render then depends on the server having network access. Declare a
  local `styles` block instead.
- **Name views.** `container payments "Containers"` gives the file a meaningful key.
- Relationships are declared **once**, in the model. Views only choose what to show.

### View types

| View | Shows | Use it when |
|---|---|---|
| `systemLandscape` | All systems and people | Mapping an estate |
| `systemContext` | One system, its users, its neighbours | Opening any design document |
| `container` | The deployable pieces inside one system | The main working view |
| `component` | The parts inside one container | Only where the detail earns its keep |
| `dynamic` | A numbered sequence of interactions | Explaining one scenario |
| `deployment` | What runs on what infrastructure | Environments, regions, scaling |

Stop at `container` unless someone has asked for more. Component views age fastest and are
the first to become lies.

See `references/structurizr-dsl-cheatsheet.md` for the full syntax.

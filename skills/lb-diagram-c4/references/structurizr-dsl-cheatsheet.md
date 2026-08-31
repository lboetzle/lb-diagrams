# Structurizr DSL cheat sheet

The DSL describes the architecture **once**, in a `model` block, then chooses what to show in
a `views` block. Every example here has been rendered against the shared server.

---

## Shape of a workspace

```
workspace "Name" "Optional description" {

    model {
        // people, software systems, containers, components, relationships
    }

    views {
        // one block per view, plus styles
    }
}
```

---

## Model elements

```
model {
    // People
    customer = person "Customer" "Buys things"
    admin    = person "Back office" "Handles disputes"

    // A software system you own, with its containers
    payments = softwareSystem "Payments Platform" "Takes and records payments" {
        web    = container "Web checkout" "React SPA" "Collects card details"
        api    = container "Payments API" "Go" "Authorises and records payments" {
            controller = component "Payment controller" "Go" "HTTP entry point"
            authoriser = component "Authoriser" "Go" "Talks to the PSP"
        }
        ledger = container "Ledger" "PostgreSQL" "Immutable record of movements" {
            tags "Database"
        }
        events = container "Event bus" "Kafka" "Publishes payment events" {
            tags "Queue"
        }
    }

    // Something you do not own
    psp = softwareSystem "Card processor" "Third-party PSP" {
        tags "External"
    }

    // Relationships: source -> destination "what crosses" "how"
    customer -> web    "Pays through"
    web      -> api    "Submits payment to" "HTTPS/JSON"
    api      -> ledger "Records movements in" "SQL"
    api      -> events "Publishes to" "Kafka"
    api      -> psp    "Authorises cards with" "HTTPS"
    admin    -> api    "Investigates payments through"
}
```

Signature reminder: `container "Name" "Technology" "Description"`. The technology is the
middle argument - a common mistake is to put the description there.

---

## Views

```
views {
    systemLandscape "Landscape" {
        include *
        autolayout lr
    }

    systemContext payments "Context" "Who uses payments and what it depends on" {
        include *
        autolayout lr
    }

    container payments "Containers" {
        include *
        autolayout lr
    }

    component api "ApiComponents" {
        include *
        autolayout tb
    }

    dynamic payments "TakePayment" "Taking a card payment" {
        customer -> web "Submits card details"
        web -> api "POST /payments"
        api -> psp "Authorise"
        api -> ledger "Record movement"
        autolayout lr
    }

    styles {
        element "Person" {
            shape Person
            background #08427b
            color #ffffff
        }
        element "Software System" {
            background #1168bd
            color #ffffff
        }
        element "Container" {
            background #438dd5
            color #ffffff
        }
        element "Database" {
            shape Cylinder
        }
        element "Queue" {
            shape Pipe
        }
        element "External" {
            background #999999
            color #ffffff
        }
    }
}
```

---

## Deployment views

```
model {
    // ... systems and containers above ...

    production = deploymentEnvironment "Production" {
        aws = deploymentNode "AWS eu-west-1" {
            eks = deploymentNode "EKS cluster" {
                containerInstance api
                containerInstance web
            }
            rds = deploymentNode "RDS PostgreSQL" {
                containerInstance ledger
            }
        }
    }
}

views {
    deployment payments "Production" "ProdDeployment" {
        include *
        autolayout lr
    }
}
```

---

## Rules that are not optional

1. **Each block opens and closes on its own line.** Collapsing a block onto one line fails
   with `Too many tokens, expected: ...`. This is the single most common error.
2. **Every view needs `include *`**, or it renders empty.
3. **Do not write `theme default`.** It fetches a theme from a hosted service that is being
   retired, so the render then depends on the server having internet access. Write a local
   `styles` block instead.
4. **Identifiers are declared with `=`** and used bare afterwards. They are scoped to their
   parent, so two systems can both hold a container called `api`.
5. **Relationships live in the model, once.** Views only choose what to display. The one
   exception is a `dynamic` view, where the ordering of the interactions is the point.
6. **`autolayout`** takes `lr`, `rl`, `tb` or `bt`, optionally followed by rank and node
   separation in pixels: `autolayout lr 300 300`.

---

## Filtering what a view shows

```
container payments "CoreOnly" {
    include api ledger
    exclude "relationship.tag==Deprecated"
    autolayout lr
}
```

`include *` means everything in scope. Naming elements explicitly gives a tighter view;
`exclude` prunes from a wide one.

---

## Tags and styling

```
ledger = container "Ledger" "PostgreSQL" "..." {
    tags "Database" "Critical"
}
```

Then match the tag in `styles`. Built-in tags always present: `Person`, `Software System`,
`Container`, `Component`, `Relationship`, `Element`.

Relationship styling:

```
styles {
    relationship "Relationship" {
        thickness 2
        color #707070
    }
    relationship "Async" {
        dashed true
    }
}
```

---

## Errors you will meet

| Message | What it means |
|---|---|
| `Too many tokens, expected: workspace [name] ...` | A block was written on one line |
| `Unexpected end of DSL content - are one or more closing curly braces missing?` | Unbalanced braces |
| `The element ... does not exist` | Identifier typo, or used outside its scope |
| `... does not exist` on a relationship | Relationship declared before both ends exist |
| Export succeeds but no image | No `views` block, or a view without `include *` |

The renderer reports the file and line. Read it before changing anything else.

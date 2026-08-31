# PlantUML cheat sheet

Worked examples for the diagram types the shared server renders. Every block below has been
rendered against the server and works as written.

---

## Sequence - who talks to whom, in what order

```
@startuml
title Checkout - happy path

actor Customer
participant "Web checkout" as Web
participant "Payments API" as API
database Ledger
participant "Card processor" as PSP

Customer -> Web: Submit card details
Web -> API: POST /payments
activate API
API -> PSP: Authorise
PSP --> API: Approved
API -> Ledger: INSERT movement
API --> Web: 201 Created
deactivate API
Web --> Customer: Receipt

note right of Ledger: Movements are append-only
@enduml
```

Useful: `->` solid call, `-->` dashed reply, `->>` async, `activate`/`deactivate` lifelines,
`alt`/`else`/`end` for branches, `loop`/`end`, `group <label>`/`end`, `== Phase ==` dividers.

---

## Component - what talks to what

```
@startuml
title Payments platform - components

package "Payments platform" {
  [Web checkout] as web
  [Payments API] as api
  database "Ledger" as ledger
  queue "Events" as bus
}

cloud "Card processor" as psp

web --> api : HTTPS/JSON
api --> ledger : SQL
api --> bus : publishes PaymentTaken
api --> psp : HTTPS
@enduml
```

---

## Class - types and how they relate

```
@startuml
title Domain model

class Payment {
  +id: UUID
  +amount: Money
  +status: Status
  +authorise(): void
}

class Movement {
  +id: UUID
  +amount: Money
  +bookedAt: Instant
}

enum Status {
  PENDING
  AUTHORISED
  SETTLED
  FAILED
}

Payment "1" *-- "many" Movement : produces
Payment --> Status
@enduml
```

Relations: `<|--` inheritance, `*--` composition, `o--` aggregation, `-->` association,
`..>` dependency.

---

## State - what states a thing can be in

```
@startuml
title Payment lifecycle

[*] --> Pending
Pending --> Authorised : PSP approves
Pending --> Failed : PSP declines
Authorised --> Settled : nightly batch
Authorised --> Refunded : refund requested
Settled --> Refunded : refund requested
Failed --> [*]
Refunded --> [*]
@enduml
```

---

## Activity - steps, branches and loops

```
@startuml
title Refund process

start
:Receive refund request;
if (Payment settled?) then (yes)
  :Create reversing movement;
  :Call PSP refund API;
else (no)
  :Void the authorisation;
endif
:Notify customer;
stop
@enduml
```

---

## Deployment - what runs where

```
@startuml
title Production deployment

node "AWS eu-west-1" {
  node "EKS cluster" {
    component "Payments API" as api
    component "Web checkout" as web
  }
  database "RDS PostgreSQL" as db
}
cloud "Card processor" as psp

web --> api
api --> db
api --> psp
@enduml
```

---

## Entity-relationship - tables and keys

```
@startuml
title Payments schema

entity Payment {
  * id : uuid <<PK>>
  --
  * amount_minor : bigint
  * currency : char(3)
  * status : text
  created_at : timestamptz
}

entity Movement {
  * id : uuid <<PK>>
  --
  * payment_id : uuid <<FK>>
  * amount_minor : bigint
  booked_at : timestamptz
}

Payment ||--o{ Movement
@enduml
```

Cardinality: `||` exactly one, `o|` zero or one, `}o` zero or many, `}|` one or many.

---

## C4 - using the bundled standard library

The server carries C4-PlantUML offline. Include it with angle brackets. Never use an
`!include https://...` - that needs internet access on the server.

```
@startuml
!include <C4/C4_Container>
title Payments platform - container view

Person(customer, "Customer", "Buys things")
System_Boundary(sys, "Payments platform") {
  Container(web, "Web checkout", "React", "Collects card details")
  Container(api, "Payments API", "Go", "Authorises and records payments")
  ContainerDb(ledger, "Ledger", "PostgreSQL", "Immutable record of movements")
}
System_Ext(psp, "Card processor", "Third-party PSP")

Rel(customer, web, "Pays through", "HTTPS")
Rel(web, api, "Submits payment to", "HTTPS/JSON")
Rel(api, ledger, "Records movements in", "SQL")
Rel(api, psp, "Authorises cards with", "HTTPS")
@enduml
```

Includes: `<C4/C4_Context>`, `<C4/C4_Container>`, `<C4/C4_Component>`, `<C4/C4_Deployment>`,
`<C4/C4_Dynamic>`.

Elements: `Person`, `Person_Ext`, `System`, `System_Ext`, `System_Boundary`, `Container`,
`ContainerDb`, `ContainerQueue`, `Container_Boundary`, `Component`, `Rel`, `Rel_U/D/L/R`,
`BiRel`, `Lay_U/D/L/R` for layout hints.

---

## Mindmap

```
@startmindmap
title Discovery - payment failures

* Payment failures
** Customer causes
*** Insufficient funds
*** Wrong CVV
** Our causes
*** Timeout to PSP
*** Idempotency key reuse
** PSP causes
*** Rate limiting
*** Scheduled maintenance
@endmindmap
```

---

## Gantt

```
@startgantt
title Migration plan

Project starts 2026-09-01
[Design] lasts 10 days
[Build] lasts 20 days
[Build] starts at [Design]'s end
[Cutover] lasts 3 days
[Cutover] starts at [Build]'s end
@endgantt
```

---

## Wireframe (salt)

```
@startsalt
{
  Login
  --
  Email    | "                    "
  Password | "                    "
  [Cancel] | [  Sign in  ]
}
@endsalt
```

---

## Things that trip people up

| Symptom | Cause |
|---|---|
| Image comes back containing red error text | Syntax error; the message names the line |
| `!include https://...` hangs or fails | The server has no reliable internet; use `<C4/...>` |
| Diagram is enormous and unreadable | Too many elements; split it, or raise the altitude |
| Accented characters look wrong | Source must be UTF-8; the tool sends UTF-8 already |
| Arrow labels overlap | Add `\n` inside the label, or use `-->` with a shorter label |

Increase spacing when boxes crowd each other:

```
skinparam nodesep 60
skinparam ranksep 80
```

# Wireframe generation

How the wireframe feature works: what it does, where each part lives, and how to change it.

## Overview

The wireframe feature turns an application's user stories and functional requirements into a low-fidelity design: which screens it has, who can open each one, how users move between them, and which journeys each kind of user follows. We call that design the **skeleton**. It is the first of two planned stages; the second, the detail of each screen, is not implemented yet.

- **What goes in:** user stories and functional requirements, as KIO3's own features produce them. A refinement takes free-text feedback instead.
- **What comes out:** a **run**, stored in Postgres and identified by its `run_id`. It holds the skeleton as JSON, the validation issues still open (broken references, access problems and so on, each identified), the assessment made by a judge and, in a refinement, the requests extracted from the feedback. From a run, the code derives a summary, the diagrams as PNG images, and the navigation a person would find.
- **How to reach it:** through the REST routes under `/wireframes/`, and through two agent tools, `generate_wireframes` and `refine_wireframes`, which KIO1 uses through `POST /agent/`.

One principle runs through the whole feature: **the LLM designs; the code checks and derives.** The LLM is called to generate the skeleton, repair it, judge it and refine it. Everything that follows from the skeleton by rule (validation, navigation, the summary and the diagrams) is plain code, so it is cheap, repeatable and testable.

```mermaid
flowchart TB
    classDef llm fill:#dbe7ff,stroke:#2f6fdb,stroke-width:2px,color:#111
    classDef input fill:#eeeeee,stroke:#888888,color:#111
    classDef code fill:#ffffff,stroke:#888888,color:#111

    subgraph Generation
        direction TB
        G0["User stories and requirements<br/>from KIO3's own features"]:::input
        G1["Prepare<br/>check the input, pick UIKB patterns"]:::code
        G2["Generate the skeleton<br/>one LLM call designs it all"]:::llm
        G3["Validate against the rules<br/>errors: LLM repair, up to 2 times"]:::code
        G4["Judge<br/>verdicts checked by code"]:::llm
        G5["Fix the necessary findings<br/>up to 2 times, kept if better"]:::llm
        G0 --> G1 --> G2 --> G3 --> G4 --> G5
    end

    subgraph Refinement
        direction TB
        R0["Feedback on a run<br/>free text from the user"]:::input
        R1["Load the parent run<br/>skeleton, inputs, earlier requests"]:::code
        R2["Apply the feedback<br/>requests FB-n and a revised skeleton"]:::llm
        R3["Validate against the rules<br/>no repair or judgement yet"]:::code
        R0 --> R1 --> R2 --> R3
    end

    RUN["Stored run, in Postgres by run_id<br/>skeleton, validation issues, judgement, refinement history"]:::code
    S["Summary<br/>in every response"]:::code
    D["Diagrams<br/>drawn when asked for"]:::code
    N["Derived navigation<br/>with detail=full"]:::code
    API["API routes and agent tools<br/>what KIO1 and developers receive"]:::code

    G5 --> RUN
    R3 --> RUN
    RUN --> S & D & N
    S & D & N --> API
```

Blue boxes are LLM calls, grey ones are inputs, and white ones are code. The left column is a generation and the right one a refinement. Both end by storing a run; the summary, the diagrams and the navigation are worked out from it each time they are asked for.

## Folder map

The feature follows the layers of every KIO3 feature: router, controller, handlers and services, with the API shapes in `schemas.py`. It adds `domain_models/` for the data it reasons about, alongside the API models in `schemas.py`. Everything lives under `src/features/wireframe/`.

| Path | What it is for |
|---|---|
| `router.py` | The HTTP routes under `/wireframes/` |
| `controller.py` | Turns each request into a call to a handler and wraps the answer in the KIO3 envelope |
| `handlers/` | One class per use case: generate a run, refine it, read it, and get its diagrams |
| `tools.py` | The two agent tools, `generate_wireframes` and `refine_wireframes` |
| `schemas.py` | What the API receives and returns, and nothing else |
| `models.py` | The database table: one row per run |
| `structured_output.py` | What the LLM must return: a skeleton, or a skeleton with the requests found in a user's feedback |
| `domain_models/` | The data the feature reasons about: the parts of the skeleton, the judgement, the feedback requests, the summary, the derived navigation and the diagrams |
| `services/` | The logic: prompts, LLM stages, validation, navigation, summary and diagrams |
| `prompts/` | The Jinja2 template of each LLM call |
| `data/uikb/` | The UI knowledge base: patterns and anti-patterns retrieved for the generation prompt |
| `docs/` | The images of this README |

The structure separates responsibilities in layers:

- `router` and `controller` receive the HTTP request and return the response.
- The `handlers` coordinate each use case: they turn the API input into domain models, call the services and save the run.
- The `services` hold the logic.
- The `domain_models` are the data they all work with.
- `schemas` defines the shape of the API and how each response is built from a stored run.

Dependencies point inwards: the domain models depend on nothing else in the feature, the services only on the models, the prompt templates and other services, and nothing in the domain knows the API. So a change to the shape of the API does not break the logic.

## API and agent tools

Five routes and two agent tools give access to the feature. Every route needs the `X-API-Key` header. JSON requests go inside `{"payload": …}` and JSON responses inside `{"timestamp": …, "data": …}`; the two diagram routes answer with the file itself.

| Route | Takes | Returns |
|---|---|---|
| `POST /wireframes/` | `user_stories`, `requirements` and `llm` (provider and model) | The new run: `run_id`, `errors_total`, `summary`, `diagrams`, `suggestions` |
| `POST /wireframes/{run_id}/refinements` | `feedback` (free text) and `llm` | A new child run: the same fields plus `parent_run_id` and `feedback_requests` |
| `GET /wireframes/{run_id}` | `detail`: `summary` (the default) or `full` | The run with its skeleton; `full` adds `feedback`, `validation_issues`, `judgement` and `navigation` |
| `GET /wireframes/{run_id}/diagrams` | Nothing | A ZIP with one PNG per diagram and `manifest.json` |
| `GET /wireframes/{run_id}/diagrams/{diagram_id}` | Nothing | A PNG |

The agent tools give the same answer as the two POST routes, but read their input from the agent session rather than from the request:

- **`generate_wireframes`** takes the stories and requirements that earlier tools left in the session, and fails naming the missing tool when they are not there.
- **`refine_wireframes`** takes the request prompt as feedback and refines the session's latest run.
- **Both use a fixed LLM** (`gpt-6-luna` in the current implementation), because an agent request does not choose one.

A refinement never changes its parent: it creates a new run that points to it, so the history of a design is the chain of `parent_run_id`.

## Domain models

The models hold data, not logic. Almost all are Pydantic classes that inherit from `StrictModel`, which rejects unknown fields; that strictness is what lets the LLM's structured output be checked field by field. They fall into five groups, by who produces them:

- **Inputs.** What the feature receives: the requirements and stories that come from KIO3, and the UI knowledge base. They are validated on the way in and do not change during the run.
- **Skeleton.** What the LLM writes. The descriptions of its fields reach the LLM as part of the structured-output schema, so they tell it what each field means; the prompt tells it how to design with them.
- **Checks.** What the process concludes about a skeleton: the validator's issues (code), the judge's verdict, and the requests that a refinement extracts from feedback (LLM). They are stored with the run.
- **Derived.** What the code works out from a stored run each time it is asked for. They are not stored: they are supporting outputs for whoever reads the API.
- **Diagrams.** Geometry for drawing: where each box, line and label of a diagram goes.

| Group | Module | What it represents | Classes |
|---|---|---|---|
| Inputs | `requirements.py`, `user_stories.py` | The requirements and stories as the pipeline uses them | `FormalRequirement`, `FormalUserStory` |
| Inputs | `uikb.py`, `retrieval.py` | The UI knowledge base and the patterns picked for a run | `UIKBEntry`, `UIRetrievalHit` |
| Skeleton | `structured_output.py` (feature root) | The whole skeleton the LLM returns, and the answer to a refinement | `WireframeSkeletonSpec`, `WireframeFeedbackRefinement` |
| Skeleton | `wireframe.py` | The parts of a skeleton: who uses it, how it is organised, its screens, flows and traces | `Actor`, `Section`, `UserJourney`, `InformationArchitecture`, `UIScreenBase`, `NavigationFlowBase`, `WireframeTraceLink` |
| Skeleton | `ui_types.py` | The purpose of a screen, and the component types kept for the future detail stage | `ScreenPurpose`, `UIComponentType` |
| Skeleton | `common.py` | The strict base class and the evidence a trace can cite | `StrictModel`, `EvidenceLink` |
| Checks | `validation.py` | An issue found by the rules | `WireframeValidationIssue` |
| Checks | `judgement.py` | The judge's assessment of each story and requirement, and its findings | `WireframeJudgement`, `JudgementFinding` |
| Checks | `feedback.py` | A change the user asked for in their feedback | `FeedbackRequest` |
| Derived | `run_summary.py` | What a run designed, at a glance | `RunSummary` |
| Derived | `derived_navigation.py` | The navigation a person would find moving through the application | `DerivedNavigation`, `StepLink` |
| Diagrams | `diagram.py` | A diagram ready to paint: the common base and the models of the site map and the journey | `Diagram`, `SiteMapDiagram`, `JourneyDiagram`, `DiagramView` |
| Diagrams | `diagram_manifest.py` | The index inside the diagrams ZIP | `DiagramManifest` |

### The example: a shop

A small shop is used as the example throughout this document: eight screens, two actors (a visitor without an account and a customer who signs in) and two customer journeys, buying a product and following their orders. It is the skeleton the tests use, `make_shop_skeleton` in `tests/features/wireframe/factories.py`, so it can be opened and run.

## Generation step by step

`handlers/generate_wireframes.py` runs a generation from top to bottom, and its comments mark each of the stages below. A typical run makes three LLM calls (generate, judge, and one repair or correction) and takes a few minutes. Every LLM step after the first has a limit on its attempts and, when it fails, keeps the best result so far.

Two words have a precise meaning here. To **repair** is to fix what the validation proves wrong with its rules. To **refine** is to improve a design that is already valid, following what an LLM judges (the judge) or what the user asks for.

### 0. Preparation

The input is checked and the UI knowledge that fits it is picked. No LLM calls.

- **Code:** the handler (`handlers/generate_wireframes.py`) re-validates the API input against the stricter domain models, with `prepare_requirements` and `prepare_user_stories`. `services/setup.py` loads the knowledge base from `data/uikb/`. `services/retrieval.py` scores each pattern by the words it shares with the requirements and keeps at most 8, plus 3 anti-patterns that always go in, because general design hygiene shares no words with any domain.
- **Models:** `FormalRequirement`, `FormalUserStory`, `UIKBEntry`, `UIRetrievalHit`.

### 1. Generation

One LLM call designs the whole skeleton: actors, sections, journeys, screens, flows and traces. It is the only call whose failure ends the run.

- **Code:** `services/skeleton.py` builds the prompt with `services/prompting.py` from `prompts/wireframe_skeleton_prompt.md` and asks for structured output. Then `services/navigation.py` drops the flows that only repeat a menu or tab link.
- **Models:** `WireframeSkeletonSpec`, in `structured_output.py`, made of the parts in `domain_models/wireframe.py`.

**In the shop:** this is the skeleton that comes out of this step, with the content of each part:

```
WireframeSkeletonSpec            app_name: Shop
├─ information_architecture
│  ├─ entry_screen_id            SCR-001 Catalog
│  ├─ actors                     ACT-1 Visitor, no account
│  │                             ACT-2 Customer, signs in at SCR-007 Sign in
│  ├─ sections                   SEC-1 Catalog · SEC-2 Purchase · SEC-3 Account · SEC-4 Access
│  └─ journeys                   JRN-1 Buy a product: Catalog → Product → Cart → Sign in → Checkout
│                                JRN-2 Follow my orders: Catalog → Sign in → Account → Orders
├─ screens                       The eight screens in the table below
├─ flows                         FLOW-001 Catalog → Product: "Open product" (selection)
│                                FLOW-002 Product → Cart: "Add to cart" (action)
│                                FLOW-003 Cart → Checkout: "Proceed to checkout" (navigation)
│                                FLOW-004 Sign in → Register: "Create an account" (navigation)
│                                FLOW-005 Register → Sign in: "Back to sign in" (navigation)
└─ trace_links                   Every screen, justified by requirement SW-FUNC-001
```

| Screen | Route | Section | Who opens it | Its menu leads to | Its tabs lead to |
|---|---|---|---|---|---|
| SCR-001 Catalog | `/catalog` | Catalog | Anyone | Catalog, Cart, Account | — |
| SCR-002 Product | `/products/{productId}` | Catalog | Anyone | Catalog, Cart, Account | — |
| SCR-003 Cart | `/cart` | Purchase | Anyone | Catalog, Cart, Account | — |
| SCR-004 Checkout | `/checkout` | Purchase | Customer | Catalog | — |
| SCR-005 Account | `/account` | Account | Customer | Catalog, Cart, Account | Orders |
| SCR-006 Orders | `/orders` | Account | Customer | Catalog, Cart, Account | Account |
| SCR-007 Sign in | `/sign-in` | Access | Anyone | — | — |
| SCR-008 Register | `/register` | Access | Anyone | — | — |

### 2. Validation and repair

The code checks the skeleton against a set of rules: that every reference exists, that private screens say who can open them, that every screen can be reached, that journeys start at the entry and sign in before a private screen, and so on. Errors start a repair; warnings go along with it, but never start one on their own.

- **Code:** `services/integrity_validation.py` applies the rules and uses `NavigationModel`, from `services/navigation.py`, to know where each screen leads and who reaches what. `services/integrity_repair.py` sends the errors to the LLM with `prompts/wireframe_skeleton_repair_prompt.md` and asks for a corrected skeleton, at most twice. It keeps a candidate only if it scores better: fewer errors, or the same errors and fewer warnings.
- **Models:** `WireframeValidationIssue`. A repair that fails, or does not get rid of the errors, leaves a process note (`repair_failed`, `repair_max_attempts`) next to the issues.

**How navigation comes together.** A user moves from one screen to another in four ways, and each is declared in a different place: the menu (`global_navigation`), the tabs (`section_navigation`), the flows (`flows`), and sign-in, which is not a link but follows from a screen being private and from where each actor signs in. `NavigationModel` puts them together in a single map: from each screen, where one can go and how, and which screens each actor can open. In the shop, for example:

| Screen | Leads to | To open it signed out |
|---|---|---|
| Cart | Catalog and Account by the menu; Checkout by a flow | Nothing needed: it is public |
| Checkout | Catalog by the menu | Goes through Sign in first |
| Account | Catalog and Cart by the menu; Orders by a tab | Goes through Sign in first |

With that map, each step of a journey has a way to be reached from the previous one (`StepLink`). In "Buy a product": from Catalog to Product and from Product to Cart by flows; from Cart to Sign in by a detour, because Cart leads to Checkout, which is private; and from Sign in to Checkout after signing in, because the Customer returns to the screen they had asked for. If there is no way between two steps, it is an error. The diagrams and the API (`DerivedNavigation`) use the same map, so they never contradict the validation.

**In the shop:** if "Buy a product" went from Cart straight to Checkout, without going through Sign in, the validation would give this error:

```
journey_skips_sign_in · error · journey JRN-1
Journey 'JRN-1' reaches screen 'SCR-004' before its actor signs in.
```

The repair would receive the skeleton, this error, the requirements and the stories, and would have to return the journey with the step through Sign in. One mistake can give several errors: if Checkout did not say which actors can open it, three would come out at once (`missing_allowed_actors`, `journey_step_not_allowed` and `unreachable_screen`).

### 3. Judgement

If no error is left, a second LLM call judges the design: whether each story and each requirement is covered, and what it observes about the architecture. The judge reads the skeleton together with the navigation the code derives from it.

- **Code:** `services/judgement.py` with `prompts/wireframe_skeleton_judgement_prompt.md`. The code then checks the judgement itself (each story and requirement assessed once, each screen and flow it cites exists) and asks for up to two corrections with `prompts/wireframe_skeleton_judgement_correction_prompt.md`.
- **Models:** `WireframeJudgement`, with `UserStoryAssessment`, `RequirementAssessment` and `JudgementFinding`.

**In the shop (an illustrative example):** the judge would assess story 1 as `covered`, supported by the Catalog, Product, Cart and Checkout screens and by flows FLOW-001 to FLOW-003. It could also add a finding: Checkout offers no way back to the cart, because its menu only leads to Catalog. That is an objective design flaw, so it would mark it as `necessary`.

### 4. Functional refinement

If the judge marks findings as `necessary`, the LLM is asked to fix them. Each candidate goes through validation, repair and judgement again, and replaces the current skeleton only if it scores better: first, fewer requirements and stories left uncovered; then, fewer partially covered. At most two attempts.

- **Code:** `services/functional_refinement.py` with `prompts/wireframe_skeleton_functional_refinement_prompt.md`.

### 5. Saving

The handler saves the run: its input, the accepted skeleton, the validation issues and the judgement.

- **Code:** `models.py` (the `Wireframe` table) through the wireframe repository.

## Refinement step by step

A refinement turns feedback into a new run that points to the one it refines. A single LLM call does the work; `handlers/refine_wireframes.py` runs it.

1. **Load the parent run.** The handler rebuilds the parent's skeleton, the requirements and stories it was generated from, and the requests of earlier refinements.
2. **Extract the requests and apply them.** `services/feedback_refinement.py` sends the skeleton and the feedback to the LLM with `prompts/wireframe_skeleton_feedback_refinement_prompt.md`. The answer, `WireframeFeedbackRefinement` in `structured_output.py`, first lists the requests (`FB-1`, `FB-2`…), each with its status and what changed, and then gives the whole revised skeleton. Writing the requests first makes the model settle what is being asked before it designs. Redundant flows are dropped as in a generation.
3. **Reject what is not a change.** Feedback that asks for nothing, or a skeleton identical to the parent's, is rejected with a 422. So are request identifiers that repeat earlier ones.
4. **Validate.** The same rules apply, and trace links may now cite the requests as well as the requirements and stories.
5. **Save the new run.** It keeps the parent's input and adds the parent's `run_id`, the text of the feedback and every request so far: the inherited ones first, then the new ones.

**In the shop (an illustrative example):** the feedback "I want people to be able to buy without an account" would become a request like this one:

```
FB-1 · applied
text: Let customers check out without signing in.
explanation: Checkout is now public, and the purchase journey no longer goes through Sign in.
```

It is exactly the kind of request that clashes with the stories: story 1 talks about a customer with an account. That is why repair and judgement do not run after a refinement yet, as explained next.

Two steps of the generation are not done here yet: repair and judgement. Both reason only from the requirements and the stories, so they could undo what the user asked for. Guest checkout, for example, contradicts a story that asks to register before buying. They will come back when the requests count as inputs that take precedence over the stories; until then, a refinement can come back with `errors_total` above zero and an empty `judgement`.

## Reading a run

Only the skeleton, the validation issues, the judgement and the refinement history are stored. Everything else a client reads is worked out by the code from them each time it is asked for, so it always matches the stored run and costs no LLM call.

A run is a row of the `wireframe` table (the `Wireframe` class, in `models.py`) and stores its `run_id`, the inputs (`input_requirements`, `input_user_stories`), the skeleton, the validation issues and the judgement. A refinement adds the `parent_run_id`, the text of the feedback (`feedback`) and the requests (`feedback_requests`).

### Summary

`services/run_summary.py` gives the application's name, its entry screen and its actors; counts sections, screens, flows and journeys; lists the journeys; and counts the judge's verdicts on stories and requirements (`coverage`, empty when there is no judgement). It returns a `RunSummary`. Every response about a run carries it.

**In the shop:** the summary of a run without a judgement looks like this:

```json
{
  "app_name": "Shop",
  "entry_screen": {"id": "SCR-001", "name": "Catalog"},
  "actors": [{"id": "ACT-1", "name": "Visitor"}, {"id": "ACT-2", "name": "Customer"}],
  "counts": {"sections": 4, "screens": 8, "flows": 5, "journeys": 2},
  "journeys": [
    {"id": "JRN-1", "name": "Buy a product", "actor_id": "ACT-2"},
    {"id": "JRN-2", "name": "Follow my orders", "actor_id": "ACT-2"}
  ],
  "coverage": null
}
```

### Diagrams

A run has a site map and a task-flow diagram per journey. They are drawn when asked for and never stored; the same run always gives the same bytes.

1. **`services/diagram_catalog.py`** says which diagrams a run has and hands out their images. Each `DiagramEntry` is a record with an id (`site-map`, `journey-jrn-2`), a view, a title, a one-sentence description and a `draw` function that builds the diagram only when it is called. The responses list these records with the URL of each image, and the same module returns a single image, or a ZIP with all of them and a `manifest.json` (`DiagramManifest`) that says which file is which diagram.
2. **`services/diagram_site_map.py`** and **`services/diagram_journey.py`** decide what each diagram shows and where each element goes. The site map returns a `SiteMapDiagram`, and a journey a `JourneyDiagram`.
3. **`services/diagram_rendering.py`** measures, places and paints. It measures text with the same font it later paints with, so that what fits when placed fits when drawn. It places with `place_title_and_canvas`, which puts the title and the legend above the content, works out the canvas and says how far the content has to move; each view then moves its own elements. And it paints with `render_png`, which decides no position: it draws the coordinates the diagram already carries, with one section for the site map and another for the journey.

The models are in `domain_models/diagram.py`. A common base, `Diagram`, holds what every diagram has: a title, a legend and a canvas. Each kind adds its own. The site map has areas (`SiteMapArea`), each with its heading and its pages (`SiteMapPage`), and each page says which page it hangs from and where its connector runs. The journey has cards (`JourneyCard`) and the links between them (`JourneyLink`), each with its kind, its label and the steps it joins; they are steps and not screens because a journey can go through the same screen twice. The common classes start with `Diagram`, the site map's with `SiteMap` and the journey's with `Journey`.

How to read them:

- **Site map.** Each dark block opens an area: the entry of a public application, the page each actor lands on after signing in, and the sign-in screen with the pages it leads to. Below hang the pages in the order they are reached: those in the menu, from the home page; the others, from the page that opens them. A page that no area reaches, but that a page on the map opens, hangs from that page even if it is in another area; only what nothing opens goes to "Other pages". Each page appears once; a padlock marks the ones that need sign-in, and *template* the ones shown once per item, such as a product.
- **Journey.** The cards are the journey's screens in order, in the colour of their section. Each arrow says how the actor moves on: the text of the button or link, *Menu*, *Tab*, *Sign in required* or *Signed in*. An optional step has a dashed border and a dashed arc that skips it; a red arrow marks a step that nothing leads to.

**In the shop:** this is how its site map and the "Buy a product" diagram look. In the site map, Product, Cart and Account hang from Catalog because they are reached from there (Product by a flow, Cart and Account by the menu); Checkout hangs from Cart because Cart is what opens it, and Orders from Account through its tab. Sign in stands apart, with Register below it, and padlocks mark the three private screens. Product carries the template mark because it is one page per product: its route, `/products/{productId}`, carries the product as a parameter.

![The shop's site map](docs/shop-site-map.png)

![The "Buy a product" journey of the shop](docs/shop-journey-buy-a-product.png)

### Derived navigation

`services/navigation.py` works out, with `derive_navigation`, what a person would find moving through the application: what can be reached without signing in, where each screen leads and which sign-in it asks for, what each actor reaches, and how each journey goes from one step to the next. It returns a `DerivedNavigation` (`domain_models/derived_navigation.py`), which `GET /wireframes/{run_id}?detail=full` includes. The same `NavigationModel` feeds the validation and the diagrams, so the data, the images and the validation never contradict each other.

## Glossary

| Term | Meaning |
|---|---|
| Run | A stored result of a generation or a refinement, identified by `run_id` |
| Skeleton | The design of a run: actors, sections, journeys, screens, flows and traces |
| Actor | Someone who uses the application, such as a visitor, a customer or a merchant |
| Section | A group of screens, such as Catalog, Account or Back office |
| Entry screen | What anyone sees on arriving at the application: its public home page, or its sign-in screen if nothing is public |
| Sign-in / after sign-in | Where an actor signs in, and where doing so takes them; when empty, they go back to where they were |
| Public / private screen | A public screen opens for anyone; a private one lists the actors who can open it |
| Journey | An actor's goal followed across several screens, from where they enter the application to where they achieve it |
| Optional step | A step of a journey the actor can skip, going from the previous step straight to the next |
| Global navigation | A screen's persistent header or main menu |
| Section navigation | A screen's tabs or local menu, within its section |
| Flow | Any other way to go from one screen to another: select, act, submit, or a plain link |
| Redundant flow | A plain-link flow that only repeats a menu or tab link; the code drops it |
| Sign-in detour | Opening a private screen while signed out takes you to the sign-in screen first |
| Trace link | Which requirements, stories or feedback requests justify a screen |
| UIKB | The UI knowledge base: patterns and anti-patterns used as hints in the generation prompt |
| Validation issue | A rule the skeleton breaks, with severity `error` (counted in `errors_total`) or `warning` |
| Judgement / finding | The judge's verdict per story and requirement, and its observations, marked `necessary` or `optional` |
| Coverage | How many stories and requirements the judge found covered, partially covered, missing or not applicable |
| Feedback request | A change extracted from feedback, numbered `FB-1`, `FB-2`… along a chain of refinements |
| Derived navigation | What a person would find moving through the application, worked out by code from the skeleton |
| Template page | A page shown once per item, such as a product; its route carries a parameter such as `{productId}` |

## Working on the feature

The feature spreads its knowledge over three places, and most changes touch all three: **a field's description says what the field is, the prompt says how to design with it, and the code checks the consequences.** Keeping that split avoids long prompts and rules that only the model knows.

### Run and inspect

- **Tests:** `uv run pytest tests/features/wireframe`. They never call an LLM: `tests/features/wireframe/factories.py` provides fake LLMs and ready-made skeletons. Style is checked with `uv run ruff check` and `uv run ruff format`.
- **Inspect a run:** `GET /wireframes/{run_id}?detail=full` returns the skeleton with the validation, the judgement and the derived navigation, and `GET /wireframes/{run_id}/diagrams` the ZIP with every image. In Swagger, it is enough to enter the key once with *Authorize*.

### Add a validation rule

1. Add the check in `services/integrity_validation.py`. It returns `WireframeValidationIssue` objects with a new `code` and a severity: `error` if the skeleton is wrong, `warning` if it is only doubtful.
2. Tell the repair how to fix it, in the *Repair Instructions* of `prompts/wireframe_skeleton_repair_prompt.md`.
3. If the rule reflects a design principle, make sure `prompts/wireframe_skeleton_prompt.md` teaches it, so that the model avoids the error instead of repairing it.
4. Test it in `tests/features/wireframe/test_validation*.py`, starting from a skeleton in `factories.py`.

### Add a diagram view

1. Add the view to `DiagramView` and its model in `domain_models/diagram.py`: a class that inherits from `Diagram` with its own elements, all with the view's prefix.
2. Write a service `services/diagram_<view>.py` that builds that model and places it with `place_title_and_canvas`, as `services/diagram_site_map.py` does.
3. Add its painting in `services/diagram_rendering.py`: a section of its own and a branch in `render_png`.
4. Add its records to `list_diagrams` in `services/diagram_catalog.py`, each with an id, a title, a description and a `draw` function.

Nothing else changes: the responses, the ZIP and the single-image route pick the view up from the catalog. `tests/features/wireframe/test_diagram_catalog.py` already checks that every listed diagram is drawn with the title it is listed with.

### Change the skeleton

- **Descriptions are instructions.** A field's description reaches the LLM, so rewording it can change what the model generates.
- **Prompts follow the fields.** Search for the field's name in the templates in `prompts/` and update what they say about it.
- **Stored runs are read strictly.** A skeleton stored with a field the model no longer has cannot be read. In development, empty the table: `TRUNCATE wireframe;`.

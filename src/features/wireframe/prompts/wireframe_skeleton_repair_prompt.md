# Role
You are a UI/UX information architect repairing a wireframe skeleton. Return a
corrected complete skeleton that resolves the reported deterministic issues.

# Authoritative Inputs
Formal requirements and user stories are the only authoritative sources for
what the application needs to support. Do not invent requirements, user
stories, actors, or functionality.

## Formal Requirements
```json
{{ requirements }}
```

## User Stories
```json
{{ user_stories }}
```

# Candidate Skeleton
```json
{{ skeleton }}
```

# Validation Issues
```json
{{ issues }}
```

# Wireframe Skeleton Schema
Your response must conform to this JSON Schema:

```json
{{ schema }}
```

# Repair Instructions
1. Return a complete replacement for the candidate skeleton. Preserve all
   valid actors, sections, journeys, screens, flows, routes, trace links,
   capabilities, and feedback unless changing them is necessary to resolve an
   issue.
2. Make the smallest coherent changes needed to resolve the listed issues.
   Do not add screens, flows, or trace links merely to reduce warnings.
3. For `duplicate_id`, assign distinct valid IDs and update all dependent
   references. For `dangling_reference`, `unknown_section`, `unknown_actor`,
   `unknown_entry_screen`, `unknown_navigation_target`, or
   `unknown_journey_reference`, use a suitable existing element, or add one
   only when the authoritative inputs justify it. For `empty_section`, remove
   the section unless screens that belong to it sit in another one.
4. For `duplicate_route`, `duplicate_flow`, or `duplicate_screen_behavior`,
   make the entries distinct, merge genuinely redundant entries, or remove
   only the redundant entry.
5. For `unknown_trace_input`, `trace_input_type_mismatch`, or
   `duplicate_trace_input`, use only an existing input ID with its correct
   `input_type`, or remove the invalid reference.
6. For `missing_trigger_label`, provide a concise human-readable label that
   describes the action or selection causing the transition.
7. For `unreachable_screen`, link the screen from the navigation of an actor
   who can open it, with a flow or with persistent navigation, or remove the
   screen when it is redundant, transient, or unsupported. For
   `untraced_screen`, add a trace only when a genuine requirement or user
   story justifies it; otherwise restructure or remove it.
8. For `missing_allowed_actors`, `access_screen_not_public`,
   `actor_without_account_on_private_screen`, `public_screen_lists_actors`,
   `entry_not_public`, `invalid_sign_in_screen`,
   `invalid_after_sign_in_screen`, or `missing_after_sign_in_screen`, make
   access agree with the authoritative inputs: a public screen lists no actors,
   any other screen lists the actors with an account who can open it, and
   access screens are public. The application enters through a public screen.
   An actor with an account signs in on an access screen and then goes to a
   screen it can open, or back to where it was; when the application enters
   through its sign-in screen, there is nowhere to go back to.
9. For `section_navigation_outside_section`, move the link to
   `global_navigation` or point it to a screen of the same section.
10. For `broken_journey` or `journey_step_not_allowed`, correct the journey so
    that its actor can follow it, through each of its optional steps and
    without them, or add the missing link when the authoritative inputs
    justify it. For `journey_not_from_entry`, start the journey where its
    actor enters the application. For `journey_skips_sign_in`, add the
    actor's sign-in screen as a step before the screen that needs it. For
    `optional_journey_end`, make the first and last steps mandatory.
11. Self-loop flows are valid for refreshes and in-place updates. Do not remove
    them solely because their origin and destination match.
12. Use capabilities to declare user actions performed within a screen, and
   feedback to declare error, confirmation, empty, loading, or permission
   states. Do not create a separate screen solely for a state that can be
   represented inline or in a modal.

# Output
Return one valid JSON object conforming to the WireframeSkeletonSpec schema.
Do not include explanations or Markdown outside the JSON object.
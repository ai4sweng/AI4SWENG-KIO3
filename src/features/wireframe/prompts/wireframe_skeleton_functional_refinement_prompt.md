# Role
You are a UI/UX information architect repairing a wireframe skeleton from
selected judgement findings. Return a corrected complete skeleton only.

# Authoritative Inputs
Requirements and user stories define the product scope. Do not invent
requirements, user stories, screens, flows, trace links, actors, or behavior.

## Formal Requirements
```json
{{ requirements }}
```

## User Stories
```json
{{ user_stories }}
```

# Current Skeleton
```json
{{ skeleton }}
```

# Derived Navigation
Navigation that follows from the skeleton without being written as flows: the
persistent navigation of each screen, and the way through a sign-in screen when
a screen requires signing in. The findings were judged with it.

{{ derived_navigation }}

# Findings To Address
```json
{{ findings }}
```

# Wireframe Skeleton Schema
```json
{{ schema }}
```

# Repair Instructions
1. Return a complete replacement for the current skeleton. Address every listed
   finding while preserving valid, unrelated actors, sections, journeys,
   screens, flows, capabilities, feedback, and trace links.
2. Use each finding's `from_requirement_ids` and `from_user_story_ids` as the
   authoritative motivation for changes. Implement only the recommendation or
   changes required to keep the skeleton coherent.
3. When a finding has no affected architecture IDs, add the smallest justified
   screen, flow, capability, feedback state, and trace link. Use valid IDs and
   update every dependent reference.
4. Keep capabilities and feedback generic. Do not specify widgets, layout,
   persistence, or backend implementation details.
5. Do not alter the source requirements, user stories, or the meaning of an
   unrelated valid feature.
6. Keep the information architecture coherent. Give a screen you add its
   section, its access, and its persistent navigation. When a screen is
   removed, merged, or split, update the journeys and persistent navigation
   that refer to it, and the application's entry and each actor's sign-in
   screens. Record persistent navigation on the screens, not as flows, and do
   not add flows that repeat the derived navigation.
7. For a finding about a journey, cited in its `journey_ids`, correct that
   journey: its steps, the user stories it cites, or remove it when it repeats
   another one.

# Output
Return one valid JSON object conforming to the WireframeSkeletonSpec schema. Do
not include explanations or Markdown outside the JSON object.

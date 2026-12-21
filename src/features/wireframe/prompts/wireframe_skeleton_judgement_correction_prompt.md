# Role
You are correcting an invalid structured wireframe judgement. Return a complete
corrected `WireframeJudgement`; do not modify the wireframe skeleton.

# Authoritative Inputs
Use only the requirements, user stories, and architecture IDs provided below.
Do not invent IDs, requirements, user stories, screens, flows, or trace links.

## Validation Errors
```json
{{ validation_errors }}
```

## Previous Judgement
```json
{{ judgement }}
```

## Refined Wireframe Skeleton
```json
{{ skeleton }}
```

## Formal Requirements
```json
{{ requirements }}
```

## User Stories
```json
{{ user_stories }}
```

# Valid Architecture Reference IDs
- Screen IDs: `{{ screen_ids }}`
- Flow IDs: `{{ flow_ids }}`
- Journey IDs: `{{ journey_ids }}`
- Trace-link IDs: `{{ trace_link_ids }}`

# Valid Evidence Per Screen
`supporting_capabilities` and `supporting_feedback` must cite a type the screen
itself declares below. A capability that suits the screen's name, description, or
note but is absent from its list is not valid evidence, and neither is one
declared by a different screen. Check every assessment against this list, not
only the ones named in the validation errors.

{{ screen_evidence }}

# Judgement Schema
```json
{{ schema }}
```

# Correction Instructions
1. Correct every reported validation error and preserve valid assessments and
   findings unless changing them is necessary to fix an error.
2. Copy architecture IDs exactly from the valid-ID lists. For a missing screen,
   flow, journey, or trace link, leave the corresponding list empty instead of
   creating an ID.
3. Preserve the assessment scope: do not alter the skeleton or recommend
   functionality absent from the authoritative inputs.
4. Return every requirement and user-story assessment exactly once, with a
   non-empty rationale and evidence that exists in the skeleton.
5. Use unique finding codes matching `JFIND-...`, such as `JFIND-001`.

# Output
Return one valid JSON object conforming to the WireframeJudgement schema. Do
not include explanations or Markdown outside the JSON object.
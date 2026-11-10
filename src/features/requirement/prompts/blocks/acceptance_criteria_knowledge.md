
# Acceptance criteria knowledge

## Definition
Acceptance criteria are the conditions that a product, requirement, or increment of work must satisfy to be considered complete. They are a set of clear, concise, and testable statements that focus on positive customer outcomes.
They define "what success looks like", turning intent into alignment, alignment into action, and action into reliable delivery. They are sometimes referred to as the "Definition of Done."
Acceptance criteria focus on the final desired outcome of a task, not on how the solution is reached.

## Differences with functional requirements
- A functional requirement states **"what the system must do"**: the capability the system is obliged to provide.
- Acceptance criteria define **"how we will know it does it"**: they translate that obligation into explicit, verifiable conditions that can be checked against a running system.

Example:
- Functional requirement: "The system shall allow customers to search the product catalogue by product name."
- Acceptance criteria:
  - The system returns all products whose name exactly matches the entered search term.
  - The system returns partial matches when the search term is at least three characters long.
  - The system returns an empty result set and an explanatory message when no product matches.

## Characteristics of good acceptance criteria
1. **Clarity and conciseness**: written in plain, unambiguous language that all stakeholders can interpret the same way; outcome-focused with no room for interpretation.
2. **Testability**: every criterion must be objectively verifiable and map to one or more executable tests.
3. **Outcome-oriented**: describe the observable behaviour of the system, not the technical steps to build it.
4. **Measurability**: quantify expectations wherever possible to create a definitive pass/fail threshold (e.g., "within 200 ms" instead of "quickly").
5. **Independence**: each criterion should stand on its own; if criteria rely on each other, they likely need to be rewritten.

## How to write acceptance criteria
1. Start from the functional requirement to ensure the criteria tie to the mandated capability.
2. Express the expected observable outcomes — what the system should do, avoiding implementation details.
3. Ensure each criterion translates into a clear and verifiable test.
4. Quantify criteria using measurable terms wherever possible.
5. Aim for independent criteria that can be tested in isolation.
6. Cover the nominal behaviour as well as the boundary and error conditions implied by the requirement.
7. Review and refine criteria throughout development as understanding evolves.
8. Use plain language; avoid ambiguous phrasing.

## Common challenges
- Ambiguity leading to misinterpretation across team members.
- Overly specific criteria that are cumbersome vs. too vague criteria that leave gaps.
- Restating the requirement verbatim instead of defining how its satisfaction is verified.
- Temptation to cover every detail, resulting in ineffective criteria.

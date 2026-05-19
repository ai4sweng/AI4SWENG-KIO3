
# Acceptance criteria knowledge

## Definition
Acceptance criteria are the conditions that a product, user story, or increment of work must satisfy to be considered complete. They are a set of clear, concise, and testable statements that focus on positive customer outcomes.
They define "what success looks like", turning intent into alignment, alignment into action, and action into reliable delivery. They are sometimes referred to as the "Definition of Done."
Acceptance criteria focus on the final desired outcome of a task, not on how the solution is reached.

## Differences with User Stories
- User stories articulate the **"why"**: they communicate the purpose and value of a feature from the user's perspective.
- Acceptance criteria define **"what success looks like"**: they translate that purpose into explicit, verifiable requirements for implementation.

Example:
- User story: "As a customer, I want to search for products by name so I can easily find what I'm looking for."
- Acceptance criteria:
  - The search function returns results that exactly match the entered product name.
  - The search function returns results that partially match the entered product name.
  - Results are displayed in a clear, organized, and user-friendly format.

## Characteristics of good acceptance criteria
1. **Clarity and conciseness**: written in plain, unambiguous language that all stakeholders can interpret the same way; outcome-focused with no room for interpretation.
2. **Testability**: every criterion must be objectively verifiable and map to one or more executable tests.
3. **Outcome-oriented**: describe what the user should experience, not the technical steps to build it.
4. **Measurability**: quantify expectations wherever possible to create a definitive pass/fail threshold (e.g., "minimum resolution of 300×300 pixels" instead of "looks good").
5. **Independence**: each criterion should stand on its own; if criteria rely on each other, they likely need to be rewritten.

## How to write acceptance criteria
1. Start from the user story to ensure the criteria tie to the desired functionality.
2. Express the expected user outcomes — what should the feature achieve for the user, avoiding implementation details.
3. Ensure each criterion translates into a clear and verifiable test.
4. Quantify criteria using measurable terms wherever possible.
5. Aim for independent criteria that can be tested in isolation.
6. Involve the product owner, developers, QA, and relevant stakeholders to ensure comprehensive coverage.
7. Review and refine criteria throughout development as understanding evolves.
8. Use plain language; avoid technical jargon and ambiguous phrasing.

## Common challenges
- Ambiguity leading to misinterpretation across team members.
- Overly specific criteria that are cumbersome vs. too vague criteria that leave gaps.
- Stakeholder disagreements on what "done" means.
- Temptation to cover every detail, resulting in ineffective criteria.

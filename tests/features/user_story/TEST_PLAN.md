This plan is intentionally kept here to document the rationale behind the generated tests.

---

# Plan: Test cases for Acceptance Criteria generation

## Context

Commit `14e2dbf` added automatic **acceptance criteria** generation for each user story in the `POST /user-stories/` endpoint. The new flow (introduced in [controller.py:36-37](../../../src/features/user_story/controller.py#L36-L37)) is:

1. `GenerateUserStoriesHandler.handle(text)` generates and persists the user stories.
2. `GenerateUserStoriesHandler.handle_acceptance_criteria(user_stories)` ([handlers/generate_stories.py:24-50](../../../src/features/user_story/handlers/generate_stories.py#L24-L50)) iterates each user story, renders a Jinja2 prompt (`acceptance_criteria_prompt.md`), calls `llm.generate_structured(prompt, AcceptanceCriteria)`, and persists the result via `UserStoryRepository.update(id, {"acceptance_criteria": [...]})`.
3. The response includes `acceptance_criteria: list[str] | None` on each `UserStoryOut` ([schemas.py:7-30](../../../src/features/user_story/schemas.py#L7-L30)).

The existing test [test_post_user_story.py](test_post_user_story.py) only covers the minimal happy path. Specific tests are missing to validate the behaviour of the new pieces (the AC handler, mapping from the LLM structured output to the repository, handling of the `None` returned by the repo, the response contract, validation of the `AcceptanceCriteria` schema, and prompt rendering).

This plan **only enumerates and designs the test cases** — implementation comes afterwards.

---

## Proposed test cases

Two levels are proposed: **integration** (via `TestClient`, reusing the mocks in [tests/conftest.py](../../conftest.py)) and **unit** tests for the handler / prompt / structured output.

### A. Integration — `POST /user-stories/`
Target file: extend [test_post_user_story.py](test_post_user_story.py).

| # | Test | What it validates | How |
|---|------|-------------------|-----|
| A1 | `test_response_includes_acceptance_criteria_list` | The `acceptance_criteria` field appears on every story and is a non-empty `list[str]`. | Default `MockLLM.generate_structured` already returns a criterion; assert type and content. |
| A2 | `test_acceptance_criteria_match_llm_structured_output` | The strings returned by the LLM in `AcceptanceCriteria.criteria` are reflected verbatim in the response. | Local override of the `client` fixture with a `MockLLM` returning 3 known criteria; assert ordered equality. |
| A3 | `test_multiple_user_stories_each_get_their_own_criteria` | When `MockLLM.generate` returns N stories, `generate_structured` is called N times and each story keeps its own criteria. | `MockLLM.generate` returns JSON with 3 stories; `generate_structured` returns distinct criteria per call (counter in the mock); assert length and pairing by `id`. |
| A4 | `test_user_story_skipped_when_repository_update_returns_none` | Documents the TODO at [handlers/generate_stories.py:45-47](../../../src/features/user_story/handlers/generate_stories.py#L45-L47): if `repo.update` returns `None`, that story is omitted from the output. | Mock `UserStoryRepository.update` to return `None` for `id==2`; assert that the response only contains the story with `id==1`. |
| A5 | `test_empty_criteria_list_is_returned_as_empty_array` | The LLM may return `criteria=[]`; the response must propagate `[]`, not `null`. | `MockLLM.generate_structured` returns `AcceptanceCriteria(user_story=..., criteria=[])`; assert `story["acceptance_criteria"] == []`. |
| A6 | `test_no_acceptance_criteria_calls_when_no_user_stories` | If `LLM.generate` returns `"[]"`, neither `generate_structured` nor `repository.update` is invoked. | `MockLLM.generate` returns `"[]"`; instrument the mocks with counters; assert `user_stories == []` and counter == 0. |

### B. Unit — `GenerateUserStoriesHandler.handle_acceptance_criteria`
New file: [test_generate_acceptance_criteria.py](test_generate_acceptance_criteria.py). `async` tests with `pytest.mark.asyncio` calling the handler directly with in-memory doubles (no TestClient).

| # | Test | What it validates |
|---|------|-------------------|
| B1 | `test_calls_generate_structured_with_acceptance_criteria_schema` | The handler invokes `llm.generate_structured(prompt, AcceptanceCriteria)` exactly once per user story, with the second argument being the `AcceptanceCriteria` class from [structured_output.py](../../../src/features/user_story/structured_output.py). |
| B2 | `test_rendered_prompt_contains_user_story_text` | The prompt passed to the LLM is produced by `prompts.render(prompts.TEMPLATES["acceptance_criteria"], user_story=us.text)` and literally contains `us.text`. (Capture the prompt via a spy and `assert us.text in prompt`.) |
| B3 | `test_repository_update_called_with_criteria_dict` | Each call to `repo.update` receives `(user_story.id, {"acceptance_criteria": <list from the structured output>})`. |
| B4 | `test_returns_updated_user_stories_in_order` | The method returns the stories yielded by `repo.update` (not the originals) in the same input order. |
| B5 | `test_skips_user_story_when_repo_update_returns_none` | Unit-level version of A4: if `update` returns `None` for a story, it is omitted from the result while the rest are still processed. |
| B6 | `test_passes_extra_context_to_prompt_render` | The optional `context: dict` parameter is forwarded as kwargs to `prompts.render` ([generate_stories.py:34](../../../src/features/user_story/handlers/generate_stories.py#L34)). Pass `context={"task": "FPGA"}` and verify it appears in the rendered prompt. |
| B7 | `test_empty_user_stories_input_returns_empty_list_without_llm_calls` | If the input list is empty, neither `llm.generate_structured` nor `repo.update` is called, and `[]` is returned. |

### C. Unit — Prompts and template registry
New file: [test_prompts.py](test_prompts.py).

| # | Test | What it validates |
|---|------|-------------------|
| C1 | `test_templates_registry_contains_acceptance_criteria_key` | `prompts.TEMPLATES["acceptance_criteria"] == "acceptance_criteria_prompt.md"` ([prompts/__init__.py:12-14](../../../src/features/user_story/prompts/__init__.py#L12-L14)). |
| C2 | `test_render_acceptance_criteria_includes_user_story_text` | `prompts.render(prompts.TEMPLATES["acceptance_criteria"], user_story="As a user...")` produces a non-empty string containing `"As a user..."`. |
| C3 | `test_render_with_optional_context_includes_task` | Render with `task="FPGA design"` and verify the optional context expands in the template. (Confirms compatibility with the handler's `**(context or {})`.) |

### D. Unit — Pydantic `AcceptanceCriteria`
New file: [test_structured_output.py](test_structured_output.py).

| # | Test | What it validates |
|---|------|-------------------|
| D1 | `test_valid_acceptance_criteria_instantiation` | `AcceptanceCriteria(user_story="us", criteria=["c1", "c2"])` is built correctly and exposes both fields. |
| D2 | `test_missing_required_fields_raises_validation_error` | Missing `user_story` or `criteria` → `pydantic.ValidationError`. |
| D3 | `test_criteria_must_be_list_of_strings` | `criteria=[1, 2]` or `criteria="single"` raise `ValidationError`. |

---

## Files to create / modify

- **Modify**: [test_post_user_story.py](test_post_user_story.py) — add A1–A6. Some cases (A2, A3, A4, A5, A6) need local mock overrides; either introduce parametrizable fixtures in [tests/conftest.py](../../conftest.py) (preferred: a `make_client(llm=..., repo=...)` factory), or do ad-hoc overrides inside each test.
- **Create**: [test_generate_acceptance_criteria.py](test_generate_acceptance_criteria.py) — B1–B7.
- **Create**: [test_prompts.py](test_prompts.py) — C1–C3.
- **Create**: [test_structured_output.py](test_structured_output.py) — D1–D3.

## Reuse to leverage

- `MockLLM`, `MockLLMFactory`, `MockUserStoryRepository`, `_mock_auth` and the `client` fixture already in [tests/conftest.py](../../conftest.py).
- The `KioRequest` / `KioResponse` envelope convention (`"payload"` key in requests, `"data"` key in responses) used by [test_post_requirements.py](../requirement/test_post_requirements.py) and the existing user-story test.
- `pytest-asyncio` (see project dev dependencies) for the `async` unit tests of the handler.

## Decisions made

- **Scope**: all four sections A + B + C + D are implemented.
- **Parametrizable mocks**: [tests/conftest.py](../../conftest.py) is refactored to expose a `make_client(llm=..., repo=...)` factory so each test can inject its own doubles. The current `client` fixture is kept as a wrapper around the factory with the existing defaults (so neither the existing tests nor the `requirement` tests break).
- **A4/B5 (skip when `repo.update` returns `None`)**: the current code silently swallows it with a `continue` marked as a TODO ([handlers/generate_stories.py:45-47](../../../src/features/user_story/handlers/generate_stories.py#L45-L47)). The tests **document the current behaviour**. When the TODO is resolved these tests will need to be updated.

## Verification

```bash
# Run only the user_story tests
uv run pytest tests/features/user_story/ -v

# Full smoke run
uv run pytest -v
```

Success criteria:
- All new tests pass.
- A quick mutation (changing `criteria=[]` to `criteria=None` in the handler) should break at least A5/B3.
- Removing the `handle_acceptance_criteria` call from the controller should break A1, A2, A3.

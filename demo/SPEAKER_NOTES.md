# KIO3 demo · speaker notes

About 9 minutes. Each slide changes only when you press Enter, so talk at your
own pace; slow steps run in the background while you speak.

**1 · Toolbox** (1 min)
KIO3 is a service that turns natural-language material into requirements
artefacts. Its capabilities are *tools*: plain functions marked with
`@kiotool` inside each feature folder, discovered when the service starts.
This table is exactly what the planner is told. Adding a capability, for
example a partner's generator, means adding one tool; nothing else changes.

**2 · Input** (1 min)
Our input is a short brief from one of the project use cases: an HLS
vector-addition component for Xilinx FPGAs, in four paragraphs. The whole
integration is this one request: an instruction in plain English plus the text.
No workflow is hard-coded by the caller.

**3 · Planning** (1 min)
Pressing Enter sends the request. First, a planner model reads the instruction
and the tool descriptions and answers with a sequence of tools. Its answer is
type-checked: it must be a list of names from the registry, so it cannot invent
a tool. Point at the plan: stories, then acceptance criteria, evaluation,
functional and performance requirements. Execution has already started.

**4 · Live execution** (1–2 min, until "completed")
- *Plan* (left): the tools run in order; the numbers are LLM calls and seconds
  per tool. The line under the running tool shows what it reads and writes.
- *Session* (right): the agent's working memory. Each tool reads what earlier
  tools wrote: requirements are derived from the text *and* the stories.
- *LLM calls*: the smaller model does the work; many calls run in parallel.
- *Evaluation matrix*: for every paragraph of the brief and every generated
  story, a separate LLM judgement: does this paragraph justify this story?
  Full rows mean the brief is covered; full columns mean no invented stories.

Enter is ignored until the run completes (the footer says so).

**5 · User stories** · every story is stored in the database with an id, so
later steps and other tools can refer to it.

**6 · Acceptance criteria** · Given/When/Then criteria per story, generated in
the context of the original brief.

**7 · Quality evaluation** · Coverage: share of the brief's paragraphs backed
by at least one story. Correctness: share of stories backed by the brief. The
bars are the Quality User Story (QUS) criteria (well-formed, atomic,
unambiguous, …): a built-in quality check, not just generation.

**8 · Functional requirements** · Each requirement follows a structured
template (goal, stakeholders, trigger, pre/postconditions, inputs, outputs),
so other tools can consume it without parsing prose.

**9 · Performance requirements** · Performance NFRs in the ISO/IEC 25010 sense,
each asked to state a target value, the conditions and how to verify it. The box
at the bottom is the model's own rationale, captured from the trace.

**10 · Your own stories** (starts a new request)
Same endpoint, different instruction: we send four stories written by people.
Two are fine; H3 and H4 are deliberately poor (several needs in one, vague).
Ask the audience which ones they would reject.

**11 · Evaluating your stories** · The planner chose a single tool, evaluation,
because that is all that was asked. The table shows which QUS criteria each
story fails; the flawed ones should score lower. (It is an LLM judgement:
if one result surprises you, say so; that is what the evaluation is for.)

**12 · Out of scope** · An unrelated request. The planner answers with the
fallback tool and nothing runs: it declines rather than improvising.

**13 · Ask the planner** (optional, 1 min)
Take a request from the room, type it, press Enter: the plan appears in a few
seconds. Only the planner runs, nothing is generated or stored. Suggestions are
on screen. Empty Enter continues.

**14 · Wrap-up** · One endpoint; a planner constrained to registered tools;
every step observable; extensible by adding tools.

## If something goes wrong

- A red *The request failed* box: keep going, or quit (`q`) and run
  `uv run python -m demo --replay`, which shows the rehearsal recording.
- The show looks cut at the bottom: the window is too small; enlarge it or
  reduce the font size (at least 100×30 characters).
- Results differ from the rehearsal: that is expected with LLMs; the flow is
  the same.

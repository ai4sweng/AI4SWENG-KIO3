# KIO3 demo · speaker notes

About 8–10 minutes. Each slide changes only when you press Enter, so talk at
your own pace; requests run in the background while you speak. The same
structure repeats for every example: **request → running → output**.

## Intro

**What POST /agent/ can do** (1 min)
KIO3 is a service that turns natural-language material into requirements
artefacts. Its capabilities are *tools*: plain functions marked with
`@kiotool` inside each feature folder, discovered when the service starts.
This table is exactly what the planner is told. Adding a capability means
adding one tool; nothing else changes.

**How a request is handled** (1 min)
A request is an instruction in plain English, plus optional input. First a
planner model reads the instruction and the tool descriptions and answers with
an ordered list of tools. Its answer is type-checked: only names from the
registry are accepted, so it cannot invent a tool. Then the tools run in turn,
sharing a session (the agent's working memory), and their outputs come back in
one response.

## The examples

On every **request** slide, point out that this JSON is the whole request: no
workflow is specified by the caller, only what is wanted.

On every **Running** slide:
- *Plan* (left): the tools the planner chose, in order; the numbers are LLM
  calls and seconds per tool. The line under the running tool shows what it
  reads from and writes to the session.
- *Session* (right): the working memory. Later tools read what earlier ones
  wrote.
- *LLM calls*: the tools use a smaller model; many calls run in parallel.

Enter is ignored until the request completes (the footer says so). Output
slides appear only for the outputs the response actually contains.

**1 · Write user stories**
A one-line instruction and a short text. Note which tools the planner chose:
besides the stories it may add acceptance criteria, because the tool
descriptions say so by default. The output: stories stored with ids, then
Given/When/Then acceptance criteria per story.

**2 · Only the performance requirements**
The planner picks a single tool. The output keeps only measurable performance
requirements (ISO/IEC 25010 performance efficiency), each with a target and a
way to verify it. The box at the bottom is the model's rationale, captured
from the trace.

**3 · Check existing user stories**
This time we send four stories written by people; S3 and S4 are deliberately
poor (several needs in one, vague). Ask the audience which ones they would
reject. The planner runs only the evaluation. The table shows which Quality
User Story (QUS) criteria each story fails; the matrix shows which paragraph of
the text justifies which story. (It is an LLM judgement: if a verdict
surprises you, say so; that is what the evaluation is for.)

**4 · The full chain**
One instruction, five tools. On the Running slide, wait for the evaluation
matrix: for every paragraph of the text and every generated story, a separate
LLM call decides whether the paragraph justifies the story. Full rows mean the
text is covered; full columns mean no invented stories. The outputs follow:
stories, acceptance criteria, quality evaluation, functional requirements in a
structured template (goal, stakeholders, trigger, pre/postconditions, inputs,
outputs), performance requirements.

**5 · Outside KIO3's scope**
An unrelated request. The planner answers with the fallback tool and nothing
runs: it declines rather than improvising.

## Try it · Ask the planner (optional, 1 min)

Take a request from the room, type it, press Enter: the plan appears in a few
seconds. Only the planner runs, nothing is generated or stored. Suggestions are
on screen. Empty Enter continues.

## Wrap-up

One endpoint; a planner constrained to registered tools; every step
observable; extensible by adding tools.

## If something goes wrong

- A red *The request failed* box: keep going, or quit (`q`) and run
  `uv run python -m demo --replay`, which shows the rehearsal recording.
- The show looks cut at the bottom: the window is too small; enlarge it or
  reduce the font size (at least 100×30 characters).
- Results differ from the rehearsal: that is expected with LLMs; the flow is
  the same.

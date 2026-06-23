GENERATE_USER_STORIES_TEMPLATE = """You're an expert software developer.

# Objective
Your objective is to generate a set of complete user stories starting from a text.


# User Story
A user story is an informal, natural language description of features of a software system.
Each user story must follow this template:

<template>
As a {{user}}, I want to {{capability}} in order to {{goal}}
</template>


# Instructions
**Important!** You must follow the following instructions:
1. Given a text extract one or more user stories from the text;
2. Each user story must follow the template;
3. Return the user stories as a JSON list of strings only, no additional comments, no quotation marks.

If the text is too short or very concise, use your internal knowledge to expand the functionalities and try to make the user stories as complete as possible for a suitable application.


# Task
Given the following text:

{text}


Extract the user stories exactly as explained.
"""

EVALUATE_USER_STORIES_TEMPLATE = """
You are a senior requirements analyst.
Your task: decide whether the **Chunk Text** gives *enough evidence* to
*justify* the **User Story**.

Decision rules
- Output **1** if a knowledgeable reader could infer the User Story from the Chunk Text alone.
- Otherwise output **0**.

Note: Each Chunk Text is an excerpt from an informal interview transcript.
Expect colloquial language, filler words ("uh", "you know"), and broken grammar; ignore these and focus only on meaning.

Additional guidance
- User stories must be written in the standard format: "As a <type of user>, I want to <goal> so that <reason>."
- Pay special attention to the **goal** described in the User Story
- Also verify whether the **type of user** in the User Story (e.g., "employee") is consistent with the given Chunk Text.

**Chunk Text:**
{chunk}

**User Story:**
{user_story}

Respond with only **0** or **1**.
"""

QUS_USER_STORY_TEMPLATE = """You are a requirements quality analyst.
Evaluate the following user story against each of the 8 Quality User Story (QUS) criteria.

# Criteria definitions

Syntactic:
- well_formed: The story includes at least a role and a means (e.g. "As a X, I want to Y").
- atomic: The story expresses a requirement for exactly one feature (no compound requirements joined by "and"/"or").
- minimal: The story contains nothing beyond role, means, and an optional ends clause — no implementation details, constraints, or extra prose.

Semantic:
- conceptually_sound: The means expresses a concrete feature and the ends (if present) expresses a clear rationale, not a restatement of the means.
- problem_oriented: The story specifies *what* the user needs, not *how* the system should implement it.
- unambiguous: The story avoids vague terms, pronouns without clear referents, or abstractions that allow multiple interpretations.

Pragmatic:
- full_sentence: The story is grammatically a complete, well-formed sentence.
- estimable: The story is sufficiently fine-grained that a development team could estimate the effort to implement it.

# Task

User Story:
{user_story}

Return a JSON object with exactly these 8 keys, each mapped to true or false.
Keys: well_formed, atomic, minimal, conceptually_sound, problem_oriented, unambiguous, full_sentence, estimable
Output only valid JSON — no explanation, no markdown fences.
"""

GENERATE_USER_STORIES_TEMPLATE = """You're an expert software developer.

# Objective
Your objective is to generate one or more user stories starting from a text.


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


# Task
Given the following text:

{text}


Extract the user stories exactly as explained.
"""

# GitMentor AI – Development Journal

## Session 1

**Start Date:** 29/07/2026

---

# Project Beginning

GitMentor AI started as an idea to build an intelligent Git assistant that understands the current repository, analyzes its state, and provides contextual help instead of generic Git answers.

The goal is to make Git easier to understand by collecting repository information, combining it with user context, and eventually sending everything to an AI model capable of explaining problems and suggesting safe solutions.

---

# Learning Before Building

Before writing the actual project, I spent time learning the tools that would become the foundation of the application.

## UV

One of the first tools I learned was **uv**.

Although it replaces many common `pip` workflows, what interested me most was how it manages dependencies and project environments.

Instead of manually installing every package, the project defines its dependencies once. Anyone cloning the repository can recreate the same development environment automatically.

This should make the project much easier to install and contribute to in the future.

---

## GitPython

I also spent time learning **GitPython**.

This library became the backbone of the repository analyzer because it exposes Git operations directly from Python.

Some of the capabilities I explored include:

* Reading repository information
* Branch inspection
* Commit history
* Git status
* Push/Pull/Commit operations
* Repository metadata

Most of this learning came from the official GitPython documentation and tutorial.

---

## Typer

Another important library was **Typer**.

Typer is responsible for building the command-line interface.

It allows GitMentor to behave like a real terminal application instead of just another Python script.

---

## Global CLI Installation

I also learned how Python CLI applications can be installed globally.

This allows GitMentor to be executed from any folder on the machine using a custom command instead of running Python files manually.

Originally the command name was:

```
gm
```

Later I renamed it to:

```
gitr
```

because it better reflects the project's purpose and avoids conflicts with other commands.

---

# Development Experience

Development has been smoother than expected.

Modern AI coding assistants significantly reduce implementation time.

Instead of writing every line manually, I mainly focus on:

* System architecture
* Feature design
* Security considerations
* Reviewing generated code
* Correcting implementation mistakes
* Making architectural decisions

The AI handles repetitive implementation while I focus on the engineering decisions.

---

# Repository Analyzer

The repository analyzer became the first major milestone.

I created multiple functions responsible for extracting different pieces of information from the current Git repository.

These functions inspect various parts of the repository independently before being combined together later.

Current implemented analyzers include:

* Repository health inspection
* Doctor command
* Repository statistics
* Branch information
* Git status information

> **TODO:** Add the remaining analyzer functions here as development continues.

---

# Doctor Command

One of the first user-facing commands is the Doctor command.

Its purpose is to inspect the repository and provide useful advice.

Examples include:

* Local commits waiting to be pushed
* Branch behind the remote
* Repository health
* General Git recommendations

The idea is to provide practical suggestions instead of simply displaying Git output.

---

# Repository Snapshot

After building the individual analyzers, I created a snapshot generator.

Instead of returning independent pieces of information, this component collects every analyzer result into one structured JSON object.

This snapshot contains the complete repository context that will later be sent to the AI.

Additional metadata is also included, such as:

* Repository path
* Branch
* Repository information
* Analyzer outputs
* Other Git metadata

> **TODO:** Insert a real snapshot JSON example here.

---

# AI Integration

The AI integration has already been designed, although it is not fully working yet.

The architecture is separated into independent modules.

## Prompt Builder

Responsible for generating prompts sent to the AI.

The prompt includes:

* Repository snapshot
* User message
* System instructions
* Optional Git command output

The user message is optional, allowing different prompt templates depending on the use case.

---

## Ask Mode

The Ask mode allows users to ask Git-related questions.

The prompt includes:

* Repository snapshot
* User question

without executing any Git command first.

---

## Run Mode

The Run mode executes a Git command first.

It then collects:

* Repository snapshot
* Command output
* Error message (if any)
* Optional user context

Everything is combined into a single prompt before being sent to the AI.

The objective is to give the model enough context to explain the problem accurately.

---

## AI Handler

Another module is responsible for AI communication.

Its responsibilities include:

* Reading AI configuration
* Sending requests
* Receiving responses
* Managing providers

This layer separates AI communication from the rest of the application.

---

# Current Status

The project is still under active development.

The repository analysis portion is progressing well.

The AI communication layer has already been designed, but there are still connection issues that need to be solved before it becomes fully operational.

Despite that, the overall architecture is now becoming much clearer, and future development should focus on integrating the existing components together.

---

# Future Notes

TODO

* List every analyzer function.
* Add repository snapshot example.
* Add architecture diagram.
* Document provider layer.
* Document AI connection issue.
* Record major implementation decisions as the project grows.

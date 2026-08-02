# GitMentor AI – Development Journal: Session 1

**Start Date:** 29/07/2026

## 1. Project Beginning

GitMentor AI started as an idea to build an intelligent Git assistant that understands the current repository, analyzes its state, and provides contextual help instead of generic Git answers.

The goal is to make Git easier to understand by collecting repository information, combining it with user context, and eventually sending everything to an AI model capable of explaining problems and suggesting safe solutions.

---

## 2. Learning Before Building

Before writing the actual project, I spent time learning the tools that would become the foundation of the application.

### UV
One of the first tools I learned was `uv`. Although it replaces many common `pip` workflows, what interested me most was how it manages dependencies and project environments. Instead of manually installing every package, the project defines its dependencies once. Anyone cloning the repository can recreate the same development environment automatically, making the project much easier to install and contribute to in the future.

### GitPython
I also spent time learning `GitPython`. This library became the backbone of the repository analyzer because it exposes Git operations directly from Python. Some of the capabilities I explored include:
* Reading repository information
* Branch inspection
* Commit history
* Git status
* Push/Pull/Commit operations
* Repository metadata

*Most of this learning came from the official GitPython documentation and tutorial.*

### Typer
Another important library was `Typer`, which is responsible for building the command-line interface. It allows GitMentor to behave like a real terminal application instead of just another Python script.

### Global CLI Installation
I also learned how Python CLI applications can be installed globally. This allows GitMentor to be executed from any folder on the machine using a custom command instead of running Python files manually. Originally the command name was `gm`, but I later renamed it to `gitr` because it better reflects the project's purpose and avoids conflicts with other commands.

---

## 3. Development Experience

Development has been smoother than expected. Modern AI coding assistants significantly reduce implementation time. Instead of writing every line manually, I mainly focus on:
* System architecture
* Feature design
* Security considerations
* Reviewing generated code
* Correcting implementation mistakes
* Making architectural decisions

The AI handles repetitive implementation while I focus on the engineering decisions.

---

## 4. Repository Analyzer

The repository analyzer became the first major milestone. I created multiple functions responsible for extracting different pieces of information from the current Git repository. These functions inspect various parts of the repository independently before being combined together later.

### Current Implemented Analyzers:
1. Repository health inspection
2. Doctor command
3. Repository statistics
4. Branch information
5. Git status information

> **TODO:** Add the remaining analyzer functions here as development continues.

### Doctor Command
One of the first user-facing commands is the **Doctor** command. Its purpose is to inspect the repository and provide useful advice. Examples include:
* Local commits waiting to be pushed
* Branch behind the remote
* Repository health
* General Git recommendations

The idea is to provide practical suggestions instead of simply displaying raw Git output.

### Repository Snapshot
After building the individual analyzers, I created a snapshot generator. Instead of returning independent pieces of information, this component collects every analyzer result into one structured JSON object. 

This snapshot contains the complete repository context that will later be sent to the AI. Additional metadata is also included, such as:
* Repository path
* Branch
* Repository information
* Analyzer outputs
* Other Git metadata

> **TODO:** Insert a real snapshot JSON example here.

---

## 5. AI Integration

The AI integration has already been designed, although it is not fully working yet. The architecture is separated into independent modules:

### Prompt Builder
Responsible for generating prompts sent to the AI. The prompt includes:
* Repository snapshot
* User message
* System instructions
* Optional Git command output

*The user message is optional, allowing different prompt templates depending on the use case.*

### Ask Mode
The **Ask** mode allows users to ask Git-related questions. The prompt includes:
* Repository snapshot
* User question

*(Without executing any Git command first)*

### Run Mode
The **Run** mode executes a Git command first. It then collects:
* Repository snapshot
* Command output
* Error message (if any)
* Optional user context

Everything is combined into a single prompt before being sent to the AI. The objective is to give the model enough context to explain the problem accurately.

### AI Handler
Another module is responsible for AI communication. Its responsibilities include:
* Reading AI configuration
* Sending requests
* Receiving responses
* Managing providers

This layer separates AI communication from the rest of the application.

---

## 6. Current Status

The project is still under active development. The repository analysis portion is progressing well, and the AI communication layer has been significantly advanced.

Today, I completed the **AI configuration and connection workflow**.

### AI Configuration Wizard
A new interactive configuration wizard now allows users to:
1. Select an AI provider
2. Automatically fetch available models
3. Choose a model interactively
4. Enter API credentials when required
5. Verify the connection before saving the configuration
6. Save the configuration only after a successful verification

The connection workflow has been successfully tested with:
* **OpenRouter** (cloud provider)
* **LM Studio** (local provider)

Both providers successfully return a valid connection during verification.

At this stage, the application can communicate with providers well enough to validate credentials and endpoints. Actual prompt requests and AI-generated responses have not yet been integrated. The next step is implementing request/response handling through the provider abstraction.

Despite that, the overall architecture is now becoming much clearer, and future development should focus on integrating the existing components together.

---

## 7. Future Notes & TODOs

- [ ] List every analyzer function.
- [ ] Add repository snapshot example.
- [ ] Add architecture diagram.
- [ ] Document provider layer.
- [ ] Document completed AI connection verification.
- [ ] Implement prompt request/response pipeline.
- [ ] Test AI responses with repository snapshots.
- [ ] Record major implementation decisions as the project grows.
# Agent Engineering Notes (researched 2026-12-18)

Background for AI coding assistants and for Steven: how agents and agent harnesses are being built as of late 2026, and how that applies to ExamGen and future projects. Summarized from the sources listed at the bottom.

## Key terms
- **Agent:** a model running in a loop: it decides on an action, calls a tool, reads the result, and repeats until the task is done.
- **Harness:** everything around the model: the loop, the tools, the sandbox, instruction files (AGENTS.md / CLAUDE.md), skills, hooks and middleware, context management, and logging and traces. "Agent = model + harness."
- **Harness engineering:** treating that scaffolding as real engineering and tightening it every time the agent fails. This is the defining agent discipline of 2026. LangChain moved a coding agent from 52.8% to 66.5% on Terminal Bench 2.0 by changing only the harness, with the model held fixed.
- **MCP (Model Context Protocol):** the open standard for connecting agents to tools and data. Now governed by the Agentic AI Foundation (Linux Foundation). The 2026-07-28 spec added a stateless core, header-based routing, authorization hardening and an extensions framework.

## Landscape
- **Claude Agent SDK** (`pip install claude-agent-sdk`): built on the Claude Code harness. Best suited to coding, repo work, shell, subagents, hooks and long-running tasks.
- **OpenAI Agents SDK** (`pip install openai-agents`): April 2026 release added Sandbox Agents and a model-native harness. Compact Python orchestration.
- **Google ADK:** explicit, deterministic workflow graphs.
- The SDKs have converged: AGENTS.md ↔ CLAUDE.md, Skills ↔ Skills, shell tool ↔ Bash, apply-patch ↔ Edit. All of them support MCP.

## Principles
1. **Mostly normal code, with the LLM at a few deliberate points.** Use an open-ended agent loop only where the tool order is unpredictable. Fixed sequences should be plain workflows.
2. **Few, focused, well-described tools.** Overlapping tools hurt performance.
3. **Self-verification.** Use a plan → build → verify → fix loop. Run a check against the spec before the agent finishes. Detect "doom loops" (the same file edited N times) and force a rethink. Warn the agent about its time budget so it leaves room to verify.
4. **Separate generation from evaluation.** Agree on what "done" means before work starts.
5. **Turn every failure into a rule.** Keep AGENTS.md short: every line should trace to a real past failure or a hard constraint. Remove rules once a stronger model makes them unnecessary.
6. **Enforce with hooks.** Run tests, lint and typecheck automatically. Stay silent on success so failures stand out.
7. **Manage context.** Save large tool outputs to files instead of the prompt. Load skills only when needed. Compact long sessions.
8. **Observability.** Log every model call, tool call, cost and latency, then study the traces to decide what to change in the harness.
9. **Security.** MCP tool descriptions go straight into the model's context ("tool poisoning"). Only connect trusted servers. Sandboxes get least privilege: no network, limits on time and memory.
10. **Start with one agent.** Split into more agents only when one becomes unwieldy. No "master agent."

## How this applies to ExamGen
ExamGen's core pipeline (Tasks 1–10) stays a **deterministic workflow**. Its generate → sandbox-verify → regenerate-once loop already applies principles 3 and 4. Two optional agentic additions (proposed, not yet in the plan; ask Steven before starting either):

- **Task 6b: Agentic question writer.** Give the LLM one tool, `run_code(language, source, stdin) -> {stdout, stderr, exit_code, timed_out}`, backed by `verify.py`'s sandbox. Allow at most 6 tool calls per question. The model drafts a question, tests its own answer, fixes it, and then submits. The existing verify step still runs afterward as the independent check. Write the loop by hand (about 100 lines: call the model → run the requested tool → append the result → repeat until it submits or hits the limit) so the harness is visibly Steven's own work. Log every step to `data/traces/`. Compare one-shot vs agentic with `scripts/eval.py` and report the verified % and cost per question for each.
- **Task 11: ExamGen as an MCP server.** Expose `generate_exam(course_id, topic_ids, num_questions)` and `grade_exam(exam_id, answers)` through the official MCP Python SDK, so Claude, ChatGPT or VS Code agents can call ExamGen directly.

## How to use agents while building
- Follow the plan's test-first loop. It is the plan → build → verify → fix pattern.
- Run `pytest` after each change (set it as a hook if the assistant supports hooks).
- When the assistant makes a repeated mistake, add a one-line rule to AGENTS.md describing that failure.

## Learning path for future projects
1. Build a minimal agent loop from scratch once (ReAct-style: reason → act with a tool → observe).
2. Then adopt one SDK: Claude Agent SDK for coding-style agents, or OpenAI Agents SDK for orchestration.
3. Football tracker (next project): mostly a computer-vision pipeline, not an agent. An optional later layer is an LLM agent that reads the tracking data and writes play summaries.

## Sources
- Addy Osmani, "Agent Harness Engineering" (Apr 2026): https://addyosmani.com/blog/agent-harness-engineering/
- LangChain, "Improving Deep Agents with harness engineering" (Feb 2026): https://langchain.com/blog/improving-deep-agents-with-harness-engineering
- OpenAI, "The next evolution of the Agents SDK" (Apr 2026): https://openai.com/index/the-next-evolution-of-the-agents-sdk/
- DataCamp, "Agent Harness Engineering Guide" (Sep 2026): https://www.datacamp.com/tutorial/agent-harness-engineering
- MCP blog (2026 roadmap, 2026-07-28 spec): https://blog.modelcontextprotocol.io/
- SerpApi, "The state of MCP in H1 2026": https://serpapi.com/blog/the-state-of-mcp-everything-that-changed-in-h1-2026/
- Mastra, "How to build AI agents" (Jun 2026): https://mastra.ai/articles/how-to-build-ai-agents
- DigitalOcean, "A Simple Guide to Building AI Agents Correctly" (Feb 2026): https://www.digitalocean.com/community/tutorials/build-ai-agents-the-right-way

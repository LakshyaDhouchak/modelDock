# Introduction

## What ModelDock is

Running models locally usually means juggling several tools: a runtime such as Ollama or vLLM,
`nvidia-smi` in one terminal, `htop` in another, and your own scripts that occasionally run out of
GPU memory. ModelDock puts those into one place.

It is a **Python library** (`pip install modeldock-control`) that also serves a **web dashboard**
on your own machine. You can use either, or both:

- **The dashboard** shows live and historical resource use, every model your runtimes report,
  every workload, analytics, and the memory limits in force.
- **The SDK** lets your Python code wrap its jobs so ModelDock can queue them, keep them inside
  memory budgets, let you cancel them, and record how they went.

## Who it is for

- Developers building on local models who want to see what their code costs in RAM and VRAM.
- Anyone running evaluations or batch jobs who has crashed a machine by starting one job too many.
- People with several runtimes installed who want one inventory of what is downloaded and loaded.

## Principles

These are product rules, not aspirations. The code and tests enforce them.

### 1. Local first

ModelDock listens on `127.0.0.1` (or `localhost`) only; the configuration rejects anything else.
There are no accounts, no login, no telemetry, no update checks and no cloud service. The only
network traffic it creates is to the runtime addresses on your machine.

### 2. Honest data

A value is displayed only if it was measured. If NVML is missing, GPU use reads "Unavailable:
NVML Shared Library Not Found", not `0%`. If a runtime cannot unload models, the button is not
offered and the inspector explains why.

### 3. Three kinds of workload, and only one is controllable

| Kind | What it is | What ModelDock can do |
|---|---|---|
| **Managed** | Work your code wraps with `dock.workload(...)` | Queue, limit, cancel, record |
| **External** | Activity ModelDock *sees* in a runtime: its API reports requests in flight, or the runtime process is busy | Show it, with whatever was measured |
| **Unknown** | A process holding significant GPU memory that ModelDock cannot attribute to a runtime | Show it |

ModelDock never claims control it does not have. External and unknown workloads have no Cancel
button.

### 4. No silent action

ModelDock never kills a process, never unloads a model, and never stops a runtime on its own.
Unloading a model always requires you to ask (and to confirm, in the dashboard).

### 5. Nothing sensitive is captured by default

Prompts and responses are not stored. They are only kept if you switch on content capture **and**
your code passes text to `session.record_content(...)`. Failed workloads store the exception
*type*, never its message, because messages can contain prompt text.

## What ModelDock is not

- **Not a model server.** It talks to runtimes; it does not run models itself (Transformers models
  stay in your own process).
- **Not a remote management plane.** One machine, one user. Use an SSH tunnel to reach it from
  elsewhere.
- **Not a process manager.** It observes processes it did not start and never terminates them.
- **Not a benchmark tool.** It records what your workloads report; it does not generate load.

## Key terms

| Term | Meaning |
|---|---|
| Runtime | A program that serves models: Ollama, llama.cpp, LM Studio, vLLM, or Transformers |
| Adapter | ModelDock's connector for one runtime. It declares what that runtime really supports. |
| Workload | One unit of work, such as an evaluation run or a single request |
| Admission | The check made before a managed workload starts: allow, queue or reject |
| Resource policy | Your limits: concurrency, queue length, RAM and VRAM budgets |
| Data directory | Where ModelDock stores its database and settings. Default `~/.modeldock`. |

Next: [Installation](installation.md).

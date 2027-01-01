# CodeHive 🐝

[![CI](https://github.com/Abdullah-uz007/codehive/actions/workflows/ci.yml/badge.svg)](https://github.com/Abdullah-uz007/codehive/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12+-blue?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)

Describe a small Python project in plain words. Five AI agents plan and write it, CodeHive runs it in
a locked-down container, and a fixer agent repairs it when it breaks.

It also comes with a benchmark that asks an uncomfortable question: **do five agents write better
programs than one good prompt?**

## How it works

```mermaid
flowchart LR
    R[Your request] --> P[Planner] --> S[Researcher] --> A[Architect] --> C[Coder]
    R -. "one-prompt mode" .-> C
    C --> X{"Run in the<br/>Docker sandbox"}
    X -- works --> D[Project folder]
    X -- "error or timeout" --> F[Fixer]
    F -- "changed files,<br/>up to 3 attempts" --> X
```

- Every agent sees your original request, so details don't get lost on the way to the coder.
- The coder also gives an example of how to run the program. That example is what gets checked.
- The fixer returns only the files it changed. The rest of the project stays as it was.
- Each run creates a folder in `generated_projects/`. `generated_code/` is a copy of the latest one.

| Project type | Passes the check when |
|---|---|
| CLI tool, machine learning script, general project | the example run ends with exit code 0 within 10 seconds |
| Flask API | the server answers on port 5000 without a server error |
| Streamlit app | the page loads without an exception |

## Run it

You need Python 3.12 or later, [Docker](https://docs.docker.com/get-docker/) and an OpenAI API key.

```bash
git clone https://github.com/Abdullah-uz007/codehive.git
cd codehive
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker build -t codehive-sandbox sandbox
cp .env.example .env             # then add your OPENAI_API_KEY
streamlit run ui.py              # or: python main.py
```

The default model is `gpt-6-luna`. Set `CODEHIVE_MODEL` in `.env` to use another one.

Without Docker, CodeHive still writes the project but marks it as **not checked**. It never runs
generated code directly on your computer.

## The sandbox

Generated code is untrusted, so it runs in a container with:

- no network, and none of your environment variables or API keys
- a read-only system, 64 MB of temporary space, and no folder of your computer attached: it gets a copy
  of the project's files
- 512 MB of memory, one CPU, 128 processes and a time limit
- an ordinary user without extra privileges

Projects can use the standard library and the packages in
[`sandbox/requirements.txt`](sandbox/requirements.txt). Nothing is installed at run time, so a package
name that the model made up can't bring in someone else's code.

## Benchmark

There are 40 small command-line tasks: [10 for tuning](benchmark/dev.toml) and
[30 held out](benchmark/test.toml) for the final measurement. Hidden tests run each program and compare
its output and exit code with fixed answers, so no model judges another model's work. A task only
counts as solved when all its tests pass, and the fixer never sees them.

Each program is graded twice, as first written and after the fix loop, which shows what the fixer adds.

### Results

**Not measured yet.** This table will be filled from a saved run on the 30 held-out tasks.

| Version | Tasks solved | 95% interval | Hidden cases passed | Cost per task | Time per task |
|---|--:|--:|--:|--:|--:|
| One prompt | | | | | |
| One prompt + fixer | | | | | |
| Five agents, fixer off | | | | | |
| Five agents | | | | | |

### Run it yourself

```bash
python -m benchmark.run --verify                # check the tasks, free
python -m benchmark.run --split dev --limit 2   # a quick try
python -m benchmark.run --split dev             # all tuning tasks
python -m benchmark.run --split test --runs 3   # the final measurement
```

Everything except `--verify` uses your OpenAI credit and stops at about $1 unless you change
`--max-cost`. Each run saves its table, every generated program and every fix attempt in
`benchmark/results/`. Runs with `--limit` are marked as trials, and Git ignores them.

## Where it falls short

- **"Passed" means it ran, not that it is right.** The check uses an example the coder chose itself. A
  program can pass it and still give wrong answers. The benchmark exists to measure that gap.
- **The benchmark covers small command-line programs only.** It says nothing about Flask, Streamlit or
  machine learning projects, or about anything bigger.
- **The tasks were drafted with AI help**, together with their expected answers and reference
  solutions. Agreement between the two catches slips, but not a shared misreading of a task.
- **30 tasks is a small test.** Differences of a few tasks can be luck, which is why the table has
  intervals.
- **A container is not a perfect wall.** It is enough for mistakes in generated code, not for running
  code from someone who wants to attack you.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -n 4
```

The tests use real containers and prepared model answers, so they need Docker but no API key. They
cover each limit of the sandbox. GitHub runs them on every pull request.

## Project layout

```
agents/           the prompts of the five agents, and one shared model client
orchestration/    the pipeline (controller.py) and the container runner (sandbox.py)
sandbox/          the Docker image that generated projects run in
benchmark/        tasks, hidden tests, reference solutions and the runner
ui.py, main.py    Streamlit and command-line interfaces
```

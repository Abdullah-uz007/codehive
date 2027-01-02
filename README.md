# CodeHive 🐝

[![CI](https://github.com/Abdullah-uz007/codehive/actions/workflows/ci.yml/badge.svg)](https://github.com/Abdullah-uz007/codehive/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12+-blue?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)

Describe a small Python project in plain words. An AI agent writes it, and CodeHive runs it in a locked-down
container. A tester agent checks its answers, and a fixer agent repairs what is wrong. If you like, three more
agents plan the project first.

It also comes with a benchmark that asks an uncomfortable question: **do five agents write better
programs than one good prompt?**

**The answer so far: no.** On 30 hard tasks that the system had never seen, five agents solved 74% and one
prompt solved 73%, and the agents cost 1.5 times as much. What did help is the tester: it raised the solve
rate from 63% to 73% and didn't break a single correct program. [See the results](#results).

## How it works

```mermaid
flowchart LR
    R[Your request] --> C[Coder]
    R -. "five-agent mode" .-> P[Planner] -.-> S[Researcher] -.-> A[Architect] -.-> C
    C --> X{"Run in the<br/>Docker sandbox"}
    X -- "error or timeout" --> F[Fixer]
    X -- "it runs" --> Y{"Run the tests in<br/>the sandbox"}
    R --> T["Tester<br/>(never sees the code)"] --> Y
    Y -- "wrong answers" --> F
    F -- "changed files,<br/>up to 3 attempts" --> X
    Y -- "tests pass" --> D[Project folder]
```

- Every agent sees your original request, so details don't get lost on the way to the coder.
- The coder also gives an example of how to run the program. The first check is whether that example
  runs without an error.
- For command-line tools and general projects, the tester then writes up to 8 tests from your request
  alone. It never sees the program, so it can't copy the program's mistakes.
- The tester can be wrong too. The fixer works out each failed test from your request and may reject
  the test instead of changing the program. A change only stays when more of the other tests pass.
- The fixer returns only the files it changed. The rest of the project stays as it was.
- Each run creates a folder in `generated_projects/`. `generated_code/` is a copy of the latest one.

| Project type | Passes the check when |
|---|---|
| CLI tool, general project | the example run ends with exit code 0 within 10 seconds, and the program passes every test that wasn't rejected |
| Machine learning script | the example run ends with exit code 0 within 10 seconds |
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

One prompt writes the program. On the web page, you can switch to five agents in the sidebar.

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

There are 50 command-line tasks: 20 for tuning, [10 easy](benchmark/dev.toml) and
[10 hard](benchmark/dev-hard.toml), and [30 hard ones held out](benchmark/test.toml) for the final
measurement. Typical ones are a small SQL engine, a seat booking system and a line editor with undo.
Hidden tests run each program and compare its output, exit code and, where it matters, the files it
leaves behind with fixed answers, so no model judges another model's work. A task only counts as
solved when all its hidden tests pass, and no agent ever sees them.

Each program is graded three times: as first written, after the fixer made it run, and after the
tester and the fixer checked its answers. That shows what each step adds.

### Rules for the final measurement

These rules were committed before the run:

1. The agents and the pipeline were finished before the 30 tasks were written, and no model saw the
   tasks before the run.
2. Every version gets every task three times, and the measurement happens once. If something
   interrupts it, only the missing part runs afterwards.
3. All 30 tasks count. If one of them turns out to be faulty, it stays in the table, gets named here,
   and the result without it is added.
4. One prompt with fixer and tests becomes CodeHive's default, unless five agents are clearly better.
   That means the 95% interval of the difference is completely above zero.

One case was missing, so a fifth rule was added after 130 of the 180 programs:

5. If the model never finishes an answer, the program counts as not solved. This happened on
   `tennis-score` with one prompt: while writing the example input for its program, the model got stuck
   on one letter and repeated it until the time limit of two minutes, four times in a row, in the first
   two runs. The benchmark took that for a connection problem and stopped. The third run wasn't tried,
   because each of these requests can cost up to 128,000 tokens. One extra request outside the
   measurement showed the cause. CodeHive itself didn't change during the measurement.

In rule 1, "no model" means the one inside CodeHive. An AI assistant wrote the tasks, as explained in
[Where it falls short](#where-it-falls-short).

### Results

Measured on 2 January 2027 with `gpt-6-luna` (reasoning: low), on the version of commit `44c1d04`: 30 tasks,
three times each, 180 programs. [Every program, test and fix attempt](benchmark/results/2027-01-02-145340-test.json)
is saved.

| Version | Tasks solved | 95% interval | Wrong, but passed its own check | Cost per task | Time per task |
|---|--:|--:|--:|--:|--:|
| One prompt | 56/90 (62%) | 44% to 77% | – | $0.00111 | 16.1 s |
| One prompt + fixer | 57/90 (63%) | 46% to 78% | 30 | $0.00121 | 18.2 s |
| **One prompt + fixer + tests** | **66/90 (73%)** | 56% to 86% | 17 | $0.00261 | 37.5 s |
| Five agents, fixer off | 52/90 (58%) | 40% to 74% | – | $0.00212 | 26.2 s |
| Five agents | 55/90 (61%) | 43% to 76% | 35 | $0.00225 | 28.5 s |
| Five agents + tests | 67/90 (74%) | 57% to 87% | 18 | $0.00386 | 48.8 s |

"Five agents" are the planner, researcher, architect, coder and fixer. The intervals count 30 tasks, not 90
programs, because three tries at one task are not three tasks.

| What is new | Solve rate, in points | 95% interval |
|---|--:|--:|
| Test step, after one prompt + fixer | +10 | +4 to +16 |
| Test step, after five agents | +13 | +7 to +22 |
| Five agents instead of one prompt, both with fixer and tests | +1 | -12 to +13 |

- **Five agents are not clearly better than one prompt.** They solved 67 programs instead of 66. By rule 4, one
  prompt with fixer and tests is the default.
- **The tests help.** They led to the repair of 9 of 30 wrong programs after one prompt and of 12 of 35 after five
  agents, and none of the 112 correct programs got worse. After one prompt, they double the cost and the time. After
  five agents, they add about 70% to both.
- **The fixer alone does little.** After its first round, every wrong program ran without an error, so there was
  nothing left for it to see.
- **The tester is often wrong, and that is fine.** 147 of its 971 tests expected a wrong answer. The fixer rejected
  140 of these, and 11 correct ones too.

### What still fails

Of the 180 programs, 47 were wrong at the end, or never came:

- **35 passed their own tests.** The same model writes the program and the tests, and both can have the same gap. In
  `backup-rotate`, three of six programs print that they delete old backups and delete nothing. The tester only looks
  at what a program prints.
- **Clear sentences get overlooked.** In `page-template`, all six programs print `a,b` instead of `a, b`, although the
  task says that this text keeps its spaces.
- **Rules get made up.** One program in `family-tree` answers only questions that end with a question mark. The task
  has none.
- **One answer never ended**, as described in rule 5. That makes three programs that don't exist. Since the
  measurement, CodeHive cuts an answer off at 12,000 tokens, about three times the longest normal one, and says so.

**Two tasks can be read in two ways** (rule 3). In `config-layers`, "print only the first one" is about errors, and
four of six programs also printed the settings before the error. In `patch-apply`, the description puts a colon
after the name of a command, and two programs expected it in the file. Without both tasks, one prompt solved 63 of
84 (75%) and five agents 65 of 84 (77%), which changes nothing above.

By the tokens that OpenAI reported, the measurement cost $0.57. The endless answers come on top, because OpenAI
reports nothing for an answer that doesn't arrive. It stopped twice and went on with what was missing: after
130 programs because of the endless answer, and after 157 because another program had the results file open.

### Run it yourself

```bash
python -m benchmark.run --verify                # check the tasks, free
python -m benchmark.run --split dev --limit 2   # a quick try
python -m benchmark.run --split dev             # the easy tuning tasks
python -m benchmark.run --split dev-hard        # the hard tuning tasks
python -m benchmark.run --split test --runs 3   # the final measurement
```

Everything except `--verify` uses your OpenAI credit and stops at about $1 unless you change
`--max-cost`. Each run saves its table, every generated program and every fix attempt in
`benchmark/results/`. If a run is interrupted, `--resume FILE` measures only what is missing, and
`--give-up TASK:STRATEGY` counts programs that the model never finishes as not solved. With
`--reuse FILE`, only the test step runs again, on the programs of a saved run. Runs with `--limit` or
`--tasks` are marked as trials, and Git ignores them.

## Where it falls short

- **"Passed" doesn't mean it is right.** The same model writes the program and the tests, so it can
  misread your request the same way twice. The benchmark counts how often that happens.
- **Only what a program prints is tested**, along with its exit code. The tester doesn't check files
  that a program writes, and it skips web apps and machine learning scripts.
- **The benchmark covers small command-line programs only.** It says nothing about Flask, Streamlit or
  machine learning projects, or about anything bigger.
- **An AI assistant wrote the tasks**, their expected answers and the reference solutions. The answers
  were worked out before the solutions ran, and both agree. That catches slips, but not a shared
  misreading, and no person has checked the tasks yet.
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
cover the sandbox's main limits: network, secrets, file access, user, memory, processes, output and time.
GitHub runs them on every pull request.

## Project layout

```
agents/           the prompts of the six agents, and one shared model client
orchestration/    the pipeline (controller.py) and the container runner (sandbox.py)
sandbox/          the Docker image that generated projects run in
benchmark/        tasks, hidden tests, reference solutions and the runner
ui.py, main.py    Streamlit and command-line interfaces
```

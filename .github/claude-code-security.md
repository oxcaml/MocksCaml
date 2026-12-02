# Claude on this repository: security notes

Shared background for the two Claude workflows:

- `.github/workflows/claude.md`: `/claude` in a comment on a pull request, or
  a task started by hand. Claude can build and test, and can hand back commits.
- `.github/workflows/claude-review.md`: a code review when the `claude-review`
  label is applied.

Both are GitHub Agentic Workflows (gh-aw, https://github.github.com/gh-aw/). We
write the `.md` file. `tools/ci/actions/gh-aw-compile.py` generates the
`.lock.yml` file next to it, and GitHub runs the `.lock.yml`. Edit the `.md`,
never the `.lock.yml`, run the script, and commit both. The script runs
`gh aw compile` and then marks, with `# zizmor: ignore[...]` comments, the
zizmor findings in the generated code that we accept. A check in CI
(`gh-aw-lock-files.yml`) fails if the committed files are not what the script
generates.

**What lives where.** This file explains how the setup works. The workflow
files justify each setting next to the line it governs. Keep it that way.

## The rule

No job that runs Claude, or code that Claude wrote, has permission to write to
GitHub.

Claude runs in gh-aw's sandbox with read-only GitHub tools. What it wants to
publish (a comment, a review, commits) it writes down as a request. After
Claude's job has ended, a second model pass checks the requests and the
commits, and then a job that runs only gh-aw's own scripts carries them out.
That job accepts only the kinds and numbers of request that the workflow file
lists under `safe-outputs`.

## The jobs

| Job | What runs in it | Can write |
|---|---|---|
| `pre_activation` | gh-aw's script: is the person allowed to start a run? In `claude.md` also our check of the pull request's branch | nothing |
| `activation` | gh-aw's script: builds the prompt | `claude.md`: a reaction and a status comment on the pull request (`issues: write`, `pull-requests: write`). `claude-review.md`: nothing |
| `agent` | Claude, in the sandbox | nothing. `id-token: write` is only the Anthropic login (below) |
| `detection` | a second model pass over Claude's requests and commits | nothing |
| `safe_outputs` | gh-aw's script: carries out the requests | `claude.md`: `contents: write`, `issues: write`, `pull-requests: write`. `claude-review.md`: `pull-requests: write` |
| `conclusion` | gh-aw's script: final report | the same as `safe_outputs`. gh-aw has no setting that removes this |

The `permissions:` block of each job in the `.lock.yml` is the authority. Read
it again after every change and every gh-aw upgrade.

## What keeps the write jobs in bounds

- **They run no model and none of Claude's code.** Claude's commits reach
  `safe_outputs` as a git bundle, which is data. Nothing from it is executed.
- **None of Claude's requests to write to GitHub is carried out if the
  detection job flags Claude's output or cannot run**
  (`threat-detection.continue-on-error: false`). gh-aw's own status comment is
  still updated, and the run's summary page and artifacts still show what
  Claude wrote.
- **Commits go to one new branch under `agent/`.** `safe_outputs` forces the
  name (`branch-prefix`).
- **GitHub itself refuses a workflow's token anything else.** Two repository
  rulesets, "Workflow tokens may write only under agent/ (branches)" and
  "Workflow tokens may not write tags", refuse a workflow's token every tag
  and every branch outside `agent/`. People, Dependabot and the merge queue
  are on the rulesets' bypass lists; `github-actions[bot]` is not. Do not add
  it.
- **The workflows use their own token and no other** (the `github-token:`
  lines, and `github-token-for-extra-empty-commit: none`). The rulesets would
  not confine a personal token or a GitHub App's token. gh-aw still reads some
  repository secrets by name: to check them, to redact them from logs, and
  (`GH_AW_DEFAULT_OTLP_...`) to send telemetry about runs to an endpoint. Do
  not create a repository secret whose name starts with `GH_AW_`.
- **Jane Street's internal CI (the `jane` check) never builds the compiler
  from a pull request whose branch is under `agent/`.** So Claude's code does
  not run there until a person has taken it (below), and such a pull request
  cannot merge into `main`, where `jane` is required. The prefix in
  `claude.md` and the one in that CI must change together: ask @jvanburen.
- **Claude can comment on a review but cannot approve one**
  (`allowed-events: [COMMENT]`).
- **A change that touches `.github/`, another top-level dot-directory, or a
  file with a name on gh-aw's list (`AGENTS.md`, `CLAUDE.md`, `README.md`,
  `CODEOWNERS` and others) is refused whole** (`protected-files: blocked`). A
  workflow's token cannot push workflow files in any case. This does not
  cover the build files, such as `flake.nix`, `dune-project` and the
  Makefiles: read those with the rest of the change.
- **GitHub Actions cannot open or approve pull requests here.** That is the
  organization setting "Allow GitHub Actions to create and approve pull
  requests", and it stays off: with it on, anyone with write access could have
  a workflow approve their own pull request. So when Claude has commits,
  `safe_outputs` pushes the branch and opens an issue with a link that opens
  the pull request.

## Upgrading gh-aw

The compiled `.lock.yml` files, the actions they pin and gh-aw's compiler
belong together, so only the compiler changes a `.lock.yml` file. Dependabot
is told to leave those files alone (`exclude-paths` in
`.github/dependabot.yml`).

An upgrade goes like this:

1. Dependabot opens a pull request that moves the pin of
   `github/gh-aw/actions/setup-cli` in `.github/workflows/gh-aw-lock-files.yml`
   to a new gh-aw version.
2. The "gh-aw lock files" check on that pull request compiles the workflows
   with the new version and fails, because the committed files are from the
   old one.
3. A person installs that gh-aw version, runs
   `tools/ci/actions/gh-aw-compile.py` in a checkout of the pull request's
   branch, and pushes the result to it. A workflow cannot do this step: GitHub
   lets no workflow token write workflow files.
4. Before merging, read the diff of the `.lock.yml` files: each job's
   `permissions:` and which token each step uses. If zizmor reports a finding
   in a `.lock.yml` file, read it. Add a pattern for it to the script only if
   we accept that finding.

GitHub can also force an upgrade. At the start of every run, gh-aw fetches a
compatibility list from github/gh-aw-actions and refuses to go on if the gh-aw
version that compiled the workflow is blocked there or older than the minimum.
When that happens, `/claude` and the reviews fail, with that reason in the run,
until the steps above are done. The rest of CI is not affected.

## How to take Claude's commits

- **Claude worked on your pull request.** Open the pull request from the
  `agent/` branch into your branch (the link is in the issue), read it, and
  merge it. The merge is where you take responsibility for the code. Check
  that the pull request goes into your branch and shows only Claude's commits.
- **Otherwise** the pull request goes into `main`, where it cannot merge as it
  is: `jane` does not run for a branch under `agent/`. Check out the commit,
  read the whole change against `main`, and push that same commit to a branch
  of your own. Open your pull request from that branch.

  ```
  git fetch origin main
  git fetch origin agent/NAME
  git checkout --detach FETCH_HEAD
  git diff origin/main...HEAD
  git push origin HEAD:refs/heads/YOUR-BRANCH
  ```

Reading is enough to decide. Do not build an `agent/` branch on a Jane Street
machine before you take it.

## Who can start Claude

Only people with the write, maintain or admin role (`roles:`). gh-aw checks
this in `pre_activation`, before anything from the pull request is checked out
or run. A GitHub App cannot start a run (`bots:` is not set).

Neither workflow runs on a pull request from a fork, as before. Both run on
pull requests from branches under `agent/`, so Claude can be asked to review
or to go on with its own work.

The workflows that these two replaced, `claude.yml` and `claude-review.yml`,
are disabled in the repository's Actions settings. Leave them disabled.
Branches made before they were deleted still carry the files, and for a
label or an inline review comment GitHub takes the workflow file from the pull
request's merge with its base branch, not from `main`.

A run of `claude.md` that is started by hand works on the branch it was
started from and on nothing else. gh-aw's `aw_context` input, which can name
any pull request to check out, must be empty. The branch must not be under
`agent/`: a run started by hand uses the workflow file of its branch, and on
an agent branch Claude chose the commit that file comes from.

## Authentication: Workload Identity Federation

There is no static Anthropic API key. Each run asks GitHub for a short-lived
OIDC token that describes the run, and exchanges it with Anthropic for a
short-lived API token, scoped to a dedicated workspace. gh-aw does the
exchange in a proxy outside Claude's container, so Claude sees neither token.

The `ANTHROPIC_*` values are repository variables. They are identifiers, not
credentials. `id-token: write` permits only the request for that OIDC token.
It grants no write access to anything on GitHub.

## The sandbox

- Claude's outbound network is limited to an allowlist (`network:`): gh-aw's
  defaults and, in `claude.md`, the two Nix caches. It has no web search or
  web fetch.
- In `claude.md`, Claude works in the flake's devShell. Before the sandbox
  starts, Nix evaluates the pull request's flake on the runner, and fetches
  and builds the devShell's dependencies in Nix's own build sandbox. The
  devShell itself, including the flake's `shellHook`, is entered only inside
  gh-aw's sandbox. The Nix store is mounted read-only, without the Nix
  daemon's socket. On an agent branch, Claude wrote the flake. Evaluating a
  flake starts no program from it, and Nix builds only in its sandbox. If a
  bug in Nix let the flake out, it would reach what Claude's job has on the
  runner: a read-only token, the Anthropic login and the network. It could
  also forge Claude's requests and make the detection job skip them. It would
  not reach a job that can write, and the limits of `safe_outputs` would
  still apply.
- After gh-aw checks out a pull request, it puts back the directories
  `.github`, `.claude` and `.agents` and the top-level `AGENTS.md` and
  `CLAUDE.md` from `main` (for a review, from the pull request's base). So a
  pull request cannot change those for its own run. Instruction files deeper
  in the tree are the pull request's.
- Claude's job can read the Actions cache and cannot write it (`cache-mode:
  read` in the `.lock.yml`).
- For a label or an inline review comment, gh-aw reads the prompt (the `.md`
  file) from the pull request's base branch, not from the pull request. So a
  pull request cannot change the prompt for its own run, and a change to these
  workflows can be tried only once it is on a base branch. Use
  oxcaml/MocksCaml for that.
- Nix substitutes from the `oxcaml` Cachix cache without an auth token, so
  nothing built in a Claude session can enter the cache.
- `bash: [":*"]` allows any command. The command list is not the boundary. The
  sandbox, the read-only token and the publish job are.

## Untrusted input

Pull request titles, bodies, comments and code are attacker-influenced on a
public repository, and Claude reads them. Assume that an injection succeeds.
In one run it can then get at most: in `claude.md`, one comment, one review
with up to 20 inline comments, one branch under `agent/` and one issue or
draft pull request for it; in `claude-review.md`, one review with up to 30
inline comments. It can also spend the run's model budget. gh-aw counts
spending in "AI credits" of $0.01, from its own price table, and stops a job
at a limit: 10,000 ($100) in both workflows, or the value of the repository
variable `CLAUDE_MAX_AI_CREDITS` (a positive whole number; gh-aw falls back
to 1,000 if it is not a number). The limit applies to Claude's job and,
separately, to the detection job. gh-aw's daily limit does not apply to runs
that a comment, a label or a person starts, so the overall limit is the spend
cap of the Anthropic workspace. It cannot push anywhere else, approve or
merge a pull request, or change workflows.

Every run is public. The request, Claude's transcript and its commits are
uploaded as workflow artifacts, which anyone signed in to GitHub can download.

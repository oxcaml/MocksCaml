# Claude on this repository: security notes

Shared background for the two Claude workflows:

- `.github/workflows/claude.md`: `/claude` in a comment in a pull request's
  conversation, or a task started by hand from `main`. Claude can build and
  test, and can hand back commits.
- `.github/workflows/claude-review.md`: a code review when the `claude-review`
  label is applied.

Both are GitHub Agentic Workflows (gh-aw, https://github.github.com/gh-aw/). We
write the `.md` file. `gh aw compile` generates the `.lock.yml` file next to
it, and GitHub runs the `.lock.yml`. Edit the `.md`, never the `.lock.yml`, and
commit both.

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
| `pre_activation` | gh-aw's script: is the person allowed to start a run? In `claude.md` also our check of the pull request's branch | nothing. In `claude.md` it is in the environment `ox-machinae` (below) |
| `activation` | gh-aw's script: builds the prompt | `claude.md`: a reaction and a status comment on the pull request (`issues: write`, `pull-requests: write`). `claude-review.md`: nothing |
| `agent` | Claude, in the sandbox | nothing. `id-token: write` is only the Anthropic login (below) |
| `detection` | a second model pass over Claude's requests and commits | nothing |
| `safe_outputs` | gh-aw's script: carries out the requests | `claude.md`: `contents: write`, `issues: write`, `pull-requests: write`, and it is the one job that asks for the GitHub App's token (below). `claude-review.md`: `pull-requests: write` |
| `conclusion` | gh-aw's script: final report | the same write permissions as `safe_outputs`; gh-aw has no setting that removes this. In `claude.md` it is in the environment too, and does not name the App's key |

The `permissions:` block of each job in the `.lock.yml` is the authority for
the workflow's token. Read it again after every change and every gh-aw
upgrade. What the GitHub App may do is set on the App (below).

## What keeps the write jobs in bounds

- **They run no model and none of Claude's code.** Claude's commits reach
  `safe_outputs` as a git bundle, which is data. Nothing from it is executed.
- **None of Claude's requests to write to GitHub is carried out if the
  detection job flags Claude's output or cannot run**
  (`threat-detection.continue-on-error: false`). gh-aw's own status comment is
  still updated, and the run's summary page and artifacts still show what
  Claude wrote.
- **Commits go to one new branch under `agent/`.** `safe_outputs` forces the
  name (`branch-prefix`). When Claude is asked on an agent pull request,
  they can also be added to that pull request's branch, which is under
  `agent/` too ("Follow-up commits" below).
- **GitHub itself refuses a workflow's token anything else.** Two repository
  rulesets, "Workflow tokens may write only under agent/ (branches)" and
  "Workflow tokens may not write tags", refuse a workflow's token every tag
  and every branch outside `agent/`. People, Dependabot and the merge queue
  are on the rulesets' bypass lists; `github-actions[bot]` and the GitHub App
  (below) are not. Do not add them.
- **The workflows use their own token, with one exception**: in `claude.md`,
  the GitHub App (below) pushes Claude's branch and opens its pull request.
  Everything else uses the workflow's token (the `github-token:` lines, and
  `github-token-for-extra-empty-commit: none`). The rulesets would not
  confine a personal token. gh-aw still reads some repository secrets by
  name: to check them, to redact them from logs, and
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
  a workflow approve their own pull request. So in `claude.md` a GitHub App
  opens the pull request for Claude's commits (below).

## The GitHub App

In `claude.md`, a GitHub App creates the new branch under `agent/` with
Claude's commits and opens the draft pull request from it. gh-aw's publish
job does this with a token for the App instead of the workflow's token. Only
that one kind of request uses the App. Claude's comments and reviews, the
reaction and the status comment are still posted with the workflow's token,
as `github-actions[bot]`. `claude-review.md` does not use the App.

On oxcaml/oxcaml the App is named ox-machinae and acts as `ox-machinae[bot]`.
The environment that holds its key has the same name, `ox-machinae`.

An App's token does not obey a workflow's `permissions:`. Whoever can use the
key can do everything the App is allowed to do. So what matters is what the
App may do and who can reach its key.

**What the App may do.** An administrator sets it up like this, and it must
stay so:

- Three repository permissions: "Contents", "Issues" and "Pull requests",
  each "Read and write". gh-aw asks for a token with exactly these, and
  cannot use an App with fewer. Never "Workflows": without it GitHub refuses
  a push that changes a workflow file. Nothing else.
- Owned by the oxcaml organization, installed on this repository only. gh-aw
  asks for a token for this repository alone, but do not rely on that.
- Never on a ruleset's bypass list. The two rulesets then refuse the App
  every tag and every branch outside `agent/`, as they do a workflow's
  token. On a bypass list, the App could write any branch that has no branch
  protection.
- One App for each repository. oxcaml/MocksCaml has its own App and key: its
  `main` has no review requirement, so its key must not work here.

With these, the key allows, among other things: creating, changing and
deleting branches under `agent/`; opening, editing, closing and labeling
pull requests and issues, and commenting on them; and reviews, including
approving a pull request that the App did not open. An approval from an App
that can write contents may count as a required review. The workflow does
far less (next), and never asks for an approval.

**What the publish job does with the token.** gh-aw's script uses it, never
Claude, and only for two kinds of request: to open a pull request, and to add
commits to an agent pull request ("Follow-up commits" below). gh-aw asks for a
separate token for each. The one for follow-up commits is smaller: it can
write contents and read pull requests. For a request to open a pull request:

- It creates the branch and the commits through GitHub's API, opens the
  draft pull request, and adds the labels.
- If GitHub's API refuses the commits, the script pushes them with the
  workflow's token instead. The rulesets apply to both tokens.
- If GitHub refuses the pull request, the script opens an issue with a
  command that opens it, as the App.
- It never force-pushes, deletes a branch, or changes an existing pull
  request. The branch name always ends in a random suffix.
- Claude names the branch that the pull request goes into. Any existing
  branch is accepted.
- Claude can name labels for the pull request, and gh-aw adds any of them:
  in gh-aw 1.2.2 `allowed-labels` is not enforced for a pull request. Some
  labels here skip a check (`merlin-emergency-skip`, `skip 80ch`,
  `skip xxx`). Read the labels of Claude's pull request when you review it.

gh-aw asks for both tokens in every run of the publish job, also when Claude
only comments, just before it publishes. It revokes them when the job ends;
if that fails, they expire within an hour.

**Who can reach the key.**

- The key is the secret `OX_MACHINAE_PRIVATE_KEY` of the environment
  `ox-machinae`, and that environment's deployment branches are limited to
  `main`. GitHub hands an environment's secrets only to a job that names the
  environment, and lets a job into this one only in a run from `main`. A
  workflow that someone pushes to another branch can name the environment
  and is refused, and so is a run that a pull request event starts. The key
  must never be a repository or organization secret: a workflow on any
  branch can read those.
- Only a run from `main` gets past the first job. GitHub runs a workflow for
  a comment in a pull request's conversation from `main`, whatever the pull
  request's branches are. A run started by hand from another branch is
  refused. This is why `/claude` does not work in a review comment on a line
  of the diff: GitHub would run that from the pull request's merge commit.
- **Any workflow file on `main` can name the environment**, not only
  `claude.lock.yml`. What protects the key is the review of changes to
  `.github/workflows/` on `main`. On oxcaml/oxcaml, `CODEOWNERS` lists that
  directory, with owners who know these workflows. Keep it there, and keep
  the review by code owners required on `main`.
- Only repository administrators can change an environment or its secrets.
  Organization owners and the App's managers can make a new key.
- gh-aw puts three jobs of `claude.md` in the environment: `pre_activation`,
  `safe_outputs` and `conclusion`. Only one step, in `safe_outputs`, names
  the key. Claude's job and the detection job are not in the environment.
- The App's client ID is the repository variable `OX_MACHINAE_CLIENT_ID`. It
  is an identifier, not a credential.

**Setting it up, in this order.** GitHub creates an environment that does not
exist, without any rule, the first time a job names it. So:

1. Create the environment `ox-machinae` with its rule (only the branch
   `main`), or put the rule on it if it exists already.
2. Read the rule back through the API.
3. Only then store the key in the environment, and delete the key file.

Never add a branch or a pattern to the environment's rule, and never one for
pull request refs.

**When the App is absent or broken.**

- Not set up (the variable or the secret is empty): the publish job uses the
  workflow's token. It pushes the branch and opens an issue with a link that
  opens the pull request.
- Set up but broken (a wrong key, or the App is not installed here): the
  step that asks for the token fails before anything is published. Every
  `/claude` run then publishes none of Claude's requests, its answer
  included, until someone fixes the App or removes the variable. gh-aw's
  reaction and status comment still appear.

**A pull request that the App opens starts CI at once**, like one that a
person opens. So the `pull_request` workflows build and test Claude's code
before anyone has read it. They run from the workflow files of the branch
that the pull request goes into, which Claude chose. Claude cannot change
workflow files (above), and those jobs have read-only tokens. Such a run can
write the Actions cache, but only in the scope of its own pull request,
which only later runs for the same pull request read.

GitHub gives a run the repository secrets that its workflow file names, and
code in a job can read them from the runner, also when the step that names
the secret is skipped. So **a repository secret that any workflow started by
a pull request names, on any branch, is within reach of Claude's code.**
Today there is one: `METRICS_REPO_TOKEN`, in `build.yml`. Move it to an
environment limited to `main` and delete the repository secret before the
App is set up here. Keep no repository secret after that. The `jane` check
still does not build a branch under `agent/`.

## Follow-up commits

An agent pull request is one whose branch is under `agent/` and that has the
title prefix `[agent] ` and the label `agent`. The publish job makes them.
gh-aw does not check who opened one.

When `/claude` is written on an agent pull request, and Claude has commits,
the publish job adds them to that pull request's branch
(`push-to-pull-request-branch` in `claude.md`). Nothing else changes: Claude
still cannot push, and the same job publishes after the detection job has
passed.

**Where the commits go is not Claude's choice.** The pull request is the one
that the comment is on, and the branch is that pull request's branch, which
gh-aw asks GitHub for. A run started by hand has no pull request, so it
cannot push to one. gh-aw adds commits on top of the branch and does not
replace history. It refuses a closed pull request, a pull request from a
fork, and a change to a protected file.

**What keeps this to branches under `agent/`.** Four checks, in the order in
which they are made:

1. Our own step in the publish job, `agent_pr`, reads the branch of the pull
   request that the comment is on. Only for a plain name under `agent/`, in
   this repository, does it give gh-aw a pull request to push to
   (`target`). Otherwise gh-aw refuses the request. This check depends on
   no setting of the repository, and neither Claude nor a title or a label
   can change its answer. It also refuses a branch name that gh-aw would
   rewrite before it pushes (one with "--", for example): gh-aw would
   otherwise push to the rewritten name.
2. gh-aw refuses a branch that GitHub reports as protected
   (`check-branch-protection`, on by default). The repository's branch
   ruleset covers every branch outside `agent/`, so GitHub reports those as
   protected. This check is not complete on its own: if GitHub answers the
   question with "forbidden" or "not found", gh-aw goes on.
3. The pull request's title must start with `[agent] ` and the pull request
   must have the label `agent` (`required-title-prefix`, `required-labels`).
4. GitHub's rulesets refuse the push itself, for the workflow's token and
   for the App.

**Never change `target`, never remove `required-title-prefix` or
`required-labels`, and never turn `check-branch-protection` off.** With
another `target`, check 1 is gone. Without the title and the label, any
otherwise eligible pull request from a branch under `agent/` qualifies,
whoever made the branch.

**What depends on the rulesets.** Checks 2 and 4. If the rulesets were
disabled or set to "evaluate", check 1 would still keep Claude's commits
off every branch outside `agent/`, and so away from Jane Street's internal
CI. Anyone with write access can give a pull request the title and the
label, so check 3 is not a boundary: it keeps the push to pull requests
that are marked as Claude's.

**Which token pushes.** The App, so that CI runs again on the new commits.
Where the App is not set up, the workflow's token pushes, and CI does not
start. If GitHub's API refuses the commits, gh-aw pushes them with the
workflow's token (`git push`, only as a fast-forward), as it does for a new
branch; those commits are not signed by GitHub.

**Limits.** One request in a run. gh-aw's 4 MB limits apply: to the patch,
to the content of the changed files, and to each commit. gh-aw 1.2.2 has no
setting that limits the number of files here, unlike for a new branch. In
one run Claude can ask for both a new pull request and a push to the agent
pull request that it was asked on; the prompt tells it to use one.

**When the push is refused or fails**, gh-aw puts a warning with the reason
above Claude's comment, if Claude's comment comes after the request. Two
things to know:

- If the branch moved while Claude worked, gh-aw first tries to put
  Claude's commits on top of the new tip. If that does not work, the push
  fails. For one kind of failure, a push that GitHub rejects as not a
  fast-forward, gh-aw's default would open a second pull request; that is
  turned off (`fallback-as-pull-request: false`), because that pull request
  would have neither the title prefix nor the label.
- gh-aw publishes the commits one after the other. If a later one fails,
  the earlier ones stay on the branch, although the warning says that the
  changes were not applied.

**Where the App is not set up**, a person opens the pull request from the
link in the issue. The link fills in the title. The person must add the
label `agent`; without it a follow-up is refused.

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
3. A person installs that gh-aw version, runs `gh aw compile` in a checkout of
   the pull request's branch, and pushes the result to it. A workflow cannot do
   this step: GitHub lets no workflow token write workflow files.
4. Before merging, read the diff of the `.lock.yml` files: each job's
   `permissions:`, which token each step uses, which jobs have `environment:`
   (in `claude.lock.yml`: `pre_activation`, `safe_outputs` and `conclusion`,
   each with `deployment: false`), and that `push_to_pull_request_branch` in
   the publish step's settings still has its `target` from the step
   `agent_pr`, `title_prefix` and `required_labels`, and no
   `check_branch_protection`. Then remove the entries of
   `.github/zizmor.yml` one rule at a time, run zizmor, and put back only what
   is still needed.

gh-aw 1.2.2 prints one warning for `claude.md`: "Failed to parse frontmatter
config; some frontmatter settings may be ignored". The cause is the
`safe-outputs.environment` setting in the form with `deployment: false`,
which gh-aw documents and compiles correctly but one of its own readers
rejects. No setting that `claude.md` uses is ignored: the lock file has the
environment on the three jobs and is otherwise as before. A setting added
later could be ignored without another warning, so after any change to
`claude.md` check that the lock file shows it. When an upgrade makes the
warning go away, remove this paragraph.

GitHub can also force an upgrade. At the start of every run, gh-aw fetches a
compatibility list from github/gh-aw-actions and refuses to go on if the gh-aw
version that compiled the workflow is blocked there or older than the minimum.
If it cannot fetch the list, the run goes on.
When that happens, `/claude` and the reviews fail, with that reason in the run,
until the steps above are done. The rest of CI is not affected.

## How to take Claude's commits

- **Claude worked on your pull request.** A draft pull request from the
  `agent/` branch is opened for you. Claude is told to open it into your
  branch. (Where the GitHub App is not set up, you get an issue with a link
  that opens it.) Read it, and merge it. The merge is where you take
  responsibility for the code. Check that the pull request goes into your
  branch and shows only Claude's commits: anyone with write access can push
  to a branch under `agent/`. To have Claude go on with that work, write
  `/claude` on the draft pull request: its new commits are added there
  ("Follow-up commits" above).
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
or run. `bots:` is not set, so a GitHub App can start a run only if GitHub
reports one of those roles for it. gh-aw's source says that GitHub does not.

Neither workflow runs on a pull request from a fork, as before. Both run on
pull requests from branches under `agent/`, so Claude can be asked to review
or to go on with its own work.

`/claude` works at the start of a comment in a pull request's conversation.
It does not work in a review comment on a line of the diff (see "The GitHub
App").

The workflows that these two replaced, `claude.yml` and `claude-review.yml`,
are disabled in the repository's Actions settings. Leave them disabled.
Branches made before they were deleted still carry the files, and for a
label or an inline review comment GitHub takes the workflow file from the pull
request's merge with its base branch, not from `main`.

A run of `claude.md` that is started by hand must be started from `main`, and
works on `main`. A run started by hand uses the workflow file of its branch:
the file on another branch was not reviewed, and on an agent branch Claude
chose the commit that file comes from. The environment refuses such a run in
its first job. gh-aw's `aw_context` input, which can name any pull request to
check out, must be empty.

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
- For a label (`claude-review.md`), gh-aw reads the prompt (the `.md` file)
  from the pull request's base branch, not from the pull request. For a
  comment (`claude.md`) it reads it from `main`. So a pull request cannot
  change the prompt for its own run, and a change to these workflows can be
  tried only once it is on a base branch. Use oxcaml/MocksCaml for that.
- Nix substitutes from the `oxcaml` Cachix cache without an auth token, so
  nothing built in a Claude session can enter the cache.
- `bash: [":*"]` allows any command. The command list is not the boundary. The
  sandbox, the read-only token and the publish job are.

## Untrusted input

Pull request titles, bodies, comments and code are attacker-influenced on a
public repository, and Claude reads them. Assume that an injection succeeds.
In one run it can then get at most: in `claude.md`, one comment, one review
with up to 20 inline comments, one branch under `agent/` and one issue or
draft pull request for it, with labels of its choice, and new commits on the
branch of the agent pull request that it was asked on, and what such a pull
request starts: CI on its code, and the workflows that react to a label; in
`claude-review.md`, one review with up to 30 inline comments. It can also
spend the run's model budget. gh-aw counts spending in "AI credits" of $0.01,
from its own price table, and stops a job at a limit: 10,000 ($100) in both
workflows, or the value of the repository variable `CLAUDE_MAX_AI_CREDITS` (a
positive whole number; if it is not a number, gh-aw falls back to 1,000 for
Claude's job and 400 for the detection job). The limit applies to Claude's job
and, separately, to the detection job. gh-aw's daily limit does not apply to
runs that a comment, a label or a person starts, so the overall limit is the
spend cap of the Anthropic workspace. It cannot push anywhere else, approve or
merge a pull request, or change workflows.

Every run is public. The request, Claude's transcript and its commits are
uploaded as workflow artifacts, which anyone signed in to GitHub can download.

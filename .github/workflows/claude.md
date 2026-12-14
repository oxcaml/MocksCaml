---
# CYBERSECURITY WARNING: jobs of this workflow have write permission to this
# repository. Read .github/claude-code-security.md before you change anything
# here, and ask @jvanburen @glittershark @mshinwell first.
#
# --------------------------------------------------------------------------
#
# Source of a GitHub Agentic Workflow (https://github.github.com/gh-aw/).
# `gh aw compile claude` generates claude.lock.yml from this file; GitHub runs
# the .lock.yml. Edit this file, never the .lock.yml, and commit both.
#
# Claude for pull requests. Two ways to start it:
#
# - Write a comment in a pull request's conversation that starts with
#   `/claude`, followed by what you want. Only people with write access can
#   do this. (Not in a review comment on a line of the diff: see `events`.)
# - Run this workflow by hand, from main, with a task.
#
# Claude works in a sandbox on a checkout of the repository, in the Nix
# devShell, and can build and test. It can answer in a comment, post inline
# review comments with suggestion blocks, and commit. It cannot push. When it
# has commits, a separate job publishes them as a new branch under `agent/`
# and opens a draft pull request from it, for a person to review.
#
# .github/claude-code-security.md says which jobs can write and what keeps them
# in bounds, and how to take Claude's commits. The comments below justify this
# file's individual settings.

name: Claude
description: "Claude: answers /claude on pull requests, or takes a task; its commits are published under agent/"

on:
  slash_command:
    name: claude
    # Comments in a pull request's conversation only. GitHub runs this
    # workflow for such a comment from main, whatever the pull request's
    # branches are. For a review comment on a line of the diff it would run
    # it from the pull request's merge commit, and the environment under
    # `safe-outputs` admits only runs from main.
    events: [pull_request_comment]
  workflow_dispatch:
    inputs:
      task:
        # The task text, Claude's transcript and its commits are uploaded as
        # workflow artifacts, which anyone signed in to GitHub can download,
        # whether or not anything is published.
        description: "Task for Claude. This text is public. No internal code, logs or links"
        required: false
        type: string
  # Who may start a run. gh-aw checks the person's role in its first job, before
  # anything from the pull request is checked out or run.
  roles: [admin, maintainer, write]
  permissions:
    pull-requests: read # for the step below
  steps:
    # Runs in that same first job, for every comment in the repository. It sets
    # `head_ok` only for a /claude comment on a pull request whose branch is in
    # this repository. The `if` below needs `head_ok`. It also passes the
    # branch's name on, for the prompt.
    #
    # Pull requests from forks are refused, as they always were here: Claude
    # works only on branches of this repository. Those include branches under
    # agent/, so that Claude can be asked to go on with its own work.
    - name: Check the pull request's branch
      id: head_check
      if: github.event_name != 'workflow_dispatch'
      env:
        GH_TOKEN: ${{ github.token }}
        PR_URL: ${{ github.event.issue.pull_request.url }}
        COMMENT_BODY: ${{ github.event.comment.body }}
      run: |
        case "$COMMENT_BODY" in /claude*) ;; *) exit 0 ;; esac
        [ -n "$PR_URL" ] || exit 0
        head=$(gh api "$PR_URL" --jq '.head.repo.full_name + " " + .head.ref')
        head_repo=${head%% *}
        head_ref=${head#* }
        # The failures below are only there to show a red X: `head_ok` decides.
        if [ "$head_repo" != "$GITHUB_REPOSITORY" ]; then
          echo "::error::/claude does not run on pull requests from forks (head repository: $head_repo)."
          exit 1
        fi
        {
          echo "head_ok=true"
          echo "head_ref=$head_ref"
        } >> "$GITHUB_OUTPUT"

jobs:
  pre-activation:
    outputs:
      head_ok: ${{ steps.head_check.outputs.head_ok }}
      head_ref: ${{ steps.head_check.outputs.head_ref }}

# Only in this repository and in oxcaml/MocksCaml, where we rehearse changes to
# this file: the rulesets that keep this workflow's token inside agent/ exist
# in these two, and not in forks.
#
# Only in a run from main. A /claude comment always is one. A run started by
# hand uses the workflow file of the branch it is started from (github.ref),
# so it must be started from main: the file on another branch was not
# reviewed, and on an agent branch Claude chose the commit it comes from. The
# environment under `safe-outputs` already refuses such a run in gh-aw's
# first job; this is a second check. And gh-aw's own `aw_context` input must
# be empty: with it, gh-aw would check out any pull request it names, a
# fork's too.
if: (github.repository == 'oxcaml/oxcaml' || github.repository == 'oxcaml/MocksCaml') && github.ref == 'refs/heads/main' && ((github.event_name == 'workflow_dispatch' && github.event.inputs.aw_context == '') || needs.pre_activation.outputs.head_ok == 'true')

concurrency:
  # One Claude session at a time for each pull request; later requests wait.
  # GitHub starts this workflow for every comment in the repository. A comment
  # that does not start with /claude gets a group of its own, so that it does
  # not wait behind a session.
  group: claude-${{ github.event.issue.number || github.run_id }}-${{ startsWith(github.event.comment.body, '/claude') && 'request' || github.run_id }}
  queue: max
  # Give each run its own slot for gh-aw's last job, so that one run's report
  # does not wait for another's.
  job-discriminator: ${{ github.run_id }}

permissions:
  contents: read # checkout
  issues: read # Claude's read-only GitHub tools
  pull-requests: read # Claude's read-only GitHub tools
  actions: read # let Claude read CI runs and logs, which are public
  id-token: write # mint the OIDC token for Anthropic WIF; grants no GitHub write access

engine:
  id: claude
  # The model and effort come from the CLAUDE_MODEL and CLAUDE_EFFORT repository
  # variables, so maintainers can change them from Settings -> Actions ->
  # Variables without a pull request. `fable` is the latest Fable model.
  model: ${{ vars.CLAUDE_MODEL || 'fable' }}
  auth:
    # Anthropic Workload Identity Federation: no static API key. gh-aw does the
    # token exchange in a proxy outside Claude's container, so Claude sees
    # neither token.
    type: github-oidc
    provider: anthropic
    federation-rule-id: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
    organization-id: ${{ vars.ANTHROPIC_ORGANIZATION_ID }}
    service-account-id: ${{ vars.ANTHROPIC_SERVICE_ACCOUNT_ID }}
    workspace-id: ${{ vars.ANTHROPIC_WORKSPACE_ID }}
  env:
    # Claude Code reads this file before each shell command it runs, inside the
    # sandbox. It puts Claude's commands in the devShell. See `steps` below.
    CLAUDE_ENV_FILE: /tmp/oxcaml-dev-env.sh
    # The session ends when Claude ends its turn, and nothing wakes it up. With
    # background tasks it would start a build, end its turn to wait, and stop
    # there. Without them, long commands run in the foreground.
    CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1"
    CLAUDE_CODE_EFFORT_LEVEL: ${{ vars.CLAUDE_EFFORT || 'xhigh' }}
    # The most that Claude's job may spend in one run, in gh-aw's "AI credits".
    # gh-aw counts them from its own price table; one credit is $0.01, so
    # 10000 is $100. From the CLAUDE_MAX_AI_CREDITS repository variable, so
    # maintainers can change it from Settings -> Actions -> Variables without a
    # pull request. It must be a positive whole number. gh-aw 1.2.2 takes only
    # a fixed number in its own `max-ai-credits` setting, so this sets the
    # variable that its proxy reads.
    # The same limit applies, separately, to the job that checks Claude's
    # output. After a gh-aw upgrade, check that the .lock.yml still passes it.
    GH_AW_MAX_AI_CREDITS: ${{ vars.CLAUDE_MAX_AI_CREDITS || '10000' }}

# The runner of Claude's job; gh-aw's own jobs use GitHub-hosted runners. From
# the CLAUDE_RUNNER repository variable, so that oxcaml/MocksCaml, which has no
# WarpBuild runners, can run this file unchanged on `ubuntu-latest`.
runs-on: ${{ vars.CLAUDE_RUNNER || 'warp-ubuntu-latest-x64-8x' }}
timeout-minutes: 90

models:
  # gh-aw refuses a model that its price table does not list. Count such a
  # model at the Fable models' prices, in $ per million tokens, so that a new
  # model works and still counts against the limit.
  default-ai-credits-pricing:
    input: 10
    output: 50

network:
  allowed:
    - defaults
    - cache.nixos.org
    - oxcaml.cachix.org

# Claude builds in the flake's devShell, and the devShell is entered only
# inside gh-aw's sandbox. These steps run on the runner, with network access,
# after gh-aw has checked out the pull request's branch and before its sandbox
# starts. (`steps:` would run before that checkout, and give Claude the
# devShell of main.) Nix evaluates the flake, and fetches or builds what the
# devShell needs inside Nix's own build sandbox. The last step writes the
# devShell's environment to a file. The flake's shellHook runs later, inside
# gh-aw's sandbox, when Claude's shell reads that file (CLAUDE_ENV_FILE above).
# The flake is the pull request's, and on an agent branch Claude wrote it.
# Evaluating a flake starts no program from it, and Nix builds only inside its
# sandbox.
pre-agent-steps:
  - name: Check that a run started by hand has the commit it was started from
    if: github.event_name == 'workflow_dispatch'
    run: test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
  - uses: cachix/install-nix-action@13d8dd58da0234aa297dedd986986ccb8e7f3e24 # v31.11.1
    with:
      # The same Nix as the other workflows here.
      install_url: https://releases.nixos.org/nix/nix-2.33.0/install
  - uses: cachix/cachix-action@38b082610b782e7e93e209c35fd730d399dee866 # v17
    with:
      name: oxcaml
      # No authToken, deliberately: read-only substitution. Nothing built
      # during a Claude session may ever enter the cache.
  - name: Build the devShell's dependencies
    run: |
      # Refuse to go on if Nix would build without its sandbox.
      test "$(nix config show sandbox)" = true
      nix print-dev-env > /tmp/oxcaml-dev-env.sh

sandbox:
  agent:
    # The Nix store, read-only, and not the Nix daemon's socket. Claude cannot
    # ask Nix to build or fetch more: that would happen on the runner, outside
    # the firewall.
    mounts:
      - "/nix/store:/nix/store:ro"

tools:
  # Seconds one command may take. gh-aw's default is 60, which no compiler
  # build fits in. 80 minutes leaves headroom under timeout-minutes.
  timeout: 4800
  edit:
  bash: [":*"] # any command; the sandbox and the read-only token are the boundary
  github:
    toolsets: [default, actions]
    # This workflow's own token and no other. Without this line gh-aw prefers a
    # repository secret named GH_AW_GITHUB_MCP_SERVER_TOKEN or
    # GH_AW_GITHUB_TOKEN if someone creates one.
    github-token: ${{ secrets.GITHUB_TOKEN }}

safe-outputs:
  # gh-aw's first job, the publish job and the final-report job run in this
  # environment; gh-aw has one setting for the three. The environment's
  # deployment branches are limited to main. So GitHub refuses these jobs in a
  # run from any other ref, and gives the environment's secret, the key of the
  # GitHub App below, only to a run from main. Claude's job and the detection
  # job are not in it. See "The GitHub App" in .github/claude-code-security.md.
  #
  # gh-aw 1.2.2 documents this form but warns "Failed to parse frontmatter
  # config" when it compiles it. The lock file is still complete; see
  # "Upgrading gh-aw" in that file. Do not change this to the bare name
  # `environment: ox-machinae`: that records a deployment for every comment.
  environment:
    name: ox-machinae
    # Use the environment's secret and rule, but record no deployment.
    deployment: false
  # This workflow's own token and no other, in the publish and final-report
  # jobs, for everything but `create-pull-request`. The repository rulesets
  # confine this token to agent/; they would not confine a personal token.
  # Without this line gh-aw prefers a repository secret named
  # GH_AW_GITHUB_TOKEN if someone creates one.
  github-token: ${{ secrets.GITHUB_TOKEN }}
  # Claude's answer, on the pull request it was asked on.
  add-comment:
    max: 1
  # Inline comments, which can carry suggestion blocks, gathered into one
  # review. COMMENT only: Claude can never approve or request changes.
  create-pull-request-review-comment:
    max: 20
  submit-pull-request-review:
    max: 1
    allowed-events: [COMMENT]
  create-pull-request:
    # A GitHub App pushes the branch and opens the pull request: GitHub
    # Actions may not open pull requests in this organization. Only this
    # output uses the App. gh-aw asks for a token for this repository with
    # the three permissions that the App has: contents, issues and pull
    # requests. The repository rulesets confine the App to agent/, as they do
    # the workflow's token; never put the App on a ruleset's bypass list.
    # OX_MACHINAE_CLIENT_ID is a repository variable, an identifier. The key
    # is a secret of the environment above and must never be a repository
    # secret, which a workflow on any branch can read.
    #
    # Where the App is not set up (either value is empty), the publish job
    # uses the workflow's own token: it pushes the branch and opens an issue
    # with a link that opens the pull request.
    github-app:
      client-id: ${{ vars.OX_MACHINAE_CLIENT_ID }}
      private-key: ${{ secrets.OX_MACHINAE_PRIVATE_KEY }}
      ignore-if-missing: true
    # Do not change this on its own: the prefix here and the one in Jane
    # Street's internal CI must change together. Ask @jvanburen. The publish
    # job prepends it to any branch name that does not already start with it.
    branch-prefix: "agent/"
    # An earlier check of the same thing, in Claude's job: gh-aw rejects the
    # request unless Claude's local branch is already named agent/....
    allowed-branches: ["agent/**"]
    # Claude names the branch its pull request goes into: the branch of the
    # pull request it was asked on, or main. Any branch is accepted. A
    # person merges the pull request. Until then its base decides one thing:
    # CI runs on Claude's code from that branch's workflow files. See "The
    # GitHub App" in .github/claude-code-security.md.
    allowed-base-branches: ["*"]
    draft: true
    title-prefix: "[agent] "
    # `fallback-labels` fixes the labels of the issue that is opened when the
    # pull request cannot be; without it Claude could choose them. On a pull
    # request, Claude can add any labels to the one given here: gh-aw 1.2.2
    # accepts `allowed-labels` for this output but does not enforce it. Some
    # labels skip a check (merlin-emergency-skip, skip 80ch, skip xxx), so
    # read the labels of a pull request from Claude when you review it.
    labels: [agent]
    fallback-labels: [agent]
    max: 1
    # Refuse outright a change that touches anything in a top-level
    # dot-directory such as .github/, or a file with a name on gh-aw's list
    # (AGENTS.md, CLAUDE.md, README.md, CODEOWNERS and others), at any depth.
    # This does not cover this repository's build files, such as flake.nix,
    # dune-project and the Makefiles.
    protected-files: blocked
    # Never use a repository secret named GH_AW_CI_TRIGGER_TOKEN, which gh-aw
    # would otherwise use, if someone created one, to push a commit that
    # starts CI on the new pull request.
    github-token-for-extra-empty-commit: none
  # gh-aw files issues for several kinds of failure by default. Turned off,
  # except for the one that carries the pull request link: read the run log.
  noop:
    report-as-issue: false
  report-failure-as-issue: false
  report-failed-jobs: false
  report-missing-tool: false
  report-missing-data: false
  report-incomplete:
    create-issue: false
  threat-detection:
    report-as-issue: false
    # `engine.env` also reaches the detection job, which has no devShell.
    steps:
      - name: Create an empty CLAUDE_ENV_FILE
        run: touch /tmp/oxcaml-dev-env.sh
    # Publish nothing when the detection job flags Claude's output or cannot
    # run. gh-aw's default publishes anyway, with a warning label.
    continue-on-error: false
---

# Request

If this run was started from a pull request, it is pull request
#${{ github.event.issue.number }}, its
branch is `${{ needs.pre_activation.outputs.head_ref }}`, and a maintainer wrote
this there:

"${{ steps.sanitized.outputs.text }}"

If it was started by hand, the task is:

"${{ github.event.inputs.task }}"

One of the two is empty. Do what the other one asks.

# How to work here

You are in a checkout of the OxCaml compiler, inside the project's Nix devShell
(the same toolchain CI uses). If the request came from a pull request, the
checkout is that pull request's branch. Read `AGENTS.md` first and follow it.

- Build with `make -s boot-compiler`. Run the tests relevant to the change with
  `make -s test-one TEST=<dir/file.ml>` or `make -s test-one DIR=<dir>`. Prefer
  targeted tests over the full `make -s test`, unless the request says
  otherwise. Building and testing here is expected. If a build or a test
  fails, report the real error output.
- Run every command in the foreground with a timeout long enough for it to
  finish: a compiler build and a test directory can each take many minutes.
  Your session ends when you stop calling tools, and nothing wakes you up
  again.
- Your GitHub access is read-only, and you cannot push. That is the design, not
  a failure to report.

# How to answer

When the run was started from a pull request:

- A question, or an investigation: answer with the `add_comment` tool. Be
  concise. Say what you ran and what you saw.
- A small change to lines that are in the pull request's diff: post it with the
  `create_pull_request_review_comment` tool as a GitHub suggestion block, so
  the author can apply it with one click.
- Any other change: run `make -s fmt`, commit it on a new local branch named
  `agent/<short-topic>` (the name must start with `agent/`), and call the
  `create_pull_request` tool with `base` set to the pull request's branch,
  named above. The title and description say what you changed, why, and
  exactly what you built and which tests you ran. After this run, a separate
  job pushes your commits to a new branch under `agent/`. Then either a draft
  pull request from that branch into the base is opened, or, where that is not
  possible, an issue with a link that a person uses to open it. You cannot
  know which. Tell the maintainer exactly that with `add_comment`, and name
  the base. Do not promise a pull request, and do not say that there will be
  no issue.
- If nothing needs saying or changing, or you could not finish, do not commit
  partial work. Call the `noop` tool and say why.

When the run was started by hand, there is no pull request to comment on. Do
not call `add_comment`.

- A change: commit as above and call `create_pull_request` with `base` set to
  `main`.
- Anything else: put your answer in the message of the `noop` tool. It is
  shown on the run's summary page.

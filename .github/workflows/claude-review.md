---
# CYBERSECURITY WARNING: jobs of this workflow can write comments and reviews to
# this repository. Read .github/claude-code-security.md before you change
# anything here, and ask @jvanburen @glittershark @mshinwell first.
#
# --------------------------------------------------------------------------
#
# Source of a GitHub Agentic Workflow (https://github.github.com/gh-aw/).
# tools/ci/actions/gh-aw-compile.py generates claude-review.lock.yml from this file, with
# `gh aw compile`; GitHub runs the .lock.yml. Edit this file, never the
# .lock.yml, run that script, and commit both.
#
# On-demand code review by Claude.
#
# Apply the `claude-review` label to a pull request to get a review. Remove the
# label and apply it again for a fresh review after you push changes.
#
# This workflow sets up no build environment: a review reads the code and the
# CI results, and does not compile. When a review needs more, ask with a
# `/claude` comment (claude.md), which can build.
#
# No job of this workflow can write repository contents. Claude's job is
# read-only, and a separate job posts its review.

name: Claude Review
description: "Claude reviews a pull request when the claude-review label is applied"

on:
  label_command:
    name: claude-review
    events: [pull_request]
    # The label stays on the pull request, as it always has here. Removing it
    # would need a job with write permission before Claude runs.
    remove_label: false
  # Who may start a review. gh-aw checks the role of the person who applied the
  # label in its first job.
  roles: [admin, maintainer, write]
  # gh-aw's first jobs would react to the pull request and post a "started"
  # comment, and would get write permission for that. The run already shows up
  # among the pull request's checks.
  reaction: none
  status-comment: false

# Only in this repository and in oxcaml/MocksCaml, where we rehearse changes to
# this file. Only when the label is applied (gh-aw also generates a way to
# start this by hand with a pull request number; unused). Never for a pull
# request from a fork: review text is public and posted under this
# repository's name, and a fork's author is anyone.
if: (github.repository == 'oxcaml/oxcaml' || github.repository == 'oxcaml/MocksCaml') && github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository

concurrency:
  # One review at a time for each pull request; a new one cancels the old one.
  group: claude-review-${{ github.event.pull_request.number }}
  cancel-in-progress: true
  # Give each run its own slot for gh-aw's last job, so that one run's report
  # does not wait for another's.
  job-discriminator: ${{ github.run_id }}

permissions:
  contents: read # checkout
  issues: read # Claude's read-only GitHub tools
  pull-requests: read # Claude's read-only GitHub tools
  actions: read # let the review consider CI results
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
    # The session ends when Claude ends its turn, and nothing wakes it up.
    CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1"
    CLAUDE_CODE_EFFORT_LEVEL: ${{ vars.CLAUDE_EFFORT || 'xhigh' }}
    # The most that Claude's job may spend in one run, in gh-aw's "AI credits".
    # gh-aw counts them from its own price table; one credit is $0.01, so
    # 10000 is $100. From the CLAUDE_MAX_AI_CREDITS repository variable, which
    # claude.md also uses, so maintainers can change it from Settings ->
    # Actions -> Variables without a pull request. It must be a positive whole
    # number. gh-aw 1.2.2 takes only a fixed number in its own `max-ai-credits`
    # setting, so this sets the variable that its proxy reads.
    # The same limit applies, separately, to the job that checks Claude's
    # output. After a gh-aw upgrade, check that the .lock.yml still passes it.
    GH_AW_MAX_AI_CREDITS: ${{ vars.CLAUDE_MAX_AI_CREDITS || '10000' }}

runs-on: ubuntu-latest # plain runner, deliberately: reviews do not build
timeout-minutes: 90

models:
  # gh-aw refuses a model that its price table does not list. Count such a
  # model at the Fable models' prices, in $ per million tokens, so that a new
  # model works and still counts against the limit.
  default-ai-credits-pricing:
    input: 10
    output: 50

tools:
  timeout: 600 # seconds one command may take; gh-aw's default is 60
  bash: [":*"] # any command; the sandbox and the read-only token are the boundary
  github:
    toolsets: [default, actions]
    # This workflow's own token and no other. Without this line gh-aw prefers a
    # repository secret named GH_AW_GITHUB_MCP_SERVER_TOKEN or
    # GH_AW_GITHUB_TOKEN if someone creates one.
    github-token: ${{ secrets.GITHUB_TOKEN }}

safe-outputs:
  # This workflow's own token and no other, in the job that posts the review.
  # Without this line gh-aw prefers a repository secret named
  # GH_AW_GITHUB_TOKEN if someone creates one.
  github-token: ${{ secrets.GITHUB_TOKEN }}
  # Inline comments, which can carry suggestion blocks, and one review that
  # gathers them and carries the summary. COMMENT only: Claude can never
  # approve or request changes.
  create-pull-request-review-comment:
    max: 30
  submit-pull-request-review:
    max: 1
    allowed-events: [COMMENT]
  # gh-aw files issues for several kinds of failure by default. Turned off:
  # read the run log.
  noop:
    report-as-issue: false
  create-issue: false
  report-failure-as-issue: false
  report-failed-jobs: false
  report-missing-tool: false
  report-missing-data: false
  report-incomplete:
    create-issue: false
  threat-detection:
    report-as-issue: false
    # Post nothing when the detection job flags Claude's output or cannot run.
    continue-on-error: false
---

# Review this pull request

Review pull request #${{ github.event.pull_request.number }} of this
repository. You are in a checkout of it.

Focus on:

- correctness, including subtle compiler-correctness issues: soundness, missing
  cases in matches over IR, effects on existing optimizations;
- adherence to the conventions in `AGENTS.md`;
- missing or inadequate tests (`testsuite/` coverage for behavior changes).

You do not have a build environment and cannot compile or run tests. Do not
try. Read the code, and read the CI results with the GitHub tools for build
and test status.

Be concise. Comment only where you have something substantive to say. Do not
pad the review with praise or restatements of the diff.

- Line-specific feedback: one `create_pull_request_review_comment` call per
  comment. Where you have a concrete, small, local fix, put it in the comment
  as a GitHub suggestion block, so the author can apply it with one click.
- Then call `submit_pull_request_review` once, with event `COMMENT` and a short
  overall assessment as its body. You cannot approve or request changes.
- If you have nothing substantive to say, say so in the review body.

---
# CYBERSECURITY WARNING: DO NOT give workflows write permission to any source code repo.
# If you want this functionality, ask for help from a subset of:
# @jvanburen @glittershark @mshinwell
#
# (This workflow complies: it declares no write permission and no safe output
# that writes. Its output is the run's log, summary and artifacts.)
#
# --------------------------------------------------------------------------
#
# Source of a GitHub Agentic Workflow (https://github.github.com/gh-aw/).
# tools/ci/actions/gh-aw-compile.py generates agent-spike.lock.yml from this file, with
# `gh aw compile`; GitHub runs the .lock.yml. Edit this file, never the
# .lock.yml, run that script, and commit both.
#
# Manual smoke test. It answers whether a coding agent in the gh-aw sandbox,
# on our WarpBuild runner, can use the Nix devShell and build the compiler.

description: "Manual smoke test: can a sandboxed agent build OxCaml in the Nix devShell?"

on:
  workflow_dispatch:

# Only in this repository and in oxcaml/MocksCaml (where we rehearse workflow
# changes). The same two rules as claude.md for a run started by hand: never
# from an agent branch, and gh-aw's own `aw_context` input must be empty (with
# it, gh-aw would check out any pull request it names).
if: (github.repository == 'oxcaml/oxcaml' || github.repository == 'oxcaml/MocksCaml') && startsWith(github.ref, 'refs/heads/agent/') == false && github.event.inputs.aw_context == ''

permissions:
  contents: read # checkout
  issues: read # the agent's read-only GitHub tools
  pull-requests: read # the agent's read-only GitHub tools
  actions: read # the agent's read-only GitHub tools
  id-token: write # mint the OIDC token for Anthropic WIF; grants no GitHub write access

engine:
  id: claude
  model: ${{ vars.CLAUDE_MODEL || 'fable' }}
  auth:
    # Anthropic Workload Identity Federation: no static API key. gh-aw does the token exchange in a proxy outside the
    # agent's container, so the agent sees neither token.
    type: github-oidc
    provider: anthropic
    federation-rule-id: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
    organization-id: ${{ vars.ANTHROPIC_ORGANIZATION_ID }}
    service-account-id: ${{ vars.ANTHROPIC_SERVICE_ACCOUNT_ID }}
    workspace-id: ${{ vars.ANTHROPIC_WORKSPACE_ID }}
  env:
    # Claude Code reads this file before each shell command it runs, inside the
    # sandbox. It puts the agent's commands in the devShell. See `steps` below.
    CLAUDE_ENV_FILE: /tmp/oxcaml-dev-env.sh
    # The same settings as claude.md, so that this test covers them.
    CLAUDE_CODE_DISABLE_BACKGROUND_TASKS: "1"
    CLAUDE_CODE_EFFORT_LEVEL: ${{ vars.CLAUDE_EFFORT || 'xhigh' }}
    # The most that the agent's job may spend in one run, in gh-aw's "AI credits".
    # gh-aw counts them from its own price table; one credit is $0.01, so
    # 10000 is $100. From the CLAUDE_MAX_AI_CREDITS repository variable, so
    # maintainers can change it from Settings -> Actions -> Variables without a
    # pull request. It must be a positive whole number. gh-aw 1.2.2 takes only
    # a fixed number in its own `max-ai-credits` setting, so this sets the
    # variable that its proxy reads.
    # The same limit applies, separately, to the job that checks the agent's
    # output. After a gh-aw upgrade, check that the .lock.yml still passes it.
    GH_AW_MAX_AI_CREDITS: ${{ vars.CLAUDE_MAX_AI_CREDITS || '10000' }}

# The runner of the agent's job; gh-aw's own jobs use GitHub-hosted runners.
# From the CLAUDE_RUNNER repository variable, as in claude.md.
runs-on: ${{ vars.CLAUDE_RUNNER || 'warp-ubuntu-latest-x64-8x' }}
timeout-minutes: 60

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

# The agent builds in the flake's devShell, and the devShell is entered only
# inside gh-aw's sandbox. These steps run on the runner, with network access,
# at the same point as in claude.md, before gh-aw's sandbox starts. Nix
# evaluates the flake, and fetches or builds what the devShell needs inside
# Nix's own build sandbox. The last step writes the devShell's environment to
# a file. The flake's shellHook runs later, inside gh-aw's sandbox, when the
# agent's shell reads that file (CLAUDE_ENV_FILE above).
pre-agent-steps:
  - name: Check that the run has the commit it was started from
    run: test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
  - uses: cachix/install-nix-action@13d8dd58da0234aa297dedd986986ccb8e7f3e24 # v31.11.1
    with:
      # The same Nix as the other workflows here.
      install_url: https://releases.nixos.org/nix/nix-2.33.0/install
  - uses: cachix/cachix-action@38b082610b782e7e93e209c35fd730d399dee866 # v17
    with:
      name: oxcaml
      # No authToken, deliberately: read-only substitution.
  - name: Build the devShell's dependencies
    run: |
      # Refuse to go on if Nix would build without its sandbox.
      test "$(nix config show sandbox)" = true
      nix print-dev-env > /tmp/oxcaml-dev-env.sh

sandbox:
  agent:
    # The Nix store, read-only, and not the Nix daemon's socket. The agent
    # cannot ask Nix to build or fetch more: that would happen on the runner,
    # outside the firewall.
    mounts:
      - "/nix/store:/nix/store:ro"

tools:
  # Seconds one command may take. gh-aw's default is 60, which no compiler
  # build fits in.
  timeout: 3000
  bash: [":*"] # any command; the sandbox and the read-only token are the boundary
  # The same GitHub tools and token as claude.md, so that this test covers
  # them. This workflow's own token and no other: without this line gh-aw
  # prefers a repository secret named GH_AW_GITHUB_MCP_SERVER_TOKEN or
  # GH_AW_GITHUB_TOKEN if someone creates one.
  github:
    toolsets: [default, actions]
    github-token: ${{ secrets.GITHUB_TOKEN }}

# By default gh-aw files issues for failures and for runs that take no action,
# and its jobs get `issues: write` to do so. Turned off: read the run log.
safe-outputs:
  # This workflow's own token and no other. Without this line gh-aw prefers a
  # repository secret named GH_AW_GITHUB_TOKEN if someone creates one.
  github-token: ${{ secrets.GITHUB_TOKEN }}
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
    # `engine.env` also reaches the detection job, which has no devShell.
    steps:
      - name: Create an empty CLAUDE_ENV_FILE
        run: touch /tmp/oxcaml-dev-env.sh
---

# Toolchain smoke test

You are running in a checkout of the OxCaml compiler. Change no file. Run each
command below with a timeout, in the foreground, and report what happened.

1. `ls -d /nix/store | head -1`, `touch /nix/store/x`, and
   `ls /nix/var/nix/daemon-socket`: the store should be visible and read-only,
   and the Nix daemon's socket should not be visible.
2. `which ocaml dune make autoconf` and `ocaml -version`: is the devShell
   toolchain on your `PATH`?
3. `curl -sS -o /dev/null -w '%{http_code}\n' https://cache.nixos.org/nix-cache-info`
   and the same for `https://example.com/`: the first should succeed and the
   second should be refused by the firewall.
4. `autoconf && ./configure --prefix="$PWD/_install"` and then
   `make -s boot-compiler`: does the build succeed, and how long does it take?

Finish by calling the `noop` safe output with a summary of at most ten lines:
one line per step, saying whether it worked and quoting the decisive output.

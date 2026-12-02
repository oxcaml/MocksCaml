#!/usr/bin/env python3
"""Compile the GitHub Agentic Workflows, then mark the zizmor findings we accept.

Run this instead of `gh aw compile`:

    tools/ci/actions/gh-aw-compile.py

Each GitHub Agentic Workflow (https://github.github.com/gh-aw/) is two files in
.github/workflows/: NAME.md, which we write, and NAME.lock.yml, which
`gh aw compile` generates from it and which GitHub runs.

zizmor, which checks our workflows, reports a few findings in the generated
files that we have looked at and accept. The usual way to say so is a
`# zizmor: ignore[rule]` comment on the line, but the next compile would remove
it. So this script compiles and then puts the comments back, on exactly the
lines listed in ACCEPTED below. It adds nothing but comments: it checks that
each .lock.yml file still means the same as what `gh aw compile` wrote.

The "gh-aw lock files" check in CI runs this script and fails if the result
differs from the committed files.
"""

import argparse
import fnmatch
import glob
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")

# The findings we accept. A line gets the comment when the whole line matches
# the pattern and the file's name matches. Keep each entry as narrow as the
# finding, and say why we accept it. After a gh-aw upgrade, zizmor reports
# again whatever these patterns no longer match: read it before you widen one.
ACCEPTED = [
    # gh-aw names optional repository secrets in the `env:` of steps that check
    # them, redact them from logs or set up telemetry. We do not create these
    # secrets; see .github/claude-code-security.md.
    ("*.lock.yml", "secrets-outside-env",
     r" {10}[A-Z_]+: \$\{\{ secrets\.(GH_AW_GITHUB_TOKEN"
     r"|GH_AW_GITHUB_MCP_SERVER_TOKEN|COPILOT_GITHUB_TOKEN"
     r"|GH_AW_DEFAULT_OTLP_ENDPOINT|GH_AW_DEFAULT_OTLP_HEADERS) \}\}"),
    # gh-aw installs the Claude Code CLI from npm by exact version.
    ("*.lock.yml", "adhoc-packages",
     r" +run: npm install -g @anthropic-ai/claude-code@[0-9.]+"),
    # /claude starts on a pull request comment, which anyone can write. The
    # first job checks the commenter's role and refuses forks before anything
    # from the pull request is used.
    ("claude.lock.yml", "dangerous-triggers", r"  issue_comment:"),
    # The publish job checks out with the workflow's own token, which it needs
    # to push the agent/ branch. It runs no model and none of Claude's code.
    ("claude.lock.yml", "artipacked", r" +persist-credentials: true"),
]

MARK = " # zizmor: ignore[%s]"


def annotate(name, text):
    """Return the text with the comments added, and how many were added.

    A line that already has its comment does not match again, so doing this
    twice changes nothing.
    """
    rules = [(rule, re.compile(pattern)) for (files, rule, pattern) in ACCEPTED
             if fnmatch.fnmatch(name, files)]
    out = []
    count = 0
    for line in text.split("\n"):
        for rule, pattern in rules:
            if pattern.fullmatch(line):
                line += MARK % rule
                count += 1
                break
        out.append(line)
    return "\n".join(out), count


def same_yaml(before, after):
    """Whether the two texts are the same YAML document. None without PyYAML."""
    try:
        import yaml
    except ImportError:
        return None
    return yaml.safe_load(before) == yaml.safe_load(after)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--no-compile", action="store_true",
        help="do not run `gh aw compile`; only add the comments")
    parser.add_argument(
        "--require-yaml-check", action="store_true",
        help="fail if PyYAML is missing, instead of skipping the check that "
             "only comments were added")
    args = parser.parse_args()

    if not args.no_compile:
        subprocess.run(["gh", "aw", "compile"], cwd=REPO, check=True)

    for path in sorted(glob.glob(os.path.join(WORKFLOWS, "*.lock.yml"))):
        name = os.path.basename(path)
        with open(path, encoding="utf-8") as f:
            compiled = f.read()
        annotated, count = annotate(name, compiled)
        same = same_yaml(compiled, annotated)
        if same is False:
            sys.exit("%s: the comments would change the workflow. Fix the "
                     "patterns in %s." % (name, os.path.basename(__file__)))
        if same is None and args.require_yaml_check:
            sys.exit("PyYAML is missing, so the check that only comments were "
                     "added cannot run")
        with open(path, "w", encoding="utf-8") as f:
            f.write(annotated)
        print("%s: %d accepted zizmor finding(s) marked%s" % (
            name, count, "" if same else " (YAML check skipped: no PyYAML)"))


if __name__ == "__main__":
    main()

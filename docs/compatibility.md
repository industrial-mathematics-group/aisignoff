# Compatibility

aisignoff is at 0.31.1. While the format still changes, it stays below 1.0: a 0.x release may change what this page lists, with a **Breaking** note in the [changelog](changelog.md), so pin an exact version in a workflow or a pre-commit hook. From 1.0.0 on, it follows [semantic versioning](https://semver.org), and this page lists what that covers. The exact terms are in the draft of the [1.0 contract](contract.md).

## What 1.x will keep stable

From 1.0, a minor or patch release (1.1, 1.0.1, …) won't break any of these; breaking one will need 2.0.

- **The levels.** The three axes, their names (`AI-Generation`, `Human-Review`, `AI-Review`), the levels G0–G3, H0–H3 and A0–A3 and their meaning, and `TODO`.
- **The names.** `Assisted-by`, `Reviewed-by` and `AI-Reviewed-by`, and the line `AI-Review-Findings`.
- **The record, not the gate.** `lint` of what has landed, with its fixed keys and hard rules, is what 1.x keeps. The [gate](gate.md), the check before the merge with the rules a repository and its organisation configure, keeps its commands and its file format's `version`, but its rules may grow in any release: they never apply to what has landed.
- **[`SIGNOFF.toml`](signoff-toml.md)**, format `version = 4`. A file that is valid today stays valid and keeps its meaning. Every key must be understood: an unknown key is a configuration error, never ignored. Should a later release add a key, a repository that uses it sets `requires-aisignoff`, and an older release says which release it needs.
- **[Line-level](history.md) declarations**: commit trailers, the pull request template's checkboxes, `[[commits]]` and `[[attestations]]`, and the rules that decide which declaration a line takes. A line keeps its levels when you upgrade, unless a release fixes behaviour that contradicts these docs; the changelog names such a fix. Every line is worked out from the whole history on each run, so pin the version your CI uses and raise it on purpose. The levels don't depend on the git configuration of the user or the machine (aisignoff runs git without it, pins the settings that would change them, and ignores text conversion and replace refs), but git's line diff can change between git releases, so a container image with a fixed git keeps them exactly. The checks that judge words (a self-check, a different model) apply only to new declarations, before the merge, so a release that recognises more never fails history. What the line model can't express, and what is best effort, is on the page [Known limitations](limitations.md).
- **[Commands](commands.md)**: the commands, their options and the exit codes (`0` all fine, `1` `lint` found a problem, `2` the command couldn't run: usage, configuration, a file that can't be read or written, git missing or too old to read history; `3` an internal error, a bug in aisignoff). New commands and options may be added.
- **The `--json` output** of `report` and `diff`, with [the keys listed here](report.md#json-output). It starts with `"format": 1` (and `"aisignoff"`, the version that wrote it). New keys may appear at any time; a key that is removed, renamed or changes its meaning raises `format`, which (from 1.0) only happens in a major release. Readers should check `format` and ignore keys they don't know.
- **The badge files** written by `aisignoff badge`: their names and the [shields.io endpoint](https://shields.io/badges/endpoint-badge) schema.

## What may change in any release

- The wording and layout of human-readable output: `lint` messages, `report` text and Markdown tables, `diff` text. Parse `--json` instead.
- The look and behaviour of the [HTML folder report](report.md#the-interactive-report), including the colours.
- Warnings. A new warning may appear in a minor release, so `lint --strict`, which fails on warnings, can become stricter. Plain `lint` doesn't fail on a repository it accepted before, unless that repository relied on a bug that let an invalid declaration through.
- The Python modules inside the package. aisignoff is a command-line tool; importing it from Python isn't a supported interface.
- Supported Python versions. A minor release may drop a Python version that has reached its end of life. It currently needs Python 3.11 or later, on Linux, with git 2.34 or later.

## Versions

The release candidates `1.0.0rc1` to `1.0.0rc10` came between 0.14 and 0.15.0 and are yanked on PyPI: `pip install aisignoff` chooses the newest 0.x release, and 0.15.0 and later have everything they had. If a workflow still pins a release candidate, pin an exact 0.x release instead. A range such as `>=1.0.0rc6` doesn't include any 0.x release, and will pull in 1.0.0 as soon as it is published.

`SIGNOFF.toml` of an earlier format (`version` 1 to 3) is no longer read: [Upgrading](migrating.md) links the documentation of the last release that converts it. The [changelog](changelog.md) lists what changed in each release.

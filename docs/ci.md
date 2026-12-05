# CI and workflows

## The basic check

`aisignoff lint` exits with `0` when every file (and, with `[history]`, every line) has a valid declaration, `1` when something is missing or invalid (minimum levels are the gate's, checked before the merge), `2` when it couldn't run (a usage or configuration error, a file it can't read, git missing, or older than 2.34 where history is read), and `3` on an internal error, a bug in aisignoff. Run it on every push and pull request:

```yaml
name: aisignoff

on:
  push:
    branches: [main]
  pull_request:
  merge_group:        # with a merge queue

permissions:
  contents: read

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0   # the whole history, for [history]
      - uses: actions/cache/restore@v6   # what git blame found, so that a run only blames the commits since
        with:
          path: .git/aisignoff
          key: aisignoff-${{ github.sha }}
          restore-keys: aisignoff-
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: pip install "aisignoff==0.31.1"
      - run: aisignoff lint
        env:
          GH_TOKEN: ${{ github.token }}   # the gate reads the organisation's default through GitHub's API
      - if: ${{ !cancelled() && github.event_name == 'push' }}   # only the default branch's runs save it
        uses: actions/cache/save@v6
        with:
          path: .git/aisignoff
          key: aisignoff-${{ github.sha }}
```

Then require the check in the branch protection of the default branch, so no undeclared file is merged. Pin the version, so that a new release can't change your check unannounced, and raise the pin when you update.

With [line-level declarations](history.md), check out the whole history (`fetch-depth: 0`). That also fetches the default branch, which aisignoff needs to tell which lines have landed. Without `[history]`, a shallow checkout is enough. The cache steps keep the [blame cache](cache.md) from run to run, which makes `lint` fast on a long history; without them, each run blames the whole history. A pull request's run only restores it, so no pull request can change what a later run reads.

`lint --strict` also fails on warnings: annotations that match no file (for example after a rename), and attestations that can't count. Undeclared reverts and commits that look like pull requests are notes, which never fail.

## Checking the pull request description

In a pull request's run, its own lines haven't landed yet: its description will declare them when it lands, so they fail nothing on their own. To fail a pull request whose description is incomplete, pass the description to `lint`:

```yaml
on:
  pull_request:
    types: [opened, edited, synchronize, reopened]   # run again when the description is edited

# … in the job, after the checkout:
      - name: Check the pull request's declaration
        if: github.event_name == 'pull_request'
        env:
          DESCRIPTION: ${{ github.event.pull_request.body }}
          AUTHOR: ${{ github.event.pull_request.user.login }}
        run: |
          printf '%s\n' "$DESCRIPTION" > "$RUNNER_TEMP/description.md"
          aisignoff lint --declare-from "$RUNNER_TEMP/description.md" --author "$AUTHOR" --base HEAD^1
```

- `--declare-from` reads the description exactly as the merge or squash commit's message will be read: "Key: value" lines or a ticked [template](history.md#pull-request-descriptions). `-` reads standard input.
- `--author` names who the human review of a ticked template is by: the pull request's author. For a pull request opened by a bot (a login ending in `[bot]`), the description must name a human on a line `Responsible person: @login`, and that person is the reviewer; a bot can't be.
- `--base` is the branch the pull request goes into. `HEAD^1` is the first parent of GitHub's merge preview, the base branch as this run merged it. A pull request into another branch than the default one declares nothing, so its description isn't applied or checked.

With `--declare-from`, `lint` checks the pull request as a whole, before it is merged:

- **The description must be complete on its own:** all three levels, the names they need (the models for G1–G3, the reviewing model for A1–A3, the responsible person), the [built-in rules](levels.md#what-a-valid-declaration-needs) and, with `[history]`, the [gate's rules](gate.md). A review of A1, A2 or A3 gives its highest finding, and A2 and A3 also their report, a link or a file that the pull request adds ([Severity](levels.md#severity)); any severity passes, since a finding is recorded, not a threshold. This holds also for a pull request with no lines to declare, such as one that changes only `SIGNOFF.toml`, which aisignoff never declares itself. The one exception is a review: a pull request that only adds files to the [review folder](history.md#the-review-folder) needs no declaration.
- **With `[history]`, the review folder is add-only:** a pull request that modifies, deletes or renames a file in it fails, whatever it declares.
- **The base branch sets the rules.** The gate's rules are read from the branch the pull request goes into, as it is now, not from the pull request ([The gate](gate.md#the-rules-file)).
- **A pull request can't change the protected settings.** A change to `exclude`, `[history]` or `[review] dir` in `SIGNOFF.toml`, or its removal, fails, and so does a change to the entries of `.git-blame-ignore-revs` (or the `ignore-revs-file`), which give lines to other commits. (`[review] dir` decides which files need no declaration and which are add-only; the review folder of the base branch stays add-only even when a maintainer lets it move.) Maintainers commit such changes to the default branch directly, or the workflow passes `--allow-protected-change` for pull requests it trusts (for example by their author's permission); `lint` then notes what the change alters. (`exclude` and `[history]` are read from the pull request either way.) A repository's first `SIGNOFF.toml` is not a change.
- **Records are add-only, and annotations are checked by what they declare.** A pull request can't remove a `[[commits]]` or `[[attestations]]` entry of `SIGNOFF.toml` that still covers lines, or move one (`aisignoff gc` removes the ones that cover none); correct an entry with a new one. The entries of the base branch are matched in their order: an entry that a change copies or moves is a new one, checked as such. When a pull request adds, edits, deletes or reorders annotations, every file that `SIGNOFF.toml` then declares differently is checked with the gate's rules for its path, as if the change had written its new annotation. A `[[commits]]` correction is judged by the gate on the axes it sets only: the commit's other levels and writers are history.
- **Without `[history]`, there is no gate.** The declarations are [static](signoff-toml.md#two-modes): the description is checked against the built-in rules, and the protected settings stay protected, but no minimum levels or model tiers apply, and the review folder is only a folder whose files need no declaration.
- **Without `SIGNOFF.toml`,** only the description is checked, so the same workflow can check pull requests in repositories that declare no files.

`report --json` with the same options adds `pull_request`: the levels and names the description declares, whether it `applies` (not for a pull request into another branch) and its `errors`, for labels and the like.

These rules are for the check before the merge. How landed commits are read hasn't changed.

Pass the description through an environment variable as above, never by inserting `${{ … }}` into the script, which would let a description run shell commands.

## Merge or squash

Pull requests land as a merge or squash commit, which declares their lines ([table](history.md#merge-or-squash)). For that, on GitHub, set *Settings → General → Pull Requests* → the default commit message for merge and squash commits to **Pull request title and description**. Without it, the description never reaches git, and the lines take the file-level declaration (or fail with `undeclared = "error"`).

Merge and squash commits are read alike, so `SIGNOFF.toml` needs no setting for this. Don't land pull requests by rebase: the description would declare nothing.

## Merge queues

Add `merge_group:` to the workflow's triggers. A merge queue checks out the merge or squash commit that will be fast-forwarded onto the default branch, with its final message. On GitHub Actions, aisignoff recognises a queue's run by its ref (`gh-readonly-queue/…`) and checks `HEAD` as landed, as if it were already on the default branch; `lint` says so. This is the last check before the commit lands and needs no description: it catches a description that was left unfilled.

On other systems, pass `--landed` to `lint` (and to `report` and `badge`) in the queue's run.

## Releases

`--landed` takes `HEAD`'s first-parent history as the default branch's: use it for a release built from the default branch (`report --landed` for a release's report). On a release or maintenance branch of its own, a merge that brings the branch up to date with the default branch owns the lines it brings in, and needs declaring like any commit.

## Example workflows

Ready-to-copy files are in [`examples/`](https://github.com/industrial-math/aisignoff/tree/main/examples); each explains itself in its header.

| File | What it does |
|---|---|
| [`signoff-lint.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-lint.yml) | `lint` on pushes, pull requests and merge queues; the folder tree in the job summary; the [folder report](report.md#the-interactive-report) as an artifact; the check of the pull request's description, also when it is edited |
| [`signoff-badges.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-badges.yml) | the same check, plus [badges](report.md#badges) committed to a `badges` branch on pushes to `main` |
| [`signoff-pr-diff.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-pr-diff.yml) | `aisignoff diff` of a pull request, with its description, in the job summary |
| [`signoff-pr-files.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-pr-files.yml) | the declarations of the files a pull request changes, in the job summary and as annotations in *Files changed* |
| [`signoff-release.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-release.yml) | attaches the summary, `report --json` and the folder report to each GitHub release |
| [`signoff-pages.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-pages.yml) | publishes the folder report to GitHub Pages (only for repositories without another Pages site) |
| [`signoff-request.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-request.yml) with the issue form [`ISSUE_TEMPLATE/signoff-request.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/ISSUE_TEMPLATE/signoff-request.yml) | turns an issue into a pull request that changes `SIGNOFF.toml` ([below](#signoff-requests-from-issues)) |
| [`pre-commit-config.yaml`](https://github.com/industrial-math/aisignoff/blob/main/examples/pre-commit-config.yaml) | runs `aisignoff lint` before each commit |

Pick **one** of `signoff-lint.yml` and `signoff-badges.yml`; the others add to either. The pull request workflows only read the repository and never fail on their own, so they also work for pull requests from forks. To adapt them:

- **Default branch:** change `branches: [main]` (and `refs/heads/main` in `signoff-badges.yml`) if yours is called differently.
- **Version:** `AISIGNOFF_VERSION` pins the release CI installs. Dependabot doesn't see it.
- **Badge weight:** `WEIGHT: lines` in `signoff-badges.yml` weights each file by its lines.

!!! tip "Industrial Mathematics Group"
    Repositories of the group use the organisation's ready-made **File-signoff**, **PR-signoff** and **Signoff-Badges** workflows (*Actions → New workflow*, section "By Industrial Mathematics Group") instead of the first two; setup is in the organisation's [SETUP.md](https://github.com/industrial-math/.github/blob/main/SETUP.md). The other examples work next to them.

## Signoff requests from issues

For people who'd rather not edit TOML or use git, an issue form and a workflow turn plain answers into a pull request, without AI:

1. Copy [`examples/ISSUE_TEMPLATE/signoff-request.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/ISSUE_TEMPLATE/signoff-request.yml) to `.github/ISSUE_TEMPLATE/` and [`examples/workflows/signoff-request.yml`](https://github.com/industrial-math/aisignoff/blob/main/examples/workflows/signoff-request.yml) to `.github/workflows/`.
2. Allow it to open pull requests: *Settings → Actions → General → Workflow permissions* → **Allow GitHub Actions to create and approve pull requests** (or let it act as [your own app](#your-own-bot-account)).
3. Set `DISPATCH_WORKFLOWS` in the workflow to the file name of your lint workflow (`signoff-lint.yml` by default). It needs `workflow_dispatch:` among its triggers, which the examples have, and the `pull-request` input of `signoff-lint.yml`, which checks the description: a workflow without it (`signoff-badges.yml`) would pass before the requester signed off, so the request workflow doesn't start it and reports an error.

Someone with write access opens an issue with the form **Signoff: declare or attest files** and picks one of three things to record:

| Choice | Written with | Fields |
|---|---|---|
| Declare files | [`aisignoff annotate`](commands.md#annotate) | paths, the generation and human review and their names (the annotation's AI review is A0) |
| Raise the review of files | [`aisignoff attest`](commands.md#attest) (needs `[history]`) | paths and the human review |
| Correct a commit | a [`[[commits]]`](signoff-toml.md#commits) entry (needs `[history]`) | the commit, the generation or human review to correct (never its AI review) |

An AI review isn't recorded with the form, which has no field for one. With `[history]`, `SIGNOFF.toml` never declares one: it goes into a record file of the review folder, which the reviewer adds in a pull request of its own (`aisignoff guide --role review`). Without `[history]`, an annotation's AI review is written by hand or with `aisignoff annotate -a`.

The workflow writes the change on the branch `signoff-request/issue-<n>` and opens a pull request. aisignoff validates it as on the command line: a declaration that is incomplete or below the [minimum levels](levels.md#minimum-levels), a path that doesn't exist, or a change after which `lint` fails where it passed before is refused with a comment on the issue. Editing the issue runs it again and updates the pull request.

The pull request description comes from the repository's PR template (else the organisation's default from its `.github` repository, else "Key: value" lines): the change as a diff and `Closes #<n>` under the first heading, **G0** ticked, since the workflow is a deterministic tool, and `Responsible person: @<requester>`. The requester reviews *Files changed*, ticks their own review of the change and merges. That description declares the change to `SIGNOFF.toml`, not the files the change declares, which the form's answers do.

!!! note "Pull requests that change only SIGNOFF.toml"
    aisignoff never declares `SIGNOFF.toml` itself, so such a pull request has no lines to declare, but its description still declares the change: [`lint --declare-from`](#checking-the-pull-request-description) requires it to be complete, so the check stays red until the requester has ticked their review. That is the human signoff the workflow leaves to them.

Pull requests opened with the workflow's `GITHUB_TOKEN` start no other workflows (GitHub's rule against loops), apart from `workflow_dispatch`. That's why the workflow starts your lint workflow on the branch, so its check shows on the pull request. It passes the pull request's number as the input `pull-request`, and the example lint workflow then checks the description, which fails until the requester has ticked their review (a lint workflow without that input is started without it). When the requester edits the description, the description check of the lint workflow's `pull_request` run (enable it, with `edited` among its types) checks it again.

### Your own bot account

By default the branch, commit and pull request come from `github-actions[bot]`. To use a GitHub App of your own instead, with its name and avatar:

1. Create a GitHub App (*Settings → Developer settings → GitHub Apps*, for an organisation under its settings) with no webhook and the repository permissions **Contents**, **Pull requests** and **Issues**: read and write. Install it on the repositories.
2. Store its App ID as the Actions variable `SIGNOFF_APP_ID` and a private key it generates as the secret `SIGNOFF_APP_PRIVATE_KEY` (on the repository, or once for the organisation).

The workflow then gets a token with [`actions/create-github-app-token`](https://github.com/actions/create-github-app-token) and acts as `<app>[bot]`. Its pull requests start your checks like anyone's, so nothing is dispatched by hand, and the repository setting for `GITHUB_TOKEN` to open pull requests isn't needed. Without the variable, it falls back to `GITHUB_TOKEN`. The form's text never reaches a shell: the workflow reads it from the event file and passes it to aisignoff as separate arguments, and runs no code of the repository.

### An assistant for requests in plain words

An assistant that turns a request in plain words ("I wrote results/convergence/ with Claude Opus, and reran it") into the form's answers, with the Claude API, is maintained in the [industrial-math/agent](https://github.com/industrial-math/agent) repository (`scripts/signoff/`).

## pre-commit

```yaml
repos:
  - repo: https://github.com/industrial-math/aisignoff
    rev: v0.31.1   # the same version as in your workflows
    hooks:
      - id: aisignoff-lint
```

The hook checks the whole repository, not only the staged files, because an annotation can change the declaration of files elsewhere. Keep `rev` at the version your workflows pin: an older hook rejects newer `SIGNOFF.toml` features.

## Other CI systems

Anything that runs Python works the same way: install aisignoff, check out the whole history, run `aisignoff lint`, and read the exit code. For your own checks, `aisignoff report --json` gives every file's declaration in a [stable format](compatibility.md).

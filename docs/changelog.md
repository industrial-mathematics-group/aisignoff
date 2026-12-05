# Changelog

What changed in each release. Changes that can break a workflow are marked **Breaking**; see [Compatibility](compatibility.md) for what counts.

## 0.31.1

- **Levels (history):** the AI review boxes of the templates of `SIGNOFF.toml` version 3 and before are read by what they say. Their A1 ("the AI that wrote the change checked its own work") is A0, today's self-check; their A2 ("a new AI session, without the generating conversation"), which has the words of today's A1, is A1, by the models that wrote the change unless the box names one. Up to 0.31.0, a commit that ticked the old A2 box without a model was an A2 that names no reviewer, which `lint` failed on, and that only a `[[commits]]` correction of its AI review could settle, which 0.31 no longer has. Commits that ticked the old self-check box drop from A1 to A0.

## 0.31.0

Two modes that don't mix: **static** declarations, where `SIGNOFF.toml`'s annotations declare everything, and **history**, where git's history declares the lines and `SIGNOFF.toml` never declares an AI review. See [Two modes](signoff-toml.md#two-modes) and [Upgrading](migrating.md#to-031).

- **Breaking (history):** with `[history]`, `AI-Review`, `AI-Reviewed-by` and `AI-Review-Findings` are a configuration error in every table of `SIGNOFF.toml`, also `AI-Review = "A0"`: it is a person's file, as a record file of the review folder never holds a person's review. Its AI axis is A0: an annotation's AI review is A0, a `[[commits]]` correction corrects generation and human review only (a commit it declares whose message gave no AI review is A0), and a person can neither set nor clear an AI finding there. An AI review comes only from a pull request's description or a record file of the review folder. Delete those lines, on the default branch directly.
- **Breaking (history):** `annotate`, `init` and `correct` refuse `-a`, `--ai-reviewed-by` and `--findings`; `attest` no longer takes `-g` or `--assisted-by` (`attest -H` writes a person's review into `SIGNOFF.toml`, `attest -a` an AI review into a record file). The signoff request form and workflow lose their AI review field.
- **Breaking (static):** without `[history]`, `[[commits]]` and `[[attestations]]` are a configuration error, and `attest` and `correct` are refused: they declare lines from history. The gate is off: the check of a pull request checks the description's built-in rules and the protected settings, not minimum levels or model tiers, and the review folder is no longer add-only. The same holds for a repository without `SIGNOFF.toml`.
- Static annotations declare all three levels; `annotate` and `init` write `AI-Review = "A0"` unless given `-a` (with `--ai-reviewed-by` and `--findings`).
- Static results say they are self-declared: `report` (text and Markdown) and the HTML page carry a note, `--json` output has `"mode": "static"` or `"history"`, and badge labels end in ` (self-declared)`. `lint` notes record files that count only with `[history]`.
- An AI review recorded in the review folder replaces, on the lines it covers, a commit's own AI review that names no reviewer (an A2 box of an old template ticked without a model), which `lint` fails on and which `SIGNOFF.toml` can no longer correct.
- The contract has a section on the two modes (4.5).
- This repository's `SIGNOFF.toml` drops its `AI-Review = "A0"` lines and the corrections of the old template's self-check box: those commits' own A1 counts again until newer reviews are recorded.

## 0.30.1

The fixes of two independent reviews of 0.30.0.

- **Records:** a change could delete a review record (or remove an attestation of `SIGNOFF.toml`) of content a merged branch had, although it still covered lines: the check worked out which lines that content had without the commits that wrote them, and took the record for one that covers none. It works them out as when the record is loaded.
- Fixed: an attestation of content that only a pull request's own commits had (attested before a squash merge) became a `lint` error on the default branch that no pull request and no `gc` could clear. It counts for no line, with a warning, and `gc` deletes it.
- **Pull request check:** `lint --declare-from` (and `report --declare-from`) without `--base` skipped the check of the protected settings and of the records a change removes; `--base` defaults to the default branch.
- Fixed: a `[[commits]]` correction was judged by the word checks also on the axes it doesn't set (the commit's landed AI review); `gc` deleted the records of files under `precedence = "override"`, which count again when the annotation goes; a repository's `log.showRoot = false` changed the levels of what the first commit added.
- **Breaking (small):** the `commit` of a `[[commits]]` entry needs at least 7 hex digits, as for attestations: a shorter one becomes ambiguous as the history grows.
- Docs and examples: the `[[commits]]` step of "To 0.30" works as written; the example lint workflow checks the pull request's description, also when it is edited; an empty findings line is `null` in `report --json`; the snippets pass `GH_TOKEN`; smaller fixes of messages and the signoff request example.

## 0.30.0

No more legacy: what earlier releases kept reading for old repositories is gone, with a clear error and a step in [Upgrading](migrating.md) for each.

- **Breaking:** AI reviews (`AI-Review`, `AI-Reviewed-by`, `AI-Review-Findings`) in a `[[attestations]]` entry of `SIGNOFF.toml` are a configuration error: AI reviews are recorded only in record files of the review folder (since 0.27.0); those from before were read, and counted before every record file. `SIGNOFF.toml` attestations record a person's review only.
- **Breaking:** a `[[commits]]` entry may set the AI review to A0 only; A1–A3 or `AI-Review-Findings` there are a configuration error. Record the review with `attest --commit` instead.
- **Breaking:** keys of earlier releases are refused, named as removed: `[policy]` and `merge-method` (0.29), `[review] recheck` (0.30). An older `version` (1–3) has one message; the special ones for `AIDECL.toml` and `SIGNOFF.snapshot.json` are gone.
- **Breaking:** `--allow-policy-change` is now `--allow-protected-change` (it lets a pull request alter `exclude`, `[history]`, `[review] dir` or the blame ignore file); `attest --signoff`, which did nothing since 0.27, is removed.
- **Breaking:** a `[[commits]]` entry for a commit inside a pull request (not on the default branch's first-parent history) is an error instead of a warning, as such a commit declares nothing; `correct` refuses one. An `[[attestations]]` entry with `AI-Generation` or `Assisted-by` is a configuration error instead of being ignored.
- Docs: Upgrading covers 0.29 and 0.30 (older releases link the docs of 0.29.2); the contract has no history notes left; the example signoff request workflow no longer reads the fields the form doesn't have.

## 0.29.2

The fixes of an independent review of 0.29.1.

- **Levels:** a review folder moved while `SIGNOFF.toml` still had a table that 0.29 refuses (`[policy]`, `merge-method = "rebase"`) lost the order of its reviews: the moved record files counted as recorded by the move, so an older review could clear a newer critical finding. Where the review folder was is read from `[review] dir` alone.
- Fixed: before the merge, the AI review of the pull request's description counted before the reviews that have landed, after the merge after them; it counts after them before the merge too, as the contract says.
- Fixed: the check before the merge went on when the default branch's `SIGNOFF.toml` can't be read with this version (a `[policy]` that wasn't removed there first), and took its entries for the change's. It stops with exit code `2`, as [Upgrading](migrating.md) says.
- Fixed: in a SHA-256 repository, the one pass over the history found only the symlinks among the binary and empty files and symlinks; the others took two git calls each again.
- Docs: the help of `lint --strict` and `--landed`, and [Known limitations](limitations.md) on the AI reviews that `SIGNOFF.toml` has from before 0.27.0, which count before the review a line's owner declares.

## 0.29.1

Faster without the cache, and a smaller cache, after measuring what the cache saves.

- The commits that last changed the binary and empty files and the symlinks are found in one pass over the history instead of two git calls per file, and are no longer cached (the part of the cache behind the fixes of 0.19 and 0.28.7). Without a warm cache, a repository with many binary files is twice as fast; with one, a run takes 0.1–0.4 s longer. Cache format 5.
- Fewer git calls for the reviews: where each checked content was comes from one `git log` of the attested files, and commits and the hashes of the files are asked once per run. `lint` of a repository with many reviews (this one) takes about 1.2 s instead of 3 s.
- The example workflows keep the blame cache from run to run: each run restores it, and only the runs of the default branch save it, so no pull request can change what a later run reads. `docs/ci.md` and [The blame cache](cache.md) show the same steps, with new measurements.

## 0.29.0

The core features only: features with few users that needed constant fixes are gone, so that what stays is robust. See [Upgrading](migrating.md) for what to change.

- **Breaking:** `[policy]` in `SIGNOFF.toml` (deprecated since 0.28) is removed: it is a configuration error that points to the gate's `[[review]]` `min-human` and `min-ai`. `--allow-policy-change` keeps its name and lets a pull request alter the protected settings (`exclude`, `[history]`, `[review] dir`) and the blame ignore file.
- **Breaking:** `merge-method = "rebase"` is no longer supported (a configuration error): the merge or squash commit that lands a pull request declares its lines. Merge and squash commits were always read alike, so `merge-method = "merge"` or `"squash"` decides nothing; it is accepted with a note asking to remove it.
- **Breaking, levels:** AI reviews of a line count only in the order they were recorded; "the review of newer content wins" is gone. A review of older content recorded later (`attest --at`) counts after an earlier one, on the lines its content had: a line changed since keeps the other review.
- **Breaking:** release-branch mode is removed: `--landed` always takes `HEAD`'s first-parent history as the default branch's. On a release branch, a merge that syncs the default branch owns what it brings in.
- `gc` counts only the commit that owns a line: a `[[commits]]` entry for a commit inside a merged pull request covers no line, as such a commit declares nothing.
- The notes about what merges brought in are gone (a `git pull` merge with commits inside that declare levels, a pull request merged into another that declared a higher generation); a revert is noted by the reverting commit's own message. The levels are the same; one git call less per merge that owns lines, and the cache no longer stores what merges brought in (cache format 4).
- `badge --commits` reads the values of the policies before (`AI-Review: A-`, `AI-Verification: V0`–`V3`) as `lint` does: they are no levels, so that axis is unknown.

## 0.28.9

A simplification of the core, without new behaviour: code that no longer had a use is gone, and each rule that two or three parts of aisignoff applied in their own way (and that had started to drift apart) is written once. The code is about as long as before, since the shared parts are documented where they are.

- One rule decides whether a record covers no line, for `gc`, for a record file a change deletes and for an entry of `SIGNOFF.toml` a change removes; one lookup finds the default branch, for `lint` and `badge --commits` (which now also follows origin's default branch and GitHub's event, as `lint` does); one reader for git's lists of changes; one check of a new declaration (the hard rules, then the gate), for the description, a correction and each line; one reading of the "AI-Review-Findings:" line before the merge and in history.
- `badge --commits` no longer counts an AI review that names no reviewer separately in its summary: like every other value that breaks a hard rule, it is counted as unknown on its axis.
- Removed: code for git older than 2.34 (which aisignoff refuses), the special case for the merge preview in the check of the branch's generations (its message declares nothing), and fields and helpers that nothing used.

## 0.28.8

The fixes of the review of 0.28.7 against the draft 1.0 contract by GPT Sol 6.2 ([reviews/2026-12-03-v0.28.7-contract-sol.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-03-v0.28.7-contract-sol.md)).

- **Levels:** moving the review folder kept the place of only one of two record files with the same content (0.28.7): the other one counted as recorded by the move, so an older review could become the newest one and clear a critical finding. Each moved record file keeps its own place, the one of the same file name first.
- **Levels:** a whole-file review of content found on a merged branch covered every line written before that content, also a line the branch had dropped and the merge kept, so a clean review cleared that line's finding. It covers the lines that content has.
- **Pull request check:** a merge of the change's own at the tip of its branch, with the default branch as its first parent, was taken for the CI run's merge preview and skipped, so a G0 description passed for a G3 merge. Only a merge checked with `--base HEAD^1`, or GitHub's merge preview, is skipped.
- **Levels:** an AI review box with a word that starts with "Model" (`Models supported: example`) took the text after it for the reviewer. Only the word `Model` on its own names one; the contract and the exact form say so.
- Fixed: with the blame cache, a repository in a folder whose name isn't ASCII (`café/`) failed under the C locale (exit code `3`): git's output is read as UTF-8, not in the locale's encoding, also for the project prefix and the repository's top.
- Added: `report --json` and `report --tree --json` have `problems`, what `lint` reports about the repository rather than a file (a record that names a commit that doesn't exist), so that a consumer of the JSON sees what makes `lint` fail.
- Fixed: `badge --commits` accepted a `require-trailers-since` that names a commit outside the default branch, which `lint` refuses (exit code `2`).
- Docs: the exact form said that a landed commit by a bot without "Responsible person" is an error, the contract that its author is taken as written, which `lint` does. The exact form says so too. The contract says how a moved record file keeps its place.

## 0.28.7

The fixes of the review of the whole codebase at 0.28.6 by GPT Sol 6.2 ([reviews/2026-12-03-v0.28.6-sol.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-03-v0.28.6-sol.md)).

- **Pull request check:** a merge inside the branch (a pull request merged into this one) that said a higher `AI-Generation` than the description was skipped, so a G0 description passed for G3 lines. Only the merge preview of the CI run is skipped.
- **Gate:** a record file under the name of one that `gc` had deleted counted as landed, so the new review skipped the gate's checks (an A2 by a tier-1 reviewer passed). A record file has landed only if the default branch has it.
- **Levels:** a record file's place in the order of the reviews came from the first commit that added its content anywhere, so a draft committed outside the review folder could move a review that lands later before an earlier one, and its findings were lost (F3 back to F0). A record file keeps an earlier place only when it was moved in one commit from the review folder of that time.
- **Levels:** a binary or empty file or symlink renamed into a project below the top of the repository from outside it was given to the renaming commit when that project was reported, and the shared cache passed that on to the report of the whole repository. Renames are followed with names from the top of the repository; the cache format changes, so cached owners are worked out again.
- Fixed: a review of the file that took a path another file was renamed away from counted for no line after the next edit of the file. It counts when its content was at that path after the rename.
- **Records:** the pull request check let a change remove the correction of a commit whose lines are in excluded files, which `gc` keeps (they come back when the exclusion is lifted). It decides as `gc` does.
- Fixed: `attest -a` judged the reviewer by the gate's rule for `**`, not the rule of the attested files, and refused a review that the pull request check accepts. It checks the files given, or those the commit changed.
- **Example workflows:** the signoff request workflow started a dispatched workflow without the `pull-request` input (`signoff-badges.yml`) when it refused the input, and that check passed before the requester signed off. It no longer starts such a workflow, and reports an error.
- **Example workflows:** they read the organisation's default gate without a token, so a busy runner could hit GitHub's rate limit, and `lint` stopped with exit code `2`. They pass the job's token as `GH_TOKEN`.

## 0.28.6

The fixes of the release-readiness review of 0.28.5 by GPT Astra 6.2 ([reviews/2026-12-02-v0.28.5-contract.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-02-v0.28.5-contract.md)).

- **Levels:** two project folders whose names differ only by leading spaces (`pkg` and ` pkg`) shared a cache key, since git's project prefix was stripped of its spaces: one project's report could show the other's levels. Only git's line end is removed.
- **Levels:** an exact rename of a binary or empty file or a symlink in a project below the top of the repository (a subfolder with its own `SIGNOFF.toml`) gave it to the renaming commit, which the history rules keep from it: git's names were compared with the project's.
- Fixed: git still read the personal ignore file (`~/.config/git/ignore`) without a global configuration, so the files to check, and `lint`'s exit code, depended on the machine. It is turned off like the rest of the user's configuration.
- **Levels:** a ticked AI review box of a landed message without "Model:" (`- [x] **A2** Model review completed`) took the box's own words for the reviewer, so an A2 passed without one. Only the text after "Model…:" names the reviewer. A numbered list item below a box (`1. …`) was joined to its text, and so to the reviewer's name; it starts something of its own.
- Fixed: `badge --commits` counted a commit whose names were left TODO (`Assisted-by: TODO`) with its levels, and left a commit with an invalid generation (`g3`) out of every badge. A name left TODO makes its axis unknown, and an invalid generation is unknown while the other axes count.
- Fixed: a file that is there but can't be read (no read permission) counted as zero lines, and `report` exited 0 with wrong totals. It is an error, exit code `2`. A tracked file that was deleted still counts as zero lines.
- Fixed: a review folder spelt with `.` or doubled slashes (`dir = "docs/./reviews"`) didn't match its files, so a report there needed a declaration. The setting is normalised once.
- Fixed: `badge --commits` didn't check the `[history]` settings that name something (`default-branch`, `ignore-revs-file`, `require-trailers-since`), and counted on a configuration that is wrong; like the other commands, it exits with `2`.
- Fixed: `attest --commit` wrote a record of a commit inside a merged branch, which the next `lint` refused. It refuses such a commit before writing: name the merge or squash commit.
- Fixed: `pr-body --model` with two models without a box of their own put only the first into the box Other. The box lists both, separated by commas.

## 0.28.5

The fixes of an independent review of the whole codebase at 0.28.4 (by Claude Opus 5.5, high effort; a review by GPT Sol 6.2 was stopped by OpenAI's content filter).

- **Gate:** `aisignoff init` wrote catch-all rules for `**` into the repository's gate file also with `inherit = true`. The repository's rules come after the organisation's and the last match counts, so they replaced every rule of the organisation's default (its minimum levels and path rules) in every repository that ran `init`. `init` writes them only when the organisation has no default, and else as comments. **Check the gate files written by `init` 0.28.0–0.28.4**: delete their `[[develop]]` and `[[review]]` rules for `**` where the organisation's default should apply.
- **Records:** a pull request could append a copy of an older `[[commits]]` or `[[attestations]]` entry of `SIGNOFF.toml`, or reorder entries, and the copy counted as landed: the gate, the refusal of AI reviews in `SIGNOFF.toml` and the add-only check were skipped, though the copy, as the last entry, decided the levels. The base branch's entries are matched in their order: a copied or moved entry is new, and moving one counts as removing it.
- Fixed: an attestation of a path that was renamed away and taken again (a shim left at the old name, or a file renamed back and edited) was a `lint` error that no pull request could clear, since records are add-only and the entry wasn't "covering no line". It counts for no line, with a warning, and `gc` may delete it.
- **Gate:** an `Assisted-by` value that lists several models (`A (X) [effort=high], B (Y)`, as an Other box with two models reads) was judged by its first model only: the second escaped `[[develop]] min-tier` and could review the change as "a different model". Every model of the value is a writer. A writer the ranking doesn't know (`claude-opus-6`) is compared with the reviewer by its words.
- Fixed: moving the review folder (`[review] dir`) dated every record file to the commit that moved it, so the order of the reviews became the order of the file names, and an earlier review's findings could replace a later one's. A record file keeps the place of the commit that first added its content.

## 0.28.4

The fixes of two independent reviews of 0.28.3 (by Claude Opus 5.5, high effort: one of the core logic, one of the commands and the pull request check).

- **Gate:** a pull request that deleted or reordered annotations handed files to a weaker annotation, and passed: only the annotations it added or edited were checked. Every file that `SIGNOFF.toml` declares differently than on the base branch is checked now, with the annotation that declares it.
- **Records are add-only:** a pull request could remove a `[[commits]]` or `[[attestations]]` entry of `SIGNOFF.toml` that still covered lines, and lower or raise their levels (a correction gone put a commit's message back). It can only remove entries that cover no line, as `aisignoff gc` does.
- **Levels:** a whole-file attestation moved to another file that was later renamed into the attested path (`main.py` renamed away, `main_new.py` renamed to `main.py`). An attestation of a path that was renamed away and is taken again is reported, unless it checked the current content.
- Fixed: a record file that a review added in the commit that also deleted a similar one (`gc` and `attest` in one review) was read as a rename by git, so it never counted as landed: `lint` of the default branch failed and its review sorted as the newest.
- Security: the blame ignore file was read through a symbolic link, and every line that isn't a commit was repeated in the output, so a pull request could show the lines of any file outside the project in the output. A linked file is a configuration error, `ignore-revs-file` must be a relative path inside the project, and a line that doesn't look like a revision is shown by its number only.
- Fixed: a `[[commits]]` correction (and `aisignoff correct`) was checked by the gate as a whole new declaration, so correcting the human review of a commit whose writer is no longer in the ranking was refused. The gate judges only the axes a correction sets.
- Fixed: `lint --declare-from --base main` on a branch whose base is in the default branch only through a merge it doesn't have (a stacked branch after its parent was merged with a merge commit) dropped the description and passed. It fails and asks for the merge preview.
- Fixed: `annotate`, `attest -H`, `correct`, `gc`, `init` and `guide --agents-md` rewrote a file with CRLF line ends as LF, also when the message said the file was left unchanged. They keep the file's line ends, and restore it byte for byte.
- Docs: the example Pages workflow said a private repository's Pages site is visible only to people with access; it is public unless GitHub Enterprise Cloud restricts it.

## 0.28.3

The fixes of the independent review of the whole codebase at 0.28.2 ([reviews/2026-12-01-v0.28.2-astra.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-01-v0.28.2-astra.md)).

- Fixed: `guide --agents-md` and `init` still took a begin marker shown in a fenced code example of `AGENTS.md` for the section's, and deleted the project's text up to the real end marker. Markers count outside fenced code blocks only, and the begin marker closest before the end marker counts.
- **Levels:** a binary or empty file or a symlink whose name looks like a pattern (`sample[1]`) took the owner of another file it matched (`sample1`): git reads every file name as a name now, never as a pattern.
- Fixed: the gate checked an annotation that a pull request adds by the spelling of its pattern, so `docs/**` passed a rule for `docs/a` that `docs/a` failed. It checks the files the annotation covers.
- Fixed: a rule for the files of the root (`path = "*"`) applied to the pull request's description as a whole; only the rules for `**` do.
- Fixed: a network error of `gh` whose text contained "404" (a host name) was taken for a missing organisation default, so the gate went on without it. Only GitHub's own "Not Found" answer is a missing file.
- Fixed: without `SIGNOFF.toml`, `lint --declare-from --base` accepted a base that isn't a commit and didn't apply the gate's path rules to the files of the change.
- Fixed: `pr-body --model` ticked the first matching box, not the most specific one (`Writer 6` for `Writer 6.2.1` where the template has `Writer 6.2`).
- Fixed: `diff --declare-from` without `[history]` gave the description's levels to the added lines of a file under `precedence = "override"`, which keeps its annotation's.
- Fixed: `badge --commits` counted a level whose names the hard rules need but the commit doesn't give (H3 without `Reviewed-by`) as declared; it counts as unknown, as `lint` reads it. The commits of the policies before (`AI-Review: A-`, V0–V3) are counted as before.
- Fixed: a review that a pull request adds was checked by the gate only when it gave the line's highest AI level, so a weaker new review next to a stronger old one passed and still set the findings. Every new review of a line is checked on its own.
- Security: `pr-body` showed a remote URL in a message with its user and password or token; it leaves them out.
- Fixed: a level of a gate rule that isn't a string (`min-human = ["H1"]`) ended with an internal error; it is a configuration error. In the HTML report, a file named `constructor` (or another property of JavaScript's objects) lost its source view.
- **Removed:** the example of the `@signoff` assistant (`examples/workflows/signoff-assistant.yml`) and its tests, which needed the Claude SDK. Its maintained version is in [industrial-math/agent](https://github.com/industrial-math/agent) (`scripts/signoff/`). The example signoff request workflow no longer has a `workflow_call` trigger for it.
- Docs: the reviewer's guide takes "capable" from the gate's ranking instead of a fixed table. Pages that still said `lint --strict` fails on reverts and similar notes, that `lint` applies the policy, or that version 3 is read, say what the code does. The signoff request form offers only A0 for the AI review, as its workflow accepts.

## 0.28.2

The effort, without editing a template by hand.

- Added: `default-effort` for a model of the gate's ranking: what a name without an effort counts as (else the model's smallest tier). The template's comment and the guides say it.
- Added: `aisignoff pr-body --model NAME [--effort EFFORT]` ticks the box of a model and fills in its effort, from `--effort`, `AISIGNOFF_EFFORT` or `CLAUDE_EFFORT` (which Claude Code sets for the commands it runs); a model without a box goes into the box Other, or the `Assisted-by` line of the fallback.
- Docs: the guides tell agents where their effort is (`CLAUDE_EFFORT` in Claude Code, `model_reasoning_effort` in Codex's `config.toml`, `AISIGNOFF_EFFORT` for any tool) and to open the pull request with `pr-body --model`.

## 0.28.1

The fixes of the independent review of 0.28.0 ([reviews/2026-12-01-v0.28.0-sol.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-01-v0.28.0-sol.md)).

- Fixed: a review pull request failed the gate on the history of the lines it records a review for: the names of their writers (as the ranking didn't know them, or as written before it existed) and their human review were judged by today's rules. The gate judges only the review there; a writer the ranking knows still sets the tier the reviewer needs.
- Fixed: an A2 or A3 by the model that wrote the content together with a weaker other model passed, since the tier and the "another model" were checked of different reviewers. One reviewer has to be both.
- Fixed: the gate read the rules of the branch where the change forked from it, so a rule tightened since didn't apply. It reads the branch as it is now (`--base`, or the default branch's tip).
- Fixed: in a repository without `[history]`, and for files under `precedence = "override"`, the path rules didn't apply: each such file is checked with its path's rules against the description. An annotation or a `[[commits]]` entry that a pull request adds is checked against the gate too, and `annotate`, `attest` and `correct` check what they write (with a note when the organisation's default can't be read).
- Added: `inherit = "required"` in `.github/aisignoff-gate.toml`: the organisation's default must be readable, so that a 404 for a token that may not read it stops the check instead of dropping the rules.
- Fixed: a `path` of a gate rule that isn't a string or a list ended with an internal error; it is a configuration error. `init` created `SIGNOFF.toml` and then stopped when `.github` wasn't a folder; it checks that first.
- Docs: the guides name models with version and effort in their examples. The known limitations say that a landed commit whose old template's A2 box is ticked without a model fails `lint` since 0.28.0, and how to settle it.

## 0.28.0

The gate: the check before the merge gets rules of its own, which a repository and its organisation can change at any time without touching the check of history. See [The gate](gate.md) and [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-028-the-gate).

- Added: the gate's rules, in `.github/aisignoff-gate.toml` (the default branch's) on top of the organisation's default `aisignoff/gate.toml` in its `.github` repository. A **ranking** gives each model environment (name, vendor, version, effort) one tier: the digits of a version that are given are fixed, the others open, and the most specific entry counts; efforts not listed may not be used. **Rules by path**, the last match counting: `[[develop]]` sets the tier the models of `Assisted-by` need, `[[review]]` the tier a reviewer needs (`min-tier`, and `tier-diff` over the writer's highest tier) and minimum levels (`min-human`, `min-ai`). Both files together need a rule for `**` of each kind; without any `[[model]]`, only the minimum levels are checked. Checked before the merge only: the description, the lines a change adds, the record files a review adds.
- Added: `[[review]]` takes `min-tier` and `tier-diff` by review level (`{ A1 = 0, A2 = 2, A3 = 2 }`), and "a capable model" of A2 and A3 is what these rules require: the rules `init` writes require tier 2 for A2 and A3. No tiers are built into aisignoff; the levels page no longer defines capable by fixed tiers.
- Added: models are named with their tuning in square brackets, `Claude Opus 6 (Anthropic) [effort=high]`, also in a template's model boxes. Without an effort, the model's smallest tier counts. With a ranking, A2 and A3 compare models by the ranking instead of by the words of their names.
- Added: `aisignoff template` writes the pull request template with one model box per model of the ranking. `init` writes `.github/aisignoff-gate.toml` with the rules for `**`. The agents' guides list the gate's models, tiers and rules.
- **Deprecated:** `[policy]` in `SIGNOFF.toml`: minimum levels belong to the gate's `[[review]]` rules. A `[policy]` is still read, and checked before the merge only.
- **Changed:** `lint` of what has landed no longer applies minimum levels (a `[policy]`): only the gate does, so tightening them can't break the check of history. A `[[commits]]` entry that a change adds is checked against them before the merge.
- **Removed:** `SIGNOFF.toml` `version = 3` (deprecated in 0.27.0) is no longer read: a configuration error that says to convert it with aisignoff 0.27.0 and its `examples/convert-to-version-4.py`. That script and the other ones for old migrations (`inline-tags-to-toml.py`, `unfreeze.py`, `freeze-from-0.11.py`) are removed from `examples/`; [Upgrading](migrating.md) links their versions of 0.27.0. So is the reading of the old pull request template, whose ticked A1 box ("its own work") was read as A0 in a landed commit: it reads as today's A1 (**Levels**, only for such commits).
- **Changed:** `lint` no longer judges the words of history: undeclared commits that look like pull requests, reverts, `git pull` merges, a merge that declares less than one inside it, and a misspelt findings line are notes, which `lint --strict` doesn't fail on. A record file's report is checked when the record is added (the gate), no longer after it has landed, so moving or deleting a report later doesn't fail `lint`.
- Docs: the record and the gate are the two layers of aisignoff ([The gate](gate.md)); the contract freezes the record, and covers the gate only as far as its commands and file format go.

## 0.27.0

Restrictions before 1.0, from the design review of 0.26.1 ([reports/2026-12-01-known-limitations.md](https://github.com/industrial-math/aisignoff/blob/main/reports/2026-12-01-known-limitations.md)): rules that kept producing edge cases are made smaller, and what they can't do is documented. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-027-only-the-landing-commit-declares-ai-reviews-only-in-the-review-folder). It also has the fixes of the independent review of the whole codebase that followed ([reviews/2026-12-01-v0.27.0-astra.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-01-v0.27.0-astra.md)), which were made before it was published; the findings that the [Known limitations](limitations.md) describe are documented there instead. This is the version for the trial before 1.0.

- **Levels:** only the commit that lands a pull request (its merge or squash commit) declares its lines. A commit inside a merge no longer raises the generation of the lines it wrote, and a `[[commits]]` entry for such a commit counts for nothing, with a warning. Merge and squash now give the same levels. Before the merge, a branch commit that says a higher `AI-Generation` than the description is an error of the pull request.
- **Levels:** AI reviews go only into record files of the review folder. A pull request that adds an AI review to `SIGNOFF.toml` (an `[[attestations]]` entry, or a `[[commits]]` entry with A1–A3) fails the check before the merge, and `attest --signoff -a`, `attest -H … -a …` and `correct -a A1`–`A3` are refused (`correct -a A0` takes a wrong review off). AI reviews that `SIGNOFF.toml` has already count before every record file, in their order in the file. Their order no longer comes from `git blame` of `SIGNOFF.toml`, so reformatting it can't change which review counts.
- **Levels:** `lint` checks declarations that have landed by the hard rules only: levels, required names, the policy. That a self-check isn't an AI review, that A2 and A3 name a model that didn't write the change, and that a bot can't be the responsible person judge words; they are checked before the merge (the description, the lines of a change, the commands that write a declaration), never again in history. A release that recognises more names never fails history. `badge --commits` counts the same way: an AI review that names no reviewer is unknown, the rest as declared.
- **Changed:** git runs without the user's and the system's configuration (`GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM`, and none from the environment); the user's `safe.directory` is passed on.
- **Deprecated:** `SIGNOFF.toml` `version = 3`, its AI review scale and its pull request template. `lint` notes it.
- Changed: the signoff request and `@signoff` assistant examples no longer record AI reviews.
- Added: two guards in the tests. The check before the merge shows the levels that land, for merge and squash, over the cases of the earlier reviews; and aisignoff's own history gives the same result with and without the blame cache.
- Docs: a [Known limitations](limitations.md) page. The contract no longer freezes the model-name algorithm; it lists the features that aren't covered by the 1.0 promise (release branches, `merge-method = "rebase"`, the V0–V3 counts of `badge --commits`) and the deprecated version 3.
- Fixed: `guide --agents-md` and `init` took a mention of the aisignoff marker in `AGENTS.md` or `CLAUDE.md` (inline, or in a code example) for the start of the section, and a second refresh deleted the project's text between it and the section's end. The markers count only on lines of their own.
- **Levels:** a review pull request could record an A2 or A3 review by a model that wrote the lines it covers, which a pull request description can't: the lines whose AI review a record file of the change gives are checked as at the gate, against the model that wrote them.
- Fixed: `report --html --with-source` read a file below a symbolically linked folder, which may be outside the project. Such a file is no file of the repository, and its text isn't embedded.
- **Levels:** a local branch named `main` or `master` was taken for the default branch when `origin` named the other one, so a feature branch with that name counted as landed and passed the check before the merge. The branch `origin` (or GitHub's event) names is the default branch; without one, the first of `main` and `master` that exists.
- Fixed: a personal excludes file (`core.excludesFile` of the user's configuration) hid files from `lint`. Files are listed with the repository's own ignore rules only, as the history is read.
- Fixed: `annotate` on a symbolic link that points to the project root wrote `**`, declaring every file. A symbolic link in the project is a file of its own.
- Fixed: the lines of a change that no description declares yet failed plain `lint` when no annotation matched them and no commit of the change declared anything; they fail nothing on their own (contract 5.7), as when a commit did.
- Fixed: the file-level `Findings` of `report --json` with `[history]` came from the errors of the file's other parts, so a file whose largest part was F3 could show F-. It is the largest part's, as its other file-level keys.
- Fixed: `correct` couldn't settle conflicting trailers of one axis (two `Human-Review` lines): the conflict was a problem of every axis. It belongs to its own axis now, and a correction of that axis settles it.
- Fixed: a commit of a pull request's branch that only deleted lines, with a higher `AI-Generation` than the description, passed the check before the merge. The check is of the change's commits, not of the lines they left.
- **Levels:** a commit that changed only the mode (the executable bit) of a binary or empty file or a symlink took it over. Its owner is the commit that last changed its content.
- Fixed: a record file whose name git quotes (a `"` in it) counted as not landed after the merge, so `lint` failed it.
- Fixed: the folder report's line view said "unchanged" for a file from which lines were only removed.
- Fixed: the example lint workflow, started by the signoff request workflow, passed before the requester signed off: the request workflow passes the pull request's number, and the lint workflow checks its description. The signoff request form and the `@signoff` assistant refuse an AI review of A1–A3 for every kind of request.
- Docs: the contract, "One owner per line", the quick start, the findings, `badge --commits`, `attest --help` and a lint warning no longer describe the rules before 0.27 (a raise inside a merge, AI reviews in `SIGNOFF.toml`, the word checks in history). The known limitations add the review of restored content and two limits of `version = 3`. The guard of the tests compares errors too.

## 0.26.1

The fixes of the independent review of 0.26.0 ([reviews/2026-12-01-v0.26.0-sol.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-12-01-v0.26.0-sol.md)): two regressions of 0.26.0 and the gaps of its fixes.

- **Levels:** an attestation written as an inline array in `SIGNOFF.toml` (`attestations = [{ … }]`), which has landed but can't be told apart by line, counted after the reviews recorded later on the same content (since 0.26.0), so a later critical finding showed as F0. It counts in the order of recording again, before the record files.
- **Levels:** a binary or empty file or a symlink renamed without a change onto a name that another file had inside the merge that landed it took that file's generation (since 0.26.0). The unit is found inside the merge by its content now, and a commit inside the merge that only renamed it leaves it to the commit that wrote it, which also raised nothing before.
- **Levels:** a tool written in front of the model (`Cursor (Claude Opus)`, `Cursor (GPT Sol)`) made different models the same (since 0.26.0): the model in brackets counts, the tool is a filler word like a vendor. An A2 or A3 whose reviewers are only models that wrote the change, and lines that name no model, is an error, as when all of them are the writing model.
- Fixed: a landed bot commit without a `Responsible person` made all three axes undeclared in reports and badges; only its human review is.
- Fixed: `correct` checked the corrected declaration without the commit's earlier `[[commits]]` entries, so it refused a second correction for what the first one had fixed (and let an invalid one through); and it ended with an internal error on a commit message that isn't UTF-8.
- Fixed: `attest --to` wrote a record file that git ignores, which is never read; it is refused. A dangling symbolic link that git ignores in the review folder no longer stops every command. The record files of a project in a folder whose name starts with a space were not read.
- Fixed: `badge --commits` counted the commits at hand in a shallow clone; it stops with exit code `2` there. The docs say which commands a shallow clone stops: those that work out lines, and `badge --commits`.
- Fixed: a badge or report written to a named pipe replaced the pipe with a file; it is written into it.
- Fixed: a message that couldn't be written to stderr gave exit code `120`; it is `2`. `report --html` takes file names in another encoding, shown with the replacement character.
- Docs: the JSON reference says how a pull request's findings value is shown, and the command reference what `badge --commits` counts as unknown.

## 0.26.0

The fixes of the 1.0 readiness review of 0.25.2 ([reviews/2026-11-30-v0.25.2-1.0-opus.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-30-v0.25.2-1.0-opus.md)). The sections follow the [1.0 contract](contract.md): **Levels** lists the fixes that change the levels or findings of existing lines.

- **Levels:** the review a line's owner declares counted as older than every attestation when the findings level was worked out. It is now ordered like an attestation: by how new the content it saw was, and when it was recorded, by the owner or, for an `AI-Review` of a `[[commits]]` entry, by the commit that added the entry. Findings change where an owner's review, or such an entry, came after an attestation of the same lines: a revert to content reviewed earlier, or an entry that restates a review, no longer hides the newer finding (an open critical one showed as F0).
- **Levels:** a binary or empty file or a symlink that a merge commit landed took the merge's generation, while the commit inside the merge that wrote it raised it before the merge (as for the lines of a text file). It is raised after the merge too now, so the check before the merge and the history agree.
- **Levels:** the human review of the ticked boxes in a landed commit whose author is a bot (a pull request that a bot opened, squashed) was by the bot. It is by the `Responsible person: @login` the message names, as before the merge; without one, that review is an error. A landed commit like that is settled with a `[[commits]]` entry that gives `Human-Review` and `Reviewed-by`.
- **Levels:** model names are compared without the provider in brackets, as the docs say: `Claude Opus 5.5 (Amazon Bedrock)`, `(Google Vertex AI)`, `(OpenRouter)` or `via AWS Bedrock` name the model of `Claude Opus 5.5 (Anthropic)`, so an A2 or A3 by them is an error (a new session of the same model, A1). An A2 or A3 whose `AI-Reviewed-by` names no model at all (`Anthropic, reviews/x.md`) is an error too.
- **Levels:** self-checks are recognised with any hyphen (`same-session`, `self‑check`), and "unlike the generating session" isn't one.
- Fixed: "Key: value" lines next to a pull request template of which no level box is ticked were "both trailers and ticked checkboxes". They declare on their own; only ticked boxes next to key lines are an error.
- Fixed: the model boxes counted from the first generation box, not the last; a key line or the findings line right below a box was joined to its text (the findings line became part of the reviewer's name), and a wrapped line below a model box dropped the model.
- Fixed: `annotate`, `attest`, `correct` and `init` emptied `SIGNOFF.toml` (or left an empty record file) when a name or a file name wasn't UTF-8, and ended with an internal error. They refuse such text with exit code `2` and write files all or nothing.
- Fixed: a record file of the review folder, or the folder itself, could be a symbolic link, through which a change outside the add-only folder rewrote a review. That is a configuration error now (exit code `2`). A record file that git ignores, a file of one machine only, is no longer read. `[review] dir = "."` (the project root) is refused.
- Fixed: a commit message, an author or a file name that isn't UTF-8 made `report --json` and `lint` end with an internal error, or write JSON that wasn't UTF-8, depending on the locale. The output is UTF-8 whatever the locale, with such bytes written as escapes.
- Fixed: more of the machine's git configuration could change the levels or stop a run: `diff.renameLimit` and `i18n.logOutputEncoding` are pinned, a `blame.ignoreRevsFile` of the user's configuration that names no file no longer stops every history command, and grafts are ignored like replace refs.
- **Breaking:** with `[history]`, a shallow clone stops every command with exit code `2`. `lint` failed with `1`, the code of a failed check, and `report` and `badge` used the file-level declarations, so a badge job without `fetch-depth: 0` published the wrong levels.
- Fixed: `badge --commits` counted an A2 or A3 that names no reviewing model, and levels in lower case (`g3`), which `lint` rejects; they count as unknown.
- Fixed: exit codes. Output that can't be written exits with `2` (it gave `120`, or `0` from `guide`), a closed standard output no longer ends in an internal error, Ctrl-C exits with `130` without a traceback, `pr-body` with a template that isn't UTF-8 exits with `2`, and a `SIGNOFF.toml` that is a dangling symbolic link is a configuration error.
- Fixed: `correct` wrote entries that `lint` then rejected (`correct HEAD -g G1` without `Assisted-by`); it checks the corrected declaration first. `attest -a A0` is refused: A0 records no review.
- Fixed: the order of `lint`'s warnings about commits depended on the threads; they are listed newest commit first.
- Changed: the findings value of a description shows in lower case in `--json` (`**Minor.**` is `minor`), and git's errors name the git command instead of `-c`.
- Docs: the contract and "The exact form" say what the code does where they didn't: the findings line's looser form, an empty level line next to a filled one, wrapped box lines, the old template's A1 box in a landed commit, `pr-body` and the variables it reads, exit codes `2` for a shallow clone and `130`, symbolic links and ignored files in the review folder, clean filters for content that isn't committed. The JSON reference describes the file nodes of `report --tree --json` and which part the file-level values of `report --json` come from; the glob reference lists the literal characters.

## 0.25.2

- Added: `aisignoff pr-body` adds the line `Responsible person: @login` that a pull request opened by a bot account needs: with `--responsible LOGIN`, with a placeholder to fill in with `--bot`, and on its own when `gh` is signed in as a bot or a GitHub App. It goes below the template's comment that asks for it, else at the end, also of the fallback, and not when the text has one.
- Docs: the developer's guide (`aisignoff guide --role dev`) says that a pull request opened by a bot account names the human who reviews it on a `Responsible person` line. The rule was only in the documentation, so agents that had only the guide left it out.

## 0.25.1

- Added: `aisignoff pr-body` prints the pull request template GitHub would use, so that an agent that opens a pull request with `gh pr create --body` or the API, where GitHub fills in no template, starts from the same form a person does. It takes the repository's own template (`.github/`, the root or `docs/`, any case, or a `PULL_REQUEST_TEMPLATE/` folder with `--template NAME`), else the default in the `.github` repository of the owner the git remote names, and without either, or offline, prints the declaration as "Key: value" lines. The developer's guide (`aisignoff guide --role dev`) points at it.

## 0.25.0

The fixes of the independent review of 0.24.0 ([reviews/2026-11-27-v0.24.0-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-27-v0.24.0-codex.md)) and the two counts left from the review of 0.23.0.

- Fixed: `badge --commits` read every commit message on today's scale, as written. In a repository with `version = 3` an `AI-Review: A1` trailer, the self-check of the scale before version 4, counted as an independent review, where the file badges count A0. Now the repository's scale and its `[[commits]]` entries count, an AI review whose reviewer is only a self-check counts as A0 and an A2 or A3 by only a model that wrote the change as A1, as the definitions say, and the job summary says how the levels were counted.
- Fixed: `badge --commits` counted the last of two conflicting levels in one message (`Human-Review: H0` and `H3` as H3), which `lint` rejects. That axis counts as `unknown` now, with a warning; the generation badge has an `unknown` share for it.
- Fixed: `diff` counted a symlink by the lines of its target text, so retargeting a link from a three-line target counted two removed and two added units. A symlink is one unit, as in the history.
- Fixed: a binary version replaced by text with only an insertion before it (the NUL moved past the probe) counted no removal; the binary version counts as one removed unit.
- Docs: how a pull request removes an unknown key from the default branch's `SIGNOFF.toml` (the check before the merge reads the default branch's rules, so a maintainer merges it past the check).

## 0.24.0

Badges of the merged changes, for the organisation's *Signoff-Badges* workflow, which counted them with its own parser.

- Added: `aisignoff badge --commits` counts the declarations of the commits on `HEAD`'s first-parent history (merged pull requests) instead of the files, and writes `ai-generation.json`, `ai-human-review.json` and `ai-review.json`, with the names, labels and colours *Signoff-Badges* publishes. It needs no `SIGNOFF.toml`. `--markdown` prints a summary for the job summary. A message is read as everywhere else in aisignoff, so the badges now agree with the check before the merge where the workflow's parser didn't: the highest ticked human review box counts (the workflow counted `unknown` when a lower box was left unticked), and "Key: value" lines count wherever they are in the message, not only in its last paragraph. The `AI-Verification: V0`–`V3` lines of the first policy and `AI-Review: A-` are still counted as the workflow did.
- The example workflows, the CI and docs workflows and the docs use the current major versions of the GitHub actions (`actions/checkout@v7`, `actions/setup-python@v7`, `actions/cache@v6`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`, `actions/create-github-app-token@v3`).

## 0.23.0

The fixes of the independent review of 0.22.0 ([reviews/2026-11-25-v0.22.0-fable.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-25-v0.22.0-fable.md)).

- Fixed: `diff.interHunkContext` in the git configuration, or `GIT_DIFF_OPTS` in the environment, joined or widened the hunks that aisignoff reads as a change's lines, so lines next to an edit took the change's levels before the merge. Both are kept out now. Levels change only before the merge, and only where one of them was set.
- Fixed: a file that git converts (`working-tree-encoding`, a filter such as Git LFS) and that a change edits, adds or renames was one unit before the merge and lines after it. It is read from `HEAD`'s blob when the work tree is as committed, as in a pull request's CI run.
- Fixed: `diff` without `[history]` or for a file under `precedence = "override"`, and `report --html --since`, counted every removed line of a binary file replaced with text; the binary version counts as one removed unit everywhere, as with `[history]` since 0.22.0.
- Fixed: a `HEAD` whose commit git can't read (a corrupt or missing object) passed `lint` as a repository without commits; it is a configuration error now (exit code `2`).
- Fixed: an `AGENTS.md` or `CLAUDE.md` that isn't UTF-8 made `guide --agents-md` and `init` end with an internal error (exit code `3`), `init` after it had written `SIGNOFF.toml`. They exit with `2` and a message, and `init` writes nothing then.
- Fixed: with `ignore-whitespace` (the default), `diff` counted a whitespace-only change as an added line, while the line keeps its owner. It compares with `-w` too now.
- The unknown-key messages of `[policy]` and of record files say that the key is a typo or a key of a newer aisignoff, as the others do.
- Docs: the contract and "The exact form" no longer say that a ticked human review box above an unticked one is an error (the highest ticked box counts, as everywhere else), that git's version is checked at the start of every command (it is checked wherever history is read), or that a key line needs a space after the colon.

## 0.22.0

The decisions D2 and D6 of the [1.0 contract](contract.md#decisions): keys, and a text file after a binary version of it.

- **Breaking:** every key of `SIGNOFF.toml` must be understood. An unknown key at the top level, in `[history]` or in `[review]` is a configuration error (exit code `2`), as it already was in entries, record files and `[policy]`. Before, it was a warning, so a typo such as `ignore-whitespce = false` passed plain `lint` and silently changed the levels. The message says that the key is a typo or a key of a newer aisignoff.
- Added: `requires-aisignoff = "X.Y"` at the top level of `SIGNOFF.toml`, the oldest release that understands the file. An older release stops with a message that names it, before it looks at the keys.
- **Breaking:** a text file's lines follow git's line diff also after a binary version of it, before the merge as after it. Before the merge, a text file that replaced a binary one counted as all new, while the landed history (`git blame`, which splits any content into lines) gave the lines it found in the binary version to the commit that added it, so the levels changed at the merge. Now both give those lines the levels of the commit that added the binary version, and `aisignoff diff` counts the binary version as one removed unit. A binary new side is still one unit.

## 0.21.0

The fixes of the [1.0 feasibility report](https://github.com/industrial-math/aisignoff/blob/main/reports/2026-11-25-1.0-feasibility.md): exit codes, the machine's git setup, and files that git converts.

- **Breaking:** aisignoff needs git 2.34 or later, and stops with exit code `2` on an older one. Before, git 2.23 to 2.30 ran without an error but read the order of record files and renames as empty, and the cache was off.
- **Breaking:** a `default-branch`, `ignore-revs-file` or `require-trailers-since` in `[history]` that names nothing (no such branch, file or commit of the default branch) is a configuration error, exit code `2`, for every command. Before, `lint` failed with `1` and `report` and `badge` went on with wrong data.
- **Breaking:** an internal error (a bug) exits with the new code `3`, with the traceback and where to report it, and a file that can't be read or written exits with `2` and a message. Before, both printed a traceback and exited with `1`, the code that says the declarations failed the check. A `SIGNOFF.toml` or record file that isn't UTF-8, or a `SIGNOFF.toml` that is a folder, is a configuration error.
- Fixed: the git configuration of the machine could change the levels of lines. `diff.indentHeuristic` is pinned, `git blame` runs with `--no-textconv` (a diff driver's text conversion moved lines, or stopped the run where git-crypt was locked), and replace refs (`refs/replace/`, local to a clone) are ignored. Levels change only where such a setting was in effect.
- Fixed: a file that git converts (`working-tree-encoding`, or a filter such as Git LFS) is read as git stores it. `diff` read the new side from the work tree, so a one-line edit of a UTF-16 file counted one added and three removed lines; a landed UTF-16 file was one binary unit instead of its lines.
- Fixed: a `SIGNOFF.toml` with a version above 4 says that it needs a newer aisignoff, instead of "'version = 4' is required".
- Fixed: the folder report's syntax colours took the language from the last word of a shebang line, so `#!/usr/bin/env -S python3 -X pycache_prefix=/tmp/sh` was Bash; the interpreter decides now.
- Fixed: `guide --skills DIR` resolved a relative `DIR` against `--root` instead of the current folder (the default, the repository's `.claude/skills`, is unchanged).
- Fixed: badge files are written as UTF-8 whatever the locale. `init` no longer suggests excluding `reviews/**`, which needs no declaration since 0.16.
- The blame cache is keyed by the git version too, so a CI cache written by another git isn't used.
- The docs give the exact form of "Key: value" lines and template boxes ([The exact form](history.md#the-exact-form)), and the rules of line resolution that were only in the code (binary content, renames of binary files, the order of reviews recorded in one commit, lines older than the history at hand). The JSON reference matches the output: `runs` is a list of pairs, the tree's `counts.*.files` are file counts, `diff`'s `before`/`after` are percentages, and `attested` has `commit` and `findings` for A1.

## 0.20.1

The fix of the major finding of the independent review of 0.20.0 ([reviews/2026-11-22-v0.20.0-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-22-v0.20.0-codex.md)): binary content near the probe boundaries.

- Fixed: a file with a NUL byte between git's 8,000-byte probe and aisignoff's 16 KiB one is binary to aisignoff, so one unit, but git shows a text patch of it. When a change replaced such a file with text, the lines git saw as unchanged kept the levels of the commit that added the binary file, and `diff` counted only the lines git changed. Which side of a change is binary now follows aisignoff's rule on both sides, whatever git's patch shows (also for a binary file that `.gitattributes` gives a text diff); a binary side is one unit, and every line of a text side is removed or added.
- Fixed: the old side of a change was checked for binary content in its first 16,384 characters, not bytes. A text file with a NUL byte past the first 16 KiB, after multi-byte characters, counted as binary there, so a one-line edit of a `-diff` file made all its lines the change's. The check now reads bytes, as for the new side.

## 0.20.0

Syntax colours in the folder report's line view.

- Added: syntax colours in the line view of `report --html --with-source`, like GitHub's in light and dark mode. The report inlines a bundle of [highlight.js](https://highlightjs.org) 11.11.1 (about 105 KB) for 24 languages, only when it embeds the files' text; `scripts/vendor_highlight.sh` rebuilds it.

## 0.19.4

The fix of the independent review of 0.19.3 ([reviews/2026-11-21-history-0193-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-21-history-0193-codex.md)): text files whose patch git leaves out.

- Fixed: a text file marked `-diff` or `binary` in `.gitattributes`, or given a diff driver with `binary = true`, counted as rewritten as a whole when one line of it changed (since 0.19.3; before, its changed lines could be the wrong ones). Its unchanged lines took the change's levels, and `diff` counted every line as removed and added. aisignoff now tells binary content from text by the content, as everywhere else, and reads the changed lines of such a text file from a text diff. A binary file replaced with text still counts as all new.
- Fixed: a `textconv` diff driver could move the changed lines. The changed lines are read from the file's own content.

## 0.19.3

The fixes of the independent reviews of 0.19.2 ([reviews/2026-11-21-pull57-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-21-pull57-codex.md)) and of `history.py` ([reviews/2026-11-21-history-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-21-history-codex.md)): a binary file replaced with text, and the cache.

- Fixed: when a change replaced a binary file with text, only the first line counted as the change's: the other lines took the levels of the commit that added the binary file. Every line of the text is now the change's, and `diff` counts all of them as added (and all the lines of a text file that a binary file replaces as removed).
- Fixed: the cache kept a stale commit for a binary or empty file or a symlink whose name starts with a newline. 0.19.2 dropped that first byte of the changed names.
- Fixed: after an upgrade to 0.19.2, a commit that 0.19.1 had cached wrongly for a file with a non-ASCII name was still used. The cache format changed: a cache from before 0.19.3 is not used, and the first run blames the whole history once. A CI cache restored by `restore-keys` needs no change.

## 0.19.2

The fixes of the independent review of the 0.19.1 codebase ([reviews/2026-11-21-full-codebase-codex.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-21-full-codebase-codex.md)): `gc` with quoted table headers, the cache and non-ASCII file names, symlinks, and empty files in `diff`.

- Fixed: `gc` could delete the wrong entry of `SIGNOFF.toml`. It didn't count an `[[attestations]]` or `[[commits]]` header with a quoted key, such as `[[ "attestations" ]]`, as an entry, so it deleted the table after it, and its check compared only the levels, so a live review that said the same as the dead one went instead (a reviewed file could drop from H3 to H1). `gc` now reads every header as TOML does, refuses entries it can't tell apart by line (an inline array) and leaves the file as it is, and checks the path, blob and commit of every entry it keeps before it writes.
- Fixed: with the cache, an edit of a binary or empty file or a symlink with a non-ASCII name kept the levels of the commit before it. The changed names are read as they are, not as git quotes them. A commit that only renamed such a file is also recognised now, so the file keeps the levels of the commit that last changed its content.
- Fixed: a symlink couldn't take a review of the whole file. `attest` hashed what it points to (or failed when that is missing), and `lint` called a review of a dangling symlink a record that covers no line. A symlink is now hashed as git stores it, its target text, whether or not the target exists.
- Fixed: `diff` didn't count an empty file as one unit once git tracked it: an empty file staged, committed or deleted counted as no line. It also counts the unit when an empty file gets lines or a file is emptied.

## 0.19.1

The fixes of the independent review of 0.19.0: the order of reviews after a revert, quoted table headers in `SIGNOFF.toml`, and `gc` with excluded files.

- Fixed: reverting an unrelated edit could clear a finding. A review saw the file as it was when it was recorded; when an edit was reverted later, the content it saw counted as the current file, so the review counted after a later review of the same lines and replaced its findings (a critical finding could show as F0). A version of the file now counts as new as when it was replaced, for reviews of a commit and of the whole file alike.
- Fixed: an `[[attestations]]` or `[[commits]]` header of `SIGNOFF.toml` with a quoted key, such as `[[ "attestations" ]]`, made the entries look as if they hadn't landed: a landed AI review from before findings failed `lint`, and the entries counted before the review folder, so an `attest --signoff` re-review didn't replace an earlier finding there. Quoted keys are read as TOML reads them. Entries that still can't be told apart by line (an inline array) have landed if the default branch's `SIGNOFF.toml` has them, and count before the review folder.
- Fixed: `gc` deleted the record of a commit that changed only a file that is now excluded, when the file was renamed since or the commit was the repository's first. The record now stays, and the lines keep their findings when the exclusion is lifted.

## 0.19.0

The fixes of the independent review of 0.18.0 ([reviews/2026-11-21-v0.18.md](https://github.com/industrial-math/aisignoff/blob/main/reviews/2026-11-21-v0.18.md)): the order of reviews, the protection of the review folder and the checks of the records. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-019-the-order-of-reviews).

- **Breaking:** AI reviews count in the order they were recorded, wherever they are: by the commit of the default branch that added the record file, or that added the entry to `SIGNOFF.toml`. Before, every entry of `SIGNOFF.toml` counted before every record file, so a re-review recorded with `attest --signoff` (the signoff request and `@signoff` workflows) could never clear a finding of the review folder. Levels of existing lines can change where both files review the same lines.
- **Breaking:** a review of a commit (`attest --commit`) no longer counts as the newest review. It saw the file as it was when it was recorded, so a review of the whole file recorded later counts after it. Before, an earlier commit review replaced the findings of a later whole-file review as soon as any other line of the file changed, so a critical finding could disappear.
- **Breaking:** `[review] dir` is protected in the check before the merge, like `exclude`: a pull request that changes it fails (`--allow-policy-change` lets it through). It decides which files need no declaration and which are add-only, so a pull request could leave code undeclared or rewrite an earlier review. The review folder of the base branch stays add-only even then.
- **Breaking:** only the `.toml` files directly in the review folder are record files. Files in its subfolders, such as the `pyproject.toml` of an A3 review's evidence, are never read; `lint` notes one that looks like a record file. Before, any TOML file below the folder stopped `lint` and `report` for the whole repository, and the add-only rule kept it there. `attest --to` names a file directly in the folder.
- **Breaking:** in the check before the merge, a record file the change adds names a report the change adds or modifies, or a link, like a pull request description. An earlier review's report or `README.md` no longer passes.
- **Breaking:** a change that adds a record file to the review folder and changes anything outside it fails the check before the merge. A record file next to the content raised the change's own lines without a review the check could see; a change's own AI review is declared in its description.
- **Breaking:** an AI review that a change adds to `SIGNOFF.toml` (an `[[attestations]]` entry, or a `[[commits]]` entry that gives `AI-Review`) is checked like a record file: A1–A3 give their findings, A2 and A3 a report that exists or a link. Entries that have landed are read as they are.
- Fixed: `gc` deleted the records of excluded files (and of commits that changed one), since excluded files are never resolved. They now stay, and keep their levels for when the exclusion is lifted.
- Fixed: for a record file that has landed, a missing report was reported as "isn't in this change: commit it with the pull request". It now says the report doesn't exist.
- Fixed: the check before the merge said that a change made by `aisignoff gc`, which only deletes record files, "only adds files to the review folder". It now says what the change does.
- The guides say that the check before the merge (not plain `lint`) fails a change that edits the review folder, that evidence goes into a subfolder, and that the dev agent never adds a record file.

## 0.18.0

Who writes what: `SIGNOFF.toml` is the file a person signs off, and the review folder holds the AI reviews. Agents no longer add to `SIGNOFF.toml`, and records that cover no line any more can be deleted. See [Who writes what](signoff-toml.md#who-writes-what) and [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-018-who-writes-what).

- **Breaking:** `attest -a` without `-H` writes a new record file in the review folder (`reviews/<date>-<commit or file>.toml`, or the one `--to` names) instead of appending to `SIGNOFF.toml`. `--signoff` appends it to `SIGNOFF.toml`, for a person who records it there; the signoff request and `@signoff` assistant examples pass it.
- New `aisignoff correct REV`: appends a `[[commits]]` entry to `SIGNOFF.toml`.
- New `aisignoff gc`: deletes the entries of `SIGNOFF.toml` and the record files of the review folder that cover no line any more (a deleted file, content that has changed since, a commit that owns no line). `lint` notes how many there are. The check before the merge lets a change delete such a record file from the add-only review folder.
- Fixed: an attestation of a file that was deleted since failed `lint`. In a record file of the review folder, which no change may edit, that could never be fixed. It now covers no line, which `lint` notes; an attestation of a path that was never in the history still fails.
- `guide --role dev` says that an agent never writes `SIGNOFF.toml`, and tells a person about a wrong declaration instead of correcting it.

## 0.17.0

Every line is worked out from the whole history again, and a cache makes that fast: `aisignoff freeze` and its snapshot are gone. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-017-no-snapshots).

- **Breaking:** `aisignoff freeze` and `SIGNOFF.snapshot.json` are removed. A snapshot kept the finished levels of every line, not the commit each line came from, so a review recorded after it missed the lines it was about: an attestation of a commit didn't reach them, and a whole-file review recorded before the freeze was applied again on top of it, which could replace newer findings (a major finding could show as F0 after a freeze). `lint` fails while a `SIGNOFF.snapshot.json` is there; [`unfreeze.py`](https://github.com/industrial-math/aisignoff/blob/main/examples/unfreeze.py) moves what it says into `SIGNOFF.toml` as `[[commits]]` entries and deletes it.
- New **blame cache** in `.git/aisignoff`: what `git blame` found at a commit of the default branch, so that the next run only blames the commits since. It holds facts about the history only, never levels, and gives the same results as a run without it; `AISIGNOFF_NO_CACHE=1` turns it off. On Django's history (1.1M lines), `lint` takes 7 s instead of 8 minutes, and 17 s after 300 new commits. Keep it in CI with `actions/cache`: see [The blame cache](cache.md).
- A `[[commits]]` entry for an old commit counts as soon as it lands; no `freeze --reset` is needed any more.
- A commit of the default branch whose message has the ticked boxes of the pull request template before version 4 is read as it was meant (its A1 box, the self-check, is A0) instead of failing. A pull request description with that template still fails.
- `[history] require-trailers-since` also accepts the commits up to it as they are: `lint` no longer warns that they look like pull requests and declare nothing. This replaces `freeze --allow-warnings` for that.
- A binary file or symlink that a commit only renamed keeps the levels of the commit that last changed its content.
- `convert-to-version-4.py` keeps the AI reviews of the commit messages so far with `[[commits]]` entries, instead of needing a snapshot first.

## 0.16.0

Reviews get rules of their own: a review is a record about the content, not content, so it lands in the review folder, needs no declaration, and never changes an earlier review. See [The review folder](history.md#the-review-folder).

- New **review folder** (`reviews/`, or `[review] dir`): its files need no declaration, as if excluded. A pull request that only adds files to it is a review, and its description needs no declaration.
- **Breaking:** the review folder is add-only. Before the merge, a change that modifies, deletes or renames a file in it fails, so an earlier review's report can no longer be replaced by a later one; record the later review in a new file. Files in `reviews/` that a repository declared are no longer declared; set `[review] dir = ""` to keep them.
- New **attestation files**: `.toml` files in the review folder with `[[attestations]]` tables, which record an AI review (A1–A3, its model and findings, nothing else) without touching `SIGNOFF.toml`. `lint` checks each entry like a reviewed pull request: its findings, and for A2 and A3 a report that exists or a link. Of two reviews of the same lines, the one added later counts.
- New **attestations of a commit**: `commit = "<sha>"` in place of `blob` covers only the lines that commit landed on the default branch and that are still there, in one file (`path`) or all of them. That is what a review of a pull request's diff covers, and a re-review of a fix attests the commit with the finding and the fix together.
- `attest --commit REV` writes such an entry, and `attest --to reviews/FILE.toml` writes a new attestation file instead of appending to `SIGNOFF.toml` (AI review only, never into a file that exists).
- `aisignoff guide --role review` explains the review pull request and the re-review of a fix; `--role dev` says that the author never touches the review folder and never clears a finding.

## 0.15.0

Back to 0.x: the format still changes almost every release, and 1.0 is kept for when it has stopped. 0.15.0 follows 1.0.0rc10 and has everything the release candidates have; they are yanked on PyPI. Pin `0.15.0` where you pinned a release candidate (a range such as `>=1.0.0rc6` doesn't include it). See [Versions](compatibility.md#versions).

- New `aisignoff guide --role dev|review`: a one-page brief for an AI agent that writes a change (what to declare, and that it never declares a review or findings for itself) or reviews one (read-only, the A1–A3 levels, the severity scale, the findings line and how it becomes F0–F3). The text comes with the installed version and ends with what the repository's `SIGNOFF.toml` sets. See [`guide`](commands.md#guide).
- `init` adds a short section to `AGENTS.md` (and to `CLAUDE.md`, if it exists) that points agents to `aisignoff guide`; `--no-agents-md` skips it, and `guide --agents-md` adds it to a repository that already has `SIGNOFF.toml`.
- `guide --skills` writes the two briefs as Claude skills, `aisignoff-dev` and `aisignoff-review`.

## 1.0.0rc10

Fixes from an independent review of 1.0.0rc9, and A1 gives its findings.

- **Breaking:** A1 gives its findings too, so that a context-free check by the same model is a reference for what a different model finds at A2 and A3. Before the merge, a description that declares A1 needs the line `AI-Review-Findings:` (but no report), `attest -a A1` needs `--findings`, and an A1 review sets the findings level of the lines it covered like A2 and A3. A landed A1 commit without the line leaves its lines at F-. The signoff request form and the `@signoff` assistant need the findings for A1 too. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#a1-gives-its-findings).
- Fixed: where two reviews cover a line, the findings (and the reviewer, on a tie of levels) came from the attestation written last in `SIGNOFF.toml`. An older review recorded later with `attest --at` replaced the findings of a newer review, so a major finding could disappear. Now the review of the newer content counts.
- The example workflows `signoff-request.yml` and `signoff-assistant.yml` and the issue form ask for the findings of an A1, A2 or A3 review and pass them on (`--findings`, or `AI-Review-Findings` in a `[[commits]]` entry). With 1.0.0rc9 they could no longer attest A2 or A3.
- `diff` lists the findings of an attestation of A1, A2 or A3 (`A2, findings: major`; `findings` in `--json`).
- `init` refuses `--findings`, `--assisted-by`, `--reviewed-by` and `--ai-reviewed-by` without the levels; before, they were silently ignored.
- Docs: the `report --tree` example shows the Findings column, the attestation example in [History](history.md) gives `--findings`, and `signoff-badges.yml` lists the findings badge.

## 1.0.0rc9

A review's findings are recorded, not a threshold: the reviewer only reviews and changes nothing, and reports show what the last independent review of each line found as a fourth axis, in place of the review gap. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-the-findings-axis).

- New **findings axis** in `report` (summary, `--tree`, `--json`, `--html`), `diff` and `badge`: `F0`–`F3` for the highest finding that the last independent AI review (A2 or A3) of a line left open (`none` and `trivial` are F0, `minor` F1, `major` F2, `critical` F3), and `F-` where no such review has covered the line since it last changed. A review sets the lines it covered: the commit that lands a reviewed change, an attestation of A2 or A3 for its whole file, a `[[commits]]` entry with `AI-Review-Findings`. A change without a review leaves the other lines as they were, and the lines it touches go back to `F-`, so a fix is unreviewed until the next review. See [Findings](levels.md#findings-f0-to-f3).
- The HTML report's **Review gap** axis is replaced by **Findings**, and its header shows two flags: the share of lines without independent AI review (`F-`) and the share with an open major or critical finding (`F2`, `F3`). The gap followed from generation and human review anyway.
- **Breaking:** a finding of any severity passes `lint`, before the merge and in a landed commit. `[review]` `recheck` is no longer read (a warning until it is removed), a pull request no longer counts a change of `[review]` as a change of the rules, and `init --recheck` (unreleased) is gone; `init --history` stays.
- `AI-Review-Findings` is a key of annotations, `[[commits]]` and `[[attestations]]` in `SIGNOFF.toml` (only next to `AI-Review`), and `annotate` and `attest` take `--findings`. `attest -a A2` or `-a A3` needs it.
- `report --json` gives each file and part its `Findings` level, and `AI-Review-Findings` where a review gave one. `aisignoff badge` also writes `aisignoff-findings.json`.
- Snapshots are written under rules 3, with the findings of each line. A snapshot of rules 2 is accepted as it is; its frozen lines are at `F-` until `freeze --reset` or an attestation.
- `init --history` turns on `[history]`, so that a workflow can set up a repository with its organisation's defaults in one command (with the levels left `TODO`).
- Fixed: `diff` didn't list a new attestation of a file whose content was attested already at BASE, such as an AI review added after a human review of the same content. Attestations are now compared by path, blob and declaration, and a repeated entry counts once per copy.

## 1.0.0rc8

Fixes from two independent reviews of 1.0.0rc7, mostly in the record of an A2 or A3 review. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-100rc8).

- **Breaking:** in the check before the merge, the report that `AI-Reviewed-by` names must be a file that the pull request adds or modifies, inside the repository, or a link. Before, any file that existed passed: an earlier review's report, `README.md`, or a path outside the repository. A report path may contain spaces, and A2 or A3 that names a report but no model before it fails.
- A severe `AI-Review-Findings:` in a landed commit no longer needs a `[[commits]]` entry to clear it: a later change that modifies one of that commit's files and declares a new review of A2 or A3, with a lower finding, clears it, and so does an attestation for the lines it covers. The error says so.
- A landed commit's `AI-Review-Findings:` is judged by the `[review]` `recheck` of the `SIGNOFF.toml` it landed on (its first parent's). Tightening the threshold on the default branch, also in the pull request that does it, no longer fails earlier commits.
- `AI-Review-Findings:` is read only next to A2 and A3, so a template's line filled in with `n/a` or `-` no longer fails an A0 or A1 pull request. With several lines, the most severe value counts (before, the last one did, so `critical` and then `none` passed). A trailing full stop and a key in bold or in a list item are accepted.
- `examples/inline-tags-to-toml.py` runs on `SIGNOFF.toml` version 3 and writes the tags on that scale, so that tags are moved first and `convert-to-version-4.py` converts them with the rest. The documented order of 1.0.0rc7 (convert first) raised A1 and A2 tags of version 3 by one level.
- **Breaking:** a pull request can't change the entries of `.git-blame-ignore-revs` (or `[history]` `ignore-revs-file`) without `--allow-policy-change`: they give lines back to other commits, as `[history]` does.
- The different-model check splits names at hyphens and slashes and ignores vendors, tools and modes, so `claude-opus-5-5`, `anthropic/claude-opus-5.5`, `Claude Code (Opus 5.5)` and `Claude Opus 5.5 Thinking` are the model that `Claude Opus (Anthropic)` wrote with, and an `Assisted-by` value can list several models. A family name alone (`Claude`) doesn't make a reviewer the same model.
- Fixed: "independent of the generating session", "not the same session" and similar words counted as a self-check, in `AI-Reviewed-by` and in a customised A1 box.
- The check that a change to version 4 converts its entries compares the AI review each file gets before and after, so it also finds an annotation whose `path` is written another way (`src/**` for `**`), and a `[[commits]]` entry whose hash has another number of digits.
- The pull request description is read on the AI review scale of the base branch, like its other rules: a pull request that changes `version` from 4 to 3 is still checked for its findings line and report.
- A landed A2 or A3 commit with a line that looks like `AI-Review-Findings:` but isn't (`AI-Review-Finding: major`) gets a warning, since the line isn't read.
- In a repository still on `version = 3`, A2 and A3 from the ticked boxes of today's template give their findings line and report before the merge.
- The README and the front page of the documentation no longer mention declarations in header comments.

## 1.0.0rc7

aisignoff now takes everything it knows from `SIGNOFF.toml` and from git (commit messages, pull request descriptions, blame), and never from the content of a file. That ends two things: the report check of 1.0.0rc6, which read the findings out of review reports, and inline tags. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-100rc7-no-declarations-in-files).

- A ticked human review box above an unticked one is no longer an error in the check before the merge (it was since 1.0.0rc6): the highest ticked box counts, as for the other axes.
- **Breaking:** inline tags (a declaration in a header comment of the file) are no longer read, and `annotate --inline` is gone. Move them into `SIGNOFF.toml` with `examples/inline-tags-to-toml.py`, run with 1.0.0rc6, before you upgrade. The source `inline` no longer appears in reports.
- **Breaking:** `lint` no longer reads review reports, and the `reports` key of `[review]` is gone (an unknown key now: a warning). How a report looks, and whether it is in order, is up to the repository; `examples/review-report.md` is a template to start from, with problems outside the change kept in a section of their own.
- **Breaking:** a commit message or pull request description gives the highest severity that a review found in the change itself in a line `AI-Review-Findings:` (`none`, `trivial`, `minor`, `major` or `critical`). In the check before the merge, A2 and A3 need it. A severity from `[review]` `recheck` on fails, also in a landed commit: such a finding needs a new review.
- **Breaking:** in the check before the merge, A2 and A3 need their report attached: `AI-Reviewed-by` names a file that is in the change, or a link.
- **Breaking:** a pull request can't change `[review]` or `version` of `SIGNOFF.toml` any more, as it can't change `[policy]`: the base branch's `recheck` applies, and `--allow-policy-change` covers both. A change to version 4 that leaves the AI review of an existing entry as it was written fails in any case, since it would raise that level without a review.
- **Breaking:** model names are compared by their words, without vendor and version, for "A2 and A3 need a different model": `Claude Opus 5.5 (Anthropic), new session` and `Opus` are the model that `Claude Opus (Anthropic)` wrote with. Before, only the same text counted, which the names of the template's model boxes almost never were. "Same session" and "generating session" count as a self-check.
- A repository with `version = 3` reads the ticked boxes of today's pull request template on today's scale, so the template can change before the repository changes over. Before, its A1 box was read as A0.
- Fixed: a model name typed after `Model:` that contained "selfcheck" made the box count as the old template's.
- Fixed: `convert-to-version-4.py` no longer lists files with inline tags. Fixed: it refused a file with `#` or `]` inside a reviewer's name, or stopped with a traceback.

## 1.0.0rc6

The AI review scale changes, so that both review scales are cumulative and the AI review counts only review that is independent of the session that wrote the content ([Levels and rules](levels.md), with definitions for code and for research and writing). Existing repositories keep working and keep their levels: [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#to-signofftoml-version-4-the-ai-review-scale-of-100rc6).

- **Breaking:** the AI review levels mean something else. **A0** is no independent AI review (the self-check of the generating session is part of generating), **A1** a context-free check by a new session, **A2** that check by a different, capable model, with one committed review report, **A3** a validation by a different, capable model with new evidence, committed with the report. Before, A1 was the self-check, A2 the new session and A3 an extensive review by a different model.
- **Breaking:** `SIGNOFF.toml` is `version = 4`. A file with `version = 3` is still read, as the scale before: its levels, and those of inline tags, commit messages, pull request descriptions and snapshots of earlier rules, are taken over (A1 to A0 without a reviewer, A2 to A1), and `lint` adds a note. `annotate` and `attest` refuse until the file is converted, with the new `examples/convert-to-version-4.py`. Snapshots are written under rules 2.
- **Breaking:** the built-in rules "G1–G3 need at least A1" and "G0 can't be A1" are gone, and with them the special cases of `[policy]` (A1 for G0 meant A2) and of lines (A1 didn't reach hand-written lines). A policy minimum now means the same for every generation level.
- **Breaking:** `lint` fails on A1–A3 whose `AI-Reviewed-by` names only a self-check, on A2 or A3 whose `AI-Reviewed-by` names only models from `Assisted-by`, and, with version 4, on a ticked A1 box of the old pull request template.
- **Breaking:** in the check before the merge (`lint --declare-from`, with version 4), a ticked human review box above an unticked one is an error: the levels build on each other.
- **Breaking:** the `"*"` minimum of `[policy]` also applies to a declaration whose generation is missing or `TODO`. Before, such a declaration was checked against no minimum.
- Fixed: an attestation could lower a review. For lines whose commit declares nothing, an attestation replaced the review of the file-level declaration, also with a lower one. Now the higher counts.
- New `[review]` table with `recheck` (default `"major"`): the severity from which a review's finding needs a new review after its fix, on a scale of trivial, minor, major and critical defined in [Severity](levels.md#severity).
- **Breaking:** `lint` fails on a committed review report (`[review]` `reports`, by default the Markdown files in `reviews/`) that lists a finding from that severity on: the finding is fixed, the change reviewed again, and the new report replaces the old one. A report lists its findings as list items or headings that start with the severity, such as `- **minor:** …`.
- In a ticked template, A2 and A3 need the reviewing model after `Model:`; A1 without one names the models that wrote the change, as a new session.
- The issue form of the signoff request and the `@signoff` assistant use the new wording. The assistant's pull requests declare G1 with A0.
- New example: the `@signoff` assistant (`signoff-assistant.yml`), which turns a request in plain words in an issue or comment into the answers of the signoff request form with the Claude API, asks in a comment for what is missing, and hands complete answers to `signoff-request.yml`, which now also runs through `workflow_call` (removed in 0.28.3; maintained in [industrial-math/agent](https://github.com/industrial-math/agent)). Optional: needs the secret `ANTHROPIC_API_KEY`.

## 1.0.0rc5

- **Breaking:** `lint` checks every `[[commits]]` entry against the built-in rules and the `[policy]`, as the declaration of its commit corrected by the entry, also when that commit owns no line that is checked. Before, an entry was only checked through the lines it owns, so one for a commit that changed only `SIGNOFF.toml`, or whose lines are gone, passed whatever it said (seen in a signoff request that recorded G3/H0/A1 under a policy that needs H1 and A2 for G3).

## 1.0.0rc4

- **Breaking:** with `--allow-policy-change`, the pull request is still checked under the base branch's `[policy]`, not its own, so a pull request can't lower the bar for itself; the new policy applies to the pull requests after it. In 1.0.0rc3 a maintainer's pull request that lowered the policy was checked under the lowered one and passed.
- With `--allow-policy-change`, `lint` says that the change alters `[policy]`, `exclude` or `[history]`, or removes `SIGNOFF.toml`, instead of saying nothing.

## 1.0.0rc3

`lint --declare-from` becomes the whole check of a pull request before its merge, so a separate check of the description isn't needed ([Checking the pull request description](ci.md#checking-the-pull-request-description)). How landed commits are read is unchanged.

- **Breaking:** with `--declare-from`, the description must be complete on its own (levels, names, built-in rules, policy), also for a pull request that changes no declared line, such as one that changes only `SIGNOFF.toml`.
- **Breaking:** with `--base`, the base branch's `[policy]` applies, and a change to `[policy]`, `exclude` or `[history]`, or removing `SIGNOFF.toml`, fails unless `--allow-policy-change` is given.
- A pull request opened by a bot (`--author` ending in `[bot]`) must name a human with `Responsible person: @login`, who is then the reviewer.
- In a repository without `SIGNOFF.toml`, `lint --declare-from` checks the description alone.
- `report --json --declare-from` adds `pull_request`: what the description declares and what is wrong with it.
- New example: an issue form and workflow that turn a request into a pull request that changes `SIGNOFF.toml`, written with `annotate` or `attest` or as a `[[commits]]` entry, for the requester to review and merge, without AI, as `github-actions[bot]` or your own GitHub App ([Signoff requests from issues](ci.md#signoff-requests-from-issues)).

## 1.0.0rc2

Removes what was kept for repositories from before version 3 of the format, so 1.0 reads only the current one. Allowed in a release candidate by the [compatibility](compatibility.md) promise, which starts with 1.0.0.

- **Breaking:** `aisignoff migrate` is gone. Convert old repositories once with `uvx aisignoff==1.0.0rc1 migrate` before upgrading ([Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#from-aidecl-or-format-version-1-or-2)).
- **Breaking:** `AIDECL.toml` is no longer read in place of `SIGNOFF.toml`. While one exists, every command stops with an error that says how to convert it.
- **Breaking:** inline tags of format version 1 (`AI-Verification`, `Tested-by`, `Verified-by`) are no longer recognised, so a file tagged only with them has no inline declaration.
- `SIGNOFF.toml` of versions 1 and 2 and the old level `A-` get the plain errors for an unsupported version and an invalid level, pointing to 1.0.0rc1 instead of `migrate`.

## 1.0.0rc1

The first release candidate for 1.0. It fixes what the 1.0 readiness review found; 1.0.0 is meant to follow from the same code once it has run unchanged for a while.

- A snapshot records the `"rules"` it was written under: a number raised only by a release that changes the levels some line gets. A snapshot of other rules, such as one written by 0.11 to 0.13, is accepted as it is on the default branch (`freeze --check` notes it, instead of failing), and fails as a change. Archives compare with full commit hashes, so 0.13's short ones pass. Land a snapshot of an older version before raising the version CI pins ([Migrating](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#from-011-or-earlier-with-history)).
- **Breaking:** an unknown top-level or `[history]` key in `SIGNOFF.toml` is a warning instead of an error, so a setting of a later 1.x doesn't stop an older install (`lint --strict` fails on it).
- **Breaking:** `lint` fails in a shallow clone when `[history]` is enabled, instead of falling back to the file-level declarations: a checkout without `fetch-depth: 0` would pass without the line-by-line check.
- In CI, the default branch is also found by the name GitHub Actions' event gives. When none is found, `lint --declare-from`, `--base` and `--landed` fail instead of checking nothing.
- A commit on a pull request's branch that says only a higher `AI-Generation` takes the model the pull request names. When nothing names one, the error names the commit.
- On the default branch, a snapshot deleted or put back to an older one fails `lint` against the commit below (and every commit of the push on GitHub Actions).
- `lint` warns about an entry of `.git-blame-ignore-revs` that declares levels, is a merge or looks like a pull request, and about a pull request merged into another one whose description declares a higher `AI-Generation` than the outer one.
- `freeze` refuses a commit that isn't on `origin`'s default branch yet, and says which earlier `--reset` files a second run before committing leaves frozen.
- `report --json | head` no longer prints a traceback. git runs with `LC_ALL=C`.
- The keys of the `--json` outputs are [documented](report.md#json-output) and pinned by a test.
- This repository's snapshot is written again under the current rules.

## 0.14.0

- A second snapshot no longer fails `lint` when a line moved, or came back as it was, between the two. `lint` now checks a changed `SIGNOFF.snapshot.json` by [working it out again](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/cache.md#snapshots-up-to-016) at its commit, in a temporary worktree, instead of comparing it with the snapshot before it. This catches any hand edit, including names, new lines and the archive.
- New `aisignoff freeze --check` runs that check on its own.
- New `aisignoff freeze --reset FILE...` works files out from history again instead of keeping their frozen levels: to correct a frozen generation with a `[[commits]]` entry, or to apply a changed annotation. It replaces removing a file's entry from the snapshot by hand, which `lint` now rejects.
- The `[[commits]]` and `[[attestations]]` entries that `freeze --prune` archived count wherever levels are worked out from history: files the snapshot doesn't have (also ones included later), files worked out again, and files whose blob doesn't match.
- `--landed` on a release branch that merged the default branch keeps the levels of the lines that came from it, instead of giving them to the merge.
- `lint` notes `[[commits]]` entries for commits from before the snapshot, which change no frozen line by themselves.
- Smaller fixes: `freeze --prune` keeps the comment above the next table; a partial `[[commits]]` entry for a commit that declares nothing says how to raise a review with `attest`; the warning about undeclared pull requests names `aisignoff freeze --allow-warnings`.
- The check compares levels and names, and checks a snapshot whatever version wrote it: another version that works levels out differently fails. A snapshot that can't be checked fails too, also in `freeze --check`.
- A changed snapshot can't go back: an older commit than the default branch's snapshot, or dropped archived entries (by an older snapshot put back, a deleted one, or one taken afresh) fail `lint`.
- git runs with the settings that change levels pinned, and blame clears a personal `blame.ignoreRevsFile`, so a personal git config can't make an honest snapshot fail the check.
- `freeze --prune` archives each commit with its full hash; an archived hash that is ambiguous is reported.
- On GitHub Actions, a snapshot changed by any commit of a push is checked, not only by the last one.
- `freeze` can run again before the snapshot is committed, and starts from the committed one.
- The note about `[[commits]]` entries from before the snapshot counts only entries added since it was taken.

## 0.13.0

- **Breaking:** an attestation records reviews only. `attest -g` is gone, and an `AI-Generation` in an existing `[[attestations]]` entry no longer counts (`lint` warns). Correct the generation of a commit with a `[[commits]]` entry.
- New `aisignoff freeze --prune` moves the `[[commits]]` and `[[attestations]]` entries of `SIGNOFF.toml` into an `archive` in `SIGNOFF.snapshot.json`: [the snapshot has their levels](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/cache.md#snapshots-up-to-016), so `SIGNOFF.toml` starts afresh after each freeze.
- `lint` fails when a snapshot changes lines that the snapshot before it already had, other than raising a review that an attestation gives. This catches a snapshot edited by hand.
- `lint` warns about commits that look like pull requests ("Merge pull request #12 …", "… (#12)") and declare nothing, in one line (`--strict` fails).

## 0.12.0

- **Breaking:** [one owner per line](history.md#one-owner-per-line). The commit that lands a line on the default branch (a direct commit, a squash commit, or a pull request's merge commit) declares it. Commits and pull requests inside it no longer declare reviews. A commit inside a merge can still say a higher `AI-Generation` for its lines; a lower one, such as G0 in a pull request declared G3, needs a `[[commits]]` entry, since it takes the AI review requirement off the lines. This replaces "generation from the most specific declaration, reviews from the highest" of 0.10, the warnings about raised reviews, and the special handling of pull requests merged into each other. See [Upgrading](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/migrating.md#from-011-or-earlier-with-history) to keep the levels of existing code.
- New [`aisignoff freeze`](https://github.com/industrial-math/aisignoff/blob/v0.29.2/docs/cache.md#snapshots-up-to-016) writes `SIGNOFF.snapshot.json`, the levels of every line as of a commit of the default branch. Lines that don't change keep them, whatever later versions or settings would work out, and history is only read from that commit on.
- **Breaking:** lines that aren't on the default branch yet (a feature branch, a pull request's merge preview, uncommitted changes) are the diff against it, and fail nothing on their own. Without a declaration for the change they show the generation their commits say, and their reviews as undeclared. The merge preview is no longer recognised by its subject and `GITHUB_EVENT_NAME`. New setting `default-branch` in `[history]`.
- New `lint --declare-from FILE`, `report --declare-from FILE` and `diff --declare-from FILE` read a pull request description as its merge or squash commit's message will be read; `lint` then checks that it is complete. `diff` accepts `TODO` levels. A declaration for a pull request into another branch than the default one isn't applied. [`signoff-pr-diff.yml`](ci.md#example-workflows) no longer imports aisignoff's Python modules.
- **Breaking:** a pull request template with no generation or human review box ticked, and a level line left empty (`Human-Review:`), are a `TODO` that `lint` reports, instead of silently taking the file-level declaration.
- New setting `undeclared = "error"` in `[history]`: every commit that lands lines on the default branch must declare them.
- New `--landed` for `lint`, `report` and `badge`: `HEAD` is checked as a commit of the default branch. A merge queue's run on GitHub Actions (`merge_group`) is recognised by itself, so the commit that will land is checked as in 0.11; release branches need the option.
- **Breaking:** `report`, `diff` and the badges count "undeclared" per axis. An error about one axis (a missing `AI-Reviewed-by`, a `TODO` human review, a level below the policy) no longer makes the other two axes undeclared. The numbers of repositories with invalid declarations change accordingly.
- `attest --at REV` of content from before the snapshot raises the frozen lines that content had. `attest` refuses a file declared with `precedence = "override"`, where it had no effect.
- `freeze` refuses when `lint` has warnings (`--allow-warnings` overrides) and prints what stands in its way. `lint` also fails when a snapshot's runs don't cover a file's lines. Files the snapshot doesn't have are resolved from history.
- `lint` warns about reverts (also through a pull request) and `git pull` merges that own lines without declaring them, and about `[[commits]]` entries that give a review to a commit inside a pull request (`--strict` fails).
- `report --json` says where each level of a part comes from (`kinds`) and whether the part has landed (`advisory`).
- **Breaking:** the `--json` output of `report` and `diff` starts with `"format": 1` and `"aisignoff"` (the version that wrote it). `report --json` is now an object with the files under `"files"`, instead of a bare list. Change `json.load(f)` to `json.load(f)["files"]`; the [example workflow](ci.md#example-workflows) does this already.
- New [Compatibility](compatibility.md) page: what is meant to stay stable and what may still change.
- This changelog.

## 0.11.0

- [Folder report](report.md): each axis has its own colour ramp, whose hue shifts as it darkens, the same in light and dark mode.
- The review gap is a fourth axis in the sunburst, the line view and the table.
- The new *Average* folder colour is the default: a folder is coloured between the steps by its weighted average level.
- Fixes from the review of 0.10.1.

## 0.10.1

- Fixes from the review of 0.10.0, among them A1 on human-written lines, Markdown that hid a declaration, `diff --declare` on the branch itself, `git log` read NUL-separated, the rebase merge preview and `push` events.
- A review raised by a commit inside a pull request is kept, and `lint` warns about it (`--strict` fails).

## 0.10.0

- Declarations per axis: generation comes from the most specific declaration (attestation, branch commit, inner merge, landing commit), reviews take the highest.
- A commit that declares some axes but leaves one out is an error.
- New settings `merge-method` and `ignore-whitespace` in [`[history]`](history.md).

## 0.9.0

- A merge commit declares the lines of its branch; the branch's own commits override it per axis.
- A commit uses either trailers or checkboxes, not both.

## 0.8.0

- [Line by line](history.md) declarations read the ticked boxes of the pull request template in squash commits, so `SIGNOFF.toml` no longer needs an annotation per pull request.

## 0.7.1

- Fixes from the review of 0.7.0.

## 0.7.0

- Line view in the HTML report: `--with-source` embeds the files, `--since BASE` marks what changed.

## 0.6.0

- [Line by line](history.md) declarations from git history: `[history]`, commit trailers, `[[commits]]` and `[[attestations]]`.
- New commands `attest` and `diff`.

## 0.5.0

- [Folder report](report.md): `report --tree` and `report --html`.
- [Example workflows](ci.md#example-workflows) and a pre-commit hook.
- Documentation built with Zensical.

## 0.4.x

- Renamed from `aidecl` to aisignoff, with `SIGNOFF.toml` instead of `AIDECL.toml`, and published on PyPI. `aisignoff migrate` renames the old file and converts declarations from versions 1 and 2 of the level scale.
- Documentation site on GitHub Pages.

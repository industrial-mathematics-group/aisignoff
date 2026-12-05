# The blame cache

With `[history]`, aisignoff works out every line from the whole history on every run: the commit that landed it (`git blame --first-parent`), and where needed the commit that wrote it. On a long history that is most of the time a run takes, so aisignoff keeps what `git blame` found in a cache, and the next run only blames the commits since.

| Repository | Commits | Lines | Without the cache | With it, one commit behind | With it, at the same commit |
|---|---|---|---|---|---|
| flask | 5,600 | 38k | 1.5 s | 0.6 s | 0.3 s |
| pytest | 18,000 | 188k | 9.4 s | 2.1 s | 1.1 s |
| Django | 35,000 | 1.15M | 5.7 min | 11 s | 3.9 s |

`aisignoff lint`, measured with aisignoff 0.28.9 on 4 cores (as a GitHub runner has); the output with and without the cache was the same in every run. A run that writes the cache for the first time takes up to 4% longer than one without it.

## What it holds

The cache is in the repository's git folder, `.git/aisignoff/`, one file per commit of the default branch (the newest three are kept). For each line of each file it holds the commit `git blame` gives it, with the line's number and path there. (Binary and empty files and symlinks aren't cached: the commits that last changed them are found in one pass over the history.) These are facts about the history alone, never levels: a changed `SIGNOFF.toml`, a new attestation or a new review counts on the next run as it would without the cache.

A run uses the newest cached commit on the default branch's first-parent history. `git blame` then stops there, and a line from before it is what blame found at that commit: blame passes a line that a commit didn't change on to the commit's parent, so what comes after doesn't change where it ends up. A file the cache doesn't have, or a line it can't place, is blamed over the whole history as without it.

The cache is only used with the same blame options it was written with, `[history]` `ignore-whitespace` and the commits of the ignore-revs file, and by the same version of git, whose line diff it holds. With others, or when its file can't be read, the run doesn't use it. It is never committed, needs no check, and deleting it only makes the next run slower. Set `AISIGNOFF_NO_CACHE=1` to turn it off.

## In CI

A CI run starts from a fresh checkout, so it has no cache unless the workflow keeps it. With GitHub Actions, restore it before the aisignoff steps, and save it after them only in the runs of the default branch, as the [example workflows](https://github.com/industrial-math/aisignoff/tree/main/examples/workflows) do: a pull request's run then reads the cache of the default branch but never writes one, so no pull request can change what a later run reads.

```yaml
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: actions/cache/restore@v6
        with:
          path: .git/aisignoff
          key: aisignoff-${{ github.sha }}
          restore-keys: aisignoff-
      - run: pip install "aisignoff==0.31.1"
      - run: aisignoff lint
        env:
          GH_TOKEN: ${{ github.token }}   # the gate reads the organisation's default through GitHub's API
      - if: ${{ !cancelled() && github.event_name == 'push' }}
        uses: actions/cache/save@v6
        with:
          path: .git/aisignoff
          key: aisignoff-${{ github.sha }}
```

`restore-keys` restores the newest cache of an earlier run, the run blames the commits since, and the cache under the new key is saved for the next one. A cache from history that was rewritten, or of another branch, has no commit on this one's history and is not used. A cache written in an earlier format is not used either: the first run of a release that changes the format blames the whole history once and saves the cache again, so an upgrade needs no step.

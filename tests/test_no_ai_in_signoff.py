"""0.31.0: SIGNOFF.toml is a person's file and never declares an AI review, also not A0. Its AI axis is A0; an AI
review comes from a pull request's description (checked by the gate) or a record file of the review folder."""
import json
import re

import pytest

from aisignoff.config import ConfigError, load
from test_review_018 import Repo, no_ci  # noqa: F401

TOML = "version = 4\n[history]\nenabled = true\n"
G0 = "AI-Generation: G0\nHuman-Review: H1\nReviewed-by: Jane\nAI-Review: A0\n"


@pytest.mark.parametrize("table", [
    '[[annotations]]\npath = "**"\nAI-Generation = "G0"\nHuman-Review = "H1"\nReviewed-by = "J"\n',
    '[[commits]]\ncommit = "abcdef1"\nHuman-Review = "H1"\nReviewed-by = "J"\n',
    '[[attestations]]\npath = "a.py"\nblob = "' + "0" * 40 + '"\nHuman-Review = "H1"\nReviewed-by = "J"\n',
])
@pytest.mark.parametrize("ai", ['AI-Review = "A0"\n', 'AI-Review = "A2"\nAI-Reviewed-by = "M"\n',
                                'AI-Review-Findings = "none"\n'])
def test_no_table_of_signoff_toml_declares_an_ai_review(tmp_path, table, ai):
    (tmp_path / "SIGNOFF.toml").write_text("version = 4\n[history]\nenabled = true\n" + table + ai)
    with pytest.raises(ConfigError, match="never declares an AI review"):
        load(tmp_path)


def test_an_annotations_ai_review_is_a0(tmp_path):
    (tmp_path / "SIGNOFF.toml").write_text('version = 4\n[history]\nenabled = true\n[[annotations]]\npath = "**"\n'
                                           'AI-Generation = "G0"\nHuman-Review = "H1"\nReviewed-by = "J"\n')
    assert load(tmp_path).annotations[0].declaration().ai == "A0"


def test_without_history_the_declarations_are_static(tmp_path):
    # an annotation declares all three levels, AI reviews too; [[commits]] and [[attestations]] need [history]
    (tmp_path / "SIGNOFF.toml").write_text('version = 4\n[[annotations]]\npath = "**"\nAI-Generation = "G0"\n'
                                           'Human-Review = "H1"\nReviewed-by = "J"\nAI-Review = "A2"\n'
                                           'AI-Reviewed-by = "M"\nAI-Review-Findings = "minor"\n')
    assert load(tmp_path).annotations[0].declaration().ai == "A2"
    (tmp_path / "SIGNOFF.toml").write_text('version = 4\n[[commits]]\ncommit = "abcdef1"\nHuman-Review = "H1"\n'
                                           'Reviewed-by = "J"\n')
    with pytest.raises(ConfigError, match=r"needs \[history\]"):
        load(tmp_path)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("AISIGNOFF_NO_CACHE", "1")
    (tmp_path / "r").mkdir()
    return Repo(tmp_path / "r", TOML)


def test_a_commits_entry_declares_an_undeclared_commit_without_an_ai_review(repo):
    repo.write("a.py", ["x"])
    sha = repo.commit("undeclared")
    with open(repo.d / "SIGNOFF.toml", "a") as fh:
        fh.write(f'\n[[commits]]\ncommit = "{sha}"\nAI-Generation = "G0"\nHuman-Review = "H1"\nReviewed-by = "J"\n')
    assert repo.cli("lint")[0] == 0
    code, out = repo.cli("report", "--json")
    f = next(x for x in json.loads(out)["files"] if x["path"] == "a.py")
    assert (f["AI-Generation"], f["Human-Review"], f["AI-Review"]) == ("G0", "H1", "A0")


def test_a_correction_never_touches_the_ai_review_of_the_commit(repo):
    repo.write("a.py", ["x"])
    sha = repo.commit("a\n\n" + G0.replace("AI-Review: A0", "AI-Review: A1\nAI-Reviewed-by: M, new session\n"
                                           "AI-Review-Findings: major"))
    with open(repo.d / "SIGNOFF.toml", "a") as fh:
        fh.write(f'\n[[commits]]\ncommit = "{sha}"\nHuman-Review = "H2"\nReviewed-by = "J"\n')
    code, out = repo.cli("report", "--json")
    f = next(x for x in json.loads(out)["files"] if x["path"] == "a.py")
    assert (f["Human-Review"], f["AI-Review"], f["Findings"]) == ("H2", "A1", "F2")  # the finding stays open


@pytest.mark.parametrize("command", [["annotate", "a.py", "-g", "G0", "-H", "H1", "--reviewed-by", "J"],
                                     ["correct", "HEAD", "-H", "H1", "--reviewed-by", "J"],
                                     ["init", "-g", "G0", "-H", "H1", "--reviewed-by", "J", "--history"]])
def test_the_commands_that_write_signoff_toml_take_no_ai_review(repo, command):
    repo.write("a.py", ["x"])
    repo.commit("a\n\n" + G0)
    if command[0] == "init":
        (repo.d / "SIGNOFF.toml").unlink()
    code, out = repo.cli(*command, "-a", "A0")
    assert code == 2 and ("unrecognized arguments: -a" in out or "never declares an AI review" in out)
    code, out = repo.cli(*command)
    assert code == 0, out
    assert not re.search(r"^AI-Review", (repo.d / "SIGNOFF.toml").read_text(), re.M)


def test_a_recorded_review_replaces_an_owners_ai_review_that_names_no_reviewer(repo):
    repo.write("a.py", ["x"])
    sha = repo.commit("a\n\n" + G0.replace("AI-Review: A0", "AI-Review: A2"))  # a box ticked without a model
    assert repo.cli("lint")[0] == 1
    repo.write("reviews/r.md", ["report"])
    code, out = repo.cli("attest", "--commit", sha, "-a", "A1", "--findings", "none",
                         "--ai-reviewed-by", "GPT Sol 6.2 (OpenAI), new session", "--to", "reviews/r.toml")
    assert code == 0, out
    repo.commit("a review of it")
    assert repo.cli("lint")[0] == 0
    code, out = repo.cli("report", "--json")
    f = next(x for x in json.loads(out)["files"] if x["path"] == "a.py")
    assert (f["AI-Review"], f["Findings"]) == ("A1", "F0")


# ---------------------------------------------------------------- the two modes
@pytest.fixture
def static(tmp_path, monkeypatch):
    monkeypatch.setenv("AISIGNOFF_NO_CACHE", "1")
    (tmp_path / "s").mkdir()
    repo = Repo(tmp_path / "s", "version = 4\n")
    repo.write("a.py", ["x"])
    repo.commit("a\n\n" + G0)
    return repo


def test_static_annotate_declares_all_three_levels_with_a0_by_default(static):
    code, out = static.cli("annotate", "a.py", "-g", "G0", "-H", "H1", "--reviewed-by", "J")
    assert code == 0, out
    assert 'AI-Review = "A0"' in (static.d / "SIGNOFF.toml").read_text()
    code, out = static.cli("annotate", "a.py", "-g", "G0", "-H", "H1", "--reviewed-by", "J", "-a", "A1",
                           "--ai-reviewed-by", "M, new session", "--findings", "minor", "--precedence", "override")
    assert code == 0, out
    assert static.cli("lint")[0] == 0


def test_static_mode_has_no_attestations_corrections_or_gate(static, tmp_path):
    (static.d / "SIGNOFF.toml").write_text('version = 4\n[[annotations]]\npath = "**"\nAI-Generation = "G0"\n'
                                           'Human-Review = "H1"\nReviewed-by = "J"\nAI-Review = "A0"\n')
    static.write(".github/aisignoff-gate.toml", ['version = 1\ninherit = false\n[[develop]]\npath = "**"\nmin-tier = 0\n'
                                                 '[[review]]\npath = "**"\nmin-tier = 0\nmin-human = "H3"\n'])
    static.commit("declare\n\n" + G0)
    assert static.cli("attest", "a.py", "-H", "H2", "--reviewed-by", "J")[0] == 2
    assert static.cli("correct", "HEAD", "-H", "H2", "--reviewed-by", "J")[0] == 2
    static.g("switch", "-qc", "pr")
    static.write("b.py", ["y"])
    static.commit("b")
    desc = tmp_path / "d.md"
    desc.write_text(G0)
    code, out = static.cli("lint", "--declare-from", str(desc), "--base", "main")
    assert code == 0 and "the gate needs" not in out, out  # no gate without [history]


def test_static_results_say_they_are_self_declared(static, tmp_path):
    (static.d / "SIGNOFF.toml").write_text('version = 4\n[[annotations]]\npath = "**"\nAI-Generation = "G0"\n'
                                           'Human-Review = "H1"\nReviewed-by = "J"\nAI-Review = "A0"\n')
    code, out = static.cli("report", "--json")
    assert json.loads(out)["mode"] == "static"
    assert "self-declared" in static.cli("report")[1]
    static.cli("badge", "--out", str(tmp_path / "b"))
    assert "(self-declared)" in (tmp_path / "b" / "aisignoff-generation.json").read_text()


# ---------------------------------------------------------------- the boxes of an old template (0.31.1)
OLD_BOXES = """Old PR

Generation:
- [x] **G3** AI-autonomous
- [x] **Claude Opus 5** (Anthropic)

Human review:
- [x] **H1** I ran the tests

AI review (leave all unticked for A0; AI-written changes need at least
A1; the highest ticked one counts):
- [{a1}] **A1** The AI that wrote the change checked its own work: it ran
the tests and reviewed the result (not for human-written changes, G0)
- [{a2}] **A2** A new AI session, without the generating conversation,
reviewed the final change and ran the tests. Model, if not one of the
above:
- [ ] **A3** A different model of similar or higher capability reviewed
it extensively or benchmarked it: new tests, reference methods or
solutions. Model:
"""


@pytest.mark.parametrize("a1,a2,level,by", [(" ", "x", "A1", ["Claude Opus 5 (Anthropic), new session without the generating conversation"]),
                                            ("x", " ", "A0", [])])
def test_the_ai_boxes_of_an_old_template_are_read_by_their_words(a1, a2, level, by):
    from aisignoff.history import parse_checkboxes
    pieces = parse_checkboxes(OLD_BOXES.format(a1=a1, a2=a2), "Jane <j@x>", "commit abc")
    assert pieces[2].level == level and list(pieces[2].names) == by

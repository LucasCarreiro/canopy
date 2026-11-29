import pytest

from canopy.ignore import IgnoreRules, parse_rule


def ignores(patterns, path, is_dir=False):
    return IgnoreRules.from_patterns(patterns).ignores(path, is_dir)


@pytest.mark.parametrize("line", ["", "   ", "# a comment", "/", "!"])
def test_lines_without_a_pattern_are_skipped(line):
    assert parse_rule(line) is None


def test_plain_name_matches_at_any_depth():
    assert ignores(["build"], "build", is_dir=True)
    assert ignores(["build"], "src/build", is_dir=True)
    assert ignores(["build"], "src/deep/build")
    assert not ignores(["build"], "builder")


@pytest.mark.parametrize(
    ("path", "expected"),
    [("debug.log", True), ("logs/today.log", True), ("log", False), ("debug.log.txt", False)],
)
def test_star_wildcard(path, expected):
    assert ignores(["*.log"], path) is expected


def test_star_does_not_cross_directories():
    assert ignores(["docs/*.md"], "docs/a.md")
    assert not ignores(["docs/*.md"], "docs/sub/a.md")


def test_question_mark_matches_one_character():
    assert ignores(["file?.txt"], "file1.txt")
    assert not ignores(["file?.txt"], "file10.txt")
    assert not ignores(["a?b"], "a/b")


def test_trailing_slash_matches_directories_only():
    assert ignores(["cache/"], "cache", is_dir=True)
    assert not ignores(["cache/"], "cache", is_dir=False)


def test_leading_slash_anchors_to_the_root():
    assert ignores(["/build"], "build", is_dir=True)
    assert not ignores(["/build"], "src/build", is_dir=True)


def test_inner_slash_anchors_to_the_root():
    assert ignores(["docs/drafts"], "docs/drafts", is_dir=True)
    assert not ignores(["docs/drafts"], "site/docs/drafts", is_dir=True)


def test_leading_double_star_matches_at_any_depth():
    assert ignores(["**/cache"], "cache", is_dir=True)
    assert ignores(["**/cache"], "a/b/cache", is_dir=True)


def test_trailing_double_star_matches_everything_inside():
    assert ignores(["logs/**"], "logs/a.txt")
    assert ignores(["logs/**"], "logs/2024/a.txt")
    assert not ignores(["logs/**"], "logs", is_dir=True)


def test_middle_double_star_matches_zero_or_more_directories():
    for path in ("a/b", "a/x/b", "a/x/y/b"):
        assert ignores(["a/**/b"], path)
    assert not ignores(["a/**/b"], "a/xb")


def test_character_classes():
    assert ignores(["[ab].txt"], "a.txt")
    assert not ignores(["[ab].txt"], "c.txt")
    assert ignores(["[!ab].txt"], "c.txt")
    assert not ignores(["[!ab].txt"], "a.txt")
    assert ignores(["file[0-9]"], "file7")


def test_unclosed_bracket_is_literal():
    assert ignores(["odd[name"], "odd[name")


def test_negation_reincludes_a_match():
    patterns = ["*.log", "!keep.log"]
    assert ignores(patterns, "debug.log")
    assert not ignores(patterns, "keep.log")


def test_last_matching_rule_wins():
    assert ignores(["!keep.log", "*.log"], "keep.log")


def test_escaped_special_characters():
    assert ignores(["\\#notes"], "#notes")
    assert ignores(["\\!important"], "!important")


def test_trailing_spaces_are_ignored_unless_escaped():
    assert ignores(["name   "], "name")
    assert ignores(["name\\ "], "name ")
    assert not ignores(["name\\ "], "name")


def test_regex_characters_are_taken_literally():
    assert ignores(["a+b.(c)"], "a+b.(c)")
    assert not ignores(["a.b"], "axb")


def test_rules_with_a_base_only_apply_inside_it():
    rules = IgnoreRules.from_patterns(["*.tmp", "/out"], base="pkg")
    assert rules.ignores("pkg/a.tmp", False)
    assert rules.ignores("pkg/sub/a.tmp", False)
    assert rules.ignores("pkg/out", True)
    assert not rules.ignores("pkg/sub/out", True)
    assert not rules.ignores("a.tmp", False)
    assert not rules.ignores("other/a.tmp", False)


def test_with_file_reads_patterns(tmp_path):
    ignore_file = tmp_path / ".gitignore"
    ignore_file.write_text("# build output\ndist/\n\n*.pyc\n", encoding="utf-8")
    rules = IgnoreRules().with_file(ignore_file)
    assert len(rules) == 2
    assert rules.ignores("dist", True)
    assert rules.ignores("pkg/mod.pyc", False)


def test_with_file_keeps_rules_when_file_is_missing(tmp_path):
    rules = IgnoreRules.from_patterns(["*.log"])
    assert rules.with_file(tmp_path / "missing") is rules


def test_with_file_appends_after_existing_rules(tmp_path):
    ignore_file = tmp_path / ".gitignore"
    ignore_file.write_text("!keep.log\n", encoding="utf-8")
    rules = IgnoreRules.from_patterns(["*.log"]).with_file(ignore_file)
    assert not rules.ignores("keep.log", False)


def test_empty_rules_are_falsy():
    assert not IgnoreRules()
    assert IgnoreRules.from_patterns(["x"])


def test_outer_prefix_places_the_scan_root_inside_the_rule_folder():
    rules = IgnoreRules.from_patterns(["/app/cache", "*.log", "/top.txt"], outer="app")
    assert rules.ignores("cache", True)
    assert rules.ignores("deep/debug.log", False)
    assert not rules.ignores("app/cache", True)
    assert not rules.ignores("top.txt", False)


def test_ancestors_are_read_up_to_the_repository_top(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / ".gitignore").write_text("*.log\n/app/sub/cache/\n", encoding="utf-8")
    (repo / "app" / "sub").mkdir(parents=True)
    (repo / "app" / ".gitignore").write_text("build/\n!keep.log\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("*.txt\n", encoding="utf-8")
    rules = IgnoreRules.from_ancestors(repo / "app" / "sub")
    assert len(rules) == 4
    assert rules.ignores("debug.log", False)
    assert not rules.ignores("keep.log", False)
    assert rules.ignores("cache", True)
    assert rules.ignores("x/build", True)
    assert not rules.ignores("notes.txt", False)


def test_ancestors_need_a_repository(tmp_path):
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (tmp_path / "inner").mkdir()
    assert not IgnoreRules.from_ancestors(tmp_path / "inner")


def test_ancestors_of_the_repository_top_are_not_read(tmp_path):
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    assert not IgnoreRules.from_ancestors(repo)


def test_git_file_marks_a_repository_top(tmp_path):
    repo = tmp_path / "worktree"
    repo.mkdir()
    (repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (repo / "pkg").mkdir()
    assert IgnoreRules.from_ancestors(repo / "pkg").ignores("a.log", False)

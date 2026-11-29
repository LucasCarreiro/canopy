import os

import pytest

from canopy.model import Kind
from canopy.scanner import ScanError, ScanOptions, Scanner, scan


def names(node):
    return [child.name for child in node.children]


def find(node, *parts):
    for part in parts:
        node = next(child for child in node.children if child.name == part)
    return node


def test_missing_root_raises(tmp_path):
    with pytest.raises(ScanError, match="does not exist"):
        scan(tmp_path / "nowhere")


def test_file_root_raises(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(ScanError, match="is not a directory"):
        scan(path)


def test_unknown_sort_key_is_rejected():
    with pytest.raises(ValueError):
        Scanner(ScanOptions(sort_by="color"))


def test_root_takes_the_directory_name(sample, monkeypatch):
    monkeypatch.chdir(sample)
    tree = scan(".")
    assert tree.name == "project"
    assert tree.kind is Kind.DIRECTORY


def test_directories_come_first_in_case_insensitive_order(make_tree):
    root = make_tree({"b.txt": "", "A.txt": "", "zeta": {}, "Alpha": {}, "c.txt": ""})
    assert names(scan(root)) == ["Alpha", "zeta", "A.txt", "b.txt", "c.txt"]


def test_mixed_order_interleaves_directories_and_files(make_tree):
    root = make_tree({"b.txt": "", "a": {}, "c": {}})
    assert names(scan(root, ScanOptions(dirs_first=False))) == ["a", "b.txt", "c"]


def test_nested_structure(sample):
    tree = scan(sample)
    assert names(tree) == ["docs", "src", "app.py", "README.md"]
    assert names(find(tree, "src")) == ["core", "main.py"]
    assert names(find(tree, "src", "core")) == ["engine.py"]


def test_hidden_entries_are_skipped_by_default(sample):
    assert not any(name.startswith(".") for name in names(scan(sample)))


def test_hidden_entries_can_be_shown(sample):
    tree = scan(sample, ScanOptions(show_hidden=True))
    assert names(tree) == [".cache", "docs", "src", ".env", "app.py", "README.md"]


def test_dirs_only(sample):
    tree = scan(sample, ScanOptions(dirs_only=True))
    assert names(tree) == ["docs", "src"]
    assert names(find(tree, "src")) == ["core"]
    assert find(tree, "src", "core").children == []


def test_dirs_only_still_counts_file_sizes(make_tree):
    root = make_tree({"pkg": {"a.txt": "12345", "b.txt": "123"}})
    tree = scan(root, ScanOptions(dirs_only=True, measure=True))
    assert find(tree, "pkg").size == 8
    assert tree.size == 8


def test_sizes_add_up(make_tree):
    root = make_tree({"a.txt": "1234", "sub": {"b.txt": "12", "deeper": {"c.txt": "1"}}})
    tree = scan(root)
    assert find(tree, "a.txt").size == 4
    assert find(tree, "sub").size == 3
    assert find(tree, "sub", "deeper").size == 1
    assert tree.size == 7


def test_max_depth_stops_descending(sample):
    tree = scan(sample, ScanOptions(max_depth=1))
    src = find(tree, "src")
    assert src.children == []
    assert src.truncated
    assert not find(tree, "app.py").truncated


def test_max_depth_two(sample):
    tree = scan(sample, ScanOptions(max_depth=2))
    core = find(tree, "src", "core")
    assert core.children == []
    assert core.truncated
    assert not find(tree, "src").truncated


def test_max_depth_with_measure_keeps_full_sizes(make_tree):
    root = make_tree({"sub": {"deep": {"file.txt": "123456"}}})
    tree = scan(root, ScanOptions(max_depth=1, measure=True))
    sub = find(tree, "sub")
    assert sub.children == []
    assert sub.truncated
    assert sub.size == 6


def test_exclude_patterns(sample):
    tree = scan(sample, ScanOptions(exclude=("*.md", "core/")))
    assert names(tree) == ["docs", "src", "app.py"]
    assert find(tree, "docs").children == []
    assert names(find(tree, "src")) == ["main.py"]


def test_excluded_files_do_not_count_towards_sizes(make_tree):
    root = make_tree({"keep.txt": "12", "skip.log": "123456"})
    assert scan(root, ScanOptions(exclude=("*.log",))).size == 2


def test_gitignore_is_off_by_default(make_tree):
    root = make_tree({".gitignore": "*.log\n", "a.log": "", "b.txt": ""})
    assert names(scan(root)) == ["a.log", "b.txt"]


def test_gitignore_at_the_root(make_tree):
    root = make_tree(
        {
            ".gitignore": "*.log\n!keep.log\nbuild/\n/top.txt\n",
            "a.log": "",
            "keep.log": "",
            "build": {"out.bin": ""},
            "top.txt": "",
            "src": {"top.txt": "", "b.log": "", "build": {}},
        }
    )
    tree = scan(root, ScanOptions(use_gitignore=True))
    assert names(tree) == ["src", "keep.log"]
    assert names(find(tree, "src")) == ["top.txt"]


def test_nested_gitignore_applies_to_its_own_folder(make_tree):
    root = make_tree(
        {
            ".gitignore": "*.tmp\n",
            "a.txt": "",
            "web": {".gitignore": "/dist\n*.txt\n!*.tmp\n", "dist": {}, "page.txt": "", "x.tmp": "", "app.js": ""},
            "lib": {"dist": {}, "page.txt": "", "y.tmp": ""},
        }
    )
    tree = scan(root, ScanOptions(use_gitignore=True))
    assert names(find(tree, "web")) == ["app.js", "x.tmp"]
    assert names(find(tree, "lib")) == ["dist", "page.txt"]
    assert names(tree) == ["lib", "web", "a.txt"]


def test_gitignore_hides_the_git_folder_even_with_hidden_entries(make_tree):
    root = make_tree({".git": {"HEAD": ""}, ".github": {"ci.yml": ""}, "a.txt": ""})
    assert names(scan(root, ScanOptions(show_hidden=True))) == [".git", ".github", "a.txt"]
    assert names(scan(root, ScanOptions(show_hidden=True, use_gitignore=True))) == [".github", "a.txt"]


def test_sort_by_size_puts_largest_first(make_tree):
    root = make_tree({"small.txt": "1", "big.txt": "1234567", "mid.txt": "123", "dir": {"f": "12"}})
    tree = scan(root, ScanOptions(sort_by="size", dirs_first=False))
    assert names(tree) == ["big.txt", "mid.txt", "dir", "small.txt"]


def test_reverse_sort(make_tree):
    root = make_tree({"a.txt": "", "b.txt": "", "c.txt": ""})
    assert names(scan(root, ScanOptions(reverse=True))) == ["c.txt", "b.txt", "a.txt"]


def test_reverse_keeps_directories_first(make_tree):
    root = make_tree({"a.txt": "", "z.txt": "", "m": {}})
    assert names(scan(root, ScanOptions(reverse=True))) == ["m", "z.txt", "a.txt"]


def test_sort_by_time_puts_newest_first(make_tree):
    root = make_tree({"old.txt": "", "new.txt": "", "middle.txt": ""})
    for offset, name in enumerate(["old.txt", "middle.txt", "new.txt"]):
        stamp = 1_700_000_000 + offset * 100
        os.utime(root / name, (stamp, stamp))
    assert names(scan(root, ScanOptions(sort_by="time"))) == ["new.txt", "middle.txt", "old.txt"]


def test_symlinks_are_listed_and_not_followed(make_tree):
    root = make_tree({"real": {"file.txt": "abc"}})
    os.symlink("real", root / "shortcut")
    os.symlink("..", root / "real" / "up")
    tree = scan(root)
    link = find(tree, "shortcut")
    assert link.kind is Kind.SYMLINK
    assert link.target == "real"
    assert link.children == []
    assert names(find(tree, "real")) == ["file.txt", "up"]


def test_broken_symlink_is_listed(make_tree):
    root = make_tree({})
    os.symlink("missing-target", root / "broken")
    link = find(scan(root), "broken")
    assert link.kind is Kind.SYMLINK
    assert link.target == "missing-target"


def test_unreadable_directory_is_reported(make_tree, monkeypatch):
    root = make_tree({"locked": {"secret.txt": ""}, "open": {"a.txt": ""}})
    real_scandir = os.scandir

    def guarded(path):
        if os.path.basename(path) == "locked":
            raise PermissionError(13, "Permission denied", path)
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", guarded)
    tree = scan(root)
    locked = find(tree, "locked")
    assert locked.error == "permission denied"
    assert locked.children == []
    assert names(find(tree, "open")) == ["a.txt"]


def test_skip_paths_are_left_out(make_tree):
    root = make_tree({"tree.md": "old", "notes.md": ""})
    options = ScanOptions(skip=frozenset({os.path.realpath(root / "tree.md")}))
    assert names(scan(root, options)) == ["notes.md"]


def test_skip_only_matches_the_exact_path(make_tree):
    root = make_tree({"tree.md": "", "sub": {"tree.md": ""}})
    options = ScanOptions(skip=frozenset({os.path.realpath(root / "tree.md")}))
    tree = scan(root, options)
    assert names(tree) == ["sub"]
    assert names(find(tree, "sub")) == ["tree.md"]


def test_counts(sample):
    assert scan(sample).counts() == (3, 5)
    assert scan(sample, ScanOptions(dirs_only=True)).counts() == (3, 0)
    assert scan(sample, ScanOptions(show_hidden=True)).counts() == (4, 7)


def test_empty_directory(make_tree):
    tree = scan(make_tree({}))
    assert tree.children == []
    assert tree.counts() == (0, 0)
    assert tree.size == 0


def test_gitignore_of_parent_folders_applies_inside_a_repository(make_tree):
    repo = make_tree(
        {
            ".git": {"HEAD": ""},
            ".gitignore": "*.log\n/app/cache/\n",
            "app": {"cache": {"x": ""}, "main.py": "", "run.log": "", "lib": {"cache": {}}},
        },
        name="repo",
    )
    tree = scan(repo / "app", ScanOptions(use_gitignore=True))
    assert names(tree) == ["lib", "main.py"]
    assert names(find(tree, "lib")) == ["cache"]
    assert names(scan(repo / "app")) == ["cache", "lib", "main.py", "run.log"]


def test_parent_gitignore_outside_a_repository_is_not_used(make_tree):
    outer = make_tree({".gitignore": "*.log\n", "inner": {"a.log": ""}}, name="outer")
    assert names(scan(outer / "inner", ScanOptions(use_gitignore=True))) == ["a.log"]

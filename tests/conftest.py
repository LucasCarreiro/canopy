from pathlib import Path

import pytest


def build(root: Path, layout: dict) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, content in layout.items():
        path = root / name
        if isinstance(content, dict):
            build(path, content)
        elif isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return root


@pytest.fixture
def make_tree(tmp_path):
    def factory(layout: dict, name: str = "project") -> Path:
        return build(tmp_path / name, layout)

    return factory


@pytest.fixture
def sample(make_tree):
    return make_tree(
        {
            "README.md": "# demo\n",
            "app.py": "print('hi')\n",
            "docs": {"index.md": "hello"},
            "src": {"core": {"engine.py": "x = 1\n"}, "main.py": ""},
            ".env": "SECRET=1\n",
            ".cache": {"blob": "data"},
        }
    )


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)

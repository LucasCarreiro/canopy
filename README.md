# canopy

[![tests](https://github.com/LucasCarreiro/canopy/actions/workflows/tests.yml/badge.svg)](https://github.com/LucasCarreiro/canopy/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Draw any directory as a tree, right in your terminal. canopy understands `.gitignore` files, shows sizes, sorts by name, size or date, and saves the result as plain text, a Markdown code block ready for a README, or JSON for other programs. It has no dependencies beyond the Python standard library.

```text
$ canopy --gitignore
acme-api/
├── app/
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── orders.py
│   │   └── users.py
│   ├── __init__.py
│   └── main.py
├── docs/
│   ├── api.md
│   └── index.md
├── tests/
│   ├── test_orders.py
│   └── test_users.py
├── pyproject.toml
└── README.md

4 directories, 11 files
```

## Features

- Clean tree drawing with directories listed first and names sorted case-insensitively
- **`.gitignore` support** (`-g`): reads the `.gitignore` of every folder it walks through, plus those of parent folders up to the repository top, and hides the `.git` folder
- **Exclude patterns** (`-x`) with the same syntax as `.gitignore`: wildcards, `**`, anchored paths, folder-only patterns and `!` negation
- **Depth limit** (`-L N`) and a **directories-only** view (`-d`)
- **Sizes** (`-s`) for files and totals for directories, in human-readable units; totals stay correct even when the depth limit hides the contents
- **Sorting** by name, size (largest first) or modification time (newest first), with `--reverse` and `--mixed` to interleave folders and files
- **Three output formats**: text, Markdown (a fenced code block) and JSON with counts, sizes and the full tree
- Save to a file with `-o`; the format is picked from the extension, and the output file never shows up in its own tree
- Hidden entries are skipped unless you pass `-a`
- Colored names in the terminal, with `--color auto|always|never` and support for `NO_COLOR`
- Plain ASCII branches with `--ascii`, used automatically when the terminal cannot show box-drawing characters
- Symbolic links are listed with their target and never followed, so link loops are harmless
- Unreadable folders are marked `[permission denied]` instead of stopping the scan
- Odd file names (newlines, undecodable bytes) are escaped so they cannot break the layout
- Plays well with pipes: `canopy | head` exits quietly

## Installation

Requires Python 3.10 or newer.

```bash
git clone https://github.com/LucasCarreiro/canopy.git
cd canopy
python -m venv .venv
source .venv/bin/activate
pip install .
```

On Windows, activate the environment with `.venv\Scripts\activate`. You can also run it as a module: `python -m canopy`.

## Usage

```bash
canopy                      # the current directory
canopy path/to/project      # another directory
canopy -g                   # hide what .gitignore ignores
canopy -L 2                 # at most two levels deep
canopy -d                   # directories only
canopy -x '*.lock' -x tmp/  # skip lock files and tmp folders
canopy -s --sort size       # sizes, largest first
canopy -o TREE.md           # save a Markdown code block
canopy -f json              # JSON on standard output
```

Without `-g`, everything except hidden entries is shown, build output included:

```text
$ canopy
acme-api/
├── app/
│   ├── __pycache__/
│   │   └── main.cpython-312.pyc
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── orders.py
│   │   └── users.py
│   ├── __init__.py
│   └── main.py
├── dist/
│   └── acme_api-1.0.tar.gz
├── docs/
│   ├── api.md
│   └── index.md
├── tests/
│   ├── test_orders.py
│   └── test_users.py
├── pyproject.toml
├── README.md
└── server.log

6 directories, 14 files
```

### Sizes and sorting

```text
$ canopy -g -s --sort size
acme-api/ (24.4 KiB)
├── app/ (9.2 KiB)
│   ├── routes/ (7.4 KiB)
│   │   ├── users.py (4.1 KiB)
│   │   ├── orders.py (3.3 KiB)
│   │   └── __init__.py (0 B)
│   ├── main.py (1.8 KiB)
│   └── __init__.py (0 B)
├── docs/ (7.1 KiB)
│   ├── api.md (5.9 KiB)
│   └── index.md (1.2 KiB)
├── tests/ (5.1 KiB)
│   ├── test_users.py (2.9 KiB)
│   └── test_orders.py (2.2 KiB)
├── README.md (2.3 KiB)
└── pyproject.toml (610 B)

4 directories, 11 files
```

Directory totals only count the entries that pass your filters, so `-g -s` tells you how big the project is without its build output.

### Depth and directories only

```text
$ canopy -L 1
acme-api/
├── app/
├── dist/
├── docs/
├── tests/
├── pyproject.toml
├── README.md
└── server.log

4 directories, 3 files
```

```text
$ canopy -g -d
acme-api/
├── app/
│   └── routes/
├── docs/
└── tests/

4 directories
```

### A subfolder inside a repository

Rules from parent `.gitignore` files still apply, exactly as they do for Git. Here `__pycache__/` comes from the `.gitignore` at the top of the repository:

```text
$ canopy -g --ascii --no-summary app
app/
|-- routes/
|   |-- __init__.py
|   |-- orders.py
|   `-- users.py
|-- __init__.py
`-- main.py
```

### Saving the tree

```text
$ canopy -g --no-summary -o TREE.md
Saved acme-api/ to TREE.md (4 directories, 11 files)
```

`TREE.md` now holds a fenced code block you can paste into any README:

````text
```text
acme-api/
├── app/
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── orders.py
│   │   └── users.py
│   ├── __init__.py
│   └── main.py
├── docs/
│   ├── api.md
│   └── index.md
├── tests/
│   ├── test_orders.py
│   └── test_users.py
├── pyproject.toml
└── README.md
```
````

The extension decides the format: `.md` and `.markdown` give Markdown, `.json` gives JSON, anything else gives plain text. `-f` overrides it. Running the same command again does not add `TREE.md` to the tree.

### JSON

```text
$ canopy docs -f json
{
  "directories": 0,
  "files": 2,
  "tree": {
    "name": "docs",
    "type": "directory",
    "size": 7270,
    "children": [
      {
        "name": "api.md",
        "type": "file",
        "size": 6020
      },
      {
        "name": "index.md",
        "type": "file",
        "size": 1250
      }
    ]
  }
}
```

Every node has `name`, `type` (`directory`, `file` or `symlink`) and `size` in bytes. Directories carry `children`, links carry `target`, unreadable entries carry `error`, and directories cut off by `-L` are marked `"truncated": true`. With `-d`, the `files` count is left out.

### Errors

```text
$ canopy missing
canopy: error: 'missing' does not exist
```

| Exit code | Meaning |
| --- | --- |
| `0` | The tree was printed or saved |
| `1` | The directory does not exist, is not a directory, or the output file cannot be written |
| `2` | Invalid options, such as `-L 0` or `--sort color` |

## Options

| Option | What it does |
| --- | --- |
| `ROOT` | Directory to draw (default: the current directory) |
| `-d, --dirs-only` | List directories only |
| `-a, --all` | Include hidden entries (names starting with a dot) |
| `-L, --max-depth N` | Go at most N levels below the root |
| `-x, --exclude PATTERN` | Skip entries matching a `.gitignore`-style pattern; repeat for more |
| `-g, --gitignore` | Skip everything the `.gitignore` files ignore |
| `--sort {name,size,time}` | Order by name (default), size (largest first) or time (newest first) |
| `-r, --reverse` | Reverse the order |
| `--mixed` | Mix directories and files instead of listing directories first |
| `-s, --size` | Show file sizes and directory totals |
| `--ascii` | Draw branches with ASCII characters |
| `--no-summary` | Leave out the closing line with the counts |
| `-f, --format {text,markdown,json}` | Output format (default: text, or guessed from `--output`) |
| `-o, --output FILE` | Save to FILE instead of printing |
| `--color {auto,always,never}` | Color names in text output (default: auto) |
| `-V, --version` | Show the version |

## Pattern syntax

`-x` and `.gitignore` files share the same rules:

| Pattern | Matches |
| --- | --- |
| `*.log` | Any `.log` file, at any depth |
| `build/` | Folders named `build` (not files) |
| `/dist` | `dist` at the top of the tree only |
| `docs/*.md` | Markdown files directly inside the top-level `docs` |
| `**/cache` | `cache` at any depth |
| `logs/**` | Everything inside `logs` |
| `a/**/b` | `b` anywhere below `a`, including `a/b` |
| `file?.txt`, `[ab].txt`, `[!0-9]*` | One character, a set, a negated set |
| `!keep.log` | Bring back something an earlier pattern hid |

In `.gitignore` files, lines starting with `#` are comments, the last matching rule wins, and a deeper `.gitignore` can override a parent one. Entries you exclude with `-x` stay hidden even if a `.gitignore` tries to bring them back.

## Project structure

```text
src/canopy/
├── cli.py       Command-line options, format and color choices, saving to a file
├── scanner.py   Walks the directory, applies filters, limits and sorting
├── ignore.py    .gitignore pattern parsing and matching
├── model.py     Tree node with counts and JSON conversion
└── render.py    Text, Markdown and JSON output, sizes and colors
tests/           pytest suite for every module and the command line
```

## Running the tests

```bash
pip install -e ".[dev]"
pytest
```

## License

[MIT](LICENSE)

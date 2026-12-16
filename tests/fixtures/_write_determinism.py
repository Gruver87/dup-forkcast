"""Write golden determinism fixtures (run once / as needed)."""
from __future__ import annotations

import os

BASE = os.path.join(os.path.dirname(__file__), "determinism")

FIXTURES = {
    "python_imports": {
        "pkg/a.py": "import pkg.b\n",
        "pkg/b.py": "X = 1\n",
        "forks.forkcast": (
            'catalog "fi"\ncatalog_version 1\n'
            "fork wired {\n"
            '  require_edge: { from: ["pkg/a.py"], to: ["pkg/b.py"] }\n'
            '  prefer_symbol: ["X"]\n'
            "  realize_at: 50\n"
            "}\n"
        ),
    },
    "symbols": {
        "app.py": "def Hero():\n    return 1\n",
        "forks.forkcast": (
            'catalog "fs"\ncatalog_version 1\n'
            "fork has_hero {\n"
            '  prefer_symbol: ["Hero"]\n'
            '  avoid_symbol: ["Villain"]\n'
            "  realize_at: 40\n"
            "}\n"
        ),
    },
    "negative_space": {
        "ok.py": "def keep():\n    return 1\n",
        "forks.forkcast": (
            'catalog "fn"\ncatalog_version 1\n'
            "fork clean {\n"
            '  require_absent: ["secret/**"]\n'
            '  prefer_symbol: ["keep"]\n'
            "  realize_at: 40\n"
            "}\n"
        ),
    },
    "scope": {
        "src/ok.py": "def keep():\n    return 1\n",
        "vendor/bad.py": "def leak():\n    return 0\n",
        "forks.forkcast": (
            'catalog "fsc"\ncatalog_version 1\n'
            "fork scoped {\n"
            '  scope: ["src/**"]\n'
            '  require_absent: ["vendor/**"]\n'
            '  prefer_symbol: ["keep"]\n'
            "  realize_at: 40\n"
            "}\n"
        ),
    },
    "contested": {
        "a.py": "A = 1\n",
        "b.py": "B = 1\n",
        "forks.forkcast": (
            'catalog "fc"\ncatalog_version 1\n'
            "setting contested_at = 100\n"
            "fork one {\n"
            "  weight: 1.0\n"
            '  prefer_symbol: ["A"]\n'
            "  realize_at: 40\n"
            "}\n"
            "fork two {\n"
            "  weight: 1.0\n"
            '  prefer_symbol: ["B"]\n'
            "  realize_at: 40\n"
            "}\n"
        ),
    },
}


def main() -> None:
    for name, files in FIXTURES.items():
        root = os.path.join(BASE, name)
        for rel, body in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
    print("wrote", sorted(os.listdir(BASE)))


if __name__ == "__main__":
    main()

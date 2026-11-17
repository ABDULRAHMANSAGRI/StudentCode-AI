import argparse
from pathlib import Path

EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "migrations"}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", help="Path to an authorized local repository")
    root = Path(parser.parse_args().root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit("Path is not a directory")
    count = 0
    for path in root.rglob("*.py"):
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        print(path.relative_to(root))
        count += 1
    print(f"Python files listed: {count}")
    print("Read-only inventory only; no repository code is executed.")

if __name__ == "__main__":
    main()

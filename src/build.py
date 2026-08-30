"""Create a single-file spreadsheet.pyz application using only the stdlib."""
from __future__ import annotations

import tempfile
import shutil
from pathlib import Path
from zipapp import create_archive

ROOT = Path(__file__).parent
OUTPUT = ROOT / "outputs" / "spreadsheet.pyz"


def main() -> None:
    # Create a temporary directory with the correct structure for the zipapp
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        # Copy the src directory to preserve the package structure
        src_dir = ROOT  # Since we're already in src/ directory
        shutil.copytree(src_dir, temp_path / "src")

        # Create the zipapp from the temporary directory
        OUTPUT.parent.mkdir(exist_ok=True)
        create_archive(temp_path, OUTPUT, main="src.app:main", compressed=True,
                       filter=lambda path: "__pycache__" not in path.parts and path.name != OUTPUT.name)

    print(f"Built {OUTPUT}")


if __name__ == "__main__":
    main()

"""Print the JSON pass for a numbered row and column of a brush sheet. Requires Pillow."""

import argparse
import json
from pathlib import Path

from PIL import Image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path)
    parser.add_argument("row", type=int)
    parser.add_argument("column", type=int, nargs="?", default=1, help="one-based, use 1 for a row of six hair pulls")
    args = parser.parse_args()
    with Image.open(args.sheet) as sheet:
        data = sheet.info.get("watercolor")
    if not data:
        parser.error("the image has no embedded brush trials")
    study = json.loads(data)
    rows = study["rows"]
    if not 1 <= args.row <= len(rows):
        parser.error(f"row must be between 1 and {len(rows)}")
    row = rows[args.row - 1]
    if not 1 <= args.column <= len(row):
        parser.error(f"column must be between 1 and {len(row)}")
    print(json.dumps(row[args.column - 1]["actions"], indent=2))


if __name__ == "__main__":
    main()

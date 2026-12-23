"""The cutsheet command: make calibration sheets, and read photos of them into a profile."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from cutsheet import __version__
from cutsheet.draw import build_pdf
from cutsheet.duplex import FLIPS
from cutsheet.fit import MixedSheetsError
from cutsheet.layouts import DEFAULT_LAYOUT, LAYOUTS, PAPERS, Layout, LayoutError, load_layout, parse_paper
from cutsheet.reading import ReadError, Request, read
from cutsheet.sheet import Sheet

READ_EPILOG = """\
Photograph the cut cards face up on a dark surface from straight above, 220 or more pixels per inch
of card. For the back photo keep the phone where it was and turn each card over along its long side
where it lies; the reader then measures the duplex flip. A whole uncut sheet works the same way with
--uncut: one photo per side."""


def make_sheets(args: argparse.Namespace) -> int:
    sizes = [parse_paper(p) for p in args.paper or []]
    sizes += [(layout.paper_w, layout.paper_h) for layout in map(load_layout, args.layout or [])]
    sheets = [Sheet.for_size(*size) for size in dict.fromkeys(sizes or PAPERS.values())]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    suffix = f"-no{args.sheet_number}" if args.sheet_number is not None else ""
    for sheet in sheets:
        path = out / f"calibration-{sheet.paper}{suffix}.pdf"
        build_pdf(sheet, path, args.sheet_number)
        print(f"{path}  {sheet.cols}x{sheet.rows} = {sheet.code_count} codes, pitch {sheet.pitch_in:.4f} in")
    return 0


def requested_layout(args: argparse.Namespace) -> Layout:
    if args.paper and not args.uncut:
        raise LayoutError("--paper goes with --uncut; for cut cards give --layout")
    if args.paper and args.layout:
        raise LayoutError("give --paper or --layout, not both")
    if args.paper:
        width, height = parse_paper(args.paper)
        # An uncut read uses only the paper size of a layout.
        return Layout(args.paper, width, height, 0, 0, 0, 0, 0, 0, 0, 0)
    return load_layout(args.layout or DEFAULT_LAYOUT)


def read_photos(args: argparse.Namespace) -> int:
    if args.uncut and args.slot_nudge:
        raise LayoutError("--slot-nudge needs cut cards; an uncut sheet has no cut to measure")
    out = Path(args.out)
    reading = read(
        Request(
            front=Path(args.front),
            back=Path(args.back) if args.back else None,
            layout=requested_layout(args),
            uncut=args.uncut,
            flip=args.flip,
            out=out,
            profile=Path(args.profile) if args.profile else out / "profile.json",
            slot_nudge=args.slot_nudge,
        )
    )
    noun = "sheet" if args.uncut else "cards"
    found = f"front: {len(reading.front)} {noun}"
    print(found + (f", back: {len(reading.back)} {noun}" if args.back else ""))
    if reading.fit:
        print("layout fit:", json.dumps({k: round(v, 4) for k, v in asdict(reading.fit).items()}))
    if reading.duplex:
        print("duplex:", json.dumps(asdict(reading.duplex)))
    for warning in reading.warnings:
        print("warning:", warning)
    print("profile:", json.dumps(reading.profile))
    print("profile written" if reading.written else "profile NOT written")
    return 0 if reading.written else 1


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="cutsheet", description=__doc__)
    top.add_argument("--version", action="version", version=f"cutsheet {__version__}")
    commands = top.add_subparsers(dest="command", required=True)

    sheets = commands.add_parser("sheets", help="write two-page (front, back) calibration PDFs")
    sheets.add_argument("--paper", action="append", help="WIDTHxHEIGHT in inches, such as 8.5x11; repeatable")
    sheets.add_argument("--layout", action="append", help="use this layout's paper; name or JSON file")
    sheets.add_argument("--sheet-number", type=int, help="print a pale number so several sheets stay apart")
    sheets.add_argument("--out", default=".", help="folder for the PDFs (default: here)")
    sheets.set_defaults(run=make_sheets)

    reader = commands.add_parser(
        "read",
        help="read photos of a printed sheet into a profile",
        epilog=READ_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    reader.add_argument("--front", required=True, help="photo of the front")
    reader.add_argument("--back", help="photo of the same pieces turned over where they lay")
    reader.add_argument("--layout", help=f"{', '.join(LAYOUTS)}, or a JSON file (default {DEFAULT_LAYOUT})")
    reader.add_argument("--uncut", action="store_true", help="the photos show one whole uncut sheet")
    reader.add_argument("--paper", help="with --uncut: the sheet's WIDTHxHEIGHT in inches")
    reader.add_argument("--flip", choices=FLIPS, help="duplex flip when the photos cannot tell")
    reader.add_argument("--out", default="cutsheet-read", help="folder for the report and overlay pictures")
    reader.add_argument("--profile", help="where to write the profile (default: <out>/profile.json)")
    reader.add_argument(
        "--slot-nudge",
        action="store_true",
        help="add nudge_front/back to the profile, for a program that counts back slots in reverse",
    )
    reader.set_defaults(run=read_photos)
    return top


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return int(args.run(args))
    except MixedSheetsError as err:
        print(f"error: {err}. Photograph each sheet's cards on their own, spaced apart.", file=sys.stderr)
    except (LayoutError, ReadError) as err:
        print(f"error: {err}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

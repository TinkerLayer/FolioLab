"""One command that installs every optional reference data set Folio Lab may not redistribute.

Windows, macOS and Linux alike (Python 3.10 or newer, nothing else):

    python tools/install_data.py             install everything that needs no key; the terms are shown and asked once
    npm run data                             the same through Node (finds Python the way the hub does)
    Install Reference Data.bat               the same by double-click on Windows

Options:
    --yes        accept the terms without the question (scripts, CI, first-time setup by a colleague)
    --dry-run    show what would be downloaded and built; touches nothing, needs no network
    --refresh    download the originals again and rebuild parts that are already installed
    --from DIR   use originals you downloaded yourself (DIR/<part>/<file name>, names as in --list)
    --list       the parts with terms, citations and what is installed (tools/fetch_optional_data.py --list)
    --no-pip     do not install missing Python packages (numpy is needed to build the Open Specy spectra)

What it does, in order: checks Python, installs the module packages from requirements.txt when one is missing
(per user, or into the active virtual environment), prints the terms of every part that is not yet installed, asks
once, then downloads and builds those parts with tools/fetch_optional_data.py (one source being down does not stop
the others), and ends with a table of what is installed and what each part enables. The Materials Project part is
added only when MP_API_KEY is set (the data are open, but the API needs each user's own free key); without the key
the table says how to add it later. Nothing is uploaded; the built files are git-ignored and record their originals.

By running this command you accept the terms of each source, which are printed before anything is downloaded.
Several allow non-commercial use only: check them before using Folio Lab commercially (THIRD_PARTY_NOTICES.md).
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "sdk" / "python"
sys.path.insert(0, str(SDK))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# what a part enables, for the closing table (details: THIRD_PARTY_NOTICES.md, "Optional data")
ENABLES = {
    "pka": "pKa of organic acids and bases (buffers, titration curves) in the Elementrechner",
    "srd46": "stability constants: complex formation, speciation and most pKa values",
    "asd": "ionisation-energy series of the elements",
    "burcat": "Cp(T), flame temperatures and Benson comparisons in thermochemistry",
    "openspecy": "1,486 further measured FTIR reference spectra (library openspecy-restricted)",
    "mp": "computed density, moduli and band gaps (Materials Project, DFT) in the Rechner",
}
# import name per requirement, where it differs from the package name
IMPORT_NAME = {"pillow": "PIL"}


def _say(msg: str = ""):
    print(msg, flush=True)


def check_python() -> None:
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 or newer is needed; this is {sys.version.split()[0]} ({sys.executable}).\n"
                 "Install it from https://www.python.org/downloads/ (Windows: winget install Python.Python.3.12; "
                 "macOS: brew install python; Debian/Ubuntu: apt install python3) and run this command again.")
    _say(f"Python {sys.version.split()[0]}: {sys.executable}")


def requirements() -> list[str]:
    """Non-comment lines of requirements.txt (the packages every module needs)."""
    p = ROOT / "requirements.txt"
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


def missing_packages(reqs: list[str]) -> list[str]:
    miss = []
    for r in reqs:
        name = r.split("[")[0]
        for sep in ("<", ">", "=", "!", "~", " "):
            name = name.split(sep)[0]
        mod = IMPORT_NAME.get(name.lower(), name.lower())
        if importlib.util.find_spec(mod) is None:
            miss.append(r)
    return miss


def install_packages(reqs: list[str], dry: bool) -> bool:
    """pip install into the active virtual environment, else per user. Returns True when the packages are there."""
    miss = missing_packages(reqs)
    if not miss:
        _say("Python packages of the modules: installed.")
        return True
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *([] if in_venv else ["--user"]),
           "-r", str(ROOT / "requirements.txt")]
    _say(f"Python packages missing: {', '.join(miss)}")
    if dry:
        _say("  dry run: would run  " + " ".join(cmd))
        return False
    _say("  " + " ".join(cmd))
    r = subprocess.run(cmd, check=False)
    if r.returncode != 0 or missing_packages(reqs):
        _say("  pip could not install them. On Debian/Ubuntu or Homebrew Python use a virtual environment\n"
             "  (python3 -m venv .venv; activate it; run this command again), or install the packages yourself:\n"
             "  python -m pip install -r requirements.txt")
        return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", "-y", action="store_true", help="accept the terms without asking")
    ap.add_argument("--dry-run", action="store_true", help="show what would be done; touch nothing")
    ap.add_argument("--refresh", action="store_true", help="download again and rebuild installed parts")
    ap.add_argument("--from", dest="src", type=Path, help="folder with originals you downloaded yourself")
    ap.add_argument("--list", action="store_true", help="show parts, terms, citations and what is installed")
    ap.add_argument("--no-pip", action="store_true", help="do not install missing Python packages")
    a = ap.parse_args(argv)

    check_python()
    import fetch_optional_data as FOD
    import laboptional

    if a.list:
        FOD.show_list()
        return 0

    if not a.no_pip:
        install_packages(requirements(), a.dry_run)

    key = bool(os.environ.get("MP_API_KEY", "").strip())
    parts = [p for p in FOD.PARTS if p != "mp" or key]
    laboptional.available.cache_clear()
    have = {p: laboptional.available(p) for p in parts}
    todo = [p for p in parts if a.refresh or not have[p]]

    _say("\nOptional reference data (not in the repository; built on this computer, never uploaded):")
    for p in parts:
        state = "installed" if have[p] else "to install"
        if a.refresh and have[p]:
            state = "installed, will be rebuilt"
        _say(f"  {p:10s} [{state}]  {FOD.PARTS[p]['title']}")
    if not key:
        _say("  mp         [skipped]     Materials Project: needs your own free API key in MP_API_KEY "
             "(https://next-gen.materialsproject.org/api)")
    if not todo:
        _say("\nEverything is installed. Use --refresh to download the originals again.")
        return 0

    _say("\nTerms of the parts to install (you accept them by continuing):")
    for p in todo:
        _say(f"  {p}: {FOD.PARTS[p]['terms']}")
        _say(f"  {'':{len(p)}}  cite: {FOD.PARTS[p]['cite']}")
    if a.dry_run:
        _say("\ndry run: nothing was downloaded or written. Originals that would be fetched:")
        for p in todo:
            for sub, name, url in FOD.PARTS[p]["files"][:3]:
                _say(f"  {p}: {sub}/{name}  <- {url}")
            if len(FOD.PARTS[p]["files"]) > 3:
                _say(f"  {p}: … and {len(FOD.PARTS[p]['files']) - 3} more of the same kind")
        return 0
    if not a.yes:
        ans = ""
        if sys.stdin and sys.stdin.isatty():
            try:
                ans = input(f"\nInstall {', '.join(todo)} and accept the terms above? [y/N] ").strip().lower()
            except EOFError:                      # a redirected or closed input never accepts the terms
                ans = ""
        if ans not in ("y", "yes", "j", "ja"):
            _say("\nNothing installed. Answer y at the question, or run again with --yes to accept the terms "
                 "(for scripts and installs without a terminal).")
            return 2

    args = list(todo)
    if a.refresh:
        args.append("--refresh")
    if a.src:
        args += ["--from", str(a.src)]
    rc = FOD.main(args)

    laboptional.available.cache_clear()
    _say("\nReference data on this computer:")
    for p in FOD.PARTS:
        ok = laboptional.available(p)
        _say(f"  {p:10s} {'installed    ' if ok else 'not installed'}  {ENABLES.get(p, '')}")
    if not laboptional.available("mp") and not key:
        _say("  To add the Materials Project data later: set MP_API_KEY and run this command again.")
    if rc == 0:
        _say("\nDone. Restart Folio Lab (or the open module) so it reads the new data.")
    else:
        _say("\nSome parts failed (see above). Run the command again later, or pass --from <folder> with originals "
             "you downloaded yourself (python tools/fetch_optional_data.py --list shows the file names).")
    return rc


if __name__ == "__main__":
    sys.exit(main())

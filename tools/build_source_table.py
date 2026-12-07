"""Schreibt docs/SOURCE_CHECKS.md aus dem Prüfvermerk sdk/python/labcalc/data/source_checks.json."""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "sdk" / "python" / "labcalc" / "data" / "source_checks.json"
DOC = ROOT / "docs" / "SOURCE_CHECKS.md"

LEVEL = {"values": "Values compared", "partial": "Partly compared", "accessible": "Catalogue and accessible reproductions", "biblio": "Catalogue only", "none": "Not reached"}
RESULT = {"match": "agrees", "minor": "agrees, minor difference", "differs": "differs", "superseded": "edition superseded",
          "withdrawn": "withdrawn", "ambiguous": "edition unknown", "not_opened": "PDF not opened", "unreachable": "refused the request",
          "not_found": "not found", "not_compared": "not compared"}
SEEN = {"match": "Found", "part": "Partly found", "differs": "Differs", "absent": "Not in the document"}
ORDER = {k: i for i, k in enumerate(LEVEL)}


def cell(s) -> str:
    return " ".join(str(s or "").split()).replace("|", "\\|")


def row(k: str, c: dict) -> str:
    against = cell(c.get("against"))
    if c.get("url") and against:
        against = f"[{against}]({c['url']})"
    notes = [c.get("corrected"), c.get("note")]
    if c.get("withdrawn"):
        notes.append("Cited edition withdrawn.")
    if c.get("current"):
        notes.append(f"Current: {c['current']}.")
    for d in c.get("differs") or []:
        notes.append(f"{d['prop']}: original {d['original']}, here {d['ours']}.")
    level = "Opened, single statements compared" if c.get("seen") and c["level"] == "none" else LEVEL[c["level"]]
    return (f"| {cell(c.get('cite') or k)} | `{cell(k)}` | {c.get('n', 0)} | {level} | {RESULT[c['result']]} | {against} | "
            f"{cell(' '.join(x for x in notes if x))} |")


def build(checks: dict | None = None) -> str:
    checks = json.loads(DATA.read_text("utf-8"))["checks"] if checks is None else checks
    lv = collections.Counter(c["level"] for c in checks.values())
    res = collections.Counter(c["result"] for c in checks.values())
    open_values = [(k, c) for k, c in checks.items() if c.get("differs")]
    out = ["# Source checks", "",
           f"Status of every cited source on {max(c['date'] for c in checks.values())}. This table is generated from "
           "`sdk/python/labcalc/data/source_checks.json`.", "",
           "Each source has one of five levels:", "",
           "- **Values compared:** value, unit and conditions were compared with the original.",
           "- **Partly compared:** some values were compared. The per-property states are in the data file.",
           "- **Catalogue and accessible reproductions:** the citation was confirmed in the publisher's catalogue, and the "
           "values taken from it were compared with accessible sources that reproduce it (application notes, papers, tables), "
           "because the original itself is not openly available. The original was not read. This removes the † mark "
           "(decision of 2026-12-07); the compendium counts such a source as partly checked.",
           "- **Catalogue only:** title, authors, edition or status were confirmed in a catalogue. This does not show that the "
           "source contains the value, so the † mark stays.",
           "- **Not reached:** the original could not be opened or was not compared. The note gives the reason.", "",
           "A confirmed reference and a confirmed value are different things. A source keeps its level when a single statement "
           "was found in it. Such a statement is listed below with its locator, and only that statement loses the † mark.", "",
           "| Level | Sources |", "|---|---:|"]
    out += [f"| {LEVEL[k]} | {lv[k]} |" for k in LEVEL]
    out += [f"| **All** | **{len(checks)}** |", ""]
    if any(c.get("withheld") for c in checks.values()):
        out += ["The catalogue status of ASTM standards is not listed in this edition. These sources count as not "
                "compared and keep the † mark.", ""]
    out += [f"Editions: {res['superseded']} cited editions were replaced and {res['withdrawn']} were withdrawn without a successor. "
            "A citation stays on the edition named, because moving it would claim that the values are in the new edition.", "",
            "## Values that differ from the original", "",
            "These values are unchanged and carry the † mark until someone decides which figure applies.", ""]
    for k, c in open_values:
        parts = "; ".join(f"{d['prop']} {d['original']} in the original, {d['ours']} here" for d in c["differs"])
        out.append(f"- **{cell(c.get('cite') or k)}:** {parts}. {cell(c.get('note'))}")
    if not open_values:
        out[-2:] = ["No value is waiting for that decision at present."]
    seen =[(k, sid, s) for k, c in checks.items() for sid, s in (c.get("seen") or {}).items()]
    if seen:
        out += ["", "## Single statements looked up in the original", "",
                "**Found** removes the † mark for that statement. **Partly found**, **Differs** and **Not in the document** do not. "
                "Not in the document means the document was opened and searched and the value is not in it; a statement without "
                "any entry here was never checked.", "",
                "| Result | Statements |", "|---|---:|"]
        cnt = collections.Counter(s["state"] for _, _, s in seen)
        out += [f"| {SEEN[k]} | {cnt[k]} |" for k in SEEN]
        out += [f"| **All** | **{len(seen)}** |", "",
                "| Source | Statement | Result | Locator | Read in | Note |", "|---|---|---|---|---|---|"]
        for k, sid, s in sorted(seen, key=lambda x: (x[2]["state"] != "match", x[0], x[1])):
            out.append(f"| {cell(checks[k].get('cite') or k)} | `{cell(sid)}` | {SEEN[s['state']]} | {cell(s.get('locator'))} | "
                       f"[{cell(s.get('against'))}]({s['url']}) | {cell(s.get('note'))} |")
    out += ["", "## Results per source", "",
            "Statements counts how many compendium statements cite the source on the check date.", "",
            "| Source | Key | Statements | Level | Result | Compared with | Notes |", "|---|---|---:|---|---|---|---|"]
    for k, c in sorted(checks.items(), key=lambda kv: (ORDER[kv[1]["level"]], -kv[1].get("n", 0), kv[0])):
        out.append(row(k, c))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    DOC.write_text(build(), "utf-8", newline="\n")
    print("written", DOC)

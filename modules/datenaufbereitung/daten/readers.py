"""Readers (DP-03): every format becomes a list of `Sheet`s with the same cell model.

xlsx/xlsm  openpyxl (read-only, stored values); merged ranges, formulas without stored value and hidden sheets
           are taken from the sheet XML and reported
xls        xlrd (DP-Q1)
ods        standard library (zip + XML, streamed)
csv/txt/tsv/dat/asc  labtable sniffing (delimiter, decimal comma, header and units rows as first guess)
json       records, columns, rows or pandas "split"
parquet    pyarrow
paste      text copied from a spreadsheet (tabs) or any delimited text
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree as ET

import numpy as np

import labtable as LT

from .sheet import EMPTY, MAX_CELLS, MAX_COLS, NUM, Builder, Err, Formula, ReadError, Sheet, classify, parse_ref

PARQUET_MISSING = "Parquet braucht das Python-Paket pyarrow (pip install pyarrow)."
MAX_ODS_REPEAT = 100_000           # a filled ODS row repeated more often is read this many times (noted, see read_ods)

TEXT_EXT = {".csv", ".txt", ".tsv", ".dat", ".asc", ".prn"}
EXCEL_EXT = {".xlsx", ".xlsm"}
ECHEM_EXT = {".mpt", ".dta"}       # EC-10: BioLogic EC-Lab and Gamry exports, read by labcalc.echem_files
ACCEPT = sorted(TEXT_EXT | EXCEL_EXT | ECHEM_EXT | {".xls", ".ods", ".json", ".parquet"})
MAX_NOTES = 40


def _ext(name: str) -> str:
    return PurePath(name or "").suffix.lower()


def _stem(name: str) -> str:
    return (PurePath(name or "Tabelle").stem or "Tabelle")[:60]


# ----------------------------------------------------------------------------- text
ENCODINGS = {"utf-8": "utf-8-sig", "utf8": "utf-8-sig", "cp1252": "cp1252", "windows-1252": "cp1252", "latin-1": "latin-1",
             "latin1": "latin-1", "iso-8859-1": "latin-1", "utf-16": "utf-16"}
_SEP_LINE = re.compile(r"^sep=(.)\s*$", re.I)           # first line of an Excel CSV: "sep=;"


def decode_text(data: bytes, encoding: str | None = None) -> str:
    """Bytes to text; `encoding` (import option) overrides the automatic choice of labtable."""
    if encoding in (None, "", "auto"):
        return LT.decode(data)
    enc = ENCODINGS.get(str(encoding).lower())
    if enc is None:
        raise ReadError(f"Zeichenkodierung „{encoding}“ unbekannt ({', '.join(sorted(set(ENCODINGS.values())))})")
    try:
        return data.decode(enc)
    except UnicodeDecodeError as e:
        raise ReadError(f"Datei lässt sich nicht als {encoding} lesen: {e.reason}") from None


def load_bytes(data: bytes, name: str, opts: dict | None = None) -> list[Sheet]:
    """`opts` (text files only): {"sep": "tab"|"semicolon"|"comma"|"space"|"auto", "decimal": "comma"|"point"|"auto",
    "encoding": "utf-8"|"cp1252"|"latin-1"|"utf-16"|"auto"}."""
    if not data:
        raise ReadError("Datei ist leer")
    ext = _ext(name)
    if ext in EXCEL_EXT or (data[:2] == b"PK" and ext not in (".ods",) and b"xl/" in data[:4000]):
        return read_xlsx(data, name)
    if ext == ".xls" or data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return read_xls(data, name)
    if ext == ".ods":
        return read_ods(data, name)
    if ext == ".parquet" or data[:4] == b"PAR1":
        return read_parquet(data, name)
    if ext == ".json":
        from .manual import Manual, is_manual
        if is_manual(name):                     # DP-M1: a manual sheet stored in the environment
            return Manual.from_bytes(data).sheets_view()
        return read_json(data, name)
    if ext in ECHEM_EXT:
        return read_echem(data, name)
    if ext in TEXT_EXT or not ext:
        o = opts or {}
        return read_text(decode_text(data, o.get("encoding")), name, sep=o.get("sep"), decimal=o.get("decimal"))
    raise ReadError(f"Format {ext} wird nicht gelesen (möglich: {', '.join(ACCEPT)})")


def is_text_file(name: str, data: bytes = b"") -> bool:
    """True when `load_bytes` reads the file as delimited text (import options apply)."""
    ext = _ext(name)
    if ext in EXCEL_EXT or ext in (".xls", ".ods", ".parquet", ".json") or data[:4] == b"PAR1" or data[:2] == b"PK":
        return False
    return ext in TEXT_EXT or not ext


_FAST_POINT = re.compile(r"-?(?:0|[1-9]\d{0,14})(?:\.\d+)?(?:[eE][+-]?\d{1,3})?")
_FAST_COMMA = re.compile(r"-?(?:0|[1-9]\d{0,14})(?:,\d+)?")


def _fast_column(col: list, comma: bool):
    """Numbers of the plain cells of a text column at once: (values with NaN elsewhere, indices of the other filled
    cells), or None when the column is mostly something else. Plain = `1.5`, `-3`, `2e-5` (decimal comma: `1,5`)
    without grouping, markers or leading zeros; such a cell gets the same value `classify` gives it."""
    fm = (_FAST_COMMA if comma else _FAST_POINT).fullmatch
    ok = [bool(s) and fm(s) is not None for s in col]
    n_ok = sum(ok)
    if n_ok * 2 < sum(1 for s in col if s):
        return None
    x = np.full(len(col), np.nan)
    sel = np.array(ok, bool)
    try:
        x[sel] = np.array([s.replace(",", ".") for s, o in zip(col, ok) if o], dtype=float)
    except ValueError:
        return None
    if not np.isfinite(x[sel]).all():
        return None
    return x, [i for i, (s, o) in enumerate(zip(col, ok)) if s and not o]


def _bulk(b: Builder, rows: list, comma: bool | None) -> None:
    """Fill the builder from all rows of a text file, column by column (numbers of plain cells without a per-cell
    call). Other cells go through `classify` exactly as in `Builder.row`."""
    n = len(rows)
    w = max((len(r) for r in rows), default=0)
    if w > MAX_COLS:
        raise ReadError(f"{b.name}: mehr als {MAX_COLS} Spalten")
    if n * w > MAX_CELLS:
        raise ReadError(f"{b.name}: zu viele Zellen (höchstens {MAX_CELLS:,})".replace(",", "'"))
    num = np.full((n, w), np.nan)
    typ = np.zeros((n, w), np.uint8)
    for c in range(w):
        col = [r[c] if c < len(r) else "" for r in rows]
        fast = _fast_column(col, comma) if comma is not None else None
        if fast is not None:
            x, todo = fast
            num[:, c] = x
            typ[:, c] = np.where(np.isfinite(x), NUM, EMPTY)
        else:
            todo = [i for i, s in enumerate(col) if s]
        for i in todo:
            t, v, txt = classify(col[i], b.dec, b.tn, b.decimal)
            if t == EMPTY:
                continue
            typ[i, c], num[i, c] = t, v
            if txt is not None:
                b.text[(i, c)] = txt
    _finish(b, num, typ)


def _finish(b: Builder, num, typ) -> None:
    n, w = typ.shape
    b.num_chunks, b.typ_chunks, b.n = [num], [typ], n
    filled = typ != 0
    if filled.any():
        b.last_row = int(np.nonzero(filled.any(axis=1))[0][-1])
        b.used_cols = int(np.nonzero(filled.any(axis=0))[0][-1]) + 1
    b.width = max(w, 1)


def _bulk_values(b: Builder, rows: list) -> None:
    """Fill the builder from rows of Python values (xlsx, ods …), column by column: a column of only numbers and
    empty cells becomes one array without a call per cell; every other cell goes through `classify`."""
    n = len(rows)
    w = max((len(r) for r in rows), default=0)
    if w > MAX_COLS:
        raise ReadError(f"{b.name}: mehr als {MAX_COLS} Spalten")
    if n * w > MAX_CELLS:
        raise ReadError(f"{b.name}: zu viele Zellen (höchstens {MAX_CELLS:,})".replace(",", "'"))
    num = np.full((n, w), np.nan)
    typ = np.zeros((n, w), np.uint8)
    for c in range(w):
        col = [r[c] if c < len(r) else None for r in rows]
        if set(map(type, col)) <= {float, int, type(None)}:
            x = np.array([np.nan if v is None else v for v in col], dtype=float)
            fin = np.isfinite(x)
            num[:, c] = np.where(fin, x, np.nan)
            typ[:, c] = np.where(fin, NUM, EMPTY)
            continue
        for i, v in enumerate(col):
            if v is None or (isinstance(v, str) and not v.strip()):
                continue
            t, x, s = classify(v, b.dec, b.tn, b.decimal)
            if t == EMPTY:
                continue
            typ[i, c], num[i, c] = t, x
            if s is not None:
                b.text[(i, c)] = s
    _finish(b, num, typ)


_QUOTED = re.compile(r'"[^"]*(?:""[^"]*)*"')


def _flat_quotes(text: str) -> str:
    """The text with line breaks inside quoted cells replaced by a space, so that every line is one row (the sniffing
    of labtable works line by line)."""
    if '"' not in text:
        return text
    return _QUOTED.sub(lambda m: re.sub(r"\r?\n|\r", " ", m.group(0)) if "\n" in m.group(0) or "\r" in m.group(0) else m.group(0), text)


def read_text(text: str, name: str, sep: str | None = None, decimal: str | None = None) -> list[Sheet]:
    """Delimited text. `sep` / `decimal` (import options) override the guess; quoted cells may span lines."""
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ReadError("Datei ist leer")
    try:
        flat = _flat_quotes(text)
        g = LT.sniff(flat, sep=sep, decimal=decimal)
    except ValueError as e:
        raise ReadError(str(e)) from None
    sep_c = g["sep"]
    if sep_c == " " and not g["ncol"] and g["sep_guessed"]:
        sep_c = "\t" if "\t" in text else ";" if text.count(";") > text.count(",") else ","
    dec_o = LT.resolve_decimal(decimal)
    comma = bool(g["dec_comma"]) if sep_c != "," or dec_o else False
    b = Builder(_stem(name), dec_comma=g["dec_comma"], text_numbers=True, decimal=dec_o)
    if sep_c == " ":
        rows = [ln.split() for ln in text.splitlines()]
    else:
        rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text, newline=""), delimiter=sep_c)]
        if rows and _SEP_LINE.match(sep_c.join(rows[0])):
            rows[0] = []                              # "sep=;" of an Excel CSV is not data (the row stays empty)
    _bulk(b, rows, comma)
    # the sniffed lines of `flat` are the rows of the sheet (a quoted cell with line breaks is one row)
    b.meta = {"sep": {"\t": "tab", " ": "space"}.get(sep_c, sep_c), "dec_comma": g["dec_comma"],
              "header": g["header"], "units": g["units"], "start": g["start"], "end": g["end"], "ncol": g["ncol"],
              "sep_guessed": g["sep_guessed"], "decimal_guessed": g["decimal_guessed"]}
    return [b.sheet()]


def read_paste(text: str, name: str = "Eingefügt") -> list[Sheet]:
    return read_text(text, name)


_SI_UNIT = {"t": "s", "E": "V", "I": "A", "f": "Hz", "Zre": "Ω", "Zim": "Ω", "Q": "mAh"}


def read_echem(data: bytes, name: str) -> list[Sheet]:
    """EC-10: an EC-Lab (.mpt) or Gamry (.DTA) export through `labcalc.echem_files`: one sheet with a names line,
    a units line and the data. Potential, current, time, frequency, impedance and charge are in V, A, s, Hz, Ω and mAh
    (converted by the reader); other columns keep their unit. A Gamry file with several CURVE tables gets a `cycle`
    column. `sheet.meta["echem"]` holds format, technique and kind (cv, lsv, ca, ocp, eis, cycler) for the first guess."""
    from labcalc import echem_files as EF
    try:
        res = EF.read(decode_text(data), name)
    except EF.EchemFileError as e:
        raise ReadError(f"Elektrochemie-Datei: {e}") from None
    inv = {k: r for r, k in res["roles"].items()}
    names, units = [], []
    for k, c in enumerate(res["columns"]):
        n, r = str(c["name"]), inv.get(k)
        if r == "Zim" and c.get("si") and n.startswith("-"):
            n = n[1:]                                  # the reader turned −Z'' into Z''
        names.append(n)
        units.append(_SI_UNIT[r] if r in _SI_UNIT and c.get("si") else str(c.get("unit") or ""))
    lines = ["\t".join(names), "\t".join(units)]
    for i in range(res["n"]):
        row = []
        for c in res["columns"]:
            x = c["values"][i] if i < len(c["values"]) else None
            row.append("" if x is None or (isinstance(x, float) and not np.isfinite(x)) else
                       format(float(x), ".12g") if isinstance(x, (int, float)) else str(x).replace("\t", " "))
        lines.append("\t".join(row))
    sh = read_text("\n".join(lines) + "\n", name, sep="tab", decimal="point")[0]
    meta = res.get("meta") or {}
    sh.meta["echem"] = {"format": res["format"], "kind": res["kind"],
                        "technique": str(meta.get("technique") or meta.get("TAG") or "")[:60]}
    return [sh]

# ----------------------------------------------------------------------------- xlsx
_NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_CELL = re.compile(rb'<c r="([A-Z]{1,3}\d{1,7})"(?:[^>/]|/(?!>))*>(.*?)</c>', re.S)
_MERGE = re.compile(rb'<mergeCell ref="([A-Z]{1,3}\d{1,7})(?::([A-Z]{1,3}\d{1,7}))?"')


def _xlsx_parts(z: zipfile.ZipFile) -> dict:
    """Sheet name → (zip part, state) from workbook.xml and its relations."""
    try:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    except (KeyError, ET.ParseError):
        return {}
    target = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for s in wb.iter(_NS_MAIN + "sheet"):
        t = target.get(s.get(_NS_REL + "id")) or ""
        t = t.lstrip("/")
        part = t if t.startswith("xl/") else "xl/" + t
        out[s.get("name")] = (part, s.get("state") or "visible")
    return out


def _xml_extras(xml: bytes):
    """Merged ranges and formulas without a stored value, read straight from the sheet XML."""
    merged = []
    for m in _MERGE.finditer(xml):
        r0, c0 = parse_ref(m.group(1).decode())
        r1, c1 = parse_ref((m.group(2) or m.group(1)).decode())
        merged.append([r0, c0, r1, c1])
    formulas = {}
    if b"<f" in xml:
        for m in _CELL.finditer(xml):
            inner = m.group(2)
            if b"<f" in inner and (b"<v>" not in inner or b"<v></v>" in inner):
                f = re.search(rb"<f[^>]*>(.*?)</f>", inner, re.S)
                formulas[parse_ref(m.group(1).decode())] = "=" + (f.group(1).decode("utf-8", "replace") if f else "…")
    return merged, formulas


def read_xlsx(data: bytes, name: str) -> list[Sheet]:
    try:
        import openpyxl
    except ImportError as e:                              # pragma: no cover
        raise ReadError("openpyxl fehlt (pip install openpyxl)") from e
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = _xlsx_parts(z)
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError) as e:
        raise ReadError(f"Excel-Datei unlesbar: {e}") from e
    out = []
    try:
        for ws in wb.worksheets:
            b = Builder(ws.title[:60])
            part, state = parts.get(ws.title, (None, "visible"))
            merged, formulas = [], {}
            if part:
                try:
                    merged, formulas = _xml_extras(z.read(part))
                except KeyError:
                    pass
            if state != "visible":
                b.notes.append("Blatt ist in Excel ausgeblendet")
            rows = [[Err(v.strip()) if v.__class__ is str and v[:1] == "#" and v.strip() in _ERRS else v for v in row]
                    for row in ws.iter_rows(values_only=True)]
            _bulk_values(b, rows)
            b.merged = merged
            sh = b.sheet()
            if formulas:
                sh = _mark_formulas(sh, formulas)
            out.append(sh)
    finally:
        wb.close()
    if not out:
        raise ReadError("Arbeitsmappe ohne Blätter")
    return out


_ERRS = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!", "#SPILL!", "#CALC!", "#GETTING_DATA"}


def _mark_formulas(sh: Sheet, formulas: dict) -> Sheet:
    """Formulas without a stored value: mark the cells and say so (values must be recalculated in Excel first)."""
    import numpy as np
    from .sheet import FORMULA, ref
    rows = max(sh.rows, 1 + max(r for r, _ in formulas))
    cols = max(sh.cols, 1 + max(c for _, c in formulas))
    if (rows, cols) != (sh.rows, sh.cols):
        num = np.full((rows, cols), np.nan)
        typ = np.zeros((rows, cols), np.uint8)
        num[:sh.rows, :sh.cols], typ[:sh.rows, :sh.cols] = sh.num, sh.typ
        sh.num, sh.typ = num, typ
    for (r, c), f in formulas.items():
        sh.typ[r, c] = FORMULA
        sh.text[(r, c)] = f[:500]
    cells = sorted(formulas)
    sh.notes.append(f"{len(cells)} Formel(n) ohne gespeicherten Wert, z. B. "
                    + ", ".join(ref(r, c) for r, c in cells[:8])
                    + " – in Excel neu berechnen und speichern")
    return sh


# ----------------------------------------------------------------------------- xls
def read_xls(data: bytes, name: str) -> list[Sheet]:
    try:
        import xlrd
    except ImportError as e:                              # pragma: no cover
        raise ReadError("xlrd fehlt (pip install xlrd)") from e
    try:
        book = xlrd.open_workbook(file_contents=data, formatting_info=True, on_demand=True)
    except Exception:  # noqa: BLE001 - formatting_info fails for some files; retry without
        try:
            book = xlrd.open_workbook(file_contents=data, on_demand=True)
        except Exception as e:  # noqa: BLE001
            raise ReadError(f"xls-Datei unlesbar: {e}") from e
    out = []
    for i in range(book.nsheets):
        sh = book.sheet_by_index(i)
        b = Builder(sh.name[:60])
        for r in range(sh.nrows):
            vals = []
            for c in range(sh.ncols):
                t, v = sh.cell_type(r, c), sh.cell_value(r, c)
                if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    vals.append(None)
                elif t == xlrd.XL_CELL_DATE:
                    try:
                        vals.append(xlrd.xldate.xldate_as_datetime(v, book.datemode))
                    except (ValueError, OverflowError):
                        vals.append(v)
                elif t == xlrd.XL_CELL_BOOLEAN:
                    vals.append(bool(v))
                elif t == xlrd.XL_CELL_ERROR:
                    vals.append(Err(xlrd.error_text_from_code.get(v, "#?")))
                else:
                    vals.append(v)
            b.row(vals)
        b.merged = [[r0, c0, r1 - 1, c1 - 1] for r0, r1, c0, c1 in getattr(sh, "merged_cells", [])]
        if getattr(sh, "visibility", 0):
            b.notes.append("Blatt ist in Excel ausgeblendet")
        out.append(b.sheet())
        book.unload_sheet(i)
    return out


# ----------------------------------------------------------------------------- ods
_T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
_O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
_X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_DUR = re.compile(r"^-?P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?$")


def _ods_value(cell):
    vt = cell.get(_O + "value-type")
    if vt in ("float", "percentage", "currency"):
        try:
            return float(cell.get(_O + "value"))
        except (TypeError, ValueError):
            return None
    if vt == "date":
        import datetime as dt
        s = cell.get(_O + "date-value") or ""
        try:
            return dt.datetime.fromisoformat(s) if "T" in s else dt.date.fromisoformat(s)
        except ValueError:
            return s
    if vt == "time":
        m = _DUR.match(cell.get(_O + "time-value") or "")
        if m:
            d, h, mi, s = (float(x or 0) for x in m.groups())
            import datetime as dt
            return dt.timedelta(days=d, hours=h, minutes=mi, seconds=s)
    if vt == "boolean":
        return (cell.get(_O + "boolean-value") or "").lower() == "true"
    txt = "\n".join("".join(p.itertext()) for p in cell.iter(_X + "p"))
    if not vt and cell.get(_T + "formula"):
        return Formula(cell.get(_T + "formula"))
    if txt.startswith("#") and txt.strip() in _ERRS | {"Err:502", "#NAME?"}:
        return Err(txt.strip())
    return txt or None


def read_ods(data: bytes, name: str) -> list[Sheet]:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        f = z.open("content.xml")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ReadError(f"ODS-Datei unlesbar: {e}") from e
    out, b, pending, r = [], None, 0, 0
    try:
        for ev, el in ET.iterparse(f, events=("start", "end")):
            tag = el.tag
            if ev == "start" and tag == _T + "table":
                b, pending, r = Builder((el.get(_T + "name") or f"Tabelle{len(out) + 1}")[:60]), 0, 0
                continue
            if ev != "end" or b is None:
                continue
            if tag == _T + "table-row":
                rep = int(el.get(_T + "number-rows-repeated") or 1)
                vals, c, gap = [], 0, 0
                for cell in el:
                    if cell.tag not in (_T + "table-cell", _T + "covered-table-cell"):
                        continue
                    crep = int(cell.get(_T + "number-columns-repeated") or 1)
                    v = _ods_value(cell) if cell.tag == _T + "table-cell" else None
                    cs, rs = int(cell.get(_T + "number-columns-spanned") or 1), int(cell.get(_T + "number-rows-spanned") or 1)
                    if cs > 1 or rs > 1:
                        b.merged.append([r, c, r + rs - 1, c + cs - 1])
                    if v is None:
                        gap += crep                     # empty cells: only written when a value follows (keeps positions)
                    else:
                        if gap:
                            vals.extend([None] * gap)
                            gap = 0
                        if len(vals) + crep > MAX_COLS:
                            raise ReadError(f"{b.name}: mehr als {MAX_COLS} Spalten (wiederholte Zelle in Zeile {r + 1})")
                        vals.extend([v] * crep)
                    c += crep
                if not vals:
                    pending += rep
                else:
                    if pending:
                        b.empty_rows(pending)
                        pending = 0
                    if rep > MAX_ODS_REPEAT:            # a filled row repeated very often (e.g. to the sheet end)
                        b.notes.append(f"Zeile {r + 1} wiederholt sich {rep}-mal – nur {MAX_ODS_REPEAT}-mal gelesen")
                        b.meta.setdefault("truncated", []).append(
                            {"what": f"Blatt {b.name}, Zeile {r + 1}: wiederholte Zeile", "kept": MAX_ODS_REPEAT, "total": rep})
                    for _ in range(min(rep, MAX_ODS_REPEAT)):
                        b.row(vals)
                r += rep
                el.clear()
            elif tag == _T + "table":
                out.append(b.sheet())
                b = None
                el.clear()
    except ET.ParseError as e:
        raise ReadError(f"ODS-Datei unlesbar: {e}") from e
    if not out:
        raise ReadError("ODS-Datei ohne Tabellen")
    return out


# ----------------------------------------------------------------------------- json
def read_json(data: bytes, name: str) -> list[Sheet]:
    try:
        d = json.loads(LT.decode(data))
    except json.JSONDecodeError as e:
        raise ReadError(f"JSON unlesbar: {e}") from e
    b = Builder(_stem(name))

    def cell(v):
        return json.dumps(v, ensure_ascii=False)[:2000] if isinstance(v, (dict, list)) else v

    if isinstance(d, dict) and d.get("schema") == "suite.dataset/1" and isinstance(d.get("header"), dict) \
            and isinstance(d.get("data"), dict):                                                       # own export
        cols = [c for c in d["header"].get("columns") or [] if isinstance(c, dict) and c.get("key") in d["data"]]
        b.row([str(c.get("name") or c["key"]) for c in cols])
        b.row([str(c.get("unit") or "") for c in cols])
        n = max((len(d["data"][c["key"]]) for c in cols), default=0)
        for i in range(n):
            b.row([d["data"][c["key"]][i] if i < len(d["data"][c["key"]]) else None for c in cols])
    elif isinstance(d, dict) and isinstance(d.get("columns"), list) and isinstance(d.get("data"), list):  # pandas split
        b.row([str(c) for c in d["columns"]])
        for row in d["data"]:
            b.row([cell(v) for v in (row if isinstance(row, list) else [row])])
    elif isinstance(d, dict) and d and all(isinstance(v, list) for v in d.values()):            # columns
        keys = list(d)
        b.row(keys)
        for i in range(max(len(v) for v in d.values())):
            b.row([cell(d[k][i]) if i < len(d[k]) else None for k in keys])
    elif isinstance(d, list) and d and all(isinstance(x, dict) for x in d):                      # records
        keys = []
        for x in d:
            keys.extend(k for k in x if k not in keys)
        b.row(keys)
        for x in d:
            b.row([cell(x.get(k)) for k in keys])
    elif isinstance(d, list) and d and all(isinstance(x, list) for x in d):                      # rows
        for x in d:
            b.row([cell(v) for v in x])
    else:
        raise ReadError("JSON: erwartet werden Datensätze [{…}], Spalten {name: […]}, Zeilen [[…]] "
                        "oder {columns, data}")
    return [b.sheet()]


# ----------------------------------------------------------------------------- parquet
def read_parquet(data: bytes, name: str) -> list[Sheet]:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as e:                              # optional dependency (README, methods page)
        raise ReadError(PARQUET_MISSING) from e
    try:
        t = pq.read_table(pa.BufferReader(data))
    except Exception as e:  # noqa: BLE001
        raise ReadError(f"Parquet unlesbar: {e}") from e
    b = Builder(_stem(name))
    b.row(t.column_names)
    cols = [t.column(i).to_pylist() for i in range(t.num_columns)]
    for i in range(t.num_rows):
        b.row([c[i] for c in cols])
    return [b.sheet()]

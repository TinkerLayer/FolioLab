"""Exports of a dataset (DP-10): CSV, XLSX (data + "Protokoll"), JSON (lossless), Parquet.

All exports keep every row (flags never delete rows); exclusions and flags are in the XLSX "Protokoll" sheet and in
JSON. Each export reads back to the same columns, units and values (`reimport`).
"""
from __future__ import annotations

import csv
import io
import json
import math
import re

import numpy as np

import labdataset as DS

FORMATS = {"csv": ("text/csv", ".csv"), "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
           "json": ("application/json", ".json"), "parquet": ("application/vnd.apache.parquet", ".parquet")}
FLAG_NAMES = {"outlier": "Ausreisser", "below_lod": "unter Nachweisgrenze", "above_range": "über Messbereich",
              "missing": "fehlend", "duplicate": "doppelt", "excluded": "ausgeschlossen", "interpolated": "interpoliert",
              "parse_error": "Lesefehler", "note": "Hinweis"}


def head_text(c: dict) -> str:
    return c["name"] + (f" [{c['unit']}]" if c.get("unit") else "")


def _cell(c, v):
    if c["dtype"] == "number":
        f = float(v)
        return None if not math.isfinite(f) else f
    return str(v)


FLAG_NAMES_EN = {"outlier": "outlier", "below_lod": "below detection limit", "above_range": "above range", "missing": "missing",
                 "duplicate": "duplicate", "excluded": "excluded", "interpolated": "interpolated", "parse_error": "unreadable",
                 "note": "note"}
CSV_USED, CSV_FLAGS = "verwendet", "Markierungen"         # the two cleaning-state columns at the end of a CSV (German files)
CSV_USED_EN, CSV_FLAGS_EN = "used", "flags"               # ... and in a file exported from the English page


def row_flags(ds: DS.Dataset, lang: str = "de") -> list[str]:
    """Per row: its flags as text, e.g. "Ausreisser in c (ausgeschlossen: Luftblase); unter Nachweisgrenze in d"
    (`lang` "en": "outlier in c (excluded: ...); below detection limit in d"; reasons typed by the user stay as written)."""
    en = lang == "en"
    fn = FLAG_NAMES_EN if en else FLAG_NAMES
    names = {c["key"]: c["name"] for c in ds.columns}
    out = [[] for _ in range(ds.rows)]
    for f in ds.header.get("flags") or []:
        s = fn.get(f["code"], f["code"]) + (f" in {names.get(f['col'], f['col'])}" if f.get("col") else "")
        if f.get("excluded"):
            s += (" (excluded" if en else " (ausgeschlossen") + (f": {f['reason']}" if f.get("reason") else "") + ")"
        elif f.get("reason"):
            s += f" ({f['reason']})"
        out[f["row"]].append(s)
    return ["; ".join(x) for x in out]


# CSV presets: delimiter, decimal sign, byte order mark. "plain" is what pgfplots and scripts read; the two Excel
# presets open in a double click (German Excel wants semicolons and decimal commas; the mark makes it read UTF-8).
CSV_PRESETS = {"plain": {"sep": ",", "dec": ".", "bom": False}, "excel_de": {"sep": ";", "dec": ",", "bom": True},
               "excel_en": {"sep": ",", "dec": ".", "bom": True}}


def to_csv(ds: DS.Dataset, flags: bool = True, preset: str = "plain", lang: str = "de") -> bytes:
    """One header line "name [unit]", then the rows. `preset` (CSV_PRESETS): "plain" point decimals and comma separator
    without a byte order mark (pgfplots, scripts; the default), "excel_de" semicolon, decimal comma and UTF-8 mark
    (German Excel), "excel_en" comma, point and UTF-8 mark. With `flags` (default) two columns follow the data:
    "verwendet" (1 = used, 0 = excluded by a recorded decision) and "Markierungen" (every flag of the row with column,
    exclusion and reason), so the file keeps its cleaning state. `reimport` recognises and drops them. With `lang` "en"
    the two headers are "used" and "flags" and the flag texts are English; "de" (default) keeps the German names."""
    p = CSV_PRESETS.get(preset)
    if p is None:
        raise ValueError(f"CSV-Vorgabe „{preset}“ unbekannt ({', '.join(CSV_PRESETS)})")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=p["sep"], lineterminator="\r\n" if p["bom"] else "\n")
    w.writerow([head_text(c) for c in ds.columns] + (([CSV_USED_EN, CSV_FLAGS_EN] if lang == "en" else [CSV_USED, CSV_FLAGS]) if flags else []))
    cols = []
    for c in ds.columns:
        a = ds.data[c["key"]]
        if c["dtype"] == "number":
            a = a.astype(float)
            col = [("" if x != x or x in (math.inf, -math.inf) else repr(x)) for x in a.tolist()]
            if p["dec"] == ",":
                col = [s.replace(".", ",") for s in col]
        else:
            col = [str(x) for x in a.tolist()]
        cols.append(col)
    if flags:
        used = ds.used_mask()
        cols += [["1" if u else "0" for u in used.tolist()], row_flags(ds, lang)]
    w.writerows(zip(*cols) if cols else [])
    return (b"\xef\xbb\xbf" if p["bom"] else b"") + buf.getvalue().encode("utf-8")

def to_json(ds: DS.Dataset) -> bytes:
    """Lossless: the dataset header (columns, conditions, flags, provenance, hash) and the values."""
    data = {c["key"]: [_cell(c, x) for x in ds.data[c["key"]].tolist()] for c in ds.columns}
    return json.dumps({"schema": DS.SCHEMA, "header": ds.header, "data": data}, ensure_ascii=False).encode("utf-8")


def from_json(raw: bytes) -> DS.Dataset:
    d = json.loads(raw.decode("utf-8"))
    if not isinstance(d, dict) or d.get("schema") != DS.SCHEMA:
        raise DS.DatasetError("Keine Datensatz-Datei (suite.dataset/1)")
    head = d["header"]
    ds = DS.Dataset(head, d["data"])
    if head.get("data_hash") and ds.header["data_hash"] != head["data_hash"]:
        raise DS.DatasetError("Datensatz-Datei: Werte passen nicht zur Prüfsumme")
    return ds


def protocol_rows(ds: DS.Dataset, describe=None, lang: str = "de") -> list[list]:
    """Lines of the protocol sheet: title, hash, files, recipe, cleaning steps with counts, conditions, flags.
    With `lang` "en" all labels and the module's own texts are English; names and reasons typed by the user stay as written."""
    from .clean import en_text
    en = lang == "en"
    T = (lambda de, e: e) if en else (lambda de, e: de)
    h = ds.header
    rows = [[T("Datensatz", "Dataset"), h["title"]], [T("Zeilen", "Rows"), ds.rows], [T("Spalten", "Columns"), len(ds.columns)],
            [T("SHA-256 der Daten", "SHA-256 of the data"), h["data_hash"]], []]
    prov = h.get("provenance") or {}
    chain, p = [], prov
    while isinstance(p, dict) and p:
        chain.append(p)
        p = p.get("parent_provenance")
    files = next((x.get("files") for x in chain if x.get("files")), []) or []
    if files:
        rows.append([T("Quelldateien", "Source files"), "SHA-256", T("Blatt", "Sheet"), T("Bereiche", "Ranges")])
        rows += [[f.get("name", ""), f.get("sha256", ""), f.get("sheet", ""), ", ".join(f.get("ranges") or [])] for f in files]
        rows.append([])
    recipe = next((x.get("recipe") for x in chain if x.get("recipe")), []) or []
    if recipe:
        rows.append([T("Lesen (Rezept)", "Reading (recipe)")])
        rows += [[i + 1, (describe(s, "en") if en else describe(s)) if describe else json.dumps(s, ensure_ascii=False)]
                 for i, s in enumerate(recipe)]
        rows.append([])
    steps = [s for x in reversed(chain) for s in (x.get("steps") or [])]
    if steps:
        rows.append([T("Bereinigen und Umrechnen", "Cleaning and conversion"), T("Zeilen vorher", "Rows before"), T("Zeilen nachher", "Rows after"),
                     T("Markierungen nachher", "Flags after"), T("ausgeschlossen nachher", "Excluded after")])
        rows += [[(s.get("text_en") or en_text(s.get("text", s.get("op")))) if en else s.get("text", s.get("op")),
                  s.get("rows_before"), s.get("rows_after"), s.get("flags_after"), s.get("excluded_after")] for s in steps]
        rows.append([])
    if h.get("conditions"):
        rows.append([T("Bedingung", "Condition"), T("Wert", "Value"), T("Einheit", "Unit"), T("aus", "from")])
        rows += [[k, v.get("value"), v.get("unit", ""), v.get("from", "")] for k, v in h["conditions"].items()]
        rows.append([])
    cut = [t for x in chain for t in (x.get("truncations") or [])]
    if cut:
        rows.append([T("GEKÜRZT", "TRUNCATED"), T("behalten", "kept"), T("insgesamt", "total")])
        rows += [[en_text(t.get("what", "")) if en else t.get("what", ""), t.get("kept"), t.get("total")] for t in cut]
        rows.append([])
    ukeys = {c.get("u") for c in ds.columns if c.get("u")}
    rows.append([T("Spalte", "Column"), T("Schlüssel", "Key"), T("Einheit", "Unit"), T("Grösse", "Quantity"), T("Rolle", "Role"), "Symbol",
                 T("Hinweis", "Note"), T("Art der Unsicherheit", "Type of uncertainty")])
    rows += [[c["name"], c["key"], c.get("unit", ""), c.get("kind", ""), c.get("role", ""), c.get("symbol", ""),
              c.get("note", ""), DS.u_type_text(c, lang) if c.get("role") == "uncertainty" or c["key"] in ukeys else ""]
             for c in ds.columns]
    rows.append([])
    if h.get("flags"):
        names = {c["key"]: c["name"] for c in ds.columns}
        flag_names = FLAG_NAMES_EN if en else FLAG_NAMES
        rows.append([T("Zeile", "Row"), T("Spalte", "Column"), T("Markierung", "Flag"), T("ausgeschlossen", "excluded"),
                     T("Grund", "Reason"), T("Regel", "Rule"), T("Zelltext", "Cell text")])
        rows += [[f["row"] + 1, names.get(f.get("col"), f.get("col", "")), flag_names.get(f["code"], f["code"]),
                  T("ja", "yes") if f.get("excluded") else "", f.get("reason", ""),   # a reason is the user's own text
                  en_text(f.get("rule", "")) if en else f.get("rule", ""), f.get("raw", "")]
                 for f in h["flags"][:100_000]]
        if len(h["flags"]) > 100_000:
            rows.append([T(f"GEKÜRZT: nur die ersten 100000 von {len(h['flags'])} Markierungen gelistet (alle in JSON)",
                           f"TRUNCATED: only the first 100000 of {len(h['flags'])} flags listed (all in JSON)")])
    return rows


_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _xml_text(s: str) -> str:
    return _XML_BAD.sub("", s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _sheet_xml(rows, dim: str, bold_first: bool = False, freeze: int = 0, width_a: float | None = None):
    """Rows of numbers (float), text (str) and None as SpreadsheetML (inline strings, no styles but the bold header).
    A generator of text chunks: 100 000 × 20 cells in a few seconds, where openpyxl needs about 20."""
    yield ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><dimension ref="{dim}"/><sheetViews><sheetView workbookViewId="0">'
           + (f'<pane ySplit="{freeze}" topLeftCell="A{freeze + 1}" activePane="bottomLeft" state="frozen"/>' if freeze else "")
           + "</sheetView></sheetViews><sheetFormatPr defaultRowHeight=\"15\"/>"
           + (f'<cols><col min="1" max="1" width="{width_a}" customWidth="1"/></cols>' if width_a else "") + "<sheetData>")
    buf = []
    for r, row in enumerate(rows, 1):
        cells = []
        style = ' s="1"' if bold_first and r == 1 else ""
        for v in row:
            if v is None or v == "":
                cells.append("<c/>")
            elif isinstance(v, str):
                cells.append(f'<c t="inlineStr"{style}><is><t xml:space="preserve">{_xml_text(v)}</t></is></c>')
            elif isinstance(v, bool):
                cells.append(f'<c t="b"><v>{int(v)}</v></c>')
            else:
                cells.append(f"<c><v>{v!r}</v></c>")
        buf.append(f'<row r="{r}">' + "".join(cells) + "</row>")
        if len(buf) >= 2000:
            yield "".join(buf)
            buf = []
    yield "".join(buf) + "</sheetData></worksheet>"


def to_xlsx(ds: DS.Dataset, describe=None, lang: str = "de") -> bytes:
    """Workbook with the data sheet "Daten" (names, units, values; text stays text, so `007` stays `007`) and the
    sheet "Protokoll" ("Data" and "Protocol" with `lang` "en").
    Written directly as SpreadsheetML: openpyxl needs about 20 s for 100 000 rows × 20 columns."""
    import zipfile
    sheet_data, sheet_proto = ("Data", "Protocol") if lang == "en" else ("Daten", "Protokoll")
    cols = []
    for c in ds.columns:
        a = ds.data[c["key"]]
        if c["dtype"] == "number":
            cols.append([None if (x != x or x in (math.inf, -math.inf)) else x for x in a.astype(float).tolist()])
        else:
            cols.append([str(x) for x in a.tolist()])

    def data_rows():
        yield [c["name"] for c in ds.columns]
        yield [c.get("unit", "") for c in ds.columns]
        yield from zip(*cols)

    proto = [[("" if x is None else x) for x in row] for row in protocol_rows(ds, describe, lang)]
    b = io.BytesIO()
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="{ns}" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   f'<sheet name="{sheet_data}" sheetId="1" r:id="rId1"/><sheet name="{sheet_proto}" sheetId="2" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
                   '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="{ns}">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        with z.open("xl/worksheets/sheet1.xml", "w") as f:
            for chunk in _sheet_xml(data_rows(), f"A1:{_col_letter(max(len(cols), 1))}{ds.rows + 2}", bold_first=True, freeze=2):
                f.write(chunk.encode("utf-8"))
        with z.open("xl/worksheets/sheet2.xml", "w") as f:
            for chunk in _sheet_xml(proto, f"A1:{_col_letter(max((len(r) for r in proto), default=1) or 1)}{max(len(proto), 1)}", width_a=48):
                f.write(chunk.encode("utf-8"))
    return b.getvalue()

PARQUET_MISSING = "Parquet braucht das Python-Paket pyarrow (pip install pyarrow)."


def to_parquet(ds: DS.Dataset) -> bytes:
    """Optional: needs pyarrow (not a requirement of the module); without it a ValueError with a German message."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        raise ValueError(PARQUET_MISSING) from None
    arrays, names = [], []
    for c in ds.columns:
        a = ds.data[c["key"]]
        arrays.append(pa.array(a.astype(float), type=pa.float64(), from_pandas=True) if c["dtype"] == "number"
                      else pa.array([str(x) for x in a.tolist()], type=pa.string()))
        names.append(head_text(c))
    t = pa.Table.from_arrays(arrays, names=names)
    t = t.replace_schema_metadata({b"suite.dataset": json.dumps(ds.header, ensure_ascii=False).encode("utf-8")})
    b = io.BytesIO()
    pq.write_table(t, b)
    return b.getvalue()


def export(ds: DS.Dataset, fmt: str, describe=None, flags: bool = True, preset: str = "plain", lang: str = "de") -> tuple[bytes, str]:
    if fmt == "csv":
        return to_csv(ds, flags, preset, lang), FORMATS["csv"][0]
    if fmt == "xlsx":
        return to_xlsx(ds, describe, lang), FORMATS["xlsx"][0]
    if fmt == "json":
        return to_json(ds), FORMATS["json"][0]
    if fmt == "parquet":
        return to_parquet(ds), FORMATS["parquet"][0]
    raise ValueError(f"Format „{fmt}“ unbekannt (csv, xlsx, json, parquet)")


def reimport(raw: bytes, fname: str, opts: dict | None = None) -> DS.Dataset:
    """Read an export back through the module's own readers and first guess (JSON: directly)."""
    if fname.lower().endswith(".json"):
        try:
            return from_json(raw)
        except (ValueError, KeyError):
            pass
    from . import readers as R
    from . import recipe as RC
    sh = R.load_bytes(raw, fname, opts)[0]
    steps = RC.guess(sh)
    tbl = RC.extract(sh, steps)
    if fname.lower().endswith(".csv"):              # the cleaning-state columns of to_csv are not data
        cols = tbl["columns"]
        if [c["name"] for c in cols[-2:]] == [CSV_USED_EN, CSV_FLAGS_EN]:     # English file: only the trailing pair, a data column may be called "used"
            tbl["columns"] = cols[:-2]
        else:
            tbl["columns"] = [c for c in cols if c["name"] not in (CSV_USED, CSV_FLAGS)]
    return RC.to_dataset(tbl, "Import", [], steps, "")


def same(a: DS.Dataset, b: DS.Dataset) -> list[str]:
    """Differences in names, units, types and values (keys may differ: they come from the names)."""
    out = []
    if a.rows != b.rows:
        out.append(f"Zeilen {a.rows} ≠ {b.rows}")
    ca, cb = a.columns, b.columns
    if [(c["name"], c.get("unit", ""), c["dtype"]) for c in ca] != [(c["name"], c.get("unit", ""), c["dtype"]) for c in cb]:
        out.append("Spalten: " + str([(c["name"], c.get("unit", "")) for c in cb]))
        return out
    for x, y in zip(ca, cb):
        va, vb = a.data[x["key"]], b.data[y["key"]]
        if x["dtype"] == "number":
            if not np.array_equal(np.isnan(va), np.isnan(vb)) or not np.allclose(va[~np.isnan(va)], vb[~np.isnan(vb)],
                                                                                    rtol=1e-12, atol=0):
                out.append(f"Werte in {x['name']}")
        elif list(va) != list(vb):
            out.append(f"Texte in {x['name']}")
    return out

"""Read the team-edited Word report into the renderer's format-neutral blocks.

The Word file (output/docx/startup_funding_analysis.docx) holds the report's text. This module
turns it into the same blocks report_blocks() produces: paragraphs in ReportLab's small markup,
tables, figures and references, plus the title and author block. Figures are not taken from
the Word file: the caller supplies the charts drawn from the analysis, in order, so the PDF and
LaTeX keep full-resolution and vector graphics. Uses only the standard library.
"""
from html import escape
import re
import zipfile
import xml.etree.ElementTree as ET

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
w = lambda tag: f"{{{W}}}{tag}"

SECTION = re.compile(r"^(?:[IVX]+\.\s+[A-Z0-9 ,:&()'\-–]+|REFERENCES)$")

# Grammar corrections applied to the Word text. Each is applied only if the text is still there,
# so fixing the Word file itself makes the entry a no-op.
GRAMMAR_FIXES = [
    ("both counts as “no step-up.”", "both count as “no step-up.”"),
    ("<b>Overall, the fundings decline.</b>", "<b>Overall, funding declined.</b>"),
    ("the category of start-ups have changed", "the category of start-ups has changed"),
    ("and p-values for running many tests", "and adjusted the p-values for running many tests"),
    ("between 2019–2022 with 2023–2024", "between 2019–2022 and 2023–2024"),
    ("a 48% step-up rate with only 21% stepped up", "a 48% step-up rate, while only 21% stepped up"),
    ("shut down comparing to 19% of B2B", "shut down, compared with 19% of B2B,"),
]


def _on(rpr, tag):
    el = None if rpr is None else rpr.find(w(tag))
    return el is not None and el.get(w("val")) not in ("0", "false", "none")


def _run(r):
    text, image = "", False
    for c in r:
        if c.tag == w("t"):
            text += c.text or ""
        elif c.tag in (w("br"), w("cr")):
            text += "\n"
        elif c.tag == w("tab"):
            text += " "
        elif c.tag == w("drawing") or c.tag.endswith("}pict"):
            image = True
    if not text:
        return "", image
    s = escape(text, quote=False).replace("\n", "<br/>")
    rpr = r.find(w("rPr"))
    va = None if rpr is None else rpr.find(w("vertAlign"))
    if va is not None and va.get(w("val")) == "subscript":
        s = f"<sub>{s}</sub>"
    elif va is not None and va.get(w("val")) == "superscript":
        s = f"<super>{s}</super>"
    if _on(rpr, "i"):
        s = f"<i>{s}</i>"
    if _on(rpr, "b"):
        s = f"<b>{s}</b>"
    return s, image


def _tidy(markup):
    for _ in range(3):  # merge adjacent runs with the same formatting
        markup = re.sub(r"</(b|i)>(\s*)<\1>", r"\2", markup)
    markup = re.sub(r"(\s+)</(b|i)>", r"</\2>\1", markup)  # keep spaces outside formatting
    markup = re.sub(r"<(b|i)>(\s+)", r"\2<\1>", markup)
    return re.sub(r"[ \t]{2,}", " ", markup).strip()


def _paragraph(p, links):
    parts, image = [], False
    for child in p:
        if child.tag == w("r"):
            s, img = _run(child)
            parts.append(s)
            image |= img
        elif child.tag == w("hyperlink"):
            inner = "".join(_run(r)[0] for r in child.iter(w("r")))
            href = links.get(child.get(f"{{{R}}}id"))
            parts.append(f'<link href="{href}">{inner}</link>' if href else inner)
        elif child.tag in (w("ins"), w("smartTag"), w("sdt")):
            parts.append("".join(_run(r)[0] for r in child.iter(w("r"))))
    jc = p.find(f"{w('pPr')}/{w('jc')}")
    return {"text": _tidy("".join(parts)), "image": image,
            "center": jc is not None and jc.get(w("val")) == "center"}


def _fix(text):
    for old, new in GRAMMAR_FIXES:
        text = text.replace(old, new)
    return text


def read_items(path):
    """The document body in order: ('p', paragraph dict) and ('table', rows of cell markup)."""
    with zipfile.ZipFile(path) as z:
        body = ET.fromstring(z.read("word/document.xml")).find(w("body"))
        rels = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    links = {r.get("Id"): r.get("Target") for r in rels.iter(f"{{{PKG}}}Relationship")
             if r.get("TargetMode") == "External"}
    items = []
    for el in body:
        if el.tag == w("p"):
            par = _paragraph(el, links)
            par["text"] = _fix(par["text"])
            items.append(("p", par))
        elif el.tag == w("tbl"):
            rows = [[_fix("<br/>".join(t for t in (_paragraph(p, links)["text"] for p in tc.iter(w("p"))) if t))
                     for tc in tr.iter(w("tc"))] for tr in el.iter(w("tr"))]
            items.append(("table", rows))
    return items


def _plain(markup):
    return re.sub(r"<[^>]+>", "", markup).strip()


def _bold_only(markup):
    return bool(re.fullmatch(r"<b>.*</b>", markup)) and "</b>" not in markup[:-4]


def front_matter(paragraphs):
    """Title, authors with e-mails, and affiliation lines from the paragraphs above section I."""
    lines = [p["text"] for p in paragraphs if p["text"]]
    title, names = _plain(lines[0]), [n.strip() for n in _plain(lines[1]).split(",")]
    emails, affiliation = [], []
    for line in lines[2:]:
        found = re.findall(r'href="mailto:([^"]+)"', line)
        if found:
            emails += found
        else:
            affiliation.append(_plain(line))
    emails += [""] * (len(names) - len(emails))
    return {"title": title, "authors": list(zip(names, emails)), "affiliation": affiliation}


def docx_blocks(path, figures, table_layout):
    """Blocks and front matter from the Word file.

    figures: the analysis charts as figure blocks, in document order; each Word image is replaced
    by the next one, with the caption taken from the Word file.
    table_layout: {table caption without its number: (column weights, compact)}.
    """
    items = read_items(path)
    first = next(i for i, (kind, x) in enumerate(items) if kind == "p" and SECTION.match(_plain(x["text"])))
    front = front_matter([x for kind, x in items[:first] if kind == "p"])
    blocks, figures = [], list(figures)
    pending_figure = pending_title = None
    in_list = False
    last_was_table = False
    for kind, x in items[first:]:
        if kind == "table":
            caption = re.sub(r"^TABLE [IVX]+\.\s*", "", pending_title)
            if caption not in table_layout:
                raise ValueError(f"No column layout for table: {caption}")
            weights, compact = table_layout[caption]
            headers = [re.sub(r"^<b>(.*)</b>$", r"\1", h) for h in x[0]]
            blocks.append({"kind": "table", "title": pending_title, "headers": headers, "rows": x[1:],
                           "weights": weights, "compact": compact, "note": None})
            pending_title, last_was_table = None, True
            continue
        text, plain = x["text"], _plain(x["text"])
        if x["image"]:
            pending_figure = figures.pop(0)
            continue
        if not plain:
            continue
        if pending_figure is not None:
            if not text.startswith("<b>Fig."):
                raise ValueError(f"Expected a figure caption after an image, found: {plain[:60]}")
            blocks.append({**pending_figure, "caption": text})
            pending_figure = None
            continue
        if last_was_table and x["center"] and not plain.startswith("TABLE"):
            blocks[-1]["note"] = text
            last_was_table = False
            continue
        last_was_table = False
        if plain.startswith("TABLE "):
            pending_title = text
        elif SECTION.match(plain):
            in_list = False
            blocks.append({"kind": "para", "text": plain, "style": "section"})
        elif re.match(r"\[\d+\]", plain):
            blocks.append({"kind": "para", "text": text, "style": "reference"})
        elif _bold_only(text):
            # A heading paragraph on its own; the paragraphs after it form a numbered list.
            blocks.append({"kind": "para", "text": text, "style": "lead"})
            blocks.append({"kind": "list", "items": []})
            in_list = True
        elif in_list:
            # Bold each item's first sentence so the list reads as recommendations.
            blocks[-1]["items"].append(re.sub(r"^(.+?[.!?])(\s)", r"<b>\1</b>\2", text, count=1))
        else:
            blocks.append({"kind": "para", "text": text, "style": "body"})
    if figures:
        raise ValueError(f"The Word file has {len(figures)} fewer images than the analysis figures")
    return blocks, front

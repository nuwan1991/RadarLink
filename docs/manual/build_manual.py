# RadarLink - technician manual as A4 PDF
"""Makes the PDF of the technician manual from technician-manual.md. Needs only Python and Edge or Chrome.

    python docs/manual/build_manual.py

Output, in release/SOP (not in Git):
    RadarLink Technician Manual <version>.pdf             the public one, exactly as the text file
    RadarLink Technician Manual <version> - internal.pdf  only where release/SOP/manual_internal.json exists:
        {"name": "rank and name instead of the public name", "contact": {"Phone": "..."}}

To change the manual: edit technician-manual.md, raise the issue number and add a line under 'Changes of this manual' at the end, run this again.
New screens: python docs/manual/make_pictures.py

The text file may use: # ## ### headings, paragraphs, 1. and - lists (one level inside), tables, ``` blocks, > [!NOTE] and
> [!WARNING] boxes, **bold**, *italic*, `code`, and ![caption](file "width%"); two pictures on one line stand side by side; <!-- page --> starts a new page."""
import base64, html, json, os, re, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SOURCE = os.path.join(HERE, "technician-manual.md")
OUT = os.path.join(ROOT, "release", "SOP")
PUBLIC_NAME = "Nuwan Bandara"
BROWSERS = [os.path.join(os.environ.get(v, ""), p) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
            for p in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")]
WIDE = {k: f' style="width:{w}mm"' for k, w in (("Result", 34), ("Signature", 45), ("Date", 27))}   # columns to write in
PICTURE = re.compile(r'!\[([^\]]*)\]\(([^ )]+)(?: "(\d+)%")?\)')

CSS = """
@page{size:A4;margin:15mm 16mm 16mm 20mm;
 @bottom-left{content:"%(foot)s";font:8.5pt "Segoe UI",Arial;color:#555}@bottom-right{content:"Page " counter(page);font:8.5pt "Segoe UI",Arial;color:#555}}
@page:first{@bottom-left{content:none}@bottom-right{content:none}}
*{box-sizing:border-box}body{margin:0;font:10.5pt/1.42 "Segoe UI",Arial,sans-serif;color:#111;-webkit-print-color-adjust:exact;print-color-adjust:exact}
h1{font-size:30pt;line-height:1.15;margin:62mm 0 6mm;color:#1f5fbf}.cover p{font-size:13pt;margin:0 0 3mm}.cover .box{margin-top:60mm}
h2{break-before:page;font-size:18pt;color:#1f5fbf;margin:0 0 4mm;padding-bottom:1.5mm;border-bottom:1.5pt solid #1f5fbf}
h3{font-size:12.5pt;margin:5mm 0 1.5mm;break-after:avoid}p{margin:0 0 2.5mm;orphans:2;widows:2}
ol,ul{margin:0 0 3mm;padding-left:7mm}li{margin-bottom:1.1mm;break-inside:avoid}li>ul,li>ol{margin:1mm 0 0}
table{border-collapse:collapse;width:100%%;margin:1mm 0 4mm;font-size:9.6pt;line-height:1.35}td,th{border:.75pt solid #999;padding:1.2mm 2mm;text-align:left;vertical-align:top}
th{background:#e9eef6}thead{display:table-header-group}tr{break-inside:avoid}td:empty{height:7.5mm}table.sheet td{height:8.4mm}table.sheet td:first-child{width:42%%}
code{font:9.4pt Consolas,monospace;background:#f1f3f6;padding:0 1mm;border-radius:1mm;overflow-wrap:anywhere}pre{background:#f1f3f6;border:.75pt solid #ccc;border-radius:1.5mm;padding:2mm 3mm;margin:0 0 3mm;white-space:pre-wrap;break-inside:avoid}pre code{background:none;padding:0}
.box{border-left:3pt solid #1f5fbf;background:#f3f7fd;padding:2.2mm 4mm;margin:2mm 0 4mm;break-inside:avoid}.box.warning{border-color:#c62828;background:#fdf3f2}.box p{margin:0;font-size:10.5pt}.box b:first-child{display:block}
.pics{display:flex;gap:5mm;justify-content:center;align-items:flex-start;margin:2mm 0 4mm;break-inside:avoid}figure{margin:0;text-align:center}img{width:100%%;border:.5pt solid #bbb}figcaption{font-size:9pt;color:#444;margin-top:1mm}
.toc a{display:flex;color:inherit;text-decoration:none;font-size:11.5pt;padding:1.6mm 0;border-bottom:.5pt dotted #aaa}.toc a span:first-child{flex:1}"""


def inline(t):
    """Bold, italic, code and links of one piece of text."""
    keep = []

    def code(m):
        keep.append(f"<code>{html.escape(m[1])}</code>"); return f"\0{len(keep) - 1}\0"
    t = html.escape(re.sub(r"`([^`]+)`", code, t), quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"\*(.+?)\*", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    return re.sub("\0(\\d+)\0", lambda m: keep[int(m[1])], t)


def picture(caption, file, width):
    path = os.path.join(HERE, file)
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    kind = "svg+xml" if file.endswith(".svg") else "png"
    return (f'<figure style="width:{width or 100}%"><img alt="" src="data:image/{kind};base64,{data}">'
            f"<figcaption>{inline(caption)}</figcaption></figure>")


def cells(line):
    return [inline(c.strip()) for c in line.strip().strip("|").split("|")]


def make_list(lines):
    """Lines of a list; deeper lines belong to the item above them."""
    tag, items = "ol" if re.match(r"\d", lines[0]) else "ul", []
    start = re.match(r"\d+", lines[0])
    for ln in lines:
        if ln.startswith("  "):
            items[-1][1].append(ln.strip())
        else:
            items.append((re.sub(r"^(\d+\.|-) ", "", ln), []))
    return (f"<{tag}" + (f' start="{start[0]}"' if start else "") + ">" +
            "".join(f"<li>{inline(t)}{make_list(sub) if sub else ''}</li>" for t, sub in items) + f"</{tag}>")


def to_html(text, contact, pages, foot):
    """-> (page as HTML, [(id, chapter)])."""
    lines, out, toc, i = text.split("\n"), ['<div class="cover">'], [], 0
    while i < len(lines):
        ln = lines[i]

        def block(ok):
            nonlocal i
            a = i
            while i < len(lines) and ok(lines[i]):
                i += 1
            return lines[a:i]
        if not ln.strip():
            i += 1
        elif ln.startswith("<!--"):                          # "page" starts a new page; other comments are not printed
            out.append('<div style="break-before:page"></div>' if "page" in ln else ""); i += 1
        elif ln.startswith("```"):
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(block(lambda s: not s.startswith("```")))) + "</code></pre>"); i += 1
        elif ln.startswith("#"):
            n, t = len(ln.split(" ")[0]), ln.lstrip("# ")
            if n == 2:
                if not toc:
                    out.append("</div>\0TOC\0")
                toc.append((f"c{len(toc) + 1}", t))
            out.append(f'<h{n}{f" id={toc[-1][0]}" if n == 2 else ""}>{inline(t)}</h{n}>'); i += 1
        elif ln.startswith("|"):
            rows = block(lambda s: s.startswith("|"))
            head, body = cells(rows[0]), [cells(r) for r in rows[2:]]
            sheet = ' class="sheet"' if len(head) == 2 and not any(head) else ""
            out.append(f"<table{sheet}>" + ("" if sheet else "<thead><tr>" + "".join(f"<th{WIDE.get(c, '')}>{c}</th>" for c in head) + "</tr></thead>") +
                       "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in body) + "</table>")
        elif ln.startswith(">"):
            b = [s[1:].strip() for s in block(lambda s: s.startswith(">"))]
            kind = re.match(r"\[!(\w+)\]", b[0])
            out.append(f'<div class="box {kind[1].lower()}"><p><b>{kind[1].capitalize()}</b>{inline(" ".join(b[1:]))}</p></div>')
        elif ln.startswith("!["):
            out.append('<div class="pics">' + "".join(picture(*m) for m in PICTURE.findall(ln)) + "</div>"); i += 1
        elif re.match(r"(\d+\.|-) ", ln):
            out.append(make_list(block(lambda s: re.match(r"\s*(\d+\.|-) ", s))))
        else:
            out.append("<p>" + inline(" ".join(block(lambda s: s.strip() and not re.match(r"[#>|]|!\[|```|(\d+\.|-) ", s)))) + "</p>")
            if "Collect this before you call" in out[-1] and contact:
                out.insert(-1, "<table>" + "".join(f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(v)}</td></tr>" for k, v in contact.items()) + "</table>")
    listing = "<h2>Contents</h2><div class=toc>" + "".join(
        f'<a href="#{k}"><span>{inline(t)}</span><span>{pages.get(k, "")}</span></a>' for k, t in toc) + "</div>"
    title = inline(lines[0].lstrip("# "))
    return (f"<!doctype html><html lang=en><meta charset=utf-8><title>{title}</title><style>{CSS % {'foot': foot}}</style>" +
            "\n".join(out).replace("\0TOC\0", listing)), toc


def print_pdf(page, path, work):
    src = os.path.join(work, "manual.html")
    with open(src, "w", encoding="utf-8") as f:
        f.write(page)
    exe = next((b for b in BROWSERS if os.path.exists(b)), None) or sys.exit("Edge or Chrome is needed to make the PDF.")
    if os.path.exists(path):
        os.remove(path)
    subprocess.run([exe, "--headless", "--disable-gpu", f"--user-data-dir={os.path.join(work, 'browser')}", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", f"--print-to-pdf={path}", "file:///" + src.replace("\\", "/")], capture_output=True, timeout=90)
    for _ in range(40):                                       # the browser may finish a moment after it returns
        if os.path.exists(path) and open(path, "rb").read()[-8:].strip().endswith(b"%%EOF"):
            break
        time.sleep(0.25)
    else:
        sys.exit("The PDF was not made.")
    with open(path, "rb") as f:
        return f.read()


def page_numbers(pdf, toc):
    """The page of each chapter, from the link targets in the PDF."""
    kids = re.findall(rb"/Kids\s*\[([^\]]*)\]", pdf)
    kind = {int(n): body for n, body in re.findall(rb"\n(\d+) 0 obj\s*(<<.*?)endobj", pdf, re.S)}
    order = []

    def walk(n):
        if b"/Type /Pages" in kind[n]:
            for k in re.findall(rb"(\d+) 0 R", re.search(rb"/Kids\s*\[([^\]]*)\]", kind[n])[1]):
                walk(int(k))
        else:
            order.append(n)
    walk(next(n for n, b in kind.items() if b"/Type /Pages" in b and b"/Parent" not in b))
    out = {}
    for k, _ in toc:
        m = re.search(rb"[/(]" + k.encode() + rb"\)?\s*\[\s*(\d+) 0 R", pdf)
        if m:
            out[k] = order.index(int(m[1])) + 1
    return out, len(order)


def build(text, path, contact=None):
    version = re.search(r"RadarLink version ([\d.]+) · Manual issue (\d+)", text)
    foot = f"RadarLink {version[1]} · Technician Manual · issue {version[2]}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        page, toc = to_html(text, contact, {}, foot)
        pages, _ = page_numbers(print_pdf(page, path, work), toc)
        if len(pages) != len(toc):
            print("[!] Page numbers of the contents were not found; the contents have none.")
        page, _ = to_html(text, contact, pages, foot)
        again, n = page_numbers(print_pdf(page, path, work), toc)
        if again != pages:
            sys.exit("The page numbers changed between the two passes.")
    print(f"{os.path.basename(path)}: {n} pages")


def main():
    sys.path.insert(0, ROOT)
    import radarlink_about as about
    with open(SOURCE, encoding="utf-8") as f:
        text = f.read()
    v = re.search(r"RadarLink version ([\d.]+)", text)[1]
    if v != about.VERSION:
        print(f"[!] The manual is for {v}, the program is {about.VERSION}: check the text and take new pictures.")
    os.makedirs(OUT, exist_ok=True)
    name = os.path.join(OUT, f"RadarLink Technician Manual {v}")
    build(text, name + ".pdf")
    private = os.path.join(OUT, "manual_internal.json")
    if os.path.exists(private):
        with open(private, encoding="utf-8") as f:
            p = json.load(f)
        build(text.replace(PUBLIC_NAME, p["name"]), name + " - internal.pdf", p.get("contact"))


if __name__ == "__main__":
    main()

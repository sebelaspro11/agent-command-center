#!/usr/bin/env python3
"""Build the 15-minute executive brief for the OSINT Command Centre as a .docx.

    python3 docs/build_brief.py

Requires python-docx. Output: docs/OSINT-Command-Centre-Brief.docx

Every claim in the document was taken from this repository; the figures marked
"verified" were measured on the reference host on 2026-12-03 and are reproduced
from the commit history rather than estimated.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# ---------------------------------------------------------------- palette
NAVY = RGBColor(0x14, 0x22, 0x3C)
ACCENT = RGBColor(0x1F, 0x6F, 0x8B)
GREY = RGBColor(0x55, 0x5F, 0x6D)
LIGHT = "EEF2F6"
HEADFILL = "14223C"
BANDFILL = "F6F8FA"

OUT = Path(__file__).resolve().parent / "OSINT-Command-Centre-Brief.docx"

DOC_TITLE = "OSINT Command Centre"
DOC_SUB = "Capability Briefing for Executive Review"
CLASSIFICATION = "INTERNAL"
AUTHOR = "Intelligence Engineering"
PREPARED = date(2026, 12, 4)
VERSION = "1.2"


# ---------------------------------------------------------------- helpers
def shade(cell, hex_fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def fixed_layout(table) -> None:
    """Stop Word recomputing column widths from content.

    python-docx writes widths into the cells, but leaves the table on autofit,
    and Word then ignores them. A fixed layout plus an explicit tblW is what
    actually pins the design.
    """
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)


def cell_text(cell, text: str, *, bold=False, size=9, color=None, align=None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    if align is not None:
        p.alignment = align
    run = p.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    run.font.name = "Calibri"
    if color is not None:
        run.font.color.rgb = color


def add_hyperlink(paragraph, url: str, text: str, *, size=8, color="1F6F8B"):
    """A real Word hyperlink (python-docx has no native API for this)."""
    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    c = OxmlElement("w:color")
    c.set(qn("w:val"), color)
    rPr.append(c)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(size * 2)))
    rPr.append(sz)
    rf = OxmlElement("w:rFonts")
    rf.set(qn("w:ascii"), "Consolas")
    rf.set(qn("w:hAnsi"), "Consolas")
    rPr.append(rf)
    run.append(rPr)
    t_el = OxmlElement("w:t")
    t_el.text = text
    t_el.set(qn("xml:space"), "preserve")
    run.append(t_el)
    link.append(run)
    paragraph._p.append(link)
    return link


def add_table(doc, headers, rows, widths=None, font=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        shade(hdr[i], HEADFILL)
        cell_text(hdr[i], h, bold=True, size=font, color=RGBColor(0xFF, 0xFF, 0xFF))
    for r_i, row in enumerate(rows):
        cells = t.add_row().cells
        for c_i, val in enumerate(row):
            val = str(val)
            if val.startswith("http"):
                # Render a URL as a clickable link, wrapped so long addresses
                # still fit the column.
                cell = cells[c_i]
                cell.text = ""
                para = cell.paragraphs[0]
                para.paragraph_format.space_before = Pt(2)
                para.paragraph_format.space_after = Pt(2)
                add_hyperlink(para, val, val, size=font - 0.5)
            else:
                cell_text(cells[c_i], val, size=font)
            if r_i % 2 == 1:
                shade(cells[c_i], BANDFILL)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
        fixed_layout(t)
    # keep header row repeating across pages
    tr = t.rows[0]._tr
    tr_pr = tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)
    return t


def body(doc, text, *, size=10.5, space_after=6, italic=False, color=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.12
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.italic = italic
    r.font.name = "Calibri"
    if color is not None:
        r.font.color.rgb = color
    return p


def bullet(doc, text, *, level=0, bold_lead=None):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.1
    if bold_lead:
        r = p.add_run(bold_lead)
        r.bold = True
        r.font.size = Pt(10.5)
        r.font.name = "Calibri"
    r = p.add_run(text)
    r.font.size = Pt(10.5)
    r.font.name = "Calibri"
    return p


def h1(doc, text, *, page_break=False):
    if page_break:
        doc.add_page_break()
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(15)
    r.font.name = "Calibri"
    r.font.color.rgb = NAVY
    # bottom rule
    pPr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "1F6F8B")
    borders.append(bottom)
    pPr.append(borders)
    return p


def h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(11.5)
    r.font.name = "Calibri"
    r.font.color.rgb = ACCENT
    return p


def callout(doc, label, text):
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    cell = t.rows[0].cells[0]
    cell.width = Cm(16.4)
    fixed_layout(t)
    shade(cell, LIGHT)
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(f"{label}  ")
    r.bold = True
    r.font.size = Pt(10)
    r.font.color.rgb = NAVY
    r.font.name = "Calibri"
    r2 = p.add_run(text)
    r2.font.size = Pt(10)
    r2.font.name = "Calibri"
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def add_field(paragraph, instr: str, placeholder: str = "") -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = instr
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = placeholder
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_el)
    run._r.append(fld_sep)
    run._r.append(txt)
    run._r.append(fld_end)


# ---------------------------------------------------------------- document
def build() -> None:
    doc = Document()

    # ---- base style
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    style.paragraph_format.space_after = Pt(6)

    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.6)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.3)
    sec.right_margin = Cm(2.3)
    sec.header_distance = Cm(1.2)
    sec.footer_distance = Cm(1.1)

    # ---- header
    hdr = sec.header
    ht = hdr.add_table(rows=1, cols=2, width=Cm(16.4))
    ht.rows[0].cells[0].width = Cm(12.4)
    ht.rows[0].cells[1].width = Cm(4.0)
    fixed_layout(ht)
    lc, rc = ht.rows[0].cells
    cell_text(lc, DOC_TITLE + " | Capability Brief", size=8, color=GREY)
    cell_text(rc, CLASSIFICATION, size=8, bold=True, color=ACCENT,
              align=WD_ALIGN_PARAGRAPH.RIGHT)
    # rule under header
    hp = hdr.add_paragraph()
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(0)
    pPr = hp._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "C8D2DC")
    borders.append(bottom)
    pPr.append(borders)

    # ---- footer
    ftr = sec.footer
    ft = ftr.add_table(rows=1, cols=3, width=Cm(16.4))
    ft.rows[0].cells[0].width = Cm(6.2)
    ft.rows[0].cells[1].width = Cm(4.0)
    ft.rows[0].cells[2].width = Cm(6.2)
    fixed_layout(ft)
    c1, c2, c3 = ft.rows[0].cells
    cell_text(c1, f"v{VERSION} | {PREPARED.day} {PREPARED:%B %Y}", size=8, color=GREY)
    cell_text(c2, CLASSIFICATION, size=8, color=GREY,
              align=WD_ALIGN_PARAGRAPH.CENTER)
    p3 = c3.paragraphs[0]
    p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p3.add_run("Page ")
    r.font.size = Pt(8)
    r.font.color.rgb = GREY
    add_field(p3, "PAGE", "1")
    r = p3.add_run(" of ")
    r.font.size = Pt(8)
    r.font.color.rgb = GREY
    add_field(p3, "NUMPAGES", "1")

    # ================================================== title page
    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("BRIEFING NOTE")
    r.bold = True
    r.font.size = Pt(10)
    r.font.color.rgb = ACCENT
    r.font.name = "Calibri"

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(DOC_TITLE)
    r.bold = True
    r.font.size = Pt(34)
    r.font.color.rgb = NAVY
    r.font.name = "Calibri"

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(20)
    r = p.add_run(DOC_SUB)
    r.font.size = Pt(15)
    r.font.color.rgb = GREY
    r.font.name = "Calibri"

    # thin rule
    rp = doc.add_paragraph()
    pPr = rp._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "12")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "1F6F8B")
    borders.append(bottom)
    pPr.append(borders)
    rp.paragraph_format.space_after = Pt(16)

    body(doc,
         "A multi-agent open-source intelligence capability with a live "
         "command-room display: one lead analyst directing six specialists, "
         "every finding traceable to a source that was actually opened.",
         size=11.5, color=RGBColor(0x2C, 0x3A, 0x4E))

    for _ in range(3):
        doc.add_paragraph()

    meta = doc.add_table(rows=5, cols=2)
    meta.style = "Table Grid"
    rows = [
        ("Prepared for", "Executive leadership"),
        ("Prepared by", AUTHOR),
        ("Date", f"{PREPARED.day} {PREPARED:%B %Y}"),
        ("Briefing length", "15 minutes (running order on page 2)"),
        ("Classification", f"{CLASSIFICATION}: not for external distribution"),
    ]
    for i, (k, v) in enumerate(rows):
        shade(meta.rows[i].cells[0], BANDFILL)
        cell_text(meta.rows[i].cells[0], k, bold=True, size=9)
        cell_text(meta.rows[i].cells[1], v, size=9)
    for row in meta.rows:
        row.cells[0].width = Cm(5.0)
        row.cells[1].width = Cm(11.4)
    fixed_layout(meta)

    # ================================================== contents
    doc.add_page_break()
    h1(doc, "Contents and running order")

    body(doc,
         "The brief is written to be spoken, not read aloud verbatim. Two parts "
         "are timed differently and should be called out to the audience:")

    bullet(doc, "sections 1-3 and 5-9, about eleven minutes at a normal pace. "
                "This is the spoken brief.",
           bold_lead="Spoken: ")
    bullet(doc, "section 4.3, about six minutes of reading if taken aloud. "
                "It is reference material to leave with the audience: name one "
                "agent, show the source column, and move on.",
           bold_lead="Reference: ")

    body(doc,
         "Reading every section aloud would take the full fifteen minutes with no "
         "time for questions. The running order below is built for the eleven-minute "
         "spoken version, keeping section 4 to the role table on this page.")

    add_table(
        doc,
        ["#", "Section", "What the room should take away", "Min"],
        [
            ["1", "What it is", "A team of agents that produces a reviewed report, "
             "not a chat transcript", "2"],
            ["2", "How it is built", "Four components, one shared event feed, and the "
             "three.js scene that draws it", "2"],
            ["2.1", "The 3D frontend (reference)", "Twelve modules and what each one "
             "renders, if someone asks how the room is drawn", "*"],
            ["3", "Features", "Live command room, browser tasking, report delivery", "2"],
            ["4", "The agents", "Seven roles, six delegated; each owns one artefact", "3"],
            ["4.3", "Skills and sources (reference)", "Where each procedure came "
             "from, with URLs; hand out, do not read", "*"],
            ["5", "How an investigation runs", "Five phases, gated in dependency order", "2"],
            ["6", "Self-learning", "Bounded, evidence-gated, reversible", "2"],
            ["7", "Delivery to Telegram", "Opt-in, documented, one command", "1"],
            ["8", "Verified capability and limits", "What is proven, what is not", "1"],
            ["9", "Decision requested", "What we need from leadership", "-"],
        ],
        widths=[1.0, 5.2, 9.2, 1.0],
    )

    # ================================================== 1
    h1(doc, "1. What it is", page_break=True)

    body(doc,
         "An instruction goes to a lead analyst agent. The lead delegates to six "
         "specialists: collection from the open web, social platforms and the "
         "dark web; verification; link analysis; reporting. Each specialist owns "
         "one kind of artefact and no other. A reviewer checks the output before "
         "anything is called finished.")

    body(doc,
         "Two things come out of a run. The first is files on disk: a findings "
         "register per discipline, a graded register, an entity graph, and one "
         "consolidated report. The second is a live display showing eight "
         "animated analysts at their desks, each lit by the task its agent "
         "reported.")

    callout(doc, "The distinguishing claim.",
            "The report is not a summary of what a model remembers. Every factual "
            "statement is tied to a URL that was opened, with a verbatim excerpt, "
            "a publication date and a collection timestamp. Where a source could "
            "not be reached, that is recorded as a finding rather than smoothed "
            "over.")

    h2(doc, "Why this is different from using a chat assistant")
    bullet(doc, "a chat assistant produces text; this produces a case file with "
                "traceable provenance", bold_lead="Output: ")
    bullet(doc, "one model does every step; here seven roles are separated so "
                "that the agent collecting evidence cannot also grade it",
           bold_lead="Separation: ")
    bullet(doc, "conflicts are averaged away; here contradictory findings are "
                "both retained, because the conflict is itself intelligence",
           bold_lead="Contradiction: ")
    bullet(doc, "a gap looks like a thin answer; here 'no open source located' is "
                "an explicit, auditable result", bold_lead="Gaps: ")

    # ================================================== 2
    h1(doc, "2. How it is built")

    body(doc,
         "Four components and a single file they agree on. This matters "
         "operationally: most failures when the system is moved between servers "
         "come from two components disagreeing about where that file lives.")

    add_table(
        doc,
        ["Component", "Role", "Runs as"],
        [
            ["Hermes agent", "The agent runtime. Runs the turn, spawns the "
             "specialists, reads the skills that define each discipline",
             "Command line plus background gateway"],
            ["Event plugin", "Translates agent lifecycle events onto the eight "
             "dashboard stations and appends them to one JSON line per event",
             "Loaded by Hermes at start"],
            ["Backend", "Aggregates the event feed into per-agent state and "
             "serves it over HTTP and WebSocket", "Service on port 8000, loopback only"],
            ["3D frontend", "The command room: eight desks, the robots, and the "
             "status each one reports", "Web server on port 5173"],
        ],
        widths=[3.3, 8.6, 4.5],
    )

    body(doc,
         "Everything is standard web technology and a Python service. There is no "
         "database to administer and no message queue. The only state that "
         "matters is the case directory on disk and the event feed.")

    callout(doc, "Deployment in one line.",
            "A shell script builds the Python and Node dependencies, installs the "
            "plugin and reports what is missing. A second script brings the "
            "services up. A written deployment guide covers a fresh server from "
            "zero, including the settings that silently break the display if "
            "missed.")

    # ------------------------------------------------------ 2.1
    h2(doc, "2.1 The three.js frontend, component by component")

    body(doc,
         "The command room is not a video or a pre-rendered scene. It is live "
         "geometry built in the browser with three.js and React Three Fiber, "
         "rendered every frame, and driven entirely by the event feed. The code "
         "is split into twelve modules, each with one job, so a change to how a "
         "desk looks never touches how the floor is lit. (A thirteenth file, "
         "Robot.jsx, holds a 3D figure from an earlier design and is not "
         "imported anywhere; it is noted here rather than quietly omitted.)")

    add_table(
        doc,
        ["Component", "What it renders", "Why it is separate"],
        [
            ["Scene3D.jsx", "The scene root: camera, lighting, image-based "
             "environment lighting, and the wiring from agent status to each "
             "desk", "The only place that knows the event feed exists"],
            ["Facility.jsx", "The room itself: carpet, walls, video wall, raised "
             "command dais, briefing room, equipment racks, wall clock",
             "Static architecture, built once and never re-mounted"],
            ["Workstation.jsx", "One desk: the surface, monitors, chair, cable "
             "tray, machine, and the content painted on each screen",
             "Reused eight times, so desk geometry is defined once"],
            ["Worker.jsx", "A seated analyst: pose state machine, face, hands, "
             "and posture blending between idle, working and thinking",
             "The most complex animation; isolated so it can be tuned alone"],
            ["Walker.jsx", "Two standing analysts with a planted gait, carried "
             "props and pauses", "Different locomotion model from a seated figure"],
            ["NamePlate.jsx", "The floating role label above each desk",
             "Text rendering has its own cost and billboarding rules"],
            ["Tasking.jsx", "The operator panel for starting and stopping a run",
             "The only interactive surface over the scene"],
            ["Glow.jsx", "Additive screen and floor spill",
             "Shared effect, so glow is consistent everywhere"],
            ["SoftShadow.jsx", "One radial-gradient contact shadow texture reused "
             "on every object", "Avoids a shadow map per object, which would be "
             "the first thing to exhaust frame budget"],
            ["lib/roster.js", "Per-role appearance, body language and desk "
             "position, as data", "A new discipline is one table entry"],
            ["lib/motion.js", "Damping, spring envelopes, typing and blink "
             "rhythms, and the reduced-motion guard", "Motion maths in one place, "
             "testable apart from the scene"],
            ["lib/screen.js", "Canvas painters for the monitor contents",
             "Screen text is drawn to a texture, not built as 3D text"],
        ],
        widths=[3.0, 7.6, 5.8],
        font=8.2,
    )

    body(doc,
         "Two consequences worth stating. First, the visual state is derived, "
         "not authored: a desk lights up because an event arrived, so the room "
         "cannot show activity the agents did not report. Second, motion is "
         "frame-rate independent and respects the operating system\'s "
         "reduced-motion setting, so the same posture settles in the same time "
         "on any display.")

    # ================================================== 3
    h1(doc, "3. Features")

    h2(doc, "3.1 The command room")
    body(doc,
         "Eight workstations arranged around a video wall and a raised command "
         "dais. Each station has its own body language (lean, head movement, "
         "typing rhythm), so a glance at the room reads as a staffed floor rather "
         "than a diagram. Motion is frame-rate independent and respects the "
         "operating system's reduced-motion setting.")

    body(doc,
         "The display is a viewer. Starting it starts no agent, and it never "
         "holds evidence. It shows only state and a one-line description of the "
         "current activity, both taken from the feed, so the screen cannot claim "
         "an agent is doing something the feed did not report.")

    h2(doc, "3.2 Tasking and control")
    add_table(
        doc,
        ["Feature", "Behaviour", "Safeguard"],
        [
            ["Command-line run", "Full case from a written brief",
             "Refuses a brief outside the expected case folder"],
            ["Browser tasking", "Start a run from the display, optionally scoped "
             "to a case", "Off by default; requires a configured token, because "
             "it spends model budget"],
            ["Stop", "Terminates the turn's worker processes",
             "Killing the client alone was found insufficient; the fix targets "
             "the workers"],
            ["Report on the big screen", "Finished report served read-only and "
             "shown full screen", "Dashboard is untouched underneath and returns "
             "when the window closes"],
        ],
        widths=[3.6, 6.4, 6.4],
    )

    h2(doc, "3.3 Evidence handling")
    body(doc,
         "Each finding is one atomic assertion held to a schema: identifier, "
         "requirement it answers, verbatim excerpt, URL, publication date, "
         "collection time, assertion class, verification status and confidence. "
         "Pages cited are captured to disk and hashed, so a later check can prove "
         "the excerpt still appears in the page it cites.")

    h2(doc, "3.4 Quality control")
    body(doc,
         "A validator scores each completed case from its artefacts alone, never "
         "by asking a model whether it did well. Eight checks:")

    add_table(
        doc,
        ["Check", "Question it answers"],
        [
            ["Report integrity", "Does the report exist, and does it end with a "
             "human-review line?"],
            ["Requirement coverage", "Is every requirement met, partial, or "
             "explicitly marked as not found?"],
            ["Evidence integrity", "Do the captured pages still match their "
             "recorded hashes?"],
            ["Quote matching", "Does each excerpt actually appear in the cited page?"],
            ["Failed-fetch misuse", "Was an unreachable source cited as if it "
             "supported a claim?"],
            ["Artefact ownership", "Did the correct role write each file?"],
            ["Specialist coverage", "Did every expected discipline deliver?"],
            ["Schema validity", "Do the records satisfy the published contract?"],
        ],
        widths=[4.4, 12.0],
    )

    # ================================================== 4
    h1(doc, "4. The agents: attribution and capability", page_break=True)

    body(doc,
         "Seven roles. Six are delegated per case; the seventh is the lead. The "
         "rule that holds the system together is that each role owns exactly one "
         "kind of artefact, and writing someone else's artefact destroys the "
         "independence that makes their check meaningful.")

    add_table(
        doc,
        ["Role", "Owns", "Capability", "Explicitly does not"],
        [
            ["Lead analyst", "Requirements, sequencing, review, the case "
             "recommendation",
             "Reads the brief, confirms the requirement set, delegates in three "
             "batches, opens and checks every artefact returned, and tests its "
             "own conclusion with three structured analytic techniques",
             "Collect, grade, write the report, or adjust a confidence value"],
            ["Web OSINT", "Documentary findings",
             "Open web pages, registries, filings; source hierarchy; per-claim "
             "corroboration; query log so a gap can be audited",
             "Social platforms, dark web, grading"],
            ["SOCMINT", "Social-media findings",
             "Accounts, narratives, timelines; separates posting time from event "
             "time; preservation notes",
             "General web collection, grading"],
            ["Dark web", "Hidden-service and extortion claims",
             "Searches and fetches hidden services over Tor; records each claim "
             "on an evidence ladder; maps infrastructure",
             "General web collection, grading"],
            ["Verification", "Grades and confidence",
             "Opens every cited source; grades publisher reliability and claim "
             "credibility separately; runs a disconfirmation pass; detects "
             "duplicate sourcing",
             "Collect new material"],
            ["Link analysis", "The entity graph",
             "Entities and documented relationships from graded findings only; "
             "closed vocabulary; separates direct from inferred and from mere "
             "co-occurrence",
             "Collect, or admit ungraded claims"],
            ["Reporting", "The consolidated report",
             "Assembles graded registers into one report; preserves "
             "contradictions; states gaps; carries confidence forward unchanged",
             "Collect, search, or re-grade"],
        ],
        widths=[2.7, 3.4, 6.6, 3.7],
        font=8.5,
    )

    h2(doc, "4.1 The four failures the design prevents")
    body(doc,
         "These are not theoretical. Each has occurred in this system and is now "
         "blocked by ownership rather than by instruction:")
    bullet(doc, "has graded its own intuition",
           bold_lead="A collector that writes a relationship ")
    bullet(doc, "has graded its own work",
           bold_lead="A verifier that collects ")
    bullet(doc, "has overruled the grader",
           bold_lead="A reporter that re-grades ")
    bullet(doc, "has removed the reviewer",
           bold_lead="A lead that writes the report ")

    h2(doc, "4.2 Desktop-to-dashboard mapping")
    body(doc,
         "The floor shows eight stations. The eighth exists on the display but "
         "has no delegated role. Analytic judgement is distributed across "
         "verification, link analysis, reporting and the lead. It is labelled "
         "honestly rather than given a job to make the room look busier.")

    add_table(
        doc,
        ["Station", "Role", "Focus"],
        [
            ["Command", "Lead analyst", "Requirements, delegation, review"],
            ["Collection", "Web OSINT", "Documentary sources"],
            ["SOCMINT", "SOCMINT", "Public social platforms"],
            ["Dark web", "Dark web", "Hidden services, extortion claims"],
            ["Verification", "Verification", "Grading and confidence"],
            ["Knowledge graph", "Link analysis", "Entities and relationships"],
            ["Reporting", "Reporting", "The consolidated report"],
            ["Analysis", "None (no role)", "Shown for completeness; no delegated work"],
        ],
        widths=[3.4, 4.0, 9.0],
    )

    # ------------------------------------------------------ 4.3
    h1(doc, "4.3 Each agent: skills, capability and source", page_break=True)

    callout(doc, "Reference section, not for reading aloud.",
            "This part answers 'where did each procedure come from'. It is meant "
            "to be handed over, or used if someone questions a source. Speaking "
            "it would take about six minutes on its own.")

    body(doc,
         "Every discipline is defined by a skill file the agent reads before it "
         "starts work, plus reference material vendored from public sources. The "
         "sources are listed with the URL each was taken from and the licence it "
         "carries, so a reader can check the provenance of any procedure the "
         "system follows. Every link was tested and returned a valid response "
         "on 4 December 2026.")

    body(doc,
         "Two points of honesty about the table. First, the Lead's reference is "
         "a skill already installed with the agent runtime, not a public "
         "repository, so it has no URL. Second, one source, the Hugging Face "
         "journalism space, publishes no licence; it was used only as a pointer "
         "file, with its face-search tooling explicitly excluded.",
         italic=True, color=GREY, size=9.5)

    skills = [
        {
            "name": "Lead analyst",
            "station": "Command",
            "summary":
                "Runs the case. Reads the tasking brief, confirms the requirement "
                "set before any collection is spent, delegates six specialists in "
                "three batches, and reviews every artefact returned. Before "
                "accepting a conclusion it tests that conclusion against "
                "competing explanations rather than defending the first one it "
                "reached. It is explicitly forbidden from writing the report, "
                "because doing so would remove the reviewer.",
            "caps": [
                "Turns a brief into numbered requirements with one owner each, and an objective stated as a single answerable question",
                "Sequences work by dependency: collection, then grading, then linking, then reporting",
                "Opens and checks each returned artefact rather than trusting the child's summary",
                "Tests its own conclusion: assumption check, competing hypotheses, and a devil's-advocacy pass",
                "Turns a strong counter-argument into a re-tasking of Verification, never into softened wording",
                "Produces the delegation record: who ran, what they delivered, what the review found",
            ],
            "skill": "skills/lead-analyst/SKILL.md",
            "sources": [
                ["osint-investigation.md",
                 "No public URL: shipped with the agent runtime",
                 "MIT (bundled)"],
                ["structured-analysis.md",
                 "https://github.com/frangelbarrera/osint-agent-skills",
                 "MIT; 2 of 117 files, rewritten"],
            ],
        },
        {
            "name": "Web OSINT",
            "station": "Collection",
            "summary":
                "Documentary collection from the open web: company pages, "
                "registries, filings, press. Every claim becomes one record with a "
                "verbatim excerpt, a URL that was actually opened, and a query log "
                "so a gap can be audited after the fact.",
            "caps": [
                "Geolocating an image or video from visible clues, to a standard a second analyst can check",
                "Dating material by shadow geometry and cross-referenced timestamps",
                "Capturing a page to disk with a hash, so the record survives link rot",
                "Stating which queries were tried when nothing was found",
            ],
            "skill": "skills/web-osint/SKILL.md",
            "sources": [
                ["geolocate.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/geolocate/SKILL.md", "MIT"],
                ["chronolocate.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/chronolocate/SKILL.md", "MIT"],
                ["archive-evidence.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/archive-evidence/SKILL.md", "MIT"],
                ["osint-toolkit.md",
                 "https://huggingface.co/spaces/fdaudens/ai-journalism-skills",
                 "not stated; pointer use only, face-search excluded"],
            ],
        },
        {
            "name": "SOCMINT",
            "station": "SOCMINT",
            "summary":
                "Analysis of public social platforms: accounts, narratives and "
                "timelines. It separates posting time from event time, preserves "
                "what was seen before it can be deleted, and refuses to treat a "
                "shared handle as a shared identity.",
            "caps": [
                "Building a narrative table with citations, and stating sentiment caveats rather than a single score",
                "Ranking evidence for a trend and showing what was excluded",
                "Recording a public post's state and timestamp before quoting it",
                "Writing an explicit 'what this cannot support' section",
            ],
            "skill": "skills/socmint/SKILL.md",
            "sources": [
                ["social-listening-brief.md",
                 "https://github.com/ScrapeCreators/social-media-research-skills/blob/main/skills/social-listening-brief/SKILL.md",
                 "MIT; shape only, paid API stripped"],
                ["trend-discovery.md",
                 "https://github.com/ScrapeCreators/social-media-research-skills/blob/main/skills/trend-discovery/SKILL.md",
                 "MIT; shape only, paid API stripped"],
            ],
        },
        {
            "name": "Dark web",
            "station": "Dark web",
            "summary":
                "Monitors publicly accessible criminal-ecosystem material and "
                "records claims about it. Nothing a criminal asserts is treated as "
                "fact. Access is judged by whether a Tor user could reach the site "
                "without belonging to the enterprise, not by whether a password is "
                "needed.",
            "caps": [
                "Searching and fetching hidden services over Tor, and recording that the source was observed directly",
                "Placing each claim on a four-rung evidence ladder from interested assertion to independent confirmation",
                "Tracking the lifecycle of an extortion claim: posted, countdown, proof, data, removed, retracted",
                "Pulling structured threat feeds and mapping infrastructure to known exploitation",
            ],
            "skill": "skills/darkweb/SKILL.md",
            "sources": [
                ["No skill vendored",
                 "No public URL: the six supplied sources offered nothing "
                 "credible for this discipline, so the local procedure is used",
                 "None"],
                ["OnionClaw v2.4.0 (engine)",
                 "https://github.com/JacobJandon/OnionClaw",
                 "Apache-2.0"],
            ],
        },
        {
            "name": "Verification",
            "station": "Verification",
            "summary":
                "The only role permitted to change a finding's standing. It opens "
                "every cited source itself, grades the publisher and the claim "
                "separately, searches deliberately for evidence the claim is "
                "wrong, and caps any single-source finding at low confidence.",
            "caps": [
                "Grading source reliability and information credibility as two independent axes",
                "Detecting duplicate sourcing: twenty re-reports of one publisher count as one source",
                "Verifying an image or video where the artefact itself is the claim",
                "Extracting individual claims from prose so each can be graded on its own",
            ],
            "skill": "skills/verification/SKILL.md",
            "sources": [
                ["attribute-claims.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/attribute-claims/SKILL.md", "MIT"],
                ["verify-image.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/verify-image/SKILL.md", "MIT"],
                ["fact-checker.md",
                 "https://huggingface.co/spaces/fdaudens/ai-journalism-skills",
                 "not stated; extraction only, verdict rejected"],
            ],
        },
        {
            "name": "Link analysis",
            "station": "Knowledge graph",
            "summary":
                "Builds the entity graph from graded findings only, so an "
                "unverified claim can never become a relationship. It separates a "
                "relationship a source states from one inferred from an attribute, "
                "and refuses to treat co-occurrence as a connection.",
            "caps": [
                "A closed, directional vocabulary of sixteen relationship types, so no term is invented",
                "Three-tier separation: direct, derived, and mere co-occurrence held outside the graph",
                "Reading a network responsibly: checking what an export omits before drawing it",
                "Keeping a holding list of matches it declined to admit, and why",
            ],
            "skill": "skills/link-analysis/SKILL.md",
            "sources": [
                ["map-a-network.md",
                 "https://github.com/Ghongha007/osint-skills/blob/main/skills/map-a-network/SKILL.md", "MIT"],
            ],
        },
        {
            "name": "Reporting",
            "station": "Reporting",
            "summary":
                "Consolidates graded registers into one report. It carries "
                "confidence forward unchanged, preserves contradictions instead of "
                "resolving them, names its gaps, and ends with an explicit "
                "human-review line. It does not re-grade or collect.",
            "caps": [
                "Condensing without inflating: the decision-relevant finding first, numbers traceable to the register",
                "Chart discipline: one question per chart, and a misleading chart refused",
                "A methodology section that admits limits rather than hiding them",
                "Requirement-by-requirement coverage, marking what could not be answered",
            ],
            "skill": "skills/reporting/SKILL.md",
            "sources": [
                ["executive-summary-generator.md",
                 "https://github.com/nimrodfisher/data-analytics-skills/blob/main/04-data-storytelling-visualization/executive-summary-generator/SKILL.md",
                 "MIT"],
                ["visualization-builder.md",
                 "https://github.com/nimrodfisher/data-analytics-skills/blob/main/04-data-storytelling-visualization/visualization-builder/SKILL.md",
                 "MIT"],
                ["methodology-explainer.md",
                 "https://github.com/nimrodfisher/data-analytics-skills/blob/main/05-stakeholder-communication/methodology-explainer/SKILL.md",
                 "MIT"],
            ],
        },
    ]

    for a in skills:
        h2(doc, f"{a['name']} | {a['station']} station")
        body(doc, a["summary"], space_after=4)
        body(doc, f"Skill file: {a['skill']}", size=9, color=ACCENT, space_after=4)

        p_cap = doc.add_paragraph()
        p_cap.paragraph_format.space_after = Pt(2)
        r = p_cap.add_run("Capabilities")
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = NAVY
        for c in a["caps"]:
            bullet(doc, c)

        p_src = doc.add_paragraph()
        p_src.paragraph_format.space_before = Pt(4)
        p_src.paragraph_format.space_after = Pt(2)
        r = p_src.add_run("Vendored sources")
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = NAVY

        add_table(
            doc,
            ["Reference in this repo", "Source", "Licence"],
            a["sources"],
            widths=[3.3, 9.3, 3.8],
            font=8.0,
        )
        doc.add_paragraph().paragraph_format.space_after = Pt(0)

    # ================================================== 5
    h1(doc, "5. How an investigation runs")

    body(doc,
         "Five phases. The order is a dependency, not a preference: grading "
         "before collection finishes grades nothing, and linking before grading "
         "would let an unverified claim become a relationship on a graph.")

    add_table(
        doc,
        ["Phase", "What happens", "Gate to proceed"],
        [
            ["1. Tasking brief",
             "The lead reads a written brief: the objective as a single "
             "question, what is deliberately out of scope, constraints, and "
             "numbered requirements with one owner each",
             "Requirements confirmed and the objective answerable; anything "
             "unanswerable is declared now"],
            ["2. Collection (3 agents in parallel)",
             "Web, social and dark web specialists collect against their assigned "
             "requirements and write findings registers",
             "All three registers exist on disk"],
            ["3. Grading and correlation (2 agents)",
             "Verification grades every finding; link analysis builds the graph "
             "from graded findings only",
             "Both registers exist on disk"],
            ["4. Reporting (1 agent)",
             "The reporting specialist consolidates into the report",
             "Report written to the case folder"],
            ["5. Review",
             "The lead opens the report and checks coverage, identifiers, "
             "sources, contradictions, gaps and the review line. On cases that "
             "reach an actionable conclusion it also runs an assumption check, "
             "a competing-hypotheses analysis and a devil's-advocacy pass",
             "Failing work returns to the reporting specialist; a strong "
             "counter-argument returns to verification. The lead rewrites "
             "neither"],
        ],
        widths=[3.6, 7.6, 5.2],
        font=8.8,
    )

    callout(doc, "Human review.",
            "Every product is marked INTERNAL and requires analyst review before "
            "operational use. The system produces a reviewed draft; it does not "
            "make decisions.")

    # ================================================== 6
    h1(doc, "6. Self-learning capability", page_break=True)

    body(doc,
         "The question a board usually asks is whether the agents improve "
         "themselves. In this system the answer is a qualified yes, and the "
         "qualification is the important part.")

    h2(doc, "6.1 What learning means here")
    body(doc,
         "There are no model weights to retrain. Each run is a one-shot session; "
         "nothing from one case reaches the next unless something writes it to "
         "disk. So improvement can only mean one thing: the written procedures "
         "the specialists read get better between runs. That is a small, legible "
         "surface, which is precisely why it can be gated and undone.")

    h2(doc, "6.2 Why the obvious approach was rejected")
    body(doc,
         "'Let the agent review its own run and rewrite its own instructions' is "
         "the intuitive design. It failed here three times, each documented:")
    bullet(doc, "a budget limit refused the reporting agent, the runtime advised "
                "the lead to finish the work itself, and it did; its own summary "
                "read as success", bold_lead="The lead wrote the report: ")
    bullet(doc, "every child was misclassified onto the reporting station; the "
                "run looked correct on the display", bold_lead="The reporter collected: ")
    bullet(doc, "a self-assessment would have reported 'cancelled' and been "
                "wrong", bold_lead="Stop did not stop: ")

    body(doc,
         "The common shape: an agent's account of its own run is not evidence. "
         "Any loop that trusts that account optimises the account instead of the "
         "work.")

    h2(doc, "6.3 The method that is implemented")
    add_table(
        doc,
        ["Stage", "Mechanism", "Who decides"],
        [
            ["Measure", "Eight artefact checks score the case from its files "
             "alone; no model is asked whether the run was good", "Rules"],
            ["Diagnose", "Each failing check maps to a named failure class and a "
             "remedy already written down, so the diagnosis is auditable",
             "Rules"],
            ["Propose", "One additive lesson per agent-fixable finding, drafted "
             "into a proposal queue", "Rules"],
            ["Apply", "A separate, deliberate step. Refuses any change that "
             "alters human-owned procedure, shortens a skill, removes a "
             "protected rule, or relaxes a prohibition", "Human gate"],
            ["Revert", "Every applied lesson is a version-control commit and can "
             "be undone in one command", "Human"],
        ],
        widths=[2.6, 9.6, 4.2],
    )

    h2(doc, "6.4 What is deliberately not learned")
    body(doc,
         "Failures that are policy questions are escalated, not learned from: a "
         "missing specialist, a role overreach, and a misused fetch are all "
         "recorded as incidents. There is also a hard ceiling of twelve lessons "
         "per discipline. The system improves; it does not drift.")

    # ================================================== 7
    h1(doc, "7. Delivering results to Telegram")

    body(doc,
         "Finished reports can be delivered to a Telegram channel. The design "
         "assumes the report leaves the machine, so delivery is never silent and "
         "never automatic by accident.")

    add_table(
        doc,
        ["Aspect", "How it works"],
        [
            ["Default delivery", "The report is sent as a document, with a "
             "caption giving case, title, timestamp and size"],
            ["Alternative", "Long reports can be sent as message text in "
             "sections instead of a file"],
            ["Per-case control", "A run can always send, never send, or ask once. "
             "With no terminal attached (scheduled or piped runs) it skips "
             "delivery and says so"],
            ["From the display", "A send button in the tasking panel posts the "
             "report for the case currently in the panel. It asks for "
             "confirmation first and stays disabled until delivery is configured"],
            ["Verification", "A check command confirms the token, the channel and "
             "that the bot has posting rights; a dry run prints exactly what "
             "would be sent"],
            ["Continuous mode", "A watch mode pushes the report again whenever it "
             "is rewritten, for live briefings"],
        ],
        widths=[4.2, 12.2],
    )

    callout(doc, "Risk stated plainly.",
            "A Telegram channel is a third-party service. Posting publishes the "
            "report outside this machine. Credentials are read from a private "
            "file, never from the command line, and are redacted from error "
            "output. Delivery failure is reported and does not fail the "
            "investigation, because the report is already on disk.")

    # ================================================== 8
    h1(doc, "8. Verified capability and limits", page_break=True)

    body(doc,
         "Everything below was measured on the reference host on 3 December "
         "2026, not estimated. Where something does not work, that is stated as "
         "plainly as where it does.")

    add_table(
        doc,
        ["Capability", "Status", "Evidence"],
        [
            ["Full case orchestration", "Working",
             "Multi-specialist cases completed end to end; artefacts on disk"],
            ["Live command room", "Working", "Eight stations driven from the event feed"],
            ["Open-web and social collection", "Working",
             "Findings registers with cited, hashed captures"],
            ["Dark-web search and fetch", "Working",
             "Hidden services searched and fetched over Tor through obfs4 "
             "bridges; a live specialist run returned real ransomware-tracking "
             "sites and fetched one at HTTP 200"],
            ["Structured analysis by the Lead", "Working, unenforced",
             "Three techniques available and read correctly by a live run; "
             "compliance is prompt-level, not checked by the validator"],
            ["Clearnet threat feeds", "Working",
             "1,810 known-exploited vulnerabilities; 100 recent leak-site "
             "victims; 1,145 group infrastructure records, in one sweep"],
            ["Local content analysis", "Working with a size limit",
             "Short pages analysed locally; a 2,500-character page exceeded the "
             "local model's 180-second limit"],
            ["Report generation and delivery", "Working",
             "Markdown report, on-screen presentation, Telegram delivery"],
            ["Self-learning loop", "Working, gated",
             "26-test suite passes; it includes six adversarial attempts to "
             "relax a rule through the apply gate, all refused"],
        ],
        widths=[4.2, 3.0, 9.2],
        font=8.6,
    )

    h2(doc, "8.1 Known limitations")
    bullet(doc, "the display has no login, so a public link exposes agent status "
                "and session identifiers. It must not be published without "
                "access control", bold_lead="Access control: ")
    bullet(doc, "dark-web access on the reference host depends on bridge "
                "configuration that does not survive a reboot; it is restored by "
                "one script", bold_lead="Environment dependency: ")
    bullet(doc, "search indexes are partial and slow; three of seventeen engines "
                "were unreachable when measured, so absence of a result is not "
                "evidence of absence", bold_lead="Index coverage: ")
    bullet(doc, "the local model handles a few hundred characters reliably, not "
                "a full page; longer analysis needs either chunking work or a "
                "larger model", bold_lead="Model capacity: ")
    bullet(doc, "a run is bounded by a delegation budget, so very large cases "
                "need the final reporting step run separately", bold_lead="Delegation budget: ")
    bullet(doc, "the structured analytic techniques are written guidance, not a "
                "gate. A lead under budget pressure can skip them, and the "
                "validator would not notice. Enforcing them would mean requiring "
                "the analysis in the delegation record", bold_lead="Analysis discipline: ")

    callout(doc, "Maturity statement.",
            "This is a working prototype with real, measured output, not a "
            "production system. It has run complete investigations and produced "
            "traceable reports. It has not been through a security review, and "
            "the operator controls above are documented rather than enforced by "
            "the network.")

    # ================================================== 9
    h1(doc, "9. Decision requested")

    body(doc, "Three decisions would let this move from demonstrated capability "
              "to routine use:")

    add_table(
        doc,
        ["#", "Decision", "Why it matters"],
        [
            ["1", "Confirm the cases it may be used for, and the classification "
             "ceiling for output",
             "The system produces INTERNAL material. Scope determines whether it "
             "is a pilot or an operational tool"],
            ["2", "Approve or decline the network and delivery arrangements",
             "Dark-web access currently depends on bridge configuration; report "
             "delivery publishes outside the network. Both are policy choices, "
             "not technical ones"],
            ["3", "Assign an analyst owner for review",
             "Every output requires human review before use. Without a named "
             "reviewer the product accumulates without being actionable"],
        ],
        widths=[1.0, 6.4, 9.0],
    )

    h2(doc, "Recommended immediate next steps")
    bullet(doc, "fix the local-model size limit so full pages are analysed "
                "without manual trimming", bold_lead="Engineering: ")
    bullet(doc, "put the dark-web access configuration under supervision so it "
                "recovers automatically after a restart", bold_lead="Operations: ")
    bullet(doc, "run one live case with a named analyst reviewer and publish the "
                "result to the channel end to end", bold_lead="Validation: ")

    # ================================================== appendix
    h1(doc, "Appendix A: Command reference", page_break=True)

    add_table(
        doc,
        ["Task", "Command"],
        [
            ["Start the display", "tools/start.sh"],
            ["Start with a public link", "tools/start.sh --public"],
            ["Run a full case", "tools/run-case.sh cases/<CASE>/collection/tasking-brief.md"],
            ["Run a case and publish", "... --telegram   (or --no-telegram)"],
            ["Check a finished case", "python3 tools/validate-case.py --newest"],
            ["Diagnose a run", "python3 tools/retrospective.py --newest"],
            ["Propose a lesson", "python3 tools/learn.py propose --case <CASE>"],
            ["Apply a lesson", "python3 tools/learn.py apply <id>"],
            ["Verify Telegram", "python3 tools/telegram-report.py --check"],
            ["Send the newest report", "python3 tools/telegram-report.py"],
            ["Dark-web capability check", "python3 tools/onionclaw/oc.py status"],
            ["Stop everything", "tools/stop.sh"],
        ],
        widths=[6.0, 10.4],
        font=9,
    )

    h1(doc, "Appendix B: Glossary")

    add_table(
        doc,
        ["Term", "Meaning in this document"],
        [
            ["Artefact", "A file a specific role is allowed to write: findings, "
             "grades, edges, or the report"],
            ["Claim ladder", "A four-rung scale from an unsupported claim by an "
             "interested party to independent confirmation"],
            ["Confidence", "The analyst's certainty in a finding, assigned once "
             "by verification and carried forward unchanged"],
            ["Corroboration", "Independent access to the facts. Repetition by "
             "another publisher is not corroboration"],
            ["Graded register", "Findings after verification, each with "
             "reliability, credibility and confidence"],
            ["OSINT", "Open-source intelligence: public sources only, no "
             "purchased data, breach data or credentials"],
            ["Rung", "A position on the claim ladder (A to D)"],
            ["Station", "One desk on the command-room display"],
            ["Tasking brief", "The written instruction that defines a case, its "
             "constraints and its numbered requirements"],
        ],
        widths=[3.6, 12.8],
        font=9,
    )

    doc.save(OUT)
    print(f"written: {OUT}")
    print(f"size: {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    build()

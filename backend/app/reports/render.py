"""Offline dossier presentation. All report content is untrusted text."""
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape as xml_escape

from app.core.errors import AppError
from app.reports.presentation import ReportView, label
from app.reports.schemas import Report

FONT_DIR = Path(__file__).with_name('fonts')
_font_lock = Lock()
_fonts = {}
NAVY = '#203b56'
TEAL = '#087e83'
INK = '#23384a'
MUTED = '#506579'
PALE = '#edf5f5'
LINE = '#cfdae1'


def blocks(view):
    r = view.report
    yield 'Executive summary', ('Item', 'Details'), view.summary(), 'No summary recorded.'
    yield 'Source-linked observations', ('Finding', 'Value', 'Unit', 'Confidence', 'Sources'), view.findings(), 'No canonical findings recorded.'
    yield 'Unresolved findings', ('Finding', 'Status', 'Details'), view.alternatives(False), 'No non-canonical observations recorded.'
    yield 'Historical observations', ('Finding', 'Status', 'Details'), view.alternatives(True), 'No historical observations recorded.'
    issues = [(label(i.field_key), label(i.code),
               ', '.join(view.review_reference(oid) for oid in i.observation_ids) or 'No observations linked')
              for i in r.snapshot.issues]
    yield 'Validation issues', ('Field', 'Issue', 'References'), issues, 'No validation issues recorded.'
    rules = []
    for rule in r.snapshot.rules:
        formula, inputs, result = view.calculation(rule)
        rules.append((f'{label(rule.rule_id)} · v{rule.version}',
                      f'{formula}\nInputs: {inputs}\nResult: {result}\n'
                      f'Outcome: {label(rule.outcome)} · {rule.reason}'))
    yield 'Deterministic calculations and checks', ('Rule', 'Calculation and outcome'), rules, 'No rules recorded.'
    yield 'Expert review', ('Item', 'Details'), view.review_rows(), 'No expert review recorded for this submission.'
    yield 'Authority limitations', ('Scope', 'Details'), [(str(i), s) for i, s in enumerate(r.authority_limitations, 1)], 'No limitations recorded.'


def diagram_rows(view):
    paths, rules = view.dependency_paths()
    return [(f'Evidence: {e}', f'Observation: {o}', f'Finding: {f}') for e, o, f in paths], [
        (f'Inputs: {", ".join(fields) or "No linked fields"}', f'Rule: {rule}',
         f'Result: {", ".join(values) or "No derived value"}') for fields, rule, values in rules]


def render_html(report: Report) -> str:
    view = ReportView(report)
    def table(headers, rows, empty):
        if not rows:
            return f'<p class="empty">{escape(empty)}</p>'
        head = ''.join(f'<th scope="col">{escape(h)}</th>' for h in headers)
        body = ''.join('<tr>' + ''.join(f'<td>{escape(str(v))}</td>' for v in row) + '</tr>' for row in rows)
        return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
    parts = []
    for title, headers, rows, empty in blocks(view):
        parts.append(f'<section><h2>{escape(title)}</h2>{table(headers, rows, empty)}</section>')
    paths, rules = diagram_rows(view)
    diagram = ''.join('<div class="path">' + '<span class="arrow">→</span>'.join(
        f'<span class="node">{escape(str(v))}</span>' for v in row) + '</div>' for row in paths + rules)
    parts.append('<section><h2>Evidence dependency diagram</h2>' +
                 (diagram or '<p class="empty">No linked dependencies recorded.</p>') + '</section>')
    parts.append('<section><h2>Technical appendix</h2><p>Full identifiers and records for this dossier. '
                 'Audit references were captured at submission time.</p>')
    for title, rows in view.technical():
        parts.append(f'<h3>{escape(title)}</h3>' + table(('Reference', 'Record'), rows, 'No records available.'))
    parts.append('</section>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Evidence dossier</title>'
            '<style>body{font:15px system-ui,sans-serif;max-width:1050px;margin:2rem auto;color:#23384a;padding:0 1rem}'
            'h1,h2,h3{color:#203b56}h2{border-bottom:2px solid #087e83;padding-bottom:.35rem;margin-top:2rem}'
            'table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{padding:.55rem;text-align:left;'
            'vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap;border-bottom:1px solid #cfdae1}'
            'th{background:#203b56;color:white}.empty{color:#506579}.path{display:flex;align-items:center;gap:.5rem;'
            'margin:.4rem 0}.node{background:#edf5f5;border:1px solid #cfdae1;padding:.5rem;flex:1}'
            '.arrow{color:#087e83}</style><h1>PRAMAAN AI · Evidence dossier</h1>' + ''.join(parts) + '</html>')


def _register_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    with _font_lock:
        if not _fonts:
            for name in ('NotoSans', 'NotoSansDevanagari', 'NotoSansOriya'):
                font = TTFont(name, str(FONT_DIR / (name + '-Regular.ttf')), shapable=True)
                pdfmetrics.registerFont(font)
                _fonts[name] = font.face.charToGlyph


def _font(char):
    code = ord(char)
    if 0x0900 <= code <= 0x097F:
        return 'NotoSansDevanagari'
    if 0x0B00 <= code <= 0x0B7F:
        return 'NotoSansOriya'
    return 'NotoSans'


def _markup(value):
    parts, current, name = [], '', None
    for char in str(value):
        selected = _font(char)
        if char.isspace() and name:
            selected = name
        if not char.isspace() and ord(char) not in _fonts[selected]:
            raise AppError(422, 'unsupported_pdf_character', 'PDF font coverage is unavailable for this content.')
        if name and selected != name:
            parts.append(f'<font name="{name}">{xml_escape(current)}</font>')
            current = ''
        current += char
        name = selected
    if current:
        parts.append(f'<font name="{name}">{xml_escape(current)}</font>')
    return ''.join(parts).replace('\n', '<br/>')


def render_pdf(report: Report) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, LongTable, TableStyle,
                                        Spacer, CondPageBreak, Flowable, PageBreak)
        _register_fonts()
        view = ReportView(report)
        stream = BytesIO()
        doc = SimpleDocTemplate(stream, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=56, bottomMargin=44,
                                title='PRAMAAN AI evidence dossier', author='PRAMAAN AI')
        color = colors.HexColor
        body = ParagraphStyle('body', fontName='NotoSans', fontSize=9, leading=13, shaping=1,
                              textColor=color(INK), splitLongWords=1)
        small = ParagraphStyle('small', parent=body, fontSize=8, leading=11)
        title = ParagraphStyle('title', parent=body, fontSize=21, leading=27, textColor=color(NAVY), spaceAfter=7)
        heading = ParagraphStyle('heading', parent=body, fontSize=13, leading=18, textColor=color(NAVY),
                                 spaceBefore=10, spaceAfter=6)
        header = ParagraphStyle('header', parent=small, textColor=colors.white)
        muted = ParagraphStyle('muted', parent=small, textColor=color(MUTED), spaceAfter=5)
        class TextParagraph(Paragraph):
            def split(self, availWidth, availHeight):
                parts = super().split(availWidth, availHeight)
                if len(parts) > 1 and hasattr(self, 'logical_text'):
                    # Emit the complete logical text once when a paragraph spans pages.
                    for index, part in enumerate(parts):
                        part.logical_text = self.logical_text if index == 0 else ''
                return parts

            def draw(self):
                # Preserve logical Unicode for extraction of shaped glyphs and ligatures.
                actual = getattr(self, 'logical_text', self.getPlainText()).encode('utf-16-be').hex().upper()
                self.canv.addLiteral('/Span << /ActualText <FEFF' + actual + '> >> BDC')
                try:
                    super().draw()
                finally:
                    self.canv.addLiteral('EMC')
        def para(value, style=body):
            p = TextParagraph(_markup(value) or ' ', style)
            p.logical_text = str(value)
            return p
        def table(headers, rows, widths):
            cells = [[para(h, header) for h in headers]] + [[para(v, small) for v in row] for row in rows]
            oversized = any(max(p.wrap(w - 12, doc.height)[1] for p, w in zip(row, widths)) + 12 > doc.height - 40
                            for row in cells[1:])
            t = LongTable(cells, colWidths=widths, repeatRows=1, splitInRow=int(oversized), hAlign='LEFT')
            t.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('BACKGROUND', (0, 0), (-1, 0), color(NAVY)),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, color('#f3f7f8')]),
                ('LINEBELOW', (0, 0), (-1, 0), 1.4, color(TEAL)),
                ('LINEBELOW', (0, 1), (-1, -1), .35, color(LINE)),
                ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
            return t
        def widths_for(headers):
            fractions = (.24, .15, .10, .15, .36) if len(headers) == 5 else (
                (.24, .22, .54) if len(headers) == 3 else (.28, .72))
            return [doc.width * f for f in fractions]
        def section_space(headers, rows):
            if not rows:
                return 65
            widths = widths_for(headers)
            first = max(para(v, small).wrap(w - 12, doc.height)[1] for v, w in zip(rows[0], widths))
            return min(doc.height - 15, max(65, first + 58))
        class PathDiagram(Flowable):
            def __init__(self, row):
                super().__init__()
                self.nodes = [para(v, small) for v in row]
            def wrap(self, availWidth, availHeight):
                self.width = availWidth
                self.box = (availWidth - 36) / 3
                self.heights = [p.wrap(self.box - 12, 500)[1] for p in self.nodes]
                self.height = max(self.heights) + 14
                return self.width, self.height + 6
            def draw(self):
                c = self.canv
                for i, p in enumerate(self.nodes):
                    x = i * (self.box + 18)
                    c.setFillColor(color(PALE))
                    c.setStrokeColor(color(LINE))
                    c.roundRect(x, 0, self.box, self.height, 3, fill=1, stroke=1)
                    p.drawOn(c, x + 6, self.height - self.heights[i] - 7)
                    if i < 2:
                        start, y = x + self.box, self.height / 2
                        c.setStrokeColor(color(TEAL))
                        c.line(start + 2, y, start + 15, y)
                        c.line(start + 15, y, start + 11, y + 3)
                        c.line(start + 15, y, start + 11, y - 3)
        story = [para('Evidence dossier', title),
                 para('PRAMAAN AI · Human review record', muted), Spacer(1, 5)]
        for heading_text, headers, rows, empty in blocks(view):
            story.append(CondPageBreak(section_space(headers, rows)))
            story.append(para(heading_text, heading))
            story.append(table(headers, rows, widths_for(headers)) if rows else para(empty, muted))
            story.append(Spacer(1, 4))
        story += [CondPageBreak(85), para('Evidence dependency diagram', heading),
                  para('Recorded dependencies flow from left to right. Conflicts and revision links appear in the appendix.', muted)]
        paths, rules = diagram_rows(view)
        if not paths and not rules:
            story.append(para('No linked dependencies recorded.', muted))
        for row in paths + rules:
            story.append(PathDiagram(row))
            story.append(Spacer(1, 6))
        story += [PageBreak(), para('Technical appendix', title),
                  para('Identifiers and full records for this dossier. Audit references were captured at submission time.', muted)]
        for name, rows in view.technical():
            story += [CondPageBreak(section_space(('Reference', 'Record'), rows)), para(name, heading)]
            story.append(table(('Reference', 'Record'), rows, widths_for(('Reference', 'Record')))
                         if rows else para('No records available.', muted))
            story.append(Spacer(1, 5))
        def footer(canvas, document):
            canvas.setStrokeColor(color(LINE))
            canvas.line(42, 38, A4[0] - 42, 38)
            canvas.setFont('NotoSans', 8)
            canvas.setFillColor(color(MUTED))
            canvas.drawString(42, 24, f'PRAMAAN AI · Dossier revision {report.version}')
            canvas.drawRightString(A4[0] - 42, 24, f'Page {document.page}')
            canvas.setFillColor(color(TEAL))
            canvas.rect(42, A4[1] - 36, 3, 12, fill=1, stroke=0)
            canvas.setFillColor(color(NAVY))
            canvas.setFont('NotoSans', 9)
            canvas.drawString(51, A4[1] - 33, 'PRAMAAN AI')
            canvas.setFont('NotoSans', 8)
            canvas.drawRightString(A4[0] - 42, A4[1] - 33, 'EVIDENCE REPORT')
        doc.build(story, onFirstPage=footer, onLaterPages=footer)
        return stream.getvalue()
    except AppError:
        raise
    except Exception:
        raise AppError(503, 'pdf_render_failed', 'PDF rendering failed. Retry the export.') from None

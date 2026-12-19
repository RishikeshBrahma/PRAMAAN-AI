"""Offline renderers. Only trusted templates produce markup."""
from html import escape
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape as xml_escape

from app.core.errors import AppError
from app.reports.schemas import Report

FONT_DIR = Path(__file__).with_name('fonts')
_font_lock = Lock()
_fonts = {}


def sections(report: Report) -> list[tuple[str, list[tuple[str, str]]]]:
    """A shared, lossless view for HTML and PDF. Values are always treated as data."""
    data = report.model_dump(mode='json')
    def display(value):
        if value is None:
            return 'None'
        if isinstance(value, dict):
            return '\n'.join(f"{key.replace('_', ' ').title()}: {display(item)}" for key, item in value.items())
        if isinstance(value, list):
            return '\n'.join(display(item) for item in value) if value else 'None'
        return str(value)
    result = [('Dossier', [(k.replace('_', ' ').title(), display(data[k])) for k in
        ('id', 'version', 'schema_version', 'status', 'created_at', 'complete', 'session_id',
         'order_id', 'worker_id', 'reviewer_id', 'template', 'session')])]
    result.append(('Evidence summary', [(str(e['id']), display(e)) for e in data['evidence']]))
    result.append(('Source-linked observations', [
        (f"{o['field_key']} · revision {o['revision']} · {o['status']}", display(o)) for o in data['observations']]))
    result.append(('Missing and contradictory evidence',
        [(str(i + 1), s) for i, s in enumerate(data['unresolved'])] +
        [('Issue details', display(i)) for i in data['snapshot']['issues']]))
    result.append(('Deterministic validation and calculations',
                   [(r['rule_id'], display(r)) for r in data['snapshot']['rules']]))
    result.append(('Confidence and quality', [(k, display(v)) for k, v in data['snapshot']['confidence'].items()]))
    graph = data['snapshot']['graph']
    result.append(('Evidence graph and planning',
        [('Node', display(n)) for n in graph['nodes']] + [('Edge', display(e)) for e in graph['edges']] +
        [(k.title(), display(data['snapshot'][k])) for k in ('canonical', 'planning')]))
    result.append(('Review', [('Review record', display(data['review']))]))
    result.append(('Authority limitations', [(str(i + 1), s) for i, s in enumerate(data['authority_limitations'])]))
    result.append(('Audit references', [(a['action'], display(a)) for a in data['audit']]))
    return result


def render_html(report: Report) -> str:
    blocks = []
    for title, rows in sections(report):
        body = ''.join(f'<tr><th scope="row">{escape(k)}</th><td>{escape(v)}</td></tr>' for k, v in rows)
        blocks.append(f'<section><h2>{escape(title)}</h2><table>{body}</table></section>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Evidence dossier</title>'
            '<style>body{font:15px system-ui;max-width:1050px;margin:2rem auto;color:#20354a}'
            'table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{border:1px solid #ccd5df;'
            'padding:.55rem;text-align:left;vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap}'
            'th{width:23%;background:#eef3f8}h2{border-bottom:2px solid #3b6588}</style>'
            '<h1>PRAMAAN AI | Evidence dossier</h1>' + ''.join(blocks) + '</html>')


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
    for char in value:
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
        from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle, Spacer, CondPageBreak
        _register_fonts()
        stream = BytesIO()
        doc = SimpleDocTemplate(stream, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=48, bottomMargin=45,
                                title='PRAMAAN AI evidence dossier', author='PRAMAAN AI')
        normal = ParagraphStyle('body', fontName='NotoSans', fontSize=9, leading=13, shaping=1, splitLongWords=1)
        heading = ParagraphStyle('heading', parent=normal, fontSize=13, leading=18, textColor=colors.HexColor('#203b56'),
                                 spaceBefore=12, spaceAfter=6, keepWithNext=False)
        header = ParagraphStyle('table_header', parent=normal, textColor=colors.white)
        para = lambda value, style=normal: Paragraph(_markup(value) or ' ', style)
        story = [para('PRAMAAN AI | Evidence dossier', heading)]
        for title, rows in sections(report):
            first_height = para(rows[0][1]).wrap(doc.width - 137, doc.height)[1] if rows else 12
            story.append(CondPageBreak(min(doc.height - 10, first_height + 75)))
            story.append(para(title, heading))
            if not rows:
                story.append(para('None recorded.'))
                continue
            table = LongTable([[para('Reference', header), para('Details', header)]] +
                              [[para(k), para(v)] for k, v in rows], colWidths=[125, doc.width - 125],
                              repeatRows=1, splitInRow=int(any(len(v) > 1200 for _, v in rows)), hAlign='LEFT')
            table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#edf3f8')),
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#203b56')),
                ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#c9d4df')),
                ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6)]))
            story.extend([table, Spacer(1, 5)])
        def footer(canvas, document):
            canvas.setFont('NotoSans', 8)
            canvas.setFillColor(colors.HexColor('#40566e'))
            canvas.drawString(40, 25, f'PRAMAAN AI | Dossier revision {report.version}')
            canvas.drawRightString(A4[0] - 40, 25, f'Page {document.page}')
        doc.build(story, onFirstPage=footer, onLaterPages=footer)
        return stream.getvalue()
    except AppError:
        raise
    except Exception:
        raise AppError(503, 'pdf_render_failed', 'PDF rendering failed. Retry the export.') from None

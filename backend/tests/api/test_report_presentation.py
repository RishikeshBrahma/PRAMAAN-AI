import json

import pymupdf
from fastapi.testclient import TestClient

from app.reports.presentation import ReportView
from app.reports.render import render_html, render_pdf
from app.reports.schemas import Report
from evaluation.dossier_scenario import begin, finish
from evaluation.multimodal_readiness import fixture_app, fixture_settings
from evaluation.multimodal_scenario import Scenario


def pdf_text(report):
    with pymupdf.open(stream=render_pdf(report), filetype='pdf') as document:
        return '\n'.join(page.get_text() for page in document)


def test_successful_dossier_presentation_and_historical_review():
    with TestClient(fixture_app()) as client:
        s = Scenario(client, fixture_settings())
        saved = begin(client, fixture_settings())
        finish(client, fixture_settings(), saved)
        report = Report.model_validate(s.call('GET', '/sessions/' + saved['session'] + '/reports')[-1])
    original = report.model_dump_json()
    view = ReportView(report)
    assert len(view.findings()) == 2
    assert view.alternatives(True)
    assert any('(historical)' in details for _, details in view.review_rows())
    paths, rules = view.dependency_paths()
    assert paths and rules
    text = pdf_text(report)
    assert 'Immutable snapshot' in text and 'Submission-time audit references' in text
    assert '60 m²' in text and 'Technical appendix' in text
    assert 'समीक्षा' in text and 'ସମୀକ୍ଷା' in text
    assert '<script>alert(1)</script>' not in render_html(report)
    assert report.model_dump_json() == original


def test_unresolved_multimodal_dossier_presentation():
    with TestClient(fixture_app()) as client:
        s = Scenario(client, fixture_settings())
        saved = s.begin()
        base = '/sessions/' + saved['session']
        session = s.call('GET', base)
        escalated = s.call('POST', base + '/workflow', key='presentation-escalate', json={
            'kind': 'escalate', 'expected_revision': session['revision'], 'reason': 'unresolved_evidence'})
        payload = s.call('POST', base + '/submit', key='presentation-submit', expected=201, json={
            'expected_revision': escalated['session']['revision'], 'allow_unresolved': True})
        report = Report.model_validate(payload)
    view = ReportView(report)
    assert not report.complete and report.snapshot.issues
    assert view.alternatives(False)
    assert any(o.provenance and o.provenance.page_number for o in report.observations)
    text = pdf_text(report)
    assert 'Unresolved' in text and 'Contradiction' in text
    assert 'No expert review recorded' in text
    assert 'Complete graph records' in text
    compact = ''.join(text.split())
    assert all(str(e.id) in compact for e in report.evidence)
    assert json.loads(report.model_dump_json()) == payload

import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, AudioLines, Camera, Check, ChevronRight, ClipboardCheck, FileCheck2,
  GitBranch, Layers, ListChecks, Menu, Network, Route, ShieldCheck, SlidersHorizontal,
  UserRoundCheck, X, type LucideIcon,
} from 'lucide-react'
import { Wordmark } from '../../components/Wordmark'
import { demoTasks } from '../tasks/fixtures'
import './landing.css'

const sections = [
  { id: 'features', label: 'Features' },
  { id: 'how-it-works', label: 'How it works' },
  { id: 'technology', label: 'Technology' },
]
const features: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: AudioLines, title: 'Multilingual voice assistance', text: 'Capture spoken observations and review transcripts with language support where available.' },
  { icon: Camera, title: 'Multimodal evidence collection', text: 'Bring typed notes, photographs, audio and documents into one task record.' },
  { icon: Network, title: 'Dynamic Evidence Graph', text: 'Follow the relationships between sources, observations and conflicting findings.' },
  { icon: Route, title: 'Next Best Evidence Engine', text: 'See what information is missing and which evidence to collect next.' },
  { icon: ListChecks, title: 'Deterministic validation', text: 'Apply defined task rules consistently and surface incomplete or conflicting observations.' },
  { icon: UserRoundCheck, title: 'Human-assisted expert review', text: 'Submit a traceable dossier for an authorized expert to review or return for rework.' },
]
const steps = ['Assigned task', 'Capture evidence', 'Validate observations', 'Resolve issues', 'Submit dossier', 'Expert review']
const technology = [
  ['Evidence-linked observations', 'Source references make it possible to trace a finding back to its supporting material.'],
  ['Next-action recommendations', 'Task state and missing evidence guide the worker toward the next useful step.'],
  ['Quota-aware provider fallback', 'A deterministic router respects provider health, capability and billing policies.'],
  ['LangGraph orchestration', 'A bounded workflow coordinates existing evidence and validation services.'],
  ['Future AGI observability', 'Optional sanitized metadata tracing supports workflow diagnostics when enabled.'],
  ['Deterministic safety rules', 'Defined validation rules and human authority boundaries govern workflow outcomes.'],
]

function ProductPreview() {
  return <div className="product-preview" aria-label="Synthetic worker workspace preview">
    <div className="preview-top"><span className="preview-mark"><ClipboardCheck size={19} aria-hidden="true" /></span>
      <strong>Worker workspace</strong><span className="preview-tag">Synthetic preview</span></div>
    <div className="preview-body">
      <p className="landing-kicker">WO-1042 · Site A</p>
      <h2>Guided task</h2>
      <p className="preview-muted">Rooftop survey</p>
      <div className="preview-progress"><span>Checklist progress</span><strong>3 of 5 confirmed</strong></div>
      <div className="preview-track"><span /></div>
      <div className="preview-next">
        <span className="landing-kicker">Next best evidence</span>
        <strong>Resolve the conflicting width measurements.</strong>
        <Link className="preview-action" to={'/demo/tasks/' + demoTasks[0]!.order.id + '/conflict?field=width'}>Review conflict <ArrowRight size={16} aria-hidden="true" /></Link>
      </div>
      <div className="preview-source"><FileCheck2 size={20} aria-hidden="true" /><div>
        <strong>Evidence linked to source</strong><p className="preview-muted">Audio · Synthetic transcript</p></div>
        <Check size={18} aria-hidden="true" /></div>
    </div>
  </div>
}

export function LandingPage() {
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => {
    function onKey(event: KeyboardEvent) { if (event.key === 'Escape') setMenuOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return <div className="landing">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="landing-header">
      <div className="landing-container landing-nav">
        <Link to="/" className="brand-link" aria-label="PRAMAAN AI home"><Wordmark /></Link>
        <button className="mobile-nav-toggle" type="button" aria-expanded={menuOpen} aria-controls="landing-navigation"
          onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X size={22} /> : <Menu size={22} />}
          <span>{menuOpen ? 'Close menu' : 'Menu'}</span></button>
        <nav id="landing-navigation" aria-label="Main navigation" className={menuOpen ? 'open' : ''}>
          {sections.map((s) => <a key={s.id} href={'#' + s.id} onClick={() => setMenuOpen(false)}>{s.label}</a>)}
          <Link to="/login" onClick={() => setMenuOpen(false)}>Sign in</Link>
          <Link className="button primary" to="/demo" onClick={() => setMenuOpen(false)}>Explore demo</Link>
        </nav>
      </div>
    </header>
    <main id="main-content">
      <section className="landing-hero">
        <div className="landing-container hero-grid">
          <div className="hero-copy">
            <p className="landing-kicker"><span className="kicker-line" /> Field evidence workspace</p>
            <h1>Every task guided.<br /><span>Every evidence verified.</span></h1>
            <p className="hero-description">An intelligent voice-and-vision copilot that helps frontline workers capture reliable evidence, resolve inconsistencies and complete field tasks with confidence.</p>
            <div className="landing-actions">
              <Link className="button primary" to="/demo">Explore interactive demo <ArrowRight size={18} aria-hidden="true" /></Link>
              <a className="button secondary" href="#how-it-works">How it works</a>
            </div>
            <p className="hero-note">Explore with synthetic data · No registration required</p>
          </div>
          <ProductPreview />
        </div>
      </section>
      <section className="landing-section problem-section">
        <div className="landing-container problem-grid">
          <div><p className="landing-kicker">The field challenge</p><h2>Evidence can get fragmented in the field.</h2></div>
          <div><p>Notes, photos and documents can end up in different places. Incomplete checklists, language barriers and contradictory observations make it harder to establish what was recorded.</p>
            <p>Missing context can lead to repeated field visits. PRAMAAN brings the evidence and its review steps together in one guided workspace.</p></div>
        </div>
      </section>
      <section className="landing-section" id="features">
        <div className="landing-container">
          <p className="landing-kicker">Core capabilities</p><h2>From field capture to review</h2>
          <p className="section-intro">A connected workflow for collecting, checking and reviewing task evidence.</p>
          <div className="feature-grid">{features.map(({ icon: Icon, title, text }) =>
            <article className="feature-item" key={title}><span className="feature-icon"><Icon size={23} aria-hidden="true" /></span>
              <h3>{title}</h3><p>{text}</p></article>)}</div>
        </div>
      </section>
      <section className="landing-section workflow-section" id="how-it-works">
        <div className="landing-container"><p className="landing-kicker">How it works</p><h2>One guided task workflow</h2>
          <ol className="workflow-steps">{steps.map((step, i) => <li key={step}>
            <span className="step-number">{String(i + 1).padStart(2, '0')}</span><strong>{step}</strong>
            {i < steps.length - 1 && <ChevronRight size={17} aria-hidden="true" className="step-arrow" />}
          </li>)}</ol>
        </div>
      </section>
      <section className="landing-section" id="technology">
        <div className="landing-container">
          <p className="landing-kicker">Technology</p><h2>Designed for traceable decisions</h2>
          <p className="section-intro">The backend coordinates evidence processing and deterministic checks. Availability depends on configuration.</p>
          <div className="technology-grid">{technology.map(([title, text], i) =>
            <article key={title}><span className="tech-icon" aria-hidden="true">{i === 2 ? <GitBranch size={20} /> : i === 3 ? <Layers size={20} /> : i === 5 ? <SlidersHorizontal size={20} /> : <ShieldCheck size={20} />}</span>
              <div><h3>{title}</h3><p>{text}</p></div></article>)}</div>
        </div>
      </section>
      <section className="responsible-section">
        <div className="landing-container responsible-grid">
          <ShieldCheck size={36} aria-hidden="true" />
          <div><p className="landing-kicker">Responsible AI</p><h2>People remain in control.</h2>
            <p>AI can assist with evidence capture and highlight uncertainty. Workers confirm observations, and authorized experts make professional decisions. Source links support traceability. Private evidence and access controls help protect task data.</p></div>
        </div>
      </section>
      <section className="landing-section final-cta">
        <div className="landing-container"><h2>Explore the worker experience</h2>
          <p>Walk through a synthetic task, resolve a conflict and submit a sample dossier.</p>
          <div className="landing-actions"><Link className="button primary" to="/demo">Explore demo <ArrowRight size={18} aria-hidden="true" /></Link>
            <Link className="button secondary" to="/login">Sign in</Link></div>
        </div>
      </section>
    </main>
    <footer className="landing-footer"><div className="landing-container footer-grid">
      <div><Wordmark /><p>EY Techathon 7.0 · Problem Statement 2 project</p></div>
      <nav aria-label="Footer navigation">{sections.map((s) => <a href={'#' + s.id} key={s.id}>{s.label}</a>)}
        <a href="https://github.com/RishikeshBrahma/PRAMAAN-AI">Project repository</a></nav>
      <p>Independent hackathon project. No EY endorsement or partnership is implied.</p>
    </div></footer>
  </div>
}

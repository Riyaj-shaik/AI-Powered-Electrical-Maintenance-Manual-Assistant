import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { fetchManuals, fetchPageUrl, searchManuals } from './services/api.js';
import './styles/app.css';

function App() {
  const [manuals, setManuals] = useState([]);
  const [model, setModel] = useState('');
  const [question, setQuestion] = useState('');
  const [generateAnswer, setGenerateAnswer] = useState(false);
  const [result, setResult] = useState(null);
  const [viewerUrl, setViewerUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchManuals().then((data) => setManuals(data.manuals || [])).catch((err) => setError(err.message));
  }, []);

  async function openSource(source) {
    if (!source?.manual_id || !source?.page_number) return;
    try {
      const page = await fetchPageUrl(source.manual_id, source.page_number);
      const url = new URL(page.url, window.location.origin);
      setViewerUrl(`${url.pathname}${url.hash}`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError('');
    setResult(null);
    setViewerUrl('');
    try {
      const data = await searchManuals({
        question: question.trim(),
        equipment_model: model || undefined,
        top_k: 5,
        generate_answer: generateAnswer,
      });
      setResult(data);
      const sources = data.answer?.sources || data.retrieval?.results?.map((item) => item.source) || [];
      if (sources[0]) await openSource(sources[0]);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const retrievalItems = result?.retrieval?.results || [];
  const sources = result?.answer?.sources || retrievalItems.map((item) => item.source);

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Gridline home">
          <span className="brand-mark">G</span>
          <span><strong>GRIDLINE</strong><small>FIELD SERVICE KNOWLEDGE</small></span>
        </a>
        <div className="topbar-status"><span className="status-dot" /> Manual assistant</div>
      </header>

      <main className="workspace">
        <section className="intro">
          <p className="eyebrow">MAINTENANCE SUPPORT</p>
          <h1>Find the right step.<br /><em>Restore power sooner.</em></h1>
          <p className="intro-copy">Search equipment manuals by question. Every result stays linked to its original page.</p>
        </section>

        <form className="search-card" onSubmit={submit}>
          <label className="field-label" htmlFor="equipment">Equipment model</label>
          <select id="equipment" value={model} onChange={(event) => setModel(event.target.value)}>
            <option value="">Choose a model or include it in your question</option>
            {manuals.filter((manual) => manual.equipment_model).map((manual) => (
              <option key={`${manual.id}-${manual.equipment_model}`} value={manual.equipment_model}>{manual.equipment_model}</option>
            ))}
          </select>
          <label className="field-label question-label" htmlFor="question">What do you need to check?</label>
          <textarea
            id="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Example: What should I inspect if TX-450 overheats?"
            rows="3"
            maxLength="2000"
          />
          <div className="form-footer">
            <label className="generation-toggle">
              <input type="checkbox" checked={generateAnswer} onChange={(event) => setGenerateAnswer(event.target.checked)} />
              <span>Generate an AI summary using Groq</span>
            </label>
            <button type="submit" disabled={busy || !question.trim()}>{busy ? 'Searching…' : 'Search manuals'} <span aria-hidden="true">→</span></button>
          </div>
          {generateAnswer && <p className="hosted-note">Hosted generation may incur API charges. Retrieved source pages remain visible for verification.</p>}
        </form>

        {error && <div className="alert" role="alert">{error}</div>}
        {busy && <div className="loading" role="status"><span className="spinner" /> Searching page-level manual content…</div>}

        {result && (
          <section className="results-layout" aria-live="polite">
            <div className="answer-panel panel">
              <div className="panel-heading"><div><p className="eyebrow">SEARCH RESULT</p><h2>{result.status === 'needs_clarification' ? 'One detail needed' : result.status === 'no_evidence' ? 'No matching evidence' : 'Relevant instructions'}</h2></div><span className="latency">{result.latency_ms} ms</span></div>
              {result.message && <p className="result-message">{result.message}</p>}
              {result.answer?.answer && <div className="generated-answer"><p>{result.answer.answer}</p><span>AI summary · verify against the original page</span></div>}
              {!result.answer?.answer && retrievalItems.length > 0 && <p className="local-note">Showing retrieved manual excerpts. Enable the Groq summary option to request generated wording.</p>}
              <div className="source-list">
                {retrievalItems.map((item, index) => {
                  const source = item.source;
                  return (
                    <article className="source-card" key={item.chunk_id || `${source?.manual_name}-${source?.page_number}-${index}`}>
                      <div className="source-meta"><span>{source?.manual_name || 'Manual'}</span><span>Page {source?.page_number ?? '—'}</span></div>
                      {source?.equipment_model && <p className="model-tag">{source.equipment_model}</p>}
                      {source?.section_heading && <h3>{source.section_heading}</h3>}
                      <p className="source-text">{item.text}</p>
                      {source?.source_type === 'ocr' && <small className="ocr-label">OCR text · confirm exact wording on page</small>}
                      <button className="text-button" type="button" onClick={() => openSource(source)}>Open original page ↗</button>
                    </article>
                  );
                })}
              </div>
              {result.answer?.sources?.length > 0 && !retrievalItems.length && (
                <div className="source-list">{result.answer.sources.map((source, index) => <button className="source-link" key={index} onClick={() => openSource(source)}>{source.manual_name} · page {source.page_number}</button>)}</div>
              )}
            </div>

            <aside className="viewer-panel panel">
              <div className="panel-heading"><div><p className="eyebrow">SOURCE DOCUMENT</p><h2>Original manual</h2></div></div>
              {viewerUrl ? <iframe title="Original manual page" src={viewerUrl} /> : <div className="viewer-empty"><span className="page-icon">▤</span><p>Select a cited page to view the original manual here.</p></div>}
              <p className="viewer-caption">Always verify safety instructions against the original wording.</p>
            </aside>
          </section>
        )}

        <footer className="safety-footnote"><span>i</span> This assistant supports manual lookup. Engineers must verify safety steps in the source document.</footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);

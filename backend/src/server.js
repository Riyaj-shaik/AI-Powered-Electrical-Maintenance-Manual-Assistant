import cors from 'cors';
import express from 'express';
import { rateLimit } from 'express-rate-limit';
import helmet from 'helmet';
import { findManual, listManuals } from './services/manualService.js';

const app = express();
const port = Number(process.env.PORT || 3001);
const ragUrl = process.env.RAG_SERVICE_URL || 'http://127.0.0.1:8001';
const publicBackendUrl = process.env.PUBLIC_BACKEND_URL || 'http://127.0.0.1:3001';

app.disable('x-powered-by');
app.use(helmet());
app.use(cors({ origin: process.env.FRONTEND_ORIGIN || 'http://localhost:5173' }));
app.use(express.json({ limit: '16kb' }));
app.use(rateLimit({ windowMs: 60_000, limit: 60, standardHeaders: 'draft-8', legacyHeaders: false }));
app.use((request, response, next) => {
  const started = performance.now();
  response.on('finish', () => {
    console.info(`request method=${request.method} path=${request.path} status=${response.statusCode} ms=${Math.round(performance.now() - started)}`);
  });
  next();
});

app.get('/api/health', async (_request, response) => {
  try {
    const ragResponse = await fetch(`${ragUrl}/health`, { signal: AbortSignal.timeout(1500) });
    response.status(ragResponse.ok ? 200 : 503).json({ backend: 'ok', rag: ragResponse.ok ? await ragResponse.json() : 'unavailable' });
  } catch {
    response.status(503).json({ backend: 'ok', rag: 'unavailable' });
  }
});

app.get('/api/manuals', async (_request, response, next) => {
  try {
    response.json({ manuals: await listManuals() });
  } catch (error) {
    next(error);
  }
});

app.get('/api/manuals/:manualId/pages/:pageNumber', async (request, response) => {
  const pageNumber = Number(request.params.pageNumber);
  const manual = await findManual(request.params.manualId);
  if (!manual || !Number.isInteger(pageNumber) || pageNumber < 1) {
    return response.status(404).json({ error: 'Manual or page not found.' });
  }
  response.json({
    manual_name: manual.name,
    page_number: pageNumber,
    url: `${publicBackendUrl}/api/manuals/${encodeURIComponent(manual.id)}/file#page=${pageNumber}`,
  });
});

app.get('/api/manuals/:manualId/file', async (request, response) => {
  const manual = await findManual(request.params.manualId);
  if (!manual) return response.status(404).json({ error: 'Manual PDF not found.' });
  response.set('X-Frame-Options', 'SAMEORIGIN');
  response.type('application/pdf').sendFile(manual.filePath);
});

app.post('/api/chat', async (request, response) => {
  const { question, equipment_model: equipmentModel, top_k: topK = 5, generate_answer: generateAnswer = false } = request.body || {};
  if (typeof question !== 'string' || !question.trim() || question.length > 2000) {
    return response.status(400).json({ error: 'question must contain 1 to 2000 characters.' });
  }
  if (equipmentModel !== undefined && (typeof equipmentModel !== 'string' || equipmentModel.length > 80)) {
    return response.status(400).json({ error: 'equipment_model must be a string of at most 80 characters.' });
  }
  if (!Number.isInteger(topK) || topK < 1 || topK > 10 || typeof generateAnswer !== 'boolean') {
    return response.status(400).json({ error: 'top_k must be 1 to 10 and generate_answer must be boolean.' });
  }
  try {
    const ragResponse = await fetch(`${ragUrl}/query`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ question, equipment_model: equipmentModel, top_k: topK, generate_answer: generateAnswer }),
      signal: AbortSignal.timeout(9000),
    });
    const data = await ragResponse.json().catch(() => ({}));
    response.status(ragResponse.status).json(data);
  } catch {
    response.status(503).json({ error: 'Manual search service is unavailable or timed out.' });
  }
});

app.use((error, _request, response, _next) => {
  console.error(`request failed type=${error.name || 'Error'}`);
  response.status(500).json({ error: 'The request could not be completed.' });
});

app.listen(port, '127.0.0.1', () => console.info(`Backend listening on http://127.0.0.1:${port}`));

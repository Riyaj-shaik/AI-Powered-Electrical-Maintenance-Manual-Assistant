import assert from 'node:assert/strict';
import test from 'node:test';
import { getManualPage, searchManual } from './index.js';

test('search_manual calls backend with model-filtered retrieval', async () => {
  const originalFetch = globalThis.fetch;
  let sent;
  globalThis.fetch = async (url, options) => {
    sent = { url, body: JSON.parse(options.body) };
    return new Response(JSON.stringify({ status: 'found', retrieval: { results: [] } }), { status: 200 });
  };
  try {
    const result = await searchManual({ query: 'fan check', equipment_model: 'TX-450', top_k: 3 });
    assert.equal(sent.url, 'http://127.0.0.1:3001/api/chat');
    assert.equal(sent.body.equipment_model, 'TX-450');
    assert.equal(sent.body.generate_answer, false);
    assert.equal(result.status, 'found');
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('get_manual_page returns the backend page URL', async () => {
  const originalFetch = globalThis.fetch;
  let requestedUrl;
  globalThis.fetch = async (url) => {
    requestedUrl = url;
    return new Response(JSON.stringify({ page_number: 42, url: '/manual#page=42' }), { status: 200 });
  };
  try {
    const result = await getManualPage({ manual_id: 'TX450', page_number: 42 });
    assert.equal(requestedUrl, 'http://127.0.0.1:3001/api/manuals/TX450/pages/42');
    assert.equal(result.page_number, 42);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

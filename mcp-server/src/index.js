import { McpServer } from '@modelcontextprotocol/server';
import { serveStdio } from '@modelcontextprotocol/server/stdio';
import { pathToFileURL } from 'node:url';
import { z } from 'zod';

const backendUrl = process.env.BACKEND_URL || 'http://127.0.0.1:3001';

async function backendRequest(url, options) {
  const response = await fetch(url, { ...options, signal: AbortSignal.timeout(9000) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || data.detail || `Backend request failed (${response.status})`);
  return data;
}

export async function searchManual({ query, equipment_model: equipmentModel, top_k: topK = 5 }) {
  return backendRequest(`${backendUrl}/api/chat`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ question: query, equipment_model: equipmentModel, top_k: topK, generate_answer: false }),
  });
}

export async function getManualPage({ manual_id: manualId, page_number: pageNumber }) {
  return backendRequest(
    `${backendUrl}/api/manuals/${encodeURIComponent(manualId)}/pages/${pageNumber}`,
  );
}

export function createMcpServer() {
  const server = new McpServer({ name: 'powergrid-manual-assistant', version: '1.0.0' });

  server.registerTool(
    'search_manual',
    {
      description: 'Find model-specific manual excerpts with original page citations. Always provide equipment_model.',
      inputSchema: z.object({
        query: z.string().min(1).max(2000),
        equipment_model: z.string().min(1).max(80),
        top_k: z.number().int().min(1).max(10).optional(),
      }),
    },
    async (args) => ({ content: [{ type: 'text', text: JSON.stringify(await searchManual(args)) }] }),
  );

  server.registerTool(
    'get_manual_page',
    {
      description: 'Get a URL to the original manual PDF at an exact one-based page number.',
      inputSchema: z.object({
        manual_id: z.string().min(1),
        page_number: z.number().int().min(1),
      }),
    },
    async (args) => ({ content: [{ type: 'text', text: JSON.stringify(await getManualPage(args)) }] }),
  );
  return server;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await serveStdio(createMcpServer);
}

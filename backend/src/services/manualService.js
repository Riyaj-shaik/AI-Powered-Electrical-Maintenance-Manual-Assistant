import fs from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import readline from 'node:readline';

const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const processedDir = path.join(projectRoot, 'data', 'processed');
const manualsDir = path.join(projectRoot, 'data', 'raw', 'manuals');
let cachedCatalog;
let cachedAt = 0;

async function readFirstLine(filePath) {
  const lines = readline.createInterface({ input: createReadStream(filePath), crlfDelay: Infinity });
  for await (const line of lines) {
    lines.close();
    return line;
  }
  return '';
}

export async function listManuals() {
  if (cachedCatalog && Date.now() - cachedAt < 5000) return cachedCatalog;
  let names;
  try {
    names = (await fs.readdir(processedDir)).filter((name) => name.endsWith('.pages.jsonl'));
  } catch (error) {
    if (error.code === 'ENOENT') return [];
    throw error;
  }

  const manuals = new Map();
  for (const name of names) {
    const firstPage = await readFirstLine(path.join(processedDir, name));
    if (!firstPage) continue;
    const page = JSON.parse(firstPage);
    const originalFilename = path.basename(page.original_filename || page.manual_name || name.replace('.pages.jsonl', '.pdf'));
    const id = page.manual_id || page.document_sha256?.slice(0, 12) || path.parse(originalFilename).name;
    manuals.set(id, {
      id,
      name: page.manual_name || originalFilename,
      equipment_model: page.equipment_model || null,
      fileName: originalFilename,
      pages: Number(page.page_count) || null,
    });
  }
  cachedCatalog = [...manuals.values()].sort((a, b) => a.name.localeCompare(b.name));
  cachedAt = Date.now();
  return cachedCatalog;
}

export async function findManual(manualId) {
  const manual = (await listManuals()).find((item) => item.id === manualId);
  if (!manual) return null;
  const filePath = path.resolve(manualsDir, manual.fileName);
  if (!filePath.startsWith(`${path.resolve(manualsDir)}${path.sep}`)) return null;
  try {
    await fs.access(filePath);
  } catch {
    return null;
  }
  return { ...manual, filePath };
}

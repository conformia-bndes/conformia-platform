import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { APIRequestContext } from '@playwright/test';

export const API_BASE = process.env.E2E_API_URL || 'http://localhost:8000/api/v1';

const HERE = fileURLToPath(new URL('.', import.meta.url));
export const SAMPLES_DIR = path.resolve(HERE, '..', '..', '..', 'docs', 'samples');

export const TERMINAL_DOCUMENT_STATUSES = ['COMPLETED', 'FAILED', 'EXTRACTION_FAILED'] as const;

export interface UploadedDocument {
  id: string;
  original_filename: string;
  status: string;
}

export function sampleBytes(fileName: string): Buffer {
  return readFileSync(path.join(SAMPLES_DIR, fileName));
}

export async function uploadPdfByApi(
  request: APIRequestContext,
  apiKey: string,
  fileName: string,
  buffer: Buffer,
): Promise<UploadedDocument> {
  const response = await request.post(`${API_BASE}/documents/upload`, {
    headers: { 'X-API-Key': apiKey },
    multipart: { file: { name: fileName, mimeType: 'application/pdf', buffer } },
  });
  if (!response.ok()) {
    throw new Error(`Upload via API falhou com HTTP ${response.status()}`);
  }
  return (await response.json()) as UploadedDocument;
}

export async function waitForTerminalStatus(
  request: APIRequestContext,
  apiKey: string,
  documentId: string,
  timeoutMs = 180_000,
): Promise<string> {
  const deadline = Date.now() + timeoutMs;
  let last = 'DESCONHECIDO';
  while (Date.now() < deadline) {
    const response = await request.get(`${API_BASE}/documents/${documentId}/status`, {
      headers: { 'X-API-Key': apiKey },
    });
    if (!response.ok()) {
      throw new Error(`Consulta de status falhou com HTTP ${response.status()}`);
    }
    const body = (await response.json()) as { status: string };
    last = body.status;
    if ((TERMINAL_DOCUMENT_STATUSES as readonly string[]).includes(last)) return last;
    await new Promise((resolve) => setTimeout(resolve, 2_000));
  }
  throw new Error(`Documento ${documentId} nao atingiu estado terminal em ${timeoutMs} ms (ultimo: ${last}).`);
}

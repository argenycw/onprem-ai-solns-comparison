import type { KnowledgeDocument } from "./types";

const DB_NAME = "local-agent-workbench";
const STORE_NAME = "documents";
const DB_VERSION = 1;

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE_NAME)) {
        request.result.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export async function listDocuments(): Promise<KnowledgeDocument[]> {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, "readonly");
    const request = transaction.objectStore(STORE_NAME).getAll();
    request.onsuccess = () => resolve((request.result as KnowledgeDocument[]).sort((a, b) => b.created_at - a.created_at));
    request.onerror = () => reject(request.error);
    transaction.oncomplete = () => db.close();
  });
}

export async function saveDocument(document: KnowledgeDocument): Promise<void> {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, "readwrite");
    transaction.objectStore(STORE_NAME).put(document);
    transaction.oncomplete = () => { db.close(); resolve(); };
    transaction.onerror = () => { db.close(); reject(transaction.error); };
  });
}

export async function deleteDocument(documentId: string): Promise<void> {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, "readwrite");
    transaction.objectStore(STORE_NAME).delete(documentId);
    transaction.oncomplete = () => { db.close(); resolve(); };
    transaction.onerror = () => { db.close(); reject(transaction.error); };
  });
}

function chunkText(text: string, size = 1200, overlap = 200) {
  const normalized = text.replace(/\r\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
  const chunks: string[] = [];
  let start = 0;
  while (start < normalized.length) {
    let end = Math.min(start + size, normalized.length);
    if (end < normalized.length) {
      const breakAt = Math.max(normalized.lastIndexOf("\n", end), normalized.lastIndexOf(" ", end));
      if (breakAt > start + size * 0.6) end = breakAt;
    }
    chunks.push(normalized.slice(start, end).trim());
    if (end >= normalized.length) break;
    start = Math.max(start + 1, end - overlap);
  }
  return chunks.filter(Boolean);
}

async function extractPdf(file: File) {
  const pdfjs = await import("pdfjs-dist");
  const pdfWorker = (await import("pdfjs-dist/build/pdf.worker.min.mjs?url")).default;
  pdfjs.GlobalWorkerOptions.workerSrc = pdfWorker;
  const bytes = new Uint8Array(await file.arrayBuffer());
  const pdf = await pdfjs.getDocument({ data: bytes }).promise;
  const pages: string[] = [];
  for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber += 1) {
    const page = await pdf.getPage(pageNumber);
    const content = await page.getTextContent();
    const text = content.items.map((item) => ("str" in item ? item.str : "")).join(" ");
    pages.push(`[Page ${pageNumber}]\n${text}`);
  }
  return pages.join("\n\n");
}

async function extractDocx(file: File) {
  const mammoth = (await import("mammoth/mammoth.browser")).default;
  const result = await mammoth.extractRawText({ arrayBuffer: await file.arrayBuffer() });
  return result.value;
}

export async function parseDocument(file: File): Promise<KnowledgeDocument> {
  const extension = file.name.split(".").pop()?.toLowerCase();
  if ((extension === "json" || extension === "jsonl") && file.size > 50 * 1024 * 1024) {
    throw new Error("Large JSON/JSONL corpora should be indexed with the offline SQLite indexer instead of loaded into browser memory");
  }
  let text: string;
  if (extension === "pdf") text = await extractPdf(file);
  else if (extension === "docx") text = await extractDocx(file);
  else if (extension === "json" || extension === "jsonl") {
    const raw = await file.text();
    try {
      const records = extension === "jsonl"
        ? raw.split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line))
        : JSON.parse(raw);
      const list = Array.isArray(records) ? records : [records];
      text = list.map((record) => {
        if (record && typeof record === "object" && record["original-instruction"]) {
          const instruction = record["original-instruction"] || "";
          const context = record["original-context"] || "";
          return [`Question or instruction: ${instruction}`, context ? `Source context: ${context}` : ""].filter(Boolean).join("\n");
        }
        if (record && typeof record === "object" && (record.instruction || record.response || record.context)) {
          const instruction = record.instruction || "";
          const context = record.context || "";
          const response = record.response || "";
          return [`Instruction: ${instruction}`, context ? `Context: ${context}` : "", `Response: ${response}`].filter(Boolean).join("\n");
        }
        return JSON.stringify(record, null, 2);
      }).join("\n\n---\n\n");
    } catch {
      throw new Error("The JSON or JSONL document is not valid");
    }
  }
  else if (["txt", "md", "markdown", "csv"].includes(extension || "")) text = await file.text();
  else throw new Error(`Unsupported file type: .${extension || "unknown"}`);
  if (!text.trim()) throw new Error("No readable text was found in this file");
  return {
    id: crypto.randomUUID(),
    name: file.name,
    size: file.size,
    type: file.type || extension || "document",
    text,
    chunks: chunkText(text).map((chunk) => ({ id: crypto.randomUUID(), text: chunk })),
    created_at: Date.now(),
  };
}

export function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function cosineSimilarity(a: number[], b: number[]) {
  let dot = 0;
  let normA = 0;
  let normB = 0;
  const length = Math.min(a.length, b.length);
  for (let index = 0; index < length; index += 1) {
    dot += a[index] * b[index];
    normA += a[index] * a[index];
    normB += b[index] * b[index];
  }
  return dot / (Math.sqrt(normA) * Math.sqrt(normB) || 1);
}

export function retrieveChunks(documents: KnowledgeDocument[], queryEmbedding: number[], limit = 4) {
  return documents
    .flatMap((document) => document.chunks
      .filter((chunk) => chunk.embedding)
      .map((chunk) => ({ document: document.name, text: chunk.text, score: cosineSimilarity(queryEmbedding, chunk.embedding!) })))
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
}

import { Client, handle_file } from "@gradio/client";
import { logClientEvent } from "./client-logging";

const SPACE = process.env.NEXT_PUBLIC_GRADIO_SPACE || "vallabha1243/ai-research-backend";
export type Keyword = { keyword: string; entity_type: string; confidence: number };
export type SearchResult = { score: number; title: string; abstract: string; summary: string; keywords: Keyword[] };
export type AskResult = { question: string; answer: string; sources: { score: number; title: string; abstract: string }[] };
export type Topic = { Topic: number; Count: number; Name: string };

let connection: ReturnType<typeof Client.connect> | undefined;
function connect() {
  if (!connection) connection = Client.connect(SPACE).catch((error) => {
    connection = undefined;
    throw error;
  });
  return connection;
}
async function predict(endpoint: string, inputs: Record<string, unknown>): Promise<unknown[]> {
  const started = performance.now();
  try {
    const client = await connect();
    const result = await client.predict(endpoint, inputs);
    if (!Array.isArray(result.data)) throw new Error("Unexpected response from the research Space.");
    logClientEvent("info", "lib/api.ts", "rpc_completed", {
      endpoint,
      duration_ms: Math.round((performance.now() - started) * 100) / 100,
      status: "success",
    });
    return result.data;
  } catch (error) {
    logClientEvent("error", "lib/api.ts", "rpc_failed", {
      endpoint,
      duration_ms: Math.round((performance.now() - started) * 100) / 100,
    });
    const message = error instanceof Error ? error.message : String(error);
    throw new Error(message || "The research Space is unavailable. Please retry after it wakes up.");
  }
}
function rows(value: unknown): unknown[][] {
  if (!value || typeof value !== "object" || !("data" in value) ||
      !Array.isArray(value.data) || !value.data.every(Array.isArray)) {
    throw new Error("Unexpected table response from the research Space.");
  }
  return value.data as unknown[][];
}
function numeric(value: unknown): number {
  const number = Number(value);
  if (!Number.isFinite(number)) throw new Error("Invalid numeric value from the research Space.");
  return number;
}
const limit = (n: number, max = 10) => Math.min(max, Math.max(1, Math.trunc(n) || 1));

export const api = {
  search: async (query: string, top_k = 5): Promise<{ results: SearchResult[] }> => {
    const data = await predict("/search", { query, count: limit(top_k) });
    return { results: rows(data[0]).map(([title, score, abstract]) => ({
      title: String(title), score: numeric(score), abstract: String(abstract),
      summary: "", keywords: [],
    })) };
  },
  ask: async (question: string, top_k = 5): Promise<AskResult> => {
    const data = await predict("/ask", { question, count: limit(top_k) });
    return { question, answer: String(data[0] ?? ""), sources: rows(data[1]).map(
      ([, title, score, abstract]) => ({ title: String(title), score: numeric(score), abstract: String(abstract) })
    ) };
  },
  topics: async (): Promise<{ topics: Topic[] }> => {
    const data = await predict("/topics", {});
    return { topics: rows(data[0]).map(([id, count, name]) => ({
      Topic: numeric(id), Count: numeric(count), Name: String(name),
    })) };
  },
  papersByTopic: async (topicId: number, n = 10) => {
    const data = await predict("/papers_by_topic", { topic_id: topicId, count: limit(n, 50) });
    return { papers: rows(data[0]).map(([title, abstract]) => ({ title: String(title), abstract: String(abstract) })) };
  },
  uploadPdf: async (file: File, top_k = 5) => {
    if (!file.name.toLowerCase().endsWith(".pdf")) throw new Error("Choose a PDF file.");
    if (file.size > 20 * 1024 * 1024) throw new Error("Choose a PDF smaller than 20 MB.");
    const data = await predict("/match_pdf", { file_path: handle_file(file), count: limit(top_k) });
    return { filename: file.name, similar_papers: rows(data[0]).map(([title, score]) => ({
      title: String(title), score: numeric(score),
    })) };
  },
};

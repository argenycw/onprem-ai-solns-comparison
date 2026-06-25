export type Provider = "ollama" | "openai";
export type ExperimentMode = "direct" | "prompted" | "rag" | "lora";

export interface Connection {
  provider: Provider;
  base_url: string;
  api_key: string;
}

export interface AgentSettings {
  system_prompt: string;
  temperature: number;
  top_p: number;
  top_k: number;
  max_tokens: number;
  context_window: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  thinking?: string;
  status?: string;
  traces?: ExecutionTrace[];
}

export interface ExecutionTrace {
  id: string;
  kind: "skill" | "retrieval" | "context" | "tool";
  name: string;
  status: "running" | "complete" | "skipped" | "error";
  summary: string;
  details?: string[];
}

export interface RunInfo {
  id: string;
  status: "running" | "complete" | "error";
  startedAt: Date;
  latency?: number;
  request: unknown;
  response: string;
  thinking?: string;
  phase?: string;
  traces?: ExecutionTrace[];
  error?: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: number;
  updated_at: number;
  mode?: ExperimentMode;
}

export interface StoredMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  thinking?: string;
  status?: string;
  traces?: ExecutionTrace[];
  created_at: number;
}

export interface HarnessSettings {
  connection: Connection;
  model: string;
  agent: AgentSettings;
  knowledge_mode: "direct" | "vector";
  embedding_model: string;
  active_mode?: ExperimentMode;
  lora_model?: string;
  skill_enabled?: boolean;
  preset_version?: number;
  sqlite_search_enabled?: boolean;
  sqlite_search_url?: string;
  system_prompts?: Record<ExperimentMode, string>;
  retrieval_strategy?: "model" | "always";
}

export interface KnowledgeChunk {
  id: string;
  text: string;
  embedding?: number[];
}

export interface KnowledgeDocument {
  id: string;
  name: string;
  size: number;
  type: string;
  text: string;
  chunks: KnowledgeChunk[];
  embedding_model?: string;
  created_at: number;
}

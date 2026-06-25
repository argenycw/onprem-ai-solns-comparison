import type { Conversation, ExperimentMode, HarnessSettings, Message, StoredMessage } from "./types";

const CONVERSATIONS_KEY = "local-agent-workbench:conversations";
const MESSAGES_KEY = "local-agent-workbench:messages";
const HARNESS_KEY = "local-agent-workbench:harness";

function readJson<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem(key);
    return value ? (JSON.parse(value) as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown) {
  localStorage.setItem(key, JSON.stringify(value));
}

export async function listConversations(): Promise<Conversation[]> {
  return readJson<Conversation[]>(CONVERSATIONS_KEY, []).sort((a, b) => b.updated_at - a.updated_at);
}

export async function createConversation(mode: ExperimentMode): Promise<Conversation> {
  const now = Date.now();
  const conversation: Conversation = {
    id: crypto.randomUUID(),
    title: "New chat",
    created_at: now,
    updated_at: now,
    mode,
  };
  const conversations = await listConversations();
  writeJson(CONVERSATIONS_KEY, [conversation, ...conversations]);
  return conversation;
}

export async function listMessages(conversationId: string, includeTransientStatus = false): Promise<StoredMessage[]> {
  const messages = readJson<Record<string, StoredMessage[]>>(MESSAGES_KEY, {});
  return (messages[conversationId] || []).map((message) => includeTransientStatus
    ? message
    : {
        ...message,
        content: message.status && !message.content ? "Generation was interrupted before a final answer was completed." : message.content,
        status: undefined,
      });
}

export async function saveMessage(
  conversationId: string,
  message: Pick<Message, "role" | "content">,
): Promise<StoredMessage> {
  const stored: StoredMessage = { ...message, id: crypto.randomUUID(), created_at: Date.now() };
  const messages = readJson<Record<string, StoredMessage[]>>(MESSAGES_KEY, {});
  messages[conversationId] = [...(messages[conversationId] || []), stored];
  writeJson(MESSAGES_KEY, messages);

  const conversations = await listConversations();
  const updated = conversations.map((conversation) => {
    if (conversation.id !== conversationId) return conversation;
    const title = message.role === "user" && conversation.title === "New chat"
      ? message.content.trim().replace(/\s+/g, " ").slice(0, 52) || "New chat"
      : conversation.title;
    return { ...conversation, title, updated_at: Date.now() };
  });
  writeJson(CONVERSATIONS_KEY, updated);
  return stored;
}

export async function upsertMessage(
  conversationId: string,
  message: Pick<Message, "id" | "role" | "content" | "thinking" | "status" | "traces">,
  finalize = false,
): Promise<StoredMessage> {
  const messages = readJson<Record<string, StoredMessage[]>>(MESSAGES_KEY, {});
  const existing = messages[conversationId] || [];
  const previous = existing.find((item) => item.id === message.id);
  const stored: StoredMessage = {
    ...message,
    created_at: previous?.created_at || Date.now(),
  };
  messages[conversationId] = previous
    ? existing.map((item) => item.id === message.id ? stored : item)
    : [...existing, stored];
  writeJson(MESSAGES_KEY, messages);

  if (finalize) {
    const conversations = await listConversations();
    writeJson(CONVERSATIONS_KEY, conversations.map((conversation) => conversation.id === conversationId
      ? { ...conversation, updated_at: Date.now() }
      : conversation));
  }
  return stored;
}

export async function deleteConversation(conversationId: string): Promise<{ ok: boolean }> {
  const conversations = (await listConversations()).filter((item) => item.id !== conversationId);
  writeJson(CONVERSATIONS_KEY, conversations);
  const messages = readJson<Record<string, StoredMessage[]>>(MESSAGES_KEY, {});
  delete messages[conversationId];
  writeJson(MESSAGES_KEY, messages);
  return { ok: true };
}

export async function getHarnessSettings(): Promise<HarnessSettings | null> {
  return readJson<HarnessSettings | null>(HARNESS_KEY, null);
}

export async function saveHarnessSettings(settings: HarnessSettings): Promise<{ ok: boolean }> {
  const safeSettings = {
    ...settings,
    connection: { ...settings.connection, api_key: "" },
  };
  writeJson(HARNESS_KEY, safeSettings);
  return { ok: true };
}

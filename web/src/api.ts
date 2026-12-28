// Cliente da API do núcleo. O token do dispositivo fica só neste navegador.

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  provider: string | null;
  model: string | null;
  simulated: boolean;
  latency_ms: number | null;
  created_at: string;
};

export type Conversation = { id: string; title: string; created_at: string; updated_at: string };

export type Status = {
  version: string;
  provider: string;
  model: string;
  provider_ok: boolean;
  provider_detail: string;
  simulated: boolean;
  available_providers: string[];
  requests_this_month: number;
  monthly_request_limit: number;
  device: string;
};

export type VoiceState = {
  state: string;
  detail: string;
  updated_at: string | null;
  online: boolean;
  muted: boolean;
};

export type MemoryKind = "profile" | "fact" | "project" | "episode";
export type Memory = {
  id: string;
  kind: MemoryKind;
  subject: string;
  content: string;
  source: string;
  status: "active" | "pending";
  conversation_id: string | null;
  created_at: string;
  updated_at: string;
};

export type Tool = {
  name: string;
  description: string;
  risk: "baixo" | "medio" | "alto" | "critico";
  enabled: boolean;
  confirm: boolean;
  confirm_configurable: boolean;
  mac_only: boolean;
  timeout_s: number;
};

export type Action = {
  id: string;
  conversation_id: string | null;
  tool: string;
  args: Record<string, unknown>;
  risk: string;
  status: "pending" | "ok" | "error" | "denied" | "cancelled";
  result: Record<string, unknown> | null;
  error: string | null;
  duration_ms: number | null;
  created_at: string;
};

const TOKEN_KEY = "jarvis.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY) ?? "",
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${tokenStore.get()}`,
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(0, "Sem conexão com o núcleo do Jarvis.");
  }
  if (!res.ok) {
    let detail = `Erro ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* corpo sem JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = {
  status: () => call<Status>("/status"),
  setProvider: (provider: string) =>
    call<Status>("/settings/provider", { method: "PUT", body: JSON.stringify({ provider }) }),
  conversations: () => call<Conversation[]>("/conversations"),
  createConversation: () => call<Conversation>("/conversations", { method: "POST" }),
  deleteConversation: (id: string) => call<void>(`/conversations/${id}`, { method: "DELETE" }),
  voiceState: () => call<VoiceState>("/voice/state"),
  voiceFollowUp: () => call<{ allowed: boolean }>("/voice/follow-up"),
  setMuted: (muted: boolean) =>
    call<{ muted: boolean }>("/voice/control", { method: "PUT", body: JSON.stringify({ muted }) }),
  memories: (params: { q?: string; status?: string } = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v) as [string, string][],
    ).toString();
    return call<Memory[]>(`/memories${qs ? `?${qs}` : ""}`);
  },
  addMemory: (m: { content: string; kind: MemoryKind; subject: string }) =>
    call<Memory>("/memories", { method: "POST", body: JSON.stringify(m) }),
  updateMemory: (id: string, patch: Partial<Pick<Memory, "content" | "kind" | "subject" | "status">>) =>
    call<Memory>(`/memories/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteMemory: (id: string) => call<void>(`/memories/${id}`, { method: "DELETE" }),
  tools: () => call<Tool[]>("/tools"),
  setToolPolicy: (name: string, p: { enabled?: boolean; confirm?: boolean }) =>
    call<Tool[]>(`/tools/${name}/policy`, { method: "PUT", body: JSON.stringify(p) }),
  actions: (params: { status?: string; conversation_id?: string } = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v) as [string, string][],
    ).toString();
    return call<Action[]>(`/actions${qs ? `?${qs}` : ""}`);
  },
  confirmAction: (id: string) => call<Message>(`/actions/${id}/confirm`, { method: "POST" }),
  cancelAction: (id: string) => call<Action>(`/actions/${id}/cancel`, { method: "POST" }),
  cancelPending: () => call<{ cancelled: number }>("/actions/cancel-pending", { method: "POST" }),
  messages: (id: string) => call<Message[]>(`/conversations/${id}/messages`),
  send: (id: string, text: string) =>
    call<{ user: Message; assistant: Message }>(`/conversations/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
};

import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, ApiError, tokenStore, type Conversation, type Message, type Status } from "./api";
import Login from "./Login";

// Estados visuais da spec (9.2). Os de voz entram na Fase 2/3.
export type JarvisState = "idle" | "processing" | "error";
const STATE_LABEL: Record<JarvisState, string> = {
  idle: "Pronto",
  processing: "Processando",
  error: "Erro",
};

export default function App() {
  const [authed, setAuthed] = useState(Boolean(tokenStore.get()));
  if (!authed) return <Login onLogin={() => setAuthed(true)} />;
  return <Shell onLogout={() => (tokenStore.clear(), setAuthed(false))} />;
}

function Shell({ onLogout }: { onLogout: () => void }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [current, setCurrent] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [state, setState] = useState<JarvisState>("idle");
  const [error, setError] = useState("");
  const [draft, setDraft] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  // Conversa recém-criada dentro de send(): não recarregar e sobrescrever as mensagens.
  const justCreated = useRef<string | null>(null);

  const handle = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof Error ? err.message : String(err));
      setState("error");
    },
    [onLogout],
  );

  const refresh = useCallback(async () => {
    try {
      const [s, c] = await Promise.all([api.status(), api.conversations()]);
      setStatus(s);
      setConvs(c);
    } catch (e) {
      handle(e);
    }
  }, [handle]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!current) return setMessages([]);
    if (justCreated.current === current) return;
    api.messages(current).then(setMessages).catch(handle);
  }, [current, handle]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, state]);

  async function send(e?: FormEvent) {
    e?.preventDefault();
    const text = draft.trim();
    if (!text || state === "processing") return;
    setError("");
    setState("processing");
    try {
      let id = current;
      if (!id) {
        id = (await api.createConversation()).id;
        justCreated.current = id;
        setCurrent(id);
      }
      const optimistic: Message = {
        id: "pendente",
        role: "user",
        content: text,
        provider: null,
        model: null,
        simulated: false,
        latency_ms: null,
        created_at: new Date().toISOString(),
      };
      setMessages((m) => [...m, optimistic]);
      setDraft("");
      const res = await api.send(id, text);
      setMessages((m) => [...m.filter((x) => x.id !== "pendente"), res.user, res.assistant]);
      setState("idle");
      refresh();
    } catch (err) {
      // A mensagem do usuário fica salva; não exibimos nenhuma resposta inventada.
      if (current) api.messages(current).then(setMessages).catch(() => {});
      handle(err);
    }
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  async function remove(id: string) {
    if (!window.confirm("Apagar esta conversa?")) return;
    try {
      await api.deleteConversation(id);
      if (current === id) setCurrent(null);
      refresh();
    } catch (e) {
      handle(e);
    }
  }

  async function switchProvider(p: string) {
    try {
      setStatus(await api.setProvider(p));
    } catch (e) {
      handle(e);
    }
  }

  return (
    <div className="shell">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <button
          className="new"
          onClick={() => {
            justCreated.current = null;
            setCurrent(null);
            setMenuOpen(false);
          }}
        >
          + Nova conversa
        </button>
        <nav aria-label="Conversas">
          {convs.map((c) => (
            <div key={c.id} className={`conv ${c.id === current ? "active" : ""}`}>
              <button
                className="conv-title"
                onClick={() => {
                  justCreated.current = null;
                  setCurrent(c.id);
                  setMenuOpen(false);
                }}
              >
                {c.title}
              </button>
              <button className="icon" aria-label={`Apagar ${c.title}`} onClick={() => remove(c.id)}>
                ×
              </button>
            </div>
          ))}
          {convs.length === 0 && <p className="muted small">Nenhuma conversa ainda.</p>}
        </nav>
        <button className="link" onClick={onLogout}>
          Sair deste dispositivo
        </button>
      </aside>

      <main className="chat">
        <header className="topbar">
          <button className="icon menu" aria-label="Menu" onClick={() => setMenuOpen((v) => !v)}>
            ☰
          </button>
          <div className={`orb ${state}`} aria-hidden />
          <span className="state" data-testid="state">
            {STATE_LABEL[state]}
          </span>
          <div className="spacer" />
          {status && (
            <div className="provider">
              <label htmlFor="provider" className="sr-only">
                Provedor de IA
              </label>
              <select
                id="provider"
                value={status.provider}
                onChange={(e) => switchProvider(e.target.value)}
              >
                {status.available_providers.map((p) => (
                  <option key={p} value={p}>
                    {p === "mock" ? "simulado" : p}
                  </option>
                ))}
              </select>
              <span
                className={`badge ${status.provider_ok ? "ok" : "warn"}`}
                title={status.provider_detail}
              >
                {status.model} · {status.provider_detail}
              </span>
            </div>
          )}
        </header>

        {status?.simulated && (
          <div className="banner">
            Modo simulado: as respostas não vêm de uma IA. Escolha Ollama ou Gemini no seletor.
          </div>
        )}

        <section className="messages" aria-live="polite">
          {messages.length === 0 && (
            <div className="empty">
              <div className="orb idle big" aria-hidden />
              <p>Olá, Lucas. Em que posso ajudar?</p>
            </div>
          )}
          {messages.map((m) => (
            <article key={m.id} className={`msg ${m.role}`}>
              <div className="bubble">{m.content}</div>
              {m.role === "assistant" && (
                <div className="meta">
                  {m.simulated ? "simulado" : m.model}
                  {m.latency_ms != null && ` · ${(m.latency_ms / 1000).toFixed(1)}s`}
                </div>
              )}
            </article>
          ))}
          {state === "processing" && <div className="typing">Jarvis está pensando…</div>}
          {error && (
            <div role="alert" className="error">
              {error}
            </div>
          )}
          <div ref={endRef} />
        </section>

        <form className="composer" onSubmit={send}>
          <textarea
            aria-label="Mensagem"
            rows={1}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKey}
            placeholder="Fale com o Jarvis…"
          />
          <button type="submit" disabled={!draft.trim() || state === "processing"}>
            Enviar
          </button>
        </form>
      </main>
    </div>
  );
}

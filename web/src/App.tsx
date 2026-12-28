import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import {
  api,
  ApiError,
  tokenStore,
  type Action,
  type Conversation,
  type Message,
  type Status,
  type VoiceState,
} from "./api";
import Login from "./Login";
import MemoryPanel from "./MemoryPanel";
import ToolsPanel from "./ToolsPanel";
import { useVoiceSettings } from "./useVoiceSettings";
import {
  isEndCommand,
  isStopCommand,
  listenOnce,
  ptVoices,
  speak,
  stopSpeaking,
  sttSupported,
  ttsSupported,
} from "./voice";

// Estados do serviço de voz do Mac (Fase 3).
const MAC_LABEL: Record<string, string> = {
  offline: "desligado",
  mic_off: "microfone desligado",
  waiting_wake: "aguardando “hey Jarvis”",
  listening: "ouvindo",
  processing: "processando",
  speaking: "falando",
  error: "erro",
};

// Estados visuais da spec (9.2).
export type JarvisState = "idle" | "listening" | "processing" | "speaking" | "error";
const STATE_LABEL: Record<JarvisState, string> = {
  idle: "Pronto",
  listening: "Ouvindo",
  processing: "Processando",
  speaking: "Falando",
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
  const [interim, setInterim] = useState("");
  const [showVoice, setShowVoice] = useState(false);
  const [voice, updateVoice] = useVoiceSettings();
  const [mac, setMac] = useState<VoiceState | null>(null);
  const [view, setView] = useState<"chat" | "memory" | "tools">("chat");
  const [pendingAction, setPendingAction] = useState<Action | null>(null);
  const stateRef = useRef<JarvisState>("idle");
  const cancelListen = useRef<() => void>(() => {});
  const turnId = useRef(0);
  // Closures de voz (onEnd da fala) vivem além do render: leem a conversa atual por ref.
  const currentRef = useRef<string | null>(null);
  currentRef.current = current;
  const go = useCallback((st: JarvisState) => {
    stateRef.current = st;
    setState(st);
  }, []);
  const endRef = useRef<HTMLDivElement>(null);
  // Conversa recém-criada dentro de send(): não recarregar e sobrescrever as mensagens.
  const justCreated = useRef<string | null>(null);

  const handle = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof Error ? err.message : String(err));
      go("error");
    },
    [onLogout, go],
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

  // Estado do serviço de voz do Mac (palavra-chave), atualizado a cada 3 s.
  useEffect(() => {
    let alive = true;
    const tick = () =>
      api
        .voiceState()
        .then((v) => alive && setMac(v))
        .catch(() => {});
    tick();
    const t = setInterval(tick, 3000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  async function toggleMacMic() {
    if (!mac) return;
    try {
      const r = await api.setMuted(!mac.muted);
      setMac({ ...mac, muted: r.muted });
    } catch (e) {
      handle(e);
    }
  }

  useEffect(() => {
    if (!current) return setMessages([]);
    if (justCreated.current === current) return;
    api.messages(current).then(setMessages).catch(handle);
    api
      .actions({ status: "pending", conversation_id: current })
      .then((a) => setPendingAction(a[0] ?? null))
      .catch(() => {});
  }, [current, handle]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, state]);

  /** Botão/comando global de parada: fecha o microfone, cala a voz, ignora resposta pendente. */
  const stopAll = useCallback(
    (cancelActions = false) => {
      turnId.current++;
      cancelListen.current();
      stopSpeaking();
      setInterim("");
      go("idle");
      if (cancelActions) {
        api.cancelPending().catch(() => {});
        setPendingAction(null);
      }
    },
    [go],
  );

  useEffect(() => {
    const onEsc = (e: globalThis.KeyboardEvent) => e.key === "Escape" && stopAll(true);
    window.addEventListener("keydown", onEsc);
    return () => {
      window.removeEventListener("keydown", onEsc);
      stopAll();
    };
  }, [stopAll]);

  function startListening() {
    stopSpeaking();
    setError("");
    setInterim("");
    go("listening");
    cancelListen.current = listenOnce({
      onInterim: setInterim,
      onFinal: (text) => {
        setInterim("");
        if (isStopCommand(text)) return stopAll();
        if (isEndCommand(text)) {
          stopAll();
          if (ttsSupported()) speak("Até logo, Lucas.", voice);
          return;
        }
        send(text, true);
      },
      onError: (msg) => {
        setError(msg);
        go("error");
      },
      onEnd: () => {
        if (stateRef.current === "listening") go("idle");
      },
    });
  }

  async function send(text: string, spoken: boolean) {
    text = text.trim();
    if (!text || stateRef.current === "processing") return;
    const turn = ++turnId.current;
    setError("");
    go("processing");
    try {
      let id = currentRef.current;
      if (!id) {
        id = (await api.createConversation()).id;
        justCreated.current = id;
        currentRef.current = id;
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
      if (!spoken) setDraft("");
      const res = await api.send(id, text);
      setMessages((m) => [...m.filter((x) => x.id !== "pendente"), res.user, res.assistant]);
      refresh();
      api
        .actions({ status: "pending", conversation_id: id })
        .then((a) => setPendingAction(a[0] ?? null))
        .catch(() => {});
      if (turn !== turnId.current) return; // usuário apertou Parar
      if ((spoken || voice.speakTyped) && ttsSupported()) {
        go("speaking");
        speak(res.assistant.content, {
          ...voice,
          onEnd: () => {
            if (turn !== turnId.current || stateRef.current !== "speaking") return;
            go("idle");
            if (!spoken || !voice.conversationMode || !sttSupported()) return;
            // Com música tocando, reabrir o microfone transformaria a letra em pergunta.
            api
              .voiceFollowUp()
              .catch(() => ({ allowed: true }))
              .then((r) => {
                if (r.allowed && turn === turnId.current && stateRef.current === "idle") startListening();
              });
          },
        });
      } else {
        go("idle");
      }
    } catch (err) {
      // A mensagem do usuário fica salva; não exibimos nenhuma resposta inventada.
      if (currentRef.current) api.messages(currentRef.current).then(setMessages).catch(() => {});
      if (turn === turnId.current) handle(err);
    }
  }

  function submit(e?: FormEvent) {
    e?.preventDefault();
    send(draft, false);
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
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

  async function decideAction(ok: boolean) {
    const a = pendingAction;
    if (!a) return;
    setPendingAction(null);
    try {
      if (ok) {
        go("processing");
        const msg = await api.confirmAction(a.id);
        setMessages((m) => [...m, msg]);
        go("idle");
      } else {
        await api.cancelAction(a.id);
      }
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
            setView("chat");
            setMenuOpen(false);
          }}
        >
          + Nova conversa
        </button>
        <button
          className={`nav-item ${view === "memory" ? "active" : ""}`}
          onClick={() => {
            setView("memory");
            setMenuOpen(false);
          }}
        >
          🧠 Memória
        </button>
        <button
          className={`nav-item ${view === "tools" ? "active" : ""}`}
          onClick={() => {
            setView("tools");
            setMenuOpen(false);
          }}
        >
          🛠 Ferramentas
        </button>
        <nav aria-label="Conversas">
          {convs.map((c) => (
            <div key={c.id} className={`conv ${c.id === current ? "active" : ""}`}>
              <button
                className="conv-title"
                onClick={() => {
                  justCreated.current = null;
                  setView("chat");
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
          {state === "listening" && (
            <span className="mic-live" role="status">
              ● microfone ativo
            </span>
          )}
          <span className="state" data-testid="state">
            {STATE_LABEL[state]}
          </span>
          <div className="spacer" />
          {mac && (mac.online || mac.muted) && (
            <button
              className={`mac-chip ${mac.muted ? "muted" : mac.state}`}
              onClick={toggleMacMic}
              data-testid="mac-voice"
              title={mac.muted ? "Ligar o microfone do Mac" : "Desligar o microfone do Mac agora"}
            >
              Mac: {mac.muted ? "microfone desligado" : (MAC_LABEL[mac.state] ?? mac.state)}
            </button>
          )}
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

        {view === "memory" ? (
          <MemoryPanel onError={handle} />
        ) : view === "tools" ? (
          <ToolsPanel onError={handle} />
        ) : (
          <>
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
          {state === "listening" && (
            <div className="typing" data-testid="interim">
              {interim ? `“${interim}”` : "Pode falar…"}
            </div>
          )}
          {state === "processing" && <div className="typing">Jarvis está pensando…</div>}
          {pendingAction && state !== "processing" && (
            <div className="action-card" role="group" aria-label="Confirmar ação">
              <span>
                Ação aguardando você: <strong>{pendingAction.tool}</strong>{" "}
                <code>{JSON.stringify(pendingAction.args)}</code>
              </span>
              <button onClick={() => decideAction(true)}>Confirmar</button>
              <button className="link" onClick={() => decideAction(false)}>
                Cancelar
              </button>
            </div>
          )}
          {error && (
            <div role="alert" className="error">
              {error}
            </div>
          )}
          <div ref={endRef} />
        </section>

        {showVoice && (
          <div className="voice-panel" role="group" aria-label="Configurações de voz">
            <label>
              Voz
              <select
                value={voice.voiceURI ?? ""}
                onChange={(e) => updateVoice({ voiceURI: e.target.value || undefined })}
              >
                <option value="">Padrão do sistema</option>
                {ptVoices().map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Velocidade
              <input
                type="range"
                min="0.7"
                max="1.5"
                step="0.05"
                value={voice.rate}
                onChange={(e) => updateVoice({ rate: Number(e.target.value) })}
              />
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={voice.conversationMode}
                onChange={(e) => updateVoice({ conversationMode: e.target.checked })}
              />
              Modo conversa (continua ouvindo após responder)
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={voice.speakTyped}
                onChange={(e) => updateVoice({ speakTyped: e.target.checked })}
              />
              Ler em voz alta também as respostas digitadas
            </label>
            <button type="button" className="link" onClick={() => speak("Olá, Lucas. Esta é a minha voz.", voice)}>
              Testar voz
            </button>
          </div>
        )}

        <form className="composer" onSubmit={submit}>
          {state === "listening" || state === "speaking" || state === "processing" ? (
            <button type="button" className="stop" onClick={() => stopAll(true)} aria-label="Parar">
              ■ Parar
            </button>
          ) : (
            <button
              type="button"
              className="mic"
              onClick={startListening}
              disabled={!sttSupported()}
              title={sttSupported() ? "Falar (o microfone abre só agora)" : "Navegador sem reconhecimento de voz"}
              aria-label="Falar"
            >
              🎤
            </button>
          )}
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
          <button
            type="button"
            className="icon"
            aria-label="Configurações de voz"
            aria-expanded={showVoice}
            onClick={() => setShowVoice((v) => !v)}
          >
            ⚙
          </button>
        </form>
          </>
        )}
      </main>
    </div>
  );
}

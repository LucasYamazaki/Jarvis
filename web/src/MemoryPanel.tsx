import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type Memory, type MemoryKind } from "./api";

const KIND_LABEL: Record<MemoryKind, string> = {
  profile: "Perfil",
  fact: "Fato",
  project: "Projeto",
  episode: "Episódio",
};
const SOURCE_LABEL: Record<string, string> = {
  chat: "conversa",
  voice: "voz",
  ui: "painel",
  import: "importado",
  suggestion: "sugestão",
};

const fmt = (iso: string) => new Date(iso).toLocaleDateString("pt-BR");

export default function MemoryPanel({ onError }: { onError: (e: unknown) => void }) {
  const [items, setItems] = useState<Memory[]>([]);
  const [pending, setPending] = useState<Memory[]>([]);
  const [q, setQ] = useState("");
  const [content, setContent] = useState("");
  const [kind, setKind] = useState<MemoryKind>("fact");
  const [subject, setSubject] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [formError, setFormError] = useState("");

  const load = useCallback(async () => {
    try {
      const [a, p] = await Promise.all([
        api.memories({ status: "active", q }),
        api.memories({ status: "pending" }),
      ]);
      setItems(a);
      setPending(p);
    } catch (e) {
      onError(e);
    }
  }, [q, onError]);

  useEffect(() => {
    const t = setTimeout(load, 200);
    return () => clearTimeout(t);
  }, [load]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      await api.addMemory({ content, kind, subject });
      setContent("");
      setSubject("");
      load();
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) setFormError(err.message);
      else onError(err);
    }
  }

  async function act(fn: () => Promise<unknown>) {
    try {
      await fn();
      load();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <section className="memory" aria-label="Memória">
      <h2>Memória</h2>
      <p className="muted small">
        O que o Jarvis lembra sobre você. Diga “lembre que …” para guardar, “não guarde isso” ou
        “esqueça …” para apagar, ou edite aqui. Senhas e dados financeiros nunca são guardados.
      </p>

      <form className="mem-add" onSubmit={add}>
        <input
          aria-label="Nova memória"
          placeholder="Ex.: Prefiro respostas curtas"
          value={content}
          onChange={(e) => setContent(e.target.value)}
        />
        <select aria-label="Tipo" value={kind} onChange={(e) => setKind(e.target.value as MemoryKind)}>
          {Object.entries(KIND_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <input
          aria-label="Assunto"
          placeholder="Assunto (opcional)"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
        />
        <button type="submit" disabled={!content.trim()}>
          Guardar
        </button>
      </form>
      {formError && (
        <p role="alert" className="error">
          {formError}
        </p>
      )}

      {pending.length > 0 && (
        <>
          <h3>Sugestões para revisar ({pending.length})</h3>
          <p className="muted small">Só passam a valer depois que você aceitar.</p>
          <ul className="mem-list">
            {pending.map((m) => (
              <li key={m.id} className="mem pending">
                <div className="mem-text">{m.content}</div>
                <div className="mem-meta">
                  {SOURCE_LABEL[m.source] ?? m.source} · {fmt(m.created_at)}
                </div>
                <div className="mem-actions">
                  <button
                    onClick={() => act(() => api.updateMemory(m.id, { status: "active" }))}
                    aria-label={`Aceitar ${m.content}`}
                  >
                    Aceitar
                  </button>
                  <button
                    className="link"
                    onClick={() => act(() => api.deleteMemory(m.id))}
                    aria-label={`Descartar ${m.content}`}
                  >
                    Descartar
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}

      <h3>Lembranças ({items.length})</h3>
      <input
        className="mem-search"
        type="search"
        aria-label="Buscar memórias"
        placeholder="Buscar…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <ul className="mem-list">
        {items.map((m) => (
          <li key={m.id} className="mem">
            {editing === m.id ? (
              <form
                className="mem-edit"
                onSubmit={(e) => {
                  e.preventDefault();
                  act(() => api.updateMemory(m.id, { content: editText })).then(() =>
                    setEditing(null),
                  );
                }}
              >
                <input
                  aria-label="Corrigir memória"
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  autoFocus
                />
                <button type="submit">Salvar</button>
                <button type="button" className="link" onClick={() => setEditing(null)}>
                  Cancelar
                </button>
              </form>
            ) : (
              <>
                <div className="mem-text">{m.content}</div>
                <div className="mem-meta">
                  <span className={`kind ${m.kind}`}>{KIND_LABEL[m.kind]}</span>
                  {m.subject && ` · ${m.subject}`} · {SOURCE_LABEL[m.source] ?? m.source} ·{" "}
                  {fmt(m.updated_at)}
                </div>
                <div className="mem-actions">
                  <button
                    className="link"
                    onClick={() => {
                      setEditing(m.id);
                      setEditText(m.content);
                    }}
                    aria-label={`Corrigir ${m.content}`}
                  >
                    Corrigir
                  </button>
                  <button
                    className="link danger"
                    onClick={() => window.confirm("Apagar esta memória?") && act(() => api.deleteMemory(m.id))}
                    aria-label={`Apagar ${m.content}`}
                  >
                    Apagar
                  </button>
                </div>
              </>
            )}
          </li>
        ))}
        {items.length === 0 && <li className="muted small">Nada guardado{q && " com esse termo"}.</li>}
      </ul>
    </section>
  );
}

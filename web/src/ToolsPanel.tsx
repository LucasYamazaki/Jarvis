import { useCallback, useEffect, useState } from "react";
import { api, type Action, type Tool } from "./api";

const RISK: Record<string, string> = { baixo: "baixo", medio: "médio", alto: "alto", critico: "crítico" };
const STATUS: Record<string, string> = {
  pending: "aguardando confirmação",
  ok: "executada",
  error: "erro",
  denied: "bloqueada",
  cancelled: "cancelada",
};

export default function ToolsPanel({ onError }: { onError: (e: unknown) => void }) {
  const [tools, setTools] = useState<Tool[]>([]);
  const [history, setHistory] = useState<Action[]>([]);

  const load = useCallback(async () => {
    try {
      const [t, h] = await Promise.all([api.tools(), api.actions()]);
      setTools(t);
      setHistory(h);
    } catch (e) {
      onError(e);
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load]);

  async function set(name: string, p: { enabled?: boolean; confirm?: boolean }) {
    try {
      setTools(await api.setToolPolicy(name, p));
    } catch (e) {
      onError(e);
    }
  }

  return (
    <section className="memory" aria-label="Ferramentas">
      <h2>Ferramentas</h2>
      <p className="muted small">
        O que o Jarvis pode fazer. A IA só propõe; o núcleo confere a permissão. Risco baixo roda
        direto, médio pede seu “sim” (configurável), alto sempre pede, crítico fica bloqueado.
        Depois de ler uma página ou arquivo, qualquer ação acima de baixo volta a pedir “sim”.
      </p>
      <table className="tools">
        <thead>
          <tr>
            <th>Ferramenta</th>
            <th>Risco</th>
            <th>Ativa</th>
            <th>Pedir “sim”</th>
          </tr>
        </thead>
        <tbody>
          {tools.map((t) => (
            <tr key={t.name}>
              <td>
                <strong>{t.name}</strong>
                <div className="muted small">
                  {t.description}
                  {t.mac_only && " (só no Mac)"}
                </div>
              </td>
              <td>
                <span className={`risk ${t.risk}`}>{RISK[t.risk]}</span>
              </td>
              <td>
                <input
                  type="checkbox"
                  aria-label={`Ativar ${t.name}`}
                  checked={t.enabled}
                  onChange={(e) => set(t.name, { enabled: e.target.checked })}
                />
              </td>
              <td>
                <input
                  type="checkbox"
                  aria-label={`Pedir confirmação para ${t.name}`}
                  checked={t.confirm}
                  disabled={!t.confirm_configurable}
                  onChange={(e) => set(t.name, { confirm: e.target.checked })}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Histórico de execuções</h3>
      <ul className="mem-list">
        {history.map((a) => (
          <li key={a.id} className="mem">
            <div className="mem-text">
              <strong>{a.tool}</strong> <code>{JSON.stringify(a.args)}</code>
            </div>
            <div className="mem-meta">
              <span className={`st ${a.status}`}>{STATUS[a.status] ?? a.status}</span>
              {a.error && ` · ${a.error}`}
              {a.duration_ms != null && ` · ${a.duration_ms} ms`} ·{" "}
              {new Date(a.created_at).toLocaleString("pt-BR")}
            </div>
          </li>
        ))}
        {history.length === 0 && <li className="muted small">Nenhuma execução ainda.</li>}
      </ul>
    </section>
  );
}

import { useState, type FormEvent } from "react";
import { api, ApiError, tokenStore } from "./api";

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    tokenStore.set(token.trim());
    try {
      await api.status();
      onLogin();
    } catch (err) {
      tokenStore.clear();
      setError(err instanceof ApiError ? err.message : "Falha ao conectar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form onSubmit={submit} className="login-card">
        <div className="orb idle" aria-hidden />
        <h1>Jarvis</h1>
        <p className="muted">
          Cole o token deste dispositivo. Para gerar um, rode <code>jarvis pair &lt;nome&gt;</code>{" "}
          no Mac.
        </p>
        <label htmlFor="token">Token do dispositivo</label>
        <input
          id="token"
          type="password"
          autoComplete="off"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          placeholder="jv_..."
        />
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy || !token.trim()}>
          {busy ? "Conectando..." : "Entrar"}
        </button>
      </form>
    </main>
  );
}

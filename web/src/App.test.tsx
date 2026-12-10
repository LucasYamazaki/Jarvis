import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const status = {
  version: "0.1.0",
  provider: "mock",
  model: "simulado",
  provider_ok: true,
  provider_detail: "Modo simulado",
  simulated: true,
  available_providers: ["ollama", "gemini", "mock"],
  requests_this_month: 0,
  monthly_request_limit: 3000,
  device: "teste",
};

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status }));
}

describe("App", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.restoreAllMocks());

  it("pede o token quando não há login", () => {
    render(<App />);
    expect(screen.getByLabelText("Token do dispositivo")).toBeInTheDocument();
  });

  it("mostra erro de token inválido sem entrar", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      json({ detail: "Dispositivo não autorizado." }, 401),
    );
    render(<App />);
    fireEvent.change(screen.getByLabelText("Token do dispositivo"), { target: { value: "x" } });
    fireEvent.click(screen.getByText("Entrar"));
    expect(await screen.findByRole("alert")).toHaveTextContent("não autorizado");
  });

  it("envia mensagem e mostra resposta simulada marcada", async () => {
    localStorage.setItem("jarvis.token", "jv_ok");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/status")) return json(status);
      if (url.endsWith("/conversations") && init?.method === "POST")
        return json({ id: "c1", title: "Nova conversa", created_at: "", updated_at: "" }, 201);
      if (url.endsWith("/conversations")) return json([]);
      if (url.endsWith("/c1/messages") && init?.method === "POST")
        return json({
          user: { id: "u", role: "user", content: "oi", simulated: false, created_at: "" },
          assistant: {
            id: "a", role: "assistant", content: "[Resposta simulada] oi", simulated: true,
            model: "simulado", latency_ms: 10, created_at: "",
          },
        });
      if (url.endsWith("/c1/messages")) return json([]);
      return json({}, 404);
    });
    render(<App />);
    expect(await screen.findByText(/Modo simulado:/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Mensagem"), { target: { value: "oi" } });
    fireEvent.click(screen.getByText("Enviar"));
    expect(await screen.findByText("[Resposta simulada] oi")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("Pronto"));
    const auth = (fetchMock.mock.calls[0][1]?.headers as Record<string, string>).Authorization;
    expect(auth).toBe("Bearer jv_ok");
  });

  it("mostra o erro do provedor sem inventar resposta", async () => {
    localStorage.setItem("jarvis.token", "jv_ok");
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/status")) return json(status);
      if (url.endsWith("/conversations") && init?.method === "POST")
        return json({ id: "c1", title: "", created_at: "", updated_at: "" }, 201);
      if (url.endsWith("/conversations")) return json([]);
      if (url.endsWith("/c1/messages") && init?.method === "POST")
        return json({ detail: "Não consegui falar com o Ollama." }, 502);
      return json([]);
    });
    render(<App />);
    await screen.findByText(/Modo simulado:/);
    fireEvent.change(screen.getByLabelText("Mensagem"), { target: { value: "oi" } });
    fireEvent.click(screen.getByText("Enviar"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ollama");
    expect(screen.getByTestId("state")).toHaveTextContent("Erro");
  });
});

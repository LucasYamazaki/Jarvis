import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

let pending: unknown[];
let calls: string[];
let tools: { name: string; description: string; risk: string; enabled: boolean; confirm: boolean; confirm_configurable: boolean; mac_only: boolean }[];

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("jarvis.token", "jv_ok");
  calls = [];
  pending = [];
  tools = [
    { name: "clima", description: "Tempo", risk: "baixo", enabled: true, confirm: false, confirm_configurable: false, mac_only: false },
    { name: "abrir_app", description: "Abre app", risk: "medio", enabled: true, confirm: true, confirm_configurable: true, mac_only: true },
  ];
  vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
    const url = new URL(String(input), "http://x");
    const method = init?.method ?? "GET";
    calls.push(`${method} ${url.pathname}`);
    const ok = (b: unknown, s = 200) => Promise.resolve(new Response(JSON.stringify(b), { status: s }));
    if (url.pathname.endsWith("/status"))
      return ok({ provider: "ollama", model: "m", provider_ok: true, provider_detail: "", simulated: false, available_providers: ["ollama"] });
    if (url.pathname === "/api/conversations" && method === "POST") return ok({ id: "c1", title: "" }, 201);
    if (url.pathname === "/api/conversations/c1/messages" && method === "POST") {
      pending = [{ id: "act1", tool: "abrir_app", args: { app: "Notes" }, status: "pending", risk: "medio", created_at: "" }];
      return ok({
        user: { id: "u", role: "user", content: "abra o notes", simulated: false, created_at: "" },
        assistant: { id: "a", role: "assistant", content: "Posso abrir o app “Notes”?", provider: "jarvis", simulated: false, created_at: "" },
      });
    }
    if (url.pathname === "/api/actions" && method === "GET") return ok(url.searchParams.get("status") === "pending" ? pending : []);
    if (url.pathname === "/api/actions/act1/confirm") {
      pending = [];
      return ok({ id: "a2", role: "assistant", content: "Abri o Notes.", provider: "m", simulated: false, created_at: "" });
    }
    if (url.pathname === "/api/actions/cancel-pending") return ok({ cancelled: 1 });
    if (url.pathname === "/api/tools") return ok(tools);
    if (url.pathname.startsWith("/api/tools/") && method === "PUT") {
      const body = JSON.parse(String(init!.body));
      tools = tools.map((t) => (url.pathname.includes(t.name) ? { ...t, ...body } : t));
      return ok(tools);
    }
    return ok([]);
  });
});
afterEach(() => vi.restoreAllMocks());

it("mostra cartão de confirmação e confirma a ação", async () => {
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Mensagem"), { target: { value: "abra o notes" } });
  fireEvent.click(screen.getByText("Enviar"));
  expect(await screen.findByRole("group", { name: "Confirmar ação" })).toHaveTextContent("abrir_app");
  fireEvent.click(screen.getByText("Confirmar"));
  expect(await screen.findByText("Abri o Notes.")).toBeInTheDocument();
  expect(calls).toContain("POST /api/actions/act1/confirm");
});

it("Esc cancela ações pendentes (parada global)", async () => {
  render(<App />);
  await screen.findByLabelText("Mensagem");
  fireEvent.keyDown(window, { key: "Escape" });
  await waitFor(() => expect(calls).toContain("POST /api/actions/cancel-pending"));
});

it("painel de ferramentas desativa uma ferramenta", async () => {
  render(<App />);
  fireEvent.click(await screen.findByText("🛠 Ferramentas"));
  const box = await screen.findByLabelText("Ativar clima");
  expect(screen.getByLabelText("Pedir confirmação para clima")).toBeDisabled();
  fireEvent.click(box);
  await waitFor(() => expect(screen.getByLabelText("Ativar clima")).not.toBeChecked());
});

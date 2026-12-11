import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

type M = { id: string; kind: string; subject: string; content: string; source: string; status: string; created_at: string; updated_at: string };
let db: M[];
const now = "2026-12-10T12:00:00Z";

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("jarvis.token", "jv_ok");
  db = [
    { id: "a", kind: "profile", subject: "", content: "Prefere respostas curtas", source: "chat", status: "active", created_at: now, updated_at: now },
    { id: "p", kind: "profile", subject: "altura", content: "altura: 1.95m", source: "import", status: "pending", created_at: now, updated_at: now },
  ];
  vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
    const url = new URL(String(input), "http://x");
    const ok = (b: unknown, s = 200) => Promise.resolve(new Response(s === 204 ? null : JSON.stringify(b), { status: s }));
    const method = init?.method ?? "GET";
    if (url.pathname.endsWith("/status"))
      return ok({ provider: "ollama", model: "m", provider_ok: true, provider_detail: "", simulated: false, available_providers: ["ollama"] });
    if (url.pathname === "/api/memories" && method === "GET")
      return ok(db.filter((m) => m.status === url.searchParams.get("status")));
    if (url.pathname === "/api/memories" && method === "POST") {
      const b = JSON.parse(String(init!.body));
      if (/senha/.test(b.content)) return ok({ detail: "Por segurança, não guardo senhas." }, 422);
      db.push({ ...b, id: "n", source: "ui", status: "active", created_at: now, updated_at: now });
      return ok(db.at(-1), 201);
    }
    const id = url.pathname.split("/").pop()!;
    if (method === "PATCH") {
      Object.assign(db.find((m) => m.id === id)!, JSON.parse(String(init!.body)));
      return ok(db.find((m) => m.id === id));
    }
    if (method === "DELETE") {
      db = db.filter((m) => m.id !== id);
      return ok(null, 204);
    }
    return ok([]);
  });
  vi.spyOn(window, "confirm").mockReturnValue(true);
});
afterEach(() => vi.restoreAllMocks());

async function openMemory() {
  render(<App />);
  fireEvent.click(await screen.findByText("🧠 Memória"));
  await screen.findByText("Prefere respostas curtas");
}

it("lista, aceita sugestão, corrige e apaga", async () => {
  await openMemory();
  expect(screen.getByText("Sugestões para revisar (1)")).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("Aceitar altura: 1.95m"));
  await waitFor(() => expect(screen.queryByText(/Sugestões para revisar/)).not.toBeInTheDocument());
  expect(screen.getByText("altura: 1.95m")).toBeInTheDocument();

  fireEvent.click(screen.getByLabelText("Corrigir altura: 1.95m"));
  fireEvent.change(screen.getByLabelText("Corrigir memória"), { target: { value: "altura: 1,96 m" } });
  fireEvent.click(screen.getByText("Salvar"));
  expect(await screen.findByText("altura: 1,96 m")).toBeInTheDocument();

  fireEvent.click(screen.getByLabelText("Apagar Prefere respostas curtas"));
  await waitFor(() => expect(screen.queryByText("Prefere respostas curtas")).not.toBeInTheDocument());
});

it("guarda nova memória e mostra recusa de dado sensível", async () => {
  await openMemory();
  fireEvent.change(screen.getByLabelText("Nova memória"), { target: { value: "minha senha é 123" } });
  fireEvent.click(screen.getByText("Guardar"));
  expect(await screen.findByRole("alert")).toHaveTextContent("não guardo senhas");
  fireEvent.change(screen.getByLabelText("Nova memória"), { target: { value: "Time: Palmeiras" } });
  fireEvent.click(screen.getByText("Guardar"));
  expect(await screen.findByText("Time: Palmeiras")).toBeInTheDocument();
});

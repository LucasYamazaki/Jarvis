import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

// Simula Web Speech API e speechSynthesis.
class FakeRecognition {
  static last: FakeRecognition | null = null;
  lang = "";
  continuous = false;
  interimResults = false;
  onresult: ((e: unknown) => void) | null = null;
  onerror: ((e: unknown) => void) | null = null;
  onend: (() => void) | null = null;
  start = vi.fn(() => (FakeRecognition.last = this));
  stop = vi.fn();
  abort = vi.fn(() => this.onend?.());
  say(text: string) {
    const r = Object.assign([{ transcript: text }], { isFinal: true });
    this.onresult?.({ resultIndex: 0, results: [r] });
    this.onend?.();
  }
}

const spoken: string[] = [];
let musicPlaying = false;
let lastUtterance: { onend?: () => void } | null = null;

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("jarvis.token", "jv_ok");
  localStorage.setItem("jarvis.voice", JSON.stringify({ conversationMode: true }));
  spoken.length = 0;
  musicPlaying = false;
  (globalThis as any).webkitSpeechRecognition = FakeRecognition;
  (globalThis as any).SpeechSynthesisUtterance = class {
    text: string;
    onend?: () => void;
    onerror?: () => void;
    constructor(t: string) {
      this.text = t;
    }
  };
  (globalThis as any).speechSynthesis = {
    getVoices: () => [],
    speak: vi.fn((u: { text: string; onend?: () => void }) => {
      spoken.push(u.text);
      lastUtterance = u;
    }),
    cancel: vi.fn(),
  };
  let n = 0;
  vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
    const url = String(input);
    const ok = (b: unknown, s = 200) => Promise.resolve(new Response(JSON.stringify(b), { status: s }));
    if (url.endsWith("/status"))
      return ok({ provider: "mock", model: "simulado", provider_ok: true, provider_detail: "", simulated: true, available_providers: ["mock"] });
    if (url.endsWith("/conversations") && init?.method === "POST")
      return ok({ id: "c1", title: "", created_at: "", updated_at: "" }, 201);
    if (url.endsWith("/conversations")) return ok([]);
    if (url.endsWith("/c1/messages") && init?.method === "POST") {
      n++;
      const text = JSON.parse(String(init.body)).text;
      return ok({
        user: { id: `u${n}`, role: "user", content: text, simulated: false, created_at: "" },
        assistant: { id: `a${n}`, role: "assistant", content: `**Resposta** ${n}`, simulated: true, model: "simulado", latency_ms: 1, created_at: "" },
      });
    }
    if (url.endsWith("/voice/follow-up")) return ok({ allowed: !musicPlaying });
    return ok([]);
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  delete (globalThis as any).webkitSpeechRecognition;
});

it("fala → resposta falada → volta a ouvir na mesma conversa", async () => {
  render(<App />);
  await screen.findByText(/Modo simulado:/);
  fireEvent.click(screen.getByLabelText("Falar"));
  expect(screen.getByTestId("state")).toHaveTextContent("Ouvindo");
  expect(screen.getByRole("status")).toHaveTextContent("microfone ativo");

  FakeRecognition.last!.say("que horas são");
  await waitFor(() => expect(spoken).toEqual(["Resposta 1"])); // markdown removido
  expect(screen.getByTestId("state")).toHaveTextContent("Falando");

  lastUtterance!.onend!(); // terminou de falar → modo conversa reabre o microfone
  await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("Ouvindo"));
  FakeRecognition.last!.say("e amanhã");
  await waitFor(() => expect(spoken).toEqual(["Resposta 1", "Resposta 2"]));
  const posts = (globalThis.fetch as any).mock.calls.filter(
    (c: any[]) => String(c[0]).endsWith("/conversations") && c[1]?.method === "POST",
  );
  expect(posts).toHaveLength(1); // a segunda fala continua na mesma conversa
});

it("Parar interrompe a fala na hora e não reabre o microfone", async () => {
  render(<App />);
  await screen.findByText(/Modo simulado:/);
  fireEvent.click(screen.getByLabelText("Falar"));
  FakeRecognition.last!.say("conte uma história");
  await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("Falando"));
  fireEvent.click(screen.getByLabelText("Parar"));
  expect((globalThis as any).speechSynthesis.cancel).toHaveBeenCalled();
  expect(screen.getByTestId("state")).toHaveTextContent("Pronto");
  act(() => lastUtterance!.onend!());
  expect(screen.getByTestId("state")).toHaveTextContent("Pronto");
});

it("comando 'Jarvis, cancela' não é enviado à IA", async () => {
  render(<App />);
  await screen.findByText(/Modo simulado:/);
  fireEvent.click(screen.getByLabelText("Falar"));
  act(() => FakeRecognition.last!.say("Jarvis, cancela"));
  expect(screen.getByTestId("state")).toHaveTextContent("Pronto");
  const sent = (globalThis.fetch as any).mock.calls.filter((c: any[]) => String(c[0]).includes("/messages"));
  expect(sent).toHaveLength(0);
});

it("Esc para tudo", async () => {
  render(<App />);
  await screen.findByText(/Modo simulado:/);
  fireEvent.click(screen.getByLabelText("Falar"));
  fireEvent.keyDown(window, { key: "Escape" });
  expect(screen.getByTestId("state")).toHaveTextContent("Pronto");
});

it("com música tocando, não reabre o microfone sozinho", async () => {
  musicPlaying = true;
  render(<App />);
  await screen.findByText(/Modo simulado:/);
  fireEvent.click(screen.getByLabelText("Falar"));
  const first = FakeRecognition.last!;
  first.say("toca Djavan");
  await waitFor(() => expect(spoken).toEqual(["Resposta 1"]));
  await act(async () => lastUtterance!.onend!());
  await act(() => new Promise((r) => setTimeout(r, 50)));
  expect(screen.getByTestId("state")).toHaveTextContent("Pronto");
  expect(FakeRecognition.last).toBe(first);
});

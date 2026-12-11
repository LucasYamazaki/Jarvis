import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";

let muted = false;
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem("jarvis.token", "jv_ok");
  muted = false;
  vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
    const url = String(input);
    const ok = (b: unknown) => Promise.resolve(new Response(JSON.stringify(b)));
    if (url.endsWith("/status"))
      return ok({ provider: "ollama", model: "gemma3:4b", provider_ok: true, provider_detail: "", simulated: false, available_providers: ["ollama"] });
    if (url.endsWith("/voice/state"))
      return ok({ state: "waiting_wake", detail: "", updated_at: "", online: true, muted });
    if (url.endsWith("/voice/control")) {
      muted = JSON.parse(String(init?.body)).muted;
      return ok({ muted });
    }
    return ok([]);
  });
});
afterEach(() => vi.restoreAllMocks());

it("mostra o estado do Mac e desliga o microfone com um clique", async () => {
  render(<App />);
  const chip = await screen.findByTestId("mac-voice");
  expect(chip).toHaveTextContent("aguardando");
  fireEvent.click(chip);
  await waitFor(() => expect(screen.getByTestId("mac-voice")).toHaveTextContent("microfone desligado"));
  expect(muted).toBe(true);
});

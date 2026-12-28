import { describe, expect, it } from "vitest";
import { isEndCommand, isStopCommand, toSpeakable } from "./voice";

describe("comandos de voz", () => {
  it.each(["pare", "Jarvis, cancela", "espera!", "para", "Jarvis pare"])("'%s' para", (t) =>
    expect(isStopCommand(t)).toBe(true),
  );
  it.each(["para onde vai o voo de amanhã?", "qual a previsão", "parar música", ""])("'%s' não para", (t) =>
    expect(isStopCommand(t)).toBe(false),
  );
  it.each(["obrigado, Jarvis", "tchau", "valeu"])("'%s' encerra", (t) =>
    expect(isEndCommand(t)).toBe(true),
  );
  it("frase normal não encerra", () => expect(isEndCommand("obrigado pela ajuda com o código ontem")).toBe(false));
});

describe("toSpeakable", () => {
  it("remove markdown, links e código", () => {
    const out = toSpeakable("## Título\n- **um** item\n[site](https://x.com) `cmd`\n```py\nx=1\n```");
    expect(out).toBe("Título um item site cmd (bloco de código omitido)");
  });
});

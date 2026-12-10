import { useState } from "react";

export type VoiceSettings = {
  voiceURI?: string;
  rate: number;
  /** Depois de responder por voz, ouve de novo (janela curta) sem apertar nada. */
  conversationMode: boolean;
  /** Ler em voz alta também as respostas a mensagens digitadas. */
  speakTyped: boolean;
};

const KEY = "jarvis.voice";
const DEFAULTS: VoiceSettings = { rate: 1.05, conversationMode: true, speakTyped: false };

export function loadVoiceSettings(): VoiceSettings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}

export function useVoiceSettings() {
  const [settings, setSettings] = useState<VoiceSettings>(loadVoiceSettings);
  const update = (patch: Partial<VoiceSettings>) =>
    setSettings((s) => {
      const next = { ...s, ...patch };
      localStorage.setItem(KEY, JSON.stringify(next));
      return next;
    });
  return [settings, update] as const;
}

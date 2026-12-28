// Voz no navegador (Safari no Mac e no iPhone), 100% gratuita:
// - STT: Web Speech API (webkitSpeechRecognition), em pt-BR.
// - TTS: speechSynthesis com vozes pt-BR do sistema.
// Nada é gravado. O microfone só abre quando o usuário aperta o botão
// (ou, no modo conversa, logo depois do Jarvis falar, por uma janela curta).

export type RecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type RecognitionCtor = new () => RecognitionLike;

export function getRecognitionCtor(): RecognitionCtor | null {
  const w = globalThis as unknown as {
    SpeechRecognition?: RecognitionCtor;
    webkitSpeechRecognition?: RecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function sttSupported(): boolean {
  return getRecognitionCtor() !== null;
}

export function ttsSupported(): boolean {
  return typeof globalThis.speechSynthesis !== "undefined";
}

const STOP_WORDS = ["pare", "para", "parar", "espera", "cancela", "cancelar", "silêncio", "chega"];
const MUSIC_WORDS = ["música", "musica", "som", "spotify"];

/** "Jarvis, cancela" / "pare" / "espera" → comando de parar. Frases longas não contam. */
export function isStopCommand(text: string): boolean {
  const words = text
    .toLowerCase()
    .normalize("NFC")
    .replace(/[.,!?;:]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .filter((w) => w !== "jarvis");
  // "parar música" é pedido para o Spotify, não ordem de silêncio para o Jarvis.
  if (words.some((w) => MUSIC_WORDS.includes(w))) return false;
  return words.length > 0 && words.length <= 2 && words.some((w) => STOP_WORDS.includes(w));
}

const END_WORDS = ["obrigado", "obrigada", "valeu", "tchau", "encerrar", "encerra", "até mais"];

/** Encerra o modo conversa ("obrigado, Jarvis", "tchau"). */
export function isEndCommand(text: string): boolean {
  const t = text.toLowerCase().replace(/[.,!?]/g, "").replace(/\bjarvis\b/g, "").trim();
  return t.split(/\s+/).length <= 3 && END_WORDS.some((w) => t === w || t.startsWith(w + " "));
}

/** Remove marcação que soaria estranha lida em voz alta. */
export function toSpeakable(md: string): string {
  return md
    .replace(/```[\s\S]*?```/g, " (bloco de código omitido) ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "link")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/[*_~>#]/g, "")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function ptVoices(): SpeechSynthesisVoice[] {
  if (!ttsSupported()) return [];
  const all = speechSynthesis.getVoices();
  const br = all.filter((v) => v.lang.toLowerCase().startsWith("pt-br") || v.lang === "pt_BR");
  return br.length ? br : all.filter((v) => v.lang.toLowerCase().startsWith("pt"));
}

export type SpeakOptions = { voiceURI?: string; rate?: number; onEnd?: () => void };

export function speak(text: string, opts: SpeakOptions = {}): void {
  if (!ttsSupported()) return opts.onEnd?.();
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(toSpeakable(text));
  u.lang = "pt-BR";
  u.rate = opts.rate ?? 1.05;
  const voice = ptVoices().find((v) => v.voiceURI === opts.voiceURI) ?? ptVoices()[0];
  if (voice) u.voice = voice;
  u.onend = () => opts.onEnd?.();
  u.onerror = () => opts.onEnd?.();
  speechSynthesis.speak(u);
}

/** Interrompe a fala imediatamente. */
export function stopSpeaking(): void {
  if (ttsSupported()) speechSynthesis.cancel();
}

export type ListenHandlers = {
  onInterim?: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (message: string) => void;
  onEnd: () => void;
};

const ERRORS: Record<string, string> = {
  "not-allowed": "Permissão de microfone negada. Libere nas configurações do navegador.",
  "service-not-allowed": "Reconhecimento de voz indisponível neste navegador.",
  "audio-capture": "Nenhum microfone encontrado ou ele está em uso.",
  network: "Sem rede para o reconhecimento de voz. Use o texto.",
};

/** Abre o microfone para UMA fala. Retorna função para cancelar. */
export function listenOnce(h: ListenHandlers): () => void {
  const Ctor = getRecognitionCtor();
  if (!Ctor) {
    h.onError("Este navegador não reconhece voz. Use o Safari ou o texto.");
    h.onEnd();
    return () => {};
  }
  const rec = new Ctor();
  rec.lang = "pt-BR";
  rec.continuous = false;
  rec.interimResults = true;
  let finalText = "";
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) finalText += r[0].transcript;
      else interim += r[0].transcript;
    }
    h.onInterim?.((finalText + interim).trim());
  };
  rec.onerror = (e) => {
    if (e.error === "no-speech" || e.error === "aborted") return;
    h.onError(ERRORS[e.error] ?? `Erro no reconhecimento de voz (${e.error}).`);
  };
  let ended = false;
  rec.onend = () => {
    if (ended) return;
    ended = true;
    const t = finalText.trim();
    if (t) h.onFinal(t);
    h.onEnd();
  };
  rec.start();
  return () => {
    if (!ended) rec.abort();
  };
}

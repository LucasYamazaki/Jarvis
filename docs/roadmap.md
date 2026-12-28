# Roadmap

| Fase | Entrega | Estado |
| --- | --- | --- |
| 0 | Auditoria e plano | Concluída (dez/2026) |
| 1 | Núcleo, autenticação, chat web, adapter de IA gratuito, logs | Em revisão (PR 1) |
| 2 | Voz básica no navegador: falar, ouvir, modo conversa, interrupção | Em revisão (PR 2) |
| 3 | Palavra-chave "hey Jarvis" no Mac (livekit-wakeword), STT da Apple, serviço residente | Em revisão (PR 3) |
| 4 | Memória: perfil, fatos com origem/data, busca, painel, importação do legado | Em revisão (PR 4) |
| 5 | Ferramentas: hora, clima, Wikipédia, ler página, arquivos autorizados, abrir app/site | Em revisão (PR 5) |
| 6 | iPhone: PWA com voz manual e acesso por Tailscale | Planejada |
| 7 | Integrações: Spotify | Em revisão |
| 7 | Integrações: agenda, e-mail (só com confirmação), tarefas | Depois do MVP |
| 8 | Casa inteligente, estação Raspberry Pi, proatividade | Futuro |

O MVP obrigatório da especificação corresponde às fases 1 a 5.

## Restrição de custo

Nada que cobre por uso. A IA usa o plano do Claude que o Lucas já paga
([decisão 0004](decisions/0004-claude-assinatura.md)). Voz, só opções gratuitas: STT nativo da Apple (macOS 26) via `yap`
ou Whisper local; TTS com vozes nativas do macOS; palavra-chave com livekit-wakeword
(trocado do openWakeWord: licença Apache-2.0, menos dependências, melhor nota em benchmark).

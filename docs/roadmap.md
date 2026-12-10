# Roadmap

| Fase | Entrega | Estado |
| --- | --- | --- |
| 0 | Auditoria e plano | Concluída (dez/2026) |
| 1 | Núcleo, autenticação, chat web, adapter de IA gratuito, logs | Em revisão (PR 1) |
| 2 | Voz básica no navegador: falar, ouvir, modo conversa, interrupção | Em revisão (PR 2) |
| 3 | Wake word "Jarvis" no Mac (openWakeWord), serviço residente | Planejada |
| 4 | Memória: perfil, fatos com origem/data, painel, importação do legado | Planejada |
| 5 | Ferramentas: hora/clima, pesquisa web, abrir app/site, arquivos em pastas autorizadas | Planejada |
| 6 | iPhone: PWA com voz manual e acesso por Tailscale | Planejada |
| 7 | Integrações: agenda, e-mail (só com confirmação), tarefas | Depois do MVP |
| 8 | Casa inteligente, estação Raspberry Pi, proatividade | Futuro |

O MVP obrigatório da especificação corresponde às fases 1 a 5.

## Restrição de custo

Somente opções gratuitas (decisão de 10/12/2026). Voz: STT nativo da Apple (macOS 26) ou Whisper
local; TTS com vozes nativas do macOS; wake word com openWakeWord.

"""``jarvis-voice``: serviço residente de voz no Mac."""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import plistlib
import shutil
import signal
import sys
import time
import urllib.request
from pathlib import Path

from . import __version__
from .config import VoiceSettings

MODEL_URL = "https://github.com/livekit/livekit-wakeword/releases/latest/download/hey_jarvis.onnx"
TOKEN_KEY = "voice_device_token"
LAUNCHD_LABEL = "com.jarvis.voice"


def get_token() -> str | None:
    tok = os.environ.get("JARVIS_VOICE_TOKEN")
    if tok:
        return tok
    try:
        import keyring

        return keyring.get_password("jarvis", TOKEN_KEY)
    except Exception:
        return None


def cmd_setup_token(_: argparse.Namespace) -> None:
    import keyring

    tok = getpass.getpass("Token gerado por `jarvis pair mac-voz`: ").strip()
    if not tok:
        sys.exit("Nada cadastrado.")
    keyring.set_password("jarvis", TOKEN_KEY, tok)
    print("Token guardado no Keychain.")


def cmd_download_model(_: argparse.Namespace) -> None:
    s = VoiceSettings()
    dest = s.wake_model_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixando modelo 'hey jarvis' para {dest} ...")
    urllib.request.urlretrieve(MODEL_URL, dest)  # noqa: S310 (URL fixa, HTTPS)
    print(f"OK ({dest.stat().st_size // 1024} KB).")


def cmd_voices(_: argparse.Namespace) -> None:
    from .tts import list_pt_voices

    voices = list_pt_voices()
    print("\n".join(voices) if voices else "Nenhuma voz pt-BR instalada.")


def cmd_doctor(_: argparse.Namespace) -> None:
    from .stt import AppleSTT

    s = VoiceSettings()
    ok = True

    def line(good: bool, msg: str) -> None:
        nonlocal ok
        ok = ok and good
        print(("OK  " if good else "--  ") + msg)

    line(sys.platform == "darwin", f"macOS ({sys.platform})")
    line(s.wake_model_path.exists(), f"modelo da palavra-chave em {s.wake_model_path}")
    if s.stt == "apple":
        problem = AppleSTT(s.locale).check()
        line(problem is None, problem or "STT da Apple via yap")
    line(shutil.which("say") is not None, "comando say (voz)")
    line(get_token() is not None, "token do dispositivo (jarvis-voice setup-token)")
    try:
        import sounddevice as sd

        dev = sd.query_devices(kind="input")
        line(True, f"microfone: {dev['name']}")
    except Exception as e:  # noqa: BLE001
        line(False, f"microfone: {e}")
    sys.exit(0 if ok else 1)


def cmd_test_mic(_: argparse.Namespace) -> None:
    from .endpoint import dbfs
    from .mic import SoundDeviceMic

    mic = SoundDeviceMic(VoiceSettings().input_device)
    mic.open()
    print("Fale algo por 5 segundos (Ctrl+C para sair)...")
    end = time.monotonic() + 5
    try:
        while time.monotonic() < end:
            level = dbfs(mic.read())
            print(f"{level:6.1f} dBFS " + "#" * max(0, int((level + 70) / 2)))
    finally:
        mic.close()


def cmd_run(_: argparse.Namespace) -> None:
    from .agent import VoiceAgent
    from .core_client import CoreClient
    from .mic import SoundDeviceMic
    from .stt import STT, AppleSTT, WhisperSTT
    from .tts import SayTTS, chime
    from .wake import LiveKitWake

    s = VoiceSettings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = get_token()
    if not token:
        sys.exit("Sem token. Rode `jarvis pair mac-voz` no núcleo e `jarvis-voice setup-token`.")

    stt: STT = AppleSTT(s.locale) if s.stt == "apple" else WhisperSTT(s.whisper_model)
    if isinstance(stt, AppleSTT) and (problem := stt.check()):
        sys.exit(problem)
    agent = VoiceAgent(
        mic=SoundDeviceMic(s.input_device),
        wake=LiveKitWake(s.wake_model_path, s.wake_threshold),
        stt=stt,
        tts=SayTTS(s.tts_voice, s.tts_rate),
        core=CoreClient(s.core_url, token, s.new_conversation_after_s),
        start_timeout_s=s.start_timeout_s,
        follow_up_s=s.follow_up_s,
        silence_ms=s.silence_ms,
        max_utterance_s=s.max_utterance_s,
        on_wake=chime if s.chime else None,
    )
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: agent.stop())
    print(f'Jarvis voz {__version__}: diga "hey Jarvis". Ctrl+C para sair.')
    agent.run()


def cmd_install_launchd(args: argparse.Namespace) -> None:
    exe = shutil.which("jarvis-voice") or sys.argv[0]
    log_dir = VoiceSettings().data_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LAUNCHD_LABEL,
        "ProgramArguments": [str(Path(exe).resolve()), "run"],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 10,
        "ProcessType": "Interactive",
        "StandardOutPath": str(log_dir / "voice.log"),
        "StandardErrorPath": str(log_dir / "voice.log"),
        "WorkingDirectory": str(Path.cwd()),
    }
    dest = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
    if args.print:
        sys.stdout.write(plistlib.dumps(plist).decode())
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(plistlib.dumps(plist))
    print(f"Criado {dest}.")
    print(f"Ativar agora e a cada login:  launchctl load -w {dest}")
    print(f"Desativar:                    launchctl unload -w {dest}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="jarvis-voice", description="Serviço de voz do Jarvis")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="inicia o modo mãos-livres").set_defaults(fn=cmd_run)
    sub.add_parser("setup-token", help="guarda o token no Keychain").set_defaults(
        fn=cmd_setup_token
    )
    sub.add_parser("download-model", help="baixa o modelo 'hey jarvis'").set_defaults(
        fn=cmd_download_model
    )
    sub.add_parser("voices", help="lista vozes pt-BR").set_defaults(fn=cmd_voices)
    sub.add_parser("doctor", help="verifica a instalação").set_defaults(fn=cmd_doctor)
    sub.add_parser("test-mic", help="mostra o nível do microfone").set_defaults(fn=cmd_test_mic)
    sp = sub.add_parser("install-launchd", help="inicia com o Mac")
    sp.add_argument("--print", action="store_true", help="só mostra o plist")
    sp.set_defaults(fn=cmd_install_launchd)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()

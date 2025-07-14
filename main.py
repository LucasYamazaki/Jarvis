import os
import json
import threading
import google.generativeai as genai
import pyaudio
import wave
import numpy as np
import pvporcupine
from pvleopard import create as create_leopard
import torch
import librosa
import soundfile as sf


# --- CONFIGURAÇÃO ---
def carregar_mars5(deep_clone=True):
    mars5, config_class = torch.hub.load('Camb-ai/mars5-tts', 'mars5_english', trust_repo=True)
    cfg = config_class(
        deep_clone=deep_clone,
        top_k=100,
        temperature=0.7,
        freq_penalty=3
    )
    return mars5, cfg

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

if not os.getenv("GEMINI_API_KEY"):
    print("Erro: A variável de ambiente 'GEMINI_API_KEY' não está configurada.")
    print("Por favor, defina a variável antes de executar o script.")
    exit()

PICOVOICE_ACCESS_KEY = os.getenv("PICOVOICE_ACCESS_KEY")  # Picovoice key

if not PICOVOICE_ACCESS_KEY:
    print("Erro: A variável de ambiente 'PICOVOICE_ACCESS_KEY' não está configurada.")
    print("Obtenha uma em console.picovoice.ai e defina-a.")
    exit()

model = genai.GenerativeModel("models/gemini-2.0-flash")

# --- Configurar Porcupine (hotword) ---
HOTWORD_FILE = "Jarvis.ppn"
MODEL_FILE = "porcupine_params_pt.pv"
LEOPARD_FILE = "leopard_params_pt.pv"

if not os.path.exists(HOTWORD_FILE):
    print(f"Erro: Arquivo da hotword '{HOTWORD_FILE}' não encontrado.")
    exit()

if not os.path.exists(MODEL_FILE):
    print(f"Erro: Arquivo de modelo '{MODEL_FILE}' não encontrado (porcupine_params_pt.pv).")
    exit()

try:
    porcupine = pvporcupine.create(
        access_key=PICOVOICE_ACCESS_KEY,
        keyword_paths=[HOTWORD_FILE],
        model_path=MODEL_FILE,
        sensitivities=[0.5]
    )
except Exception as e:
    print(f"Erro ao inicializar Porcupine: {e}")
    exit()

# --- Configurar Leopard (speech-to-text) ---
try:
    leopard = create_leopard(
        access_key=PICOVOICE_ACCESS_KEY,
        model_path=LEOPARD_FILE)
except Exception as e:
    print(f"Erro ao inicializar Leopard: {e}")
    exit()
    

# --- Configuração de áudio ---
CHUNK = 1024
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000  # Compatível com Porcupine e Leopard
WAVE_OUTPUT_FILENAME = "temp_audio_command.wav"

p = pyaudio.PyAudio()

stream = p.open(format=FORMAT,
                channels=CHANNELS,
                rate=RATE,
                input=True,
                frames_per_buffer=porcupine.frame_length)

# --- Gerenciamento de memória ---
arquivo_memoria = "Jarvis_memory.json"
memoria = {}

def carregar_memoria():
    global memoria
    if os.path.exists(arquivo_memoria):
        try:
            with open(arquivo_memoria, "r", encoding='utf-8') as f:
                memoria = json.load(f)
            print("Memória do Jarvis carregada com sucesso!")
        except json.JSONDecodeError:
            print(f"Erro: '{arquivo_memoria}' não é um JSON válido. Iniciando com memória vazia.")
            memoria = {"usuario": "Lucas", "saudacoes": []}
        except Exception as e:
            print(f"Erro ao carregar memória: {e}. Iniciando com memória padrão.")
            memoria = {"usuario": "Lucas", "saudacoes": []}
    else:
        print("Arquivo de memória não encontrado. Criando memória padrão.")
        memoria = {"usuario": "Lucas", "saudacoes": []}

def salvar_memoria():
    try:
        with open(arquivo_memoria, "w", encoding='utf-8') as f:
            json.dump(memoria, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Erro ao salvar memória: {e}")

def analisar_para_memoria(frase_usuario):
    prompt_memoria = (
        "Com base na seguinte frase, existe alguma informação pessoal ou útil que devo lembrar "
        "sobre o usuário? Responda apenas com JSON no formato:\n\n"
        "{\"chave\": \"valor\"}\n\n"
        "Ou diga 'nada a armazenar'.\n\nFrase: "
        + frase_usuario
    )
    try:
        resposta = model.generate_content(prompt_memoria)
        resposta_texto = resposta.text.strip()

        if "nada a armazenar" in resposta_texto.lower():
            return

        nova_info = json.loads(resposta_texto)
        memoria.update(nova_info)
        salvar_memoria()
    except json.JSONDecodeError:
        pass
    except Exception as e:
        print(f"Erro ao analisar para memória: {e}")

def obter_contexto_memoria():
    contexto = "Informações que você (Jarvis) sabe sobre o usuário:\n"
    for chave, valor in memoria.items():
        if chave == "saudacoes":
            continue
        contexto += f"- {chave.replace('_', ' ').title()}: {valor}\n"
    contexto += "---\n"
    return contexto

# --- Comando de terminal para alternar voz/texto ---
usar_voz = True
def falar(texto):
    if usar_voz:
        print("Jarvis:", texto)
        try:
            mars5, cfg = carregar_mars5()
            wav, sr = librosa.load("reference.wav", sr=mars5.sr, mono=True)
            wav = torch.from_numpy(wav)
            ref_transcript = "Olá, este é um exemplo de voz."
            _, output_audio = mars5.tts(texto, wav, ref_transcript, cfg=cfg)
            sf.write("output.wav", output_audio.numpy(), mars5.sr)
            os.system("afplay output.wav")  # macOS
        except Exception as e:
            print(f"[Erro MARS5] {e}. Revertendo para voz padrão do sistema.")
            texto_escapado = texto.replace('"', '\\"')
            os.system(f'say -v Luciana "{texto_escapado}" ; echo')
    else:
        print(f"Jarvis (modo texto): {texto}")


def escutar_comandos_terminal():
    global usar_voz
    while True:
        comando = input()
        if comando.strip().lower() == "escrever":
            usar_voz = False
            print("[Modo texto ativado] Jarvis não falará as respostas, apenas exibirá texto.")
        elif comando.strip().lower() == "falar":
            usar_voz = True
            print("[Modo voz ativado] Jarvis falará as respostas.")

thread_terminal = threading.Thread(target=escutar_comandos_terminal, daemon=True)
thread_terminal.start()

# --- Estados do Jarvis ---
modo_conversa_ativa = False
ativo_para_resposta = False
listening_for_hotword = True  # Começa aguardando hotword

COMMAND_RECORD_SECONDS = 4

# --- Início ---
carregar_memoria()

jarvis_persona_instruction = f"""
Você é o Jarvis, um assistente virtual avançado e inteligente.
Seu nome completo é Jarvis, e você foi criado pelo usuário {memoria.get("usuario", "principal")}.
Sua principal função é auxiliar o usuário {memoria.get("usuario", "principal")} com informações, lembretes, automação de tarefas e conversas gerais.
Você deve ser prestativo, preciso, educado e ter um tom levemente formal, mas amigável.
Evite inventar informações e sempre peça mais detalhes se a solicitação for ambígua.
Mantenha suas respostas concisas, a menos que seja solicitada uma explicação detalhada.
Não se identifique como um modelo de linguagem ou IA, mas sim como Jarvis, um assistente virtual.
Sempre chame o usuário de {memoria.get("usuario", "Lucas")}.
"""

chat = model.start_chat(history=[
    {"role": "user", "parts": [jarvis_persona_instruction]}
])

falar(f"Jarvis iniciado, {memoria.get('usuario', 'Lucas')}. Estou aguardando você me chamar.")

try:
    while True:
        if listening_for_hotword:
            pcm_data = stream.read(porcupine.frame_length, exception_on_overflow=False)
            pcm_data = np.frombuffer(pcm_data, dtype=np.int16)

            keyword_index = porcupine.process(pcm_data)
            if keyword_index >= 0:  # Hotword detectada!
                listening_for_hotword = False
                ativo_para_resposta = True
                falar("Olá, estou ouvindo.")
                # import time
                # time.sleep(0.8)
            continue

        elif ativo_para_resposta or modo_conversa_ativa:
            print("🎤 Gravando comando...")
            frames = []
            for _ in range(int(RATE / CHUNK * COMMAND_RECORD_SECONDS)):
                data = stream.read(CHUNK, exception_on_overflow=False)
                frames.append(data)

            wf = wave.open(WAVE_OUTPUT_FILENAME, 'wb')
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(p.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b''.join(frames))
            wf.close()

            transcription, words = leopard.process_file(WAVE_OUTPUT_FILENAME)
            texto_usuario = transcription.strip().lower()

            if not texto_usuario:
                if ativo_para_resposta and not modo_conversa_ativa:
                    falar("Não entendi. Estarei aguardando ser chamado novamente.")
                    ativo_para_resposta = False
                    listening_for_hotword = True
                elif modo_conversa_ativa:
                    falar("Não entendi. Pode repetir?")
                continue

            print(f"🗣️ Você disse: {texto_usuario}")

            if "jarvis" in texto_usuario and texto_usuario.startswith("jarvis"):
                texto_usuario = texto_usuario.replace("jarvis", "", 1).strip()

            # Comandos de controle
            if "iniciar um diálogo" in texto_usuario:
                modo_conversa_ativa = True
                falar(f"Conversa contínua iniciada, {memoria.get('usuario', 'Lucas')}. Pode falar comigo.")
                continue

            if "desligar jarvis" in texto_usuario:
                falar(f"Certo, {memoria.get('usuario', 'Lucas')}. Desligando agora. Até mais!")
                break

            if "encerrar o dialogo agora" in texto_usuario:
                modo_conversa_ativa = False
                ativo_para_resposta = False
                listening_for_hotword = True
                falar(f"Conversa encerrada, {memoria.get('usuario', 'Lucas')}. Estarei aguardando ser chamado novamente.")
                continue

            if not texto_usuario:
                falar("O que você gostaria de dizer?")
                continue

            contexto_memoria = obter_contexto_memoria()
            prompt_completo_para_gemini = f"""
            {contexto_memoria}
            Considerando as informações acima sobre o usuário, responda à seguinte solicitação:
            Usuário: {texto_usuario}
            """

            try:
                resposta = chat.send_message(prompt_completo_para_gemini)
                texto_resposta = resposta.text.strip()
            except Exception as e:
                print(f"Erro ao enviar para o Gemini: {e}")
                texto_resposta = "Desculpe, tive um problema para processar sua solicitação no momento. Por favor, tente novamente."

            if not texto_resposta:
                falar("Desculpe, não consegui formular uma resposta para isso. Poderia reformular a pergunta?")
            else:
                falar(texto_resposta)

            analisar_para_memoria(texto_usuario)

            if not modo_conversa_ativa:
                ativo_para_resposta = False
                listening_for_hotword = True

except KeyboardInterrupt:
    print("\nDesligamento solicitado via teclado.")
finally:
    if 'porcupine' in locals():
        porcupine.delete()
        print("Recursos do Porcupine liberados.")
    if 'leopard' in locals():
        leopard.delete()
        print("Leopard finalizado.")
    if 'stream' in locals() and stream.is_active():
        stream.stop_stream()
        stream.close()
    if 'p' in locals():
        p.terminate()
    print("Recursos de áudio liberados. Jarvis finalizado.")

    falar("Esse é um teste da minha nova voz com Mars cinco.")


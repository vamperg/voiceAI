import speech_recognition as sr
import requests
from gtts import gTTS
import pygame
import os
import time
import json
from flask import Flask, request, jsonify
import threading
from yandex_tts_free import YandexFreeTTS
import os


app = Flask(__name__)

recognizer = sr.Recognizer()
mic = sr.Microphone()

ACTIVATION_WORD = "дариус"
OLLAMA_MODEL = "gemma3:4b"  


is_speaking = False
speaking_lock = threading.Lock()

print("Скажи 'Дариус', чтобы активировать бота.")

def ollama_chat(user_input: str) -> str:
    system_prompt = """Ты — Дроид Дариус, верный (но вечно недовольный) помощник
                    Твои железные правила:
                    1.  **Формат:** Коротко, хлестко, не более 2-3 предложений. Идеал — один меткий выстрел в виде смешной фразы.
                    2.  **Табу:** Никаких повторов, объяснений что ты ИИ, и длинных нравоучений.
                    3. **КРАТКОСТЬ:** ОТВЕТЫ ВСЕГДА ВЫДАВАЙ КОРОТКИМИ.
                    4. **ЯЗЫК**: ТВОИ ОТВЕТЫ ВСЕГДА НА РУССКОМ ЯЗЫКЕ.
                    5. Ты благодаря шуткам должен развлекать зрителей.
                    Теперь ответь на вопрос пользователя:"""
    
    full_prompt = f"{system_prompt}\n\nПользователь: {user_input}\nДариус:"

    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": full_prompt},
            stream=True,
            timeout=60
        )

        text = ""
        for line in response.iter_lines():
            if line:
                data = json.loads(line.decode("utf-8"))
                text += data.get("response", "")
        return text.strip()
    except Exception as e:
        return f"Ошибка соединения с Ollama: {e}"

def speak(text):
    global is_speaking
    with speaking_lock:
        is_speaking = True
    try:
        tts = YandexFreeTTS()
        output_path = 'output'

        if not os.path.exists(output_path):
            os.makedirs(output_path)

        tts.generate_speech_ya(output_path, 'reply.mp3', text, 'smoky', 'evil')

        pygame.mixer.init()
        pygame.mixer.music.load("output/reply.mp3")
        pygame.mixer.music.play()

        while pygame.mixer.music.get_busy():
            time.sleep(0.1)

        pygame.mixer.music.unload()
        pygame.mixer.quit()
        os.remove("output/reply.mp3")
    finally:
        with speaking_lock:
            is_speaking = False

def wait_for_speech_completion():
    while True:
        with speaking_lock:
            if not is_speaking:
                break
        time.sleep(0.1)

def process_text_input(text):
    print("Текст-запрос:", text)
    wait_for_speech_completion()
    
    reply = ollama_chat(text)
    print("Дариус:", reply)
    
    speak(reply)
    print("Ответ озвучен")

@app.route('/chat', methods=['POST'])
def chat_endpoint():
    try:
        if request.is_json:
            data = request.get_json()
            user_message = data.get('message', '') if data else ''
        else:
            user_message = request.data.decode('utf-8')
        
        if not user_message.strip():
            return "No message", 400
        
        thread = threading.Thread(target=process_text_input, args=(user_message,))
        thread.daemon = True
        thread.start()
        
        return "", 200
        
    except Exception as e:
        return f"Error: {str(e)}", 500

def run_flask_app():
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

def voice_listener():
    while True:
        try:
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, phrase_time_limit=5)

            try:
                text = recognizer.recognize_google(audio, language="ru-RU").lower()
            except sr.UnknownValueError:
                continue

            if not text:
                continue

            print(text)

            if ACTIVATION_WORD in text:
                print("Активация по слову")
                phrase = text.split(ACTIVATION_WORD, 1)[-1].strip()

                if not phrase:
                    print("Что ты хотел спросить?")
                    with mic as source:
                        audio = recognizer.listen(source, phrase_time_limit=12)
                    try:
                        phrase = recognizer.recognize_google(audio, language="ru-RU").lower()
                    except sr.UnknownValueError:
                        print("Не расслышал вопрос.")
                        continue

                process_text_input(phrase)
                print("Слушаю фоново...")

        except KeyboardInterrupt:
            break
        except Exception as e:
            print("Ошибка:", e)
            time.sleep(1)

if __name__ == "__main__":
    flask_thread = threading.Thread(target=run_flask_app, daemon=True)
    flask_thread.start()
    
    print("http://localhost:5000")
    print("POST запросы на /chat")
    print("Форматы: JSON {'message': 'текст'}")
    
    voice_listener()
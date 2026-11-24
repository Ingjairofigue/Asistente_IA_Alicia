import pyaudio
import numpy as np
import wave
import openwakeword
from openwakeword.model import Model
import interfaz

# Índice calibrado de tus audífonos inalámbricos
INDICE_MICROFONO = 1

oww_model = None
sistema_audio = None

def inicializar_sistema():
    global oww_model, sistema_audio
    if oww_model is None:
        print("Cargando modelo de Wake Word de forma segura...")
        openwakeword.utils.download_models()
        oww_model = Model(wakeword_models=["alexa"], inference_framework="onnx")
        
    if sistema_audio is None:
        sistema_audio = pyaudio.PyAudio()

def abrir_microfono(rate, chunk):
    try:
        return sistema_audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=rate,
            input=True,
            input_device_index=INDICE_MICROFONO,
            frames_per_buffer=chunk
        )
    except Exception:
        print(f"⚠️ No detecté el micrófono {INDICE_MICROFONO}, usando el micrófono por defecto...")
        return sistema_audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=rate,
            input=True,
            frames_per_buffer=chunk
        )

def esperar_wake_word():
    inicializar_sistema()
    oww_model.reset()
    
    CHUNK = 1280
    mic_stream = abrir_microfono(rate=16000, chunk=CHUNK)
    
    print("\n🟢 Listo. Di 'Alexa' para despertarme...")
    
    try:
        while True:
            pcm = mic_stream.read(CHUNK, exception_on_overflow=False)
            audio_data = np.frombuffer(pcm, dtype=np.int16)
            
            # Actualizamos suavemente el orbe con el sonido ambiente
            volumen = float(np.abs(audio_data).mean())
            interfaz.actualizar_volumen(volumen)
            
            oww_model.predict(audio_data)
            
            for mdl in oww_model.prediction_buffer.keys():
                if oww_model.prediction_buffer[mdl][-1] > 0.3:
                    print("¡Despierto! 🤖")
                    return True
    finally:
        mic_stream.stop_stream()
        mic_stream.close()

def grabar_audio_usuario(silencio_maximo=1.4, archivo_salida="comando.wav", umbral_volumen=105):
    inicializar_sistema()
    
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 16000
    CHUNK = 1024
    
    stream = abrir_microfono(rate=RATE, chunk=CHUNK)

    frames = []
    hablando = False
    frames_silencio = 0
    limite_silencio = int((RATE / CHUNK) * silencio_maximo)

    print("🔴 Escuchando tu orden... (haz silencio para terminar)")

    try:
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
            
            audio_data = np.frombuffer(data, dtype=np.int16)
            volumen = float(np.abs(audio_data).mean())
            
            # Enviamos el volumen de tu voz en tiempo real al orbe
            interfaz.actualizar_volumen(volumen)

            if volumen > umbral_volumen:
                hablando = True
                frames_silencio = 0
            else:
                if hablando:
                    frames_silencio += 1
                    if frames_silencio > limite_silencio:
                        print("✅ Fin de la orden detectado.")
                        break
    finally:
        stream.stop_stream()
        stream.close()
        interfaz.actualizar_volumen(0)

    with wave.open(archivo_salida, 'wb') as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(sistema_audio.get_sample_size(FORMAT))
        wf.setframerate(RATE)
        wf.writeframes(b''.join(frames))

    return archivo_salida
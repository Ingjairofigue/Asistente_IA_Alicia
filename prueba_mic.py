import pyaudio
import numpy as np
import wave
import pygame

p = pyaudio.PyAudio()
sample_size = p.get_sample_size(pyaudio.paInt16)

print("\n=== MICRÓFONOS DISPONIBLES ===")
for i in range(p.get_device_count()):
    info = p.get_device_info_by_index(i)
    if info['maxInputChannels'] > 0:
        api = p.get_host_api_info_by_index(info['hostApi'])['name']
        # Mostramos solo MME y DirectSound para evitar los duplicados internos de Windows que fallan a 16kHz
        if "MME" in api or "DirectSound" in api:
            print(f"Índice [{i}] -> {info['name']} ({api})")
print("===============================\n")

try:
    indice = int(input("Escribe el número de índice que quieres probar: "))
except ValueError:
    print("❌ Debes escribir un número válido.")
    p.terminate()
    exit()

RATE = 16000
CHUNK = 1024
SEGUNDOS = 4
ARCHIVO_PRUEBA = "test_mic.wav"

try:
    stream = p.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=RATE,
        input=True,
        input_device_index=indice,
        frames_per_buffer=CHUNK
    )
except Exception as e:
    print(f"\n❌ El índice [{indice}] no es compatible o está ocupado: {e}")
    print("💡 Prueba con otro número de la lista (generalmente los de MME funcionan mejor).")
    p.terminate()
    exit()

print(f"\n🎙️ PROBANDO ÍNDICE [{indice}] DURANTE {SEGUNDOS} SEGUNDOS...")
print("👉 Habla o dale golpecitos suaves al micrófono de tus audífonos:\n")

frames = []
volumenes = []

for _ in range(0, int(RATE / CHUNK * SEGUNDOS)):
    data = stream.read(CHUNK, exception_on_overflow=False)
    frames.append(data)
    audio_data = np.frombuffer(data, dtype=np.int16)
    volumen = int(np.abs(audio_data).mean())
    volumenes.append(volumen)
    
    barras = "█" * min(int(volumen / 15), 40)
    print(f"\rVolumen: {volumen:4d} | {barras:<40}", end="")

print("\n\n✅ Grabación terminada.")
stream.stop_stream()
stream.close()
p.terminate()

with wave.open(ARCHIVO_PRUEBA, 'wb') as wf:
    wf.setnchannels(1)
    wf.setsampwidth(sample_size)
    wf.setframerate(RATE)
    wf.writeframes(b''.join(frames))

promedio = int(np.mean(volumenes))
maximo = int(np.max(volumenes))
print(f"📊 Volumen en silencio/promedio: {promedio} | Pico al hablar: {maximo}")

if maximo < 40:
    print("⚠️ Casi no entró audio. Este índice parece estar mudo o no corresponde a tus audífonos.")
else:
    print("🔊 Reproduciendo lo que escuchó este micrófono...")
    pygame.mixer.init()
    pygame.mixer.music.load(ARCHIVO_PRUEBA)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        pygame.time.Clock().tick(10)
    pygame.mixer.music.unload()
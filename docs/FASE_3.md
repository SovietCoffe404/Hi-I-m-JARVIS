# Fase 3: voz

**Meta:** decir «Oye JARVIS», preguntar, escuchar la respuesta casi de inmediato y seguir hablando sin tocar el teclado.

## Orden de trabajo

### 3.0 Base de audio
Hoy el micrófono graba solo al pulsar el botón y la voz espera la respuesta completa.
- [ ] `audio/mic_stream.py`: una sola entrada de micrófono a 16 kHz que alimenta al dictado y a la palabra de activación
- [ ] `audio/voices/`: una interfaz común y un archivo por voz (Edge, sistema, Fish)
- [ ] Reproducción por frases: habla la primera mientras el modelo escribe las siguientes

**Listo cuando:** la voz actual empieza antes de que termine el texto y Esc la detiene al instante.

### 3.1 Fish Audio
- [ ] Clave API guardada en el llavero del sistema y selector de voz en Ajustes → Voz
- [ ] Audio por HTTP con `requests`, sin agregar otra librería
- [ ] Orden de respaldo: Fish → Edge → sistema, con un solo aviso
- [ ] Contador de uso, porque se cobra por bytes de texto (los acentos cuentan doble)
- [ ] Aviso de que el texto leído se envía a Fish Audio

**Listo cuando:** habla con Fish y, al quitar internet, sigue con la voz del sistema.

### 3.2 «Oye JARVIS»
- [ ] Detector local, apagado de fábrica, con indicador visible cuando escucha
- [ ] Prueba inicial con el modelo «hey jarvis» de openWakeWord
- [ ] Ajuste de sensibilidad y pausa durante el horario silencioso
- [ ] El audio previo a la activación no se guarda ni sale de la PC

**Riesgos:** ese modelo está entrenado solo en inglés, así que quizá no reconozca bien «Oye JARVIS». Su licencia es
CC BY-NC-SA 4.0 (no comercial). Si falla, se entrena uno propio en español o se confirma la frase con Whisper.

**Listo cuando:** acierta al menos 9 de 10 veces a 2 metros y se activa sola menos de una vez por hora con música o televisión.

### 3.3 Conversación continua
- [ ] Detectar cuándo terminas de hablar, sin pulsar nada
- [ ] Volver a escuchar unos segundos después de responder
- [ ] Interrumpirlo hablando, sin que se escuche a sí mismo (primero con audífonos, luego con bocinas)
- [ ] «Para» y «eso es todo» terminan la conversación
- [ ] Los permisos para escribir archivos o ejecutar comandos siguen siendo con clic

**Listo cuando:** se pueden hacer 5 preguntas seguidas solo con la voz.

### 3.4 Linux oficial
En una PC real con Mint 22, y Mint 21 si es posible:
- [ ] Instalación limpia y descarga de modelos
- [ ] Chat con y sin internet, permisos y archivos
- [ ] Micrófono, voces y «Oye JARVIS»
- [ ] Recordatorios que sobrevivan a un reinicio
- [ ] GPU con `--vulkan`

## Por decidir
- Qué voz de Fish Audio usar. Debe ser una de su biblioteca o una propia; no se clona a una persona sin su permiso.
- Modelo de Fish: el gratuito para empezar o uno de pago.

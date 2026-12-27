# Plan de JARVIS

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Aplicación base: chat, voz, herramientas | Hecha |
| 2 | JARVIS 2.0: motor integrado, contexto compartido, interfaz nueva, empaquetado | En cierre |
| **3** | **Voz natural, «Oye JARVIS» y conversación continua** ([detalle](FASE_3.md)) | **Sigue** |
| 2.1 | Barra flotante, ver la pantalla, tareas programadas y resumen del día, avisos, webs con vista previa | Después de la 3 |
| 4 | Reconocimiento facial (datos solo en la PC), visor 3D STL/STEP, simulaciones | Pendiente |
| Linux | Compatibilidad oficial con Mint y Ubuntu, con la aplicación de escritorio ya completa | Al cerrar la 4 |
| 5 | Servidor Linux, clientes de PC y teléfono, calendario y correo, llamadas, Echo, lentes, mesa holográfica | Pendiente |

## Para cerrar la Fase 2

- [ ] `build.bat` termina y `dist\JARVIS\JARVIS.exe` abre
- [ ] El `.exe` responde con internet y sin internet
- [ ] Micrófono y «Probar la voz» funcionan en el `.exe`
- [ ] El `.exe` abre en otra PC con Windows sin Python
- [ ] `.exe` comprimido y adjunto a la versión publicada

## Linux, al cerrar la Fase 4

Mientras tanto se conserva la versión experimental, sin mejoras nuevas. En una PC real con Mint:

- [ ] Instalación limpia y descarga de modelos
- [ ] Chat con y sin internet, permisos y archivos
- [ ] Micrófono, voces y palabra de activación
- [ ] Reconocimiento facial y visor 3D
- [ ] Recordatorios que sobrevivan a un reinicio
- [ ] GPU con `--vulkan`

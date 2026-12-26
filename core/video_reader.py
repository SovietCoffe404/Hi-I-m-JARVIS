"""Videos: se toman fotogramas repartidos y se unen en una sola imagen (hoja de contactos)
para que el modelo de visión los vea de una vez. Es mucho más rápido en CPU que analizar
cada fotograma por separado."""
import base64

FRAMES = 6
TILE_W = 480


def video_info(path: str) -> dict:
    import cv2
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("No pude abrir el video (formato no soportado o archivo dañado)")
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    cap.release()
    return {"frames": frames, "fps": fps, "seconds": (frames / fps) if fps else 0}


def contact_sheet(path: str, frames: int = FRAMES) -> dict:
    """Devuelve {'base64', 'mime', 'seconds', 'times'} con una cuadrícula de fotogramas."""
    import cv2

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("No pude abrir el video")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    if total <= 0:
        raise RuntimeError("El video no tiene fotogramas legibles")

    tiles, times = [], []
    for i in range(frames):
        index = int((i + 0.5) * total / frames)
        cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = cap.read()
        if not ok:
            continue
        h, w = frame.shape[:2]
        frame = cv2.resize(frame, (TILE_W, max(1, int(h * TILE_W / w))))
        seconds = index / fps
        label = f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"
        cv2.rectangle(frame, (0, 0), (92, 30), (0, 0, 0), -1)
        cv2.putText(frame, label, (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(frame)
        times.append(label)
    cap.release()
    if not tiles:
        raise RuntimeError("No pude leer fotogramas del video")

    height = min(t.shape[0] for t in tiles)
    tiles = [t[:height] for t in tiles]
    while len(tiles) % 3:
        tiles.append(tiles[-1] * 0)
    rows = [cv2.hconcat(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
    sheet = cv2.vconcat(rows)
    ok, buf = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("No pude preparar los fotogramas")
    return {
        "base64": base64.b64encode(buf.tobytes()).decode("ascii"),
        "mime": "image/jpeg",
        "seconds": total / fps,
        "times": times,
    }

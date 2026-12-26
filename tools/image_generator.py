import os
import re

from core.app_paths import user_folders

TURBO_MODELS = {"stabilityai/sd-turbo", "stabilityai/sdxl-turbo"}


class ImageGenerator:
    def __init__(self, model_id: str = "stabilityai/sd-turbo", cache_dir: str = None):
        self._pipe = None
        self.model_id = model_id
        self.cache_dir = cache_dir

    def configure(self, model_id: str, cache_dir: str):
        if model_id != self.model_id or cache_dir != self.cache_dir:
            self._pipe = None   # se recarga con el nuevo modelo la próxima vez
        self.model_id, self.cache_dir = model_id, cache_dir

    def _load(self):
        if self._pipe is None:
            import torch
            from diffusers import AutoPipelineForText2Image
            device = "cuda" if torch.cuda.is_available() else "cpu"
            dtype = torch.float16 if device == "cuda" else torch.float32
            self._pipe = AutoPipelineForText2Image.from_pretrained(
                self.model_id, torch_dtype=dtype, cache_dir=self.cache_dir).to(device)

    def generate(self, prompt: str, filename: str = None) -> dict:
        try:
            self._load()
            kwargs = {"num_inference_steps": 1, "guidance_scale": 0.0} if self.model_id in TURBO_MODELS else {}
            image = self._pipe(prompt, **kwargs).images[0]
            name = re.sub(r'[\\/:*?"<>|]', "_", filename or "jarvis_imagen.png")
            if not name.lower().endswith((".png", ".jpg", ".jpeg")):
                name += ".png"
            folder = os.path.join(user_folders()["pictures"], "JARVIS")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, name)
            image.save(path)
            return {"status": "ok", "path": path, "message": f"Imagen guardada en {path}"}
        except Exception as e:
            return {"status": "error", "message": f"{type(e).__name__}: {e}"}

import requests

class SmartHomeClient:
    def __init__(self, base_url: str, token: str):
        self.configure(base_url, token)

    def configure(self, base_url: str, token: str):
        self.base_url = (base_url or "").rstrip("/")
        self.token = token

    def control(self, entity: str, action: str) -> dict:
        if not self.base_url or not self.token:
            return {"status": "error", "message": "Home Assistant no configurado"}
        try:
            resp = requests.post(
                f"{self.base_url}/api/services/homeassistant/{action}",
                headers={"Authorization": f"Bearer {self.token}"},
                json={"entity_id": entity},
                timeout=5
            )
            return {"status": "ok" if resp.ok else "error", "message": resp.text}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_devices(self) -> dict:
        if not self.base_url or not self.token:
            return {"status": "error", "message": "Home Assistant no configurado"}
        try:
            resp = requests.get(
                f"{self.base_url}/api/states",
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=5
            )
            return {"status": "ok", "devices": [d["entity_id"] for d in resp.json()]}
        except Exception as e:
            return {"status": "error", "message": str(e)}

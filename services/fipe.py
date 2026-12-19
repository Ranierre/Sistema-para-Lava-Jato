import requests

BASE_URL = "https://parallelum.com.br/fipe/api/v1"
TIMEOUT_SEGUNDOS = 10  

def listar_marcas(tipo: str) -> list[dict]:
    """tipo deve ser 'carros ou 'motos'"""
    if tipo not in ("carros", "motos"):
        return []
    try:
        resp = requests.get(f"{BASE_URL}/{tipo}/marcas", timeout=TIMEOUT_SEGUNDOS)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return []

def listar_modelos(tipo: str, codigo_marca: str) -> list[dict]:
    if tipo not in ("carros", "motos"):
        return []
    try:
        resp = requests.get(f"{BASE_URL}/{tipo}/marcas/{codigo_marca}/modelos", timeout=TIMEOUT_SEGUNDOS)
        resp.raise_for_status()
        return resp.json().get("modelos", [])
    except requests.RequestException:
        return []
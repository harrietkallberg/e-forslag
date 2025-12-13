import requests
from src.helpers import status_num, to_ts, to_int

API_URL = "https://eforslag.goteborg.se/api/matterstatistic"

def fetch_goteborg(api_key: str):
    r = requests.get(API_URL, headers={"x-apikey": api_key}, timeout=10)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "Matter" in data:
        data = data["Matter"]
    return data
# flyer_api.py
# Wrapper for Flyer (obligatory OP subscriptions) - best-effort: call HTTP endpoint if FLYER_KEY set
import aiohttp
from config import FLYER_KEY
from typing import Tuple, List, Dict, Any
import logging

log = logging.getLogger("flyer_api")

async def get_flyer_tasks(user_id: int, language_code: str = "ru", limit: int = 5) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    Returns (ok, tasks_list).
    tasks_list - list of dict each containing at least {'links':[...], 'title':...}
    If FLYER_KEY not set -> return False, []
    """
    if not FLYER_KEY:
        return False, []
    try:
        url = "https://api.flyerexample.io/get_tasks"  # placeholder - adjust to real flyer URL
        payload = {"key": FLYER_KEY, "user_id": user_id, "language_code": language_code, "limit": limit}
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=10) as resp:
                data = await resp.json()
                # Expect data['result'] or similar. Adapt as needed.
                if not data:
                    return False, []
                if "result" in data and data["result"]:
                    return True, data["result"]
                return False, []
    except Exception as e:
        log.exception("Flyer request failed")
        return False, []
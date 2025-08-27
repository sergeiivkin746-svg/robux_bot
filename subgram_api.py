# subgram_api.py
import aiohttp
import logging
from typing import List, Dict, Any
from config import SUBGRAM_API_KEY

log = logging.getLogger("subgram_api")

async def check_subscriptions(user_id: int, links: List[str]) -> Dict[str, Any]:
    """
    Проверка подписок через SubGram.
    Возвращает dict с полем 'status' и (опционально) 'additional' -> 'sponsors'
    If no SUBGRAM_API_KEY -> return {'status':'error'}
    """
    if not SUBGRAM_API_KEY:
        return {"status": "error", "message": "No SUBGRAM API key configured."}
    url = "https://api.subgram.ru/get-user-subscriptions"
    headers = {"Auth": SUBGRAM_API_KEY, "Content-Type": "application/json"}
    payload = {"user_id": str(user_id), "links": links}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=12) as resp:
                return await resp.json()
    except Exception:
        log.exception("SubGram API call failed")
        return {"status": "error", "message": "SubGram call failed."}

async def request_newtask(user_id: int, chat_id: int, max_op: int = 3) -> Dict[str, Any]:
    """
    Request newtask (op) from SubGram (if available)
    """
    if not SUBGRAM_API_KEY:
        return {"status": "error", "message": "No SUBGRAM API key"}
    url = "https://api.subgram.ru/request-op/"
    headers = {"Auth": SUBGRAM_API_KEY, "Content-Type": "application/json"}
    payload = {"UserId": str(user_id), "ChatId": str(chat_id), "MaxOP": max_op, "action": "newtask"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=12) as resp:
                return await resp.json()
    except Exception:
        log.exception("SubGram request failed")
        return {"status": "error", "message": "request failed"}
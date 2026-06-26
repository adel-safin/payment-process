import asyncio
import logging

import httpx

log = logging.getLogger("webhook")

# 3 попытки с экспоненциальной задержкой: 1с, 2с, 4с
MAX_RETRIES = 3


async def send_webhook(url: str, payload: dict) -> bool:
    """Шлём webhook, повторяя при ошибке. True — если доставили."""
    delay = 1.0
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, json=payload)
            response.raise_for_status()
            log.info("webhook delivered to %s (attempt %s)", url, attempt)
            return True
        except Exception as exc:
            log.warning("webhook attempt %s/%s to %s failed: %s", attempt, MAX_RETRIES, url, exc)
            if attempt < MAX_RETRIES:
                await asyncio.sleep(delay)
                delay *= 2

    log.error("webhook to %s failed after %s attempts", url, MAX_RETRIES)
    return False

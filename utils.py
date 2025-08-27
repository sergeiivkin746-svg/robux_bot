# utils.py
import time
import math
from typing import Tuple
from config import MIN_WITHDRAW

def ice_to_rub(ice_amount: float) -> int:
    # 1 лед = 0.7 руб (по заданию) -> баланс в рублях
    return math.floor(ice_amount * 0.7)

def rub_to_internal_ice(rub_amount: float) -> int:
    # формула: цена = ceil(rub / 0.7)
    return math.ceil(rub_amount / 0.7)

def now_ts() -> int:
    return int(time.time())
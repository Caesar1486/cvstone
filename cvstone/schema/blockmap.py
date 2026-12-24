"""方块名 → 旧版数字 ID 的映射（来源：minecraft-data 1.16.201 blocks）。"""
from .legacy_ids import NAME_TO_ID


def legacy_id(name: str) -> int:
    key = name.split(":")[-1]
    value = NAME_TO_ID.get(key, 1)
    return value if 0 <= value <= 255 else 1

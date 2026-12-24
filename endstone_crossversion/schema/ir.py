"""跨版本统一中间格式（IR）：所有版本先解到这里，再编码到目标版本。"""
from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class Block:
    name: str            # 规范名，如 spruce_wooden_planks
    states: dict = field(default_factory=dict)


@dataclass
class Item:
    name: str            # 规范物品名
    count: int = 1
    damage: int = 0
    nbt: Optional[bytes] = None


@dataclass
class CommandParam:
    name: str
    type: str            # int/float/string/bool/target/enum...
    optional: bool = False
    enum_values: List[str] = field(default_factory=list)


@dataclass
class Command:
    name: str
    description: str = ""
    permission: int = 0
    params: List[CommandParam] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)


@dataclass
class EntitySnapshot:
    runtime_id: int
    type_name: str
    position: tuple
    rotation: tuple = (0.0, 0.0)
    metadata: dict = field(default_factory=dict)


IR_TYPES = (Block, Item, Command, CommandParam, EntitySnapshot)

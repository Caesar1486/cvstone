"""跨版本方块名归一：所有版本的名字 + meta 统一映射到同一个规范键。"""

# 扁平旧名 -> 规范名
FLAT = {
    "grass": "grass_block",
    "stonebrick": "stone_bricks",
    "stonebrick_mossy": "mossy_stone_bricks",
    "stonebrick_cracked": "cracked_stone_bricks",
    "hardened_clay": "terracotta",
    "stained_hardened_clay": "colored_terracotta",
    "planks": "wooden_planks",
    "log": "wood_log",
    "log2": "wood_log",
    "leaves": "wood_leaves",
    "leaves2": "wood_leaves",
    "wool": "colored_wool",
    "carpet": "colored_carpet",
    "concrete": "colored_concrete",
    "concrete_powder": "colored_concrete_powder",
    "stained_glass": "colored_glass",
    "stained_glass_pane": "colored_glass_pane",
    "double_wooden_slab": "wooden_slab",
    "wooden_slab": "wooden_slab",
    "monster_egg": "infested_block",
    "red_flower": "flower",
    "yellow_flower": "dandelion",
}

# 旧版 meta 值 -> 变体后缀（统一顺序）
META_VARIANTS = {
    "wooden_planks": ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"],
    "wood_log": ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"],
    "wood_leaves": ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"],
    "colored_wool": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                     "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
    "colored_carpet": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                       "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
    "colored_concrete": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                         "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
    "colored_concrete_powder": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                                "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
    "colored_glass": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                      "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
    "colored_glass_pane": ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
                           "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"],
}


def to_canonical(name: str, meta: int = 0) -> str:
    key = name.split(":")[-1]
    key = FLAT.get(key, key)
    variants = META_VARIANTS.get(key)
    if variants and 0 <= meta < len(variants):
        return f"{variants[meta]}_{key.split('_', 1)[-1] if key.startswith('colored_') else key}"
    return key


def from_canonical(canon: str):
    """规范名 -> (基础名, meta)，供旧版使用。"""
    for base, variants in META_VARIANTS.items():
        for i, v in enumerate(variants):
            suffix = base.split("_", 1)[-1] if base.startswith("colored_") else base
            if canon == f"{v}_{suffix}":
                return base, i
    for old, canon_name in FLAT.items():
        if canon_name == canon:
            return old, 0
    return canon, 0

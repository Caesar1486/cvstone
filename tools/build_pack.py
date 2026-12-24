"""生成内置资源包骨架：按客户端版本分档写 manifest，并打包成 .mcpack。"""
import json, os, sys, uuid, zipfile

TIERS = [
    ("legacy", "1.12.0", [1, 0, 0], 4),    # 1.12-1.12.x
    ("mid", "1.16.0", [1, 0, 0], 6),       # 1.13-1.16
    ("modern", "1.16.100", [1, 16, 100], 8),  # 1.16.100+
]

HEADER = {"name": "crossversion-pack", "description": "跨版本兼容资源包", "uuid": None, "version": [1, 0, 0]}


def make_manifest(tier, min_engine, fmt):
    h = dict(HEADER)
    h["uuid"] = str(uuid.uuid5(uuid.NAMESPACE_DNS, "crossversion-" + tier))
    return {
        "format_version": fmt,
        "header": h,
        "modules": [{"type": "resources", "uuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, "crossversion-mod-" + tier)),
                     "version": [1, 0, 0]}],
        "metadata": {"min_engine_version": min_engine},
    }


def build(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    made = []
    for tier, engine, _ver, fmt in TIERS:
        d = os.path.join(out_dir, tier)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(make_manifest(tier, engine, fmt), f, ensure_ascii=False, indent=2)
        pack = os.path.join(out_dir, f"crossversion-{tier}.mcpack")
        with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(d):
                for fn in files:
                    p = os.path.join(root, fn)
                    z.write(p, os.path.relpath(p, d))
        made.append(pack)
    return made


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "build/packs"
    for p in build(out):
        print("生成", p, os.path.getsize(p), "字节")

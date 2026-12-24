"""从客户端资源包里提取方块/实体贴图，重组进插件内置资源包。

用法: python tools/extract_textures.py <资源包根目录> <输出目录>
资源包根目录下应有 textures/blocks/*.png 与 textures/entity/*.png
"""
import os, shutil, sys

BLOCK_PATH = "textures/blocks"
ENTITY_PATH = "textures/entity"


def collect(root, sub, out):
    src = os.path.join(root, sub)
    if not os.path.isdir(src):
        return 0
    n = 0
    for dirpath, _, files in os.walk(src):
        for f in files:
            if not f.lower().endswith(".png"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, f), src)
            dst = os.path.join(out, os.path.basename(sub), rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.exists(dst):
                shutil.copy2(os.path.join(dirpath, f), dst)
                n += 1
    return n


def main():
    if len(sys.argv) < 3:
        print("用法: extract_textures.py <资源包根目录> <输出目录>")
        return
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    nb = collect(root, BLOCK_PATH, out)
    ne = collect(root, ENTITY_PATH, out)
    print(f"方块贴图 {nb} 张，实体贴图 {ne} 张，输出到 {out}")


if __name__ == "__main__":
    main()

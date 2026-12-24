"""把内置资源包按档位复制到服务端 resource_packs 目录。"""
import os, shutil

PACK_DIR = os.path.join(os.path.dirname(__file__), "packs")


def install(server_root: str):
    """把 packs/ 下的 .mcpack 复制到 <server>/resource_packs，返回已就绪的包名列表。"""
    dst = os.path.join(server_root, "resource_packs")
    os.makedirs(dst, exist_ok=True)
    done = []
    if not os.path.isdir(PACK_DIR):
        return done
    for name in sorted(os.listdir(PACK_DIR)):
        if not name.endswith(".mcpack"):
            continue
        target = os.path.join(dst, name[:-7] if name.endswith(".mcpack") else name)
        if os.path.exists(target) and os.path.getsize(os.path.join(PACK_DIR, name)) == 0:
            continue
        shutil.copy2(os.path.join(PACK_DIR, name), target + ".mcpack")
        done.append(name)
    return done

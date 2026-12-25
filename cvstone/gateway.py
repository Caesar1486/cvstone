"""插件内置网关：启用时自动在 listen_port 拉起 crossversion-raknet-gateway。

网关源码来自 https://github.com/Caesar1486/crossversion-raknet-gateway 的 Release。
首次启用会下载 zip 并 npm install 到 plugins/cvstone/gateway/，之后直接复用。
本机没有 Node.js 时只记一条日志，旧客户端仍需手动启动网关。
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

GATEWAY_REPO = "Caesar1486/crossversion-raknet-gateway"
ZIP_NAME = "crossversion-raknet-gateway-{version}.zip"
ZIP_URL = "https://github.com/" + GATEWAY_REPO + "/releases/download/{release}/{zip_name}"


def port_in_use(port: int, host: str = "0.0.0.0") -> bool:
    """网关占的是 UDP 端口（RakNet），绑不上就说明有人在用。"""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.bind((host, port))
        return False
    except OSError:
        return True
    finally:
        probe.close()


def find_node() -> str | None:
    """找 Node.js。PATH 里没有时再看几个常见安装位置（有的启动器会改写 PATH）。"""
    node = shutil.which("node")
    if node:
        return node
    env_node = os.environ.get("CVSTONE_NODE", "").strip()
    if env_node and Path(env_node).exists():
        return env_node
    home = Path.home()
    found: list[str] = []
    for pattern in (
        "/usr/local/bin/node",
        "/usr/bin/node",
        "/opt/homebrew/bin/node",
        "/opt/nodejs/*/bin/node",
        str(home / ".nvm/versions/node/*/bin/node"),
        str(home / ".volta/bin/node"),
        str(home / ".local/bin/node"),
        "C:/Program Files/nodejs/node.exe",
        "C:/Program Files (x86)/nodejs/node.exe",
    ):
        found.extend(glob.glob(pattern))
    return sorted(found)[-1] if found else None


def find_npm(node: str) -> str | None:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm:
        return npm
    for name in ("npm", "npm.cmd"):
        cand = Path(node).with_name(name)
        if cand.exists():
            return str(cand)
    return None


def gateway_env(node: str) -> dict[str, str]:
    """给 npm / 网关进程的环境变量。有的启动器把 PATH 改得只剩 Python 路径，这里补回 Node 目录和系统目录。"""
    env = os.environ.copy()
    extra = str(Path(node).parent)
    if os.name == "nt":
        extra += os.pathsep + os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    else:
        extra += os.pathsep + "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    seen: set[str] = set()
    parts: list[str] = []
    for part in (extra + os.pathsep + env.get("PATH", "")).split(os.pathsep):
        if part and part not in seen:
            seen.add(part)
            parts.append(part)
    env["PATH"] = os.pathsep.join(parts)
    return env


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    """解压前逐条检查，条目跑出目标目录就拒绝整包。"""
    root = dest.resolve()
    for name in zf.namelist():
        target = (root / name).resolve()
        if target != root and root not in target.parents:
            raise RuntimeError(f"网关压缩包里有越界路径：{name}")
    zf.extractall(root)


class GatewayLauncher:
    def __init__(self, data_folder: Path, log, upstream_port: int, cfg) -> None:
        self.data_folder = Path(data_folder)
        self.gateway_dir = self.data_folder / "gateway"
        self.log = log
        self.upstream_port = upstream_port
        self.cfg = cfg
        self.proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ public
    def start_async(self) -> None:
        self._thread = threading.Thread(target=self._start, name="cvstone-gateway", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        self.proc = None
        self.log(f"网关已停止 (pid={proc.pid})")

    # ------------------------------------------------------------------ worker
    def _start(self) -> None:
        listen_port = self.cfg.gateway_listen_port
        if port_in_use(listen_port):
            self.log(f"127.0.0.1:{listen_port} 已有服务在监听，不再拉起网关")
            return
        node = find_node()
        if not node:
            self.log("未找到 Node.js（需要 22+），跳过内置网关；旧客户端需手动启动 crossversion-raknet-gateway")
            return
        npm = find_npm(node)
        try:
            self._ensure_files()
            if not self._ensure_deps(node, npm):
                return
            self._write_config()
            self._spawn(node)
        except Exception as exc:
            self.log(f"网关启动失败 {type(exc).__name__}: {exc}")

    def _ensure_files(self) -> None:
        if (self.gateway_dir / "proxy.js").exists():
            return
        release = self.cfg.gateway_release
        url = ZIP_URL.format(release=release, zip_name=ZIP_NAME.format(version=release.lstrip("v")))
        self.log(f"正在下载网关 {release}: {url}")
        tmp = Path(tempfile.mkdtemp(prefix="xvgw-"))
        zip_path = tmp / "gateway.zip"
        with urllib.request.urlopen(url, timeout=60) as resp:
            zip_path.write_bytes(resp.read())
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract(zf, tmp / "x")
        src = None
        for candidate in (tmp / "x").rglob("proxy.js"):
            src = candidate.parent
            break
        if src is None:
            raise RuntimeError("下载的 zip 里没有 proxy.js")
        self.gateway_dir.mkdir(parents=True, exist_ok=True)
        for item in src.iterdir():
            dest = self.gateway_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)
        shutil.rmtree(tmp, ignore_errors=True)
        self.log(f"网关源码已解压到 {self.gateway_dir}")

    def _ensure_deps(self, node: str, npm: str | None) -> bool:
        if (self.gateway_dir / "node_modules" / "bedrock-protocol" / "index.js").exists():
            return True
        if not npm:
            self.log(f"找到 node ({node}) 但没有 npm，无法安装网关依赖")
            return False
        env = gateway_env(node)
        self.log("正在安装网关依赖（npm install，首次约 1–2 分钟）")
        done = subprocess.run(
            [npm, "install", "--no-audit", "--no-fund"],
            cwd=str(self.gateway_dir), env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=600,
        )
        if done.returncode != 0:
            tail = (done.stderr or done.stdout or "").strip().splitlines()[-5:]
            self.log("npm install 失败: " + " | ".join(tail))
            return False
        return (self.gateway_dir / "node_modules" / "bedrock-protocol" / "index.js").exists()

    def _write_config(self) -> None:
        port = self.cfg.gateway_upstream_port or self.upstream_port
        config = {
            "gateway_enabled": True,
            "mode": "bedrock_relay",
            "listen_host": "0.0.0.0",
            "listen_port": self.cfg.gateway_listen_port,
            "upstream_host": "127.0.0.1",
            "upstream_port": port,
            "downstream_version": "1.16.201",
            "upstream_version": "1.26.60",
            "login_protocol": 422,
            "auto_restart": False,
            "log_file": "connections.log",
            "verbose": False,
            "packet_log": False,
        }
        (self.gateway_dir / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    def _spawn(self, node: str) -> None:
        out_path = self.gateway_dir / "gateway.out"
        out = open(out_path, "a", encoding="utf-8")
        kwargs: dict = {
            "cwd": str(self.gateway_dir), "stdout": out, "stderr": subprocess.STDOUT,
            "env": gateway_env(node),
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            kwargs["start_new_session"] = True
        self.proc = subprocess.Popen([node, "proxy.js"], **kwargs)
        out.close()
        time.sleep(1.0)
        if self.proc.poll() is None:
            self.log(
                f"网关已启动 pid={self.proc.pid}：旧客户端连 {self.cfg.gateway_listen_port}，"
                f"上游 {self.upstream_port}"
            )
        else:
            tail = ""
            try:
                tail = " | ".join(out_path.read_text(encoding="utf-8", errors="ignore").strip().splitlines()[-4:])
            except OSError:
                pass
            self.log(f"网关退出 code={self.proc.returncode}: {tail}")
            self.proc = None
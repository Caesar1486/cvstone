"""config.toml 的读写。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

DEFAULT_TEMPLATE = """# CrossVersion 配置文件
# mode: translate = 实际翻译包；monitor = 只统计不改包
[general]
enabled = true
mode = "translate"
# 低于该协议的客户端不做处理；超出支持区间直接原样放行
min_protocol = 291
max_protocol = 2259

[behavior]
# 收包翻译失败时：true = 原样放行（更宽容），false = 丢弃
passthrough_on_error = true
# 发包无法翻译时丢弃（老客户端不认识的新包必须丢）
drop_unsupported = true

[log]
# 每个（协议, 包）只提示一次，避免刷屏
log_unknown = true

[gateway]
# 独立 RakNet 网关的会话元数据地址；留空 = 不使用网关。
# 网关在 127.0.0.1:19135 提供 /session?port=<上游本地端口>
meta_url = ""
"""


@dataclass
class Config:
    enabled: bool = True
    mode: str = "translate"
    min_protocol: int = 291
    max_protocol: int = 2259
    passthrough_on_error: bool = True
    drop_unsupported: bool = True
    log_unknown: bool = True
    gateway_meta_url: str = ""

    @classmethod
    def load(cls, path: Path) -> "Config":
        cfg = cls()
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(DEFAULT_TEMPLATE, encoding="utf-8")
            return cfg
        data = _read_toml(path)
        general = data.get("general", {})
        behavior = data.get("behavior", {})
        log = data.get("log", {})
        cfg.enabled = bool(general.get("enabled", cfg.enabled))
        cfg.mode = str(general.get("mode", cfg.mode)).lower()
        cfg.min_protocol = int(general.get("min_protocol", cfg.min_protocol))
        cfg.max_protocol = int(general.get("max_protocol", cfg.max_protocol))
        cfg.passthrough_on_error = bool(behavior.get("passthrough_on_error", True))
        cfg.drop_unsupported = bool(behavior.get("drop_unsupported", True))
        cfg.log_unknown = bool(log.get("log_unknown", True))
        cfg.gateway_meta_url = str(data.get("gateway", {}).get("meta_url", "")).strip()
        return cfg

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            DEFAULT_TEMPLATE.replace('mode = "translate"', f'mode = "{self.mode}"'),
            encoding="utf-8",
        )


def _read_toml(path: Path) -> dict:
    if tomllib is not None:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    # 兜底：极简 key = value 解析
    data: dict[str, dict] = {}
    section = "general"
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            data.setdefault(section, {})
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            value = value.strip().strip('"')
            if value in {"true", "false"}:
                parsed: object = value == "true"
            else:
                try:
                    parsed = int(value)
                except ValueError:
                    parsed = value
            data.setdefault(section, {})[key.strip()] = parsed
    return data

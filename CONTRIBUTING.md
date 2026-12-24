# 贡献指南

## 提交前必须做到

两条都要能复现，缺一条不算完成。

**1. 回归测试全绿**

```bash
python tests/test_registry.py
```

最后一行形如 `ok=642 bad=0 skipped=43`。**bad 必须为 0**，`ok` 数不得少于改动前；`skipped` 是还没有样本的包，只许减不许增。

**2. 动到 1.16 路径的提交，贴日志**

改到 `schema/packets.py` 的 419/422 分支、`translator.py`、`plugin.py` 的 dig / 地形逻辑时，必须用一台 1.16.201 客户端经网关（`19140`）进服复测，并在提交信息里贴出：

- 网关 / 服务端日志里对应的 `[dig]`、`[session]` 或 `[login]` 行；
- `1.26 直连 19132` 的回归结果（`start_game=true spawn=true chunks=390`）。

拿不到 1.16 环境时，至少在 PR 里写明「未真机验证」，不要写「已通过」。

## 约定

- 一个提交只做一件事，标题写清楚改了什么（`fix: 挖掘坐标 y-64 重复扣减`）。不要写「优化」「完善」这类无法验证的措辞。
- 每个包一个 `decode(r, ver)` / `encode(w, obj, ver)` 函数，版本差异写成 `ver >= <协议号>` 分支；协议号只增不改，包 ID 全局一致。
- 改协议结构时先改 `schema/packets.py` 的 REGISTRY，再在 `tests/test_registry.py` 的 `SAMPLES` 里补一行样本。
- 文档里的数字（`ok=642`、区块 390 个、2662 字节）要跟实际输出一致，改了代码就同步改文档。
- 别提交 `__pycache__/`、`dist/`、`build/` 与运行期日志（`.gitignore` 已覆盖）。

## 目录

| 路径 | 职责 |
| --- | --- |
| `endstone_crossversion/plugin.py` | Endstone 入口：事件钩子、会话记录、dig、命令 |
| `endstone_crossversion/translator.py` | 按 `(src, dst, 包名)` 调度翻译 |
| `endstone_crossversion/schema/packets.py` | 所有包的 decode / encode 与 REGISTRY |
| `endstone_crossversion/codec.py` | 服务端 2225 schema（含登录包、网关 AuthInput） |
| `endstone_crossversion/gateway.py` | 内置网关：下载 Release、npm install、拉起 / 停止 |
| `endstone_crossversion/blocks.py` | 运行时方块表：rid → name / state116 |
| `endstone_crossversion/terrain.py` | 用 BDS 真实方块数据生成 1.16 v8 区块 |
| `endstone_crossversion/schema/levelchunk.py` | v8 ↔ v1 子区块格式转换 |
| `endstone_crossversion/config.py` | `config.toml` 读写 |
| `tests/test_registry.py` | 包级 encode→decode→encode 字节一致性 |
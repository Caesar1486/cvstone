# 测试记录

所有结果出自本机实际运行，不是推演。模拟客户端是 Node 的 bedrock-protocol 3.59（1.16.201）；服务端是 Endstone 自带的 Linux BDS。

## 2026-12-25 · CVStone 1.2.0 / Endstone 0.11.16 / BDS 1.26.65

| 项目 | 结果 |
| --- | --- |
| 插件加载 | `[cvstone] CVStone 已启用：服务端 26.65（协议 2225 / 翻译目标 2225），支持 291–2259，模式 translate` |
| 方块表 | `rids=1512 named=1480 legacy_known=692 stone_fallback=820` |
| 内置网关（空目录，v1.1.2） | PATH 里没有 node，从 `/opt/nodejs/22/bin/node` 找到 → 下载 v1.1.2 → `npm install`（250 包，约 2 分钟）→ `网关已启动 pid=5626：旧客户端连 19140，上游 19132` |
| 1.16.201 经 19140 | `start_game`，spawn (-90,127,32)；`start_break (-90,62,32)` → `[dig] 破坏 minecraft:grass_block @(-90,62,32)` → 客户端收到 `UpdateBlock` + `AddItemEntity` |
| `tests/test_registry.py`（Python 3.12 / 3.13 / 3.14） | 三次都是 `ok=642 bad=0 skipped=43` |

## 2026-12-25 · CVStone 1.2.0 / Endstone 0.11.18 / BDS 1.26.71

| 项目 | 结果 |
| --- | --- |
| 插件加载 | `[cvstone] CVStone 已启用：服务端 26.71（协议 2259 / 翻译目标 2259），支持 291–2259，模式 translate` |
| 方块表 | `rids=1507 named=1507 legacy_known=675 stone_fallback=832` |
| 1.16.201 经网关 19140 | 连不上：网关连 19132 走 RakNet，BDS 1.26.71 的 19132 只有 HTTP 信令（NetherNet），收发超时 |

## 2026-12-24 · CVStone 1.1.1 / Endstone 0.11.16 / BDS 1.26.65

| 项目 | 结果 |
| --- | --- |
| 1.16.201 经网关 19140（模拟客户端） | `start_game=true spawn=true chunks=390`，区块平均 2662 字节，首块 1439 |
| 1.26.60 直连 19132 | `start_game=true spawn=true chunks=390` |
| 1.16 挖掘（经网关，模拟） | `start_break (-24,71,-68)` → `[dig] start (-24, 71, -68) face=0` → `[dig] 破坏 minecraft:grass_block @(-24,71,-68) 60 tick` → 客户端收到 `UpdateBlock` / `AddItemEntity` |
| 网关 auth 位置 | 最近 350 条 auth 日志 `pos.y` 稳定 74.62 |
| 内置网关（空目录，v1.1.1） | 下载 → `npm install` → 19140 监听，耗时 43 秒；停止后端口释放 |
| 真机 1.16.201 | 未做 |
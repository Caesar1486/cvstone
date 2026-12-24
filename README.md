# Endstone CrossVersion

![1.16.201 客户端经网关进服后的出生点地形](preview/spawn_topview.png)

让 **1.16.201（协议 422）** 的旧客户端进到 **BDS 1.26.65（协议 2225）** 的 Endstone 服务器里：登录、资源包协商、真实地形、文字 / 玩家 / 实体、经网关的挖掘链路都已打通。服务端保持最新协议，1.26 客户端照旧直连 19132，不受影响。

## English

**Endstone CrossVersion — a protocol translation plugin for Endstone that lets Bedrock 1.16.201 (protocol 422) clients join a 1.26.65 (protocol 2225) BDS server.**

The plugin rewrites old-client packets into the server's protocol and back: login, StartGame 419, resource pack negotiation, real terrain (v8 sub-chunks rebuilt from the live world), text / player / entity packets, and the digging path via the RakNet gateway. 1.26 clients keep connecting to 19132 directly and are never touched.

Packet codecs are pure Python (`schema/packets.py`), branched by `ver >= <protocol>`; no native `bedrock_protocol` objects on the translation path. Wire layout: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Why things are the way they are: [docs/DECISIONS.md](docs/DECISIONS.md).

[![Build Check](https://github.com/Caesar1486/endstone-crossversion/actions/workflows/ci.yml/badge.svg)](https://github.com/Caesar1486/endstone-crossversion/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Caesar1486/endstone-crossversion)](https://github.com/Caesar1486/endstone-crossversion/releases)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Endstone](https://img.shields.io/badge/Endstone-0.11.16-lightgrey.svg)
![BDS](https://img.shields.io/badge/BDS-1.26.65%20%2F%20protocol%202225-lightgrey.svg)

## 支持版本

| 客户端版本 | 协议 | 状态 |
| --- | --- | --- |
| 1.26.65 | 2225 | 服务端原生，直连 19132，无需翻译 |
| 1.21.20 – 1.26.70 | 712 – 2259 | 框架与大部分包已覆盖，按需补包 |
| **1.16.201** | **422** | **登录 / StartGame 419 / 资源包 / 真实地形 v8 / Text / AddPlayer / SetEntityData / Disconnect / 经网关挖掘 —— 已接入** |
| 1.16.100 | 419 | 与 422 共用 StartGame 419，已接入 |
| 1.13.0 | 388 | 已搁置 |
| 1.12.0 | 361 | 已搁置（只保留既有代码，不再投入） |
| 1.7.0 – 1.11.0 | 291 – 360 | 已搁置 |

协议号只增不改，插件按 `min_protocol` / `max_protocol` 决定接管范围；不在范围内的客户端原样放行。

## 工作方式

```
1.16.201 客户端 ──19140──> crossversion-raknet-gateway ──19132──> BDS 1.26.65 + Endstone + 本插件
1.26 客户端 ─────────────────────── 19132 ──────────────────────> 同上（直连，不翻译）
```

- **网关**负责 RakNet 10 ↔ 11、把 1.16 的 `player_action` 合成 1.26 的 `PlayerAuthInput`、把 Login 的协议号写成 422；
  仓库：[crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway)。
- **本插件**负责所有游戏包在 422 ⇄ 2225 之间的翻译、地形重编码和 dig 的落方块。

## 安装

需要 **Python 3.12** 与对应的 Endstone：

| Endstone | 对应 BDS | 协议 |
| --- | --- | --- |
| **0.11.16** | **1.26.65** | **2225（本插件按这个版本测的）** |
| 0.11.17 | 1.26.70 | 2259 |
| 0.11.18 | 1.26.71 | 2259 |

另需 `bedrock-protocol==0.5.1`（EndstoneMC 的 Python 协议库；endstone 不会帮你装，wheel 的依赖里写了它）。

```bash
python3.12 -m venv ~/esproj/.venv
source ~/esproj/.venv/bin/activate
pip install endstone==0.11.16 bedrock-protocol==0.5.1

# 从 Releases 下载 wheel（或自行构建，见下文）
# wheel 已声明 bedrock-protocol 依赖，重复安装会覆盖旧版
pip install --force-reinstall endstone_crossversion-1.0.19-py3-none-any.whl

# 第一次启动会把 BDS 1.26.65 下载到 ~/server（加 -y 免确认）
endstone -s ~/server
```

启动日志出现下面这行就装好了：

```
[crossversion] CrossVersion 已启用：服务端 26.65（协议 2225 / 翻译目标 2225），支持 291–2259，模式 translate
```

插件通过 `[project.entry-points."endstone"]` 自动注册，不需要手动改 `plugin.json`。
让 1.16.201 进服还需要上面那个网关（19140 → 19132），单独装、单独跑，见网关仓库。

验证时 `~/server/server.properties` 用的取值（1.16 链路按这套值测的）：

```properties
server-port=19132
online-mode=false
compression-threshold=1
server-authoritative-movement-strict=false
player-position-acceptance-threshold=0.5
```

## 配置

首次启动会在 `plugins/crossversion/config.toml` 生成默认配置（也可复制仓库根目录的 `config.example.toml`）。

```toml
[general]
enabled = true
mode = "translate"       # translate = 实际翻译；monitor = 只统计不改包
min_protocol = 291      # 低于此协议不接管
max_protocol = 2259     # 高于此协议原样放行

[behavior]
passthrough_on_error = true   # 收包翻译失败时放行（老客户端建议 true）
drop_unsupported = true       # 发不出去的包丢弃，避免旧客户端读到新结构

[log]
log_unknown = true            # 每个（协议, 包）只提示一次
```

改完执行 `/xv reload`，或重启服务端。

## 命令

| 命令 | 作用 |
| --- | --- |
| `/xv` / `/xv stats` | 查看收发、翻译、丢弃统计 |
| `/xv on` | 切到 translate 模式 |
| `/xv off` | 切到 monitor 模式（只统计） |
| `/xv reload` | 重载 `config.toml` |
| `/xv probe` | 强制加载出生点区块并采样方块表（调试用） |

## 运行期文件

都在 `plugins/crossversion/` 下：

- `block_cache.json`：运行时方块 ID → 名字 / 状态缓存，首次进服后自动累积。
- `traffic.log`：按包记录收发与动作（最多 600 行）。
- `unknown_packets.log`：旧客户端收到但插件没有 schema 的包 ID，`协议<TAB>包ID`。

## 1.16 地形

1.16.201 的世界高度是 0–255，BDS 26.65 是 -64–319。插件把每列 BDS 方块映射到 `y + 64`：
从服务端读该列最高固体方块及其下 8 格真实方块，重编码成 1.16 的 v8 子区块；更深处补石头，
避免玩家掉进空气。区块索引按 v8 的 32 位字内打包（不是连续位流）。

这不是占位空气，也不是随机造地形：草、沙、水、石头、深板岩等都来自服务端当前世界。
只有转换失败或调色板出现 1.16 不认识的 state 时才回退到全空气占位块。

## 1.16 包覆盖

面向 422 客户端补齐以下下行包，不再静默丢弃：

- `TextPacket(9)`：1.26 的 `needs_translation / category / type / … / filtered_message` 与 1.16 的 `type / needs_translation / …` 双向转换；聊天、系统提示、加入 / 离开消息可显示。
- `AddPlayerPacket(12)`：解析 1.26 的 `ItemV4`、`EntityProperties`、`AbilityLayers`、`Links`、`PassengerOfBlockData`，重新编码 1.16 的 AddPlayer；其他玩家可见。
- `SetEntityDataPacket(39)`：支持 1.26 的 `legacy_type`、`EntityProperties` 与 `tick`；实体状态、血量、名字可更新。
- `DisconnectPacket(5)`：1.26 的 `reason / hide / message / filtered_message` 转成 1.16 的 `hide / message`；服务端踢人时客户端能看到原因。

## 已知限制

- 1.16 客户端不能直接把 `PlayerAction` 发给 BDS（1.26 的输入校验会以 `kicked_for_exploit(56)` 断开）。必须经网关 19140 → 19132，由网关把 `PlayerAction` 合成为 `PlayerAuthInput`；插件收到带 `block_action` 的 `PlayerAuthInput` 后校验距离（> 6 格拒绝），由翻译层执行破坏并生成掉落物。1.26 直连不走这条路径。
- 没有真实光照数据：旧版区块天空光填 15、方块光填 0。
- 实体、物品栏、命令表等包仍在补齐；未实现的旧客户端下行包会丢弃，不会把 2225 结构塞给客户端。
- 1.16.201 及更早客户端是 RakNet 10，BDS 1.26 是 RakNet 11，传输层的转接由网关负责。
- 只做服务端翻译，不修改客户端、不绕过正版验证。
- **真机 1.16.201 的完整验收（挖方块、捡掉落物、走动不卡）尚未做**：下面的实测记录来自 bedrock-protocol 3.59 模拟客户端，真机结果出来后更新这里。

## 从源码构建

```bash
pip wheel . --no-deps -w dist
# 产物：dist/endstone_crossversion-1.0.19-py3-none-any.whl
```

## 回归测试

```bash
python tests/test_registry.py
```

对 `REGISTRY` 里每个包在 17 个协议版本上做 `encode → decode → encode` 字节比对，
期望输出 `ok=642 bad=0 skipped=43`（`skipped` 是还没写样本的包）。

## 实测记录

| 项目 | 结果 |
| --- | --- |
| 1.16.201 经网关 19140（模拟客户端） | `start_game=true spawn=true chunks=390`，区块平均 2662 字节，首块 1439 |
| 1.26.60 直连 19132 | `start_game=true spawn=true chunks=390` |
| 1.16 挖掘（经网关，模拟） | `start_break (-24,71,-68)` → `[dig] start (-24, 71, -68) face=0` → `[dig] 破坏 minecraft:grass_block @(-24,71,-68) 60 tick` → 客户端收到 `UpdateBlock` / `AddItemEntity` |
| 网关 auth 位置 | 最近 350 条 auth 日志 `pos.y` 稳定 74.62，无跳变 |
| 真机 1.16.201 | 未做 |

## 项目结构

```
endstone_crossversion/
  plugin.py            Endstone 入口：事件、会话、dig、命令
  translator.py        按 (src, dst, 包名) 调度翻译
  codec.py             服务端 2225 schema（登录包、网关 AuthInput）
  blocks.py            运行时方块表：rid → name / state116
  terrain.py           用 BDS 真实方块数据生成 1.16 v8 区块
  primitives.py        Reader / Writer 原语
  rules.py             字段名拷贝覆盖不到的包，逐包规则
  config.py            config.toml 读写
  pack_install.py      内置资源包安装
  packs/               三档资源包（legacy / mid / modern）
  schema/
    packets.py         所有包的 decode / encode 与 REGISTRY
    levelchunk.py      v8 ↔ v1 子区块转换
    items.py           ItemV4 ↔ 1.16 ItemStack
    legacy_ids.py      方块名 → 1.16 数值 ID
    block_ids_116.json 1.16 状态表
tests/test_registry.py 包级自往返
tools/                 资源包生成脚本
docs/                  ARCHITECTURE.md / DECISIONS.md
preview/               截图
.github/workflows/     CI
```

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)：会话识别、收发包、方块表、挖掘、地形、模块表
- [docs/DECISIONS.md](docs/DECISIONS.md)：为什么纯 Python 编解码、为什么不写链式翻译、为什么挖掘由插件执行

## 许可

代码 MIT。Minecraft / Bedrock 相关版权归原权利人。
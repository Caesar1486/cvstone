# 为什么这样做

几条不太直观的选择，记下来免得以后推翻。

## 纯 Python 编解码，不碰 `bedrock_protocol` 的原生对象

`bedrock_protocol` 的 Python 绑定不做类型检查：把错的对象塞进它的结构里，`setattr` 阶段就是
SIGSEGV（-11），不是 Python 异常。对象逐字段转换的路线在 `LevelSettings` 一带稳定段错误，
试了两次后彻底放弃。

现在 `schema/packets.py` 里每个包一对 `decode(r, ver)` / `encode(w, obj, ver)`，全部走
`primitives.Reader/Writer` 的纯 Python 字节读写，版本差异写成 `ver >= 协议号` 分支。
协议号只增不改、包 ID 全局一致，所以只翻 payload、不动 ID。

`codec.py` 只保留给服务端 2225 的类（登录包和网关 AuthInput 要用），不参与旧客户端方向。

## 为什么不写成「链」：422 → 712 → 2225

每一跳都会丢信息（未识别字段、union 分支）。现在的做法是一次到位：按 `src` 的语义解出一个
dict，按字段名对齐后直接用 `dst` 的编码写出去。多跳链只会让错误累积而不好定位。

## 1.16 的 y 坐标要 +64

BDS 26.65 的世界是 -64–319，1.16.201 是 0–255。区块重编码时把 BDS 的 y 加 64，StartGame
的 `spawn_position` 也是客户端坐标；因为两套坐标差 64，`_resolve_block_pos` 同时试
`y` 和 `y-64` 两个候选，取离玩家更近的那个，而不是两边各猜一次。

## 挖掘由插件执行，不是 BDS

1.16 的 `PlayerAction` 到 BDS 1.26 会被当成未知输入直接 `kicked_for_exploit(56)`，
  `PlayerAuthInput.block_action` 也要经过 1.26 的输入校验。实测两者都不会真落方块。

所以链路是：网关把 `player_action` 合成为带 `block_action` 的 `PlayerAuthInput` → 插件读出
方块坐标 → 距离校验 → 自己 `set_type(air)` → 发 `UpdateBlock` + `AddItemEntity`。
代价是服务端的 `BlockBreakEvent` 不是原版触发路径（只留了诊断日志）；换来的是旧客户端
真的能挖。

## 地形是真实采样，不是占位

1.16 的区块格式（v8）与 1.26（v9+）完全不同，没法透传。插件按列查 BDS 的真实方块：
最高非空气方块及其下 8 格，映射到 `y + 64` 重新编码；更深处补石头。
转换失败才回退到全空气占位块——那是兜底，不是常态。

## 1.12 及更早搁置

1.12（361）的 `StartGame`、`ResourcePacksInfo` 还有代码，但 1.16 是当前唯一维护线：
登录、StartGame 419、资源包、地形 v8、Text/AddPlayer/SetEntityData/Disconnect、
经网关的挖掘都已实测。更老的协议需要补的 schema 太多，不再投入。

## 为什么需要独立网关

1.16.201 使用 RakNet 10，BDS 1.26 是 RakNet 11，客户端在 Login 之前就被传输层断开；
再加上 `PlayerAction` 的问题，传输层必须有一个中间人。网关只做这两件事，
游戏包的翻译仍然全部在插件里，游戏层可以单独升级。网关的 `pure-transport` 模式只保留了
握手验证用途，不建议给玩家用（原因见网关仓库的 README）。
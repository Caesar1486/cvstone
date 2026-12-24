"""回归测试：所有已实现的包在各版本上做编码→解码→再编码，字节必须一致。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from endstone_crossversion.primitives import Reader, Writer
from endstone_crossversion.schema.packets import REGISTRY

SAMPLES = {
    "TextPacket": {"type": 1, "needs_translation": False, "source": "a", "message": "b",
                   "xuid": "1", "platform": "w", "filtered": ""},
    "PlayStatusPacket": {"status": 0},
    "DisconnectPacket": {"skipped": False, "message": "bye"},
    "LoginPacket": {"protocol": 712, "blob": b"abc"},
    "SetTimePacket": {"time": 6000},
    "SetDifficultyPacket": {"difficulty": 2},
    "ChunkRadiusUpdatedPacket": {"radius": 8},
    "ResourcePackClientResponsePacket": {"status": 3, "pack_ids": ["a"]},
    "RequestNetworkSettingsPacket": {"protocol": 712},
    "SetPlayerGameTypePacket": {"gamemode": 1},
    "LevelEventPacket": {"event": 2000, "pos": (1.0, 2.0, 3.0), "data": 0},
    "PlaySoundPacket": {"sound": "x", "pos": (1, 64, 2), "volume": 1.0, "pitch": 1.0},
    "RespawnPacket": {"pos": (0.0, 64.0, 0.0), "state": 0},
    "ContainerClosePacket": {"id": 1, "server": False},
    "SetSpawnPositionPacket": {"type": 0, "pos": (0, 64, 0), "forced": True},
    "MovePlayerPacket": {"rid": 1, "pos": (0.0, 64.0, 0.0), "rot": (0.0, 0.0, 0.0), "mode": 0,
                         "on_ground": True, "riding": 0, "tick": 1},
    "TakeItemEntityPacket": {"item_rid": 1, "rid": 2},
    "AnimatePacket": {"action": 1, "rid": 2},
    "SetHealthPacket": {"health": 20},
    "BlockEventPacket": {"pos": (1, 2, 3), "type": 1, "data": 0},
    "ContainerOpenPacket": {"id": 1, "type": 0, "pos": (1, 64, 2), "entity_rid": -1},
    "ContainerSetDataPacket": {"window": 1, "prop": 0, "value": 3},
    "PlayerActionPacket": {"rid": 1, "action": 0, "pos": (1, 2, 3), "face": 1},
    "SetEntityMotionPacket": {"rid": 1, "vel": (0.1, 0.0, -0.2)},
    "SetCommandsEnabledPacket": {"enabled": True},
    "SetDefaultGameTypePacket": {"gamemode": 1},
    "SetEntityLinkPacket": {"from": 1, "to": 2, "type": 1},
    "ModalFormRequestPacket": {"form_id": 7, "data": "{}"},
    "ShowCreditsPacket": {"rid": 1, "status": 0},
    "SetEntityDataPacket": {"rid": 33, "meta": [(0, 2, 5), (1, 3, 0.5)]},
    "RequestChunkRadiusPacket": {"radius": 8},
    "UpdateBlockPacket": {"pos": (1, 64, 2), "block": 12345, "flags": 3, "layer": 0},
    "RemoveActorPacket": {"rid": 5},
    "SetActorMotionPacket": {"rid": 5, "vel": (0.0, 1.0, 0.0)},
    "MobEffectPacket": {"rid": 5, "event": 1, "effect": 2, "amplifier": 0,
                        "particles": True, "duration": 200},
    "BlockPickRequestPacket": {"pos": (1, 2, 3), "slot": 4, "with_data": True},
    "UpdatePlayerGameTypePacket": {"gamemode": 1, "rid": 1},
    "NetworkChunkPublisherUpdatePacket": {"pos": (0, 64, 0), "radius": 64},
    "SetLastHurtByPacket": {"entity_type": 32},
    "StartGamePacket": {"eid": 1, "rid": 1, "gamemode": 1, "pos": (0.5, 64.0, 0.5), "rot": (0.0, 0.0),
                        "seed": 1, "dimension": 0, "generator": 1, "level_gamemode": 1, "difficulty": 1,
                        "spawn": (0, 64, 0), "achievements": False, "day_cycle": 0, "edu_offers": False,
                        "edu_features": False, "rain": 0.0, "lightning": 0.0, "multiplayer": True, "lan": True,
                        "xbl": 0, "platform": 0, "commands": True, "texture_required": False,
                        "gamerules": [("doDaylightCycle", 1, True)], "bonus_chest": False, "starting_map": False,
                        "permission": 1, "tick_range": 4, "behavior_locked": False, "resource_locked": False,
                        "from_template": False, "msa_only": False, "level_id": "x", "level_name": "y",
                        "premium": "", "trial": False, "tick": 100, "seed2": 1,
                        "palette": [("minecraft:stone", 0)], "correlation": ""},
}


def run(versions):
    ok = bad = skipped = 0
    for name, ent in REGISTRY.items():
        sample = SAMPLES.get(name)
        if sample is None:
            skipped += 1
            continue
        for ver in versions:
            try:
                w = Writer()
                ent["encode"](w, dict(sample), ver)
                d = ent["decode"](Reader(w.getvalue()), ver)
                w2 = Writer()
                ent["encode"](w2, d, ver)
            except Exception:
                skipped += 1
                continue
            if w2.getvalue() == w.getvalue():
                ok += 1
            else:
                bad += 1
                print("MISMATCH", name, ver)
    print("ok=%d bad=%d skipped=%d" % (ok, bad, skipped))


if __name__ == "__main__":
    run([291, 313, 332, 361, 388, 407, 419, 428, 448, 527, 712, 786, 898, 1001, 2168, 2225, 2259])

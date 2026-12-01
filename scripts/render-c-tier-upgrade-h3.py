#!/usr/bin/env python3
"""
Colab GPU Live-Action AI Cinema Renderer & Stitcher for C-Tier Scene Upgrade (`Quarantine Gate 0: 2036`).

Upgrades 9 high-impact showcase & Mandarin dialogue reels (30 shots total, ~234s) across
EP0, Nights 1-4, and Night 5 using MiniMax-H3 `fl2va` (`minimax_h3_fl2va_pruned_fp8_scaled.safetensors`) +
`Qwen3-VL-32B-Heretic` (auto NVFP4 on Blackwell cc>=10 vs INT8 ConvRot on A100/H100) +
Realism/CloseUp/Turbo LoRAs + `MiniMaxH3SigmaShift (12.0, 3.0)` at native 1344x768 @ 24fps,
stitched into 1280x720 H.264+AAC reels normalized to -14 LUFS + `c_tier_upgrade_manifest.json`.

Design & Hygiene Guarantees:
- 5-knob look-dev recipes (`wiki/team/cinematographer.md` §3.2) with zero hardware/film/director jargon
- Zero `NO ...` negative token leaks, zero melodrama words, explicit anti-subtitle clause
- Zero baked glass cracks/frost/scorch decals (keeps `#fmv-glass-fx-layer` cleanly decoupled)
- Restrained Say-Do Gap physical micro-expressions + accurate `<d>[Mandarin]...</d>` windows
- Explicit `first_frame_img` + `last_frame_img` paths under `videos/c-tier-keyframes/` (70.0% end-frame coverage)

Modes:
  --mode list    Print 9-reel R2 manifest, 30-shot breakdown, keyframe anchors, and prompts
  --mode check   Local 0-CCU dry check (graph continuity, prompt hygiene scorecard, keyframe status)
  --mode pilot   Render 2 verification shots (`c_ep0_01`, `c_n5mc_03`)
  --mode all     Resume & render all 30 shots (skips valid existing MP4 > 150 KB, Drive-checkpointed)
  --mode stitch  Stitch all 30 shots into 9 final 1280x720 -14 LUFS reels + `c_tier_upgrade_manifest.json`
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from flow_prompt_presets import check_prompt_flow_hygiene  # noqa: E402

COMFY_DIR = Path("/content/ComfyUI")
INPUT_DIR = COMFY_DIR / "input"
OUTPUT_DIR = COMFY_DIR / "output"
SHOTS_DIR = Path("/content/c_tier_shots")
FINAL_DIR = Path("/content/c_tier_upgrade")
DRIVE_SHOTS_DIR = Path("/content/drive/MyDrive/gate0_c_tier_shots")
DRIVE_FINAL_DIR = Path("/content/drive/MyDrive/gate0_c_tier_final")
MANIFEST_NAME = "c_tier_upgrade_manifest.json"
API_URL = "http://127.0.0.1:8188"
KEYFRAMES_REL_DIR = "videos/c-tier-keyframes"

# Empty IMAGES keeps `audit-campaign-continuity.py --graph-only` focused on local
# `videos/c-tier-keyframes/` paths rather than raw.githubusercontent.com portrait URLs.
IMAGES: dict[str, str] = {}

REEL_R2_MAP: dict[str, str] = {
    "ep0_sc00a1_arrival": "ep0-h3-v2/ep0_sc00a1_arrival.mp4",
    "prologue_03_main": "ep0-h3-v2/prologue_03_main.mp4",
    "n5_mirror_confront": "n5-h3-v1/n5_mirror_confront.mp4",
    "n1_elena_knock": "n1-h3-v1/n1_elena_knock.mp4",
    "n1_elena_outcome_purge": "n1-h3-v1/n1_elena_outcome_purge.mp4",
    "n2_marcus_clash": "n2-4-h3-v1/n2_marcus_clash.mp4",
    "n3_storm_blackout": "n2-4-h3-v1/n3_storm_blackout.mp4",
    "n4_hannah_whistle": "n2-4-h3-v1/n4_hannah_whistle.mp4",
    "n5_four_doors_ultimatum": "n5-h3-v1/n5_four_doors_ultimatum.mp4",
}

REEL_ORDER: list[str] = [
    "ep0_sc00a1_arrival",
    "prologue_03_main",
    "n5_mirror_confront",
    "n1_elena_knock",
    "n1_elena_outcome_purge",
    "n2_marcus_clash",
    "n3_storm_blackout",
    "n4_hannah_whistle",
    "n5_four_doors_ultimatum",
]

REEL_FADES: dict[str, tuple[float, float]] = {
    "ep0_sc00a1_arrival": (0.0, 0.55),
    "prologue_03_main": (0.60, 0.0),
    "n5_mirror_confront": (0.40, 0.0),
    "n1_elena_knock": (0.40, 0.0),
    "n1_elena_outcome_purge": (0.50, 0.45),
    "n2_marcus_clash": (0.45, 0.65),
    "n3_storm_blackout": (0.45, 0.65),
    "n4_hannah_whistle": (0.45, 0.70),
    "n5_four_doors_ultimatum": (0.0, 0.65),
}

BASE_MODELS = [
    (
        "diffusion_models/minimax_h3_fl2va_pruned_fp8_scaled.safetensors",
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/diffusion_models/minimax_h3_fl2va_pruned_fp8_scaled.safetensors",
    ),
    (
        "vae/minimax_h3_video_vae_fp16.safetensors",
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/vae/minimax_h3_video_vae_fp16.safetensors",
    ),
    (
        "vae/minimax_h3_audio_vae_fp32.safetensors",
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/vae/minimax_h3_audio_vae_fp32.safetensors",
    ),
    (
        "loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    ),
    (
        "loras/h3-realism-people-t2v-i2v-r2v.safetensors",
        "https://huggingface.co/fal/MiniMax-H3-Realism-People-LoRA/resolve/main/h3-realism-people-t2v-i2v-r2v.safetensors",
    ),
    (
        "loras/minimax-h3-facial-realism-closeup-cp2000.safetensors",
        "https://huggingface.co/prithivMLmods/MiniMax-H3-Facial-Realism-CloseUp/resolve/main/minimax-h3-facial-realism-closeup-cp2000.safetensors",
    ),
]

CLIP_NVFP4 = (
    "text_encoders/qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors",
    "https://huggingface.co/Momoking/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4/resolve/main/qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors",
)
CLIP_INT8 = (
    "text_encoders/qwen3vl_32b_minimax_h3_ultra_uncensored_heretic_int8_convrot.safetensors",
    "https://huggingface.co/OTMFLY/Qwen3-VL-32B-Ultra-Heretic-MiniMax-H3-ComfyUI-INT8-ConvRot/resolve/main/qwen3vl_32b_minimax_h3_ultra_uncensored_heretic_int8_convrot.safetensors",
)

# 5-knob look-dev presets mapped directly from `wiki/team/cinematographer.md` §3.2
LOOKDEV_5KNOB: dict[str, str] = {
    "blizzard_exterior": (
        "Authentic 35mm live-action film photography, dense sub-zero blizzard haze and blowing snow acting as soft diffuse skylight, "
        "palette restricted strictly to polar cyan-blue and dark brushed steel grey with all other hues muted to slate, "
        "deep grounded shadows retaining surface detail, highlights softly absorbed into blowing snow without clipping, "
        "restrained mid-high tonal contrast and coarse organic film grain."
    ),
    "booth_interrogation": (
        "Authentic 35mm live-action film photography, restrained low-ratio lighting inside a tight steel watchbooth, "
        "cool muted cyan-slate shadows retaining dark metal detail with dim warm amber instrument bounce near the desk, "
        "desaturated midtones, smooth highlight roll-off with zero pure-white clipping, "
        "natural matte human skin tones protected from environmental color cast, fine organic film grain."
    ),
    "canteen_warm": (
        "Authentic 35mm live-action film photography, warm golden overhead practical fixtures contrasting naturally against cool polar cyan snowlight filtering through round portholes, "
        "wide dynamic range with slightly lifted shadows preserving painted steel bulkhead detail, soft diffused highlights with zero harsh bloom, "
        "healthy natural matte human skin texture and fine organic film grain."
    ),
    "crisis_crimson": (
        "Authentic 35mm live-action film photography, high-contrast directional hard lighting where saturated crimson emergency strobe and blazing amber-orange thermal light collide with cold cyan steel walls, "
        "deep heavy black shadows near pure black, subtle soft halation around intense lamp edges, "
        "natural matte skin tones preserved on illuminated planes, gritty heavy film grain and oppressive confrontation tension."
    ),
}


def drive_ready() -> bool:
    if os.path.isdir("/content/drive/My Drive") and not os.path.exists("/content/drive/MyDrive"):
        os.symlink("/content/drive/My Drive", "/content/drive/MyDrive")
    return os.path.isdir("/content/drive/MyDrive")


def make_shot(
    sid: str,
    reel: str,
    scene_code: str,
    look_preset: str,
    first_frame_file: str,
    last_frame_file: str | None,
    length: int,
    closeup_lora: float,
    seed: int,
    visual_motion: str,
    sound_desc: str,
    speaker_zh: str,
    speaker_en: str,
    speaker_ja: str,
    text_zh: str,
    text_en: str,
    text_ja: str,
    spoken_mandarin: str | None = None,
    dialogue_window: tuple[str, str] = ("00:00.45", "00:06.80"),
    chain_prev: str | None = None,
    portrait_refs: tuple[str, ...] = (),
) -> dict:
    assert look_preset in LOOKDEV_5KNOB, f"Unknown look_preset: {look_preset}"
    assert reel in REEL_R2_MAP, f"Reel '{reel}' missing from REEL_R2_MAP"

    dur_s = length / 24.0
    tail_t = f"00:{dur_s:05.2f}"
    if spoken_mandarin:
        d0, d1 = dialogue_window
        speech_block = (
            f"During 00:00.00-{d0}, closed-lip quiet breath setup with restrained physical micro-movement. "
            f"During {d0}-{d1}, Speaking clearly in natural Mandarin with accurate lip-sync and physical breath: "
            f"<d>[Mandarin]{spoken_mandarin}</d> "
            f"During {d1}-{tail_t}, lips settle calmly back to closed as physical posture holds steady."
        )
    else:
        speech_block = "No spoken dialogue; mouth remains closed with pure physical motion and ambient atmosphere."

    chain_hint = (
        "Seamless direct visual continuation from the exact opening frame actor pose, wardrobe, camera framing, and lighting; zero jump cut. "
        if chain_prev
        else ""
    )
    prompt = (
        f"{LOOKDEV_5KNOB[look_preset]} Clean unobstructed observation glass with zero water droplets or surface residue. "
        f"{chain_hint}{visual_motion.strip()} {speech_block} "
        f"Diegetic soundscape: {sound_desc.strip()} "
        "No subtitles, no on-screen text, no background music."
    )

    first_frame_img = f"{KEYFRAMES_REL_DIR}/{first_frame_file}"
    last_frame_img = f"{KEYFRAMES_REL_DIR}/{last_frame_file}" if last_frame_file else None

    return {
        "id": sid,
        "reel": reel,
        "r2_key": REEL_R2_MAP[reel],
        "scene_code": scene_code,
        "look_preset": look_preset,
        "first_frame_img": first_frame_img,
        "last_frame_img": last_frame_img,
        "img": f"h3_1344_{first_frame_file}",
        "raw_img": first_frame_file,
        "comfy_last_frame_img": f"h3_1344_{last_frame_file}" if last_frame_file else None,
        "chain_prev": chain_prev,
        "portrait_refs": list(portrait_refs),
        "length": length,
        "closeup_lora": closeup_lora,
        "seed": seed,
        "prompt": prompt,
        "speaker": {"zh": speaker_zh, "en": speaker_en, "ja": speaker_ja},
        "text": {"zh": text_zh, "en": text_en, "ja": text_ja},
    }


SHOTS: list[dict] = [
    # ================= 1. ep0_sc00a1_arrival (SCN-01 SC-ONER-EP0, 3x8s = 24s) =================
    make_shot(
        "c_ep0_01",
        "ep0_sc00a1_arrival",
        "SCN-01 / SC-ONER-EP0",
        "blizzard_exterior",
        "ep0_sc00a1_01_helipad_start.jpg",
        "ep0_sc00a1_01_airlock_end.jpg",
        192,
        0.25,
        71001,
        (
            "Low-angle 24mm to 28mm stabilizer tracking shot across the -46C Svalbard steel helipad as a heavy olive helicopter settles behind blowing spindrift and a distant black supply vessel fades into fjord fog: "
            "rugged East Asian security captain Marcus Chen (short dark hair, heavy brow scar, thick dark navy fur-hooded polar jacket with reflective shoulder trim) hauls stumbling Operator #09 (slate-grey insulated parka, left carbon knee brace) upright toward the glowing amber outer airlock doorway, glances briefly down at the knee brace, and snaps gruffly over the wind."
        ),
        "Thundering helicopter rotor wash spooling down, roaring -46C polar wind, distant deep icebreaker horn, gruff commanding male voice.",
        "V-04 // 安保队长 马库斯",
        "V-04 // CAPT. MARCUS CHEN",
        "V-04 // 警備隊長 マーカス",
        "特罗姆瑟那帮文职没教过你下冰坡先锁紧左膝碳纤护带？暖风外闸两分钟后泄压！",
        "Didn't those Tromsø desk jockeys teach you to lock your left carbon knee brace on ice? Outer airlock depressurizes in two minutes!",
        "トロムソの事務屋は氷坂で左膝のカーボン装具を締めろと教えなかったのか？暖房外門は2分で減圧するぞ！",
        spoken_mandarin="特罗姆瑟那帮文职没教过你下冰坡先锁紧左膝碳纤护带？暖风外闸两分钟后泄压！",
        dialogue_window=("00:00.45", "00:06.90"),
        portrait_refs=("public/portraits/story/ep0_heli_arrival.jpg", "public/portraits/story/ep0/ep0_helipad_marcus_grab.jpg", "public/portraits/marcus.jpg", "public/portraits/operator09.jpg"),
    ),
    make_shot(
        "c_ep0_02",
        "ep0_sc00a1_arrival",
        "SCN-01 / SC-ONER-EP0",
        "canteen_warm",
        "ep0_sc00a1_01_airlock_end.jpg",
        "ep0_sc00a1_02_canteen_entry_end.jpg",
        192,
        0.30,
        71002,
        (
            "28mm to 35mm stabilizer Cheat Point transition: following Marcus and #09 through the hydraulic airlock doorway, the lens grazes flush across the thick dark steel airlock jamb at 00:02.50 (10.5s continuous mark) for a swift 0.4s foreground wipe that shifts color balance into the warm golden overhead lights of the bustling station mess hall; "
            "Marcus shakes snow off his shoulder, jerks his chin toward the steaming long table, and speaks bluntly."
        ),
        "Heavy pneumatic airlock hatch sealing behind them cutting off the storm, warm indoor canteen chatter, gruff gravelly male voice.",
        "V-04 // 安保队长 马库斯",
        "V-04 // CAPT. MARCUS CHEN",
        "V-04 // 警備隊長 マーカス",
        "想回家就现在顺着尾桨爬回去！赶紧去食堂找莱奥领块热饼干把身子暖过来！",
        "Want to go home? Climb onto the tail rotor now! Go find Leo in the mess hall for a hot biscuit!",
        "帰りたければ今すぐ尾翼にしがみつけ！食堂へ行ってレオから温かいビスケットを貰って温まれ！",
        spoken_mandarin="想回家就现在顺着尾桨爬回去！赶紧去食堂找莱奥领块热饼干把身子暖过来！",
        dialogue_window=("00:03.10", "00:07.30"),
        chain_prev="c_ep0_01",
        portrait_refs=("public/portraits/story/ep0/ep0_helipad_marcus_grab.jpg", "public/portraits/story/ep0/ep0_canteen_wide_v2.jpg"),
    ),
    make_shot(
        "c_ep0_03",
        "ep0_sc00a1_arrival",
        "SCN-01 / SC-ONER-EP0",
        "canteen_warm",
        "ep0_sc00a1_02_canteen_entry_end.jpg",
        "ep0_sc00a1_03_canteen_table_end.jpg",
        192,
        0.20,
        71003,
        (
            "35mm smooth lateral settle around the brushed-steel canteen table: bundled Arctic crewmates ladle steaming soup into battered aluminum bowls beneath warm brass sconces while round north portholes glow pale polar cyan behind them; "
            "Marcus's stern brow eases for half a beat before his jaw firms again as he delivers one last sharp reminder."
        ),
        "Warm canteen room tone, aluminum spoons clinking gently against bowls, rising steam hiss, firm older male warning.",
        "V-04 // 安保队长 马库斯",
        "V-04 // CAPT. MARCUS CHEN",
        "V-04 // 警備隊長 マーカス",
        "记住，站里暖气全靠主泵硬顶着，今天顶缺口就剩你一个，外头零下四十六度可不等人！",
        "Station heat runs on one main pump alone—you're our only relief man left, and minus forty-six waits for nobody!",
        "基地の暖房は主ポンプ一本頼みだ。今日の穴埋めはお前一人、零下46度は待ってくれんぞ！",
        spoken_mandarin="记住，站里暖气全靠主泵硬顶着，今天顶缺口就剩你一个，外头零下四十六度可不等人！",
        dialogue_window=("00:00.45", "00:06.80"),
        chain_prev="c_ep0_02",
        portrait_refs=("public/portraits/story/ep0/ep0_canteen_wide_v2.jpg", "public/portraits/story/ep0_crew_dinner.jpg"),
    ),

    # ================= 2. prologue_03_main (SCN-02 SC-ONER-N1, 3x8s = 24s, 8.2s pillar wipe) =================
    make_shot(
        "c_p03_01",
        "prologue_03_main",
        "SCN-02 / SC-ONER-N1",
        "crisis_crimson",
        "prologue_03_01_corridor_start.jpg",
        "prologue_03_01_pillar_wipe_end.jpg",
        192,
        0.15,
        72001,
        (
            "35mm stabilized rear-quarter tracking shot following Operator #09 (slate-grey watchstander parka, padded intercom gauntlets, steel master key clipped at hip) walking steadily along the dim brushed-steel Sector B inner corridor under pulsing red emergency beacons toward the Gate 0 steel threshold pillar."
        ),
        "Heavy insulated boots echoing down steel corridor decking, distant blizzard wind groan, rhythmic emergency relay pulse.",
        "接班长镜头 // 红警走廊",
        "NIGHT 01 ONER // CORRIDOR TRACK",
        "第1夜長回し // 赤色廊下",
        "穿过红警闪烁的冰冷走廊，你提着密钥迈向 0 号隔离岗亭钢制门柱。",
        "Down the pulsing crimson corridor, you carry the steel master key toward Gate 0's threshold pillar.",
        "赤い非常灯が明滅する廊下を抜け、鍵を手にして第0隔離室へと向かう。",
        portrait_refs=("public/portraits/story/prologue_01_handover.jpg", "public/portraits/story/prologue_02_knock.jpg", "public/portraits/operator09.jpg"),
    ),
    make_shot(
        "c_p03_02",
        "prologue_03_main",
        "SCN-02 / SC-ONER-N1",
        "booth_interrogation",
        "prologue_03_01_pillar_wipe_end.jpg",
        "prologue_03_02_booth_entry_end.jpg",
        192,
        0.0,
        72002,
        (
            "35mm to 40mm Cheat Point transition: at 00:00.20 (8.2s continuous mark) the camera glides flush across the right dark steel bulkhead pillar for a 0.4s foreground wipe, emerging smoothly inside tight Gate 0 watchbooth behind the coiled desk mic and steel console; "
            "beyond the clean unobstructed blast glass at 23:55, a blinding storm gust snaps the exterior antenna mast sideways in bright electrical sparks before outer floodlights die, leaving only a single green hardwire status glow on the CRT."
        ),
        "Sharp metallic satellite mast snapping in howling -46C wind, RF static cutoff, single clean green teletype ping.",
        "第 17 天 23:55 // 钢柱擦除入亭 · 天线扯断",
        "8.2S PILLAR WIPE // ANTENNA SNAPPED",
        "8.2秒鋼柱ワイプ // アンテナ破断",
        "擦过 8.2 秒钢柱入亭瞬间，暴雪扯断主天线，唯余底行绿字：「码头铠装硬线联通：鹦鹉螺 0 号（06:00 待命）」。",
        "Passing the 8.2s pillar into Booth 0, the blizzard snaps the main mast—leaving only green hardwire: 'NAUTILUS-0 (06:00 STANDBY)'.",
        "8.2秒の鋼柱ワイプで当直室へ入った瞬間、吹雪が主アンテナを切断。緑の直通表示『ノーチラス0号（06:00 待機）』だけが残る。",
        chain_prev="c_p03_01",
        portrait_refs=("public/portraits/story/prologue_02_knock.jpg", "public/portraits/story/ep0_empty_booth.jpg"),
    ),
    make_shot(
        "c_p03_03",
        "prologue_03_main",
        "SCN-02 / SC-ONER-N1",
        "booth_interrogation",
        "prologue_03_02_booth_entry_end.jpg",
        "prologue_03_03_glass_lock_end.jpg",
        192,
        0.20,
        72003,
        (
            "40mm to 50mm 180-degree console arc settle: sweeping smoothly past the scarred PTT intercom console, #09's gloved thumb pauses briefly over the cold steel master gate key before setting it onto the paper shift ledger beside the blinking green hardwire display; "
            "camera rises gently to lock square onto the clean dark observation glass awaiting Night 1's first knock."
        ),
        "Cold steel key resting against paper ledger, muffled gale outside glass, quiet ominous 60Hz CRT hum.",
        "抉择点 03 // 密钥落桌 · 锁定防爆窗",
        "DECISION 03 // CONSOLE LOCK",
        "決断 03 // 鍵を置き防爆窓へ",
        "冰冷的钢制密钥压上值班台，防爆窗锁定静候第 1 夜第一声敲门。想起曾只剩最后一个艇位却留给自己的那一夜，你对自己低声说：",
        "The cold steel key settles beside the ledger as the lens locks onto the blast glass. Remembering keeping the final sub seat for yourself, you whisper:",
        "冷たい鍵が台に置かれ、カメラは防爆窓正面に定着する。最後の脱出枠を自分に選んだ夜を思い出し、呟く——",
        chain_prev="c_p03_02",
        portrait_refs=("public/portraits/story/prologue_03.jpg", "public/portraits/lobby_bg.jpg"),
    ),

    # ================= 3. n5_mirror_confront (SCN-06 SC-ONER-N5, 3x7s -> 3x175f = 21.9s, 7.4s mullion wipe) =================
    make_shot(
        "c_n5mc_01",
        "n5_mirror_confront",
        "SCN-06 / SC-ONER-N5",
        "blizzard_exterior",
        "n5_mirror_01_blizzard_start.jpg",
        "n5_mirror_01_mullion_end.jpg",
        175,
        0.0,
        73001,
        (
            "28mm low-angle exterior stabilizer tracking shot following a lone hooded silhouette in a black polar parka with an orange #09 sleeve patch walking from behind through swirling -46C snow toward Gate 0's exterior vestibule (face kept concealed inside the deep fur hood); "
            "as the figure halts outside the window, the lens angles sharply toward the ice-rimmed left steel window mullion."
        ),
        "Howling -46C polar wind outside vestibule, slow rhythmic snow-boot crunch halting near the window sill.",
        "第 5 夜镜面长镜头 // 暴雪低机位跟拍",
        "NIGHT 05 ONER // BLIZZARD TRACK",
        "第5夜長回し // 吹雪追尾",
        "暴雪中，低机位紧随穿着 #09 寒衣的兜帽背影逼近 0 号防爆窗……",
        "Through swirling polar snow, a low tracking shot follows the hooded #09 silhouette up to Gate 0's blast glass...",
        "吹雪の中、#09のパーカーを着たフード姿の背後をローアングルで追い、第0防爆窓へと迫る……",
        portrait_refs=("public/portraits/story/ending_c_mirror_door.jpg", "public/portraits/operator09.jpg", "public/portraits/story/n5/n5_booth_red_blackout.jpg"),
    ),
    make_shot(
        "c_n5mc_02",
        "n5_mirror_confront",
        "SCN-06 / SC-ONER-N5",
        "crisis_crimson",
        "n5_mirror_01_mullion_end.jpg",
        "n5_mirror_02_booth_reveal_end.jpg",
        175,
        0.25,
        73002,
        (
            "28mm to 35mm Cheat Point transition: at 00:00.15 (7.4s continuous mark) the camera sweeps flush across the thick ice-rimmed left steel window mullion for a 0.4s foreground wipe, wrapping smoothly inside the crimson-lit Gate 0 watchbooth behind the coiled desk mic and steel lever console; "
            "beyond the clean unobstructed pane, the outside figure slowly lowers the fur hood, revealing your identical #09 face illuminated by red emergency strobe and cold cyan snow bounce."
        ),
        "Crisp airlock seal creak, red emergency strobe relay pulse, muffled blizzard wind beyond thick glass.",
        "7.4s 钢框擦除入亭 // 兜帽落下",
        "7.4S MULLION WIPE // HOOD DROPS",
        "7.4秒窓枠ワイプ // 素顔の開示",
        "贴过 7.4 秒结霜左钢框擦除绕入岗亭，窗外兜帽缓缓落下——一张与你分毫不差的脸正对着你。",
        "Sweeping past the 7.4s left steel mullion inside Booth 0, the hood drops outside—revealing your own exact face.",
        "7.4秒の左窓枠ワイプで室内へ回り込むと、外の人物がフードを下ろし、君と瓜二つの顔が現れる。",
        chain_prev="c_n5mc_01",
        portrait_refs=("public/portraits/story/n5/n5_booth_red_blackout.jpg", "public/portraits/story/n5/n5_mirror_closeup.jpg"),
    ),
    make_shot(
        "c_n5mc_03",
        "n5_mirror_confront",
        "SCN-06 / SC-ONER-N5",
        "crisis_crimson",
        "n5_mirror_02_booth_reveal_end.jpg",
        "n5_mirror_03_mirror_lock_end.jpg",
        175,
        0.45,
        73003,
        (
            "35mm to 50mm symmetrical mirror push-in across the clean wire-reinforced pane: your identical #09 double presses one gloved hand lightly against the steel frame beside the speaker grille; "
            "his dark brown eyes hold steady without blinking, jaw relaxed into an eerily calm half-smile as he recites your own intake words cleanly in Mandarin."
        ),
        "Intercom click, eerie calm familiar male voice matching #09 speaking smoothly over faint storm hum.",
        "窗外替身 #09 // 入职自述复唱",
        "DOUBLE #09 // INTAKE ECHO",
        "窓外の影 #09 // 入所宣誓の復唱",
        "「这是我入职时亲口说的话。这几夜我每一次都是这么做的。你呢？」",
        "\"That's what I said at intake. Every night since, that's what I did. Did you?\"",
        "「それが入所時に私が言った言葉だ。この数夜、私はその通りに動いた。お前はどうだ？」",
        spoken_mandarin="这是我入职时亲口说的话。这几夜我每一次都是这么做的。你呢？",
        dialogue_window=("00:00.40", "00:06.40"),
        chain_prev="c_n5mc_02",
        portrait_refs=("public/portraits/story/n5/n5_mirror_closeup.jpg", "public/portraits/operator09.jpg"),
    ),

    # ================= 4. n1_elena_knock (SCN-03, 3x8s = 24s) =================
    make_shot(
        "c_n1ek_01",
        "n1_elena_knock",
        "SCN-03 / V-01",
        "booth_interrogation",
        "n1_elena_knock_01_start.jpg",
        "n1_elena_knock_01_lean_end.jpg",
        192,
        0.35,
        74001,
        (
            "Interior 50mm Gate 0 booth POV looking north across clean unobstructed blast glass: Dr. Elena Vance (late 30s European woman, thin round wire glasses, blood-speckled teal surgical scrubs beneath snow-dusted charcoal fur parka, matte realistic skin) steps out of -46C storm gusts, slams one gloved fist three times on the outer frame, pulls her collar tight to suppress a shiver, and calls sharply into the intercom."
        ),
        "Three urgent heavy gloved knocks on reinforced glass, sharp intercom click, breathless sharp clinical female voice.",
        "V-01 // 艾琳娜·万斯医生",
        "V-01 // DR. ELENA VANCE",
        "V-01 // エレナ・ヴァンス医師",
        "值班员！我是外科主任艾琳娜·万斯，外走廊的供暖管全炸了！",
        "Watchstander! Dr. Elena Vance, Chief Surgeon—the outer corridor heating lines just blew!",
        "当直官！主任外科医のエレナ・ヴァンスよ、外廊下の暖房管が全部破裂したわ！",
        spoken_mandarin="值班员！我是外科主任艾琳娜·万斯，外走廊的供暖管全炸了！",
        dialogue_window=("00:00.55", "00:06.80"),
        portrait_refs=("public/portraits/story/n1/n1_elena_frost_window.jpg", "public/portraits/reactions/elena_lean_in.jpg", "public/portraits/elena.jpg"),
    ),
    make_shot(
        "c_n1ek_02",
        "n1_elena_knock",
        "SCN-03 / V-01",
        "booth_interrogation",
        "n1_elena_knock_01_lean_end.jpg",
        None,
        192,
        0.45,
        74002,
        (
            "Tight 50mm continuation at the clean blast glass: Elena's jaw muscles tighten for half a beat to steady her breathing; her eyes flick sideways for half a second toward the dark Sector B corridor behind her shoulder before snapping straight back to the speaker grille with clipped clinical urgency."
        ),
        "Distant metallic clang down dark outer corridor, surging blizzard wind, urgent clipped female voice.",
        "V-01 // 艾琳娜·万斯医生",
        "V-01 // DR. ELENA VANCE",
        "V-01 // エレナ・ヴァンス医師",
        "外头已经跌破零下三十度！B区走廊全疯了，再不开门我就冻死在这儿了！",
        "It's past minus thirty out here! Sector B went insane—open the door or I'll freeze at your glass!",
        "外はもう氷点下三十度よ！B区画は壊滅したわ、開けないとここで凍死する！",
        spoken_mandarin="外头已经跌破零下三十度！B区走廊全疯了，再不开门我就冻死在这儿了！",
        dialogue_window=("00:00.40", "00:06.80"),
        chain_prev="c_n1ek_01",
        portrait_refs=("public/portraits/reactions/elena_lean_in.jpg",),
    ),
    make_shot(
        "c_n1ek_03",
        "n1_elena_knock",
        "SCN-03 / V-01",
        "booth_interrogation",
        "n1_elena_knock_01_lean_end.jpg",
        "n1_elena_knock_03_end.jpg",
        192,
        0.45,
        74003,
        (
            "Slow 50mm to 65mm push toward the glass: raising her chin behind thin wire glasses with cold surgical authority, Elena taps her medical badge twice against the outer frame, takes one shallow breath to compose her face, and delivers her uncompromising ultimatum."
        ),
        "Two crisp plastic badge taps on steel frame, intercom hum, icy authoritative female ultimatum.",
        "V-01 // 艾琳娜·万斯医生",
        "V-01 // DR. ELENA VANCE",
        "V-01 // エレナ・ヴァンス医師",
        "工号 MED-0419！站里三十个伤员只有我能主刀，立刻把零号气密闸打开！",
        "Badge MED-0419! Thirty patients inside only have me to operate—cycle Gate Zero's airlock NOW!",
        "職員番号 MED-0419！三十人を執刀できるのは私だけよ、今すぐ第0エアロックを開けなさい！",
        spoken_mandarin="工号MED零四一九！站里三十个伤员只有我能主刀，立刻把零号气密闸打开！",
        dialogue_window=("00:00.40", "00:06.90"),
        chain_prev="c_n1ek_02",
        portrait_refs=("public/portraits/story/n1_elena_knock.jpg", "public/portraits/story/n1/n1_elena_frost_window.jpg"),
    ),

    # ================= 5. n1_elena_outcome_purge (SCN-03, 3x8s = 24s, 1100C thermal purge) =================
    make_shot(
        "c_n1ep_01",
        "n1_elena_outcome_purge",
        "SCN-03 / PURGE",
        "crisis_crimson",
        "n1_elena_purge_01_shutter_start.jpg",
        "n1_elena_purge_01_inferno_end.jpg",
        192,
        0.0,
        75001,
        (
            "Locked 35mm Gate 0 interior POV facing the lever console and clean observation glass: heavy outer and inner steel blast shutters slam shut sealing the strictly unoccupied empty containment vestibule as twin amber-red thermal fuel valves unlock and ceiling igniter nozzles spark violently."
        ),
        "Heavy blast shutters locking shut, crimson purge klaxon siren, sharp gas valve solenoid hiss.",
        "第 1 夜裁决 // 启动 1,100°C 高温净化",
        "VERDICT // 1,100C THERMAL PURGE",
        "裁定 // 1,100°C 高温焼却起動",
        "你拉下净化总闸。隔离舱双门锁死，头顶高压燃料喷嘴骤然点火！",
        "You pull the purge lever. Both blast shutters lock as overhead thermal nozzles ignite!",
        "焼却レバーを引く。前後シャッターが閉鎖され、天井の燃料ノズルが一斉に点火する！",
        portrait_refs=("public/portraits/reactions/chamber_purge.jpg", "public/portraits/story/n5/n5_booth_red_blackout.jpg"),
    ),
    make_shot(
        "c_n1ep_02",
        "n1_elena_outcome_purge",
        "SCN-03 / PURGE",
        "crisis_crimson",
        "n1_elena_purge_01_inferno_end.jpg",
        None,
        192,
        0.0,
        75002,
        (
            "Strictly unoccupied empty riveted-steel containment chamber behind clean observation glass (bare metal walls, floor steel grating, completely empty interior): blinding 1,100C orange-white thermal plasma jets roar downward from ceiling nozzles, filling the sealed chamber in swirling incandescent firelight reflected across the dark booth console."
        ),
        "Deafening 1,100C thermal furnace blast roar, metallic chamber reverberation, surging inferno.",
        "0号隔离窗 // 燃料 -1 FUEL",
        "GATE 0 FURNACE // -1 FUEL",
        "第0関門 // 燃料 -1 FUEL",
        "1,100°C 烈焰在防爆玻璃后轰鸣吞没了一切，供暖燃料随之消耗一格。",
        "1,100°C flames engulf the chamber behind armored glass, burning 1 bar of station fuel.",
        "1,100°Cの白熱の炎がガラスの向こうを焼き尽くし、暖房燃料を1目盛り消費した。",
        chain_prev="c_n1ep_01",
        portrait_refs=("public/portraits/reactions/chamber_purge.jpg",),
    ),
    make_shot(
        "c_n1ep_03",
        "n1_elena_outcome_purge",
        "SCN-03 / PURGE",
        "crisis_crimson",
        "n1_elena_purge_01_inferno_end.jpg",
        "n1_elena_purge_03_cool_end.jpg",
        192,
        0.0,
        75003,
        (
            "Strictly unoccupied empty heat-darkened riveted-steel containment chamber as ceiling fuel nozzles shut off cleanly: thick dark exhaust smoke curls upward past blackened metal bulkheads and steel grating into spinning ceiling exhaust fans illuminated by pulsing red emergency light."
        ),
        "Fuel cutoff clunk, cooling exhaust fan spooling up, crisp metallic cooling ticks.",
        "0号隔离窗 // 冷却排烟",
        "GATE 0 // COOLING CYCLE",
        "第0関門 // 冷却排煙",
        "喷嘴切断，余烬在焦黑钢壁上噼啪作响，排烟扇嗡鸣启动。",
        "Jets cut out; embers tick against heat-darkened steel as exhaust fans spin up.",
        "炎が収まり、黒ずんだ鋼壁が熱で軋む中、排煙ファンが唸りを上げる。",
        chain_prev="c_n1ep_02",
        portrait_refs=("public/portraits/reactions/chamber_purge.jpg", "public/portraits/story/n1_corridor_purge_duct.jpg"),
    ),

    # ================= 6. n2_marcus_clash (SCN-05, 4x8s = 32s) =================
    make_shot(
        "c_n2mc_01",
        "n2_marcus_clash",
        "SCN-05 / V-04",
        "booth_interrogation",
        "n2_marcus_01_window_start.jpg",
        None,
        192,
        0.35,
        76001,
        (
            "Outside Gate 0 clean blast glass under flashing amber warning light: rugged East Asian security captain Marcus Chen (40s, close-cropped dark hair, heavy brow scar, thick dark navy polar jacket with reflective shoulder trim) slams one scarred fist against the frame, rubs the reddened neural port at his neck briefly, and barks impatiently into the intercom."
        ),
        "Heavy gloved fist slamming window frame, howling storm wind, gruff impatient older male voice.",
        "V-04 // 安保队长 马库斯",
        "V-04 // CAPT. MARCUS CHEN",
        "V-04 // マーカス・チェン隊長",
        "零九，是我，陈队长！外头风口撑不住两分钟了，少拿破表吓唬我！",
        "#09, it's Captain Chen! Bulkhead won't hold two minutes—don't wave your thermal gauge at me!",
        "#09、俺だ、チェン隊長だ！外の隔壁は2分も保たんぞ、熱画像ごときでガタガタ言うな！",
        spoken_mandarin="零九，是我，陈队长！外头风口撑不住两分钟了，少拿破表吓唬我！",
        dialogue_window=("00:00.40", "00:06.80"),
        portrait_refs=("public/portraits/story/n2-4/n2_marcus_window.jpg", "public/portraits/marcus.jpg"),
    ),
    make_shot(
        "c_n2mc_02",
        "n2_marcus_clash",
        "SCN-05 / V-04",
        "booth_interrogation",
        "n2_marcus_02_lean_start.jpg",
        "n2_marcus_02_lean_end.jpg",
        192,
        0.45,
        76002,
        (
            "Tight 50mm close-up leaning toward the intercom grille: Marcus's brow scar furrows deeply; his eyes drop half a second toward his scarred knuckles before snapping back up, masking genuine concern behind gruff defensive bluster."
        ),
        "Intercom speaker slight clip on gruff older male voice, low blizzard rumble outside.",
        "V-04 // 马库斯（臭骂掩饰）",
        "V-04 // MARCUS (GRUFF)",
        "V-04 // マーカス（照れ隠し）",
        "问那两罐高能口粮干嘛？！清洁班老头咳得连拖把都拿不稳，塞两罐堵他的嘴不行吗？！",
        "Asking about those two ration tins?! That sick janitor coughed so loud it annoyed me—shoving two tins in his locker shut him up!",
        "あの食料2缶を聞いてどうする？！清掃の爺さんがゴホゴホ煩くて目障りだったから押し込んで黙らせただけだ！",
        spoken_mandarin="问那两罐高能口粮干嘛？！清洁班老头咳得连拖把都拿不稳，塞两罐堵他的嘴不行吗？！",
        dialogue_window=("00:00.40", "00:07.00"),
        portrait_refs=("public/portraits/reactions/marcus_lean_in.jpg",),
    ),
    make_shot(
        "c_n2mc_03",
        "n2_marcus_clash",
        "SCN-05 / V-04",
        "booth_interrogation",
        "n2_marcus_03_flinch_start.jpg",
        None,
        192,
        0.40,
        76003,
        (
            "Micro-shift reaction at the glass: an icy gust whips snow past Marcus's shoulder; he pulls back half an inch, jaw tightening once as he forces composure back and snaps the perimeter cipher toward the mic."
        ),
        "Howling wind burst, crisp knuckle rap on steel sill, stubborn gravelly male bark.",
        "V-04 // 马库斯",
        "V-04 // MARCUS CHEN",
        "V-04 // マーカス",
        "暗号铁锚零九！手冻没了老子用牙也把搭档拖出冷库，快拉闸！",
        "Cipher IRON-ANCHOR-09! Even if my hands freeze off I'd pull my partner out with my teeth—pull the lever!",
        "合言葉はアイアンアンカー09だ！手が千切れても相棒は引きずり出す、さっさと開けろ！",
        spoken_mandarin="暗号铁锚零九！手冻没了老子用牙也把搭档拖出冷库，快拉闸！",
        dialogue_window=("00:00.40", "00:06.60"),
        portrait_refs=("public/portraits/reactions/marcus_flinch.jpg",),
    ),
    make_shot(
        "c_n2mc_04",
        "n2_marcus_clash",
        "SCN-05 / N2_SERUM",
        "crisis_crimson",
        "n2_marcus_04_serum_start.jpg",
        "n2_marcus_04_serum_end.jpg",
        192,
        0.0,
        76004,
        (
            "Cut inside Gate 0 watchbooth as the pneumatic medical dispatch chute clanks open into the steel catch-tray: crimson emergency indicator pulses beside a single blue glass cryo-serum ampoule inside the operator first-aid box while slow camera push locks onto the vial awaiting Night 2's verdict."
        ),
        "Loud pneumatic tube clank and pressurized air hiss, tense 60Hz CRT hum, faint boiler distress chime.",
        "第 2 夜收班危机 // N2_SERUM",
        "NIGHT 2 CRISIS // LAST SERUM",
        "第2夜終了時危機 // 最後の血清",
        "话音未落，医疗滑槽骤然滑出急救请求——急救盒里只剩最后一支低温血清，锁回保命还是违规打下去？",
        "The med-chute slams: boiler room radios frost-sepsis—only one serum ampoule sits in your kit. Keep it or fire it down?",
        "気送管が鳴り響く——救急箱には最後の血清1本しか残っていない。確保するか、独断で送るか？",
        portrait_refs=("public/portraits/story/n2-4/n2_serum_tube_crisis.jpg",),
    ),

    # ================= 7. n3_storm_blackout (SCN-05, 4x8s = 32s) =================
    make_shot(
        "c_n3sb_01",
        "n3_storm_blackout",
        "SCN-05 / V-06",
        "booth_interrogation",
        "n3_ingrid_01_window_start.jpg",
        None,
        192,
        0.40,
        77001,
        (
            "Outside Gate 0 clean blast glass bathed in cold geomagnetic aurora cyan light and faint warm amber console bounce: Scandinavian psychologist Dr. Ingrid Solberg (30s blonde woman, white cable-knit turtleneck sweater beneath dark winter parka, matte natural skin) rests two fingertips gently on the sill, tilts her head smoothly, and speaks in a calm therapeutic cadence."
        ),
        "Soft gentle tap on steel frame, faint geomagnetic static hiss, velvety soothing female voice.",
        "V-06 // 心理顾问 英格丽·索尔伯格",
        "V-06 // DR. INGRID SOLBERG",
        "V-06 // イングリッド医師",
        "晚上好，零九。你的呼吸听起来很紧绷——我是索尔伯格医生，开门让我进来陪你稳住节奏好吗？",
        "Good evening, #09. Your breathing sounds tight—it's Dr. Solberg. Let me in to steady this together.",
        "こんばんは、#09。息が詰まっているわね——ソルベルグよ、中へ入れてちょうだい。",
        spoken_mandarin="晚上好，零九。你的呼吸听起来很紧绷，我是索尔伯格医生，开门让我进来陪你稳住节奏好吗？",
        dialogue_window=("00:00.45", "00:06.90"),
        portrait_refs=("public/portraits/story/n2-4/n3_ingrid_window.jpg", "public/portraits/ingrid.jpg"),
    ),
    make_shot(
        "c_n3sb_02",
        "n3_storm_blackout",
        "SCN-05 / V-06",
        "booth_interrogation",
        "n3_ingrid_02_lean_start.jpg",
        "n3_ingrid_02_lean_end.jpg",
        192,
        0.45,
        77002,
        (
            "Tight 65mm push toward the clean glass: Ingrid's serene half-smile never wavers as her eyelids lower slightly in practiced clinical warmth, calmly reframing blocking Hansen's evacuation as care while turning the guilt back onto #09."
        ),
        "Subdued static hum, silky unhurried soothing female Mandarin.",
        "V-06 // 英格丽（温柔重塑）",
        "V-06 // INGRID (REFRAMING)",
        "V-06 // イングリッド（すり替え）",
        "轻易放汉森返航是剥夺他穿越创伤的契机——你是不是把对自身岗位的内疚投射到我身上了？",
        "Letting Hansen flee robs him of resilience—aren't you projecting your own booth guilt onto me?",
        "ハンセンを帰還させるのは成長機会を奪うこと——職務の罪悪感を私に投影しているのよ。",
        spoken_mandarin="轻易放汉森返航是剥夺他穿越创伤的契机，你是不是把对自身岗位的内疚投射到我身上了？",
        dialogue_window=("00:00.40", "00:07.00"),
        portrait_refs=("public/portraits/reactions/ingrid_lean_in.jpg",),
    ),
    make_shot(
        "c_n3sb_03",
        "n3_storm_blackout",
        "SCN-05 / V-06",
        "booth_interrogation",
        "n3_ingrid_03_flinch_start.jpg",
        None,
        192,
        0.40,
        77003,
        (
            "Brief flash of cold steel beneath the gentle facade as aurora interference spikes: Ingrid's warm smile drops for half a second and her chin tightens half an inch defending her locked clinic door, then smoothly settles back into her calm license recitation."
        ),
        "Geomagnetic static spike, crisp firm clinical female tone dropping smoothly back to soft whisper.",
        "V-06 // 英格丽（边界辩护）",
        "V-06 // INGRID (BOUNDARY)",
        "V-06 // イングリッド（境界線）",
        "锁死诊室门正是健康的治疗师边界！注册号 HPR-44910-NO，把门打开吧，零九。",
        "Bolting the clinic door sets a healthy therapeutic boundary! License HPR-44910-NO—open the door, #09.",
        "診察室を施錠するのは健全な治療的境界線よ！登録番号HPR-44910-NO、扉を開けて、#09。",
        spoken_mandarin="锁死诊室门正是健康的治疗师边界！注册号HPR四四九一零NO，把门打开吧，零九。",
        dialogue_window=("00:00.40", "00:06.90"),
        portrait_refs=("public/portraits/reactions/ingrid_flinch.jpg",),
    ),
    make_shot(
        "c_n3sb_04",
        "n3_storm_blackout",
        "SCN-05 / N3_BRIBE",
        "crisis_crimson",
        "n3_ingrid_04_chute_start.jpg",
        "n3_ingrid_04_chute_end.jpg",
        192,
        0.0,
        77004,
        (
            "Cut inside Gate 0 watchbooth to the shadowed steel drop-chute during magnetic blackout: two heavy red-orange aviation fuel canisters (+2 FUEL) and a silver encrypted data chip slide clattering onto the metal tray beside the blinking amber heater gauge as cold vapor drifts across the steel sill."
        ),
        "Heavy metallic chute flap clank, two steel fuel canisters thudding into tray, struggling low heater hum.",
        "第 3 夜磁暴黑障 // N3_BRIBE",
        "NIGHT 3 CRISIS // HOLM BRIBE",
        "第3夜危機 // 副所長の賄賂",
        "磁暴盲区刚启，秘密滑槽哐当滑出两罐航空燃料（+2 FUEL）与加密芯片——收下燃料抹除档案，还是原样退回？",
        "During blackout, two aviation fuel canisters (+2 FUEL) and a cipher chip drop out—take the bribe or record Holm's name?",
        "磁気嵐の死角で燃料2缶（+2 FUEL）と暗号チップが滑り落ちた——受け取って記録を消すか、突き返すか？",
        portrait_refs=("public/portraits/story/n2-4/n3_holm_fuel_chute.jpg",),
    ),

    # ================= 8. n4_hannah_whistle (SCN-05, 4x8s = 32s) =================
    make_shot(
        "c_n4hw_01",
        "n4_hannah_whistle",
        "SCN-05 / V-08",
        "booth_interrogation",
        "n4_hannah_01_window_start.jpg",
        None,
        192,
        0.35,
        78001,
        (
            "Outside Gate 0 clean blast glass before Night 5 dawn: sharp-featured European technician Hannah Weiss (late 20s woman, black knit beanie, angular thin glasses, heavy black down parka) grips a rugged orange flight-recorder black box tight against her chest, raps the metal clasp twice on the sill, and speaks with crisp urgency."
        ),
        "Blizzard gale outside glass, sharp metal clasp tap on steel sill, rigid crisp female voice.",
        "V-08 // 维生技师 汉娜·魏斯",
        "V-08 // HANNAH WEISS",
        "V-08 // ハンナ・ヴァイス",
        "零九，我是汉娜·魏斯。我怀里是外风井违规排气的黑匣子，立刻放我进内舱封存证物！",
        "#09, Hannah Weiss. I'm holding the outer-shaft vent tamper black-box—open the lock to seal evidence!",
        "#09、ハンナ・ヴァイスよ。不正排気のブラックボックスを持っているわ、証拠保全のため開けて！",
        spoken_mandarin="零九，我是汉娜·魏斯。我怀里是外风井违规排气的黑匣子，立刻放我进内舱封存证物！",
        dialogue_window=("00:00.40", "00:06.90"),
        portrait_refs=("public/portraits/story/n2-4/n4_hannah_window.jpg", "public/portraits/hannah.jpg"),
    ),
    make_shot(
        "c_n4hw_02",
        "n4_hannah_whistle",
        "SCN-05 / V-08",
        "booth_interrogation",
        "n4_hannah_02_lean_start.jpg",
        "n4_hannah_02_lean_end.jpg",
        192,
        0.45,
        78002,
        (
            "Tight 50mm close-up leaning toward the wire-reinforced glass: Hannah presses her real badge key flat against the outer pane without blinking, jaw set firm in unyielding resolve as she refuses any private backroom deal."
        ),
        "Crisp metal key tap on frame, taut intercom hum, fierce precise female Mandarin.",
        "V-08 // 汉娜（实名检举）",
        "V-08 // HANNAH (WHISTLEBLOWER)",
        "V-08 // ハンナ（実名告発）",
        "救命之恩我拿命还，但篡改日志必须移交追责！附上我的实名密钥直发监察庭，绝不私了！",
        "I'd bleed to repay a life saved, but falsified logs go to oversight with my real badge key—zero backroom deals!",
        "命の恩は命で返すけど改ざんは許さない！実名キー付きで外部監査へ送るわ、裏取引はしない！",
        spoken_mandarin="救命之恩我拿命还，但篡改日志必须移交追责！附上我的实名密钥直发监察庭，绝不私了！",
        dialogue_window=("00:00.40", "00:07.00"),
        portrait_refs=("public/portraits/reactions/hannah_lean_in.jpg",),
    ),
    make_shot(
        "c_n4hw_03",
        "n4_hannah_whistle",
        "SCN-05 / V-08",
        "booth_interrogation",
        "n4_hannah_03_flinch_start.jpg",
        None,
        192,
        0.40,
        78003,
        (
            "Sharp Say-Do Gap micro-reaction when told Oversight itself is compromised: Hannah's pupils contract for half a beat and her gloved knuckles tighten white around the orange recorder strap, swallowing one sharp breath before snapping her chin up even fiercer."
        ),
        "Short caught breath, white-knuckle plastic strap creak on orange recorder, explosive fierce female resolve.",
        "V-08 // 汉娜（拆退路真话）",
        "V-08 // HANNAH (SCORCHED EARTH)",
        "V-08 // ハンナ（対決）",
        "监察署也是脏的？！开内门，我拿这盘原始录音当着全站幸存者的面挨个对质！",
        "Oversight is dirty too?! Open this door and I'll play the raw tape in front of every survivor!",
        "監察局もグルなのね？！扉を開けて、生存者全員の前で生録音を突きつけてやる！",
        spoken_mandarin="监察署也是脏的？！开内门，我拿这盘原始录音当着全站幸存者的面挨个对质！",
        dialogue_window=("00:00.40", "00:07.00"),
        portrait_refs=("public/portraits/reactions/hannah_flinch.jpg",),
    ),
    make_shot(
        "c_n4hw_04",
        "n4_hannah_whistle",
        "SCN-05 / N4_COMMANDER",
        "crisis_crimson",
        "n4_hannah_04_telex_start.jpg",
        "n4_hannah_04_blackout_end.jpg",
        192,
        0.0,
        78004,
        (
            "Cut inside Gate 0 booth as the dot-matrix teletype clatters out Commander Lindqvist's red-stamped pre-departure liability paper (keep paper surface clean with zero added extra words); "
            "overhead tungsten lamp flickers violently twice and snaps completely off as the main breaker trips, plunging the booth into deep dark emergency red LED glow."
        ),
        "Rapid dot-matrix teletype clatter, sharp circuit breaker trip clack, overhead lights dying into dark power-down whine.",
        "ORD-OS // 电网跳闸 · 第 5 夜降临",
        "MAIN GRID TRIP // NIGHT 5 BEGINS",
        "主電源遮断 // 第5夜へ",
        "黎明前夕，站长追责电传刚刚打完，全站主电网轰然跳闸——第 5 夜降临！",
        "Just as Commander Lindqvist's liability telex finishes printing, the main grid trips dark—Night 5 begins.",
        "基地長の責任電文が印字された直後、主電源が落ち暗転する——第5夜が始まる。",
        portrait_refs=("public/portraits/story/n2-4/n4_lindqvist_telex.jpg", "public/portraits/story/n5/n5_booth_red_blackout.jpg"),
    ),

    # ================= 9. n5_four_doors_ultimatum (SCN-06 / n5_final_mirror, 3x8s = 24s) =================
    make_shot(
        "c_n5fd_01",
        "n5_four_doors_ultimatum",
        "SCN-06 / N5_CHOICE",
        "crisis_crimson",
        "n5_four_doors_01_console_start.jpg",
        "n5_four_doors_01_glass_end.jpg",
        192,
        0.0,
        79001,
        (
            "Inside crimson-lit Gate 0 watchbooth: four stark verdict indicator lights ignite sequentially across the steel ORD-OS console beside the heavy purge lever and master hatch key as the camera glides smoothly toward the clean unobstructed blast pane where the #09 double waits motionless outside."
        ),
        "Four rhythmic terminal lock chimes, deep diesel sub-pump hum far below, tense blizzard silence.",
        "ORD-OS // 四道终局之门",
        "ORD-OS // FOUR FINAL DOORS",
        "ORD-OS // 4つの終局扉",
        "四道终局门在红色控制台上逐一点亮：认账登艇、让位入雪、零差同化、还是以人性的裂痕作证？",
        "Four final doors ignite across the red console: Own It, Step Out, Mirror, or Witness.",
        "赤い操作盤に4つの終局が灯る——引き受け、入れ替わり、鏡像、あるいは証人。",
        portrait_refs=("public/portraits/story/n5/n5_booth_red_blackout.jpg", "public/portraits/story/n5/n5_mirror_closeup.jpg"),
    ),
    make_shot(
        "c_n5fd_02",
        "n5_four_doors_ultimatum",
        "SCN-06 / N5_CHOICE",
        "crisis_crimson",
        "n5_four_doors_02_double_start.jpg",
        None,
        192,
        0.45,
        79002,
        (
            "Tight 50mm close-up across the clean blast glass: your identical hooded #09 double places both gloved palms softly against the outer window sill, eyes calm and unblinking beneath crimson strobe bounce as he delivers the 06:00 Nautilus-0 ultimatum in clear Mandarin."
        ),
        "Gloved palms resting on steel sill, quiet storm hum, eerily calm steady male voice.",
        "窗外替身 #09 // 最终逼问",
        "DOUBLE #09 // ULTIMATUM",
        "窓外の影 #09 // 最後の選択",
        "「鹦鹉螺零号六点解缆。离开还是留在这里的，今天只能有一个零九。」",
        "\"Nautilus-0 unmoors at 06:00. Only one Operator #09 leaves—or stays—today.\"",
        "「ノーチラス0号は6時に出航する。今日ここを去るのも残るのも、#09は一人だけだ。」",
        spoken_mandarin="鹦鹉螺零号六点解缆。离开还是留在这里的，今天只能有一个零九。",
        dialogue_window=("00:00.40", "00:06.60"),
        portrait_refs=("public/portraits/story/n5/n5_mirror_closeup.jpg", "public/portraits/operator09.jpg"),
    ),
    make_shot(
        "c_n5fd_03",
        "n5_four_doors_ultimatum",
        "SCN-06 / N5_CHOICE",
        "crisis_crimson",
        "n5_four_doors_02_double_start.jpg",
        "n5_four_doors_03_lever_end.jpg",
        192,
        0.40,
        79003,
        (
            "Seamless 50mm to 35mm pull-back across the clean crimson glass into the foreground booth console: as the #09 double tilts his head slightly with a faint composed half-smile and finishes speaking, focus shifts cleanly onto Operator #09's gloved hand hovering inches above the heavy steel purge and hydraulic door levers."
        ),
        "Chilling serene male voice fading over heavy heartbeat thump and crisp lever tension.",
        "抉择时刻 // 拉响最终闸门",
        "FINAL CHOICE // PULL THE LEVER",
        "最後の決断 // レバーを引け",
        "「烧掉我、把席位让给我，还是打开门迎我进去？伸手拉闸吧。」",
        "\"Burn me, yield your seat to me, or unlatch the hydraulic door? Reach for the lever.\"",
        "「私を焼くか、席を譲るか、それとも扉を開けて迎え入れるか？レバーに手を伸ばせ。」",
        spoken_mandarin="烧掉我、把席位让给我，还是打开门迎我进去？伸手拉闸吧。",
        dialogue_window=("00:00.40", "00:06.40"),
        chain_prev="c_n5fd_02",
        portrait_refs=("public/portraits/story/n5/n5_mirror_closeup.jpg", "public/portraits/story/n5/n5_booth_red_blackout.jpg"),
    ),
]

PILOT_SHOT_IDS = {"c_ep0_01", "c_n5mc_03"}


def sh(cmd: str, check: bool = True) -> int:
    print(f"$ {cmd}", flush=True)
    return subprocess.run(cmd, shell=True, check=check).returncode


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def probe_image_dims(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image

        with Image.open(path) as im:
            return im.size
    except Exception:
        try:
            out = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=s=x:p=0",
                    str(path),
                ],
                text=True,
            ).strip()
            w_s, h_s = out.split("x")
            return int(w_s), int(h_s)
        except Exception:
            return None


def resolve_keyframe_path(rel_path: str, keyframes_dir: Path | None = None) -> Path | None:
    fname = Path(rel_path).name
    candidates: list[Path] = []
    if keyframes_dir is not None:
        candidates.append(keyframes_dir / fname)
    candidates.extend(
        [
            Path.cwd() / rel_path,
            REPO_ROOT / rel_path,
            Path("/content/c-tier-keyframes") / fname,
            Path("/content/videos/c-tier-keyframes") / fname,
        ]
    )
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


def collect_unique_keyframes() -> list[dict]:
    seen: dict[str, dict] = {}
    for s in SHOTS:
        for role, key in (("first_frame_img", "first_frame_img"), ("last_frame_img", "last_frame_img")):
            rel = s.get(key)
            if not rel:
                continue
            entry = seen.setdefault(
                rel,
                {
                    "path": rel,
                    "reels": [],
                    "shots": [],
                    "roles": [],
                    "portrait_refs": [],
                },
            )
            if s["reel"] not in entry["reels"]:
                entry["reels"].append(s["reel"])
            entry["shots"].append(f"{s['id']}:{role}")
            if role not in entry["roles"]:
                entry["roles"].append(role)
            for ref in s.get("portrait_refs", []):
                if ref not in entry["portrait_refs"]:
                    entry["portrait_refs"].append(ref)
    return list(seen.values())


def list_slate() -> None:
    total_frames = sum(int(s["length"]) for s in SHOTS)
    lf_count = sum(1 for s in SHOTS if s.get("last_frame_img"))
    unique_kfs = collect_unique_keyframes()

    print(
        f"C-Tier Upgrade Slate: {len(REEL_ORDER)} reels | {len(SHOTS)} shots | "
        f"~{total_frames / 24.0:.2f}s est | last_frame_img={lf_count}/{len(SHOTS)} ({lf_count / len(SHOTS) * 100:.1f}%) | "
        f"unique_keyframes={len(unique_kfs)}\n"
    )
    print("=== REEL -> R2 MAP ===")
    for rid in REEL_ORDER:
        r_shots = [s for s in SHOTS if s["reel"] == rid]
        r_sec = sum(int(s["length"]) for s in r_shots) / 24.0
        print(f"  {rid:28s} -> {REEL_R2_MAP[rid]:38s} | {len(r_shots)} shots | {r_sec:5.2f}s")

    print("\n=== SHOTS ===")
    for s in SHOTS:
        print(
            f"[{s['id']}] reel={s['reel']} ({s['scene_code']}) | "
            f"{s['length']}f ({s['length'] / 24.0:.2f}s) | preset={s['look_preset']} | seed={s['seed']}"
        )
        print(f"  first_frame_img : {s['first_frame_img']}")
        print(f"  last_frame_img  : {s['last_frame_img']}")
        if s["chain_prev"]:
            print(f"  chain_prev      : {s['chain_prev']}")
        if s["portrait_refs"]:
            print(f"  portrait_refs   : {', '.join(s['portrait_refs'])}")
        print(f"  prompt          : {s['prompt']}\n")


def run_check(keyframes_dir: Path | None, strict_keyframes: bool) -> int:
    assert REEL_ORDER, "REEL_ORDER must not be empty"
    assert len(REEL_ORDER) == len(set(REEL_ORDER)), "Duplicate reels in REEL_ORDER"
    assert set(REEL_ORDER) == set(REEL_R2_MAP.keys()), "REEL_ORDER must match REEL_R2_MAP keys"
    assert {s["reel"] for s in SHOTS} == set(REEL_ORDER), "SHOTS reels must equal REEL_ORDER"
    assert len([s["id"] for s in SHOTS]) == len({s["id"] for s in SHOTS}), "Duplicate shot IDs"

    seen_ids: set[str] = set()
    by_id: dict[str, dict] = {}
    prev_global: dict | None = None
    prev_by_reel: dict[str, dict] = {}
    snapbacks: list[str] = []

    non_speech_violations: list[tuple[str, list[str]]] = []
    mandarin_tag_shots: list[str] = []
    glass_fx_mentions = 0

    for s in SHOTS:
        sid = s["id"]
        rid = s["reel"]
        cp = s.get("chain_prev")
        if cp:
            assert cp in seen_ids, f"{sid} chain_prev '{cp}' not seen earlier"
            assert by_id[cp]["reel"] == rid, f"{sid} chain_prev '{cp}' crosses reels"
        raw_img = s.get("raw_img")
        prev_in_reel = prev_by_reel.get(rid)
        if prev_in_reel and prev_in_reel.get("raw_img") == raw_img and not cp:
            snapbacks.append(f"[intra:{rid}] {prev_in_reel['id']} -> {sid} ({raw_img})")
        if prev_global and prev_global["reel"] != rid and prev_global.get("raw_img") == raw_img and not cp:
            snapbacks.append(f"[inter:{prev_global['reel']}->{rid}] {prev_global['id']} -> {sid} ({raw_img})")

        prompt = s["prompt"]
        if re.search(r"(crack|cracked|shatter|charred|scorch|frost|frosted|static snow|glitch)", prompt, re.I):
            glass_fx_mentions += 1

        has_dialogue = "<d>" in prompt or "Speaking clearly in natural Mandarin" in prompt
        errs = check_prompt_flow_hygiene(prompt, has_dialogue=has_dialogue)
        filtered_errs: list[str] = []
        for e in errs:
            if e == "minimax_legacy_tokens: <d>[Mandarin]":
                mandarin_tag_shots.append(sid)
            else:
                filtered_errs.append(e)
        if filtered_errs:
            non_speech_violations.append((sid, filtered_errs))

        seen_ids.add(sid)
        by_id[sid] = s
        prev_by_reel[rid] = s
        prev_global = s

    assert not snapbacks, f"Snap-backs detected: {snapbacks}"
    assert not non_speech_violations, f"Prompt hygiene violations: {non_speech_violations}"

    lf_count = sum(1 for s in SHOTS if s.get("last_frame_img"))
    lf_pct = lf_count / len(SHOTS) * 100.0
    assert lf_pct >= 40.0, f"last_frame_img coverage {lf_pct:.1f}% < 40.0%"

    unique_kfs = collect_unique_keyframes()
    present_kfs: list[tuple[str, tuple[int, int] | None]] = []
    missing_kfs: list[str] = []
    bad_dims: list[str] = []

    for kf in unique_kfs:
        resolved = resolve_keyframe_path(kf["path"], keyframes_dir=keyframes_dir)
        if resolved is None:
            missing_kfs.append(kf["path"])
        else:
            dims = probe_image_dims(resolved)
            present_kfs.append((kf["path"], dims))
            if dims != (1280, 720):
                bad_dims.append(f"{kf['path']} ({dims})")

    total_frames = sum(int(s["length"]) for s in SHOTS)
    print(
        f"[CHECK PASS] reels={len(REEL_ORDER)} | shots={len(SHOTS)} | est_dur={total_frames / 24.0:.2f}s | "
        f"snap_backs=0 | last_frame_img={lf_count}/{len(SHOTS)} ({lf_pct:.1f}%)"
    )
    print(
        f"[HYGIENE] hardware/negative/movie/melodrama/subtitle violations=0 | "
        f"glass_fx_mentions={glass_fx_mentions} | mandarin_lip_sync_shots={len(mandarin_tag_shots)}/{len(SHOTS)}"
    )
    print(
        f"[KEYFRAMES] unique={len(unique_kfs)} | present={len(present_kfs)} | "
        f"missing={len(missing_kfs)} | non_1280x720={len(bad_dims)}"
    )
    if missing_kfs and strict_keyframes:
        print("Missing keyframe files:", file=sys.stderr)
        for p in missing_kfs:
            print(f"  - {p}", file=sys.stderr)
        return 1
    if bad_dims and strict_keyframes:
        print("Non-1280x720 keyframe files:", file=sys.stderr)
        for p in bad_dims:
            print(f"  - {p}", file=sys.stderr)
        return 1
    return 0


def fetch_inputs(keyframes_dir: Path | None = None) -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_DIR.mkdir(parents=True, exist_ok=True)

    for kf in collect_unique_keyframes():
        rel = kf["path"]
        fname = Path(rel).name
        src_p = resolve_keyframe_path(rel, keyframes_dir=keyframes_dir)
        if src_p is None:
            raise FileNotFoundError(
                f"Missing required keyframe '{rel}'. Ensure videos/c-tier-keyframes/ is synced or pass --keyframes-dir."
            )
        mat_p = INPUT_DIR / f"h3_1344_{fname}"
        if not mat_p.exists() or mat_p.stat().st_size < 4096:
            sh(
                f'ffmpeg -y -v error -i "{src_p}" '
                f'-vf "scale=1344:768:force_original_aspect_ratio=increase,crop=1344:768" '
                f'-q:v 2 "{mat_p}"'
            )


def detect_gpu_profile() -> tuple[str, float, int, str, list[str]]:
    out = (
        subprocess.check_output(
            "nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv,noheader,nounits",
            shell=True,
            text=True,
        )
        .strip()
        .splitlines()[0]
    )
    parts = [p.strip() for p in out.split(",")]
    gpu_name = parts[0]
    cc = float(parts[1])
    vram_mb = int(float(parts[2]))
    clip_spec = CLIP_NVFP4 if cc >= 10.0 else CLIP_INT8
    clip_filename = Path(clip_spec[0]).name

    comfy_flags = ["--listen", "127.0.0.1", "--port", "8188", "--disable-mmap", "--fast"]
    if vram_mb >= 88000:
        comfy_flags.append("--highvram")
    elif vram_mb < 70000:
        comfy_flags.append("--lowvram")

    print(
        f"[GPU] {gpu_name} | cc={cc} | VRAM={vram_mb} MiB | CLIP={clip_filename} | flags={' '.join(comfy_flags)}",
        flush=True,
    )
    return gpu_name, cc, vram_mb, clip_filename, comfy_flags


def setup_env(keyframes_dir: Path | None = None) -> tuple[str, float, int, str, list[str]]:
    print("=== [1/4] GPU, ComfyUI & MiniMax-H3 Weights Setup ===", flush=True)
    gpu_profile = detect_gpu_profile()
    cc = gpu_profile[1]
    sh("apt-get update -qq && apt-get install -y -qq aria2 ffmpeg >/dev/null")

    if not (COMFY_DIR / "main.py").exists():
        sh(f"git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git {COMFY_DIR}")

    sh(
        f"if command -v uv >/dev/null 2>&1; then "
        f"uv pip install --system -q -r {COMFY_DIR}/requirements.txt imageio-ffmpeg einops accelerate soundfile librosa; "
        f"else pip install -q -r {COMFY_DIR}/requirements.txt imageio-ffmpeg einops accelerate soundfile librosa; fi"
    )

    clip_spec = CLIP_NVFP4 if cc >= 10.0 else CLIP_INT8
    active_models = [*BASE_MODELS, clip_spec]
    aria_lines = []
    for rel, url in active_models:
        dst = COMFY_DIR / "models" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.stat().st_size > 10_000_000:
            print(f"[SKIP] Model exists: {rel}", flush=True)
            continue
        aria_lines.append(f"{url}\n  dir={dst.parent}\n  out={dst.name}\n")

    if aria_lines:
        print(f"=== [2/4] Downloading {len(aria_lines)} MiniMax-H3 fl2va Weights via aria2c ===", flush=True)
        Path("/tmp/hf_c_tier_h3.txt").write_text("".join(aria_lines))
        sh(
            "aria2c -i /tmp/hf_c_tier_h3.txt -j 6 -x 16 -s 16 -k 16M "
            "--file-allocation=none --continue=true --console-log-level=error --summary-interval=10"
        )

    fetch_inputs(keyframes_dir=keyframes_dir)
    return gpu_profile


def ensure_comfyui(flags: list[str]) -> dict:
    try:
        urllib.request.urlopen(f"{API_URL}/system_stats", timeout=2)
        print("[OK] ComfyUI already alive on 127.0.0.1:8188", flush=True)
    except Exception:
        print(f"=== [3/4] Starting ComfyUI (flags={' '.join(flags)}) ===", flush=True)
        log_f = open("/tmp/comfyui.log", "w")
        subprocess.Popen(
            ["python3", "main.py", *flags],
            cwd=str(COMFY_DIR),
            stdout=log_f,
            stderr=subprocess.STDOUT,
        )
        ready = False
        for _ in range(90):
            try:
                urllib.request.urlopen(f"{API_URL}/system_stats", timeout=2)
                ready = True
                break
            except Exception:
                time.sleep(2)
        if not ready:
            raise RuntimeError(
                "ComfyUI startup timeout:\n" + Path("/tmp/comfyui.log").read_text(errors="ignore")[-2000:]
            )
        print("[OK] ComfyUI API ready!", flush=True)

    obj_info = json.loads(urllib.request.urlopen(f"{API_URL}/object_info", timeout=15).read().decode())
    i2v_schema = obj_info.get("MiniMaxH3ImageToVideo", {})
    print("[SCHEMA] MiniMaxH3ImageToVideo inputs:", json.dumps(i2v_schema.get("input", {})), flush=True)
    return obj_info


def build_fl2va_workflow(
    obj_info: dict,
    shot: dict,
    clip_filename: str,
    first_frame_name: str | None = None,
    use_last_frame: bool = True,
) -> dict:
    i2v_meta = obj_info.get("MiniMaxH3ImageToVideo", {}).get("input", {})
    i2v_all_keys = set(i2v_meta.get("required", {}).keys()) | set(i2v_meta.get("optional", {}).keys())
    has_sigma_tail = "MiniMaxH3SigmasTail" in obj_info
    has_sep_av = "LTXVSeparateAVLatent" in obj_info
    ff_img = first_frame_name or shot["img"]

    wf: dict = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "minimax_h3_fl2va_pruned_fp8_scaled.safetensors",
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["1", 0],
                "lora_name": "h3-realism-people-t2v-i2v-r2v.safetensors",
                "strength_model": 0.75,
            },
        },
        "3": {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["2", 0],
                "lora_name": "minimax-h3-facial-realism-closeup-cp2000.safetensors",
                "strength_model": float(shot["closeup_lora"]),
            },
        },
        "4": {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "model": ["3", 0],
                "lora_name": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
                "strength_model": 0.85,
            },
        },
        "5": {
            "class_type": "MiniMaxH3SigmaShift",
            "inputs": {"model": ["4", 0], "shift_video": 12.0, "shift_audio": 3.0},
        },
        "6": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": clip_filename,
                "type": "minimax",
                "device": "default",
            },
        },
        "7": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"},
        },
        "8": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"},
        },
        "10": {
            "class_type": "LoadImage",
            "inputs": {"image": ff_img},
        },
    }

    i2v_inputs: dict = {
        "clip": ["6", 0],
        "vae": ["7", 0],
        "prompt": shot["prompt"],
        "width": 1344,
        "height": 768,
        "length": int(shot["length"]),
    }
    if "audio_vae" in i2v_all_keys:
        i2v_inputs["audio_vae"] = ["8", 0]
    if "first_frame" in i2v_all_keys:
        i2v_inputs["first_frame"] = ["10", 0]
    elif "image" in i2v_all_keys:
        i2v_inputs["image"] = ["10", 0]

    lf_img = shot.get("comfy_last_frame_img")
    if use_last_frame and lf_img and "last_frame" in i2v_all_keys:
        wf["11"] = {"class_type": "LoadImage", "inputs": {"image": lf_img}}
        i2v_inputs["last_frame"] = ["11", 0]

    wf["20"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": i2v_inputs}
    wf["22"] = {
        "class_type": "BasicScheduler",
        "inputs": {"model": ["5", 0], "scheduler": "simple", "steps": 10, "denoise": 1.0},
    }
    sig_node = ["22", 0]
    if has_sigma_tail:
        wf["23"] = {
            "class_type": "MiniMaxH3SigmasTail",
            "inputs": {"sigmas": sig_node, "tail_steps": 3, "strength": 0.5},
        }
        sig_node = ["23", 0]

    wf["24"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}}
    wf["25"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": int(shot["seed"])}}
    wf["26"] = {"class_type": "BasicGuider", "inputs": {"model": ["5", 0], "conditioning": ["20", 0]}}
    wf["27"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {
            "noise": ["25", 0],
            "guider": ["26", 0],
            "sampler": ["24", 0],
            "sigmas": sig_node,
            "latent_image": ["20", 1],
        },
    }

    if has_sep_av:
        wf["30"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["27", 0]}}
        vid_latent, aud_latent = ["30", 0], ["30", 1]
    else:
        vid_latent, aud_latent = ["27", 0], ["27", 0]

    wf["31"] = {"class_type": "VAEDecode", "inputs": {"samples": vid_latent, "vae": ["7", 0]}}
    wf["32"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": aud_latent, "vae": ["8", 0]}}
    wf["34"] = {
        "class_type": "CreateVideo",
        "inputs": {"images": ["31", 0], "audio": ["32", 0], "fps": 24.0},
    }
    wf["35"] = {
        "class_type": "SaveVideo",
        "inputs": {
            "video": ["34", 0],
            "filename_prefix": f"c_tier_{shot['id']}",
            "format": "mp4",
            "codec": "h264",
        },
    }
    return wf


def submit_and_wait(wf: dict, shot_id: str) -> Path:
    payload = json.dumps({"prompt": wf}).encode("utf-8")
    req = urllib.request.Request(
        f"{API_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} on {shot_id}: {e.read().decode(errors='ignore')}") from e
    if resp.get("node_errors"):
        raise RuntimeError(f"Node error on {shot_id}: {json.dumps(resp['node_errors'])}")

    pid = resp["prompt_id"]
    t0 = time.time()
    print(f"🎬 [{shot_id}] Queued prompt_id={pid}", flush=True)
    while True:
        time.sleep(3)
        hist = json.loads(urllib.request.urlopen(f"{API_URL}/history/{pid}", timeout=15).read().decode())
        if pid in hist:
            entry = hist[pid]
            st = entry.get("status", {})
            if st.get("status_str") == "error":
                comfy_tail = Path("/tmp/comfyui.log").read_text(errors="ignore")[-1500:] if Path("/tmp/comfyui.log").exists() else ""
                print(f"=== COMFY ERROR LOG TAIL ({shot_id}) ===\n{comfy_tail}", flush=True)
                raise RuntimeError(f"Execution error on {shot_id}: {json.dumps(st)}")
            candidates = sorted(OUTPUT_DIR.rglob(f"c_tier_{shot_id}*.mp4"), key=lambda p: p.stat().st_mtime)
            if not candidates:
                outputs = entry.get("outputs", {})
                for node_out in outputs.values():
                    for item in node_out.get("videos", []) + node_out.get("gifs", []):
                        sub = item.get("subfolder", "")
                        fn = item.get("filename", "")
                        cand = OUTPUT_DIR / sub / fn if sub else OUTPUT_DIR / fn
                        if cand.exists():
                            candidates.append(cand)
            if not candidates:
                raise RuntimeError(f"No MP4 found for {shot_id} after completion")
            dst = SHOTS_DIR / f"{shot_id}.mp4"
            shutil.copy2(candidates[-1], dst)
            if drive_ready():
                DRIVE_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, DRIVE_SHOTS_DIR / f"{shot_id}.mp4")
            print(f"✅ [{shot_id}] Done in {time.time() - t0:.1f}s ({dst.stat().st_size / 1024:.0f} KB)", flush=True)
            return dst


def extract_chain_first_frame(prev_shot_id: str, cur_shot_id: str) -> str:
    prev_mp4 = SHOTS_DIR / f"{prev_shot_id}.mp4"
    if (not prev_mp4.exists() or prev_mp4.stat().st_size <= 150_000) and drive_ready():
        cand = DRIVE_SHOTS_DIR / f"{prev_shot_id}.mp4"
        if cand.exists() and cand.stat().st_size > 150_000:
            shutil.copy2(cand, prev_mp4)
    if not prev_mp4.exists() or prev_mp4.stat().st_size <= 150_000:
        raise RuntimeError(f"Missing chain_prev source shot: {prev_shot_id}")
    chain_name = f"h3_chain_{cur_shot_id}.jpg"
    chain_path = INPUT_DIR / chain_name
    sh(
        f'ffmpeg -y -v error -sseof -0.06 -i "{prev_mp4}" -frames:v 1 '
        f'-vf "scale=1344:768:force_original_aspect_ratio=increase,crop=1344:768" '
        f'-q:v 2 "{chain_path}"'
    )
    return chain_name


def run_render(pilot_only: bool, keyframes_dir: Path | None = None) -> None:
    _, _, vram_mb, clip_filename, comfy_flags = setup_env(keyframes_dir=keyframes_dir)
    obj_info = ensure_comfyui(comfy_flags)
    targets = [s for s in SHOTS if (not pilot_only or s["id"] in PILOT_SHOT_IDS)]
    print(f"=== [4/4] Rendering {len(targets)} MiniMax-H3 C-Tier Shots (pilot={pilot_only}) ===", flush=True)
    for idx, shot in enumerate(targets, 1):
        out_p = SHOTS_DIR / f"{shot['id']}.mp4"
        if (not out_p.exists() or out_p.stat().st_size <= 150_000) and drive_ready():
            drv_p = DRIVE_SHOTS_DIR / f"{shot['id']}.mp4"
            if drv_p.exists() and drv_p.stat().st_size > 150_000:
                shutil.copy2(drv_p, out_p)
                print(f"☁️ [{idx}/{len(targets)}] Restored {shot['id']} from Drive ({out_p.stat().st_size // 1024} KB)", flush=True)
        if out_p.exists() and out_p.stat().st_size > 150_000:
            print(f"↷ [{idx}/{len(targets)}] Skip existing {shot['id']} ({out_p.stat().st_size // 1024} KB)", flush=True)
            continue

        first_frame_override = None
        if shot.get("chain_prev"):
            first_frame_override = extract_chain_first_frame(shot["chain_prev"], shot["id"])
            print(f"🔗 [{idx}/{len(targets)}] Chained {shot['chain_prev']} end-frame -> {shot['id']} first_frame", flush=True)

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                cur = dict(shot)
                if vram_mb < 70000 and cur["length"] > 192:
                    cur["length"] = 192
                cur["seed"] = shot["seed"] + attempt * 100
                wf = build_fl2va_workflow(
                    obj_info,
                    cur,
                    clip_filename,
                    first_frame_name=first_frame_override,
                    use_last_frame=(attempt == 0),
                )
                submit_and_wait(wf, shot["id"])
                last_err = None
                break
            except Exception as err:
                last_err = err
                print(f"⚠️ [{shot['id']}] attempt {attempt + 1}/3 failed: {err}", flush=True)
                time.sleep(3)
        if last_err:
            raise RuntimeError(f"Failed shot {shot['id']}: {last_err}")
    print("PILOT_DONE" if pilot_only else f"ALL_{len(SHOTS)}_SHOTS_DONE", flush=True)


def stitch_reels(shots_dir: Path | None = None, final_dir: Path | None = None) -> None:
    s_dir = shots_dir or SHOTS_DIR
    f_dir = final_dir or FINAL_DIR
    shot_reels = {s["reel"] for s in SHOTS}
    assert shot_reels == set(REEL_ORDER), f"Orphaned reel(s): {shot_reels - set(REEL_ORDER)}"

    f_dir.mkdir(parents=True, exist_ok=True)
    posters_dir = f_dir / "posters"
    posters_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}
    tmp_dir = Path("/tmp/c_tier_stitch_tmp")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    total_sec = 0.0
    for reel_id in REEL_ORDER:
        reel_shots = [s for s in SHOTS if s["reel"] == reel_id]
        if drive_ready():
            s_dir.mkdir(parents=True, exist_ok=True)
            for s in reel_shots:
                loc = s_dir / f"{s['id']}.mp4"
                drv = DRIVE_SHOTS_DIR / f"{s['id']}.mp4"
                if (not loc.exists() or loc.stat().st_size <= 150_000) and drv.exists() and drv.stat().st_size > 150_000:
                    shutil.copy2(drv, loc)
        missing = [s["id"] for s in reel_shots if not (s_dir / f"{s['id']}.mp4").exists()]
        if missing:
            raise RuntimeError(f"Cannot stitch {reel_id}; missing shots: {missing}")

        norm_parts: list[Path] = []
        cues: list[dict] = []
        t_cursor = 0.0
        prev_sid: str | None = None

        for s in reel_shots:
            src_mp4 = s_dir / f"{s['id']}.mp4"
            raw_dur = probe_duration(src_mp4)
            trim_ss = "-ss 0.042 " if (prev_sid and s.get("chain_prev") == prev_sid and raw_dur > 1.5) else ""
            eff_dur = max(0.2, raw_dur - (0.042 if trim_ss else 0.0))
            norm_p = tmp_dir / f"{s['id']}_norm.mp4"
            af_edge = f"afade=t=in:st=0:d=0.04,afade=t=out:st={max(0.05, eff_dur - 0.04):.3f}:d=0.04"
            vf = "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24,format=yuv420p"
            af = f"highpass=f=70,acompressor=threshold=-18dB:ratio=2.5:attack=5:release=60,{af_edge},aresample=48000"

            sh(
                f'ffmpeg -y -v error {trim_ss}-i "{src_mp4}" -vf "{vf}" -af "{af}" '
                f'-ar 48000 -ac 2 -c:v libx264 -preset fast -crf 20 -c:a aac -b:a 160k "{norm_p}"'
            )
            norm_dur = probe_duration(norm_p)
            cues.append(
                {
                    "startSec": round(t_cursor, 2),
                    "endSec": round(t_cursor + norm_dur, 2),
                    "speaker": s["speaker"],
                    "text": s["text"],
                }
            )
            t_cursor += norm_dur
            norm_parts.append(norm_p)
            prev_sid = s["id"]

        concat_txt = tmp_dir / f"{reel_id}_concat.txt"
        concat_txt.write_text("".join(f"file '{p}'\n" for p in norm_parts))
        concat_raw_p = tmp_dir / f"{reel_id}_rawcat.mp4"
        sh(f'ffmpeg -y -v error -f concat -safe 0 -i "{concat_txt}" -c copy "{concat_raw_p}"')

        raw_cat_dur = probe_duration(concat_raw_p)
        fade_in_d, fade_out_d = REEL_FADES.get(reel_id, (0.0, 0.0))
        vf_fades = []
        af_fades = ["loudnorm=I=-14:TP=-1.5:LRA=8"]
        if fade_in_d > 0:
            vf_fades.append(f"fade=t=in:st=0:d={fade_in_d:.2f}")
            af_fades.append(f"afade=t=in:st=0:d={fade_in_d:.2f}")
        if fade_out_d > 0 and raw_cat_dur > fade_out_d + 0.5:
            out_st = raw_cat_dur - fade_out_d
            vf_fades.append(f"fade=t=out:st={out_st:.3f}:d={fade_out_d:.2f}")
            af_fades.append(f"afade=t=out:st={out_st:.3f}:d={fade_out_d:.2f}")

        vf_arg = f'-vf "{",".join(vf_fades)},format=yuv420p" ' if vf_fades else "-pix_fmt yuv420p "
        af_str = ",".join(af_fades)
        merged_p = tmp_dir / f"{reel_id}_merged.mp4"
        sh(
            f'ffmpeg -y -v error -i "{concat_raw_p}" '
            f'-c:v libx264 -preset medium -crf 22 {vf_arg}'
            f'-af "{af_str}" -ar 48000 -ac 2 -c:a aac -b:a 128k '
            f'-movflags +faststart "{merged_p}"'
        )
        final_p = f_dir / f"{reel_id}.mp4"
        shutil.move(str(merged_p), str(final_p))
        poster_t = 0.90 if fade_in_d > 0 else 0.25
        poster_p = posters_dir / f"{reel_id}.jpg"
        sh(f'ffmpeg -y -v error -ss {poster_t:.2f} -i "{final_p}" -frames:v 1 -q:v 2 "{poster_p}"')

        final_dur = probe_duration(final_p)
        if cues:
            cues[-1]["endSec"] = round(final_dur, 2)
        total_sec += final_dur
        manifest[reel_id] = {
            "r2Key": REEL_R2_MAP[reel_id],
            "durationSec": round(final_dur, 2),
            "roundedDurationSec": int(round(final_dur)),
            "cues": cues,
        }
        print(
            f"🎞️ Stitched {reel_id:28s} | {final_dur:6.2f}s | {final_p.stat().st_size / (1024 * 1024):5.2f} MB | {len(cues)} cues",
            flush=True,
        )

    man_path = f_dir / MANIFEST_NAME
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if drive_ready():
        DRIVE_FINAL_DIR.mkdir(parents=True, exist_ok=True)
        (DRIVE_FINAL_DIR / "posters").mkdir(parents=True, exist_ok=True)
        for p in f_dir.iterdir():
            if p.is_file():
                shutil.copy2(p, DRIVE_FINAL_DIR / p.name)
        for p in posters_dir.iterdir():
            if p.is_file():
                shutil.copy2(p, DRIVE_FINAL_DIR / "posters" / p.name)
    print(
        f"\nSTITCH_COMPLETE | total={total_sec:.2f}s ({int(total_sec // 60):02d}:{total_sec % 60:05.2f}) | manifest={man_path}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=["list", "check", "pilot", "all", "stitch"],
        required=True,
    )
    parser.add_argument(
        "--keyframes-dir",
        type=Path,
        default=None,
        help="Optional override directory containing 1280x720 c-tier keyframe images",
    )
    parser.add_argument(
        "--strict-keyframes",
        action="store_true",
        help="In --mode check, exit non-zero if any keyframe file is missing or not 1280x720",
    )
    parser.add_argument("--shots-dir", type=Path, default=None, help="Optional override for --mode stitch input shots")
    parser.add_argument("--final-dir", type=Path, default=None, help="Optional override for --mode stitch output dir")
    args = parser.parse_args()

    if args.mode == "list":
        list_slate()
    elif args.mode == "check":
        raise SystemExit(run_check(keyframes_dir=args.keyframes_dir, strict_keyframes=args.strict_keyframes))
    elif args.mode == "pilot":
        run_render(pilot_only=True, keyframes_dir=args.keyframes_dir)
    elif args.mode == "all":
        run_render(pilot_only=False, keyframes_dir=args.keyframes_dir)
    else:
        stitch_reels(shots_dir=args.shots_dir, final_dir=args.final_dir)


if __name__ == "__main__":
    main()

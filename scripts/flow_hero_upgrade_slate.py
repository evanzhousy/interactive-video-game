#!/usr/bin/env python3
"""
Phase 1 Google Flow Hero Upgrade Slate (80/20 Hybrid Dual-Engine Strategy).

Upgrades the 5 highest-impact non-dialogue exterior / threshold showcase reels
using Google Flow (`Veo 3.1` / `Omni Flash 1.2`) while keeping the 80% European-cast
Mandarin dialogue & high-tension thermal purge reels on Colab MiniMax-H3 (`fl2va`).

Passes strict `audit-campaign-continuity.py --graph-only --engine flow` with zero violations.

CLI Usage:
  python3 scripts/flow_hero_upgrade_slate.py --mode list
  python3 scripts/flow_hero_upgrade_slate.py --mode package \
    --input videos/flow-upgrades/raw/flow_lobby_01.mp4 \
    --output videos/flow-upgrades/final/lobby_bg.mp4 \
    --poster videos/flow-upgrades/final/lobby_bg.jpg
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from flow_prompt_presets import build_flow_prompt  # noqa: E402

RAW_GH = "https://raw.githubusercontent.com/evanzhousy/interactive-video-game/main/public/portraits"
REPO_ROOT = SCRIPTS_DIR.parent
PORTRAITS_ROOT = REPO_ROOT / "public" / "portraits"

MANIFEST_NAME = "flow_hero_manifest.json"

IMAGES: dict[str, str] = {
    "lobby_bg.jpg": f"{RAW_GH}/lobby_bg.jpg",
    "n1_corridor_aftermath.jpg": f"{RAW_GH}/story/n1_corridor_aftermath.jpg",
    "n1_corridor_purge_duct.jpg": f"{RAW_GH}/story/n1_corridor_purge_duct.jpg",
    "n5_booth_red_blackout.jpg": f"{RAW_GH}/story/n5/n5_booth_red_blackout.jpg",
    "operator09.jpg": f"{RAW_GH}/operator09.jpg",
    "ending_a_sub_escape.jpg": f"{RAW_GH}/story/ending_a_sub_escape.jpg",
    "ending_a_dawn_icebreak.jpg": f"{RAW_GH}/story/ending_a_dawn_icebreak.jpg",
    "ending_b_entombed_station.jpg": f"{RAW_GH}/story/ending_b_entombed_station.jpg",
    "chamber_whiteout.jpg": f"{RAW_GH}/reactions/chamber_whiteout.jpg",
}

REEL_TO_R2_KEY: dict[str, str] = {
    "lobby_bg": "booth-v1/lobby/bg.mp4",
    "n1_cliffhanger_shadow": "n1-h3-v1/n1_cliffhanger_shadow.mp4",
    "n5_blackout_approach": "n5-h3-v1/n5_blackout_approach.mp4",
    "end_a_polar_sunrise": "n5-h3-v1/end_a_polar_sunrise.mp4",
    "end_b_frozen_station": "n5-h3-v1/end_b_frozen_station.mp4",
}

REEL_ORDER: list[str] = [
    "lobby_bg",
    "n1_cliffhanger_shadow",
    "n5_blackout_approach",
    "end_a_polar_sunrise",
    "end_b_frozen_station",
]

REEL_FADES: dict[str, tuple[float, float]] = {
    "lobby_bg": (0.0, 0.0),
    "n1_cliffhanger_shadow": (0.0, 0.7),
    "n5_blackout_approach": (0.4, 0.0),
    "end_a_polar_sunrise": (0.4, 1.0),
    "end_b_frozen_station": (0.4, 1.0),
}


def make_flow_shot(
    sid: str,
    reel: str,
    img: str,
    length: int,
    scene_preset: str,
    visual_motion: str,
    sound_desc: str,
    chain_prev: str | None = None,
    last_frame_img: str | None = None,
) -> dict:
    dur_sec = round(length / 24.0, 2)
    prompt = build_flow_prompt(
        scene_preset=scene_preset,
        visual_motion=visual_motion,
        sound_desc=sound_desc,
        spoken_mandarin=None,
        duration_sec=dur_sec,
        chain_prev=bool(chain_prev),
    )
    return {
        "id": sid,
        "reel": reel,
        "r2_key": REEL_TO_R2_KEY[reel],
        "img": img,
        "raw_img": img,
        "local_start_frame": str((PORTRAITS_ROOT / _portrait_rel(img)).resolve()),
        "last_frame_img": last_frame_img,
        "local_end_frame": str((PORTRAITS_ROOT / _portrait_rel(last_frame_img)).resolve()) if last_frame_img else None,
        "chain_prev": chain_prev,
        "length": length,
        "scene_preset": scene_preset,
        "prompt": prompt,
    }


def _portrait_rel(name: str) -> str:
    mapping = {
        "lobby_bg.jpg": "lobby_bg.jpg",
        "operator09.jpg": "operator09.jpg",
        "chamber_whiteout.jpg": "reactions/chamber_whiteout.jpg",
        "n1_corridor_aftermath.jpg": "story/n1_corridor_aftermath.jpg",
        "n1_corridor_purge_duct.jpg": "story/n1_corridor_purge_duct.jpg",
        "n5_booth_red_blackout.jpg": "story/n5/n5_booth_red_blackout.jpg",
        "ending_a_sub_escape.jpg": "story/ending_a_sub_escape.jpg",
        "ending_a_dawn_icebreak.jpg": "story/ending_a_dawn_icebreak.jpg",
        "ending_b_entombed_station.jpg": "story/ending_b_entombed_station.jpg",
    }
    return mapping[name]


SHOTS: list[dict] = [
    # 1. Pilot #1: Lobby Hero Loop -> booth-v1/lobby/bg.mp4
    make_flow_shot(
        "flow_lobby_01",
        "lobby_bg",
        "lobby_bg.jpg",
        192,
        "booth_interrogation",
        (
            "Subtle atmospheric wide interior loop inside empty Gate 0 watchbooth facing the clean clear reinforced glass window: "
            "heavy -46C polar blizzard spindrift sweeps steadily across outer dark floodlit catwalks while a distant amber mast beacon pulses softly "
            "and warm desk indicators shimmer gently along the foreground console."
        ),
        "Soft sub-zero blizzard howling steadily outside armored glass, calm low 60Hz relay console hum.",
    ),
    # 2. Night 1 Ending Cliffhanger -> n1-h3-v1/n1_cliffhanger_shadow.mp4
    make_flow_shot(
        "flow_n1cs_01",
        "n1_cliffhanger_shadow",
        "n1_corridor_aftermath.jpg",
        168,
        "booth_interrogation",
        (
            "Slow tense stabilized push along the steel Sector B interior corridor: overhead cyan fluorescent tubes flicker once overhead, "
            "casting long crisp shadows across damp brushed deck plates as a distant dark figure rounds the far corner bulkhead."
        ),
        "Muted metallic airlock pressure thrum, single high-voltage ceiling tube buzz, faint muffled footsteps down steel decking.",
        last_frame_img="n1_corridor_purge_duct.jpg",
    ),
    make_flow_shot(
        "flow_n1cs_02",
        "n1_cliffhanger_shadow",
        "n1_corridor_purge_duct.jpg",
        168,
        "booth_interrogation",
        (
            "Slow deliberate tilt toward the overhead ceiling ventilation grating: fine icy mist curls softly beneath the dark steel louver blades "
            "and condensation drips once onto the corridor grille before holding still."
        ),
        "Soft hollow wind whistle inside metal ducting, single crisp water drop echo.",
        chain_prev="flow_n1cs_01",
    ),
    # 3. Night 5 Blackout Approach -> n5-h3-v1/n5_blackout_approach.mp4
    make_flow_shot(
        "flow_n5ba_01",
        "n5_blackout_approach",
        "n5_booth_red_blackout.jpg",
        192,
        "crisis_crimson",
        (
            "Locked wide interior framing inside the empty crimson-lit Gate 0 watchbooth looking straight toward the lever console, coiled desk mic, and clean glass: "
            "pulsing red emergency overhead strobe washes brushed steel walls as violent -46C snow gusts whirl across outer floodlights."
        ),
        "Deep main power grid shutoff boom, backup breaker snap, steady emergency red strobe relay pulse.",
    ),
    make_flow_shot(
        "flow_n5ba_02",
        "n5_blackout_approach",
        "n5_booth_red_blackout.jpg",
        192,
        "crisis_crimson",
        (
            "Slow steady push-in inside the empty crimson watchbooth keeping the steel desk silhouette in foreground: "
            "outside the clean armored pane in swirling polar storm, a lone figure in a dark black parka with orange #09 sleeve patch walks deliberately closer."
        ),
        "Heavy blizzard gusts rattling steel cladding, slow rhythmic crunch of snow boots halting just outside glass.",
        chain_prev="flow_n5ba_01",
    ),
    make_flow_shot(
        "flow_n5ba_03",
        "n5_blackout_approach",
        "operator09.jpg",
        192,
        "crisis_crimson",
        (
            "Reverse exterior medium close-up outside the clean observation pane bathed in red console reflection and cold blue storm mist: "
            "your identical #09 double stands completely still, raises one insulated gloved hand cleanly, and knocks three measured unhurried taps on the glass."
        ),
        "Three slow hollow gloved knocks against thick laminated glass (thud, thud, thud) over howling wind.",
    ),
    make_flow_shot(
        "flow_n5ba_04",
        "n5_blackout_approach",
        "operator09.jpg",
        192,
        "crisis_crimson",
        (
            "Tight slow symmetrical push toward the motionless #09 double outside the glass: fine snow dust settles along his hood brim "
            "while his pupils hold an eerily calm unblinking stare and a subtle composed half-smile settles without hurry."
        ),
        "Wind drops to a muffled sub-bass hum, sharp biometric verification chime from inside the booth.",
        chain_prev="flow_n5ba_03",
    ),
    # 4. Ending A Polar Sunrise -> n5-h3-v1/end_a_polar_sunrise.mp4
    make_flow_shot(
        "flow_enda_01",
        "end_a_polar_sunrise",
        "ending_a_sub_escape.jpg",
        192,
        "crisis_crimson",
        (
            "Steep wide tracking shot inside the flooded steel docking bay beneath Nautilus-0: green boarding beacons sweep across wet gangplanks "
            "while heavy ballast vents blast pressurized steam upward and hull hatches swing shut."
        ),
        "Heavy hydraulic hatch locking clank, pressurized steam hiss, deep diesel-electric submarine turbine rumble.",
        last_frame_img="ending_a_dawn_icebreak.jpg",
    ),
    make_flow_shot(
        "flow_enda_02",
        "end_a_polar_sunrise",
        "ending_a_dawn_icebreak.jpg",
        192,
        "blizzard_exterior",
        (
            "Sweeping aerial pull-back over jagged Arctic pack ice at the edge of Svalbard fjord: thick ten-meter slabs of blue-white sea ice "
            "buckle and fracture upward as the black steel conning tower of Nautilus-0 bursts through into crisp open polar air."
        ),
        "Thunderous multi-ton sea-ice fracture crack, surging freezing sea spray, deep submarine ballast blow.",
    ),
    make_flow_shot(
        "flow_enda_03",
        "end_a_polar_sunrise",
        "ending_a_dawn_icebreak.jpg",
        192,
        "blizzard_exterior",
        (
            "Slow elevated crane orbit circling Nautilus-0 resting atop shattered pack ice: cold polar dawn sunlight breaks low across the horizon, "
            "gilding steam plumes curling off the dark wet hull while dark smoke rises from the burning outpost miles behind."
        ),
        "Open Arctic ocean swell lapping broken ice floes, crisp dawn wind across steel conning tower.",
        chain_prev="flow_enda_02",
    ),
    # 5. Ending B Frozen Station -> n5-h3-v1/end_b_frozen_station.mp4
    make_flow_shot(
        "flow_endb_01",
        "end_b_frozen_station",
        "ending_b_entombed_station.jpg",
        192,
        "blizzard_exterior",
        (
            "Slow wide pull-back outside the snow-entombed Outpost 0 exterior gate: thick horizontal polar drift sweeps across faint retreating bootprints "
            "along the concrete apron, steadily erasing every human trace beneath blinding snow dunes."
        ),
        "Low unrelenting polar gale sweeping dry powder over buried steel siding.",
        last_frame_img="chamber_whiteout.jpg",
    ),
    make_flow_shot(
        "flow_endb_02",
        "end_b_frozen_station",
        "chamber_whiteout.jpg",
        192,
        "blizzard_exterior",
        (
            "Locked long static elevation shot watching the distant warm watchbooth window slit dim gradually inside dense blowing whiteout "
            "until only drifting polar blue-grey mist and wind-carved snow ridges remain across the station."
        ),
        "Gradual fade of muffled indoor generator hum leaving pure howling Arctic whiteout silence.",
    ),
]


def print_slate() -> None:
    print(f"Phase 1 Google Flow Hero Slate: {len(SHOTS)} shots across {len(REEL_ORDER)} R2 reels\n")
    for s in SHOTS:
        print(f"[{s['id']}] -> R2: {s['r2_key']} ({s['length']/24.0:.1f}s, preset={s['scene_preset']})")
        print(f"  Start frame : {s['local_start_frame']}")
        if s["local_end_frame"]:
            print(f"  End frame   : {s['local_end_frame']}")
        if s["chain_prev"]:
            print(f"  Chain prev  : {s['chain_prev']} (use real final frame)")
        print(f"  Prompt      : {s['prompt']}\n")


def probe_json(path: Path) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    return json.loads(out)


def package_flow_clip(
    inp: Path,
    out: Path,
    poster: Path | None,
    fade_in: float,
    fade_out: float,
) -> None:
    if not inp.exists():
        raise FileNotFoundError(f"Input raw Flow MP4 not found: {inp}")
    out.parent.mkdir(parents=True, exist_ok=True)

    probe = probe_json(inp)
    raw_dur = float(probe["format"]["duration"])
    has_audio = any(s["codec_type"] == "audio" for s in probe["streams"])

    vf_parts = [
        "scale=1280:720:force_original_aspect_ratio=increase",
        "crop=1280:720",
        "fps=24",
    ]
    if fade_in > 0:
        vf_parts.append(f"fade=t=in:st=0:d={fade_in:.2f}")
    if fade_out > 0 and raw_dur > fade_out + 0.5:
        vf_parts.append(f"fade=t=out:st={raw_dur - fade_out:.3f}:d={fade_out:.2f}")
    vf_parts.append("format=yuv420p")

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(inp)]
    if not has_audio:
        cmd.extend(["-f", "lavfi", "-t", f"{raw_dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        af_parts = ["aresample=48000"]
    else:
        af_parts = ["highpass=f=60", "loudnorm=I=-16:TP=-1.5:LRA=8", "aresample=48000"]
        if fade_in > 0:
            af_parts.append(f"afade=t=in:st=0:d={fade_in:.2f}")
        if fade_out > 0 and raw_dur > fade_out + 0.5:
            af_parts.append(f"afade=t=out:st={raw_dur - fade_out:.3f}:d={fade_out:.2f}")

    cmd.extend([
        "-map", "0:v:0",
        "-map", "0:a:0" if has_audio else "1:a:0",
        "-vf", ",".join(vf_parts),
        "-af", ",".join(af_parts),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "22",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        str(out),
    ])
    subprocess.run(cmd, check=True)

    out_probe = probe_json(out)
    v = next(s for s in out_probe["streams"] if s["codec_type"] == "video")
    a = next(s for s in out_probe["streams"] if s["codec_type"] == "audio")
    dur = float(out_probe["format"]["duration"])
    vol = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    mean_v = next((ln.split("mean_volume:")[-1].strip() for ln in vol.splitlines() if "mean_volume:" in ln), "N/A")
    print(f"[PACKAGED] {out} | {v['width']}x{v['height']} {v['codec_name']}+{a['codec_name']} {dur:.2f}s | {mean_v}")

    if poster:
        poster.parent.mkdir(parents=True, exist_ok=True)
        pt = 0.90 if fade_in > 0 else 0.25
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{pt:.2f}", "-i", str(out), "-frames:v", "1", "-q:v", "2", str(poster)],
            check=True,
        )
        print(f"[POSTER]   {poster}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["list", "package"], required=True)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--poster", type=Path)
    parser.add_argument("--fade-in", type=float, default=0.0)
    parser.add_argument("--fade-out", type=float, default=0.0)
    args = parser.parse_args()

    if args.mode == "list":
        print_slate()
    else:
        if not args.input or not args.output:
            parser.error("--input and --output are required for --mode package")
        package_flow_clip(args.input, args.output, args.poster, args.fade_in, args.fade_out)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Google Flow / Veo 3.1 Five-Knob Look-Dev Presets & Prompt Hygiene Checker
for `Quarantine Gate 0: 2036` (`wiki/team/cinematographer.md` v2.0 + `ai-video-best-practice.md`).

Enforces:
- Zero conflicting hardware/film model names (ARRI, Kodak 500T, IMAX, Pro Mist, etc.)
- Zero MiniMax-specific LoRA tokens (`r34l1sm`, `Facial Realism`, `<d>[Mandarin]`)
- Zero movie/director names or literal metaphor traps (`blood-red`, `sodium vapor`, etc.)
- Zero melodrama emotion words (`terrified`, `screaming`, etc.) or negative-token leaks
- Explicit five-knob color grading + skin-tone protection + anti-subtitle clause on dialogue
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class FlowScenePreset:
    key: str
    look_dev_en: str
    color_rationale: str


FLOW_SCENE_PRESETS: dict[str, FlowScenePreset] = {
    "blizzard_exterior": FlowScenePreset(
        key="blizzard_exterior",
        color_rationale="Sub-zero monochrome polar cyan & dark steel grey; all other hues desaturated; snow haze as diffuse light.",
        look_dev_en=(
            "Authentic 35mm live-action film photography, dense freezing blizzard haze and snow drift acting as soft diffuse skylight, "
            "palette restricted strictly to polar cyan-blue and dark brushed steel grey with all other colors desaturated to muted slate, "
            "deep grounded shadows retaining frosted surface detail, highlights softly swallowed into blowing snow without clipping, "
            "restrained mid-high tonal contrast and coarse organic film grain."
        ),
    ),
    "booth_interrogation": FlowScenePreset(
        key="booth_interrogation",
        color_rationale="Claustrophobic desaturated cyan-slate shadows vs subtle warm amber console spill with strict matte skin-tone protection.",
        look_dev_en=(
            "Authentic 35mm live-action film photography, restrained low-ratio lighting inside a tight steel watchbooth, "
            "cool muted cyan-slate shadows retaining dark metal detail with dim warm amber instrument bounce near the desk, "
            "desaturated midtones, smooth highlight roll-off with zero pure-white clipping, "
            "natural matte human skin tones protected from environmental color cast, fine organic film grain."
        ),
    ),
    "canteen_warm": FlowScenePreset(
        key="canteen_warm",
        color_rationale="Naturalistic warm practical brass mess-hall light contrasting cool cyan Arctic window spill before the lockdown.",
        look_dev_en=(
            "Authentic 35mm live-action film photography, warm golden overhead practical fixtures contrasting naturally against cool polar cyan snowlight filtering through round portholes, "
            "wide dynamic range with slightly lifted shadows preserving painted steel bulkhead detail, soft diffused highlights with zero harsh bloom, "
            "healthy natural matte human skin texture and fine organic film grain."
        ),
    ),
    "crisis_crimson": FlowScenePreset(
        key="crisis_crimson",
        color_rationale="High-contrast crimson emergency strobe and scorching orange thermal light colliding with freezing cyan steel.",
        look_dev_en=(
            "Authentic 35mm live-action film photography, high-contrast directional hard lighting where saturated crimson emergency strobe and scorching amber-orange flare collide with freezing cyan steel walls, "
            "deep heavy black shadows near pure black, subtle soft halation around intense lamp edges, "
            "natural matte skin tones preserved on illuminated planes, gritty heavy film grain and oppressive confrontation tension."
        ),
    ),
}

_BLACKLIST_RULES: list[tuple[str, str]] = [
    (
        "hardware_model_jargon",
        r"(ARRI|Alexa|Kodak|Vision3|500T|Pro\s*Mist|RED\s*IPP2|\bIMAX\b|Sony\s*A7|Hasselblad)",
    ),
    (
        "minimax_legacy_tokens",
        r"(r34l1sm|Facial Realism|<d>\[Mandarin\])",
    ),
    (
        "movie_or_director_name",
        r"(Blade Runner|\bDune\b|The Thing|Villeneuve|Fincher|Deakins|Nolan|银翼杀手|沙丘|怪形)",
    ),
    (
        "literal_metaphor_trap",
        r"(blood[- ]red|血红|钠灯|sodium vapor|vintage filter|复古滤镜|cyberpunk|赛博朋克)",
    ),
    (
        "melodrama_emotion_word",
        r"\b(terrified|bursts into tears|cries desperately|panicking|sobbing|screaming|hysterical|frantically)\b",
    ),
    (
        "negative_token_leak",
        r"\bNO\s+(?:glowing|ski|people|faces|close-up|strangers|goggles|eyes)\b",
    ),
]


def build_flow_prompt(
    scene_preset: str,
    visual_motion: str,
    sound_desc: str,
    spoken_mandarin: str | None = None,
    dialogue_window: tuple[str, str] = ("00:00.45", "00:07.10"),
    duration_sec: float = 8.0,
    chain_prev: bool = False,
) -> str:
    """Build a Veo 3.1 / Google Flow compliant 5-knob prompt with clean Mandarin dialogue timing."""
    preset = FLOW_SCENE_PRESETS[scene_preset]
    tail_t = f"00:{duration_sec:05.2f}"
    chain_clause = (
        "Seamless continuous continuation from the exact opening frame posture, wardrobe, framing, and lighting; zero jump cut. "
        if chain_prev
        else ""
    )
    if spoken_mandarin:
        d0, d1 = dialogue_window
        speech_block = (
            f"During 00:00.00-{d0}, quiet closed-lip setup with restrained physical micro-movement. "
            f"During {d0}-{d1}, Speaking clearly in natural Mandarin with accurate lip-sync and restrained micro-expressions: "
            f'"{spoken_mandarin}". '
            f"During {d1}-{tail_t}, lips settle calmly back to closed as gaze holds steady."
        )
    else:
        speech_block = "No spoken dialogue; mouth remains closed with pure physical motion and ambient atmosphere."

    return (
        f"{preset.look_dev_en} Clean unobstructed observation glass without baked cracks or screen dirt. "
        f"{chain_clause}{visual_motion.strip()} {speech_block} "
        f"Diegetic soundscape: {sound_desc.strip()} "
        "No subtitles, no on-screen text, no background music."
    )


def check_prompt_flow_hygiene(prompt: str, has_dialogue: bool = False) -> list[str]:
    """Return a list of Flow/Veo prompt hygiene violations; empty list means clean."""
    violations: list[str] = []
    for label, pattern in _BLACKLIST_RULES:
        hits = re.findall(pattern, prompt, flags=re.IGNORECASE)
        if hits:
            sample = ", ".join(dict.fromkeys(str(h) for h in hits))
            violations.append(f"{label}: {sample}")
    if has_dialogue and not re.search(r"(no subtitles|no on-screen text|无字幕)", prompt, flags=re.IGNORECASE):
        violations.append("missing_anti_subtitle_clause")
    return violations

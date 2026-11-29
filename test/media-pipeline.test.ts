import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { generateMediaManifest } from "../scripts/generate-media-pack.js";
import { filterVideoSpecs, parseVideoCliArgs } from "../scripts/generate-videos.js";
import { stripStageDirections } from "../src/game/audio.js";
import {
  BOOTH_MEDIA_BASE_URL,
  CLIP_STATES,
  LOBBY_BG_VIDEO_URL,
  buildVisitorVideoPrompts,
  getNight5FrameSrc,
  getNight5VideoCandidates,
  getPhotorealFrameSrc,
  getVideoClipCandidates,
  getVisitorSlug
} from "../src/game/media.js";
import { ALL_VISITORS } from "../src/game/visitors/index.js";

describe("Interactive Video & Radio Intercom Media Pack Pipeline", () => {
  it("strips leading parenthetical stage directions across zh/en/ja", () => {
    expect(stripStageDirections("（牙齿打颤）#09 哥！快开门！")).toBe("#09 哥！快开门！");
    expect(stripStageDirections("(Teeth chattering) #09! Open up!")).toBe("#09! Open up!");
    expect(stripStageDirections("（穏やかな微笑み）こんばんは、#09。")).toBe(
      "こんばんは、#09。"
    );
  });

  it("ships all 28 photorealistic 35mm AI frames on disk and generates 40 start/end-anchored I2V specs", () => {
    const manifest = generateMediaManifest();
    expect(manifest.counts.visitors).toBe(8);
    expect(manifest.counts.videoClips).toBe(8 * CLIP_STATES.length);
    expect(manifest.counts.voiceLines).toBeGreaterThanOrEqual(240);

    for (const v of ALL_VISITORS) {
      const slug = getVisitorSlug(v.id);
      const prompts = buildVisitorVideoPrompts(v);
      expect(prompts).toHaveLength(5);

      for (const state of CLIP_STATES) {
        const uiRel = getPhotorealFrameSrc(v.id, state, v.portraitUrl).replace(/^\.\//, "public/");
        const absFrame = path.resolve(process.cwd(), uiRel);
        expect(fs.existsSync(absFrame)).toBe(true);
        expect(fs.statSync(absFrame).size).toBeGreaterThan(40_000);
      }

      for (const p of prompts) {
        expect(p.prompt).toContain("mouth stays CLOSED");
        expect(p.negativePrompt).toContain("lip sync");
        expect(p.firstFramePortrait).toBe(`public/portraits/${slug}.jpg`);
        expect(p.targetMp4).toBe(`public/videos/${slug}/${p.state}.mp4`);
        expect(fs.existsSync(path.resolve(process.cwd(), p.firstFramePortrait))).toBe(true);
        expect(fs.existsSync(path.resolve(process.cwd(), p.referenceEndFrame))).toBe(true);
      }
    }

    for (const action of ["NONE", "PURGE", "ADMIT", "STEP_OUT"] as const) {
      const n5Rel = getNight5FrameSrc(action).replace(/^\.\//, "public/");
      expect(fs.existsSync(path.resolve(process.cwd(), n5Rel))).toBe(true);
    }

    for (const line of manifest.voiceLines) {
      expect(line.spokenText.length).toBeGreaterThan(2);
      expect(line.spokenText.startsWith("（")).toBe(false);
      expect(line.spokenText.startsWith("(")).toBe(false);
      const absMp3 = path.resolve(process.cwd(), line.targetMp3);
      expect(fs.existsSync(absMp3)).toBe(true);
      expect(fs.statSync(absMp3).size).toBeGreaterThan(4_000);
    }

    expect(manifest.night5VideoClips).toHaveLength(3);
    for (const n5Clip of manifest.night5VideoClips) {
      expect(n5Clip.visitorId).toBe("OP-09");
      expect(fs.existsSync(path.resolve(process.cwd(), n5Clip.firstFramePortrait))).toBe(true);
      expect(fs.existsSync(path.resolve(process.cwd(), n5Clip.referenceEndFrame))).toBe(true);
    }

    // Verify all active booth/chamber/lobby videos point to R2 booth-v1/ and zero static MP4/WebM remain under public/videos/
    expect(LOBBY_BG_VIDEO_URL).toBe(`${BOOTH_MEDIA_BASE_URL}/lobby/bg.mp4`);
    for (const v of ALL_VISITORS) {
      for (const state of CLIP_STATES) {
        const candidates = getVideoClipCandidates(v.id, state);
        expect(candidates.length).toBeGreaterThan(0);
        for (const url of candidates) {
          expect(url.startsWith(`${BOOTH_MEDIA_BASE_URL}/`)).toBe(true);
          expect(url.endsWith(".mp4")).toBe(true);
        }
      }
    }
    for (const action of ["NONE", "PURGE", "ADMIT", "STEP_OUT"] as const) {
      const n5Candidates = getNight5VideoCandidates(action);
      expect(n5Candidates.length).toBeGreaterThan(0);
      for (const url of n5Candidates) {
        expect(url.startsWith(`${BOOTH_MEDIA_BASE_URL}/`)).toBe(true);
        expect(url.endsWith(".mp4")).toBe(true);
      }
    }
    const publicVideosDir = path.resolve(process.cwd(), "public/videos");
    expect(fs.existsSync(publicVideosDir)).toBe(false);
  });

  it("parses I2V video generator CLI flags and filters clip specs accurately", () => {
    const manifest = generateMediaManifest();
    const opts = parseVideoCliArgs([
      "--provider",
      "veo",
      "--visitor",
      "V-01",
      "--state",
      "flinch",
      "--with-end-frame",
      "--dry-run"
    ]);
    expect(opts.provider).toBe("veo");
    expect(opts.withEndFrame).toBe(true);
    expect(opts.dryRun).toBe(true);

    const filtered = filterVideoSpecs(manifest.videoClips, opts);
    expect(filtered).toHaveLength(1);
    expect(filtered[0]?.slug).toBe("elena");
    expect(filtered[0]?.referenceEndFrame).toBe("public/portraits/reactions/elena_flinch.jpg");
  });
});

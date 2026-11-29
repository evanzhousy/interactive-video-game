// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it } from "vitest";
import { INTAKE_QUESTIONS } from "../src/game/night5.js";
import { loadCompendium, recordStoryProgress } from "../src/game/storage.js";
import {
  N1_MEDIA_BASE_URL,
  N2_4_MEDIA_BASE_URL,
  N5_MEDIA_BASE_URL,
  PROLOGUE_NODE_IDS,
  STORY_EDGES,
  STORY_NODES,
  getPreloadVideoUrls,
  getStoryCompletionStats,
  getStoryNode
} from "../src/game/story-graph.js";
import { App } from "../src/ui/App.js";

describe("Interactive Movie Story Graph & Flowchart Persistence", () => {
  beforeEach(() => {
    (globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
    window.localStorage.clear();
    document.body.innerHTML = '<div id="root"></div>';
    HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  });

  it("maintains referential integrity across all 32 story nodes, multi-clip segments, edges, fallbacks, and prologue intake mapping", () => {
    const nodeIds = new Set(STORY_NODES.map((n) => n.id));
    expect(STORY_NODES.length).toBe(32);
    expect(nodeIds.size).toBe(32);

    for (const edge of STORY_EDGES) {
      expect(nodeIds.has(edge.from)).toBe(true);
      expect(nodeIds.has(edge.to)).toBe(true);
    }

    const forbiddenJargon = /(claude|indexeddb|ordamor|neverwon|disposalrequires|ismimic)/i;

    for (const node of STORY_NODES) {
      expect(node.fallbackVideoSrc).toBeTruthy();
      expect(node.fallbackPosterSrc).toBeTruthy();
      const serialized = JSON.stringify({
        title: node.title,
        subtitle: node.subtitle,
        speaker: node.speaker,
        choices: node.choices,
        clips: node.clips
      });
      expect(forbiddenJargon.test(serialized)).toBe(false);

      for (const ch of node.choices ?? []) {
        expect(nodeIds.has(ch.nextNodeId)).toBe(true);
        // Every non-side-quest numbered movie choice must keep the player in Cinema Mode
        if (!ch.isSideQuest) {
          expect(ch.sideQuestVisitorId).toBeUndefined();
          expect(getStoryNode(ch.nextNodeId)?.kind).not.toBe("interrogation");
        }
      }
      for (const seg of node.clips ?? []) {
        expect(seg.videoSrc).toBeTruthy();
        expect(seg.fallbackVideoSrc).toBeTruthy();
        expect(seg.videoSrc.startsWith("https://")).toBe(true);
        expect(seg.fallbackVideoSrc.startsWith("https://")).toBe(true);
      }
      expect(node.videoSrc.startsWith("https://")).toBe(true);
      expect(node.fallbackVideoSrc.startsWith("https://")).toBe(true);
    }

    // Episode 0 v2 continuous master (MiniMax-H3 06:26 = 386s): zero mimic spoilers in prologue_01/02, big tape reveal in prologue_03
    expect(getStoryNode("prologue_01")!.clips?.length).toBe(6);
    expect(getStoryNode("prologue_02")!.clips?.length).toBe(2);
    expect(getStoryNode("prologue_03")!.clips?.length).toBe(3);

    const ep0TotalSec = PROLOGUE_NODE_IDS.reduce(
      (sum, pid) =>
        sum +
        (getStoryNode(pid)!.clips ?? []).reduce((clipSum, c) => clipSum + (c.durationSec ?? 0), 0),
      0
    );
    expect(ep0TotalSec).toBe(386);
    const a2cCues = JSON.stringify(
      getStoryNode("prologue_01")!.clips?.find((c) => c.id === "ep0_sc00a2_canteen_crew")?.subtitleCues ?? []
    );
    expect(a2cCues).toContain("姜茶");
    expect(a2cCues).toContain("转正");

    for (const pid of PROLOGUE_NODE_IDS) {
      for (const seg of getStoryNode(pid)!.clips ?? []) {
        expect(seg.hasAudio).toBe(true);
        expect(seg.subtitleCues?.length ?? 0).toBeGreaterThan(0);
      }
    }

    const p1Text = JSON.stringify({
      title: getStoryNode("prologue_01")!.title,
      subtitle: getStoryNode("prologue_01")!.subtitle,
      clips: getStoryNode("prologue_01")!.clips
    });
    expect(p1Text).not.toMatch(/伪人|mimic/i);
    const p2Text = JSON.stringify({
      title: getStoryNode("prologue_02")!.title,
      subtitle: getStoryNode("prologue_02")!.subtitle,
      clips: getStoryNode("prologue_02")!.clips
    });
    expect(p2Text).not.toMatch(/伪人|mimic/i);

    const p3Text = JSON.stringify(getStoryNode("prologue_03")!.clips);
    expect(p3Text).toContain("红双喜");
    expect(p3Text).toContain("索菲亚");
    expect(p3Text).toContain("我在玻璃外看见了自己");
    expect(getStoryNode("prologue_03")!.clips?.some((c) => c.id === "prequel_op08_warning")).toBe(true);

    expect(getStoryNode("n1_elena_arrival")!.clips?.length).toBe(2);
    expect(getStoryNode("n1_leo_aftermath")!.clips?.length).toBe(2);
    expect(getStoryNode("ending_dawn_break")!.clips?.length).toBe(2);
    expect(getStoryNode("n1_leo_react_toolbox")).toBeDefined();

    // Stage 1 Night 1 MiniMax-H3 master (14 reels = 412s): R2 URLs, local posters, subtitleCues, and speaking vs SFX flags
    const n1MovieNodeIds = [
      "n1_elena_arrival",
      "n1_elena_react_intercom",
      "n1_elena_react_strobe",
      "n1_corridor_admit",
      "n1_corridor_purge",
      "n1_leo_arrival",
      "n1_leo_react_intercom",
      "n1_leo_react_toolbox",
      "n1_leo_aftermath"
    ] as const;
    const n1Clips = n1MovieNodeIds.flatMap((nid) => getStoryNode(nid)!.clips ?? []);
    expect(n1Clips.length).toBe(14);
    expect(n1Clips.reduce((sum, c) => sum + (c.durationSec ?? 0), 0)).toBe(412);
    for (const seg of n1Clips) {
      expect(seg.videoSrc.startsWith(`${N1_MEDIA_BASE_URL}/`)).toBe(true);
      expect(seg.posterSrc).toBe(`./portraits/story/n1/posters/${seg.id}.jpg`);
      expect(seg.hasAudio).toBe(true);
      expect(seg.subtitleCues?.length ?? 0).toBeGreaterThan(0);
    }
    const n1LeoArrivalCues = JSON.stringify(
      getStoryNode("n1_leo_arrival")!.clips?.find((c) => c.id === "n1_leo_arrival_main")?.subtitleCues ?? []
    );
    expect(n1LeoArrivalCues).toContain("姜茶");
    expect(n1LeoArrivalCues).toContain("转正");

    // Stage 2 Nights 2-4 MiniMax-H3 master (12 reels = 592s): 6 nodes x 2-clip (flashback isLipSync:false + gate speech isLipSync:true)
    const n24MovieNodeIds = [
      "n2_arthur_standoff",
      "n2_marcus_clash",
      "n3_ana_betrayal",
      "n3_storm_blackout",
      "n4_linmei_conspiracy",
      "n4_hannah_whistle"
    ] as const;
    const n24Clips = n24MovieNodeIds.flatMap((nid) => {
      const node = getStoryNode(nid)!;
      expect(node.clips?.length).toBe(2);
      expect(node.clips![0]!.isLipSync).toBe(false);
      expect(node.clips![1]!.isLipSync).toBe(true);
      return node.clips!;
    });
    expect(n24Clips.length).toBe(12);
    expect(n24Clips.reduce((sum, c) => sum + (c.durationSec ?? 0), 0)).toBe(592);
    for (const seg of n24Clips) {
      expect(seg.videoSrc.startsWith(`${N2_4_MEDIA_BASE_URL}/`)).toBe(true);
      expect(seg.posterSrc).toBe(`./portraits/story/n2-4/posters/${seg.id}.jpg`);
      expect(seg.hasAudio).toBe(true);
      expect(seg.subtitleCues?.length ?? 0).toBeGreaterThan(0);
    }

    // Stage 3 Night 5 + 4 Endings MiniMax-H3 master (11 reels = 432s): 3-clip n5_final_mirror + 4 x 2-clip endings
    expect(getStoryNode("n5_final_mirror")!.clips?.length).toBe(3);
    const n5EndingNodeIds = [
      "ending_dawn_break",
      "ending_eternal_seal",
      "ending_mirror_assimilation",
      "ending_lone_watch"
    ] as const;
    for (const eid of n5EndingNodeIds) {
      expect(getStoryNode(eid)!.clips?.length).toBe(2);
    }
    const n5Clips = ["n5_final_mirror", ...n5EndingNodeIds].flatMap((nid) => getStoryNode(nid)!.clips ?? []);
    expect(n5Clips.length).toBe(11);
    expect(n5Clips.reduce((sum, c) => sum + (c.durationSec ?? 0), 0)).toBe(432);
    for (const seg of n5Clips) {
      expect(seg.videoSrc.startsWith(`${N5_MEDIA_BASE_URL}/`)).toBe(true);
      expect(seg.posterSrc).toBe(`./portraits/story/n5/posters/${seg.id}.jpg`);
      expect(seg.hasAudio).toBe(true);
      expect(seg.subtitleCues?.length ?? 0).toBeGreaterThan(0);
    }
    expect(
      getStoryNode("n5_final_mirror")!.clips!.find((c) => c.id === "n5_mirror_interrogation")?.isLipSync
    ).toBe(true);

    // Every native-SFX Hollywood clip must be unmuted with isLipSync: false
    const nativeSfxClipIds = [
      ["prologue_01", "prequel_icecore_breach"],
      ["n1_elena_arrival", "fb_elena_cabin3"],
      ["n1_corridor_admit", "n1_corridor_aftermath_admit"],
      ["n1_corridor_purge", "n1_elena_outcome_purge"],
      ["n1_corridor_purge", "n1_corridor_aftermath_purge"],
      ["n1_leo_arrival", "fb_leo_powerbay"],
      ["n1_leo_aftermath", "n1_cliffhanger_shadow"],
      ["ending_eternal_seal", "end_b_purge_blast"],
      ["ending_mirror_assimilation", "end_c_shadow"]
    ] as const;
    for (const [nodeId, clipId] of nativeSfxClipIds) {
      const seg = getStoryNode(nodeId)?.clips?.find((c) => c.id === clipId);
      expect(seg?.hasAudio).toBe(true);
      expect(seg?.isLipSync).toBe(false);
    }

    // All 7 Nights 2-5 speaking scenes wire studio voiceCue files
    for (const spokenId of [
      "n2_arthur_standoff",
      "n2_marcus_clash",
      "n3_storm_blackout",
      "n3_ana_betrayal",
      "n4_linmei_conspiracy",
      "n4_hannah_whistle",
      "n5_final_mirror"
    ]) {
      expect(getStoryNode(spokenId)?.voiceCue).toBeDefined();
    }
    expect(PROLOGUE_NODE_IDS.length).toBe(INTAKE_QUESTIONS.length);
    PROLOGUE_NODE_IDS.forEach((nodeId, idx) => {
      const node = getStoryNode(nodeId);
      expect(node).toBeDefined();
      expect(node!.choices?.length).toBe(INTAKE_QUESTIONS[idx]!.options.length);
      node!.choices?.forEach((ch, cIdx) => {
        expect(ch.intakeOptionIndex).toBe(cIdx);
      });
    });

    const p1Preload = getPreloadVideoUrls(getStoryNode("prologue_01")!);
    expect(p1Preload.some((u) => u.endsWith("/ep0_sc00a2_canteen_crew.mp4"))).toBe(true);
    expect(p1Preload.some((u) => u.endsWith("/ep0_lonely_watch.mp4"))).toBe(true);
    expect(p1Preload.every((u) => u.startsWith("https://"))).toBe(true);
    expect(p1Preload.some((u) => u.startsWith("./videos/"))).toBe(false);

    const stats = getStoryCompletionStats(["prologue_01", "prologue_02", "unknown_node"]);
    expect(stats).toEqual({ unlockedCount: 2, totalCount: 32, percent: 6 });
  });

  it("deduplicates and persists unlocked story nodes and edges in compendium state", () => {
    const c0 = loadCompendium();
    expect(c0.unlockedStoryNodes).toEqual([]);

    const c1 = recordStoryProgress(c0, ["prologue_01", "prologue_02"], ["e_p1_p2"]);
    expect(c1.unlockedStoryNodes).toEqual(["prologue_01", "prologue_02"]);
    expect(c1.visitedStoryEdges).toEqual(["e_p1_p2"]);

    // Repeating same nodes/edges returns same object reference without redundant writes
    const c1Dup = recordStoryProgress(c1, ["prologue_01"], ["e_p1_p2"]);
    expect(c1Dup).toBe(c1);

    const reloaded = loadCompendium();
    expect(reloaded.unlockedStoryNodes).toEqual(["prologue_01", "prologue_02"]);
    expect(reloaded.visitedStoryEdges).toEqual(["e_p1_p2"]);
  });

  it("plays Night 1 arrival & corridor branching overlays and opens Story Flowchart jump menu", async () => {
    const container = document.getElementById("root")!;
    const root = createRoot(container);

    await act(async () => {
      root.render(<App />);
    });

    // Open Story Flowchart directly from Lobby
    await act(async () => {
      (document.getElementById("btn-lobby-storymap") as HTMLButtonElement).click();
    });
    expect(document.getElementById("story-flowchart-modal")).not.toBeNull();
    expect(
      document.querySelector('[data-flowchart-node="prologue_01"]')?.getAttribute("data-unlocked")
    ).toBe("true");
    expect(
      document.querySelector('[data-flowchart-node="n1_corridor_admit"]')?.getAttribute("data-unlocked")
    ).toBe("false");

    // Jump straight into Prologue beat 01 from Story Flowchart
    await act(async () => {
      (document.querySelector('[data-jump-node="prologue_01"]') as HTMLButtonElement).click();
    });
    expect(document.getElementById("story-flowchart-modal")).toBeNull();
    expect(document.getElementById("intake-panel")?.getAttribute("data-step")).toBe("1");

    // Complete 3 Prologue movie choices (verifying multi-clip playlist + live subtitleCues updates) & enter Booth
    expect(
      document.querySelector('[data-story-node="prologue_01"]')?.getAttribute("data-clip-id")
    ).toBe("ep0_sc00a1_arrival");
    const vidEl = document.querySelector('[data-story-node="prologue_01"] video') as HTMLVideoElement;
    expect(vidEl).not.toBeNull();
    Object.defineProperty(vidEl, "currentTime", { value: 9, writable: true, configurable: true });
    await act(async () => {
      vidEl.dispatchEvent(new Event("timeupdate"));
    });
    expect(document.querySelector(".fmv-speaker-tag")?.textContent).toContain("马库斯");

    await act(async () => {
      (document.getElementById("btn-fmv-next-clip") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector('[data-story-node="prologue_01"]')?.getAttribute("data-clip-id")
    ).toBe("ep0_sc00a2_canteen_crew");

    for (let i = 0; i < 3; i++) {
      await act(async () => {
        (document.querySelector(".option-card") as HTMLButtonElement).click();
      });
    }
    await act(async () => {
      (document.getElementById("btn-start-shift") as HTMLButtonElement).click();
    });

    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_elena_arrival']")
    ).not.toBeNull();
    expect(
      document
        .querySelector("#fmv-booth-overlay [data-story-node='n1_elena_arrival']")
        ?.getAttribute("data-clip-id")
    ).toBe("fb_elena_cabin3");

    // Pick opening arrival choice (confront over intercom) -> plays Elena lip-sync defense clip -> enters V-01 booth
    await act(async () => {
      (document.querySelector('[data-story-choice="elena_open_intercom"]') as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_elena_react_intercom']")
    ).not.toBeNull();
    expect(document.querySelector('[data-story-choice="elena_react_admit"]')).not.toBeNull();
    expect(document.querySelector('[data-story-choice="elena_react_purge"]')).not.toBeNull();
    await act(async () => {
      (document.querySelector('[data-story-choice="elena_react_to_booth"]') as HTMLButtonElement).click();
    });
    expect(document.getElementById("fmv-booth-overlay")).toBeNull();
    expect(document.getElementById("chat-log")?.textContent).toContain("3 号舱");

    // Verdict ADMIT Elena -> sign log -> Next Visitor -> triggers Corridor Admit outcome montage -> Leo arrival -> 1-click Purge!
    await act(async () => {
      (document.getElementById("btn-admit") as HTMLButtonElement).click();
    });
    await act(async () => {
      (document.querySelector("#shift-log-box .option-card") as HTMLButtonElement).click();
    });
    await act(async () => {
      (document.getElementById("btn-next-visitor") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_corridor_admit']")
    ).not.toBeNull();

    await act(async () => {
      (document.querySelector('[data-story-choice="corridor_lock_medbay"]') as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_leo_arrival']")
    ).not.toBeNull();

    await act(async () => {
      (document.querySelector('[data-story-choice="leo_open_intercom"]') as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_leo_react_intercom']")
    ).not.toBeNull();

    // Test 1-click direct verdict inside movie choice deck -> leads straight into Night 1 finale shadow cliffhanger!
    await act(async () => {
      (document.querySelector('[data-story-choice="leo_react_purge"]') as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_leo_aftermath']")
    ).not.toBeNull();
    expect(
      document
        .querySelector("#fmv-booth-overlay [data-story-node='n1_leo_aftermath']")
        ?.getAttribute("data-clip-id")
    ).toBe("n1_leo_outcome_purge");
    expect(document.getElementById("booth-fuel-pill")?.textContent).toContain("4 FUEL");

    await act(async () => {
      (document.querySelector('[data-story-choice="n1_aftermath_continue"]') as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n2_arthur_standoff']")
    ).not.toBeNull();

    await act(async () => {
      root.unmount();
    });
  });

  it("supports complete zero-minigame 5-night movie playthrough to Ending A and optional side-quest booth detour + Lobby Challenge Mode", async () => {
    const container = document.getElementById("root")!;
    let root = createRoot(container);

    await act(async () => {
      root.render(<App />);
    });

    // Click primary Watch Interactive Film CTA
    await act(async () => {
      (document.getElementById("btn-lobby-start") as HTMLButtonElement).click();
    });
    for (let i = 0; i < 3; i++) {
      await act(async () => {
        (document.querySelector(".option-card") as HTMLButtonElement).click();
      });
    }
    await act(async () => {
      (document.getElementById("btn-start-shift") as HTMLButtonElement).click();
    });

    const clickChoice = async (choiceId: string) => {
      await act(async () => {
        const el = document.querySelector(`[data-story-choice="${choiceId}"]`) as HTMLButtonElement;
        expect(el).not.toBeNull();
        el.click();
      });
    };

    // Pure movie path across Nights 1 -> 5 without ever playing booth minigame (including Leo option 02 toolbox close-up!)
    await clickChoice("elena_open_intercom");
    await clickChoice("elena_react_admit");
    await clickChoice("corridor_lock_medbay");
    await clickChoice("leo_open_thermal");
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n1_leo_react_toolbox']")
    ).not.toBeNull();
    await clickChoice("leo_toolbox_admit");
    await clickChoice("n1_aftermath_continue");
    await clickChoice("n2_arthur_trust");
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n2_marcus_clash']")?.getAttribute("data-clip-id")
    ).toBe("fb_n2_marcus_rescue");
    await act(async () => {
      (document.getElementById("btn-fmv-next-clip") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n2_marcus_clash']")?.getAttribute("data-clip-id")
    ).toBe("n2_marcus_clash");
    await clickChoice("n2_marcus_purge");
    const n3GlassFx = document.getElementById("fmv-glass-fx-layer");
    expect(n3GlassFx?.getAttribute("data-glass-cracks")).toBe("1");
    expect(n3GlassFx?.getAttribute("data-glass-storm")).toBe("true");
    await clickChoice("n3_ana_admit");
    await clickChoice("n3_ingrid_admit");
    await clickChoice("n4_linmei_purge");
    await clickChoice("n4_hannah_admit");
    const n5GlassFx = document.getElementById("fmv-glass-fx-layer");
    expect(n5GlassFx?.getAttribute("data-glass-cracks")).toBe("2");
    expect(n5GlassFx?.getAttribute("data-glass-frost")).toBe("3");
    expect(n5GlassFx?.getAttribute("data-glass-alert")).toBe("true");
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n5_final_mirror']")?.getAttribute("data-clip-id")
    ).toBe("n5_blackout_approach");
    await act(async () => {
      (document.getElementById("btn-fmv-next-clip") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n5_final_mirror']")?.getAttribute("data-clip-id")
    ).toBe("n5_mirror_interrogation");
    await act(async () => {
      (document.getElementById("btn-fmv-next-clip") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n5_final_mirror']")?.getAttribute("data-clip-id")
    ).toBe("n5_four_doors_ultimatum");
    await clickChoice("n5_choose_dawn");

    // Verify new bespoke reshoot assets and corrected Night 3-5 / Ending D invariants
    const allAssetsJson = JSON.stringify(STORY_NODES);
    for (const expectedVideo of [
      `${N5_MEDIA_BASE_URL}/end_a_sub_breach.mp4`,
      `${N5_MEDIA_BASE_URL}/end_a_polar_sunrise.mp4`,
      `${N5_MEDIA_BASE_URL}/end_b_frozen_station.mp4`,
      `${N5_MEDIA_BASE_URL}/end_c_shadow.mp4`,
      `${N5_MEDIA_BASE_URL}/end_d_camcorder.mp4`,
      `${N5_MEDIA_BASE_URL}/end_d_sunrise.mp4`,
      `${N1_MEDIA_BASE_URL}/n1_corridor_aftermath_admit.mp4`,
      `${N1_MEDIA_BASE_URL}/n1_corridor_aftermath_purge.mp4`
    ]) {
      expect(allAssetsJson).toContain(expectedVideo);
    }
    expect(getStoryNode("ending_lone_watch")!.videoSrc).not.toContain("prequel_op08_warning");
    expect(getStoryNode("n2_arthur_standoff")!.subtitle.zh).toContain("应急附则第 4 条");
    expect(getStoryNode("n3_ana_betrayal")!.subtitle.zh).toContain("高压减压舱");
    expect(getStoryNode("n3_storm_blackout")!.subtitle.zh).toContain("索尔伯格医生");

    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='ending_dawn_break']")
    ).not.toBeNull();
    expect(document.getElementById("fmv-ending-card")).not.toBeNull();
    expect(loadCompendium().unlockedEndings).toContain("A");

    // Verify optional side-quest booth detour + return to movie
    await act(async () => {
      (document.getElementById("btn-ending-storymap") as HTMLButtonElement).click();
    });
    await act(async () => {
      (document.querySelector('[data-jump-node="n2_arthur_standoff"]') as HTMLButtonElement).click();
    });
    await clickChoice("n2_arthur_side_audit");
    expect(document.getElementById("fmv-booth-overlay")).toBeNull();
    expect(document.getElementById("btn-return-movie")).not.toBeNull();
    expect(document.getElementById("main-booth")?.textContent).toContain("V-03");

    await act(async () => {
      (document.getElementById("btn-return-movie") as HTMLButtonElement).click();
    });
    expect(
      document.querySelector("#fmv-booth-overlay [data-story-node='n2_marcus_clash']")
    ).not.toBeNull();

    // Unmount, clear storage, and verify Lobby Challenge Mode opens V-01 booth directly
    await act(async () => {
      root.unmount();
    });
    window.localStorage.clear();
    document.body.innerHTML = '<div id="root"></div>';
    root = createRoot(document.getElementById("root")!);
    await act(async () => {
      root.render(<App />);
    });
    await act(async () => {
      (document.getElementById("btn-lobby-challenge") as HTMLButtonElement).click();
    });
    expect(document.getElementById("fmv-booth-overlay")).toBeNull();
    expect(document.getElementById("main-booth")?.textContent).toContain("V-01");

    await act(async () => {
      root.unmount();
    });
  });
});

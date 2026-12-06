import {
  defaultParams,
  type PipelineEdge,
  type PipelineGraph,
  type PipelineNode,
  type PipelineNodeKind,
} from "@/lib/pipeline";

const WORKFLOW_HANDOFF_STORAGE_KEY = "ds_workflow_handoff_v1";

export type WorkflowHandoffSection = {
  script?: string;
  motion_prompt?: string;
  duration_s?: number;
};

export type WorkflowHandoffMusicSummary = {
  source?: string;
  title?: string;
  artist?: string;
  genre?: string;
  mood?: string;
  url?: string;
};

export type WorkflowHandoffPayload = {
  concept?: string;
  sections?: WorkflowHandoffSection[];
  music_selection?: WorkflowHandoffMusicSummary | null;
  avatar_style?: string;
  seedance_style_id?: string;
  num_sections?: number;
  auto_edit?: boolean;
  media_ref_paths?: string[];
};

function sanitizeSection(section: WorkflowHandoffSection): WorkflowHandoffSection {
  return {
    script: (section.script || "").trim(),
    motion_prompt: (section.motion_prompt || "").trim(),
    duration_s:
      typeof section.duration_s === "number" && Number.isFinite(section.duration_s)
        ? Math.max(1, Math.round(section.duration_s))
        : undefined,
  };
}

function sanitizePayload(payload: WorkflowHandoffPayload): WorkflowHandoffPayload | null {
  const concept = (payload.concept || "").trim();
  const sections = (payload.sections || []).map(sanitizeSection);
  const nonEmptySections = sections.filter(
    (s) => (s.script || "").length > 0 || (s.motion_prompt || "").length > 0 || Boolean(s.duration_s),
  );
  const fallbackCount = Math.max(1, Math.round(payload.num_sections || 0) || 0);
  const numSections = Math.max(nonEmptySections.length || fallbackCount, 1);
  const mediaRefPaths = (payload.media_ref_paths || []).map((p) => (p || "").trim()).filter(Boolean);
  const music = payload.music_selection
    ? {
        source: (payload.music_selection.source || "").trim(),
        title: (payload.music_selection.title || "").trim(),
        artist: (payload.music_selection.artist || "").trim(),
        genre: (payload.music_selection.genre || "").trim(),
        mood: (payload.music_selection.mood || "").trim(),
        url: (payload.music_selection.url || "").trim(),
      }
    : null;

  if (!concept && nonEmptySections.length === 0 && mediaRefPaths.length === 0) return null;

  return {
    concept,
    sections: nonEmptySections,
    music_selection: music,
    avatar_style: (payload.avatar_style || "").trim() || undefined,
    num_sections: numSections,
    auto_edit: payload.auto_edit !== false,
    media_ref_paths: mediaRefPaths,
  };
}

export function saveWorkflowHandoff(payload: WorkflowHandoffPayload): void {
  const clean = sanitizePayload(payload);
  if (!clean) return;
  try {
    sessionStorage.setItem(WORKFLOW_HANDOFF_STORAGE_KEY, JSON.stringify(clean));
  } catch {
    /* private mode / quota */
  }
}

export function consumeWorkflowHandoff(): WorkflowHandoffPayload | null {
  try {
    const raw = sessionStorage.getItem(WORKFLOW_HANDOFF_STORAGE_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(WORKFLOW_HANDOFF_STORAGE_KEY);
    const parsed = JSON.parse(raw) as WorkflowHandoffPayload;
    return sanitizePayload(parsed);
  } catch {
    return null;
  }
}

function makeNode(
  id: string,
  kind: PipelineNodeKind,
  x: number,
  y: number,
  params?: Record<string, unknown>,
): PipelineNode {
  return {
    id,
    type: kind,
    position: { x, y },
    data: { kind, params: { ...defaultParams(kind), ...(params || {}) } },
  };
}

function sectionPrompt(section: WorkflowHandoffSection, fallbackConcept: string, idx: number): string {
  return (
    (section.motion_prompt || "").trim() ||
    (section.script || "").trim() ||
    fallbackConcept ||
    `Section ${idx + 1}`
  );
}

export function buildPipelineGraphFromStudio(handoff: WorkflowHandoffPayload): PipelineGraph {
  const concept = (handoff.concept || "").trim();
  const sectionCount = Math.max(handoff.sections?.length || 0, handoff.num_sections || 0, 1);
  const sections: WorkflowHandoffSection[] = handoff.sections?.length
    ? handoff.sections
    : Array.from({ length: sectionCount }, () => ({ script: concept }));
  const autoEdit = handoff.auto_edit !== false;
  const music = handoff.music_selection || null;
  const firstMediaRefPath = handoff.media_ref_paths?.[0];

  const nodes: PipelineNode[] = [];
  const edges: PipelineEdge[] = [];
  let edgeId = 1;
  const link = (source: string, sourceHandle: string, target: string, targetHandle: string) => {
    edges.push({
      id: `e${edgeId++}`,
      source,
      sourceHandle,
      target,
      targetHandle,
    });
  };

  nodes.push(
    makeNode("concept_input", "text_input", 40, 220, {
      value: concept,
      source: "ugc_studio_handoff",
      avatar_style: handoff.avatar_style || "",
    }),
  );
  nodes.push(
    makeNode("script", "script_gen", 320, 180, {
      studio: "ugc",
      num_scenes: sectionCount,
      style: handoff.avatar_style || "natural",
      source: "ugc_studio_handoff",
    }),
  );
  link("concept_input", "text", "script", "concept");

  if (firstMediaRefPath) {
    nodes.push(makeNode("ref_media", "image_upload", 320, 380, { url: firstMediaRefPath }));
  }

  const multiSection = sections.length > 1;
  if (!multiSection) {
    const only = sections[0] || {};
    nodes.push(
      makeNode("image_1", "image_gen", 640, 150, {
        prompt: sectionPrompt(only, concept, 0),
      }),
    );
    nodes.push(
      makeNode("video_1", "video_gen", 920, 180, {
        duration: only.duration_s || 5,
        motion_prompt: sectionPrompt(only, concept, 0),
      }),
    );
    link("concept_input", "text", "image_1", "prompt");
    link("script", "scenes", "image_1", "scenes");
    link("image_1", "image", "video_1", "start_frame");
    link("concept_input", "text", "video_1", "motion_prompt");
    link("script", "scenes", "video_1", "scenes");
    if (firstMediaRefPath) link("ref_media", "image", "image_1", "ref_image");

    let audioForAssembly = "video_1";
    let audioForAssemblyHandle = "audio";
    let captionsNodeId: string | null = null;

    if (autoEdit) {
      nodes.push(makeNode("captions_1", "caption_gen", 920, 380, {}));
      captionsNodeId = "captions_1";
      link("video_1", "audio", "captions_1", "audio");

      nodes.push(
        makeNode("music_1", "music", 1220, 420, {
          source: music?.source || "",
          track_title: music?.title || "",
          artist: music?.artist || "",
          mood: music?.mood || "",
        }),
      );
      link("video_1", "audio", "music_1", "voice_audio");
      audioForAssembly = "music_1";
      audioForAssemblyHandle = "mixed_audio";

      if (music?.url) {
        nodes.push(makeNode("music_track", "audio_upload", 920, 560, { url: music.url }));
        link("music_track", "audio", "music_1", "track");
      }
    }

    nodes.push(makeNode("assembly_1", "assembly", 1220, 200, {}));
    nodes.push(
      makeNode("export_1", "export", 1520, 240, {
        filename_template: concept ? `${concept.slice(0, 24).replace(/\s+/g, "_")}_{date}` : "{title}_{date}",
      }),
    );
    link("video_1", "video", "assembly_1", "video");
    link(audioForAssembly, audioForAssemblyHandle, "assembly_1", "audio");
    if (captionsNodeId) link(captionsNodeId, "captions", "assembly_1", "captions");
    if (autoEdit) link(audioForAssembly, audioForAssemblyHandle, "assembly_1", "music");
    link("assembly_1", "final_video", "export_1", "video");
  } else {
    const laneYStart = 110;
    const laneGap = 300;

    for (let i = 0; i < sections.length; i += 1) {
      const s = sections[i];
      const laneY = laneYStart + i * laneGap;
      const promptId = `section_prompt_${i + 1}`;
      const imageId = `image_${i + 1}`;
      const videoId = `video_${i + 1}`;
      const assemblyId = `assembly_${i + 1}`;
      const exportId = `export_${i + 1}`;
      const captionId = `captions_${i + 1}`;
      const musicId = `music_${i + 1}`;

      nodes.push(
        makeNode(promptId, "text_input", 630, laneY, {
          value: sectionPrompt(s, concept, i),
          section_index: i + 1,
          duration_s: s.duration_s || 0,
        }),
      );
      nodes.push(
        makeNode(imageId, "image_gen", 900, laneY, {
          prompt: sectionPrompt(s, concept, i),
          section_index: i + 1,
        }),
      );
      nodes.push(
        makeNode(videoId, "video_gen", 1180, laneY, {
          duration: s.duration_s || 5,
          motion_prompt: sectionPrompt(s, concept, i),
          section_index: i + 1,
        }),
      );
      nodes.push(
        makeNode(assemblyId, "assembly", 1740, laneY + 10, {
          section_index: i + 1,
        }),
      );
      nodes.push(
        makeNode(exportId, "export", 2030, laneY + 30, {
          filename_template: `section_${i + 1}_{date}`,
          section_index: i + 1,
        }),
      );

      link(promptId, "text", imageId, "prompt");
      link(promptId, "text", videoId, "motion_prompt");
      link(imageId, "image", videoId, "start_frame");
      link(videoId, "video", assemblyId, "video");
      link("script", "scenes", imageId, "scenes");
      link("script", "scenes", videoId, "scenes");
      if (firstMediaRefPath) link("ref_media", "image", imageId, "ref_image");

      let audioForAssembly = videoId;
      let audioForAssemblyHandle = "audio";
      if (autoEdit) {
        nodes.push(makeNode(captionId, "caption_gen", 1460, laneY + 170, { section_index: i + 1 }));
        nodes.push(
          makeNode(musicId, "music", 1460, laneY + 20, {
            section_index: i + 1,
            source: music?.source || "",
            track_title: music?.title || "",
            artist: music?.artist || "",
            mood: music?.mood || "",
          }),
        );
        link(videoId, "audio", captionId, "audio");
        link(videoId, "audio", musicId, "voice_audio");
        audioForAssembly = musicId;
        audioForAssemblyHandle = "mixed_audio";
        link(captionId, "captions", assemblyId, "captions");
        link(musicId, "mixed_audio", assemblyId, "music");
      }
      link(audioForAssembly, audioForAssemblyHandle, assemblyId, "audio");
      link(assemblyId, "final_video", exportId, "video");
    }

    if (autoEdit && music?.url) {
      nodes.push(makeNode("music_track_shared", "audio_upload", 1140, laneYStart + sections.length * laneGap, { url: music.url }));
      for (let i = 0; i < sections.length; i += 1) {
        link("music_track_shared", "audio", `music_${i + 1}`, "track");
      }
    }
  }

  const safeTitle = concept ? concept.slice(0, 64) : "UGC Studio Workflow";
  return {
    name: `${safeTitle} (Studio Handoff)`,
    nodes,
    edges,
  };
}

/** Backward-compatible helper used by old query-param flow. */
export function consumeStudioWorkflowHandoffGraph(): PipelineGraph | null {
  const payload = consumeWorkflowHandoff();
  return payload ? buildPipelineGraphFromStudio(payload) : null;
}

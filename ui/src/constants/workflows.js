/** Panorama Weaver (全景织造师) — fabric reference → garment renders */
export const WORKFLOW_FABRIC_WEAVER = 'fabric_weaver';

/** Legacy workflow id (pre-rename library entries and WebSocket clients) */
export const WORKFLOW_FABRIC_WEAVER_LEGACY = 'lace_visual';

export const WS_START_FABRIC_WEAVER_LEGACY = 'start_lace_visual';
export const WS_VIDEO_FABRIC_WEAVER_LEGACY = 'lace_visual_video';
export const WS_FABRIC_WEAVER_IMAGES_COMPLETE_LEGACY = 'lace_visual_images_complete';
export const WS_FABRIC_WEAVER_VIDEO_COMPLETE_LEGACY = 'lace_visual_video_complete';

export const WS_START_FABRIC_WEAVER = 'start_fabric_weaver';
export const WS_VIDEO_FABRIC_WEAVER = 'fabric_weaver_video';
export const WS_FABRIC_WEAVER_IMAGES_COMPLETE = 'fabric_weaver_images_complete';
export const WS_FABRIC_WEAVER_PATTERN_VARIATIONS_COMPLETE = 'fabric_weaver_pattern_variations_complete';
export const WS_FABRIC_WEAVER_GARMENT_CAD_COMPLETE = 'fabric_weaver_garment_cad_complete';
export const WS_FABRIC_WEAVER_TRY_ON_COMPLETE = 'fabric_weaver_try_on_complete';
export const WS_FABRIC_WEAVER_VIDEO_COMPLETE = 'fabric_weaver_video_complete';

export function isFabricWeaverWorkflow(workflow) {
  return workflow === WORKFLOW_FABRIC_WEAVER || workflow === WORKFLOW_FABRIC_WEAVER_LEGACY;
}

export function normalizeFabricWeaverWorkflow(workflow) {
  return isFabricWeaverWorkflow(workflow) ? WORKFLOW_FABRIC_WEAVER : workflow;
}

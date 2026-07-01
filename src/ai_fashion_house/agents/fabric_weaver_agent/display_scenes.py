"""Model display scene presets for Panorama Weaver garment renders."""

from typing import Literal

DisplayScene = Literal["runway", "casual", "office"]

DEFAULT_DISPLAY_SCENE: DisplayScene = "runway"

DISPLAY_SCENES: tuple[DisplayScene, ...] = ("runway", "casual", "office")

_SCENE_POSE_HINTS: dict[DisplayScene, list[str]] = {
    "runway": [
        "front-facing editorial pose, full body, garment clearly visible from neckline to hem",
        "three-quarter angle, walking pose, fabric pattern readable on bodice and skirt",
    ],
    "casual": [
        "relaxed standing pose in an everyday lifestyle setting, full body, garment naturally draped",
        "casual walking pose on a city street, café terrace, or park path, fabric pattern readable on torso",
    ],
    "office": [
        "confident professional standing pose in a modern office or business lobby, full body",
        "walking through a contemporary workplace corridor, polished styling, fabric visible on the garment",
    ],
}

_SCENE_GARMENT_STYLING: dict[DisplayScene, str] = {
    "runway": (
        "## Scene & styling\n"
        "- High-fashion runway / editorial presentation\n"
        "- Minimalist aesthetic, luxury fashion magazine cover quality\n"
        "- Clean solid-color or geometric light-and-shadow studio background\n"
        "- Soft natural diffuse lighting with cinematic contrast\n"
    ),
    "casual": (
        "## Scene & styling\n"
        "- Everyday lifestyle fashion photography — NOT a runway or studio shoot\n"
        "- Authentic casual setting: city street, café, park, or relaxed indoor living space\n"
        "- Natural daylight or warm ambient light; approachable, lived-in atmosphere\n"
        "- Styling should feel wearable and relatable while keeping garment details readable\n"
    ),
    "office": (
        "## Scene & styling\n"
        "- Professional workplace fashion photography — NOT a runway show\n"
        "- Contemporary office environment: business lobby, meeting area, or modern open-plan workspace\n"
        "- Clean, polished corporate aesthetic with neutral tones and soft professional lighting\n"
        "- Confident business-casual to formal styling appropriate for office wear\n"
    ),
}

_SCENE_GRID_VISUAL_STYLE: dict[DisplayScene, str] = {
    "runway": (
        "[Visual Style & Lighting] Minimalist and sophisticated aesthetic. High-fashion, muted "
        "color palette (monochromatic, whites, greys). Cinematic studio lighting, featuring "
        "distinct, sharp geometric shadows (e.g., window pane shadow or grid pattern) cast on "
        "some backgrounds. The other backgrounds should be clean, contrasting grey and white "
        "surfaces, including smooth concrete texture.\n\n"
    ),
    "casual": (
        "[Visual Style & Lighting] Warm lifestyle editorial aesthetic. Natural daylight, soft "
        "shadows, and approachable color palette. Backgrounds may include urban streets, café "
        "interiors, greenery, or textured everyday walls — never a runway catwalk or sterile "
        "studio.\n\n"
    ),
    "office": (
        "[Visual Style & Lighting] Polished corporate lifestyle aesthetic. Neutral office tones "
        "(whites, greys, wood, glass). Soft professional lighting with clean lines. Backgrounds "
        "suggest a modern workplace — lobby, corridor, or meeting space — not a fashion runway.\n\n"
    ),
}


def normalize_display_scene(value: str | None) -> DisplayScene:
    if value in DISPLAY_SCENES:
        return value  # type: ignore[return-value]
    return DEFAULT_DISPLAY_SCENE


def get_scene_pose_hint(display_scene: str, variation: int) -> str:
    scene = normalize_display_scene(display_scene)
    poses = _SCENE_POSE_HINTS[scene]
    return poses[(variation - 1) % len(poses)]


def get_garment_scene_styling(display_scene: str) -> str:
    scene = normalize_display_scene(display_scene)
    return _SCENE_GARMENT_STYLING[scene]


def get_grid_visual_style(display_scene: str) -> str:
    scene = normalize_display_scene(display_scene)
    return _SCENE_GRID_VISUAL_STYLE[scene]

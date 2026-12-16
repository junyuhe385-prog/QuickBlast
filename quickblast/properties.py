"""Blender Add-on Preferences and Scene PropertyGroup for QuickBlast."""

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import config


def _poll_camera(self, obj):
    return obj.type == "CAMERA"


RESOLUTION_ITEMS = [
    ("HD_540", "HD 540 (960x540)", "Quarter HD 960x540"),
    ("HD_720", "HD 720 (1280x720)", "Standard HD 1280x720"),
    ("HD_1080", "HD 1080 (1920x1080)", "Full HD 1920x1080"),
    ("QHD_1440", "QHD 1440p (2560x1440)", "2K QHD 2560x1440"),
    ("UHD_4K", "4K UHD (3840x2160)", "4K UHD 3840x2160"),
    ("RENDER_SETTINGS", "From Render Settings", "Use scene render resolution"),
    ("CUSTOM", "Custom", "Manual width and height"),
]


class QuickBlastPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    default_output_dir: StringProperty(
        name="Default Output Folder",
        subtype="DIR_PATH",
        default="//playblasts/",
    )
    default_project: StringProperty(
        name="Default Project",
        default="MyProject",
    )
    default_artist: StringProperty(
        name="Default Artist",
        default="Artist",
    )
    custom_cjk_font: StringProperty(
        name="Custom CJK Font",
        subtype="FILE_PATH",
        default="",
        description="Optional custom .ttf/.ttc/.otf font used for Burn-in & Watermark",
    )
    external_ffmpeg_path: StringProperty(
        name="External FFmpeg Path (Optional)",
        subtype="FILE_PATH",
        default="",
        description="Optional external ffmpeg executable (not required; Blender VSE works standalone)",
    )
    last_playblast_path: StringProperty(
        name="Last Playblast Video",
        default="",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "default_output_dir")
        layout.prop(self, "default_project")
        layout.prop(self, "default_artist")
        layout.prop(self, "custom_cjk_font")
        layout.prop(self, "external_ffmpeg_path")
        detected = config.find_default_cjk_font(self.custom_cjk_font)
        if detected:
            layout.label(text=f"Active Font: {detected}", icon="CHECKMARK")
        else:
            layout.label(text="Active Font: Blender Built-in Default", icon="INFO")


class QuickBlastSettings(bpy.types.PropertyGroup):
    # --- Active preset tracking ---
    active_preset: StringProperty(name="Active Preset", default="solid_fast")

    # --- Capture block ---
    shading_mode: EnumProperty(
        name="Shading Mode",
        items=[
            ("WORKBENCH", "Workbench (Solid)", "Fast Workbench solid/material playblast (works headless & GUI)"),
            ("VIEWPORT", "Active 3D Viewport", "Exact 3D viewport capture via OpenGL playblast"),
            ("EEVEE", "EEVEE Preview", "Fast EEVEE real-time shaded preview"),
        ],
        default="WORKBENCH",
    )
    workbench_lighting: EnumProperty(
        name="Workbench Lighting",
        items=[
            ("STUDIO", "Studio", "Workbench studio lighting"),
            ("MATCAP", "MatCap", "MatCap shading"),
            ("FLAT", "Flat", "Flat unlit colors"),
        ],
        default="STUDIO",
    )
    workbench_color: EnumProperty(
        name="Color Mode",
        items=[
            ("MATERIAL", "Material", "Material viewport colors"),
            ("OBJECT", "Object", "Object display colors"),
            ("TEXTURE", "Texture", "Viewport textures"),
            ("SINGLE", "Single", "Uniform clay/white color"),
        ],
        default="MATERIAL",
    )
    workbench_shadows: BoolProperty(name="Shadows", default=False)
    workbench_cavity: BoolProperty(name="Cavity", default=True)
    workbench_outline: BoolProperty(name="Outline", default=True)
    eevee_samples: IntProperty(name="EEVEE Samples", default=16, min=1, max=256)

    use_active_camera: BoolProperty(name="Use Active Camera", default=True)
    camera: PointerProperty(name="Camera", type=bpy.types.Object, poll=_poll_camera)

    resolution_preset: EnumProperty(
        name="Resolution",
        items=RESOLUTION_ITEMS,
        default="HD_1080",
    )
    custom_width: IntProperty(name="Width", default=1920, min=64, max=8192)
    custom_height: IntProperty(name="Height", default=1080, min=64, max=8192)

    frame_range_mode: EnumProperty(
        name="Frame Range",
        items=[
            ("TIMELINE", "Timeline", "Use current scene frame range"),
            ("CUSTOM", "Custom Range", "Use custom start/end frames without altering timeline"),
        ],
        default="TIMELINE",
    )
    custom_start: IntProperty(name="Start Frame", default=1, min=-100000, max=1000000)
    custom_end: IntProperty(name="End Frame", default=120, min=-100000, max=1000000)
    show_overlays: BoolProperty(name="Show Overlays", default=False)

    # --- Output & naming block ---
    output_dir: StringProperty(name="Output Folder", subtype="DIR_PATH", default="//playblasts/")
    project: StringProperty(name="Project", default="MyProject")
    shot: StringProperty(name="Shot", default="SH001")
    department: StringProperty(name="Department", default="Animation")
    artist: StringProperty(name="Artist", default="Artist")

    codec: EnumProperty(
        name="Codec",
        items=[
            ("H264_MP4", "H.264 (.mp4)", "MP4 H.264 universal preview"),
            ("H265_MP4", "HEVC H.265 (.mp4)", "MP4 HEVC compact encoding"),
            ("PRORES_MOV", "ProRes (.mov)", "QuickTime ProRes 422"),
            ("DNXHD_MOV", "DNxHD (.mov)", "QuickTime DNxHD"),
        ],
        default="H264_MP4",
    )
    quality: EnumProperty(
        name="Quality",
        items=[
            ("HIGH", "High", "High quality"),
            ("MEDIUM", "Medium", "Balanced file size"),
            ("PERC_LOSSLESS", "Perceptually Lossless", "Near-lossless quality"),
            ("LOSSLESS", "Lossless", "Lossless encoding"),
        ],
        default="HIGH",
    )
    auto_version: BoolProperty(name="Auto Version (_v001)", default=True)
    overwrite_existing: BoolProperty(name="Overwrite Existing", default=False)

    # --- Motion Blur ---
    motion_blur_enabled: BoolProperty(name="Motion Blur", default=False)
    motion_blur_samples: EnumProperty(
        name="Samples",
        items=[
            ("2", "Draft (2 samples)", "Fast 2-sample motion blur"),
            ("3", "Fast (3 samples)", "3-sample motion blur"),
            ("4", "Production (4 samples)", "4-sample motion blur"),
            ("6", "High (6 samples)", "6-sample motion blur"),
            ("8", "Very High (8 samples)", "Smooth 8-sample motion blur"),
        ],
        default="3",
    )
    motion_blur_shutter: FloatProperty(
        name="Shutter",
        default=0.2,
        min=0.0,
        max=0.9,
        precision=3,
    )

    # --- Burn-in (HUD) ---
    burnin_enabled: BoolProperty(name="Burn-in (HUD)", default=True)
    burnin_tl1: StringProperty(name="Top Left 1", default="{project}")
    burnin_tl2: StringProperty(name="Top Left 2", default="{shot} · {department}")
    burnin_tr1: StringProperty(name="Top Right 1", default="{artist}")
    burnin_tr2: StringProperty(name="Top Right 2", default="{date}")
    burnin_bl1: StringProperty(name="Bottom Left 1", default="{camera}")
    burnin_bl2: StringProperty(name="Bottom Left 2", default="{focal_length}")
    burnin_br1: StringProperty(name="Bottom Right 1", default="帧 {frame} / {range}")
    burnin_br2: StringProperty(name="Bottom Right 2", default="{timecode} @ {fps}fps")
    burnin_font_size: EnumProperty(
        name="Font Size",
        items=[
            ("SMALL", "Small", "Compact burn-in text"),
            ("MEDIUM", "Medium", "Balanced burn-in text"),
            ("LARGE", "Large", "Large readable burn-in text"),
        ],
        default="MEDIUM",
    )
    burnin_color: FloatVectorProperty(
        name="Text Color",
        subtype="COLOR",
        size=4,
        min=0.0,
        max=1.0,
        default=(0.95, 0.95, 0.95, 1.0),
    )
    burnin_use_box: BoolProperty(name="Background Box", default=True)
    burnin_box_alpha: FloatProperty(name="Box Opacity", default=0.45, min=0.0, max=1.0)

    # --- Watermark ---
    watermark_enabled: BoolProperty(name="Watermark", default=False)
    watermark_type: EnumProperty(
        name="Watermark Type",
        items=[
            ("TEXT", "Text", "Text watermark overlay"),
            ("IMAGE", "Image", "PNG image watermark overlay"),
        ],
        default="TEXT",
    )
    watermark_text: StringProperty(name="Watermark Text", default="内部审核 · CONFIDENTIAL DRAFT")
    watermark_image_path: StringProperty(name="Watermark Image", subtype="FILE_PATH", default="")
    watermark_opacity: IntProperty(name="Opacity", default=22, min=0, max=100, subtype="PERCENTAGE")
    watermark_position: EnumProperty(
        name="Position",
        items=[
            ("CENTER", "Center", "Center of frame"),
            ("TOP_LEFT", "Top Left", "Top-left corner"),
            ("TOP_RIGHT", "Top Right", "Top-right corner"),
            ("BOTTOM_LEFT", "Bottom Left", "Bottom-left corner"),
            ("BOTTOM_RIGHT", "Bottom Right", "Bottom-right corner"),
        ],
        default="CENTER",
    )
    watermark_size: EnumProperty(
        name="Watermark Size",
        items=[
            ("SMALL", "Small", "Small watermark"),
            ("MEDIUM", "Medium", "Medium watermark"),
            ("LARGE", "Large", "Large watermark"),
        ],
        default="LARGE",
    )

    # --- Framing & Guides ---
    letterbox_enabled: BoolProperty(name="Cinematic Letterbox", default=False)
    letterbox_aspect: EnumProperty(
        name="Aspect Ratio",
        items=[
            ("2.39:1", "2.39:1 (CinemaScope)", "Anamorphic widescreen 2.39:1"),
            ("1.85:1", "1.85:1 (Flat)", "Theatrical flat 1.85:1"),
            ("16:9", "16:9 (HD/TV)", "Standard widescreen 16:9"),
            ("4:3", "4:3 (Classic)", "Classic 4:3"),
            ("1:1", "1:1 (Square)", "Square social format"),
            ("CUSTOM", "Custom", "Custom aspect ratio"),
        ],
        default="2.39:1",
    )
    letterbox_custom_aspect: FloatProperty(name="Custom Aspect", default=2.39, min=0.2, max=10.0)
    letterbox_opacity: FloatProperty(name="Matte Opacity", default=1.0, min=0.0, max=1.0)
    thirds_grid_enabled: BoolProperty(name="Rule of Thirds Grid", default=False)
    viewport_guides_enabled: BoolProperty(name="Viewport Live Guides", default=True)

    # --- Audio & Files ---
    include_audio: BoolProperty(name="Include Audio", default=True)
    keep_frames: BoolProperty(name="Keep Image Sequence", default=False)
    auto_play: BoolProperty(name="Play After Render", default=False)

    # --- Multi-View ---
    layout_mode: EnumProperty(
        name="Layout",
        items=[
            ("SINGLE", "Single View", "Standard single-camera playblast"),
            ("TWO_H", "2 Views (Side-by-Side)", "Two cameras side by side"),
            ("TWO_V", "2 Views (Stacked)", "Two cameras stacked vertically"),
            ("QUAD", "4 Views (Quad)", "Four cameras in a 2x2 grid"),
        ],
        default="SINGLE",
    )
    cam_slot_1: PointerProperty(name="Slot 1 Camera", type=bpy.types.Object, poll=_poll_camera)
    cam_slot_2: PointerProperty(name="Slot 2 Camera", type=bpy.types.Object, poll=_poll_camera)
    cam_slot_3: PointerProperty(name="Slot 3 Camera", type=bpy.types.Object, poll=_poll_camera)
    cam_slot_4: PointerProperty(name="Slot 4 Camera", type=bpy.types.Object, poll=_poll_camera)

    # --- UI Section Foldout States ---
    ui_show_motion_blur: BoolProperty(default=False)
    ui_show_burnin: BoolProperty(default=False)
    ui_show_watermark: BoolProperty(default=False)
    ui_show_framing: BoolProperty(default=False)
    ui_show_files: BoolProperty(default=False)
    ui_show_multiview: BoolProperty(default=False)


CLASSES = (
    QuickBlastPreferences,
    QuickBlastSettings,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.quickblast = PointerProperty(type=QuickBlastSettings)


def unregister():
    if hasattr(bpy.types.Scene, "quickblast"):
        del bpy.types.Scene.quickblast
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

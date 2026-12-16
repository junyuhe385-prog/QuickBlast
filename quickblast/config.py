"""Presets, constants, CJK font lookup, token substitution, and versioned path helpers."""

from datetime import datetime
import json
import os
import re

import bpy


RESOLUTION_PRESETS = {
    "HD_540": (960, 540, "HD 540 (960x540)"),
    "HD_720": (1280, 720, "HD 720 (1280x720)"),
    "HD_1080": (1920, 1080, "HD 1080 (1920x1080)"),
    "QHD_1440": (2560, 1440, "QHD 1440p (2560x1440)"),
    "UHD_4K": (3840, 2160, "4K UHD (3840x2160)"),
}

ASPECT_PRESETS = {
    "2.39:1": 2.39,
    "1.85:1": 1.85,
    "16:9": 16.0 / 9.0,
    "4:3": 4.0 / 3.0,
    "1:1": 1.0,
}

CODEC_PRESETS = {
    "H264_MP4": {"format": "MPEG4", "codec": "H264", "ext": ".mp4", "audio": "AAC"},
    "H265_MP4": {"format": "MPEG4", "codec": "H265", "ext": ".mp4", "audio": "AAC"},
    "PRORES_MOV": {"format": "QUICKTIME", "codec": "PRORES", "ext": ".mov", "audio": "PCM"},
    "DNXHD_MOV": {"format": "QUICKTIME", "codec": "DNXHD", "ext": ".mov", "audio": "PCM"},
}

BUILTIN_PRESETS = {
    "solid_fast": {
        "label": "实体极速",
        "values": {
            "shading_mode": "WORKBENCH",
            "resolution_preset": "HD_720",
            "codec": "H264_MP4",
            "quality": "HIGH",
            "motion_blur_enabled": False,
            "burnin_enabled": True,
            "burnin_tl1": "{project} | {shot}",
            "burnin_tl2": "",
            "burnin_tr1": "{camera} | {focal_length}",
            "burnin_tr2": "",
            "burnin_bl1": "{artist}",
            "burnin_bl2": "",
            "burnin_br1": "Frame: {frame} ({range})",
            "burnin_br2": "{fps} fps",
            "watermark_enabled": False,
        },
    },
    "dailies": {
        "label": "每日样片",
        "values": {
            "shading_mode": "WORKBENCH",
            "resolution_preset": "HD_1080",
            "codec": "H264_MP4",
            "quality": "HIGH",
            "motion_blur_enabled": False,
            "burnin_enabled": True,
            "burnin_tl1": "{project}",
            "burnin_tl2": "{shot} · {department}",
            "burnin_tr1": "{artist}",
            "burnin_tr2": "{date}",
            "burnin_bl1": "{camera}",
            "burnin_bl2": "{focal_length}",
            "burnin_br1": "帧 {frame} / {range}",
            "burnin_br2": "{timecode} @ {fps}fps",
            "watermark_enabled": False,
        },
    },
    "client_review": {
        "label": "客户审核",
        "values": {
            "shading_mode": "EEVEE",
            "eevee_samples": 16,
            "resolution_preset": "HD_1080",
            "codec": "H264_MP4",
            "quality": "HIGH",
            "motion_blur_enabled": True,
            "motion_blur_samples": "4",
            "burnin_enabled": True,
            "burnin_tl1": "{project} - {shot}",
            "burnin_tl2": "",
            "burnin_tr1": "{date}",
            "burnin_tr2": "",
            "burnin_bl1": "{camera}",
            "burnin_bl2": "",
            "burnin_br1": "Frame {frame}",
            "burnin_br2": "",
            "watermark_enabled": True,
            "watermark_type": "TEXT",
            "watermark_text": "内部审核 · CLIENT REVIEW",
            "watermark_opacity": 22,
            "watermark_position": "CENTER",
            "watermark_size": "LARGE",
        },
    },
    "final": {
        "label": "最终交付",
        "values": {
            "shading_mode": "EEVEE",
            "eevee_samples": 32,
            "resolution_preset": "HD_1080",
            "codec": "PRORES_MOV",
            "quality": "PERC_LOSSLESS",
            "motion_blur_enabled": True,
            "motion_blur_samples": "6",
            "burnin_enabled": False,
            "watermark_enabled": False,
        },
    },
}

PRESET_PERSIST_KEYS = (
    "shading_mode", "workbench_lighting", "workbench_color",
    "workbench_shadows", "workbench_cavity", "workbench_outline",
    "eevee_samples", "resolution_preset", "custom_width", "custom_height",
    "codec", "quality", "motion_blur_enabled", "motion_blur_samples",
    "motion_blur_shutter", "burnin_enabled",
    "burnin_tl1", "burnin_tl2", "burnin_tr1", "burnin_tr2",
    "burnin_bl1", "burnin_bl2", "burnin_br1", "burnin_br2",
    "burnin_font_size", "burnin_use_box", "burnin_box_alpha",
    "watermark_enabled", "watermark_type", "watermark_text",
    "watermark_image_path", "watermark_opacity", "watermark_position",
    "watermark_size", "letterbox_enabled", "letterbox_aspect",
    "letterbox_custom_aspect", "letterbox_opacity", "thirds_grid_enabled",
    "include_audio", "keep_frames", "show_overlays",
)


def find_default_cjk_font(custom_path=""):
    """Locate a reliable CJK-capable TTF/TTC font for VSE text burn-in."""
    candidates = []
    if custom_path:
        candidates.append(custom_path)
    candidates.extend([
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simkai.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ])
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def get_presets_file_path():
    cfg_dir = bpy.utils.user_resource("CONFIG", path="quickblast", create=True)
    return os.path.join(cfg_dir, "presets.json")


def load_user_presets():
    path = get_presets_file_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_user_preset(name, values):
    presets = load_user_presets()
    presets[name] = values
    path = get_presets_file_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(presets, fh, ensure_ascii=False, indent=2)


def delete_user_preset(name):
    presets = load_user_presets()
    if name in presets:
        del presets[name]
        with open(get_presets_file_path(), "w", encoding="utf-8") as fh:
            json.dump(presets, fh, ensure_ascii=False, indent=2)
        return True
    return False


def format_timecode(frame, fps):
    fps_int = max(1, int(round(fps or 24.0)))
    total_frames = max(0, int(frame))
    ff = total_frames % fps_int
    total_sec = total_frames // fps_int
    ss = total_sec % 60
    mm = (total_sec // 60) % 60
    hh = total_sec // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def build_token_context(scene, qb, cam_obj, frame_start, frame_end, frame=None):
    fps = scene.render.fps / (scene.render.fps_base or 1.0)
    cur_frame = frame_start if frame is None else int(frame)
    cam_name = cam_obj.name if cam_obj else "None"
    focal = ""
    if cam_obj and cam_obj.type == "CAMERA" and cam_obj.data:
        focal = f"{cam_obj.data.lens:.0f}mm"
    scene_file = os.path.splitext(os.path.basename(bpy.data.filepath))[0] if bpy.data.filepath else scene.name
    return {
        "project": (qb.project or "Project").strip(),
        "shot": (qb.shot or "SH001").strip(),
        "department": (qb.department or "Animation").strip(),
        "artist": (qb.artist or "Artist").strip(),
        "camera": cam_name,
        "focal_length": focal,
        "frame": f"{cur_frame:04d}",
        "range": f"{frame_start}-{frame_end}",
        "fps": f"{fps:g}",
        "date": datetime.now().strftime("%Y-%m-%d"),
        "scene": scene_file,
        "timecode": format_timecode(cur_frame, fps),
    }


def resolve_tokens(template, ctx):
    if not template:
        return ""
    result = template
    for key, val in ctx.items():
        result = result.replace("{" + key + "}", str(val))
    return result


def resolve_output_dir(raw_dir):
    raw = (raw_dir or "//playblasts/").strip()
    if raw.startswith("//"):
        if bpy.data.filepath:
            abs_dir = bpy.path.abspath(raw)
        else:
            import tempfile
            sub = raw[2:].lstrip("/\\") or "quickblast"
            abs_dir = os.path.join(tempfile.gettempdir(), "quickblast", sub)
    else:
        abs_dir = bpy.path.abspath(raw)
    return os.path.normpath(abs_dir)


def sanitize_filename(name):
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name or "").strip(" ._")
    return cleaned or "playblast"


def compute_output_path(scene, qb):
    out_dir = resolve_output_dir(qb.output_dir)
    codec_info = CODEC_PRESETS.get(qb.codec, CODEC_PRESETS["H264_MP4"])
    ext = codec_info["ext"]
    shot = (qb.shot or "").strip()
    dept = (qb.department or "").strip()
    parts = [p for p in (shot, dept) if p]
    base = sanitize_filename("_".join(parts) if parts else "playblast")

    if not qb.auto_version:
        return os.path.join(out_dir, f"{base}{ext}")

    max_ver = 0
    pat = re.compile(rf"^{re.escape(base)}_v(\d+){re.escape(ext)}$", re.IGNORECASE)
    if os.path.isdir(out_dir):
        for fname in os.listdir(out_dir):
            m = pat.match(fname)
            if m:
                max_ver = max(max_ver, int(m.group(1)))
    next_ver = max_ver + 1
    return os.path.join(out_dir, f"{base}_v{next_ver:03d}{ext}")

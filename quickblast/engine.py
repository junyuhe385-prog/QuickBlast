"""Core playblast capture, NumPy subframe motion blur, and VSE compositing engine."""

import os
import shutil
import time

import bpy
import numpy as np

from . import config


def _get_strips(seq_editor):
    return seq_editor.strips if hasattr(seq_editor, "strips") else seq_editor.sequences


def _new_effect(strips, name, effect_type, channel, frame_start, length):
    try:
        return strips.new_effect(
            name=name,
            type=effect_type,
            channel=channel,
            frame_start=frame_start,
            length=length,
        )
    except TypeError:
        return strips.new_effect(
            name=name,
            type=effect_type,
            channel=channel,
            frame_start=frame_start,
            frame_end=frame_start + length,
        )


def _set_image_format(render, fmt="PNG", color_mode="RGBA"):
    img = render.image_settings
    if hasattr(img, "media_type"):
        img.media_type = "IMAGE"
    img.file_format = fmt
    img.color_mode = color_mode


def _set_video_format(render, codec_id, quality_id, include_audio=False):
    preset = config.CODEC_PRESETS.get(codec_id, config.CODEC_PRESETS["H264_MP4"])
    img = render.image_settings
    if hasattr(img, "media_type"):
        img.media_type = "VIDEO"
    img.file_format = "FFMPEG"
    ff = render.ffmpeg
    ff.format = preset["format"]
    ff.codec = preset["codec"]
    ff.constant_rate_factor = quality_id
    ff.audio_codec = preset["audio"] if include_audio else "NONE"


def _resolve_eevee_engine():
    enum_items = bpy.context.scene.render.bl_rna.properties["engine"].enum_items
    valid = {item.identifier for item in enum_items}
    if "BLENDER_EEVEE" in valid:
        return "BLENDER_EEVEE"
    if "BLENDER_EEVEE_NEXT" in valid:
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_WORKBENCH"


class _SceneStateGuard:
    """Snapshot and unconditionally restore scene, render, shading, and viewport settings."""

    def __init__(self, scene):
        self.scene = scene
        self._data = {}
        self._v3d_overlays = []

    def __enter__(self):
        sc = self.scene
        r = sc.render
        img = r.image_settings
        ff = r.ffmpeg
        sh = sc.display.shading

        self._data = {
            "engine": r.engine,
            "camera": sc.camera,
            "filepath": r.filepath,
            "use_file_extension": r.use_file_extension,
            "res_x": r.resolution_x,
            "res_y": r.resolution_y,
            "res_pct": r.resolution_percentage,
            "frame_start": sc.frame_start,
            "frame_end": sc.frame_end,
            "frame_current": sc.frame_current,
            "use_sequencer": r.use_sequencer,
            "use_compositing": r.use_compositing,
            "use_stamp": r.use_stamp,
            "use_motion_blur": r.use_motion_blur,
            "media_type": getattr(img, "media_type", None),
            "file_format": img.file_format,
            "color_mode": img.color_mode,
            "quality": img.quality,
            "compression": img.compression,
            "ff_format": ff.format,
            "ff_codec": ff.codec,
            "ff_crf": ff.constant_rate_factor,
            "ff_audio": ff.audio_codec,
            "sh_light": sh.light,
            "sh_color": sh.color_type,
            "sh_shadows": sh.show_shadows,
            "sh_cavity": sh.show_cavity,
            "sh_outline": sh.show_object_outline,
            "eevee_samples": getattr(sc.eevee, "taa_render_samples", None),
        }

        if not bpy.app.background and bpy.context.screen:
            for area in bpy.context.screen.areas:
                if area.type == "VIEW_3D":
                    sp = area.spaces.active
                    self._v3d_overlays.append((sp, sp.overlay.show_overlays))
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        sc = self.scene
        r = sc.render
        img = r.image_settings
        ff = r.ffmpeg
        sh = sc.display.shading
        d = self._data

        try:
            r.engine = d["engine"]
            sc.camera = d["camera"]
            r.filepath = d["filepath"]
            r.use_file_extension = d["use_file_extension"]
            r.resolution_x = d["res_x"]
            r.resolution_y = d["res_y"]
            r.resolution_percentage = d["res_pct"]
            sc.frame_start = d["frame_start"]
            sc.frame_end = d["frame_end"]
            sc.frame_set(d["frame_current"])
            r.use_sequencer = d["use_sequencer"]
            r.use_compositing = d["use_compositing"]
            r.use_stamp = d["use_stamp"]
            r.use_motion_blur = d["use_motion_blur"]

            if d["media_type"] is not None and hasattr(img, "media_type"):
                try:
                    img.media_type = d["media_type"]
                except Exception:
                    pass
            try:
                img.file_format = d["file_format"]
            except Exception:
                pass
            for attr, val in (("color_mode", d["color_mode"]), ("quality", d["quality"]), ("compression", d["compression"])):
                try:
                    setattr(img, attr, val)
                except Exception:
                    pass

            for attr, val in (
                ("format", d["ff_format"]),
                ("codec", d["ff_codec"]),
                ("constant_rate_factor", d["ff_crf"]),
                ("audio_codec", d["ff_audio"]),
            ):
                try:
                    setattr(ff, attr, val)
                except Exception:
                    pass

            sh.light = d["sh_light"]
            sh.color_type = d["sh_color"]
            sh.show_shadows = d["sh_shadows"]
            sh.show_cavity = d["sh_cavity"]
            sh.show_object_outline = d["sh_outline"]

            if d["eevee_samples"] is not None and hasattr(sc.eevee, "taa_render_samples"):
                sc.eevee.taa_render_samples = d["eevee_samples"]

            for sp, orig_ov in self._v3d_overlays:
                try:
                    sp.overlay.show_overlays = orig_ov
                except Exception:
                    pass
        except Exception:
            pass
        return False


def get_target_resolution(scene, qb):
    if qb.resolution_preset in config.RESOLUTION_PRESETS:
        w, h, _ = config.RESOLUTION_PRESETS[qb.resolution_preset]
        return w, h
    if qb.resolution_preset == "CUSTOM":
        return max(64, int(qb.custom_width)), max(64, int(qb.custom_height))
    pct = (scene.render.resolution_percentage or 100) / 100.0
    return max(64, int(scene.render.resolution_x * pct)), max(64, int(scene.render.resolution_y * pct))


def get_frame_range(scene, qb):
    if qb.frame_range_mode == "CUSTOM":
        s = int(qb.custom_start)
        e = max(s, int(qb.custom_end))
        return s, e
    return int(scene.frame_start), max(int(scene.frame_start), int(scene.frame_end))


def _resolve_camera(scene, qb):
    if not qb.use_active_camera and qb.camera and qb.camera.name in bpy.data.objects:
        return qb.camera
    return scene.camera


def _camera_at_frame(scene, frame, fallback_cam):
    markers = [m for m in getattr(scene, "timeline_markers", ()) if getattr(m, "camera", None) is not None]
    if not markers:
        return fallback_cam
    markers.sort(key=lambda m: m.frame)
    active = fallback_cam
    for m in markers:
        if m.frame <= frame:
            active = m.camera
        else:
            break
    return active


def _resolve_multiview_cameras(scene, qb, primary_cam):
    slots = [qb.cam_slot_1, qb.cam_slot_2, qb.cam_slot_3, qb.cam_slot_4]
    count = {"SINGLE": 1, "TWO_H": 2, "TWO_V": 2, "QUAD": 4}.get(qb.layout_mode, 1)
    cams = []
    for idx in range(count):
        c = slots[idx]
        if c and c.name in bpy.data.objects:
            cams.append(c)
        else:
            cams.append(primary_cam)
    return cams


def _find_view3d_override():
    if bpy.app.background or not bpy.context.window:
        return None
    win = bpy.context.window
    screen = win.screen
    for area in screen.areas:
        if area.type == "VIEW_3D":
            for region in area.regions:
                if region.type == "WINDOW":
                    return {"window": win, "screen": screen, "area": area, "region": region}
    return None


def _configure_capture_engine(scene, qb):
    scene.render.use_sequencer = False
    scene.render.use_compositing = False
    scene.render.use_stamp = False
    scene.render.use_motion_blur = False
    _set_image_format(scene.render, fmt="PNG", color_mode="RGBA")
    scene.render.image_settings.compression = 15

    mode = qb.shading_mode
    use_opengl = False

    if mode == "VIEWPORT":
        override = _find_view3d_override()
        if override is not None:
            use_opengl = True
            space = override["area"].spaces.active
            space.overlay.show_overlays = qb.show_overlays
            if space.region_3d:
                space.region_3d.view_perspective = "CAMERA"
            return use_opengl, override
        # Headless fallback when no VIEW_3D exists
        mode = "WORKBENCH"

    if mode == "EEVEE":
        scene.render.engine = _resolve_eevee_engine()
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = max(1, int(qb.eevee_samples))
    else:
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light = qb.workbench_lighting
        sh.color_type = qb.workbench_color
        sh.show_shadows = qb.workbench_shadows
        sh.show_cavity = qb.workbench_cavity
        sh.show_object_outline = qb.workbench_outline

    return False, None


def _render_single_frame(scene, out_path, use_opengl, override):
    scene.render.filepath = out_path
    scene.render.use_file_extension = False
    if use_opengl and override is not None:
        with bpy.context.temp_override(**override):
            bpy.ops.render.opengl(write_still=True)
    else:
        bpy.ops.render.render(write_still=True)


def _capture_frames_standard(scene, qb, cam_obj, out_dir, width, height, frame_start, frame_end):
    os.makedirs(out_dir, exist_ok=True)
    scene.camera = cam_obj
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.frame_start = frame_start
    scene.frame_end = frame_end
    scene.render.filepath = os.path.join(out_dir, "frame_")
    scene.render.use_file_extension = True

    use_opengl, override = _configure_capture_engine(scene, qb)
    if use_opengl and override is not None:
        with bpy.context.temp_override(**override):
            bpy.ops.render.opengl(animation=True)
    else:
        bpy.ops.render.render(animation=True)

    files = sorted(
        f for f in os.listdir(out_dir) if f.lower().endswith(".png")
    )
    if not files:
        raise RuntimeError(f"Capture produced no PNG frames in {out_dir}")
    return files


def _capture_frames_motion_blur(scene, qb, cam_obj, out_dir, width, height, frame_start, frame_end):
    os.makedirs(out_dir, exist_ok=True)
    scene.camera = cam_obj
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100

    use_opengl, override = _configure_capture_engine(scene, qb)
    samples = max(2, int(qb.motion_blur_samples))
    shutter = max(0.0, min(0.9, float(qb.motion_blur_shutter)))

    if shutter <= 0.0:
        return _capture_frames_standard(scene, qb, cam_obj, out_dir, width, height, frame_start, frame_end)

    tmp_sample_path = os.path.join(out_dir, "_mb_sample.png")
    out_files = []
    out_img = bpy.data.images.new("_qb_mb_accum", width=width, height=height, alpha=True)
    try:
        for frame in range(frame_start, frame_end + 1):
            acc = None
            for k in range(samples):
                offset = ((k / float(samples - 1)) - 0.5) * shutter
                eval_val = frame + offset
                int_f = int(np.floor(eval_val))
                sub_f = float(eval_val - int_f)
                scene.frame_set(int_f, subframe=sub_f)
                _render_single_frame(scene, tmp_sample_path, use_opengl, override)

                sample_img = bpy.data.images.load(tmp_sample_path, check_existing=False)
                try:
                    buf = np.empty(width * height * 4, dtype=np.float32)
                    sample_img.pixels.foreach_get(buf)
                    if acc is None:
                        acc = buf
                    else:
                        acc += buf
                finally:
                    bpy.data.images.remove(sample_img)

            acc /= float(samples)
            final_name = f"frame_{frame:04d}.png"
            final_path = os.path.join(out_dir, final_name)
            out_img.pixels.foreach_set(acc)
            out_img.filepath_raw = final_path
            out_img.file_format = "PNG"
            out_img.save()
            out_files.append(final_name)
    finally:
        if os.path.isfile(tmp_sample_path):
            try:
                os.remove(tmp_sample_path)
            except Exception:
                pass
        if out_img.name in bpy.data.images:
            bpy.data.images.remove(out_img)

    return out_files


def _load_image_sequence_strip(strips, name, folder, filenames, channel, length):
    first = os.path.join(folder, filenames[0])
    strip = strips.new_image(name=name, filepath=first, channel=channel, frame_start=1)
    for fn in filenames[1:]:
        strip.elements.append(fn)
    # Match exact length if fewer files or single static
    if len(filenames) < length:
        strip.frame_final_duration = length
    return strip


def _add_letterbox_strips(strips, width, height, target_aspect, opacity, length):
    if target_aspect <= 0 or height <= 0:
        return
    res_aspect = width / float(height)
    if abs(target_aspect - res_aspect) < 0.01:
        return

    bars = []
    if target_aspect > res_aspect:
        active_h = width / target_aspect
        bar_h = max(1.0, (height - active_h) / 2.0)
        sy = bar_h / float(height)
        dy = (height - bar_h) / 2.0
        bars.append(("QB_Matte_Top", 1.0, sy, 0.0, dy))
        bars.append(("QB_Matte_Bot", 1.0, sy, 0.0, -dy))
    else:
        active_w = height * target_aspect
        bar_w = max(1.0, (width - active_w) / 2.0)
        sx = bar_w / float(width)
        dx = (width - bar_w) / 2.0
        bars.append(("QB_Matte_Left", sx, 1.0, -dx, 0.0))
        bars.append(("QB_Matte_Right", sx, 1.0, dx, 0.0))

    for idx, (bname, sx, sy, ox, oy) in enumerate(bars):
        st = _new_effect(strips, bname, "COLOR", 12 + idx, 1, length)
        st.color = (0.0, 0.0, 0.0)
        st.blend_type = "ALPHA_OVER"
        st.blend_alpha = opacity
        st.transform.scale_x = sx
        st.transform.scale_y = sy
        st.transform.offset_x = ox
        st.transform.offset_y = oy


def _add_thirds_grid_strips(strips, width, height, length):
    line_px = max(2.0, min(width, height) * 0.0022)
    ch = 15
    for idx, frac in enumerate((1.0 / 3.0, 2.0 / 3.0)):
        vx = (frac - 0.5) * width
        sv = _new_effect(strips, f"QB_ThirdV_{idx}", "COLOR", ch, 1, length)
        sv.color = (0.95, 0.95, 0.95)
        sv.blend_type = "ALPHA_OVER"
        sv.blend_alpha = 0.45
        sv.transform.scale_x = line_px / float(width)
        sv.transform.scale_y = 1.0
        sv.transform.offset_x = vx
        ch += 1

        hy = (frac - 0.5) * height
        sh = _new_effect(strips, f"QB_ThirdH_{idx}", "COLOR", ch, 1, length)
        sh.color = (0.95, 0.95, 0.95)
        sh.blend_type = "ALPHA_OVER"
        sh.blend_alpha = 0.45
        sh.transform.scale_x = 1.0
        sh.transform.scale_y = line_px / float(height)
        sh.transform.offset_y = hy
        ch += 1


def _configure_text_strip(st, text, font_datablock, font_size, color, loc_x, loc_y, align_x, anchor_y, use_box=False, box_alpha=0.45):
    st.text = text
    if font_datablock is not None:
        st.font = font_datablock
    st.font_size = font_size
    st.color = (color[0], color[1], color[2], color[3])
    st.location = (loc_x, loc_y)
    st.alignment_x = align_x
    st.anchor_x = align_x
    st.anchor_y = anchor_y
    st.wrap_width = 0.0
    st.blend_type = "ALPHA_OVER"
    st.use_shadow = True
    st.shadow_color = (0.0, 0.0, 0.0, 0.8)
    st.use_box = use_box
    if use_box:
        st.box_color = (0.0, 0.0, 0.0, box_alpha)
        st.box_margin = 0.008
        st.box_roundness = 0.2


def _build_burnin_strips(strips, qb, width, height, length, font_datablock, base_ctx, frame_start):
    scale_map = {"SMALL": 0.022, "MEDIUM": 0.028, "LARGE": 0.036}
    px_size = max(14.0, height * scale_map.get(qb.burnin_font_size, 0.028))
    line_step = max(0.032, (px_size * 1.45) / float(height))
    mx = 0.02
    my = 0.025

    corners = [
        ("tl1", qb.burnin_tl1, mx, 1.0 - my, "LEFT", "TOP"),
        ("tl2", qb.burnin_tl2, mx, 1.0 - my - line_step, "LEFT", "TOP"),
        ("tr1", qb.burnin_tr1, 1.0 - mx, 1.0 - my, "RIGHT", "TOP"),
        ("tr2", qb.burnin_tr2, 1.0 - mx, 1.0 - my - line_step, "RIGHT", "TOP"),
        ("bl1", qb.burnin_bl1, mx, my + line_step, "LEFT", "BOTTOM"),
        ("bl2", qb.burnin_bl2, mx, my, "LEFT", "BOTTOM"),
        ("br1", qb.burnin_br1, 1.0 - mx, my + line_step, "RIGHT", "BOTTOM"),
        ("br2", qb.burnin_br2, 1.0 - mx, my, "RIGHT", "BOTTOM"),
    ]

    dynamic_entries = []
    ch = 20
    for key, tmpl, lx, ly, ax, ay in corners:
        raw = (tmpl or "").strip()
        if not raw:
            continue
        st = _new_effect(strips, f"QB_Burnin_{key}", "TEXT", ch, 1, length)
        ch += 1
        resolved = config.resolve_tokens(raw, base_ctx)
        _configure_text_strip(
            st, resolved, font_datablock, px_size,
            qb.burnin_color, lx, ly, ax, ay,
            use_box=qb.burnin_use_box, box_alpha=qb.burnin_box_alpha,
        )
        if any(tok in raw for tok in ("{frame}", "{timecode}", "{camera}", "{focal_length}")):
            dynamic_entries.append((st.name, raw))
    return dynamic_entries


def _build_watermark_strip(strips, qb, width, height, length, font_datablock):
    if not qb.watermark_enabled:
        return []
    created_images = []
    alpha = max(0.0, min(1.0, qb.watermark_opacity / 100.0))
    pos_map = {
        "CENTER": (0.5, 0.5, "CENTER", "CENTER", 0.0, 0.0),
        "TOP_LEFT": (0.04, 0.92, "LEFT", "TOP", -0.35, 0.35),
        "TOP_RIGHT": (0.96, 0.92, "RIGHT", "TOP", 0.35, 0.35),
        "BOTTOM_LEFT": (0.04, 0.08, "LEFT", "BOTTOM", -0.35, -0.35),
        "BOTTOM_RIGHT": (0.96, 0.08, "RIGHT", "BOTTOM", 0.35, -0.35),
    }
    lx, ly, ax, ay, ox_f, oy_f = pos_map.get(qb.watermark_position, pos_map["CENTER"])
    ch = 30

    if qb.watermark_type == "IMAGE" and qb.watermark_image_path:
        img_path = bpy.path.abspath(qb.watermark_image_path)
        if os.path.isfile(img_path):
            st = strips.new_image(name="QB_Watermark_Img", filepath=img_path, channel=ch, frame_start=1)
            st.frame_final_duration = length
            st.blend_type = "ALPHA_OVER"
            st.blend_alpha = alpha
            size_frac = {"SMALL": 0.14, "MEDIUM": 0.24, "LARGE": 0.38}.get(qb.watermark_size, 0.24)
            ow = max(1, st.elements[0].orig_width)
            scale = (width * size_frac) / float(ow)
            st.transform.scale_x = scale
            st.transform.scale_y = scale
            st.transform.offset_x = ox_f * width
            st.transform.offset_y = oy_f * height
            return created_images

    wm_text = (qb.watermark_text or "").strip()
    if wm_text:
        size_frac = {"SMALL": 0.032, "MEDIUM": 0.052, "LARGE": 0.075}.get(qb.watermark_size, 0.075)
        px = max(18.0, height * size_frac)
        st = _new_effect(strips, "QB_Watermark_Txt", "TEXT", ch, 1, length)
        _configure_text_strip(
            st, wm_text, font_datablock, px,
            (1.0, 1.0, 1.0, 1.0), lx, ly, ax, ay, use_box=False,
        )
        st.blend_alpha = alpha
    return created_images


def _copy_audio_strips(orig_scene, temp_strips, frame_start, frame_end):
    se_orig = getattr(orig_scene, "sequence_editor", None)
    if se_orig is None:
        return
    ch = 35
    for src in _get_strips(se_orig):
        if src.type != "SOUND" or getattr(src, "mute", False):
            continue
        if src.frame_final_end < frame_start or src.frame_final_start > frame_end:
            continue
        snd = getattr(src, "sound", None)
        if snd is None or not snd.filepath:
            continue
        snd_path = bpy.path.abspath(snd.filepath)
        if not os.path.isfile(snd_path):
            continue
        new_start = int(src.frame_start - frame_start + 1)
        st = temp_strips.new_sound(name=f"QB_Audio_{src.name}", filepath=snd_path, channel=ch, frame_start=new_start)
        st.volume = src.volume
        ch += 1


def execute_playblast(context):
    """Run the full QuickBlast capture -> VSE composite -> video export pipeline."""
    scene = context.scene
    qb = scene.quickblast
    prefs = context.preferences.addons[__package__].preferences

    primary_cam = _resolve_camera(scene, qb)
    if primary_cam is None:
        raise RuntimeError("No active camera found in scene. Please add or assign a camera.")

    width, height = get_target_resolution(scene, qb)
    frame_start, frame_end = get_frame_range(scene, qb)
    length = frame_end - frame_start + 1

    out_path = config.compute_output_path(scene, qb)
    out_dir = os.path.dirname(out_path)
    os.makedirs(out_dir, exist_ok=True)

    if not qb.auto_version and not qb.overwrite_existing and os.path.exists(out_path):
        raise RuntimeError(f"Output file already exists and Overwrite is disabled: {out_path}")

    stamp = int(time.time() * 1000)
    tmp_root = os.path.join(out_dir, f"_qb_tmp_{stamp}")
    os.makedirs(tmp_root, exist_ok=True)

    cams = _resolve_multiview_cameras(scene, qb, primary_cam)
    if qb.layout_mode in ("TWO_H", "QUAD"):
        cap_w, cap_h = max(64, (width // 2) & ~1), max(64, (height // (2 if qb.layout_mode == "QUAD" else 1)) & ~1)
    elif qb.layout_mode == "TWO_V":
        cap_w, cap_h = max(64, width & ~1), max(64, (height // 2) & ~1)
    else:
        cap_w, cap_h = width, height

    captured_dirs = []
    with _SceneStateGuard(scene):
        for idx, cam in enumerate(cams):
            cam_dir = os.path.join(tmp_root, f"cam_{idx + 1}")
            use_mb = qb.motion_blur_enabled and qb.layout_mode == "SINGLE"
            if use_mb:
                files = _capture_frames_motion_blur(scene, qb, cam, cam_dir, cap_w, cap_h, frame_start, frame_end)
            else:
                files = _capture_frames_standard(scene, qb, cam, cam_dir, cap_w, cap_h, frame_start, frame_end)
            captured_dirs.append((cam_dir, files))

    # --- VSE Compositing & Final Encoding in isolated temporary scene ---
    temp_scene = bpy.data.scenes.new("_QuickBlast_Compose_TMP")
    orig_scene = context.window.scene if context.window else scene
    loaded_font = None
    handler_ref = None

    try:
        temp_scene.render.resolution_x = width
        temp_scene.render.resolution_y = height
        temp_scene.render.resolution_percentage = 100
        temp_scene.render.fps = scene.render.fps
        temp_scene.render.fps_base = scene.render.fps_base
        temp_scene.frame_start = 1
        temp_scene.frame_end = length
        temp_scene.render.use_sequencer = True
        temp_scene.render.use_compositing = False
        try:
            temp_scene.view_settings.view_transform = "Standard"
        except Exception:
            pass

        temp_scene.sequence_editor_create()
        strips = _get_strips(temp_scene.sequence_editor)

        # Place captured camera sequences according to layout_mode
        if qb.layout_mode == "SINGLE":
            _load_image_sequence_strip(strips, "QB_Cam_1", captured_dirs[0][0], captured_dirs[0][1], 1, length)
        elif qb.layout_mode == "TWO_H":
            offsets = ((-width / 4.0, 0.0), (width / 4.0, 0.0))
            for i, (ox, oy) in enumerate(offsets):
                st = _load_image_sequence_strip(strips, f"QB_Cam_{i+1}", captured_dirs[i][0], captured_dirs[i][1], i + 1, length)
                st.transform.offset_x = ox
                st.transform.offset_y = oy
        elif qb.layout_mode == "TWO_V":
            offsets = ((0.0, height / 4.0), (0.0, -height / 4.0))
            for i, (ox, oy) in enumerate(offsets):
                st = _load_image_sequence_strip(strips, f"QB_Cam_{i+1}", captured_dirs[i][0], captured_dirs[i][1], i + 1, length)
                st.transform.offset_x = ox
                st.transform.offset_y = oy
        elif qb.layout_mode == "QUAD":
            offsets = (
                (-width / 4.0, height / 4.0),
                (width / 4.0, height / 4.0),
                (-width / 4.0, -height / 4.0),
                (width / 4.0, -height / 4.0),
            )
            for i, (ox, oy) in enumerate(offsets):
                st = _load_image_sequence_strip(strips, f"QB_Cam_{i+1}", captured_dirs[i][0], captured_dirs[i][1], i + 1, length)
                st.transform.offset_x = ox
                st.transform.offset_y = oy

        # Letterbox & Thirds grid
        if qb.letterbox_enabled:
            aspect = float(qb.letterbox_custom_aspect) if qb.letterbox_aspect == "CUSTOM" else config.ASPECT_PRESETS.get(qb.letterbox_aspect, 2.39)
            _add_letterbox_strips(strips, width, height, aspect, qb.letterbox_opacity, length)
        if qb.thirds_grid_enabled:
            _add_thirds_grid_strips(strips, width, height, length)

        # Load CJK font once if needed for Burn-in or Text Watermark
        font_path = config.find_default_cjk_font(prefs.custom_cjk_font)
        if font_path and (qb.burnin_enabled or (qb.watermark_enabled and qb.watermark_type == "TEXT")):
            try:
                loaded_font = bpy.data.fonts.load(font_path, check_existing=False)
            except Exception:
                loaded_font = None

        # Burn-in strips + dynamic per-frame token updater
        dynamic_entries = []
        if qb.burnin_enabled:
            base_ctx = config.build_token_context(scene, qb, primary_cam, frame_start, frame_end, frame_start)
            dynamic_entries = _build_burnin_strips(strips, qb, width, height, length, loaded_font, base_ctx, frame_start)

        if dynamic_entries:
            temp_scene.sequence_editor.use_cache_raw = False
            temp_scene.sequence_editor.use_cache_final = False
            base_ctx_tmpl = config.build_token_context(scene, qb, primary_cam, frame_start, frame_end, frame_start)
            fps_val = scene.render.fps / (scene.render.fps_base or 1.0)

            def _update_burnin_tokens(eval_scene, *_args):
                if eval_scene.name != temp_scene.name:
                    return
                actual_frame = frame_start + int(eval_scene.frame_current) - 1
                ctx = dict(base_ctx_tmpl)
                ctx["frame"] = f"{actual_frame:04d}"
                ctx["timecode"] = config.format_timecode(actual_frame, fps_val)
                if qb.use_active_camera:
                    active_cam = _camera_at_frame(scene, actual_frame, primary_cam)
                    ctx["camera"] = active_cam.name if active_cam else "None"
                    if active_cam and active_cam.type == "CAMERA" and active_cam.data:
                        ctx["focal_length"] = f"{active_cam.data.lens:.0f}mm"
                    else:
                        ctx["focal_length"] = ""
                se_local = eval_scene.sequence_editor
                if se_local is None:
                    return
                st_map = _get_strips(se_local)
                for st_name, tmpl in dynamic_entries:
                    st = st_map.get(st_name)
                    if st is not None:
                        st.text = config.resolve_tokens(tmpl, ctx)
                        if hasattr(st, "invalidate_cache"):
                            st.invalidate_cache("COMPOSITE")

            handler_ref = _update_burnin_tokens
            bpy.app.handlers.render_pre.append(handler_ref)

        # Watermark
        _build_watermark_strip(strips, qb, width, height, length, loaded_font)

        # Audio
        if qb.include_audio:
            _copy_audio_strips(scene, strips, frame_start, frame_end)

        # Encode final video
        _set_video_format(temp_scene.render, qb.codec, qb.quality, include_audio=qb.include_audio)
        temp_scene.render.filepath = out_path
        temp_scene.render.use_file_extension = False

        if context.window:
            context.window.scene = temp_scene
            bpy.ops.render.render(animation=True)
        else:
            with context.temp_override(scene=temp_scene):
                bpy.ops.render.render(animation=True)

        # Preserve or delete captured image sequence
        if qb.keep_frames:
            seq_root = os.path.join(out_dir, "sequences", os.path.splitext(os.path.basename(out_path))[0])
            os.makedirs(seq_root, exist_ok=True)
            for idx, (cam_dir, files) in enumerate(captured_dirs):
                target_sub = seq_root if len(captured_dirs) == 1 else os.path.join(seq_root, f"cam_{idx + 1}")
                os.makedirs(target_sub, exist_ok=True)
                for fn in files:
                    shutil.move(os.path.join(cam_dir, fn), os.path.join(target_sub, fn))

        prefs.last_playblast_path = out_path
        return out_path
    finally:
        if handler_ref is not None and handler_ref in bpy.app.handlers.render_pre:
            bpy.app.handlers.render_pre.remove(handler_ref)
        if context.window and orig_scene and orig_scene.name in bpy.data.scenes:
            context.window.scene = orig_scene
        if temp_scene and temp_scene.name in bpy.data.scenes:
            bpy.data.scenes.remove(temp_scene, do_unlink=True)
        if loaded_font is not None and loaded_font.name in bpy.data.fonts:
            try:
                bpy.data.fonts.remove(loaded_font)
            except Exception:
                pass
        if os.path.isdir(tmp_root):
            shutil.rmtree(tmp_root, ignore_errors=True)

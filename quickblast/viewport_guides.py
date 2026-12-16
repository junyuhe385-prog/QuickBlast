"""Live 3D Viewport GPU draw handler for QuickBlast Letterbox & Rule-of-Thirds guides."""

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
import gpu
from gpu_extras.batch import batch_for_shader

from . import config

_DRAW_HANDLE = None


def _draw_quad(shader, x0, y0, x1, y1, color):
    coords = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    batch = batch_for_shader(shader, "TRIS", {"pos": coords}, indices=((0, 1, 2), (0, 2, 3)))
    shader.uniform_float("color", color)
    batch.draw(shader)


def _draw_lines(shader, pairs, color):
    batch = batch_for_shader(shader, "LINES", {"pos": pairs})
    shader.uniform_float("color", color)
    batch.draw(shader)


def _camera_frame_rect(scene, region, rv3d, cam):
    frame = cam.data.view_frame(scene=scene)
    mat = cam.matrix_world
    pts = [location_3d_to_region_2d(region, rv3d, mat @ p) for p in frame]
    if any(p is None for p in pts):
        return None
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _draw_callback():
    context = bpy.context
    scene = getattr(context, "scene", None)
    if scene is None or not hasattr(scene, "quickblast"):
        return
    qb = scene.quickblast
    if not qb.viewport_guides_enabled:
        return
    if not (qb.letterbox_enabled or qb.thirds_grid_enabled):
        return

    region = context.region
    rv3d = context.region_data
    space = context.space_data
    if region is None or rv3d is None or space is None:
        return
    if rv3d.view_perspective != "CAMERA":
        return

    cam = space.camera if getattr(space, "use_local_camera", False) and space.camera else scene.camera
    if cam is None or cam.type != "CAMERA":
        return

    rect = _camera_frame_rect(scene, region, rv3d, cam)
    if rect is None:
        return
    x0, y0, x1, y1 = rect
    w = x1 - x0
    h = y1 - y0
    if w < 10 or h < 10:
        return

    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")
    try:
        if qb.letterbox_enabled:
            target_aspect = (
                float(qb.letterbox_custom_aspect)
                if qb.letterbox_aspect == "CUSTOM"
                else config.ASPECT_PRESETS.get(qb.letterbox_aspect, 2.39)
            )
            cur_aspect = w / float(h)
            alpha = max(0.0, min(1.0, qb.letterbox_opacity * 0.85))
            matte_col = (0.0, 0.0, 0.0, alpha)
            if target_aspect > cur_aspect + 0.01:
                active_h = w / target_aspect
                bar_h = max(0.0, (h - active_h) / 2.0)
                _draw_quad(shader, x0, y1 - bar_h, x1, y1, matte_col)
                _draw_quad(shader, x0, y0, x1, y0 + bar_h, matte_col)
            elif target_aspect < cur_aspect - 0.01:
                active_w = h * target_aspect
                bar_w = max(0.0, (w - active_w) / 2.0)
                _draw_quad(shader, x0, y0, x0 + bar_w, y1, matte_col)
                _draw_quad(shader, x1 - bar_w, y0, x1, y1, matte_col)

        if qb.thirds_grid_enabled:
            gx1 = x0 + w / 3.0
            gx2 = x0 + (2.0 * w) / 3.0
            gy1 = y0 + h / 3.0
            gy2 = y0 + (2.0 * h) / 3.0
            gpu.state.line_width_set(1.0)
            _draw_lines(
                shader,
                (
                    (gx1, y0), (gx1, y1),
                    (gx2, y0), (gx2, y1),
                    (x0, gy1), (x1, gy1),
                    (x0, gy2), (x1, gy2),
                ),
                (1.0, 1.0, 1.0, 0.45),
            )
    finally:
        gpu.state.blend_set("NONE")


def register():
    global _DRAW_HANDLE
    if _DRAW_HANDLE is None:
        _DRAW_HANDLE = bpy.types.SpaceView3D.draw_handler_add(_draw_callback, (), "WINDOW", "POST_PIXEL")


def unregister():
    global _DRAW_HANDLE
    if _DRAW_HANDLE is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_DRAW_HANDLE, "WINDOW")
        _DRAW_HANDLE = None

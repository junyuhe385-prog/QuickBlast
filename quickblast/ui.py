"""N-Panel UI for QuickBlast inside the 3D Viewport."""

import os

import bpy

from . import config, engine


def _section_header(layout, qb, fold_prop, title, toggle_prop=None, summary=""):
    box = layout.box()
    row = box.row(align=True)
    is_open = getattr(qb, fold_prop)
    icon = "DOWNARROW_HLT" if is_open else "RIGHTARROW"
    row.prop(qb, fold_prop, text="", icon=icon, emboss=False)
    row.label(text=title)
    if summary:
        sub = row.row()
        sub.alignment = "RIGHT"
        sub.enabled = False
        sub.label(text=summary)
    if toggle_prop is not None:
        row.prop(qb, toggle_prop, text="")
    return box, is_open


class VIEW3D_PT_quickblast_main(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "QuickBlast"
    bl_label = "QuickBlast Playblast"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        qb = scene.quickblast

        # === 1. Delivery Presets Bar ===
        pbox = layout.box()
        prow = pbox.row(align=True)
        prow.label(text="Delivery Presets", icon="PRESET")
        prow.operator("quickblast.save_user_preset", text="", icon="ADD")
        prow.operator("quickblast.reset_all", text="", icon="LOOP_BACK")

        grid = pbox.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        for pid, pdata in config.BUILTIN_PRESETS.items():
            op = grid.operator(
                "quickblast.apply_preset",
                text=pdata["label"],
                depress=(qb.active_preset == pid),
            )
            op.preset_id = pid

        user_presets = config.load_user_presets()
        if user_presets:
            for uname in sorted(user_presets.keys()):
                urow = pbox.row(align=True)
                op = urow.operator(
                    "quickblast.apply_preset",
                    text=uname,
                    icon="USER",
                    depress=(qb.active_preset == f"user:{uname}"),
                )
                op.preset_id = f"user:{uname}"
                del_op = urow.operator("quickblast.delete_user_preset", text="", icon="TRASH")
                del_op.preset_name = uname

        # === 2. Capture Settings ===
        cbox = layout.box()
        cbox.label(text="Capture", icon="CAMERA_DATA")
        col = cbox.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False

        col.prop(qb, "shading_mode")
        if qb.shading_mode == "WORKBENCH":
            col.prop(qb, "workbench_lighting")
            col.prop(qb, "workbench_color")
            srow = col.row(align=True)
            srow.prop(qb, "workbench_shadows", toggle=True)
            srow.prop(qb, "workbench_cavity", toggle=True)
            srow.prop(qb, "workbench_outline", toggle=True)
        elif qb.shading_mode == "EEVEE":
            col.prop(qb, "eevee_samples")
        elif qb.shading_mode == "VIEWPORT":
            col.prop(qb, "show_overlays")

        col.separator(factor=0.5)
        col.prop(qb, "use_active_camera")
        if not qb.use_active_camera:
            col.prop(qb, "camera")

        col.prop(qb, "resolution_preset")
        if qb.resolution_preset == "CUSTOM":
            rrow = col.row(align=True)
            rrow.prop(qb, "custom_width")
            rrow.prop(qb, "custom_height")

        col.prop(qb, "frame_range_mode")
        if qb.frame_range_mode == "CUSTOM":
            frow = col.row(align=True)
            frow.prop(qb, "custom_start")
            frow.prop(qb, "custom_end")

        # === 3. Output & Naming ===
        obox = layout.box()
        obox.label(text="Output & Naming", icon="OUTPUT")
        ocol = obox.column(align=True)
        ocol.use_property_split = True
        ocol.use_property_decorate = False
        ocol.prop(qb, "output_dir")
        ocol.prop(qb, "project")
        ocol.prop(qb, "shot")
        ocol.prop(qb, "department")
        ocol.prop(qb, "artist")
        ocol.separator(factor=0.4)
        ocol.prop(qb, "codec")
        ocol.prop(qb, "quality")
        vrow = ocol.row(align=True)
        vrow.prop(qb, "auto_version")
        if not qb.auto_version:
            vrow.prop(qb, "overwrite_existing")

        # === 4. Collapsible Sections ===
        # Motion Blur
        if qb.layout_mode != "SINGLE":
            mb_sum = "多视图下禁用"
        elif qb.motion_blur_enabled:
            mb_sum = f"{qb.motion_blur_samples}x · {qb.motion_blur_shutter:.2f}"
        else:
            mb_sum = "关"
        mb_box, mb_open = _section_header(layout, qb, "ui_show_motion_blur", "动态模糊", "motion_blur_enabled", mb_sum)
        if mb_open:
            mcol = mb_box.column(align=True)
            mcol.use_property_split = True
            mcol.use_property_decorate = False
            if qb.layout_mode != "SINGLE":
                mcol.label(text="Unavailable in Multi-View", icon="ERROR")
            else:
                mcol.enabled = qb.motion_blur_enabled
                mcol.prop(qb, "motion_blur_samples")
                mcol.prop(qb, "motion_blur_shutter")

        # Burn-in (HUD)
        bi_fields = sum(
            1
            for k in ("burnin_tl1", "burnin_tl2", "burnin_tr1", "burnin_tr2", "burnin_bl1", "burnin_bl2", "burnin_br1", "burnin_br2")
            if (getattr(qb, k) or "").strip()
        )
        bi_sum = f"{bi_fields} 行" if qb.burnin_enabled else "关"
        bi_box, bi_open = _section_header(layout, qb, "ui_show_burnin", "画面信息叠加 (Burn-in)", "burnin_enabled", bi_sum)
        if bi_open:
            bcol = bi_box.column(align=True)
            bcol.enabled = qb.burnin_enabled
            bcol.operator("quickblast.apply_standard_burnin", icon="PRESET")
            for k in ("burnin_tl1", "burnin_tl2", "burnin_tr1", "burnin_tr2", "burnin_bl1", "burnin_bl2", "burnin_br1", "burnin_br2"):
                bcol.prop(qb, k)
            bcol.separator(factor=0.4)
            bcol.use_property_split = True
            bcol.prop(qb, "burnin_font_size")
            bcol.prop(qb, "burnin_color")
            bcol.prop(qb, "burnin_use_box")
            if qb.burnin_use_box:
                bcol.prop(qb, "burnin_box_alpha")

        # Watermark
        wm_sum = (f"{qb.watermark_opacity}%" if qb.watermark_enabled else "关")
        wm_box, wm_open = _section_header(layout, qb, "ui_show_watermark", "画面水印", "watermark_enabled", wm_sum)
        if wm_open:
            wcol = wm_box.column(align=True)
            wcol.use_property_split = True
            wcol.use_property_decorate = False
            wcol.enabled = qb.watermark_enabled
            wcol.prop(qb, "watermark_type")
            if qb.watermark_type == "TEXT":
                wcol.prop(qb, "watermark_text")
            else:
                wcol.prop(qb, "watermark_image_path")
            wcol.prop(qb, "watermark_opacity")
            wcol.prop(qb, "watermark_position")
            wcol.prop(qb, "watermark_size")

        # Framing & Guides
        fr_parts = []
        if qb.letterbox_enabled:
            fr_parts.append(f"{qb.letterbox_custom_aspect:.2f}:1" if qb.letterbox_aspect == "CUSTOM" else qb.letterbox_aspect)
        if qb.thirds_grid_enabled:
            fr_parts.append("三分线")
        fr_sum = " · ".join(fr_parts) if fr_parts else "关"
        fr_box, fr_open = _section_header(layout, qb, "ui_show_framing", "遮幅与参考线", None, fr_sum)
        if fr_open:
            fcol = fr_box.column(align=True)
            fcol.use_property_split = True
            fcol.use_property_decorate = False
            fcol.prop(qb, "letterbox_enabled")
            if qb.letterbox_enabled:
                fcol.prop(qb, "letterbox_aspect")
                if qb.letterbox_aspect == "CUSTOM":
                    fcol.prop(qb, "letterbox_custom_aspect")
                fcol.prop(qb, "letterbox_opacity")
            fcol.prop(qb, "thirds_grid_enabled")
            fcol.prop(qb, "viewport_guides_enabled")

        # Audio & Files
        fi_parts = []
        if qb.include_audio:
            fi_parts.append("音频")
        if qb.keep_frames:
            fi_parts.append("序列帧")
        fi_sum = " · ".join(fi_parts) if fi_parts else "仅视频"
        fi_box, fi_open = _section_header(layout, qb, "ui_show_files", "音频与文件", None, fi_sum)
        if fi_open:
            flcol = fi_box.column(align=True)
            flcol.prop(qb, "include_audio")
            flcol.prop(qb, "keep_frames")
            flcol.prop(qb, "auto_play")
            flcol.operator("quickblast.cleanup_temp", icon="TRASH")

        # Multi-View
        mv_labels = {"SINGLE": "单视图", "TWO_H": "双视图(左右)", "TWO_V": "双视图(上下)", "QUAD": "四视图"}
        mv_box, mv_open = _section_header(layout, qb, "ui_show_multiview", "多视图分屏", None, mv_labels.get(qb.layout_mode, "单视图"))
        if mv_open:
            mvcol = mv_box.column(align=True)
            mvcol.use_property_split = True
            mvcol.use_property_decorate = False
            mvcol.prop(qb, "layout_mode")
            if qb.layout_mode in ("TWO_H", "TWO_V", "QUAD"):
                mvcol.prop(qb, "cam_slot_1")
                mvcol.prop(qb, "cam_slot_2")
            if qb.layout_mode == "QUAD":
                mvcol.prop(qb, "cam_slot_3")
                mvcol.prop(qb, "cam_slot_4")

        # === 5. Footer: Live Prediction & Actions ===
        fbox = layout.box()
        next_path = config.compute_output_path(scene, qb)
        w, h = engine.get_target_resolution(scene, qb)
        fs, fe = engine.get_frame_range(scene, qb)
        n_frames = fe - fs + 1
        fps = scene.render.fps / (scene.render.fps_base or 1.0)
        secs = n_frames / fps if fps > 0 else 0.0

        fbox.label(text=os.path.basename(next_path), icon="FILE_MOVIE")
        sub = fbox.row()
        sub.enabled = False
        sub.label(text=f"{w}×{h} · {n_frames} 帧 · {secs:.1f}s @ {fps:g}fps")

        arow = fbox.row(align=True)
        arow.scale_y = 1.4
        arow.operator("quickblast.open_output_folder", text="", icon="FILE_FOLDER")
        arow.operator("quickblast.play_last", text="", icon="PLAY")
        arow.operator("quickblast.run", text="PLAYBLAST", icon="RENDER_ANIMATION")


CLASSES = (
    VIEW3D_PT_quickblast_main,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

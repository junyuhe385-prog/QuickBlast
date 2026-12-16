"""Blender operators for QuickBlast playblast, presets, playback, and cleanup."""

import os
import platform
import shutil
import subprocess

import bpy
from bpy.props import StringProperty

from . import config, engine


def _open_path_in_os(path):
    norm = os.path.normpath(path)
    sys_name = platform.system()
    if sys_name == "Windows":
        os.startfile(norm)
    elif sys_name == "Darwin":
        subprocess.Popen(["open", norm])
    else:
        subprocess.Popen(["xdg-open", norm])


def _apply_preset_values(qb, values):
    for key, val in values.items():
        if hasattr(qb, key):
            try:
                setattr(qb, key, val)
            except Exception:
                pass


class QUICKBLAST_OT_run(bpy.types.Operator):
    bl_idname = "quickblast.run"
    bl_label = "PLAYBLAST"
    bl_description = "Render playblast frames, composite Burn-in/Watermark/Letterbox, and encode video"

    def execute(self, context):
        try:
            out_path = engine.execute_playblast(context)
        except Exception as exc:
            self.report({"ERROR"}, f"QuickBlast failed: {exc}")
            return {"CANCELLED"}

        self.report({"INFO"}, f"Playblast saved: {out_path}")
        if context.window and hasattr(context.scene, "quickblast") and context.scene.quickblast.auto_play and os.path.isfile(out_path):
            try:
                _open_path_in_os(out_path)
            except Exception:
                pass
        return {"FINISHED"}


class QUICKBLAST_OT_run_quick(bpy.types.Operator):
    bl_idname = "quickblast.run_quick"
    bl_label = "Quick Blast (Last Settings)"
    bl_description = "Immediately run QuickBlast with the current scene playblast settings"

    def execute(self, context):
        return bpy.ops.quickblast.run()


class QUICKBLAST_OT_apply_preset(bpy.types.Operator):
    bl_idname = "quickblast.apply_preset"
    bl_label = "Apply Preset"
    bl_description = "Apply a built-in or user-saved QuickBlast delivery preset"

    preset_id: StringProperty(default="solid_fast")

    def execute(self, context):
        qb = context.scene.quickblast
        if self.preset_id in config.BUILTIN_PRESETS:
            _apply_preset_values(qb, config.BUILTIN_PRESETS[self.preset_id]["values"])
            qb.active_preset = self.preset_id
            return {"FINISHED"}
        if self.preset_id.startswith("user:"):
            name = self.preset_id[5:]
            user_presets = config.load_user_presets()
            if name in user_presets:
                _apply_preset_values(qb, user_presets[name])
                qb.active_preset = self.preset_id
                return {"FINISHED"}
        self.report({"WARNING"}, f"Preset not found: {self.preset_id}")
        return {"CANCELLED"}


class QUICKBLAST_OT_save_user_preset(bpy.types.Operator):
    bl_idname = "quickblast.save_user_preset"
    bl_label = "Save Preset"
    bl_description = "Save current QuickBlast settings as a reusable user preset"

    preset_name: StringProperty(name="Preset Name", default="MyPreset")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = (self.preset_name or "").strip()
        if not name:
            self.report({"ERROR"}, "Preset name cannot be empty")
            return {"CANCELLED"}
        qb = context.scene.quickblast
        values = {k: getattr(qb, k) for k in config.PRESET_PERSIST_KEYS if hasattr(qb, k)}
        config.save_user_preset(name, values)
        qb.active_preset = f"user:{name}"
        self.report({"INFO"}, f"Saved user preset: {name}")
        return {"FINISHED"}


class QUICKBLAST_OT_delete_user_preset(bpy.types.Operator):
    bl_idname = "quickblast.delete_user_preset"
    bl_label = "Delete Preset"
    bl_description = "Delete a user-saved QuickBlast preset"

    preset_name: StringProperty(default="")

    def execute(self, context):
        if config.delete_user_preset(self.preset_name):
            qb = context.scene.quickblast
            if qb.active_preset == f"user:{self.preset_name}":
                qb.active_preset = "custom"
            self.report({"INFO"}, f"Deleted preset: {self.preset_name}")
            return {"FINISHED"}
        return {"CANCELLED"}


class QUICKBLAST_OT_apply_standard_burnin(bpy.types.Operator):
    bl_idname = "quickblast.apply_standard_burnin"
    bl_label = "Apply Standard Burn-in"
    bl_description = "Populate all four corners with standard studio placeholders"

    def execute(self, context):
        qb = context.scene.quickblast
        qb.burnin_enabled = True
        qb.burnin_tl1 = "{project}"
        qb.burnin_tl2 = "{shot} · {department}"
        qb.burnin_tr1 = "{artist}"
        qb.burnin_tr2 = "{date}"
        qb.burnin_bl1 = "{camera}"
        qb.burnin_bl2 = "{focal_length}"
        qb.burnin_br1 = "帧 {frame} / {range}"
        qb.burnin_br2 = "{timecode} @ {fps}fps"
        return {"FINISHED"}


class QUICKBLAST_OT_open_output_folder(bpy.types.Operator):
    bl_idname = "quickblast.open_output_folder"
    bl_label = "Open Folder"
    bl_description = "Open QuickBlast output directory in system file browser"

    def execute(self, context):
        out_dir = config.resolve_output_dir(context.scene.quickblast.output_dir)
        os.makedirs(out_dir, exist_ok=True)
        _open_path_in_os(out_dir)
        return {"FINISHED"}


class QUICKBLAST_OT_play_last(bpy.types.Operator):
    bl_idname = "quickblast.play_last"
    bl_label = "Play Last"
    bl_description = "Open the most recently generated playblast video"

    def execute(self, context):
        prefs = context.preferences.addons[__package__].preferences
        last = prefs.last_playblast_path
        if not last or not os.path.isfile(last):
            self.report({"WARNING"}, "No recent playblast video found")
            return {"CANCELLED"}
        _open_path_in_os(last)
        return {"FINISHED"}


class QUICKBLAST_OT_cleanup_temp(bpy.types.Operator):
    bl_idname = "quickblast.cleanup_temp"
    bl_label = "Clean Temp"
    bl_description = "Remove temporary _qb_tmp_* folders and kept image sequences"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        out_dir = config.resolve_output_dir(context.scene.quickblast.output_dir)
        removed = 0
        if os.path.isdir(out_dir):
            for entry in os.listdir(out_dir):
                full = os.path.join(out_dir, entry)
                if os.path.isdir(full) and (entry.startswith("_qb_tmp_") or entry == "sequences"):
                    shutil.rmtree(full, ignore_errors=True)
                    removed += 1
        self.report({"INFO"}, f"Cleaned {removed} temporary folder(s)")
        return {"FINISHED"}


class QUICKBLAST_OT_reset_all(bpy.types.Operator):
    bl_idname = "quickblast.reset_all"
    bl_label = "Reset All"
    bl_description = "Reset QuickBlast settings to defaults"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        qb = context.scene.quickblast
        for prop in qb.bl_rna.properties:
            if prop.identifier == "rna_type" or prop.is_readonly:
                continue
            try:
                qb.property_unset(prop.identifier)
            except Exception:
                pass
        _apply_preset_values(qb, config.BUILTIN_PRESETS["solid_fast"]["values"])
        qb.active_preset = "solid_fast"
        return {"FINISHED"}


CLASSES = (
    QUICKBLAST_OT_run,
    QUICKBLAST_OT_run_quick,
    QUICKBLAST_OT_apply_preset,
    QUICKBLAST_OT_save_user_preset,
    QUICKBLAST_OT_delete_user_preset,
    QUICKBLAST_OT_apply_standard_burnin,
    QUICKBLAST_OT_open_output_folder,
    QUICKBLAST_OT_play_last,
    QUICKBLAST_OT_cleanup_temp,
    QUICKBLAST_OT_reset_all,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

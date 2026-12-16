"""QuickBlast — Fast non-destructive Blender playblast studio."""

bl_info = {
    "name": "QuickBlast",
    "author": "junyuhe385-prog",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar (N) > QuickBlast",
    "description": "Fast non-destructive Blender playblast studio with Burn-in, Watermark, Letterbox & Multi-View",
    "doc_url": "https://github.com/junyuhe385-prog/QuickBlast",
    "tracker_url": "https://github.com/junyuhe385-prog/QuickBlast/issues",
    "category": "Render",
}

from . import i18n, operators, properties, ui, viewport_guides


def register():
    i18n.register()
    properties.register()
    operators.register()
    ui.register()
    viewport_guides.register()


def unregister():
    viewport_guides.unregister()
    ui.unregister()
    operators.unregister()
    properties.unregister()
    i18n.unregister()

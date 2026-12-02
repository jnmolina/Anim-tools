# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM AnimTools - Animator Workstation Suite for Blender (3.3 - 5.3+)
#  Author: Jose N. Molina (jnmolina.com)
#  Ported & Expanded from https://github.com/jnmolina/Anim-tools
#  Built with assistance from Google DeepMind's Antigravity AI Assistant
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 3
#  of the License, or (at your option) any later version.
#
# ##### END GPL LICENSE BLOCK #####

bl_info = {
    "name": "JNM AnimTools (Animator Workstation Suite)",
    "author": "Jose N. Molina (jnmolina.com)",
    "version": (2, 2, 2),
    "blender": (3, 3, 0),
    "location": "3D View & Graph Editor > Sidebar (N) > JNM Anim | Header | Hotkey: Tilde (~)",
    "description": (
        "Complete JNM Character Animation Workstation: "
        "Left-hand shortcuts (W/E/R + X/Y/Z Axis Lock, 1/2 Key Flip, 3/4 Frame Flip, "
        "S Keyframe, Z Curve-Preserving Insert Key), 1s/2s/3s/4s/Custom Timing, "
        "JNM FindTime, MoveKeys, ReTime, SetSelect, MoTrails, Shot/Nav Cam + Graph Layout, "
        "JNM SpaceSwitch, JNM RefViewer, JNM PoseLib, JNM Curve Shapers, and 1-Click Studio Lighting & MP4 Render."
    ),
    "doc_url": "https://github.com/jnmolina/Anim-tools",
    "category": "Animation",
}

import bpy

from . import (
    fcurve_utils,
    operators_gizmodal,
    operators_timing,
    operators_graph,
    operators_layout,
    operators_rigs_poses,
    operators_reparent_gimbal,
    operators_reference,
    operators_lighting_render,
    operators_sync_mwk,
    operators_sync_drive,
    operators_mmb_nav,
    ui_panels,
    keymap_setup,
)

modules = (
    operators_gizmodal,
    operators_timing,
    operators_graph,
    operators_layout,
    operators_rigs_poses,
    operators_reparent_gimbal,
    operators_reference,
    operators_lighting_render,
    operators_sync_mwk,
    operators_sync_drive,
    operators_mmb_nav,
    ui_panels,
    keymap_setup,
)


def register():
    for mod in modules:
        mod.register()


def unregister():
    for mod in reversed(modules):
        mod.unregister()


if __name__ == "__main__":
    register()

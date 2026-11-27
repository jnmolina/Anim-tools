# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM Left-Hand Maya + Gizmodal-Ops Keymap Setup for Blender (3.3 - 5.3+)
#  Automatically binds:
#  - W / E / R: Maya Move / Rotate / Scale Gizmo + X / Y / Z (and Shift+X/Y/Z) Gizmodal Modal Axis Lock!
#  - Q: Maya Box Select tool
#  - S: Maya Set Keyframe (no popup menu!)
#  - Z: Maya Insert Keyframe (cuts F-Curve at current frame WITHOUT changing curve shape!)
#  - 1 / 2: Previous / Next Keyframe flipping (left-hand!)
#  - 3 / 4: Previous / Next Frame-by-frame flipping (left-hand, matching Jose's Jump_to_Keyframe.py!)
#  - Alt + WheelUp / WheelDown: Scrub 1 frame backward / forward
#  - Shift + 1 / Shift + 2 (and [ / ]): JNM MoveKeys Nudge Left / Right by active Step (1s/2s/3s/4s/Custom)
#  - Alt + LMB / MMB / RMB: Maya Viewport & Graph Editor Navigation (Orbit / Pan / Dolly Zoom)
#  - ~ (ACCENT_GRAVE): JNM AnimTools Floating Popup HUD at cursor
#  - C: Toggle Shot Cam / Nav Cam in active viewport
#  - Alt + V: Setup Dual-Cam [Shot Cam | Nav Cam] + [Maya Graph Editor] layout
#  - F (in Graph Editor & 3D View): Frame Selected / Frame Playback Range
#
# ##### END GPL LICENSE BLOCK #####

import bpy

addon_keymaps = []


def register_jnm_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if not kc:
        return

    addon_keymaps.clear()

    # -------------------------------------------------------------------------
    # 1. GLOBAL FRAMES & TIMELINE NAVIGATION (1/2 Keyframe Flip, 3/4 Frame Flip)
    # -------------------------------------------------------------------------
    km_frames = kc.keymaps.new(name='Frames', space_type='EMPTY')

    # 1 = Previous Keyframe (3D + 2D Sketch!), 2 = Next Keyframe (3D + 2D Sketch!)
    kmi = km_frames.keymap_items.new("jnm_anim.keyframe_jump_smart", 'ONE', 'PRESS', repeat=True)
    kmi.properties.next = False
    kmi.properties.only_2d = False
    addon_keymaps.append((km_frames, kmi))

    kmi = km_frames.keymap_items.new("jnm_anim.keyframe_jump_smart", 'TWO', 'PRESS', repeat=True)
    kmi.properties.next = True
    kmi.properties.only_2d = False
    addon_keymaps.append((km_frames, kmi))

    # Alt + 1 / Alt + 2 = Flip strictly through 2D Sketch Draw-Over Keyframes!
    kmi = km_frames.keymap_items.new("jnm_anim.keyframe_jump_smart", 'ONE', 'PRESS', alt=True, repeat=True)
    kmi.properties.next = False
    kmi.properties.only_2d = True
    addon_keymaps.append((km_frames, kmi))

    kmi = km_frames.keymap_items.new("jnm_anim.keyframe_jump_smart", 'TWO', 'PRESS', alt=True, repeat=True)
    kmi.properties.next = True
    kmi.properties.only_2d = True
    addon_keymaps.append((km_frames, kmi))

    # 3 = Step Back 1 Frame, 4 = Step Forward 1 Frame (with repeat=True for holding!)
    kmi = km_frames.keymap_items.new("screen.frame_offset", 'THREE', 'PRESS', repeat=True)
    kmi.properties.delta = -1
    addon_keymaps.append((km_frames, kmi))

    kmi = km_frames.keymap_items.new("screen.frame_offset", 'FOUR', 'PRESS', repeat=True)
    kmi.properties.delta = 1
    addon_keymaps.append((km_frames, kmi))

    # Alt + Mouse Wheel = Scrub 1 Frame Backward / Forward (from Jose's Jump_to_Keyframe.py)
    kmi = km_frames.keymap_items.new("screen.frame_offset", 'WHEELUPMOUSE', 'PRESS', alt=True)
    kmi.properties.delta = -1
    addon_keymaps.append((km_frames, kmi))

    kmi = km_frames.keymap_items.new("screen.frame_offset", 'WHEELDOWNMOUSE', 'PRESS', alt=True)
    kmi.properties.delta = 1
    addon_keymaps.append((km_frames, kmi))

    # -------------------------------------------------------------------------
    # 2. 3D VIEWPORT, POSE MODE & OBJECT MODE (Maya W/E/R + Gizmodal X/Y/Z, S, Z)
    # -------------------------------------------------------------------------
    for km_name, space in [
        ('3D View', 'VIEW_3D'),
        ('Pose', 'EMPTY'),
        ('Object Mode', 'EMPTY'),
    ]:
        km = kc.keymaps.new(name=km_name, space_type=space)

        # W = Maya Move + Gizmodal X/Y/Z
        kmi = km.keymap_items.new("jnm_anim.gizmodal_move", 'W', 'PRESS')
        addon_keymaps.append((km, kmi))

        # E = Maya Rotate + Gizmodal X/Y/Z (and E->E Trackball)
        kmi = km.keymap_items.new("jnm_anim.gizmodal_rotate", 'E', 'PRESS')
        addon_keymaps.append((km, kmi))

        # R = Maya Scale + Gizmodal X/Y/Z
        kmi = km.keymap_items.new("jnm_anim.gizmodal_scale", 'R', 'PRESS')
        addon_keymaps.append((km, kmi))

        # Q = Maya Select Tool
        kmi = km.keymap_items.new("jnm_anim.gizmodal_select", 'Q', 'PRESS')
        addon_keymaps.append((km, kmi))

        # Alt + W = Reset Move (Location), Alt + E = Reset Rotate, Alt + R = Reset Scale, Alt + Q = Reset All Transforms
        kmi = km.keymap_items.new("jnm_anim.reset_transforms", 'W', 'PRESS', alt=True)
        kmi.properties.mode = 'LOC'
        addon_keymaps.append((km, kmi))

        kmi = km.keymap_items.new("jnm_anim.reset_transforms", 'E', 'PRESS', alt=True)
        kmi.properties.mode = 'ROT'
        addon_keymaps.append((km, kmi))

        kmi = km.keymap_items.new("jnm_anim.reset_transforms", 'R', 'PRESS', alt=True)
        kmi.properties.mode = 'SCALE'
        addon_keymaps.append((km, kmi))

        kmi = km.keymap_items.new("jnm_anim.reset_transforms", 'Q', 'PRESS', alt=True)
        kmi.properties.mode = 'ALL'
        addon_keymaps.append((km, kmi))

        # S = Maya Set Keyframe
        kmi = km.keymap_items.new("jnm_anim.keyframe_s", 'S', 'PRESS')
        addon_keymaps.append((km, kmi))

        # Z = Maya Insert Keyframe (Curve-Preserving De Casteljau Cut!)
        kmi = km.keymap_items.new("jnm_anim.insert_key_preserve_curve", 'Z', 'PRESS')
        addon_keymaps.append((km, kmi))

        # Shift + 1 / Shift + 2 = JNM MoveKeys Left / Right
        kmi = km.keymap_items.new("jnm_anim.move_keys", 'ONE', 'PRESS', shift=True)
        kmi.properties.direction = 'LEFT'
        addon_keymaps.append((km, kmi))

        kmi = km.keymap_items.new("jnm_anim.move_keys", 'TWO', 'PRESS', shift=True)
        kmi.properties.direction = 'RIGHT'
        addon_keymaps.append((km, kmi))

        # ~ (Tilde / Accent Grave) = Floating JNM AnimTools HUD Popup
        kmi = km.keymap_items.new("jnm_anim.popup_hud", 'ACCENT_GRAVE', 'PRESS')
        addon_keymaps.append((km, kmi))

    # 3D View Specific Navigation & Camera Switching
    km_v3d = kc.keymaps.new(name='3D View', space_type='VIEW_3D')

    # Maya Alt + LMB (Orbit), Alt + MMB (Pan), Alt + RMB (Dolly Zoom)
    kmi = km_v3d.keymap_items.new("view3d.rotate", 'LEFTMOUSE', 'PRESS', alt=True)
    addon_keymaps.append((km_v3d, kmi))

    kmi = km_v3d.keymap_items.new("view3d.move", 'MIDDLEMOUSE', 'PRESS', alt=True)
    addon_keymaps.append((km_v3d, kmi))

    kmi = km_v3d.keymap_items.new("view3d.zoom", 'RIGHTMOUSE', 'PRESS', alt=True)
    addon_keymaps.append((km_v3d, kmi))

    # F = Maya Frame Selected
    kmi = km_v3d.keymap_items.new("view3d.view_selected", 'F', 'PRESS')
    addon_keymaps.append((km_v3d, kmi))

    # C = Toggle Shot Cam / Nav Cam in active viewport
    kmi = km_v3d.keymap_items.new("jnm_anim.switch_shot_nav_cam", 'C', 'PRESS')
    kmi.properties.mode = 'TOGGLE'
    addon_keymaps.append((km_v3d, kmi))

    # Alt + V = Build / Toggle Dual-Cam [Shot Cam | Nav Cam] + [Maya Graph Editor] layout
    kmi = km_v3d.keymap_items.new("jnm_anim.setup_dual_cam_graph_layout", 'V', 'PRESS', alt=True)
    addon_keymaps.append((km_v3d, kmi))

    # -------------------------------------------------------------------------
    # 3. GRAPH EDITOR (Maya Navigation, S/Z Keying, 1/2/3/4, W/R, Tangents, F)
    # -------------------------------------------------------------------------
    km_ge = kc.keymaps.new(name='Graph Editor', space_type='GRAPH_EDITOR')

    # S = Set Keyframe, Z = Curve-Preserving Insert Keyframe (cuts curve without changing shape!)
    kmi = km_ge.keymap_items.new("jnm_anim.keyframe_s", 'S', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    kmi = km_ge.keymap_items.new("jnm_anim.insert_key_preserve_curve", 'Z', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    # W = Move Keys in Graph Editor (with X=Time / Y=Value modal support)
    kmi = km_ge.keymap_items.new("transform.translate", 'W', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    # R = Scale Keys in Graph Editor
    kmi = km_ge.keymap_items.new("transform.resize", 'R', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    # F = Frame Selected / Normalize in Graph Editor
    kmi = km_ge.keymap_items.new("graph.view_selected", 'F', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    # A = Frame All / Playback Range (Maya 'A' in Graph Editor)
    kmi = km_ge.keymap_items.new("jnm_anim.setup_maya_graph_editor", 'A', 'PRESS', shift=True)
    kmi.properties.frame_range = True
    addon_keymaps.append((km_ge, kmi))

    # Maya Alt + MMB (Pan) and Alt + RMB (Zoom) in Graph Editor
    kmi = km_ge.keymap_items.new("view2d.pan", 'MIDDLEMOUSE', 'PRESS', alt=True)
    addon_keymaps.append((km_ge, kmi))

    kmi = km_ge.keymap_items.new("view2d.zoom", 'RIGHTMOUSE', 'PRESS', alt=True)
    addon_keymaps.append((km_ge, kmi))

    # Shift + 1 / Shift + 2 = JNM MoveKeys Left / Right in Graph Editor
    kmi = km_ge.keymap_items.new("jnm_anim.move_keys", 'ONE', 'PRESS', shift=True)
    kmi.properties.direction = 'LEFT'
    addon_keymaps.append((km_ge, kmi))

    kmi = km_ge.keymap_items.new("jnm_anim.move_keys", 'TWO', 'PRESS', shift=True)
    kmi.properties.direction = 'RIGHT'
    addon_keymaps.append((km_ge, kmi))

    # ~ (Tilde) = Floating JNM AnimTools HUD Popup in Graph Editor
    kmi = km_ge.keymap_items.new("jnm_anim.popup_hud", 'ACCENT_GRAVE', 'PRESS')
    addon_keymaps.append((km_ge, kmi))

    # Also ensure active user keyconfig overrides conflicting default 1/2/3/4 collection visibility shortcuts in Object/Pose mode
    _override_active_keyconfig_conflicts(wm)


def _override_active_keyconfig_conflicts(wm):
    """
    In default Blender, pressing 1/2/3/4 in Object Mode switches Collection visibility or Subdivision level,
    and in Pose Mode switches Bone Collections, which blocks 1/2/3/4 from reaching the 'Frames' keymap!
    We cleanly bind 1/2/3/4 directly inside Object Mode, Pose, 3D View, and Graph Editor so left-hand
    keyframe flipping (1/2) and frame flipping (3/4) work 100% of the time without conflicts.
    """
    kc = wm.keyconfigs.addon
    if not kc:
        return

    for km_name, space in [
        ('3D View', 'VIEW_3D'),
        ('Pose', 'EMPTY'),
        ('Object Mode', 'EMPTY'),
        ('Graph Editor', 'GRAPH_EDITOR'),
        ('Dopesheet', 'DOPESHEET_EDITOR'),
    ]:
        km = kc.keymaps.new(name=km_name, space_type=space)

        kmi1 = km.keymap_items.new("jnm_anim.keyframe_jump_smart", 'ONE', 'PRESS', repeat=True)
        kmi1.properties.next = False
        kmi1.properties.only_2d = False
        addon_keymaps.append((km, kmi1))

        kmi2 = km.keymap_items.new("jnm_anim.keyframe_jump_smart", 'TWO', 'PRESS', repeat=True)
        kmi2.properties.next = True
        kmi2.properties.only_2d = False
        addon_keymaps.append((km, kmi2))

        kmi1_2d = km.keymap_items.new("jnm_anim.keyframe_jump_smart", 'ONE', 'PRESS', alt=True, repeat=True)
        kmi1_2d.properties.next = False
        kmi1_2d.properties.only_2d = True
        addon_keymaps.append((km, kmi1_2d))

        kmi2_2d = km.keymap_items.new("jnm_anim.keyframe_jump_smart", 'TWO', 'PRESS', alt=True, repeat=True)
        kmi2_2d.properties.next = True
        kmi2_2d.properties.only_2d = True
        addon_keymaps.append((km, kmi2_2d))

        kmi3 = km.keymap_items.new("screen.frame_offset", 'THREE', 'PRESS', repeat=True)
        kmi3.properties.delta = -1
        addon_keymaps.append((km, kmi3))

        kmi4 = km.keymap_items.new("screen.frame_offset", 'FOUR', 'PRESS', repeat=True)
        kmi4.properties.delta = 1
        addon_keymaps.append((km, kmi4))


def unregister_jnm_keymaps():
    for km, kmi in addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    addon_keymaps.clear()


def register():
    register_jnm_keymaps()


def unregister():
    unregister_jnm_keymaps()

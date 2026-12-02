# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM AnimTools — Redesigned Single-Panel Navigator for N-Sidebar & ~ Popup HUD
#  - No vertical scrolling through 7 stacked panels!
#  - Top Quick-Status Bar (Always Visible):
#      [Pose All Rigs] [Shot/Nav (C)] [3-View (Alt+V)] [Orientation]
#  - Clean 2-Row Workspace Mode Switcher inside the N-Sidebar & ~ Popup:
#      Row 1: [🎬 Rigs & Ref]  [⏱️ Timing]   [📈 Curves]
#      Row 2: [🔗 reParent]    [✏️ 2D Sketch] [🧍 Poses]   [❓ Keys]
#  - Clicking any workspace tab shows ONLY that tool's clean, spacious controls!
#
# ##### END GPL LICENSE BLOCK #####

import bpy
from bpy.types import Panel, Operator
from .operators_reference import get_scene_bookmarks
from .operators_sync_mwk import get_installed_mwk_version, _SYNC_STATE
from .operators_sync_drive import _DRIVE_SYNC_STATE


# =============================================================================
# ALWAYS-VISIBLE TOP QUICK BAR (IN N-PANEL & POPUP HUD)
# =============================================================================

def draw_top_quick_bar(layout, context):
    wm = context.window_manager
    scene = context.scene

    # 1. Instant Camera, Layout, Pose Unlock & Fast-Anim vs Nice-Render Toggle Bar
    box_top = layout.box()
    col_t = box_top.column(align=True)

    row_1 = col_t.row(align=True)
    row_1.scale_y = 1.3
    row_1.operator("jnm_anim.activate_all_rigs_pose_mode", text="Pose Rigs", icon='POSE_HLT')
    row_1.operator("jnm_anim.switch_shot_nav_cam", text="Shot/Nav (C)", icon='CAMERA_DATA').mode = 'TOGGLE'
    row_1.operator("jnm_anim.setup_dual_cam_graph_layout", text="3-View (Alt+V)", icon='FULLSCREEN_ENTER')

    curr_perf = getattr(wm, "jnm_current_perf_mode", 'FAST_ANIM')
    row_perf = col_t.row(align=True)
    row_perf.scale_y = 1.3
    op_fast = row_perf.operator(
        "jnm_anim.set_performance_render_mode",
        text="⚡ Fast Anim (60fps)",
        icon='PLAY',
        depress=(curr_perf == 'FAST_ANIM'),
    )
    op_fast.mode = 'FAST_ANIM'
    op_nice = row_perf.operator(
        "jnm_anim.set_performance_render_mode",
        text="✨ Nice Studio Look",
        icon='SHADING_RENDERED',
        depress=(curr_perf == 'NICE_RENDER'),
    )
    op_nice.mode = 'NICE_RENDER'

    row_2 = col_t.row(align=True)
    row_2.scale_y = 1.15
    row_2.operator("jnm_anim.reset_transforms", text="Reset All (Alt+Q)", icon='LOOP_BACK').mode = 'ALL'
    row_2.operator(
        "jnm_anim.cycle_orientation",
        text=f"Space: {scene.transform_orientation_slots[0].type.title()}",
        icon='ORIENTATION_GIMBAL',
    )

    layout.separator(factor=0.3)

    # 2. Clean 2-Row Workspace Navigation Grid (Big, readable tabs — zero truncation!)
    col_nav = layout.column(align=True)
    curr_tab = getattr(wm, "jnm_hud_active_tab", 'TIMING')

    row_nav1 = col_nav.row(align=True)
    row_nav1.scale_y = 1.4
    for tab_id, lbl, icn in [
        ('TIMING', "Timing", 'TIME'),
        ('CURVES', "Curves", 'GRAPH'),
        ('REF_MP', "JNM Ref", 'FILE_MOVIE'),
        ('RENDER', "Render", 'LIGHT_SUN'),
    ]:
        op = row_nav1.operator("jnm_anim.switch_ui_tab", text=lbl, icon=icn, depress=(curr_tab == tab_id))
        op.tab = tab_id

    row_nav2 = col_nav.row(align=True)
    row_nav2.scale_y = 1.4
    for tab_id, lbl, icn in [
        ('RIGS', "Rigs", 'ARMATURE_DATA'),
        ('SPACE', "SpaceSwitch", 'CON_CHILDOF'),
        ('SKETCH', "2D Draw", 'GREASEPENCIL'),
        ('POSES', "Poses", 'POSE_HLT'),
        ('HELP', "", 'HELP'),
    ]:
        op = row_nav2.operator("jnm_anim.switch_ui_tab", text=lbl, icon=icn, depress=(curr_tab == tab_id))
        op.tab = tab_id

    layout.separator(factor=0.5)


class JNM_OT_switch_ui_tab(Operator):
    """Switch the active tool page in the JNM AnimTools Sidebar & Popup HUD"""
    bl_idname = "jnm_anim.switch_ui_tab"
    bl_label = "Switch JNM Workspace Tab"
    bl_options = {'REGISTER'}

    tab: bpy.props.StringProperty(default='TIMING')

    def execute(self, context):
        context.window_manager.jnm_hud_active_tab = self.tab
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


# =============================================================================
# PAGE 1: TIMING (1s/2s/3s/4s, MOVEKEYS, RETIME, FINDTIME)
# =============================================================================

def draw_page_timing(layout, context):
    wm = context.window_manager
    curr_step = getattr(wm, "jnm_step_value", 2)

    # --- Keyframe Insertion ---
    box_k = layout.box()
    col_k = box_k.column(align=False)
    col_k.label(text="Set Keyframe vs. Curve-Preserving Cut", icon='KEY_HLT')
    row_k = col_k.row(align=True)
    row_k.scale_y = 1.45
    row_k.operator("jnm_anim.keyframe_s", text="Set Key (S)", icon='KEY_HLT')
    row_k.operator("jnm_anim.insert_key_preserve_curve", text="Cut Curve Key (Z)", icon='IPO_BEZIER')

    # --- 1s / 2s / 3s / 4s / Custom Step ---
    box_st = layout.box()
    col_st = box_st.column(align=False)
    col_st.label(text="Timing Interval (1s / 2s / 3s / 4s)", icon='TIME')

    row_steps = col_st.row(align=True)
    row_steps.scale_y = 1.45
    for s_val in (1, 2, 3, 4):
        op = row_steps.operator(
            "jnm_anim.set_step_preset",
            text=f"{s_val}s",
            depress=(curr_step == s_val),
        )
        op.step = s_val
        op.apply_action = 'Auto'

    col_st.prop(wm, "jnm_step_value", text="Custom Frame Step")

    row_mv = col_st.row(align=True)
    row_mv.scale_y = 1.35
    row_mv.operator("jnm_anim.move_keys", text=f"<<< Nudge Left ({curr_step}f)").direction = 'LEFT'
    row_mv.operator("jnm_anim.move_keys", text=f"Nudge Right ({curr_step}f) >>>").direction = 'RIGHT'

    row_rt = col_st.row(align=True)
    row_rt.scale_y = 1.25
    row_rt.operator("jnm_anim.retime_keys", text=f"Re-Time {curr_step}s", icon='PREVIEW_RANGE')
    row_rt.operator("jnm_anim.set_keys_by_step", text=f"Bake {curr_step}s", icon='KEYFRAME_HLT')
    row_rt.operator("jnm_anim.select_keys_by_step", text=f"Select {curr_step}s", icon='RESTRICT_SELECT_OFF')

    # --- JNM FindTime ---
    box_ft = layout.box()
    col_ft = box_ft.column(align=False)
    row_fth = col_ft.row(align=True)
    row_fth.label(text="JNM Find Time (In-Between Jumper)", icon='DRIVER_DISTANCE')
    row_fth.prop(wm, "jnm_findtime_insert_key", text="Auto-Key")

    row_ft = col_ft.row(align=True)
    row_ft.scale_y = 1.35
    for frac, lbl in [(0.25, "1/4"), (0.3333, "1/3"), (0.5, "1/2"), (0.6667, "2/3"), (0.75, "3/4")]:
        op_f = row_ft.operator("jnm_anim.find_time", text=lbl)
        op_f.fraction = frac
        op_f.label_str = lbl

    # --- Stepped Playback Preview ---
    box_sp = layout.box()
    col_sp = box_sp.column(align=False)
    col_sp.label(text="Non-Destructive Stepped Preview", icon='IPO_CONSTANT')
    row_sp = col_sp.row(align=True)
    row_sp.scale_y = 1.25
    op_p1 = row_sp.operator("jnm_anim.toggle_stepped_preview", text="Smooth 1s")
    op_p1.step = 1
    op_p1.clear = True
    for p_step in (2, 3, 4):
        op_ps = row_sp.operator("jnm_anim.toggle_stepped_preview", text=f"On {p_step}s")
        op_ps.step = p_step
        op_ps.clear = False


# =============================================================================
# PAGE 2: CURVES (MAYA TANGENTS & JNM BREAKDOWN SLIDERS)
# =============================================================================

def draw_page_curves(layout, context):
    wm = context.window_manager

    box_t = layout.box()
    col_t = box_t.column(align=False)
    row_th = col_t.row(align=True)
    row_th.label(text="Maya Tangents & Handles", icon='GRAPH')
    row_th.operator("jnm_anim.setup_maya_graph_editor", text="Frame & Norm", icon='FULLSCREEN_ENTER')

    row_t1 = col_t.row(align=True)
    row_t1.scale_y = 1.35
    row_t1.operator("jnm_anim.maya_tangent", text="Plateau", icon='IPO_EASE_IN_OUT').mode = 'PLATEAU'
    row_t1.operator("jnm_anim.maya_tangent", text="Spline", icon='IPO_BEZIER').mode = 'SPLINE'
    row_t1.operator("jnm_anim.maya_tangent", text="Linear", icon='IPO_LINEAR').mode = 'LINEAR'
    row_t1.operator("jnm_anim.maya_tangent", text="Stepped", icon='IPO_CONSTANT').mode = 'STEPPED'

    row_t2 = col_t.row(align=True)
    row_t2.scale_y = 1.25
    row_t2.operator("jnm_anim.maya_tangent", text="Flatten 0°", icon='HANDLE_AUTOCLAMPED').mode = 'FLATTEN'
    row_t2.operator("jnm_anim.maya_tangent", text="Break", icon='HANDLE_FREE').mode = 'BREAK'
    row_t2.operator("jnm_anim.maya_tangent", text="Unify", icon='HANDLE_ALIGNED').mode = 'UNIFY'
    row_t2.operator("jnm_anim.euler_filter", text="Euler Fix", icon='FILE_REFRESH')

    box_ab = layout.box()
    col_ab = box_ab.column(align=False)
    col_ab.label(text="JNM Breakdown & Curve Shapers", icon='IPO_EASE_IN_OUT')

    row_tw = col_ab.row(align=True)
    row_tw.scale_y = 1.3
    for pct, txt in [(-20.0, "-20%"), (25.0, "25%"), (33.3, "33%"), (50.0, "50%"), (66.7, "67%"), (75.0, "75%"), (120.0, "+20%")]:
        op_tw = row_tw.operator("jnm_anim.curve_shaper", text=txt)
        op_tw.mode = 'TWEEN'
        op_tw.factor = pct

    row_sl = col_ab.row(align=True)
    row_sl.scale_y = 1.25
    row_sl.prop(wm, "jnm_live_tween", text="Live Breakdown Slider", slider=True)

    row_ab2 = col_ab.row(align=True)
    row_ab2.scale_y = 1.25
    op_ei = row_ab2.operator("jnm_anim.curve_shaper", text="Ease In")
    op_ei.mode = 'EASE'
    op_ei.factor = -40.0
    op_eo = row_ab2.operator("jnm_anim.curve_shaper", text="Ease Out")
    op_eo.mode = 'EASE'
    op_eo.factor = 40.0
    op_pull = row_ab2.operator("jnm_anim.curve_shaper", text="Soften")
    op_pull.mode = 'PUSH_PULL'
    op_pull.factor = -25.0
    op_push = row_ab2.operator("jnm_anim.curve_shaper", text="Amplify")
    op_push.mode = 'PUSH_PULL'
    op_push.factor = 25.0
    op_sm = row_ab2.operator("jnm_anim.curve_shaper", text="Smooth")
    op_sm.mode = 'SMOOTH'
    op_sm.factor = 60.0


# =============================================================================
# PAGE 3: JNM REFVIEWER VIDEO REFERENCE & BOOKMARKS (.bmk)
# =============================================================================

def draw_page_reference_mp(layout, context):
    wm = context.window_manager
    scene = context.scene

    # --- 3A. Reference Video / Image Loader & Shot Cam Designation ---
    box_load = layout.box()
    col_l = box_load.column(align=False)
    row_lh = col_l.row(align=True)
    row_lh.label(text="JNM RefViewer (Video & Model Sheets)", icon='FILE_MOVIE')
    row_lh.operator("jnm_anim.ref_mp_browse", text="Browse Clip / .bmk", icon='FILE_FOLDER')

    col_l.prop(wm, "jnm_selected_ref_path", text="")

    row_ld = col_l.row(align=True)
    row_ld.scale_y = 1.45
    row_ld.operator("jnm_anim.ref_mp_load", text="Load in Nav Cam HUD", icon='PINNED').target_mode = 'NAV_PINNED_HUD'
    row_ld.operator("jnm_anim.ref_mp_toggle_ref_cam_layout", text="2-Panel Ref | Nav", icon='CAMERA_DATA')

    # Designated Shot Cam Picker (Hides Ref HUD & Ref Cam from Shot Cam!)
    col_l.separator(factor=0.3)
    row_sc = col_l.row(align=True)
    row_sc.prop(scene, "jnm_shot_camera", text="Shot Cam", icon='OUTLINER_OB_CAMERA')
    row_sc.prop(scene, "jnm_hide_ref_in_shot_cam", text="Hide Ref in Shot Cam", toggle=True)

    # --- 3B. Intuitive 3x3 Screen Position Grid + Drag & Size ---
    box_pip = layout.box()
    col_p = box_pip.column(align=False)
    row_ph = col_p.row(align=True)
    row_ph.label(text="Screen Placement Grid (Nav Cam HUD)", icon='GRID')
    row_ph.prop(wm, "jnm_ref_nav_hud_enabled", text="Show HUD", toggle=True)

    # 3x3 Visual Screen Grid (Top-Left/Center/Right, Mid-Left/Center/Right, Bot-Left/Center/Right)
    active_slot = getattr(wm, "jnm_ref_grid_slot", "TOP_RIGHT")
    grid_box = col_p.box()
    col_g = grid_box.column(align=True)

    for row_slots in [
        [('TOP_LEFT', "↖ Top-L"), ('TOP_CENTER', "↑ Top-C"), ('TOP_RIGHT', "↗ Top-R")],
        [('MID_LEFT', "← Mid-L"), ('CENTER', "✛ Center"), ('MID_RIGHT', "→ Mid-R")],
        [('BOTTOM_LEFT', "↙ Bot-L"), ('BOTTOM_CENTER', "↓ Bot-C"), ('BOTTOM_RIGHT', "↘ Bot-R")],
    ]:
        r_g = col_g.row(align=True)
        r_g.scale_y = 1.3
        for slot_id, slot_lbl in row_slots:
            op_g = r_g.operator(
                "jnm_anim.ref_mp_placement_preset",
                text=slot_lbl,
                depress=(active_slot == slot_id),
            )
            op_g.preset = slot_id

    # Free Drag + Full Draw-Over Row
    row_drag = col_p.row(align=True)
    row_drag.scale_y = 1.3
    row_drag.operator("jnm_anim.ref_mp_drag_hud_modal", text="Free Drag X/Y in Viewport", icon='VIEW_PAN')
    op_full = row_drag.operator(
        "jnm_anim.ref_mp_placement_preset",
        text="Full 45% Overlay",
        depress=(active_slot == 'FULL_OVERLAY'),
    )
    op_full.preset = 'FULL_OVERLAY'

    # Clean Size & Opacity Row
    row_sl1 = col_p.row(align=True)
    row_sl1.scale_y = 1.2
    row_sl1.prop(wm, "jnm_ref_scale", text="Size", slider=True)
    row_sl1.prop(wm, "jnm_ref_opacity", text="Opacity", slider=True)

    # Timing Sync & Mirror Flip Row
    row_tm = col_p.row(align=True)
    row_tm.prop(wm, "jnm_ref_start_frame", text="Start Frame")
    row_tm.prop(wm, "jnm_ref_video_offset", text="Trim In")

    row_fl = col_p.row(align=True)
    row_fl.prop(wm, "jnm_ref_flip_x", text="Mirror Flip H")
    row_fl.prop(wm, "jnm_ref_auto_range", text="Auto Range")

    # --- 3C. JNM Reference Bookmarks (.bmk) ---
    box_bmk = layout.box()
    col_b = box_bmk.column(align=False)
    bmks = get_scene_bookmarks(scene)
    curr_f = int(scene.frame_current)
    is_bmk = curr_f in bmks

    row_bh = col_b.row(align=True)
    row_bh.label(text=f"JNM Reference Bookmarks ({len(bmks)})", icon='BOOKMARKS')
    row_bh.operator("jnm_anim.ref_mp_bookmark_action", text="Save .bmk", icon='FILE_TICK').action = 'EXPORT_BMK'
    row_bh.operator("jnm_anim.ref_mp_bookmark_action", text="", icon='TRASH').action = 'CLEAR'

    row_bnav = col_b.row(align=True)
    row_bnav.scale_y = 1.4
    row_bnav.operator("jnm_anim.ref_mp_bookmark_action", text="< Prev", icon='PREV_KEYFRAME').action = 'PREV'
    row_bnav.operator(
        "jnm_anim.ref_mp_bookmark_action",
        text=f"★ Bookmarked ({curr_f})" if is_bmk else f"+ Bookmark Frame {curr_f}",
        depress=is_bmk,
    ).action = 'ADD_TOGGLE'
    row_bnav.operator("jnm_anim.ref_mp_bookmark_action", text="Next >", icon='NEXT_KEYFRAME').action = 'NEXT'

    if bmks:
        col_pills = col_b.column(align=True)
        col_pills.label(text="Click a Reference Bookmark Frame to Jump:")
        for i in range(0, len(bmks), 6):
            row_p = col_pills.row(align=True)
            row_p.scale_y = 1.15
            for fnum in bmks[i:i + 6]:
                op_j = row_p.operator("jnm_anim.jump_to_frame", text=f"f{fnum}", depress=(curr_f == fnum))
                op_j.frame = fnum


# =============================================================================
# PAGE 4: RIGS & RESET TRANSFORMS
# =============================================================================

def draw_page_rigs(layout, context):
    wm = context.window_manager

    box_rig = layout.box()
    col_r = box_rig.column(align=False)
    col_r.label(text="1-Click Character Rig Spawner (23+ Rigs)", icon='ARMATURE_DATA')
    col_r.prop(wm, "jnm_selected_rig_path", text="")

    row_mode = col_r.row(align=True)
    row_mode.prop(wm, "jnm_rig_import_mode", text="Mode")
    row_mode.operator("jnm_anim.add_rig_folder", text="+ Folder", icon='NEWFOLDER')
    row_mode.operator("jnm_anim.browse_single_rig_file", text="File", icon='FILE_FOLDER')

    row_sp = col_r.row(align=True)
    row_sp.scale_y = 1.5
    row_sp.operator("jnm_anim.spawn_character_rig", text="1-Click Spawn Character Rig", icon='OUTLINER_OB_ARMATURE')

    row_act = col_r.row(align=True)
    row_act.scale_y = 1.35
    row_act.operator("jnm_anim.activate_all_rigs_pose_mode", text="Unlock & Pose All Rigs in Scene", icon='POSE_HLT')

    box_rst = layout.box()
    col_rst = box_rst.column(align=False)
    col_rst.label(text="Reset Controls to Rest Pose", icon='LOOP_BACK')
    row_r2 = col_rst.row(align=True)
    row_r2.scale_y = 1.3
    row_r2.operator("jnm_anim.reset_transforms", text="Move (Alt+W)").mode = 'LOC'
    row_r2.operator("jnm_anim.reset_transforms", text="Rotate (Alt+E)").mode = 'ROT'
    row_r2.operator("jnm_anim.reset_transforms", text="Scale (Alt+R)").mode = 'SCALE'


# =============================================================================
# PAGE 5: REPARENT PRO & GIMBAL FIXER
# =============================================================================

def draw_page_reparent_and_gimbal(layout, context):
    wm = context.window_manager

    box_rp = layout.box()
    col_rp = box_rp.column(align=False)
    col_rp.label(text="JNM SpaceSwitch (Parent Constraint & Locators)", icon='CON_CHILDOF')

    row_opts = col_rp.row(align=True)
    row_opts.prop(wm, "jnm_reparent_keep_offset", text="Keep Offset")
    row_opts.prop(wm, "jnm_reparent_transfer_motion", text="Keep Anim")
    row_opts.prop(wm, "jnm_reparent_bake_ones", text="Bake 1s")

    col_axes = col_rp.column(align=True)
    row_ax_loc = col_axes.row(align=True)
    row_ax_loc.prop(wm, "jnm_reparent_use_loc", text="Translate", toggle=True)
    sub_loc = row_ax_loc.row(align=True)
    sub_loc.enabled = getattr(wm, "jnm_reparent_use_loc", True)
    for i, ax in enumerate(("X", "Y", "Z")):
        sub_loc.prop(wm, "jnm_reparent_loc_axes", index=i, text=ax, toggle=True)

    row_ax_rot = col_axes.row(align=True)
    row_ax_rot.prop(wm, "jnm_reparent_use_rot", text="Rotate", toggle=True)
    sub_rot = row_ax_rot.row(align=True)
    sub_rot.enabled = getattr(wm, "jnm_reparent_use_rot", True)
    for i, ax in enumerate(("X", "Y", "Z")):
        sub_rot.prop(wm, "jnm_reparent_rot_axes", index=i, text=ax, toggle=True)

    row_ax_scl = col_axes.row(align=True)
    row_ax_scl.prop(wm, "jnm_reparent_use_scale", text="Scale", toggle=True)
    sub_scl = row_ax_scl.row(align=True)
    sub_scl.enabled = getattr(wm, "jnm_reparent_use_scale", False)
    for i, ax in enumerate(("X", "Y", "Z")):
        sub_scl.prop(wm, "jnm_reparent_scale_axes", index=i, text=ax, toggle=True)

    row_rp1 = col_rp.row(align=True)
    row_rp1.scale_y = 1.45
    row_rp1.operator("jnm_anim.reparent_space_switch", text="Parent to Last Selected", icon='CON_CHILDOF').mode = 'LAST_SELECTED'
    row_rp1.operator("jnm_anim.reparent_space_switch", text="Pin to World Locator", icon='WORLD').mode = 'WORLD'

    row_rp2 = col_rp.row(align=True)
    row_rp2.scale_y = 1.35
    row_rp2.operator("jnm_anim.reparent_space_switch", text="Create Aim / Overlap Locator", icon='CON_TRACKTO').mode = 'AIM_OVERLAP'

    row_bake = col_rp.row(align=True)
    row_bake.scale_y = 1.4
    row_bake.operator("jnm_anim.reparent_bake_back", text="Bake Back to Rig & Remove Parent/Locators", icon='KEYFRAME_HLT')

    box_gb = layout.box()
    col_gb = box_gb.column(align=False)
    row_gbh = col_gb.row(align=True)
    row_gbh.label(text="Gimbal Lock Fixer & Rotation Order", icon='ORIENTATION_GIMBAL')
    active_ctrl = context.active_pose_bone if (context.mode == 'POSE' and context.active_pose_bone) else context.active_object
    if active_ctrl:
        row_gbh.label(text=f"Now: {active_ctrl.rotation_mode}")

    col_gb.prop(wm, "jnm_gimbal_target_order", text="Order")

    row_gbb = col_gb.row(align=True)
    row_gbb.scale_y = 1.4
    op_conv = row_gbb.operator("jnm_anim.change_rotation_order_preserve_anim", text="Convert Rotation Order (Keep Anim!)", icon='ORIENTATION_GIMBAL')
    op_conv.target_order = getattr(wm, "jnm_gimbal_target_order", 'AUTO_BEST')

    row_gbf = col_gb.row(align=True)
    row_gbf.scale_y = 1.25
    row_gbf.operator("jnm_anim.euler_filter", text="1-Click Euler Discontinuity Filter (Unflip 360°)", icon='FILE_REFRESH')


# =============================================================================
# PAGE 6: 2D SKETCH DRAW-OVER & 3D MOTION TRAILS
# =============================================================================

def draw_page_sketch_and_motrails(layout, context):
    wm = context.window_manager
    scene = context.scene

    box_sk = layout.box()
    col_sk = box_sk.column(align=False)
    col_sk.label(text="2D Pose Sketching (Or Hold D + LMB Drag)", icon='GREASEPENCIL')

    is_drawing = getattr(wm, "jnm_sketch_mode_active", False)
    row_pen = col_sk.row(align=True)
    row_pen.scale_y = 1.45
    row_pen.operator(
        "jnm_anim.sketch_draw_over",
        text="Exit Pen -> Back to Posing" if is_drawing else "Activate 2D Sketch Pen",
        icon='BRUSH_DATA',
        depress=is_drawing,
    ).action = 'TOGGLE_DRAW'
    row_pen.operator("jnm_anim.sketch_draw_over", text="Eraser", icon='PANEL_CLOSE').action = 'ERASER'

    row_nav2d = col_sk.row(align=True)
    row_nav2d.scale_y = 1.3
    op_p2d = row_nav2d.operator("jnm_anim.keyframe_jump_smart", text="< Prev 2D Key (Alt+1)", icon='PREV_KEYFRAME')
    op_p2d.next = False
    op_p2d.only_2d = True
    op_n2d = row_nav2d.operator("jnm_anim.keyframe_jump_smart", text="Next 2D Key (Alt+2) >", icon='NEXT_KEYFRAME')
    op_n2d.next = True
    op_n2d.only_2d = True

    row_act2d = col_sk.row(align=True)
    row_act2d.scale_y = 1.2
    row_act2d.operator("jnm_anim.sketch_draw_over", text="+ Blank Key", icon='KEYFRAME').action = 'ADD_BLANK_KEY'
    row_act2d.operator("jnm_anim.sketch_draw_over", text="Clear", icon='X').action = 'CLEAR_FRAME'
    row_act2d.operator("jnm_anim.sketch_draw_over", text="Onion", icon='ONIONSKIN_ON').action = 'TOGGLE_ONION'
    row_act2d.operator("jnm_anim.toggle_2d_sketch_timeline", text="2D Timeline", icon='TIME')

    ann = getattr(scene, "annotation", None) or getattr(scene, "grease_pencil", None)
    if ann and len(ann.layers) > 0:
        lyr = getattr(ann.layers, "active", None)
        if not lyr:
            idx = getattr(ann.layers, "active_index", 0)
            lyr = ann.layers[idx] if 0 <= idx < len(ann.layers) else ann.layers[0]

        sketch_frames = sorted(int(gf.frame_number) for gf in lyr.frames)
        if sketch_frames:
            col_kf = col_sk.column(align=True)
            col_kf.label(text=f"2D Sketch Keyframes ({len(sketch_frames)}) — Click to Jump:", icon='KEYTYPE_BREAKDOWN_VEC')
            for i in range(0, len(sketch_frames), 5):
                row_pills = col_kf.row(align=True)
                row_pills.scale_y = 1.2
                for fnum in sketch_frames[i:i + 5]:
                    op_jmp = row_pills.operator("jnm_anim.jump_to_frame", text=f"f{fnum}", depress=(scene.frame_current == fnum))
                    op_jmp.frame = fnum

        row_sk3 = col_sk.row(align=True)
        row_sk3.prop(lyr, "color", text="")
        row_sk3.prop(lyr, "thickness", text="Size")
        if hasattr(lyr, "annotation_opacity"):
            row_sk3.prop(lyr, "annotation_opacity", text="Alpha")

    box_mt = layout.box()
    col_mt = box_mt.column(align=False)
    row_mth = col_mt.row(align=True)
    row_mth.label(text="JNM 3D Motion Trails (Arcs)", icon='FORCE_CURVE')
    row_mth.prop(wm, "jnm_motrail_show_numbers", text="Nums")
    row_mth.prop(wm, "jnm_motrail_fade", text="Fade ±10f")

    row_mt = col_mt.row(align=True)
    row_mt.scale_y = 1.3
    row_mt.operator("jnm_anim.motrails", text="Create / Update", icon='CURVE_PATH').action = 'CREATE'
    row_mt.operator("jnm_anim.motrails", text="Clear Sel", icon='X').action = 'CLEAR_SELECTED'
    row_mt.operator("jnm_anim.motrails", text="Clear All", icon='TRASH').action = 'CLEAR_ALL'


# =============================================================================
# PAGE 7: STUDIO POSE LIBRARY & MIRROR
# =============================================================================

def draw_page_poses(layout, context):
    wm = context.window_manager

    box_clip = layout.box()
    col_c = box_clip.column(align=False)
    col_c.label(text="Quick Pose Clipboard & Mirror (Left <-> Right)", icon='PASTEFLIPDOWN')

    row_c1 = col_c.row(align=True)
    row_c1.scale_y = 1.4
    row_c1.operator("jnm_anim.pose_quick_clipboard", text="Copy Pose", icon='COPYDOWN').action = 'COPY'
    row_c1.operator("jnm_anim.pose_quick_clipboard", text="Paste Pose", icon='PASTEDOWN').action = 'PASTE'

    row_c2 = col_c.row(align=True)
    row_c2.scale_y = 1.4
    row_c2.operator("jnm_anim.pose_quick_clipboard", text="Paste Flipped (L<->R)", icon='PASTEFLIPDOWN').action = 'PASTE_FLIPPED'
    row_c2.operator("jnm_anim.pose_quick_clipboard", text="Mirror Pose in Place", icon='MOD_MIRROR').action = 'FLIP_IN_PLACE'

    box_lib = layout.box()
    col_l = box_lib.column(align=False)
    col_l.label(text="Studio Pose Library (Save & Blend Poses)", icon='POSE_HLT')

    row_sv = col_l.row(align=True)
    row_sv.scale_y = 1.3
    row_sv.prop(wm, "jnm_new_pose_name", text="")
    row_sv.operator("jnm_anim.pose_library_save", text="+ Save Pose", icon='ADD')

    row_sel = col_l.row(align=True)
    row_sel.scale_y = 1.2
    row_sel.prop(wm, "jnm_selected_pose_path", text="")
    row_sel.operator("jnm_anim.pose_library_delete", text="", icon='TRASH')

    row_ap = col_l.row(align=True)
    row_ap.scale_y = 1.4
    op_a100 = row_ap.operator("jnm_anim.pose_library_apply", text="Apply 100%", icon='POSE_HLT')
    op_a100.blend_pct = 100.0
    op_a100.flipped = False
    op_a50 = row_ap.operator("jnm_anim.pose_library_apply", text="Blend 50%")
    op_a50.blend_pct = 50.0
    op_a50.flipped = False
    op_af = row_ap.operator("jnm_anim.pose_library_apply", text="Apply Flipped", icon='PASTEFLIPDOWN')
    op_af.blend_pct = 100.0
    op_af.flipped = True

    row_bs = col_l.row(align=True)
    row_bs.scale_y = 1.25
    row_bs.prop(wm, "jnm_pose_blend_slider", text="Live Pose Blend %", slider=True)


# =============================================================================
# PAGE 8: JNM STUDIO LIGHTING & 1-CLICK MP4 PLAYBLAST / NICE RENDER
# =============================================================================

def draw_page_lighting_and_render(layout, context):
    wm = context.window_manager
    curr_perf = getattr(wm, "jnm_current_perf_mode", 'FAST_ANIM')
    curr_preset = getattr(wm, "jnm_active_light_preset", 'STUDIO_3PT')

    # --- 8A. Fast Animation (60 FPS) vs. Nice Studio Render Toggle ---
    box_mode = layout.box()
    col_m = box_mode.column(align=False)
    col_m.label(text="1. Viewport Performance vs. Nice Look", icon='SHADING_RENDERED')

    row_m = col_m.row(align=True)
    row_m.scale_y = 1.5
    op_f = row_m.operator(
        "jnm_anim.set_performance_render_mode",
        text="⚡ Fast Anim (60 FPS)",
        icon='PLAY',
        depress=(curr_perf == 'FAST_ANIM'),
    )
    op_f.mode = 'FAST_ANIM'
    op_n = row_m.operator(
        "jnm_anim.set_performance_render_mode",
        text="✨ Nice Studio Look",
        icon='SHADING_RENDERED',
        depress=(curr_perf == 'NICE_RENDER'),
    )
    op_n.mode = 'NICE_RENDER'

    # --- 8B. 1-Click Studio Lighting & Backdrop Presets ---
    box_lt = layout.box()
    col_l = box_lt.column(align=False)
    col_l.label(text="2. 1-Click Studio Lighting Rig Presets", icon='LIGHT_SUN')

    row_l1 = col_l.row(align=True)
    row_l1.scale_y = 1.4
    op_p1 = row_l1.operator(
        "jnm_anim.apply_lighting_preset",
        text="Classic 3-Point",
        icon='LIGHT_AREA',
        depress=(curr_preset == 'STUDIO_3PT'),
    )
    op_p1.preset = 'STUDIO_3PT'
    op_p2 = row_l1.operator(
        "jnm_anim.apply_lighting_preset",
        text="Golden Sunset",
        icon='LIGHT_SUN',
        depress=(curr_preset == 'GOLDEN_HOUR'),
    )
    op_p2.preset = 'GOLDEN_HOUR'

    row_l2 = col_l.row(align=True)
    row_l2.scale_y = 1.4
    op_p3 = row_l2.operator(
        "jnm_anim.apply_lighting_preset",
        text="Hero Rim Glow",
        icon='LIGHT_SPOT',
        depress=(curr_preset == 'HERO_DRAMATIC'),
    )
    op_p3.preset = 'HERO_DRAMATIC'
    op_p4 = row_l2.operator(
        "jnm_anim.apply_lighting_preset",
        text="Clean Daylight",
        icon='WORLD',
        depress=(curr_preset == 'DAYLIGHT_CLEAN'),
    )
    op_p4.preset = 'DAYLIGHT_CLEAN'

    col_l.separator(factor=0.3)
    row_sl = col_l.row(align=True)
    row_sl.scale_y = 1.25
    row_sl.prop(wm, "jnm_light_rig_angle", text="Rotate Lights", slider=True)
    row_sl.prop(wm, "jnm_light_intensity_mult", text="Brightness", slider=True)

    row_fl = col_l.row(align=True)
    row_fl.prop(wm, "jnm_light_show_backdrop", text="Show Curved Studio Floor (Catches Shadows)", toggle=True)

    # --- 8C. 1-Click Export Video (.mp4 Playblast vs. Nice Final Render) ---
    box_rnd = layout.box()
    col_r = box_rnd.column(align=False)
    row_rh = col_r.row(align=True)
    row_rh.label(text="3. 1-Click Export MP4 Video", icon='RENDER_ANIMATION')
    row_rh.operator("jnm_anim.open_renders_folder", text="Open Folder", icon='FILE_FOLDER')

    col_r.prop(wm, "jnm_render_output_dir", text="Save To")

    row_pb = col_r.row(align=True)
    row_pb.scale_y = 1.5
    row_pb.operator(
        "jnm_anim.quick_render_video",
        text="🎬 1-Click Fast Playblast (.mp4)",
        icon='FILE_MOVIE',
    ).render_type = 'PLAYBLAST'

    row_fn = col_r.row(align=True)
    row_fn.scale_y = 1.5
    row_fn.operator(
        "jnm_anim.quick_render_video",
        text="✨ 1-Click Nice Studio Render (.mp4)",
        icon='RENDER_ANIMATION',
    ).render_type = 'FINAL_RENDER'

    row_st = col_r.row(align=True)
    row_st.scale_y = 1.25
    row_st.operator(
        "jnm_anim.quick_render_video",
        text="📸 Test Single Frame Snapshot",
        icon='RENDER_STILL',
    ).render_type = 'STILL_FRAME'


# =============================================================================
# PAGE 9: SHORTCUTS CHEAT-SHEET (?)
# =============================================================================

def draw_page_help(layout, context):
    # --- Workstation Google Drive Sync Box (rclone) ---
    box_drv = layout.box()
    col_d = box_drv.column(align=False)
    d_status = _DRIVE_SYNC_STATE.get("status", "Idle")
    row_dh = col_d.row(align=True)
    row_dh.label(text="Workstation Sync (Google Drive)", icon='URL')
    if d_status and d_status != "Idle":
        row_dh.label(text=d_status)

    row_d1 = col_d.row(align=True)
    row_d1.scale_y = 1.45
    op_tw = row_d1.operator(
        "jnm_anim.sync_workstation_drive",
        text="Syncing Drive..." if _DRIVE_SYNC_STATE.get("running") else "Sync Workstation 2-Way (Drive)",
        icon='FILE_REFRESH',
    )
    op_tw.mode = 'TWO_WAY'

    row_d2 = col_d.row(align=True)
    row_d2.scale_y = 1.25
    op_pull = row_d2.operator("jnm_anim.sync_workstation_drive", text="Pull from Drive", icon='IMPORT')
    op_pull.mode = 'PULL'
    op_push = row_d2.operator("jnm_anim.sync_workstation_drive", text="Push to Drive", icon='EXPORT')
    op_push.mode = 'PUSH'
    row_d2.operator("jnm_anim.open_workstation_sync_folder", text="Open Folder", icon='FILE_FOLDER')

    layout.separator(factor=0.4)

    # --- Maya Workflow Kit 1-Click GitHub Sync Box ---
    box_sync = layout.box()
    col_s = box_sync.column(align=False)
    ver = _SYNC_STATE.get("installed_version") or get_installed_mwk_version()
    status = _SYNC_STATE.get("status", "Idle")
    row_sh = col_s.row(align=True)
    row_sh.label(text=f"Maya Workflow Kit (v{ver})", icon='WORLD')
    if status and status != "Idle":
        row_sh.label(text=status)

    row_sb = col_s.row(align=True)
    row_sb.scale_y = 1.4
    op_sync = row_sb.operator(
        "jnm_anim.sync_maya_workflow_kit",
        text="Syncing..." if _SYNC_STATE.get("running") else "Check & Sync Latest from GitHub",
        icon='FILE_REFRESH',
    )
    op_sync.force_reinstall = False
    op_force = row_sb.operator("jnm_anim.sync_maya_workflow_kit", text="Force Re-Sync", icon='IMPORT')
    op_force.force_reinstall = True

    layout.separator(factor=0.5)

    box = layout.box()
    col = box.column(align=True)
    col.label(text="JNM Left-Hand Animator Shortcuts:", icon='KEYINGSET')
    col.separator(factor=0.5)
    col.label(text="  • W / E / R : Move / Rotate / Scale (+ tap X / Y / Z for axis lock)")
    col.label(text="  • E -> E : Trackball Rotate   |   Q : Box Select Tool")
    col.label(text="  • Alt + W / E / R / Q : Reset Move / Rotate / Scale / All")
    col.separator(factor=0.5)
    col.label(text="  • 1 / 2 : Flip Prev / Next Keyframe (3D + 2D)   |   Alt + 1 / 2 : 2D Only")
    col.label(text="  • 3 / 4 : Step Prev / Next Frame (or Alt + Scroll Wheel)")
    col.label(text="  • S : Set Keyframe (Maya S)   |   Z : Cut Curve Key (0% distortion)")
    col.label(text="  • Shift + 1 / Shift + 2 : Nudge Key Left / Right (or Magnet Pull)")
    col.separator(factor=0.5)
    col.label(text="  • C : Flip Shot Cam <-> Nav Cam   |   Alt + V : Toggle 3-View <-> 1-View")
    col.label(text="  • Ctrl + Space : Maximize Panel   |   ~ (Tilde) : Popup This JNM HUD")
    col.label(text="  • Hold D + LMB Drag : 2D Sketch Draw-Over   |   Hold D + RMB : Erase")


def draw_unified_jnm_navigator(layout, context):
    draw_top_quick_bar(layout, context)
    tab = getattr(context.window_manager, "jnm_hud_active_tab", 'TIMING')
    if tab == 'TIMING':
        draw_page_timing(layout, context)
    elif tab == 'CURVES':
        draw_page_curves(layout, context)
    elif tab == 'REF_MP':
        draw_page_reference_mp(layout, context)
    elif tab == 'RIGS':
        draw_page_rigs(layout, context)
    elif tab == 'SPACE':
        draw_page_reparent_and_gimbal(layout, context)
    elif tab == 'SKETCH':
        draw_page_sketch_and_motrails(layout, context)
    elif tab == 'POSES':
        draw_page_poses(layout, context)
    elif tab == 'RENDER':
        draw_page_lighting_and_render(layout, context)
    elif tab == 'HELP':
        draw_page_help(layout, context)


# =============================================================================
# SINGLE CLEAN N-PANEL IN 3D VIEWPORT & GRAPH EDITOR (NO SCROLLING WALL!)
# =============================================================================

class JNM_PT_main_view3d_navigator(Panel):
    bl_label = "JNM Animator Workstation"
    bl_idname = "JNM_PT_main_view3d_navigator"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'JNM Anim'

    def draw(self, context):
        draw_unified_jnm_navigator(self.layout, context)


class JNM_PT_main_graph_navigator(Panel):
    bl_label = "JNM Animator Workstation"
    bl_idname = "JNM_PT_main_graph_navigator"
    bl_space_type = 'GRAPH_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'JNM Anim'

    def draw(self, context):
        draw_unified_jnm_navigator(self.layout, context)


class JNM_OT_popup_hud(Operator):
    """Spacious Tabbed JNM Animator Workstation Popup HUD right under your cursor (Hotkey: ~ / Tilde)"""
    bl_idname = "jnm_anim.popup_hud"
    bl_label = "JNM Animator Workstation (~)"
    bl_options = {'REGISTER'}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        draw_unified_jnm_navigator(self.layout, context)

    def execute(self, context):
        return {'FINISHED'}


def draw_graph_editor_header(self, context):
    """Clean Maya Tangent & Timing quick-bar in the Graph Editor top header"""
    layout = self.layout
    wm = context.window_manager
    curr_step = getattr(wm, "jnm_step_value", 2)

    row = layout.row(align=True)
    row.separator()
    row.operator("jnm_anim.setup_maya_graph_editor", text="Norm/Frame", icon='FULLSCREEN_ENTER')
    row.operator("jnm_anim.maya_tangent", text="Plateau", icon='IPO_EASE_IN_OUT').mode = 'PLATEAU'
    row.operator("jnm_anim.maya_tangent", text="Spline", icon='IPO_BEZIER').mode = 'SPLINE'
    row.operator("jnm_anim.maya_tangent", text="Linear", icon='IPO_LINEAR').mode = 'LINEAR'
    row.operator("jnm_anim.maya_tangent", text="Step", icon='IPO_CONSTANT').mode = 'STEPPED'
    row.operator("jnm_anim.maya_tangent", text="Flat", icon='HANDLE_AUTOCLAMPED').mode = 'FLATTEN'
    row.operator("jnm_anim.maya_tangent", text="Break", icon='HANDLE_FREE').mode = 'BREAK'
    row.operator("jnm_anim.maya_tangent", text="Unify", icon='HANDLE_ALIGNED').mode = 'UNIFY'

    row2 = layout.row(align=True)
    for s_val in (1, 2, 3, 4):
        op = row2.operator("jnm_anim.set_step_preset", text=f"{s_val}s", depress=(curr_step == s_val))
        op.step = s_val
        op.apply_action = 'Auto'
    row2.operator("jnm_anim.popup_hud", text="JNM (~)", icon='HELP')


def draw_view3d_header(self, context):
    """Clean Camera, Layout, Fast/Nice Look, Sketch & Timing quick-bar in the 3D Viewport top header"""
    layout = self.layout
    wm = context.window_manager
    curr_step = getattr(wm, "jnm_step_value", 2)
    is_drawing = getattr(wm, "jnm_sketch_mode_active", False)
    curr_perf = getattr(wm, "jnm_current_perf_mode", 'FAST_ANIM')

    row = layout.row(align=True)
    row.separator()
    row.operator("jnm_anim.activate_all_rigs_pose_mode", text="Pose Rigs", icon='POSE_HLT')
    row.operator("jnm_anim.switch_shot_nav_cam", text="Shot/Nav (C)", icon='CAMERA_DATA').mode = 'TOGGLE'
    row.operator("jnm_anim.setup_dual_cam_graph_layout", text="3-View (Alt+V)", icon='FULLSCREEN_ENTER')
    row.operator(
        "jnm_anim.set_performance_render_mode",
        text="✨ Nice Look" if curr_perf == 'FAST_ANIM' else "⚡ Fast 60fps",
        icon='SHADING_RENDERED' if curr_perf == 'FAST_ANIM' else 'PLAY',
        depress=(curr_perf == 'NICE_RENDER'),
    ).mode = 'TOGGLE'
    row.operator("jnm_anim.sketch_draw_over", text="2D Sketch", icon='GREASEPENCIL', depress=is_drawing).action = 'TOGGLE_DRAW'
    for s_val in (1, 2, 3, 4):
        op = row.operator("jnm_anim.set_step_preset", text=f"{s_val}s", depress=(curr_step == s_val))
        op.step = s_val
        op.apply_action = 'Auto'
    row.operator("jnm_anim.popup_hud", text="JNM (~)", icon='HELP')


classes = (
    JNM_OT_switch_ui_tab,
    JNM_PT_main_view3d_navigator,
    JNM_PT_main_graph_navigator,
    JNM_OT_popup_hud,
)


def register():
    bpy.types.WindowManager.jnm_hud_active_tab = bpy.props.EnumProperty(
        name="JNM Tool Tab",
        description="Switch between clean workspace pages in the JNM Animator Workstation",
        items=[
            ('TIMING', "Timing", "1s/2s/3s/4s Timing, Nudge Keys, Re-Time, and JNM FindTime"),
            ('CURVES', "Curves", "Tangents, Break/Flatten Handles, and JNM Breakdown Sliders"),
            ('REF_MP', "JNM Ref", "JNM RefViewer Video Reference Player, Corner HUD & .bmk Bookmarks"),
            ('RENDER', "Render", "1-Click Studio Lighting Presets, Fast Anim vs Nice Render Toggle & MP4 Playblast"),
            ('RIGS', "Rigs", "1-Click Character Rig Spawner & Transform Resets"),
            ('SPACE', "SpaceSwitch", "JNM SpaceSwitch Parent Constraints, World/Aim Locators & Gimbal Order Baker"),
            ('SKETCH', "2D Draw", "2D Pose Draw-Over Keyframes, Onion Skinning, and 3D Motion Trails"),
            ('POSES', "Poses", "JNM PoseLib, Copy/Paste/Mirror Flipped Poses"),
            ('HELP', "?", "Left-Hand Shortcuts Cheat-Sheet"),
        ],
        default='TIMING',
    )
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.GRAPH_HT_header.append(draw_graph_editor_header)
    bpy.types.VIEW3D_HT_header.append(draw_view3d_header)


def unregister():
    try:
        bpy.types.GRAPH_HT_header.remove(draw_graph_editor_header)
        bpy.types.VIEW3D_HT_header.remove(draw_view3d_header)
    except Exception:
        pass
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.WindowManager, "jnm_hud_active_tab"):
        del bpy.types.WindowManager.jnm_hud_active_tab

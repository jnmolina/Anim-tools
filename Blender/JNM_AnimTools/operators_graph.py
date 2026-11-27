# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM Graph Editor Curve, Tangent & Handle Operators
#  - Maya Tangent Modes: Auto/Plateau (AUTO_CLAMPED), Spline (AUTO), Linear (LINEAR), Stepped (CONSTANT)
#  - Maya Handle Tools: Flatten Tangents (0 slope), Break Tangents (FREE), Unify Tangents (ALIGNED)
#  - JNM Curve Shaper Interactive Sliders & Preset Buttons:
#      * Tween / Breakdown Pose (-100% to +150% overshoot between prev & next keys)
#      * Blend to Neighbor
#      * Ease In / Ease Out (S-curve & favoring)
#      * Push / Pull (Amplify or dampen curve peaks)
#      * Scale to Playhead / Neighbor / Average
#      * Smooth / Butterworth-style Gaussian Curve Filter
#      * Euler Discontinuity Filter (Gimbal Lock Fixer)
#      * Twins & Tangents Frame Playback Range + Maya Graph Setup (Auto-Normalize + Only Selected Handles)
#
# ##### END GPL LICENSE BLOCK #####

import bpy
from bpy.types import Operator
from bpy.props import EnumProperty, FloatProperty, BoolProperty
from .fcurve_utils import get_target_fcurves, get_context_fcurves, insert_key_preserve_curve_on_fcurve


class JNM_OT_maya_tangent(Operator):
    """Apply Maya Tangent / Handle Behavior to Selected Keyframes (or keyframe at playhead)"""
    bl_idname = "jnm_anim.maya_tangent"
    bl_label = "Maya Tangent Mode"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="Tangent Mode",
        items=[
            ('PLATEAU', "Auto / Plateau (Clamped)", "Maya Auto/Plateau Tangent - smooth without overshoot"),
            ('SPLINE', "Spline (Unclamped)", "Maya Spline Tangent - smooth continuous curvature"),
            ('LINEAR', "Linear", "Maya Linear Tangent - straight lines toward neighbor"),
            ('STEPPED', "Stepped (Constant)", "Maya Stepped Tangent - hold pose until next key"),
            ('FLATTEN', "Flatten Tangents (0 Slope)", "Maya Flat Tangent - sets left & right handle Y equal to keyframe Y"),
            ('BREAK', "Break Tangents (Free)", "Maya Break Tangents - independent left and right handles"),
            ('UNIFY', "Unify Tangents (Aligned)", "Maya Unify Tangents - locked co-linear left and right handles"),
        ],
        default='PLATEAU',
    )

    def execute(self, context):
        scene = context.scene
        now = float(scene.frame_current)
        fcurves, has_selected_keys = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No animated channels found.")
            return {'CANCELLED'}

        modified = 0
        for fc in fcurves:
            for kp in fc.keyframe_points:
                is_target = kp.select_control_point if has_selected_keys else (abs(kp.co.x - now) < 1e-3)
                if not is_target:
                    continue

                modified += 1
                if self.mode == 'PLATEAU':
                    kp.interpolation = 'BEZIER'
                    kp.handle_left_type = 'AUTO_CLAMPED'
                    kp.handle_right_type = 'AUTO_CLAMPED'
                elif self.mode == 'SPLINE':
                    kp.interpolation = 'BEZIER'
                    kp.handle_left_type = 'AUTO'
                    kp.handle_right_type = 'AUTO'
                elif self.mode == 'LINEAR':
                    kp.interpolation = 'LINEAR'
                    kp.handle_left_type = 'VECTOR'
                    kp.handle_right_type = 'VECTOR'
                elif self.mode == 'STEPPED':
                    kp.interpolation = 'CONSTANT'
                elif self.mode == 'FLATTEN':
                    kp.interpolation = 'BEZIER'
                    l_x, r_x = kp.handle_left.x, kp.handle_right.x
                    y = kp.co.y
                    kp.handle_left_type = 'ALIGNED'
                    kp.handle_right_type = 'ALIGNED'
                    kp.handle_left = (l_x, y)
                    kp.handle_right = (r_x, y)
                elif self.mode == 'BREAK':
                    kp.interpolation = 'BEZIER'
                    l_co = (kp.handle_left.x, kp.handle_left.y)
                    r_co = (kp.handle_right.x, kp.handle_right.y)
                    kp.handle_left_type = 'FREE'
                    kp.handle_right_type = 'FREE'
                    kp.handle_left = l_co
                    kp.handle_right = r_co
                elif self.mode == 'UNIFY':
                    kp.interpolation = 'BEZIER'
                    kp.handle_left_type = 'ALIGNED'
                    kp.handle_right_type = 'ALIGNED'

            fc.update()

        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        self.report({'INFO'}, f"Maya Tangent [{self.mode.title()}] applied to {modified} key(s)")
        return {'FINISHED'}


class JNM_OT_curve_shaper(Operator):
    """JNM Tween & Curve Shaper Tool: works everywhere (3D View & Graph Editor) across selected keys or current frame!"""
    bl_idname = "jnm_anim.curve_shaper"
    bl_label = "JNM Breakdown & Curve Shaper"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="Filter Mode",
        items=[
            ('TWEEN', "Tween / Breakdown Pose", "Linearly blend between previous and next keyframe value (supports <0% and >100% overshoot)"),
            ('BLEND_NEIGHBOR', "Blend toward Prev / Next", "Pull selected key values toward previous (-100%) or next (+100%) neighbor"),
            ('EASE', "Ease In / Ease Out", "Favor previous key (Ease In < 0) or next key (Ease Out > 0) along an S-curve"),
            ('PUSH_PULL', "Push / Pull (Amplify / Dampen)", "Exaggerate (>0) or soften (<0) curve extremes relative to neighbor line"),
            ('SCALE_AVERAGE', "Scale toward Average", "Scale selected key values toward or away from their mean value"),
            ('SMOOTH', "Smooth Curve (Gaussian)", "Smooth high-frequency jitter on selected keys"),
            ('RESET_DEFAULT', "Blend to Default (0)", "Blend selected key values back toward rest default (0)"),
        ],
        default='TWEEN',
    )
    factor: FloatProperty(
        name="Factor (%)",
        description="Percentage factor (-100% to +150%)",
        default=50.0,
        min=-150.0,
        max=200.0,
        subtype='PERCENTAGE',
    )

    def execute(self, context):
        scene = context.scene
        now = float(scene.frame_current)
        fcurves, has_selected_keys = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No animated channels found.")
            return {'CANCELLED'}

        # Normalize factor from percentage to [0..1] or [-1..1]
        alpha = self.factor / 100.0
        affected = 0

        for fc in fcurves:
            kps = fc.keyframe_points
            n = len(kps)
            if n == 0:
                continue

            # If we are in TWEEN mode and no key exists at `now` (and no keys selected), create one first
            if not has_selected_keys and not any(abs(kp.co.x - now) < 1e-3 for kp in kps):
                insert_key_preserve_curve_on_fcurve(fc, now, select_new=True)
                kps = fc.keyframe_points
                n = len(kps)

            # Determine target indices
            target_indices = [
                i for i, kp in enumerate(kps)
                if (kp.select_control_point if has_selected_keys else abs(kp.co.x - now) < 1e-3)
            ]
            if not target_indices:
                continue

            # Find outer unselected neighbor boundary keys [left_bound_idx, right_bound_idx]
            first_idx = target_indices[0]
            last_idx = target_indices[-1]
            left_idx = max(0, first_idx - 1)
            right_idx = min(n - 1, last_idx + 1)

            y_left = kps[left_idx].co.y
            y_right = kps[right_idx].co.y
            x_left = kps[left_idx].co.x
            x_right = kps[right_idx].co.x
            dx_span = max(1e-4, x_right - x_left)

            # Precompute mean for SCALE_AVERAGE
            avg_y = sum(kps[i].co.y for i in target_indices) / len(target_indices)
            orig_y = [kp.co.y for kp in kps]

            for i in target_indices:
                kp = kps[i]
                old_y = orig_y[i]
                new_y = old_y

                if self.mode == 'TWEEN':
                    # 0% = prev key value, 50% = 50/50 breakdown, 100% = next key value, >100% / <0% = overshoot!
                    new_y = y_left + (y_right - y_left) * alpha

                elif self.mode == 'BLEND_NEIGHBOR':
                    # -100% blends 100% to left neighbor; +100% blends 100% to right neighbor
                    if alpha < 0:
                        new_y = old_y + (y_left - old_y) * min(1.0, abs(alpha))
                    else:
                        new_y = old_y + (y_right - old_y) * min(1.0, alpha)

                elif self.mode == 'EASE':
                    # Parametric ease curve between (x_left, y_left) and (x_right, y_right)
                    u = max(0.0, min(1.0, (kp.co.x - x_left) / dx_span))
                    # Exponent p: alpha < 0 -> ease-in (slow start, p > 1); alpha > 0 -> ease-out (fast start, p < 1)
                    p = 3.0 ** (-alpha)
                    eased_u = u ** p
                    new_y = y_left + (y_right - y_left) * eased_u

                elif self.mode == 'PUSH_PULL':
                    # Linear baseline at kp.co.x:
                    u = max(0.0, min(1.0, (kp.co.x - x_left) / dx_span))
                    baseline = y_left + (y_right - y_left) * u
                    diff = old_y - baseline
                    # alpha = +0.5 pushes 50% further from baseline; alpha = -0.5 pulls 50% closer to baseline
                    new_y = baseline + diff * (1.0 + alpha)

                elif self.mode == 'SCALE_AVERAGE':
                    new_y = avg_y + (old_y - avg_y) * (1.0 + alpha)

                elif self.mode == 'SMOOTH':
                    prev_y = orig_y[max(0, i - 1)]
                    next_y = orig_y[min(n - 1, i + 1)]
                    target_smooth = 0.25 * prev_y + 0.5 * old_y + 0.25 * next_y
                    new_y = old_y + (target_smooth - old_y) * max(0.0, min(1.0, abs(alpha)))

                elif self.mode == 'RESET_DEFAULT':
                    new_y = old_y * (1.0 - max(0.0, min(1.0, alpha)))

                dy = new_y - old_y
                kp.co.y = new_y
                kp.handle_left.y += dy
                kp.handle_right.y += dy
                affected += 1

            fc.update()

        # Update scene evaluation at current frame so 3D viewport pose updates immediately
        scene.frame_set(scene.frame_current)
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        self.report({'INFO'}, f"JNM Curve Shaper [{self.mode}] ({self.factor:.0f}%) applied to {affected} key(s)")
        return {'FINISHED'}


class JNM_OT_euler_filter(Operator):
    """Run Euler Discontinuity Filter on selected rotation curves (Fixes 360-degree Gimbal flips just like Maya filterCurve)"""
    bl_idname = "jnm_anim.euler_filter"
    bl_label = "Euler Discontinuity Filter (Gimbal Fix)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        import math
        fcurves = get_context_fcurves(context)
        rot_curves = [fc for fc in fcurves if "rotation_euler" in fc.data_path]
        if not rot_curves:
            self.report({'WARNING'}, "No Euler rotation F-Curves found on selection.")
            return {'CANCELLED'}

        fixed_flips = 0
        two_pi = 2.0 * math.pi
        for fc in rot_curves:
            kps = fc.keyframe_points
            for i in range(1, len(kps)):
                prev_y = kps[i - 1].co.y
                curr_y = kps[i].co.y
                diff = curr_y - prev_y
                if abs(diff) > math.pi:
                    turns = round(diff / two_pi)
                    if turns != 0:
                        shift = -turns * two_pi
                        kps[i].co.y += shift
                        kps[i].handle_left.y += shift
                        kps[i].handle_right.y += shift
                        fixed_flips += 1
            fc.update()

        context.scene.frame_set(context.scene.frame_current)
        self.report({'INFO'}, f"Euler Filter completed on {len(rot_curves)} rotation curve(s) ({fixed_flips} flips fixed)")
        return {'FINISHED'}


class JNM_OT_setup_maya_graph_editor(Operator):
    """Configure all Graph Editor panels to behave like Maya (Auto-Normalize ON, Only Selected Keyframe Handles ON) and Frame Playback Range (Twins & Tangents MEL script port)"""
    bl_idname = "jnm_anim.setup_maya_graph_editor"
    bl_label = "Apply Maya Graph Editor Behavior & Frame Range"
    bl_options = {'REGISTER', 'UNDO'}

    frame_range: BoolProperty(name="Frame Playback Range", default=True)

    def execute(self, context):
        graph_areas = []
        if context.screen:
            graph_areas = [a for a in context.screen.areas if a.type == 'GRAPH_EDITOR']

        for area in graph_areas:
            space = area.spaces.active
            if space and space.type == 'GRAPH_EDITOR':
                if hasattr(space, "use_normalization"):
                    space.use_normalization = True
                elif hasattr(space, "use_normalize"):
                    space.use_normalize = True
                if hasattr(space, "use_auto_normalization"):
                    space.use_auto_normalization = True
                elif hasattr(space, "use_auto_Normalize"):
                    space.use_auto_Normalize = True
                if hasattr(space, "use_auto_merge_keyframes"):
                    space.use_auto_merge_keyframes = True
                if hasattr(space, "use_only_selected_keyframe_handles"):
                    space.use_only_selected_keyframe_handles = True
                if hasattr(space, "show_handles"):
                    space.show_handles = True
                if hasattr(space, "show_sliders"):
                    space.show_sliders = True
                if hasattr(space, "dopesheet") and space.dopesheet:
                    space.dopesheet.show_only_selected = True

                if self.frame_range and hasattr(context, "temp_override"):
                    win_region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                    if win_region:
                        try:
                            with context.temp_override(area=area, region=win_region, space_data=space):
                                bpy.ops.graph.view_all()
                        except Exception:
                            pass
                area.tag_redraw()

        # Also set default new keyframe interpolation to Maya Auto-Clamped (Plateau) in Preferences
        try:
            edit_prefs = context.preferences.edit
            edit_prefs.keyframe_new_interpolation_type = 'BEZIER'
            edit_prefs.keyframe_new_handle_type = 'AUTO_CLAMPED'
        except Exception:
            pass

        self.report({'INFO'}, "Maya Graph Editor behavior applied (Auto-Normalize + Only Selected Handles + Auto-Clamped)")
        return {'FINISHED'}


classes = (
    JNM_OT_maya_tangent,
    JNM_OT_curve_shaper,
    JNM_OT_euler_filter,
    JNM_OT_setup_maya_graph_editor,
)


def update_live_tween(self, context):
    if getattr(self, "_jnm_updating_slider", False):
        return
    val = self.jnm_live_tween
    if abs(val - 50.0) > 1e-3:
        bpy.ops.jnm_anim.curve_shaper(mode='TWEEN', factor=val)


def register():
    bpy.types.WindowManager.jnm_live_tween = FloatProperty(
        name="Tween %",
        description="Interactive Tween / Breakdown percentage between previous (0%) and next (100%) keyframe",
        default=50.0,
        min=-50.0,
        max=150.0,
        subtype='PERCENTAGE',
        update=update_live_tween,
    )
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.WindowManager, "jnm_live_tween"):
        del bpy.types.WindowManager.jnm_live_tween

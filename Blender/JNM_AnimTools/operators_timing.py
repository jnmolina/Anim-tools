# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM Timing, Keyframe & Motion Trail Operators (Ported & Upgraded from jnmolina/Anim-tools)
#  - S Key: Maya Keyframe (Insert Key on active keying set / available / LocRotScale)
#  - Z Key: Maya Insert Keyframe (Cuts F-Curve at playhead using De Casteljau split WITHOUT changing curve shape!)
#  - 1s / 2s / 3s / 4s / Custom Step Bar
#  - JNM FindTime (1/4, 1/3, 1/2, 2/3, 3/4 + Insert Key toggle)
#  - JNM MoveKeys (Move Left / Right by Step + Magnet pull from prev/next key on empty frame)
#  - JNM ReTime (Re-time selected keys or playback range to 1s, 2s, 3s, 4s, or Custom step)
#  - JNM SetSelect (Bake/Set keys on 1s/2s/3s/4s/N or Select every Nth keyframe)
#  - JNM MoTrails (Create 3D Motion Paths with frame numbers & +/- 10 fade frames, Cleanup Last / All)
#
# ##### END GPL LICENSE BLOCK #####

import bpy
from bpy.types import Operator
from bpy.props import IntProperty, FloatProperty, BoolProperty, EnumProperty
from .fcurve_utils import (
    get_target_fcurves,
    get_context_fcurves,
    get_all_key_frames_sorted,
    insert_key_preserve_curve_on_fcurve,
)


class JNM_OT_keyframe_jump_smart(Operator):
    """Smart Keyframe Flipping (1 / 2 Keys):
    Jumps to the Previous (1) or Next (2) Keyframe across BOTH 3D Rig Keyframes AND 2D Sketch Draw-Over Keyframes!
    (Or if only_2d=True, jumps strictly between 2D Sketch Draw-Over Keyframes!)"""
    bl_idname = "jnm_anim.keyframe_jump_smart"
    bl_label = "Smart Jump to Prev/Next Keyframe (3D + 2D Sketch)"
    bl_options = {'REGISTER', 'UNDO'}

    next: BoolProperty(name="Next Keyframe", default=True)
    only_2d: BoolProperty(name="2D Sketch Keys Only", default=False)

    def execute(self, context):
        scene = context.scene
        curr = float(scene.frame_current)
        candidate_frames = set()

        # 1. Collect 2D Sketch / Annotation frame numbers
        ann = getattr(scene, "annotation", None) or getattr(scene, "grease_pencil", None)
        if ann and len(ann.layers) > 0:
            for lyr in ann.layers:
                if not getattr(lyr, "annotation_hide", False):
                    for gf in lyr.frames:
                        candidate_frames.add(int(gf.frame_number))

        # 2. Also check if active object is a Grease Pencil v3 object
        active_obj = getattr(context, "active_object", None)
        if active_obj and active_obj.type in {'GPENCIL', 'GREASEPENCIL'} and getattr(active_obj, "data", None):
            gp_data = active_obj.data
            if hasattr(gp_data, "layers"):
                for lyr in gp_data.layers:
                    if not getattr(lyr, "hide", False):
                        for gf in getattr(lyr, "frames", []):
                            fnum = getattr(gf, "frame_number", None)
                            if fnum is not None:
                                candidate_frames.add(int(fnum))

        # 3. Collect 3D Rig / Object F-Curve keyframe timestamps (unless only_2d is requested)
        if not self.only_2d:
            fcurves = get_context_fcurves(context)
            for f in get_all_key_frames_sorted(fcurves, selected_only=False):
                candidate_frames.add(int(round(f)))

        sorted_frames = sorted(candidate_frames)

        if self.next:
            targets = [f for f in sorted_frames if f > curr + 1e-3]
            if targets:
                scene.frame_set(targets[0])
                return {'FINISHED'}
        else:
            targets = [f for f in sorted_frames if f < curr - 1e-3]
            if targets:
                scene.frame_set(targets[-1])
                return {'FINISHED'}

        # Fallback to native Blender keyframe_jump if no custom frames found
        if not self.only_2d:
            try:
                res = bpy.ops.screen.keyframe_jump(next=self.next)
                if 'FINISHED' in res:
                    return {'FINISHED'}
            except Exception:
                pass

        return {'PASS_THROUGH'}


class JNM_OT_keyframe_s(Operator):
    """Maya 'S' Key: Set Keyframe on selected objects/bones without popup menu"""
    bl_idname = "jnm_anim.keyframe_s"
    bl_label = "Set Keyframe (Maya S)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        frame = scene.frame_current

        # If an active keying set is chosen in the scene, use it
        ks = scene.keying_sets.active
        if ks:
            try:
                bpy.ops.anim.keyframe_insert(type='DEFAULT')
                self.report({'INFO'}, f"Keyed ({ks.bl_label}) at frame {frame}")
                return {'FINISHED'}
            except Exception:
                pass

        # Otherwise key existing FCurves + standard LocRotScale on selected bones/objects
        fcurves = get_context_fcurves(context)
        if fcurves:
            # Key all channels that already exist, plus ensure LocRot on active selection
            try:
                if context.mode == 'POSE' and context.selected_pose_bones:
                    for pb in context.selected_pose_bones:
                        pb.keyframe_insert(data_path="location", frame=frame)
                        if pb.rotation_mode == 'QUATERNION':
                            pb.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                        elif pb.rotation_mode == 'AXIS_ANGLE':
                            pb.keyframe_insert(data_path="rotation_axis_angle", frame=frame)
                        else:
                            pb.keyframe_insert(data_path="rotation_euler", frame=frame)
                        pb.keyframe_insert(data_path="scale", frame=frame)
                else:
                    for obj in (context.selected_objects or [context.active_object]):
                        if not obj:
                            continue
                        obj.keyframe_insert(data_path="location", frame=frame)
                        if obj.rotation_mode == 'QUATERNION':
                            obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                        else:
                            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                        obj.keyframe_insert(data_path="scale", frame=frame)
                self.report({'INFO'}, f"Set Keyframe at frame {frame}")
                return {'FINISHED'}
            except Exception:
                pass

        # Fallback for brand new un-keyed objects/bones
        try:
            if context.mode == 'POSE' and context.selected_pose_bones:
                for pb in context.selected_pose_bones:
                    pb.keyframe_insert(data_path="location", frame=frame)
                    if pb.rotation_mode == 'QUATERNION':
                        pb.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                    else:
                        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
                    pb.keyframe_insert(data_path="scale", frame=frame)
            elif context.active_object:
                obj = context.active_object
                obj.keyframe_insert(data_path="location", frame=frame)
                if obj.rotation_mode == 'QUATERNION':
                    obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)
                else:
                    obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                obj.keyframe_insert(data_path="scale", frame=frame)
            self.report({'INFO'}, f"Set Keyframe (LocRotScale) at frame {frame}")
        except Exception as e:
            self.report({'WARNING'}, f"Could not insert keyframe: {e}")
            return {'CANCELLED'}

        return {'FINISHED'}


class JNM_OT_insert_key_preserve_curve(Operator):
    """Maya 'Z' (Insert Key Tool): Cuts F-Curve at current frame WITHOUT altering curve shape or tangents"""
    bl_idname = "jnm_anim.insert_key_preserve_curve"
    bl_label = "Insert Keyframe (Preserve Curve - Z)"
    bl_options = {'REGISTER', 'UNDO'}

    frame_override: FloatProperty(name="Frame Override", default=-999999.0, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        frame = float(scene.frame_current) if self.frame_override <= -999990.0 else self.frame_override

        fcurves, _ = get_target_fcurves(context)
        if not fcurves:
            # If no FCurves exist yet, fall back to standard S keyframe
            return bpy.ops.jnm_anim.keyframe_s()

        count = 0
        for fc in fcurves:
            if insert_key_preserve_curve_on_fcurve(fc, frame, select_new=True):
                count += 1

        # Tag areas for redraw
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        self.report({'INFO'}, f"Inserted curve-preserving key on {count} channel(s) at frame {int(frame)}")
        return {'FINISHED'}


class JNM_OT_set_step_preset(Operator):
    """Set the active JNM Step interval (1s, 2s, 3s, 4s, or Custom) and optionally re-time selected keys immediately"""
    bl_idname = "jnm_anim.set_step_preset"
    bl_label = "Set Timing Step (1s/2s/3s/4s)"
    bl_options = {'REGISTER', 'UNDO'}

    step: IntProperty(name="Step", default=2, min=1, max=120)
    apply_action: EnumProperty(
        name="Action",
        items=[
            ('Auto', "Auto (Set Step + Retime if >1 key selected)", ""),
            ('STEP_ONLY', "Set Step Only", ""),
            ('RETIME', "Retime Keys to Step", ""),
            ('SET_KEYS', "Set/Bake Keys on Step", ""),
            ('SELECT_KEYS', "Select Keys by Step", ""),
        ],
        default='Auto',
    )

    def execute(self, context):
        wm = context.window_manager
        wm.jnm_step_value = self.step

        if self.apply_action == 'STEP_ONLY':
            self.report({'INFO'}, f"JNM Step set to {self.step}s")
            return {'FINISHED'}

        if self.apply_action == 'RETIME':
            return bpy.ops.jnm_anim.retime_keys(step=self.step)
        elif self.apply_action == 'SET_KEYS':
            return bpy.ops.jnm_anim.set_keys_by_step(step=self.step)
        elif self.apply_action == 'SELECT_KEYS':
            return bpy.ops.jnm_anim.select_keys_by_step(step=self.step)

        # Auto mode: if multiple keyframes are currently selected, re-time them immediately!
        fcurves, has_sel = get_target_fcurves(context)
        sel_frames = get_all_key_frames_sorted(fcurves, selected_only=True) if has_sel else []
        if len(sel_frames) >= 2:
            bpy.ops.jnm_anim.retime_keys(step=self.step)
        else:
            self.report({'INFO'}, f"Timing Step set to {self.step}s ({self.step} frame{'s' if self.step > 1 else ''})")
        return {'FINISHED'}


class JNM_OT_find_time(Operator):
    """Port of JNM FindTime (jnm_findtime.py): Jumps playhead to 1/4, 1/3, 1/2, 2/3, or 3/4 between previous & next keyframe (or playback range) and optionally inserts a curve-preserving key"""
    bl_idname = "jnm_anim.find_time"
    bl_label = "JNM Find Time (Fractional Breakdown Jumper)"
    bl_options = {'REGISTER', 'UNDO'}

    fraction: FloatProperty(name="Fraction", default=0.5, min=0.01, max=0.99)
    label_str: bpy.props.StringProperty(name="Label", default="1/2")

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager
        now = float(scene.frame_current)
        pb_start = float(scene.frame_start)
        pb_end = float(scene.frame_end)

        fcurves, _ = get_target_fcurves(context)
        all_frames = get_all_key_frames_sorted(fcurves, selected_only=False)

        # Exact logic from Jose's jnm_findtime.py (lines 150-175):
        key_at_now = any(abs(f - now) < 1e-3 for f in all_frames)
        prev_keys = [f for f in all_frames if f < now - 1e-3]
        next_keys = [f for f in all_frames if f > now + 1e-3]

        if key_at_now:
            before = now
        else:
            before = prev_keys[-1] if prev_keys else pb_start

        after = next_keys[0] if next_keys else pb_end

        if after <= before:
            before, after = pb_start, pb_end

        new_time = int(round(before + (after - before) * self.fraction))
        scene.frame_set(new_time)

        if getattr(wm, "jnm_findtime_insert_key", False):
            bpy.ops.jnm_anim.insert_key_preserve_curve(frame_override=float(new_time))
            self.report({'INFO'}, f"JNM FindTime ({self.label_str}): Jumped & inserted key at frame {new_time} [{int(before)} -> {int(after)}]")
        else:
            self.report({'INFO'}, f"JNM FindTime ({self.label_str}): Frame {new_time} [{int(before)} -> {int(after)}]")

        return {'FINISHED'}


class JNM_OT_move_keys(Operator):
    """Port of JNM MoveKeys (jnm_movekeys.py): Moves selected keyframes (or key at current playhead) left/right by step. If playhead is on an empty frame with no selected keys, magnet-pulls next/prev keyframe to the playhead!"""
    bl_idname = "jnm_anim.move_keys"
    bl_label = "JNM Move Keys (Left / Right)"
    bl_options = {'REGISTER', 'UNDO'}

    direction: EnumProperty(
        name="Direction",
        items=[('LEFT', "Left (<<<)", ""), ('RIGHT', "Right (>>>)", "")],
        default='RIGHT',
    )
    step_override: IntProperty(name="Step Override", default=0, min=0, max=120, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager
        step = self.step_override if self.step_override > 0 else getattr(wm, "jnm_step_value", 1)
        delta = -step if self.direction == 'LEFT' else step
        now = float(scene.frame_current)

        fcurves, has_selected_keys = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No animated channels found on selection.")
            return {'CANCELLED'}

        # Case 1: Selected keyframes exist -> shift all selected keyframes by delta
        if has_selected_keys:
            for fc in fcurves:
                # Iterate in reverse when moving right, forward when moving left to avoid transient collisions
                kps = list(fc.keyframe_points)
                if delta > 0:
                    kps = list(reversed(kps))
                for kp in kps:
                    if kp.select_control_point:
                        kp.co.x += delta
                        kp.handle_left.x += delta
                        kp.handle_right.x += delta
                fc.update()
            self.report({'INFO'}, f"Moved selected keys {self.direction.lower()} by {step} frame(s)")
            return {'FINISHED'}

        # Case 2: Check if keyframe exists at current playhead `now`
        all_frames = get_all_key_frames_sorted(fcurves, selected_only=False)
        has_key_at_now = any(abs(f - now) < 1e-3 for f in all_frames)

        if has_key_at_now:
            target_time = now + delta
            # Collision check from jnm_movekeys.py
            if any(abs(f - target_time) < 1e-3 for f in all_frames):
                self.report({'WARNING'}, f"Unable to move key: frame {int(target_time)} already has a keyframe.")
                return {'CANCELLED'}

            for fc in fcurves:
                for kp in fc.keyframe_points:
                    if abs(kp.co.x - now) < 1e-3:
                        kp.co.x += delta
                        kp.handle_left.x += delta
                        kp.handle_right.x += delta
                fc.update()
            scene.frame_set(int(round(target_time)))
            self.report({'INFO'}, f"Moved key at {int(now)} -> {int(target_time)}")
            return {'FINISHED'}

        # Case 3: Playhead is on an empty frame -> Magnet-pull prev/next key to current frame!
        # (Exact port of jnm_movekeys.py lines 3566-3591: Left pulls NEXT key back to playhead; Right pulls PREV key forward to playhead)
        moved_any = False
        for fc in fcurves:
            if self.direction == 'RIGHT':
                prev_kps = [kp for kp in fc.keyframe_points if kp.co.x < now - 1e-3]
                if prev_kps:
                    kp = prev_kps[-1]
                    shift = now - kp.co.x
                    kp.co.x = now
                    kp.handle_left.x += shift
                    kp.handle_right.x += shift
                    moved_any = True
            else:
                next_kps = [kp for kp in fc.keyframe_points if kp.co.x > now + 1e-3]
                if next_kps:
                    kp = next_kps[0]
                    shift = now - kp.co.x
                    kp.co.x = now
                    kp.handle_left.x += shift
                    kp.handle_right.x += shift
                    moved_any = True
            fc.update()

        if moved_any:
            which_pulled = "previous" if self.direction == 'RIGHT' else "next"
            self.report({'INFO'}, f"Pulled {which_pulled} keyframe to current frame {int(now)}")
            return {'FINISHED'}

        self.report({'WARNING'}, "No keyframe found to move.")
        return {'CANCELLED'}


class JNM_OT_retime_keys(Operator):
    """Port of JNM ReTime (jnm_retime.py): Spaces selected keyframes (or all keys in range) evenly on 1s, 2s, 3s, 4s, or Custom step starting from the first keyframe"""
    bl_idname = "jnm_anim.retime_keys"
    bl_label = "JNM Re-Time Keys (1s / 2s / 3s / 4s / Custom)"
    bl_options = {'REGISTER', 'UNDO'}

    step: IntProperty(name="Step (Frames)", default=0, min=0, max=120, options={'SKIP_SAVE'})

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager
        step = self.step if self.step > 0 else getattr(wm, "jnm_step_value", 2)

        fcurves, has_selected_keys = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No animated channels found to re-time.")
            return {'CANCELLED'}

        unique_frames = get_all_key_frames_sorted(fcurves, selected_only=has_selected_keys)
        if len(unique_frames) < 2:
            self.report({'WARNING'}, "Need at least 2 keyframes to re-time.")
            return {'CANCELLED'}

        first_frame = unique_frames[0]
        frame_map = {old_f: first_frame + (idx * step) for idx, old_f in enumerate(unique_frames)}

        for fc in fcurves:
            for kp in fc.keyframe_points:
                if has_selected_keys and not kp.select_control_point:
                    continue
                old_x = round(kp.co.x, 4)
                if old_x in frame_map:
                    new_x = frame_map[old_x]
                    shift = new_x - kp.co.x
                    kp.co.x = new_x
                    kp.handle_left.x += shift
                    kp.handle_right.x += shift
            fc.update()

        last_frame = int(round(first_frame + (len(unique_frames) - 1) * step))
        scene.frame_set(last_frame)
        self.report({'INFO'}, f"JNM Re-Timed {len(unique_frames)} keys onto {step}s ({int(first_frame)} -> {last_frame})")
        return {'FINISHED'}


class JNM_OT_set_keys_by_step(Operator):
    """Port of JNM SetSelect (setKeysBy): Inserts curve-preserving keys every 1s, 2s, 3s, 4s, or Custom step between selected keyframes (or playback range)"""
    bl_idname = "jnm_anim.set_keys_by_step"
    bl_label = "JNM Set Keys by Step"
    bl_options = {'REGISTER', 'UNDO'}

    step: IntProperty(name="Step", default=0, min=0, max=120, options={'SKIP_SAVE'})

    def execute(self, context):
        wm = context.window_manager
        scene = context.scene
        step = self.step if self.step > 0 else getattr(wm, "jnm_step_value", 2)

        fcurves, has_sel = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No F-Curves found on selection.")
            return {'CANCELLED'}

        inserted_total = 0
        for fc in fcurves:
            sel_times = sorted(round(kp.co.x) for kp in fc.keyframe_points if kp.select_control_point)
            if len(sel_times) >= 2:
                start_f, end_f = int(sel_times[0]), int(sel_times[-1])
            elif len(fc.keyframe_points) >= 2:
                start_f, end_f = int(round(fc.keyframe_points[0].co.x)), int(round(fc.keyframe_points[-1].co.x))
            else:
                start_f, end_f = scene.frame_start, scene.frame_end

            for f in range(start_f, end_f + 1, step):
                if insert_key_preserve_curve_on_fcurve(fc, float(f), select_new=True):
                    inserted_total += 1
            fc.update()

        self.report({'INFO'}, f"JNM SetKeys: Set keys every {step} frame(s) across {len(fcurves)} channel(s)")
        return {'FINISHED'}


class JNM_OT_select_keys_by_step(Operator):
    """Port of JNM SetSelect (selectKeysBy): Selects every Nth keyframe (1s, 2s, 3s, 4s, or Custom step) among selected or visible keyframes"""
    bl_idname = "jnm_anim.select_keys_by_step"
    bl_label = "JNM Select Keys by Step"
    bl_options = {'REGISTER', 'UNDO'}

    step: IntProperty(name="Step", default=0, min=0, max=120, options={'SKIP_SAVE'})

    def execute(self, context):
        wm = context.window_manager
        step = self.step if self.step > 0 else getattr(wm, "jnm_step_value", 2)

        fcurves, has_sel = get_target_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No F-Curves found on selection.")
            return {'CANCELLED'}

        selected_count = 0
        for fc in fcurves:
            candidate_kps = [kp for kp in fc.keyframe_points if kp.select_control_point] if has_sel else list(fc.keyframe_points)
            for kp in fc.keyframe_points:
                kp.select_control_point = False
                kp.select_left_handle = False
                kp.select_right_handle = False

            for idx in range(0, len(candidate_kps), step):
                kp = candidate_kps[idx]
                kp.select_control_point = True
                kp.select_left_handle = True
                kp.select_right_handle = True
                selected_count += 1
            fc.update()

        self.report({'INFO'}, f"JNM SelectKeys: Selected every {step} keyframe ({selected_count} keys)")
        return {'FINISHED'}


class JNM_OT_toggle_stepped_preview(Operator):
    """Non-destructive 1s / 2s / 3s / 4s Stepped Interpolation Modifier toggle on active FCurves (JNM twos preview workflow)"""
    bl_idname = "jnm_anim.toggle_stepped_preview"
    bl_label = "Toggle Stepped Playback Preview (1s/2s/3s/4s)"
    bl_options = {'REGISTER', 'UNDO'}

    step: IntProperty(name="Step Size", default=2, min=1, max=24)
    clear: BoolProperty(name="Clear Modifiers (1s Smooth)", default=False)

    def execute(self, context):
        fcurves = get_context_fcurves(context)
        if not fcurves:
            self.report({'WARNING'}, "No F-Curves found on selection.")
            return {'CANCELLED'}

        for fc in fcurves:
            existing = [m for m in fc.modifiers if m.type == 'STEPPED']
            if self.clear or self.step <= 1:
                for m in existing:
                    fc.modifiers.remove(m)
            else:
                mod = existing[0] if existing else fc.modifiers.new(type='STEPPED')
                mod.frame_step = float(self.step)
                mod.mute = False
            fc.update()

        if self.clear or self.step <= 1:
            self.report({'INFO'}, "Cleared Stepped Preview modifiers (Full 1s Smooth Playback)")
        else:
            self.report({'INFO'}, f"Non-Destructive Stepped Preview active on {self.step}s")
        return {'FINISHED'}


class JNM_OT_motrails(Operator):
    """Port of JNM MoTrails (jnm_motrails.py): Calculate/Update 3D Motion Paths with frame numbers & +/- 10 fade frames, or Cleanup"""
    bl_idname = "jnm_anim.motrails"
    bl_label = "JNM Motion Trails (Create / Update / Clear)"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name="Action",
        items=[
            ('CREATE', "Create / Update MoTrail", ""),
            ('CLEAR_SELECTED', "Cleanup Selected", ""),
            ('CLEAR_ALL', "Cleanup All", ""),
        ],
        default='CREATE',
    )

    def execute(self, context):
        wm = context.window_manager
        scene = context.scene
        show_nums = getattr(wm, "jnm_motrail_show_numbers", True)
        fade_frames = getattr(wm, "jnm_motrail_fade", True)
        fade_step = getattr(wm, "jnm_motrail_fade_frames", 10)

        if self.action == 'CREATE':
            try:
                if context.mode == 'POSE' and context.selected_pose_bones:
                    avs = context.active_object.pose.animation_visualization
                    mp = avs.motion_path
                    mp.show_frame_numbers = show_nums
                    mp.show_keyframe_numbers = show_nums
                    mp.show_keyframe_highlight = True
                    if fade_frames:
                        mp.type = 'RANGE'
                        mp.frame_before = fade_step
                        mp.frame_after = fade_step
                    else:
                        mp.type = 'CURRENT_FRAME'
                        mp.frame_start = scene.frame_start
                        mp.frame_end = scene.frame_end
                    bpy.ops.pose.paths_calculate(
                        display_type='RANGE' if fade_frames else 'CURRENT_FRAME',
                        range='SCENE',
                    )
                elif context.active_object:
                    avs = context.active_object.animation_visualization
                    mp = avs.motion_path
                    mp.show_frame_numbers = show_nums
                    mp.show_keyframe_numbers = show_nums
                    mp.show_keyframe_highlight = True
                    bpy.ops.object.paths_calculate(
                        display_type='RANGE' if fade_frames else 'CURRENT_FRAME',
                        range='SCENE',
                    )
                self.report({'INFO'}, "JNM MoTrails: Motion Trail created/updated.")
            except Exception as e:
                self.report({'WARNING'}, f"MoTrails requires an active 3D Viewport selection: {e}")
                return {'CANCELLED'}

        elif self.action == 'CLEAR_SELECTED':
            try:
                if context.mode == 'POSE':
                    bpy.ops.pose.paths_clear(only_selected=True)
                else:
                    bpy.ops.object.paths_clear(only_selected=True)
                self.report({'INFO'}, "JNM MoTrails: Cleared selected motion trail(s).")
            except Exception:
                pass

        elif self.action == 'CLEAR_ALL':
            try:
                if context.mode == 'POSE':
                    bpy.ops.pose.paths_clear(only_selected=False)
                else:
                    bpy.ops.object.paths_clear(only_selected=False)
                self.report({'INFO'}, "JNM MoTrails: Cleared all motion trails.")
            except Exception:
                pass

        return {'FINISHED'}


classes = (
    JNM_OT_keyframe_jump_smart,
    JNM_OT_keyframe_s,
    JNM_OT_insert_key_preserve_curve,
    JNM_OT_set_step_preset,
    JNM_OT_find_time,
    JNM_OT_move_keys,
    JNM_OT_retime_keys,
    JNM_OT_set_keys_by_step,
    JNM_OT_select_keys_by_step,
    JNM_OT_toggle_stepped_preview,
    JNM_OT_motrails,
)


def register():
    bpy.types.WindowManager.jnm_step_value = IntProperty(
        name="Custom Step",
        description="Frame interval for JNM MoveKeys, ReTime, and SetSelect (1 = 1s, 2 = 2s, 3 = 3s, 4 = 4s)",
        default=2,
        min=1,
        max=24,
    )
    bpy.types.WindowManager.jnm_findtime_insert_key = BoolProperty(
        name="Insert Key on Jump",
        description="Automatically insert a curve-preserving keyframe at the fractional breakdown frame (JNM FindTime)",
        default=False,
    )
    bpy.types.WindowManager.jnm_motrail_show_numbers = BoolProperty(
        name="Show Keyframe Numbers",
        description="Display frame numbers along 3D motion trails",
        default=True,
    )
    bpy.types.WindowManager.jnm_motrail_fade = BoolProperty(
        name="Fade Pre/Post Frames (±10)",
        description="Show motion trail +/- N frames around current frame instead of full timeline",
        default=True,
    )
    bpy.types.WindowManager.jnm_motrail_fade_frames = IntProperty(
        name="Pre/Post Frames",
        description="Number of frames before and after current frame to show on motion trail",
        default=10,
        min=1,
        max=120,
    )
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for prop in (
        "jnm_step_value",
        "jnm_findtime_insert_key",
        "jnm_motrail_show_numbers",
        "jnm_motrail_fade",
        "jnm_motrail_fade_frames",
    ):
        if hasattr(bpy.types.WindowManager, prop):
            delattr(bpy.types.WindowManager, prop)

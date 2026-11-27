# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM SpaceSwitch — Dynamic Parent Constraint, Space Switcher & Gimbal Fixer Suite
#  Fixed & Upgraded for direct manipulation AND locator workflows:
#
#  1. Parent to Last Selected (Dynamic Parent / Child-Of Constraint):
#     - Works JUST like Maya's "Constrain -> Parent (Maintain Offset ON / OFF)" AND reParent Pro!
#     - Adds a direct `CHILD_OF` constraint onto the child bone/object targeting the active
#       (last selected) bone/object!
#     - WHY THIS IS BETTER:
#       * With `Keep Offset ON`: computes the exact `inverse_matrix = parent_world.inverted()`
#         (and if `Keep Anim` is ON, transfers existing keys into parent space), AND you can still
#         grab the child object/bone itself AND the parent object/bone directly with W/E/R!
#       * With `Keep Offset OFF`: snaps the child directly to the parent's pivot!
#  2. Pin to World Locator (reParent Pro World Locator):
#     - Spawns a visible 3D World Locator (`LOC_WORLD_*`), bakes the control's world-space motion
#       onto the locator, constrains the control to it, AND automatically selects the Locator
#       so you can immediately move it or edit its World curves in the Graph Editor!
#  3. Create Aim / Overlap Locator:
#     - Spawns a World Aim Locator in front of the selected bone/object, bakes its world motion,
#       adds a Damped Track constraint, and selects the Aim Locator so you can animate overlap!
#  4. Bake Back to Rig & Delete Constraints / Locators:
#     - Samples the final visual world transform across your timeline (On 1s or Smart Keyframes),
#       removes the JNM Parent/World/Aim constraints & temporary locators, and keys the exact
#       world motion back onto your original control!
#
# ##### END GPL LICENSE BLOCK #####

import math
import bpy
from bpy.types import Operator
from bpy.props import EnumProperty, BoolProperty, FloatProperty
from mathutils import Matrix, Vector
from .fcurve_utils import get_action_fcurves


REPARENT_COL_NAME = "JNM_SpaceSwitch_Locators"
REPARENT_CON_PREFIX = "JNM_Space_"


def get_or_create_reparent_collection(context):
    col = bpy.data.collections.get(REPARENT_COL_NAME)
    if not col:
        col = bpy.data.collections.new(REPARENT_COL_NAME)
        context.scene.collection.children.link(col)
    col.hide_viewport = False
    col.hide_select = False
    return col


def get_entity_world_matrix(obj, subtarget=""):
    """Return the world-space 4x4 matrix of an Object or a PoseBone."""
    if subtarget and obj and obj.type == 'ARMATURE' and obj.pose and subtarget in obj.pose.bones:
        pb = obj.pose.bones[subtarget]
        return (obj.matrix_world @ pb.matrix).copy()
    return obj.matrix_world.copy()


def set_entity_world_matrix(obj, mat_world, subtarget="", keyframe=True, frame=1):
    """Set an Object or PoseBone to match `mat_world` and optionally insert Location/Rotation keys."""
    if subtarget and obj and obj.type == 'ARMATURE' and obj.pose and subtarget in obj.pose.bones:
        pb = obj.pose.bones[subtarget]
        pb.matrix = obj.matrix_world.inverted_safe() @ mat_world
        if keyframe:
            pb.keyframe_insert(data_path="location", frame=frame)
            rot_path = (
                "rotation_quaternion" if pb.rotation_mode == 'QUATERNION'
                else ("rotation_axis_angle" if pb.rotation_mode == 'AXIS_ANGLE' else "rotation_euler")
            )
            pb.keyframe_insert(data_path=rot_path, frame=frame)
    elif obj:
        obj.matrix_world = mat_world
        if keyframe:
            obj.keyframe_insert(data_path="location", frame=frame)
            rot_path = (
                "rotation_quaternion" if obj.rotation_mode == 'QUATERNION'
                else ("rotation_axis_angle" if obj.rotation_mode == 'AXIS_ANGLE' else "rotation_euler")
            )
            pb.rot = rot_path
            obj.keyframe_insert(data_path=rot_path, frame=frame)


def get_entity_key_frames(context, obj, subtarget=""):
    """Return sorted unique keyframe numbers on `obj` (filtered to `subtarget` bone if given)."""
    scene = context.scene
    frames = set()
    if obj and obj.animation_data and obj.animation_data.action:
        slot = getattr(obj.animation_data, "action_slot", None)
        fcs = get_action_fcurves(obj.animation_data.action, slot=slot)
        prefix = f'pose.bones["{subtarget}"]' if subtarget else ""
        for fc in fcs:
            if not prefix or fc.data_path.startswith(prefix):
                for kp in fc.keyframe_points:
                    if scene.frame_start <= kp.co.x <= scene.frame_end:
                        frames.add(int(round(kp.co.x)))
    return sorted(frames)


def clear_jnm_reparent_constraints(obj, subtarget=""):
    if subtarget and obj and obj.type == 'ARMATURE' and obj.pose and subtarget in obj.pose.bones:
        con_list = obj.pose.bones[subtarget].constraints
    else:
        con_list = obj.constraints
    for c in list(con_list):
        if c.name.startswith(REPARENT_CON_PREFIX):
            con_list.remove(c)


def apply_reparent_axis_settings(con, wm):
    """Apply Maya Parent Constraint Translate/Rotate/Scale + X/Y/Z axis checkboxes to a CHILD_OF constraint."""
    if not con or con.type != 'CHILD_OF':
        return
    use_loc = getattr(wm, "jnm_reparent_use_loc", True)
    use_rot = getattr(wm, "jnm_reparent_use_rot", True)
    use_scale = getattr(wm, "jnm_reparent_use_scale", False)

    lx, ly, lz = getattr(wm, "jnm_reparent_loc_axes", (True, True, True))
    rx, ry, rz = getattr(wm, "jnm_reparent_rot_axes", (True, True, True))
    sx, sy, sz = getattr(wm, "jnm_reparent_scale_axes", (True, True, True))

    con.use_location_x = bool(use_loc and lx)
    con.use_location_y = bool(use_loc and ly)
    con.use_location_z = bool(use_loc and lz)

    con.use_rotation_x = bool(use_rot and rx)
    con.use_rotation_y = bool(use_rot and ry)
    con.use_rotation_z = bool(use_rot and rz)

    con.use_scale_x = bool(use_scale and sx)
    con.use_scale_y = bool(use_scale and sy)
    con.use_scale_z = bool(use_scale and sz)


def update_live_reparent_axes(self, context):
    """Live-update any active JNM_ReParent_ CHILD_OF constraints on the selected controls when user toggles X/Y/Z or Loc/Rot/Scale!"""
    targets = []
    if context.mode == 'POSE' and context.selected_pose_bones:
        for pb in context.selected_pose_bones:
            targets.extend(pb.constraints)
    else:
        for obj in (context.selected_objects or ([context.active_object] if context.active_object else [])):
            if obj:
                targets.extend(obj.constraints)

    # If no selected object has a JNM_ReParent_ constraint, update all active JNM_ReParent_ constraints in the scene
    jnm_cons = [c for c in targets if c.name.startswith(REPARENT_CON_PREFIX) and c.type == 'CHILD_OF']
    if not jnm_cons:
        for obj in bpy.data.objects:
            for c in obj.constraints:
                if c.name.startswith(REPARENT_CON_PREFIX) and c.type == 'CHILD_OF':
                    jnm_cons.append(c)
            if obj.type == 'ARMATURE' and obj.pose:
                for pb in obj.pose.bones:
                    for c in pb.constraints:
                        if c.name.startswith(REPARENT_CON_PREFIX) and c.type == 'CHILD_OF':
                            jnm_cons.append(c)

    for con in jnm_cons:
        apply_reparent_axis_settings(con, self)

    if context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


class JNM_OT_reparent_space_switch(Operator):
    """JNM SpaceSwitch & Dynamic Parent Constraint:
    - LAST_SELECTED: Constrains selected child control(s) to the active (last selected) parent control!
      * Keep Offset ON = Maintains current world distance/rotation offset
      * Keep Offset OFF = Snaps child directly onto the parent's pivot!
      * You can STILL move/rotate the child freely on top of the parent!
    - WORLD: Pins/Bakes selected control(s) to a World-Space Locator and selects the locator for world-curve editing!
    - AIM_OVERLAP: Creates a World Aim Locator in front of selected control(s) for head/tail/weapon look-at & overlap!"""
    bl_idname = "jnm_anim.reparent_space_switch"
    bl_label = "JNM SpaceSwitch (Parent / World / Aim)"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="SpaceSwitch Mode",
        items=[
            ('WORLD', "To World Locator", "Pin/Bake selected controls to World-Space Locators"),
            ('LAST_SELECTED', "To Last Selected (Parent Switch)", "Parent-constrain selected controls to the active (last selected) control"),
            ('AIM_OVERLAP', "Aim / Overlap Locator", "Create a World Aim target locator in front of selected controls"),
        ],
        default='LAST_SELECTED',
    )
    aim_distance: FloatProperty(
        name="Aim Distance",
        default=0.8,
        min=0.1,
        max=10.0,
    )

    def execute(self, context):
        scene = context.scene
        orig_frame = scene.frame_current
        wm = context.window_manager
        use_ones = getattr(wm, "jnm_reparent_bake_ones", True)
        keep_offset = getattr(wm, "jnm_reparent_keep_offset", True)
        transfer_motion = getattr(wm, "jnm_reparent_transfer_motion", False)

        # Gather selected entities as list of (Object, subtarget_bone_name)
        entities = []
        active_entity = None

        if context.mode == 'POSE' and context.selected_pose_bones:
            active_pb = context.active_pose_bone
            for pb in context.selected_pose_bones:
                arm_obj = pb.id_data
                ent = (arm_obj, pb.name)
                if pb == active_pb:
                    active_entity = ent
                else:
                    entities.append(ent)
            if active_entity and self.mode != 'LAST_SELECTED':
                entities.append(active_entity)
        else:
            active_obj = context.active_object
            for obj in (context.selected_objects or []):
                ent = (obj, "")
                if obj == active_obj:
                    active_entity = ent
                else:
                    entities.append(ent)
            if active_entity and self.mode != 'LAST_SELECTED':
                entities.append(active_entity)

        if self.mode == 'LAST_SELECTED':
            if not active_entity or not entities:
                self.report({'WARNING'}, "Select 1 or more Child controls first, then Shift+Click the Parent control LAST!")
                return {'CANCELLED'}
        else:
            if not entities:
                self.report({'WARNING'}, "Select at least 1 rig control or object first.")
                return {'CANCELLED'}

        # =====================================================================
        # MODE 1: PARENT TO LAST SELECTED (Direct CHILD_OF Constraint!)
        # Works just like Maya's Parent Constraint (Maintain Offset ON/OFF)
        # AND lets you move both the Parent AND the Child freely!
        # =====================================================================
        if self.mode == 'LAST_SELECTED':
            p_obj, p_sub = active_entity
            scene.frame_set(orig_frame)
            context.view_layer.update()
            p_world_now = get_entity_world_matrix(p_obj, p_sub)

            # Check if the child or parent already has multi-frame animation we need to preserve
            all_existing_keys = set(get_entity_key_frames(context, p_obj, p_sub))
            for c_obj, c_sub in entities:
                all_existing_keys.update(get_entity_key_frames(context, c_obj, c_sub))

            has_multi_frame_anim = len(all_existing_keys) >= 2 and transfer_motion

            # If transferring existing multi-frame animation, sample child world matrices first
            if has_multi_frame_anim:
                sample_frames = (
                    list(range(scene.frame_start, scene.frame_end + 1))
                    if use_ones else sorted(all_existing_keys | {orig_frame})
                )
                sampled_child_world = {idx: {} for idx in range(len(entities))}
                for f in sample_frames:
                    scene.frame_set(f)
                    context.view_layer.update()
                    for idx, (c_obj, c_sub) in enumerate(entities):
                        sampled_child_world[idx][f] = get_entity_world_matrix(c_obj, c_sub)
                scene.frame_set(orig_frame)
                context.view_layer.update()

            for idx, (c_obj, c_sub) in enumerate(entities):
                c_world_now = get_entity_world_matrix(c_obj, c_sub)

                # Clear any previous JNM ReParent constraint on this child
                clear_jnm_reparent_constraints(c_obj, c_sub)

                # If Keep Offset is OFF: snap the child directly to the Parent's world transform!
                if not keep_offset:
                    set_entity_world_matrix(c_obj, p_world_now, subtarget=c_sub, keyframe=False, frame=orig_frame)
                    context.view_layer.update()

                # Add CHILD_OF constraint so child follows parent AND remains directly movable!
                con_list = c_obj.pose.bones[c_sub].constraints if c_sub else c_obj.constraints
                con = con_list.new(type='CHILD_OF')
                con.name = f"{REPARENT_CON_PREFIX}Parent"
                con.target = p_obj
                if p_sub:
                    con.subtarget = p_sub

                # Set inverse_matrix to parent's current world inverse:
                # - If Keep Offset was ON, child is at c_world_now, so p_world_now @ p_world_now^-1 @ c_world_now = c_world_now (exact offset kept!)
                # - If Keep Offset was OFF, child was snapped to p_world_now, so it stays snapped at parent pivot!
                con.inverse_matrix = p_world_now.inverted_safe()
                apply_reparent_axis_settings(con, wm)
                context.view_layer.update()

                # If Keep Anim (transfer_motion) is ON and there were existing keys across timeline,
                # update the child's keys in its new parent-relative space so world motion stays identical!
                if has_multi_frame_anim and keep_offset:
                    for f in sample_frames:
                        scene.frame_set(f)
                        context.view_layer.update()
                        set_entity_world_matrix(c_obj, sampled_child_world[idx][f], subtarget=c_sub, keyframe=True, frame=f)

            scene.frame_set(orig_frame)
            context.view_layer.update()
            offset_lbl = "Keep Offset: ON" if keep_offset else "Keep Offset: OFF (Snapped to Parent)"
            p_label = p_sub if p_sub else p_obj.name
            self.report({'INFO'}, f"Parented {len(entities)} control(s) to '{p_label}' [{offset_lbl}] — Move parent or child freely!")
            return {'FINISHED'}

        # =====================================================================
        # MODE 2 & 3: PIN TO WORLD LOCATOR / CREATE AIM OVERLAP LOCATOR
        # =====================================================================
        col = get_or_create_reparent_collection(context)

        scene.frame_set(orig_frame)
        context.view_layer.update()
        initial_child_mats = {
            idx: get_entity_world_matrix(obj, sub)
            for idx, (obj, sub) in enumerate(entities)
        }

        all_existing_keys = set()
        for obj, sub in entities:
            all_existing_keys.update(get_entity_key_frames(context, obj, sub))

        if not transfer_motion or len(all_existing_keys) < 2:
            # Pin stationary at current frame!
            sample_frames = [orig_frame]
        elif use_ones:
            sample_frames = list(range(scene.frame_start, scene.frame_end + 1))
        else:
            sample_frames = sorted(all_existing_keys | {orig_frame})

        sampled_matrices = {idx: {} for idx in range(len(entities))}
        for f in sample_frames:
            scene.frame_set(f)
            context.view_layer.update()
            for idx, (obj, sub) in enumerate(entities):
                mat = get_entity_world_matrix(obj, sub) if transfer_motion else initial_child_mats[idx]
                if self.mode == 'AIM_OVERLAP':
                    offset_vec = Vector((0.0, self.aim_distance, 0.0))
                    aim_pos = mat @ offset_vec
                    sampled_matrices[idx][f] = Matrix.Translation(aim_pos)
                else:
                    sampled_matrices[idx][f] = mat.copy()

        created_locators = []
        for idx, (obj, sub) in enumerate(entities):
            ctrl_label = sub if sub else obj.name
            loc_name = f"LOC_{self.mode}_{ctrl_label}"
            # Remove old locator with same name if re-running
            old_loc = bpy.data.objects.get(loc_name)
            if old_loc:
                bpy.data.objects.remove(old_loc, do_unlink=True)

            loc = bpy.data.objects.new(loc_name, None)
            loc.empty_display_type = 'SPHERE' if self.mode == 'AIM_OVERLAP' else 'ARROWS'
            loc.empty_display_size = 0.35
            loc.show_in_front = True
            col.objects.link(loc)

            loc["jnm_reparent_target_obj"] = obj.name
            loc["jnm_reparent_target_bone"] = sub
            loc["jnm_reparent_mode"] = self.mode
            created_locators.append((loc, obj, sub))

        for f in sample_frames:
            scene.frame_set(f)
            for idx, (loc, obj, sub) in enumerate(created_locators):
                loc.matrix_world = sampled_matrices[idx][f]
                if len(sample_frames) > 1:
                    loc.keyframe_insert(data_path="location", frame=f)
                    if self.mode != 'AIM_OVERLAP':
                        loc.keyframe_insert(data_path="rotation_euler", frame=f)

        for loc, obj, sub in created_locators:
            clear_jnm_reparent_constraints(obj, sub)
            con_list = obj.pose.bones[sub].constraints if sub else obj.constraints
            if self.mode == 'AIM_OVERLAP':
                con = con_list.new(type='DAMPED_TRACK')
                con.name = f"{REPARENT_CON_PREFIX}Aim"
                con.target = loc
                con.track_axis = 'TRACK_Y'
            else:
                con = con_list.new(type='CHILD_OF')
                con.name = f"{REPARENT_CON_PREFIX}World"
                con.target = loc
                con.inverse_matrix = loc.matrix_world.inverted_safe()
                apply_reparent_axis_settings(con, wm)

        scene.frame_set(orig_frame)
        context.view_layer.update()
        self.report({'INFO'}, f"JNM SpaceSwitch [{self.mode}]: Created {len(created_locators)} World/Aim Locator(s)!")
        return {'FINISHED'}


class JNM_OT_reparent_bake_back(Operator):
    """JNM SpaceSwitch Bake & Remove Constraints / Locators:
    Bakes the final World-Space animation from all JNM Space Constraints & Locators back onto your
    original Controls and cleanly removes all temporary constraints and locators!"""
    bl_idname = "jnm_anim.reparent_bake_back"
    bl_label = "Bake to Rig & Remove Parent/Locators"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        orig_frame = scene.frame_current
        wm = context.window_manager
        use_ones = getattr(wm, "jnm_reparent_bake_ones", True)

        # Find all objects and pose bones that have a JNM_ReParent_ constraint!
        targets = []
        for obj in bpy.data.objects:
            if any(c.name.startswith(REPARENT_CON_PREFIX) for c in obj.constraints):
                targets.append((obj, ""))
            if obj.type == 'ARMATURE' and obj.pose:
                for pb in obj.pose.bones:
                    if any(c.name.startswith(REPARENT_CON_PREFIX) for c in pb.constraints):
                        targets.append((obj, pb.name))

        col = bpy.data.collections.get(REPARENT_COL_NAME)
        locators = [o for o in (col.objects if col else bpy.data.objects) if o and "jnm_reparent_target_obj" in o]

        if not targets and not locators:
            self.report({'WARNING'}, "No active JNM SpaceSwitch Constraints or Locators found in the scene.")
            return {'CANCELLED'}

        if use_ones:
            sample_frames = list(range(scene.frame_start, scene.frame_end + 1))
        else:
            all_f = {scene.frame_start, scene.frame_end, orig_frame}
            for t_obj, sub in targets:
                all_f.update(get_entity_key_frames(context, t_obj, sub))
                con_list = t_obj.pose.bones[sub].constraints if sub else t_obj.constraints
                for c in con_list:
                    if c.name.startswith(REPARENT_CON_PREFIX) and getattr(c, "target", None):
                        all_f.update(get_entity_key_frames(context, c.target, getattr(c, "subtarget", "")))
            for loc in locators:
                all_f.update(get_entity_key_frames(context, loc, ""))
            sample_frames = sorted(all_f)

        # Sample visual world matrices while constraints are still active
        baked_mats = {idx: {} for idx in range(len(targets))}
        for f in sample_frames:
            scene.frame_set(f)
            context.view_layer.update()
            for idx, (t_obj, sub) in enumerate(targets):
                baked_mats[idx][f] = get_entity_world_matrix(t_obj, sub)

        # Remove JNM ReParent constraints and delete temporary locators
        for t_obj, sub in targets:
            clear_jnm_reparent_constraints(t_obj, sub)

        for loc in locators:
            bpy.data.objects.remove(loc, do_unlink=True)

        if col and len(col.objects) == 0:
            bpy.data.collections.remove(col)

        # Write baked world matrices back onto the controls and keyframe them!
        for f in sample_frames:
            scene.frame_set(f)
            context.view_layer.update()
            for idx, (t_obj, sub) in enumerate(targets):
                set_entity_world_matrix(t_obj, baked_mats[idx][f], subtarget=sub, keyframe=True, frame=f)

        try:
            bpy.ops.jnm_anim.euler_filter()
        except Exception:
            pass

        scene.frame_set(orig_frame)
        context.view_layer.update()
        self.report({'INFO'}, f"JNM SpaceSwitch: Baked animation onto {len(targets)} control(s) and removed temporary constraints/locators!")
        return {'FINISHED'}


# =============================================================================
# LOSSLESS ROTATION ORDER SWITCHER & AUTO-GIMBAL DETECTOR (JNM Gimbal Fixer)
# =============================================================================

EULER_ORDERS = ('XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX')


def find_least_gimbal_euler_order(matrices):
    """Pick the Euler order whose middle axis stays furthest away from +/- 90° Gimbal Lock."""
    best_order = 'XYZ'
    best_score = 999.0
    axis_idx_map = {'X': 0, 'Y': 1, 'Z': 2}

    for order in EULER_ORDERS:
        mid_axis = axis_idx_map[order[1]]
        max_mid_angle = 0.0
        prev_eul = None
        for mat in matrices:
            eul = mat.to_euler(order, prev_eul) if prev_eul else mat.to_euler(order)
            prev_eul = eul
            mid_val = abs(eul[mid_axis])
            gimbal_proximity = abs(math.sin(mid_val))
            if gimbal_proximity > max_mid_angle:
                max_mid_angle = gimbal_proximity
        if max_mid_angle < best_score:
            best_score = max_mid_angle
            best_order = order

    return best_order, round((1.0 - best_score) * 90.0, 1)


class JNM_OT_change_rotation_order_preserve_anim(Operator):
    """JNM Gimbal Fixer:
    Changes the Rotation Order (XYZ, ZXY, YZX, XZY, YXZ, ZYX, Quaternion, or AUTO-BEST) on selected
    controls and automatically re-calculates and re-keys every keyframe so your 3D poses never change!"""
    bl_idname = "jnm_anim.change_rotation_order_preserve_anim"
    bl_label = "Convert Rotation Order (Preserve Animation)"
    bl_options = {'REGISTER', 'UNDO'}

    target_order: EnumProperty(
        name="New Rotation Order",
        items=[
            ('AUTO_BEST', "Auto-Detect Best (Least Gimbal Lock!)", "Analyzes the animation and picks the Euler order furthest from 90° middle-axis Gimbal Lock"),
            ('XYZ', "XYZ Euler", ""),
            ('ZXY', "ZXY Euler (Great for Hips/Chests)", ""),
            ('YZX', "YZX Euler (Great for Limbs/Shoulders)", ""),
            ('XZY', "XZY Euler", ""),
            ('YXZ', "YXZ Euler (Great for Heads/Cameras)", ""),
            ('ZYX', "ZYX Euler", ""),
            ('QUATERNION', "Quaternion (WXYZ - Zero Gimbal)", ""),
        ],
        default='AUTO_BEST',
    )

    def execute(self, context):
        scene = context.scene
        orig_frame = scene.frame_current

        entities = []
        if context.mode == 'POSE' and context.selected_pose_bones:
            for pb in context.selected_pose_bones:
                entities.append((pb.id_data, pb.name, pb))
        elif context.active_object:
            for obj in (context.selected_objects or [context.active_object]):
                entities.append((obj, "", obj))

        if not entities:
            self.report({'WARNING'}, "Select at least 1 rig control or object.")
            return {'CANCELLED'}

        report_msgs = []
        for arm_obj, sub_name, target_struct in entities:
            key_frames = get_entity_key_frames(context, arm_obj, sub_name)
            if not key_frames:
                key_frames = [orig_frame]

            local_rot_mats = {}
            for f in key_frames:
                scene.frame_set(f)
                context.view_layer.update()
                if sub_name:
                    local_rot_mats[f] = target_struct.matrix_basis.to_3x3().normalized()
                else:
                    local_rot_mats[f] = target_struct.matrix_local.to_3x3().normalized()

            chosen_order = self.target_order
            clearance_deg = 0.0
            if chosen_order == 'AUTO_BEST':
                chosen_order, clearance_deg = find_least_gimbal_euler_order(list(local_rot_mats.values()))

            target_struct.rotation_mode = chosen_order
            prev_eul = None

            for f in key_frames:
                scene.frame_set(f)
                rot_mat = local_rot_mats[f]
                if chosen_order == 'QUATERNION':
                    q = rot_mat.to_quaternion()
                    target_struct.rotation_quaternion = q
                    target_struct.keyframe_insert(data_path="rotation_quaternion", frame=f)
                else:
                    eul = rot_mat.to_euler(chosen_order, prev_eul) if prev_eul else rot_mat.to_euler(chosen_order)
                    prev_eul = eul
                    target_struct.rotation_euler = eul
                    target_struct.keyframe_insert(data_path="rotation_euler", frame=f)

            lbl = sub_name if sub_name else arm_obj.name
            if self.target_order == 'AUTO_BEST':
                report_msgs.append(f"{lbl} -> {chosen_order} ({clearance_deg}° gimbal margin)")
            else:
                report_msgs.append(f"{lbl} -> {chosen_order}")

        try:
            bpy.ops.jnm_anim.euler_filter()
        except Exception:
            pass

        scene.frame_set(orig_frame)
        self.report({'INFO'}, "Gimbal Rotation Order Converted: " + " | ".join(report_msgs))
        return {'FINISHED'}


classes = (
    JNM_OT_reparent_space_switch,
    JNM_OT_reparent_bake_back,
    JNM_OT_change_rotation_order_preserve_anim,
)


def register():
    bpy.types.WindowManager.jnm_reparent_keep_offset = BoolProperty(
        name="Keep Offset",
        description="Maya Maintain Offset: keeps the child at its current relative distance/angle from the new parent (turn off to snap directly to parent's pivot)",
        default=True,
    )
    bpy.types.WindowManager.jnm_reparent_transfer_motion = BoolProperty(
        name="Transfer Existing Anim",
        description="If ON, transfers the child's existing multi-frame animation into the new parent space. If OFF, locks the child strictly to the Parent from the current frame!",
        default=False,
    )
    bpy.types.WindowManager.jnm_reparent_bake_ones = BoolProperty(
        name="Bake on 1s",
        description="Bake every frame (1s) when baking back to rig (turn off to bake only existing keyframes)",
        default=False,
    )
    bpy.types.WindowManager.jnm_reparent_use_loc = BoolProperty(
        name="Translate",
        description="Constrain Translation (Move) channels",
        default=True,
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_reparent_loc_axes = bpy.props.BoolVectorProperty(
        name="Translate Axes",
        description="Constrain Translate X, Y, Z axes individually",
        size=3,
        default=(True, True, True),
        subtype='XYZ',
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_reparent_use_rot = BoolProperty(
        name="Rotate",
        description="Constrain Rotation channels",
        default=True,
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_reparent_rot_axes = bpy.props.BoolVectorProperty(
        name="Rotate Axes",
        description="Constrain Rotate X, Y, Z axes individually",
        size=3,
        default=(True, True, True),
        subtype='XYZ',
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_reparent_use_scale = BoolProperty(
        name="Scale",
        description="Constrain Scale channels",
        default=False,
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_reparent_scale_axes = bpy.props.BoolVectorProperty(
        name="Scale Axes",
        description="Constrain Scale X, Y, Z axes individually",
        size=3,
        default=(True, True, True),
        subtype='XYZ',
        update=update_live_reparent_axes,
    )
    bpy.types.WindowManager.jnm_gimbal_target_order = EnumProperty(
        name="Rotation Order",
        items=[
            ('AUTO_BEST', "Auto-Best (Least Gimbal Lock)", "Automatically detect and convert to the Euler order with least Gimbal Lock"),
            ('XYZ', "XYZ Euler", ""),
            ('ZXY', "ZXY Euler (Hips / Spine)", ""),
            ('YZX', "YZX Euler (Arms / Legs)", ""),
            ('YXZ', "YXZ Euler (Head / Cam)", ""),
            ('XZY', "XZY Euler", ""),
            ('ZYX', "ZYX Euler", ""),
            ('QUATERNION', "Quaternion", ""),
        ],
        default='AUTO_BEST',
    )
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for prop in (
        "jnm_reparent_keep_offset",
        "jnm_reparent_transfer_motion",
        "jnm_reparent_bake_ones",
        "jnm_reparent_use_loc",
        "jnm_reparent_loc_axes",
        "jnm_reparent_use_rot",
        "jnm_reparent_rot_axes",
        "jnm_reparent_use_scale",
        "jnm_reparent_scale_axes",
        "jnm_gimbal_target_order",
    ):
        if hasattr(bpy.types.WindowManager, prop):
            delattr(bpy.types.WindowManager, prop)

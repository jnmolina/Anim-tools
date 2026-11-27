# ##### BEGIN GPL LICENSE BLOCK #####
#
#  Maya W / E / R + X / Y / Z Gizmodal Operators for Blender (3.3 - 5.3+)
#  Adapted from Mat Brady's Gizmodal-Ops for Maya W (Move), E (Rotate), R (Scale), Q (Select)
#
#  How it works:
#  - Press W: Activates Move Gizmo.
#      * Within the time window, press X, Y, or Z (or Shift+X/Y/Z for plane constraint)
#        to immediately enter constrained modal translation!
#      * Or hold W + drag mouse to immediately translate in view space!
#      * In Edit Mesh mode, W -> W triggers Vertex Slide.
#  - Press E: Activates Rotate Gizmo.
#      * Within the time window, press X, Y, or Z to immediately rotate around that axis!
#      * Press E -> E for Trackball rotation!
#      * Or hold E + drag mouse for immediate view-axis rotation!
#  - Press R: Activates Scale Gizmo.
#      * Within the time window, press X, Y, or Z (or Shift+X/Y/Z) to scale along that axis!
#      * Or hold R + drag mouse for immediate uniform scale!
#  - Press Q: Activates Box Select tool (Maya Q).
#
# ##### END GPL LICENSE BLOCK #####

import time
import bpy
from bpy.types import Operator


class JNM_OT_gizmodal_base(Operator):
    """Base Maya + Gizmodal operator"""
    bl_idname = "jnm_anim.gizmodal_base"
    bl_label = "JNM Maya Gizmodal Base"
    bl_options = {'REGISTER', 'UNDO'}

    trigger_key = "W"

    def _init_settings(self, context):
        wm = context.window_manager
        self.mouse_pixel_error = 4
        self.time_window = getattr(wm, "jnm_gizmodal_time_window", 1.75)

        self.other_keys_2D = {
            "X": {"shift": True, "constraint_axis": (True, False, False)},
            "Y": {"shift": True, "constraint_axis": (False, True, False)},
        }
        self.other_keys_3D = {
            "X": {"shift": True, "constraint_axis": (True, False, False)},
            "Y": {"shift": True, "constraint_axis": (False, True, False)},
            "Z": {"shift": True, "constraint_axis": (False, False, True)},
        }

    def invoke(self, context, event):
        self._init_settings(context)
        self.other_keys = {}
        area_type = getattr(context.area, "ui_type", "") if context.area else ""
        if area_type == "VIEW_3D":
            self.other_keys = self.other_keys_3D
        elif area_type in {"UV", "FCURVES", "DOPESHEET"}:
            self.other_keys = self.other_keys_2D

        self.phase = "KEYPRESS"
        self.start_mouse = (event.mouse_x, event.mouse_y)
        self.start_time = time.time()

        # Activate the visual Gizmo tool in the 3D Viewport
        if area_type == "VIEW_3D":
            context.window_manager.jnm_sketch_mode_active = False
            self._gizmo_function()
        else:
            # In Graph Editor or Dope Sheet, directly invoke modal transform
            self._modal_function("INVOKE_DEFAULT")
            return {'FINISHED'}

        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if self.phase == "KEYPRESS":
            return self._keypress_phase(context, event)

        # Time window expired -> stay in Gizmo mode
        if time.time() - self.start_time >= self.time_window:
            return {'FINISHED'}

        # If user clicks mouse to use the gizmo normally, finish cleanly and pass click through
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return {'PASS_THROUGH', 'FINISHED'}

        # Listen for X / Y / Z (or Shift + X / Y / Z) axis constraint
        if event.type in self.other_keys and event.value == 'PRESS':
            key_cfg = self.other_keys[event.type]
            is_pure = not (event.ctrl or event.shift or event.alt or event.oskey)
            is_shift = event.shift and not (event.ctrl or event.alt or event.oskey)

            if not (is_pure or (is_shift and key_cfg["shift"])):
                return {'PASS_THROUGH'}

            constraint_axis = key_cfg["constraint_axis"]
            if is_shift:
                constraint_axis = tuple(not el for el in constraint_axis)

            # Respect active Transform Orientation from scene
            orient_type = context.scene.transform_orientation_slots[0].type
            self._modal_function(
                "INVOKE_DEFAULT",
                constraint_axis=constraint_axis,
                orient_type=orient_type,
            )
            return {'FINISHED'}

        return self.shortcut_specific_handling(context, event)

    def _keypress_phase(self, context, event):
        if event.type == "MOUSEMOVE":
            dx = abs(event.mouse_x - self.start_mouse[0])
            dy = abs(event.mouse_y - self.start_mouse[1])
            if dx <= self.mouse_pixel_error and dy <= self.mouse_pixel_error:
                return {'PASS_THROUGH'}
            # Held W/E/R + moved mouse -> immediate free modal transform
            self._modal_function("INVOKE_DEFAULT")
            return {'FINISHED'}

        if event.type == self.trigger_key and event.value == "RELEASE":
            self.start_time = time.time()
            self.phase = "TIME_WINDOW"
            return {'PASS_THROUGH'}

        # Any other key release while holding
        if event.value == "RELEASE":
            self.start_time = time.time()
            self.phase = "TIME_WINDOW"
            return {'PASS_THROUGH'}

        return {'PASS_THROUGH'}

    def shortcut_specific_handling(self, context, event):
        # If user switches to another tool or presses another shortcut, finish modal listener
        if event.value == 'PRESS' and event.type not in {'SHIFT', 'LEFT_SHIFT', 'RIGHT_SHIFT', 'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'TIMER'}:
            return {'PASS_THROUGH', 'FINISHED'}
        return {'PASS_THROUGH'}

    def _modal_function(self, *args, **kwargs):
        pass

    def _gizmo_function(self):
        pass


class JNM_OT_gizmodal_move(JNM_OT_gizmodal_base):
    """Maya W: Activate Move Gizmo, press X/Y/Z (or Shift+X/Y/Z) for axis modal move, or hold W + drag"""
    bl_idname = "jnm_anim.gizmodal_move"
    bl_label = "Maya Move (W + X/Y/Z Gizmodal)"
    bl_options = {'REGISTER', 'UNDO'}

    trigger_key = "W"

    def shortcut_specific_handling(self, context, event):
        if event.value == 'PRESS' and event.type == "W" and context.mode == "EDIT_MESH":
            bpy.ops.transform.vert_slide("INVOKE_DEFAULT")
            return {'FINISHED'}
        return super().shortcut_specific_handling(context, event)

    def _modal_function(self, *args, **kwargs):
        bpy.ops.transform.translate(*args, **kwargs)

    def _gizmo_function(self):
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin.move")
        except Exception:
            pass


class JNM_OT_gizmodal_rotate(JNM_OT_gizmodal_base):
    """Maya E: Activate Rotate Gizmo, press X/Y/Z for axis modal rotate, E again for Trackball, or hold E + drag"""
    bl_idname = "jnm_anim.gizmodal_rotate"
    bl_label = "Maya Rotate (E + X/Y/Z Gizmodal)"
    bl_options = {'REGISTER', 'UNDO'}

    trigger_key = "E"

    def shortcut_specific_handling(self, context, event):
        if event.value == 'PRESS' and event.type == "E":
            bpy.ops.transform.trackball("INVOKE_DEFAULT")
            return {'FINISHED'}
        return super().shortcut_specific_handling(context, event)

    def _modal_function(self, *args, **kwargs):
        bpy.ops.transform.rotate(*args, **kwargs)

    def _gizmo_function(self):
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin.rotate")
        except Exception:
            pass


class JNM_OT_gizmodal_scale(JNM_OT_gizmodal_base):
    """Maya R: Activate Scale Gizmo, press X/Y/Z (or Shift+X/Y/Z) for axis modal scale, or hold R + drag"""
    bl_idname = "jnm_anim.gizmodal_scale"
    bl_label = "Maya Scale (R + X/Y/Z Gizmodal)"
    bl_options = {'REGISTER', 'UNDO'}

    trigger_key = "R"

    def _modal_function(self, *args, **kwargs):
        bpy.ops.transform.resize(*args, **kwargs)

    def _gizmo_function(self):
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin.scale")
        except Exception:
            pass


class JNM_OT_gizmodal_select(Operator):
    """Maya Q: Activate Select Box Tool & toggle Orientation on double-press"""
    bl_idname = "jnm_anim.gizmodal_select"
    bl_label = "Maya Select Tool (Q)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            context.window_manager.jnm_sketch_mode_active = False
            bpy.ops.wm.tool_set_by_id(name="builtin.select_box", cycle=True)
        except Exception:
            pass
        return {'FINISHED'}


class JNM_OT_cycle_orientation(Operator):
    """Cycle Transform Orientation between Local, Global, and Gimbal (P2Design & Maya Animator Workflow)"""
    bl_idname = "jnm_anim.cycle_orientation"
    bl_label = "Cycle Orientation (Local / Global / Gimbal)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        slot = context.scene.transform_orientation_slots[0]
        order = ['LOCAL', 'GLOBAL', 'GIMBAL', 'NORMAL', 'VIEW']
        curr = slot.type
        idx = (order.index(curr) + 1) % 3 if curr in order[:3] else 0
        slot.type = order[idx]
        self.report({'INFO'}, f"Transform Orientation: {slot.type.title()}")
        return {'FINISHED'}


class JNM_OT_reset_transforms(Operator):
    """JNM Transform Reset: Alt+W (Move), Alt+E (Rotate), Alt+R (Scale), Alt+Q (All Transforms). Auto-updates keyframe if Auto-Key is on or if a keyframe exists on the current frame!"""
    bl_idname = "jnm_anim.reset_transforms"
    bl_label = "Reset Transform (Alt + W/E/R/Q)"
    bl_options = {'REGISTER', 'UNDO'}

    mode: bpy.props.EnumProperty(
        name="Reset Type",
        items=[
            ('ALL', "All Transforms (Alt+Q)", "Reset Location, Rotation, and Scale"),
            ('LOC', "Location (Alt+W)", "Reset Location to (0, 0, 0)"),
            ('ROT', "Rotation (Alt+E)", "Reset Rotation to (0, 0, 0)"),
            ('SCALE', "Scale (Alt+R)", "Reset Scale to (1, 1, 1)"),
        ],
        default='ALL',
    )

    def execute(self, context):
        scene = context.scene
        frame = scene.frame_current
        auto_key = scene.tool_settings.use_keyframe_insert_auto

        targets = []
        is_pose = (context.mode == 'POSE')
        if is_pose and context.selected_pose_bones:
            targets = list(context.selected_pose_bones)
        elif is_pose and context.active_object and context.active_object.type == 'ARMATURE':
            targets = list(context.active_object.pose.bones)
        else:
            targets = list(context.selected_objects or ([context.active_object] if context.active_object else []))

        if not targets:
            self.report({'WARNING'}, "Nothing selected to reset.")
            return {'CANCELLED'}

        from .fcurve_utils import get_context_fcurves
        fcurves = get_context_fcurves(context)

        def _has_key_at_frame(data_path_substr):
            for fc in fcurves:
                if data_path_substr in fc.data_path:
                    for kp in fc.keyframe_points:
                        if abs(kp.co.x - frame) < 1e-3:
                            return True
            return False

        for t in targets:
            if self.mode in {'ALL', 'LOC'}:
                t.location = (0.0, 0.0, 0.0)
                if auto_key or _has_key_at_frame("location"):
                    try:
                        t.keyframe_insert(data_path="location", frame=frame)
                    except Exception:
                        pass

            if self.mode in {'ALL', 'ROT'}:
                t.rotation_euler = (0.0, 0.0, 0.0)
                t.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                t.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
                rot_path = (
                    "rotation_quaternion" if t.rotation_mode == 'QUATERNION'
                    else ("rotation_axis_angle" if t.rotation_mode == 'AXIS_ANGLE' else "rotation_euler")
                )
                if auto_key or _has_key_at_frame("rotation"):
                    try:
                        t.keyframe_insert(data_path=rot_path, frame=frame)
                    except Exception:
                        pass

            if self.mode in {'ALL', 'SCALE'}:
                t.scale = (1.0, 1.0, 1.0)
                if auto_key or _has_key_at_frame("scale"):
                    try:
                        t.keyframe_insert(data_path="scale", frame=frame)
                    except Exception:
                        pass

        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        labels = {'ALL': "All Transforms", 'LOC': "Location (Move)", 'ROT': "Rotation", 'SCALE': "Scale"}
        self.report({'INFO'}, f"Reset {labels.get(self.mode, self.mode)} on {len(targets)} control(s)")
        return {'FINISHED'}


classes = (
    JNM_OT_gizmodal_move,
    JNM_OT_gizmodal_rotate,
    JNM_OT_gizmodal_scale,
    JNM_OT_gizmodal_select,
    JNM_OT_cycle_orientation,
    JNM_OT_reset_transforms,
)


def register():
    bpy.types.WindowManager.jnm_gizmodal_time_window = bpy.props.FloatProperty(
        name="Gizmodal Axis Window (s)",
        description="Seconds after pressing W / E / R to listen for X / Y / Z axis shortcut",
        default=1.75,
        min=0.3,
        max=5.0,
    )
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.WindowManager, "jnm_gizmodal_time_window"):
        del bpy.types.WindowManager.jnm_gizmodal_time_window

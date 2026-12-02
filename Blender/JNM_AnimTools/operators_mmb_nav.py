# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM Middle-Mouse-Button (MMB) Maya/Blender Hybrid Viewport Navigation
#  - Makes bare MIDDLEMOUSE drag smoothly Tumble / Orbit the 3D view even when
#    Maya Workflow Kit (`allset`) is active (while keeping Alt+LMB / Alt+MMB / Alt+RMB intact!).
#  - Shift + MIDDLEMOUSE = Pan / Track 3D View
#  - Ctrl  + MIDDLEMOUSE = Dolly / Zoom 3D View
#  - Why a dedicated modal operator?
#    Maya Workflow Kit modifies Blender's `View3D Rotate Modal` so MIDDLEMOUSE acts as CONFIRM
#    (for Alt+LMB+MMB chord dolly), and binds `allset.cb_virtual_slider` / `allset.manip_mmb`
#    to bare MIDDLEMOUSE in tool/mode keymaps. This operator uses `allset.keymap.set_overlay`
#    so it cleanly sits in front of those items in Maya Mode, ends cleanly on MIDDLEMOUSE release,
#    respects Rotate Around Selection, and handles Shot Cam safety!
#
# ##### END GPL LICENSE BLOCK #####

import math
import bpy
from bpy.types import Operator
from mathutils import Quaternion, Vector
from bpy_extras.view3d_utils import region_2d_to_location_3d


def _get_selection_pivot(context):
    """Return world-space pivot for Rotate Around Selection (active Pose Bone or Object), or None."""
    if not getattr(context.preferences.inputs, "use_rotate_around_active", False):
        return None
    obj = context.active_object
    if obj is None:
        return None
    if obj.type == 'ARMATURE' and context.mode == 'POSE':
        pbone = context.active_pose_bone
        if pbone is not None:
            return obj.matrix_world @ ((pbone.head + pbone.tail) * 0.5)
        sel_bones = getattr(context, "selected_pose_bones", None) or []
        if sel_bones:
            acc = Vector((0.0, 0.0, 0.0))
            for pb in sel_bones:
                acc += obj.matrix_world @ ((pb.head + pb.tail) * 0.5)
            return acc / len(sel_bones)
    elif context.mode == 'EDIT_MESH' and obj.type == 'MESH':
        return obj.matrix_world.translation.copy()
    if obj.select_get():
        return obj.matrix_world.translation.copy()
    return None


def _is_cursor_jump(region, dx, dy):
    w = getattr(region, "width", 0) or 1000
    h = getattr(region, "height", 0) or 1000
    return abs(dx) > w * 0.45 or abs(dy) > h * 0.45


def _camera_eye_and_rot(rv3d, space):
    """If currently in CAMERA view, compute eye position, view_rotation, and distance."""
    cam = space.camera if space else None
    if cam is None:
        return None
    m = cam.matrix_world.normalized()
    q = m.to_quaternion()
    forward = (q @ Vector((0.0, 0.0, -1.0))).normalized()
    dist = max(rv3d.view_distance, 2.0)
    target = m.translation + forward * dist
    return target, q, dist


class JNM_OT_mmb_tumble(Operator):
    """Tumble / Orbit the 3D Viewport with Middle Mouse Button (works seamlessly alongside Maya Alt+LMB)"""
    bl_idname = "jnm_anim.mmb_tumble"
    bl_label = "MMB Tumble / Rotate View"
    bl_options = {'GRAB_CURSOR', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        return (
            context.area is not None
            and context.area.type == 'VIEW_3D'
            and context.region_data is not None
        )

    def invoke(self, context, event):
        # Never hijack Alt+MMB (Maya Track/Pan) or Shift/Ctrl+MMB!
        if event.alt or event.shift or event.ctrl:
            return {'PASS_THROUGH'}

        rv3d = context.region_data
        space = context.space_data

        # If looking through an unlocked camera (like Shot Cam), smoothly pop into User Perspective
        # so orbiting with MMB never accidentally ruins Shot Cam framing!
        if rv3d.view_perspective == 'CAMERA' and not getattr(space, "lock_camera", False):
            cam_info = _camera_eye_and_rot(rv3d, space)
            rv3d.view_perspective = 'PERSP'
            if cam_info is not None:
                rv3d.view_location, rv3d.view_rotation, rv3d.view_distance = cam_info
        elif rv3d.view_perspective == 'ORTHO' and rv3d.is_orthographic_side_view:
            # Pop out of Front/Side/Top ortho to Perspective on MMB tumble (standard Blender feel)
            if getattr(context.preferences.inputs, "use_auto_perspective", True):
                rv3d.view_perspective = 'PERSP'

        self._last_x = event.mouse_x
        self._last_y = event.mouse_y
        self._rot0 = rv3d.view_rotation.copy()
        self._loc0 = rv3d.view_location.copy()
        self._pivot = _get_selection_pivot(context)

        inputs = context.preferences.inputs
        ui_scale = max(getattr(context.preferences.system, "ui_scale", 1.0) or 1.0, 0.25)
        # Match Blender's native turntable feel (radians per pixel)
        base_sens = getattr(inputs, "view_rotate_sensitivity_turntable", math.radians(0.4))
        self._sens = base_sens / ui_scale

        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        if rv3d is None:
            return {'CANCELLED'}

        if event.type == 'MOUSEMOVE':
            dx = event.mouse_x - self._last_x
            dy = event.mouse_y - self._last_y
            self._last_x = event.mouse_x
            self._last_y = event.mouse_y

            if _is_cursor_jump(context.region, dx, dy):
                return {'RUNNING_MODAL'}

            cur_q = rv3d.view_rotation
            # Turntable orbit: world Z yaw + view-local right pitch
            q_yaw = Quaternion((0.0, 0.0, 1.0), -self._sens * dx)
            q_after_yaw = q_yaw @ cur_q
            right_axis = q_after_yaw @ Vector((1.0, 0.0, 0.0))
            q_pitch = Quaternion(right_axis, self._sens * dy)
            new_q = (q_pitch @ q_after_yaw).normalized()

            if self._pivot is not None:
                # Orbit view_location around the active selection pivot
                delta_q = new_q @ cur_q.inverted()
                rv3d.view_location = self._pivot + delta_q @ (rv3d.view_location - self._pivot)

            rv3d.view_rotation = new_q
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
            return {'FINISHED'}

        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            rv3d.view_rotation = self._rot0
            rv3d.view_location = self._loc0
            context.area.tag_redraw()
            return {'CANCELLED'}

        return {'RUNNING_MODAL'}


class JNM_OT_mmb_pan(Operator):
    """Pan / Track the 3D Viewport with Shift + Middle Mouse Button"""
    bl_idname = "jnm_anim.mmb_pan"
    bl_label = "MMB Pan / Track View"
    bl_options = {'GRAB_CURSOR', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        return (
            context.area is not None
            and context.area.type == 'VIEW_3D'
            and context.region_data is not None
        )

    def invoke(self, context, event):
        if event.alt or event.ctrl:
            return {'PASS_THROUGH'}
        rv3d = context.region_data
        self._last = (event.mouse_region_x, event.mouse_region_y)
        self._loc0 = rv3d.view_location.copy()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        if rv3d is None:
            return {'CANCELLED'}

        if event.type == 'MOUSEMOVE':
            cur = (event.mouse_region_x, event.mouse_region_y)
            dx = cur[0] - self._last[0]
            dy = cur[1] - self._last[1]
            if not _is_cursor_jump(context.region, dx, dy):
                p0 = region_2d_to_location_3d(context.region, rv3d, self._last, rv3d.view_location)
                p1 = region_2d_to_location_3d(context.region, rv3d, cur, rv3d.view_location)
                rv3d.view_location = rv3d.view_location - (p1 - p0)
                context.area.tag_redraw()
            self._last = cur
            return {'RUNNING_MODAL'}

        if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
            return {'FINISHED'}

        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            rv3d.view_location = self._loc0
            context.area.tag_redraw()
            return {'CANCELLED'}

        return {'RUNNING_MODAL'}


class JNM_OT_mmb_dolly(Operator):
    """Dolly / Zoom the 3D Viewport with Ctrl + Middle Mouse Button"""
    bl_idname = "jnm_anim.mmb_dolly"
    bl_label = "MMB Dolly / Zoom View"
    bl_options = {'GRAB_CURSOR', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        return (
            context.area is not None
            and context.area.type == 'VIEW_3D'
            and context.region_data is not None
        )

    def invoke(self, context, event):
        if event.alt or event.shift:
            return {'PASS_THROUGH'}
        rv3d = context.region_data
        self._last_x = event.mouse_x
        self._last_y = event.mouse_y
        self._d0 = max(rv3d.view_distance, 1e-4)
        self._drag = 0.0
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        rv3d = context.region_data
        if rv3d is None:
            return {'CANCELLED'}

        if event.type == 'MOUSEMOVE':
            dx = event.mouse_x - self._last_x
            dy = event.mouse_y - self._last_y
            self._last_x = event.mouse_x
            self._last_y = event.mouse_y
            if not _is_cursor_jump(context.region, dx, dy):
                self._drag += (dx + dy)
                ui_scale = max(getattr(context.preferences.system, "ui_scale", 1.0) or 1.0, 0.25)
                invert = bool(getattr(context.preferences.inputs, "invert_mouse_zoom", False))
                step = self._drag / (150.0 * ui_scale)
                rv3d.view_distance = max(1e-4, self._d0 * (2.0 ** (step if invert else -step)))
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
            return {'FINISHED'}

        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            rv3d.view_distance = self._d0
            context.area.tag_redraw()
            return {'CANCELLED'}

        return {'RUNNING_MODAL'}


# Keymaps where bare MMB / Shift+MMB / Ctrl+MMB should tumble/pan/dolly
# (placed in front of allset's cb_virtual_slider & manip_mmb via set_overlay!)
_MMB_OVERLAY_KEYMAPS = (
    ("3D View Tool: Move", "VIEW_3D"),
    ("3D View Tool: Rotate", "VIEW_3D"),
    ("3D View Tool: Scale", "VIEW_3D"),
    ("3D View Tool: Transform", "VIEW_3D"),
    ("3D View Tool: Tweak", "VIEW_3D"),
    ("3D View Tool: Select Box", "VIEW_3D"),
    ("3D View Tool: Select Lasso", "VIEW_3D"),
    ("3D View Tool: Select Circle", "VIEW_3D"),
    ("Pose", "EMPTY"),
    ("Object Mode", "EMPTY"),
    ("Mesh", "EMPTY"),
    ("3D View", "VIEW_3D"),
)

_MMB_OVERLAY_OWNER = "jnm_mmb_nav"
_fallback_keymaps = []


def _build_overlay_items():
    items = []
    for km_name, space in _MMB_OVERLAY_KEYMAPS:
        items.append((km_name, space, "jnm_anim.mmb_tumble", "MIDDLEMOUSE", "PRESS", {}, {}))
        items.append((km_name, space, "jnm_anim.mmb_pan", "MIDDLEMOUSE", "PRESS", {"shift": True}, {}))
        items.append((km_name, space, "jnm_anim.mmb_dolly", "MIDDLEMOUSE", "PRESS", {"ctrl": True}, {}))
    return items


def _install_allset_mmb_overlay():
    """Register JNM MMB tumble/pan/dolly cleanly in front of Maya Workflow Kit's MMB handlers."""
    try:
        from bl_ext.user_default.allset import keymap as allset_km
        allset_km.set_overlay(_MMB_OVERLAY_OWNER, _build_overlay_items())
    except Exception:
        pass
    return None


def _register_fallback_mmb_keymaps():
    """Also bind MMB navigation in keyconfigs.addon when Maya Mode / allset is inactive."""
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon if wm else None
    if not kc:
        return
    _fallback_keymaps.clear()
    km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
    for op_id, mods in (
        ("jnm_anim.mmb_tumble", {}),
        ("jnm_anim.mmb_pan", {"shift": True}),
        ("jnm_anim.mmb_dolly", {"ctrl": True}),
    ):
        kmi = km.keymap_items.new(op_id, 'MIDDLEMOUSE', 'PRESS', **mods)
        _fallback_keymaps.append((km, kmi))


classes = (
    JNM_OT_mmb_tumble,
    JNM_OT_mmb_pan,
    JNM_OT_mmb_dolly,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    _register_fallback_mmb_keymaps()
    _install_allset_mmb_overlay()
    # Re-apply after extensions finish startup so it always sits cleanly on top of allset
    if not bpy.app.timers.is_registered(_install_allset_mmb_overlay):
        bpy.app.timers.register(_install_allset_mmb_overlay, first_interval=1.2)


def unregister():
    try:
        if bpy.app.timers.is_registered(_install_allset_mmb_overlay):
            bpy.app.timers.unregister(_install_allset_mmb_overlay)
    except Exception:
        pass
    try:
        from bl_ext.user_default.allset import keymap as allset_km
        allset_km.set_overlay(_MMB_OVERLAY_OWNER, [])
    except Exception:
        pass
    for km, kmi in _fallback_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _fallback_keymaps.clear()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

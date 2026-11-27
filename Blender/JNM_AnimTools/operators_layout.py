# ##### BEGIN GPL LICENSE BLOCK #####
#
#  Shot Cam / Nav Cam Switcher, 2-Way Alt+V Layout Toggle & 2D Draw-Over Sketch Tools
#  - Alt + V: Two-way toggle between 3-View [Shot Cam | Nav Cam] + [Graph Editor]
#             and Single 3D View + [Graph Editor]
#  - C: Toggle active 3D Viewport between Shot Cam and Nav Cam
#  - D / Sketch Bar: 2D Draw-Over Grease Pencil / Annotation Sketching over poses
#                    with 2D Keyframes, Blank Frame, Clear Frame, and Onion Skinning!
#
# ##### END GPL LICENSE BLOCK #####

import bpy
from bpy.types import Operator
from bpy.props import EnumProperty


def get_designated_shot_cam(scene):
    """Return the user's designated Shot Camera (scene.jnm_shot_camera), or fallback to scene.camera (excluding JNM_Ref_Cam)."""
    shot_cam = getattr(scene, "jnm_shot_camera", None)
    if shot_cam and shot_cam.type == 'CAMERA' and shot_cam.name != "JNM_Ref_Cam":
        return shot_cam
    if scene.camera and scene.camera.name != "JNM_Ref_Cam":
        return scene.camera
    for obj in scene.objects:
        if obj.type == 'CAMERA' and obj.name != "JNM_Ref_Cam":
            return obj
    return None


def configure_viewport_as_shot_cam(space_3d, scene):
    """Set a 3D Viewport to look through the designated Shot Camera with rig overlays & Ref HUD OFF."""
    if not space_3d or space_3d.type != 'VIEW_3D':
        return
    shot_cam = get_designated_shot_cam(scene)
    if shot_cam:
        scene.camera = shot_cam
        space_3d.use_local_camera = False
        space_3d.camera = shot_cam
        # Ensure Shot Cam never shows Reference background images unless explicitly requested
        if getattr(scene, "jnm_hide_ref_in_shot_cam", True):
            for bg in list(shot_cam.data.background_images):
                if bg.image and bg.image.get("jnm_is_ref_mp", False):
                    bg.show_background_image = False
    if space_3d.region_3d:
        space_3d.region_3d.view_perspective = 'CAMERA'
    space_3d.lock_camera = False  # Prevent accidental Alt+LMB camera moving in Shot Cam!
    if hasattr(space_3d, "overlay"):
        space_3d.overlay.show_overlays = False
    if hasattr(space_3d, "show_gizmo"):
        space_3d.show_gizmo = False


def configure_viewport_as_nav_cam(space_3d):
    """Set a 3D Viewport to free Perspective Navigation with Rig Controls & Gizmos ON (Maya Persp/Nav Cam panel)."""
    if not space_3d or space_3d.type != 'VIEW_3D':
        return
    if space_3d.region_3d:
        space_3d.region_3d.view_perspective = 'PERSP'
    if hasattr(space_3d, "overlay"):
        space_3d.overlay.show_overlays = True
        if hasattr(space_3d.overlay, "show_bones"):
            space_3d.overlay.show_bones = True
        if hasattr(space_3d.overlay, "show_motion_paths"):
            space_3d.overlay.show_motion_paths = True
        if hasattr(space_3d.overlay, "show_annotation"):
            space_3d.overlay.show_annotation = True
    if hasattr(space_3d, "show_gizmo"):
        space_3d.show_gizmo = True


class JNM_OT_switch_shot_nav_cam(Operator):
    """Toggle or set the active 3D Viewport between Shot Cam (Camera View, Overlays Off) and Nav Cam (Perspective View, Rig Controls & Gizmos On) [Hotkey: C]"""
    bl_idname = "jnm_anim.switch_shot_nav_cam"
    bl_label = "Switch Shot Cam / Nav Cam (C)"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="Camera Mode",
        items=[
            ('TOGGLE', "Toggle Shot / Nav Cam (C)", ""),
            ('SHOT', "Shot Cam (Locked Cam, Clean Overlays Off)", ""),
            ('NAV', "Nav Cam (Free Persp, Rig Controls & Gizmos On)", ""),
        ],
        default='TOGGLE',
    )

    def execute(self, context):
        area = context.area
        if not area or area.type != 'VIEW_3D':
            if context.screen:
                area = next((a for a in context.screen.areas if a.type == 'VIEW_3D'), None)
        if not area:
            self.report({'WARNING'}, "No 3D Viewport found in current screen.")
            return {'CANCELLED'}

        space = area.spaces.active
        r3d = space.region_3d
        target = self.mode
        if target == 'TOGGLE':
            is_currently_shot = (r3d and r3d.view_perspective == 'CAMERA' and not space.overlay.show_overlays)
            target = 'NAV' if is_currently_shot else 'SHOT'

        if target == 'SHOT':
            configure_viewport_as_shot_cam(space, context.scene)
            self.report({'INFO'}, "Switched to SHOT CAM (Camera Locked, Overlays Off) — Press C for Nav Cam")
        else:
            configure_viewport_as_nav_cam(space)
            self.report({'INFO'}, "Switched to NAV CAM (Perspective, Rig Controls & Gizmos On) — Press C for Shot Cam")

        area.tag_redraw()
        return {'FINISHED'}


class JNM_OT_setup_dual_cam_graph_layout(Operator):
    """Two-Way Toggle [Hotkey: Alt + V]:
    - If 1 3D View is open: Splits into [Shot Cam (Left) | Nav Cam (Right)] on Top + [Maya Graph Editor] on Bottom.
    - If 2+ 3D Views are open: Closes the secondary 3D View and keeps your active/hovered 3D View full-width above the Graph Editor!"""
    bl_idname = "jnm_anim.setup_dual_cam_graph_layout"
    bl_label = "Toggle Dual-Cam / Single-Cam + Graph Layout (Alt+V)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        screen = context.screen
        if not screen:
            return {'CANCELLED'}

        view3d_areas = [a for a in screen.areas if a.type == 'VIEW_3D']
        graph_areas = [a for a in screen.areas if a.type == 'GRAPH_EDITOR']

        if not view3d_areas:
            self.report({'WARNING'}, "No 3D Viewport found.")
            return {'CANCELLED'}

        # ---------------------------------------------------------------------
        # CASE A: 2 or more 3D Viewports already exist -> COLLAPSE back to 1!
        # ---------------------------------------------------------------------
        if len(view3d_areas) >= 2 and hasattr(context, "temp_override") and hasattr(bpy.ops.screen, "area_close"):
            active_area = context.area if (context.area and context.area.type == 'VIEW_3D') else None
            # Keep whichever 3D viewport the user's cursor is inside (or the rightmost Nav Cam by default)
            sorted_v3d = sorted(view3d_areas, key=lambda a: a.x)
            keep_area = active_area if active_area in view3d_areas else sorted_v3d[-1]
            close_areas = [a for a in view3d_areas if a != keep_area]

            closed_ok = False
            for ca in close_areas:
                try:
                    with context.temp_override(area=ca):
                        bpy.ops.screen.area_close()
                    closed_ok = True
                except Exception:
                    pass

            if closed_ok:
                kept_space = keep_area.spaces.active
                is_shot = (
                    kept_space.region_3d
                    and kept_space.region_3d.view_perspective == 'CAMERA'
                    and not kept_space.overlay.show_overlays
                )
                cam_label = "SHOT CAM" if is_shot else "NAV CAM"
                self.report({'INFO'}, f"Collapsed to Single Viewport ({cam_label}) + Graph Editor — Press C to flip Shot/Nav, Alt+V for Side-by-Side")
                return {'FINISHED'}

        # ---------------------------------------------------------------------
        # CASE B: Only 1 3D Viewport exists -> SPLIT into [Shot Cam | Nav Cam] + [Graph Editor]
        # ---------------------------------------------------------------------
        main_v3d = max(view3d_areas, key=lambda a: a.width * a.height)
        if not graph_areas and hasattr(context, "temp_override"):
            try:
                old_areas = set(screen.areas)
                with context.temp_override(area=main_v3d):
                    bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.38)
                new_areas = [a for a in screen.areas if a not in old_areas]
                if new_areas:
                    bottom_area = min([main_v3d, new_areas[0]], key=lambda a: a.y)
                    top_area = max([main_v3d, new_areas[0]], key=lambda a: a.y)
                    bottom_area.type = 'GRAPH_EDITOR'
                    main_v3d = top_area
                    graph_areas = [bottom_area]
            except Exception:
                pass
        elif not graph_areas:
            dope_areas = [a for a in screen.areas if a.type == 'DOPESHEET_EDITOR' and a.height > 120]
            if dope_areas:
                dope_areas[0].type = 'GRAPH_EDITOR'
                graph_areas = [dope_areas[0]]

        view3d_areas = [a for a in screen.areas if a.type == 'VIEW_3D']

        if len(view3d_areas) == 1 and hasattr(context, "temp_override"):
            try:
                target_v3d = view3d_areas[0]
                with context.temp_override(area=target_v3d):
                    bpy.ops.screen.area_split(direction='VERTICAL', factor=0.45)
                view3d_areas = [a for a in screen.areas if a.type == 'VIEW_3D']
            except Exception:
                pass

        if len(view3d_areas) >= 2:
            sorted_v3d = sorted(view3d_areas, key=lambda a: a.x)
            left_v3d = sorted_v3d[0]
            right_v3d = sorted_v3d[-1]
            configure_viewport_as_shot_cam(left_v3d.spaces.active, context.scene)
            configure_viewport_as_nav_cam(right_v3d.spaces.active)
            left_v3d.tag_redraw()
            right_v3d.tag_redraw()
        elif len(view3d_areas) == 1:
            configure_viewport_as_nav_cam(view3d_areas[0].spaces.active)

        bpy.ops.jnm_anim.setup_maya_graph_editor(frame_range=True)

        self.report({'INFO'}, "Split to Side-by-Side [Shot Cam | Nav Cam] + [Maya Graph Editor] — Press Alt+V again to collapse to Single View")
        return {'FINISHED'}


def ensure_jnm_annotation_layer(context):
    """Ensure the scene has an active 2D Sketch Annotation datablock & layer with Onion Skinning enabled."""
    scene = context.scene
    # Cross-version support: Blender 5.x uses scene.annotation / bpy.data.annotations; Blender 3.x/4.x uses scene.grease_pencil
    ann = getattr(scene, "annotation", None) or getattr(scene, "grease_pencil", None)
    if not ann:
        if hasattr(bpy.data, "annotations"):
            ann = bpy.data.annotations.get("JNM_2D_Sketch") or bpy.data.annotations.new("JNM_2D_Sketch")
            scene.annotation = ann
        elif hasattr(bpy.data, "grease_pencils"):
            ann = bpy.data.grease_pencils.get("JNM_2D_Sketch") or bpy.data.grease_pencils.new("JNM_2D_Sketch")
            scene.grease_pencil = ann

    if not ann:
        return None, None

    layer = None
    if len(ann.layers) > 0:
        if hasattr(ann.layers, "active"):
            layer = ann.layers.active
        elif hasattr(ann.layers, "active_index") and 0 <= ann.layers.active_index < len(ann.layers):
            layer = ann.layers[ann.layers.active_index]
        else:
            layer = ann.layers[0]
    if not layer:
        layer = ann.layers.new("JNM_Pose_Sketch", set_active=True)
        layer.color = (1.0, 0.25, 0.15)  # Animator Red Pencil default
        layer.thickness = 5
        if hasattr(layer, "show_in_front"):
            layer.show_in_front = True
        if hasattr(layer, "use_annotation_onion_skinning"):
            layer.use_annotation_onion_skinning = True
            layer.annotation_onion_before_range = 1
            layer.annotation_onion_after_range = 1
            layer.annotation_onion_before_color = (0.15, 0.8, 0.25)  # Green previous sketch
            layer.annotation_onion_after_color = (0.2, 0.5, 1.0)     # Blue next sketch

    # Make sure annotations are visible even if main overlays are off in Shot Cam!
    if context.screen:
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                sp = area.spaces.active
                if hasattr(sp, "show_region_tool_header"):
                    pass
                if hasattr(sp, "overlay") and hasattr(sp.overlay, "show_annotation"):
                    sp.overlay.show_annotation = True

    return ann, layer


class JNM_OT_sketch_draw_over(Operator):
    """2D Grease Pencil / Annotation Draw-Over Tool (like Maya Grease Pencil / SyncSketch!):
    Works directly in Pose Mode or Object Mode without switching modes!
    - TOGGLE_DRAW: Toggles between Annotate Draw Pen and Pose Move/Select tool (or hold D + LMB anywhere to sketch!)
    - ADD_BLANK_KEY: Inserts a blank 2D keyframe at the current frame (clears previous drawing from holding into this frame)
    - CLEAR_FRAME: Clears the 2D sketch on the current frame
    - TOGGLE_ONION: Toggles Before/After Onion Skinning (Green = prev sketch, Blue = next sketch)
    - TOGGLE_HIDE: Shows/Hides the 2D draw-over layer"""
    bl_idname = "jnm_anim.sketch_draw_over"
    bl_label = "2D Pose Draw-Over (Grease Pencil / Annotate)"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name="Sketch Action",
        items=[
            ('TOGGLE_DRAW', "Toggle Sketch Pen / Pose Tool", "Switch active tool between 2D Annotate Pen and Pose Select/Move"),
            ('ERASER', "Sketch Eraser Tool", "Switch active tool to 2D Annotate Eraser"),
            ('ADD_BLANK_KEY', "Insert Blank 2D Keyframe", "Insert an empty 2D sketch frame at playhead so prior sketch doesn't hold"),
            ('DUPLICATE_KEY', "Duplicate 2D Keyframe", "Copy the active 2D sketch to the current frame so you can draw over it"),
            ('CLEAR_FRAME', "Clear Current 2D Frame", "Delete the 2D sketch on the current frame"),
            ('CLEAR_ALL', "Clear All 2D Sketches", "Remove all 2D sketch frames on the active layer"),
            ('TOGGLE_ONION', "Toggle 2D Onion Skin", "Toggle Ghost / Onion Skinning of previous and next 2D sketches"),
            ('TOGGLE_HIDE', "Show / Hide 2D Sketches", "Toggle visibility of the 2D draw-over layer"),
        ],
        default='TOGGLE_DRAW',
    )

    def execute(self, context):
        scene = context.scene
        curr_frame = scene.frame_current
        ann, layer = ensure_jnm_annotation_layer(context)
        if not layer:
            self.report({'WARNING'}, "Could not initialize 2D Sketch Annotation layer.")
            return {'CANCELLED'}

        if self.action == 'TOGGLE_DRAW':
            wm = context.window_manager
            is_drawing = getattr(wm, "jnm_sketch_mode_active", False)
            try:
                if not is_drawing:
                    bpy.ops.wm.tool_set_by_id(name="builtin.annotate")
                    wm.jnm_sketch_mode_active = True
                    self.report({'INFO'}, "2D SKETCH PEN ACTIVE: Draw directly over the viewport! (Hold Ctrl to Erase, press W/E/R/Q or Sketch button to return to Posing)")
                else:
                    bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
                    wm.jnm_sketch_mode_active = False
                    self.report({'INFO'}, "Exited 2D Sketch Pen -> Returned to Rig Posing (Tip: You can also hold 'D' + Left-Click anytime to quick-sketch!)")
            except Exception as e:
                self.report({'WARNING'}, f"Run from a 3D Viewport to toggle tool: {e}")

        elif self.action == 'ERASER':
            try:
                bpy.ops.wm.tool_set_by_id(name="builtin.annotate_eraser")
                context.window_manager.jnm_sketch_mode_active = True
                self.report({'INFO'}, "2D Sketch Eraser Active (Press W/E/R/Q to return to Posing)")
            except Exception:
                pass

        elif self.action == 'ADD_BLANK_KEY':
            # If a frame already exists at curr_frame, clear it and recreate a blank frame
            existing = next((f for f in layer.frames if f.frame_number == curr_frame), None)
            if existing:
                layer.frames.remove(existing)
            layer.frames.new(curr_frame, active=True)
            self.report({'INFO'}, f"Inserted Blank 2D Sketch Keyframe at frame {curr_frame}")

        elif self.action == 'DUPLICATE_KEY':
            if layer.active_frame and layer.active_frame.frame_number != curr_frame:
                existing = next((f for f in layer.frames if f.frame_number == curr_frame), None)
                if existing:
                    layer.frames.remove(existing)
                layer.frames.copy(layer.active_frame)
                # The copied frame is placed at the end or current; ensure its frame_number is curr_frame
            else:
                existing = next((f for f in layer.frames if f.frame_number == curr_frame), None)
                if not existing:
                    layer.frames.new(curr_frame, active=True)
            self.report({'INFO'}, f"2D Sketch Keyframe ready at frame {curr_frame}")

        elif self.action == 'CLEAR_FRAME':
            target_f = next((f for f in layer.frames if f.frame_number == curr_frame), None) or layer.active_frame
            if target_f:
                f_num = target_f.frame_number
                layer.frames.remove(target_f)
                self.report({'INFO'}, f"Cleared 2D Sketch frame at {f_num}")
            else:
                self.report({'INFO'}, "No 2D Sketch frame to clear.")

        elif self.action == 'CLEAR_ALL':
            for f in list(layer.frames):
                layer.frames.remove(f)
            self.report({'INFO'}, "Cleared all 2D Sketch frames on layer.")

        elif self.action == 'TOGGLE_ONION':
            if hasattr(layer, "use_annotation_onion_skinning"):
                layer.use_annotation_onion_skinning = not layer.use_annotation_onion_skinning
                state = "ON" if layer.use_annotation_onion_skinning else "OFF"
                self.report({'INFO'}, f"2D Sketch Onion Skinning: {state}")

        elif self.action == 'TOGGLE_HIDE':
            if hasattr(layer, "annotation_hide"):
                layer.annotation_hide = not layer.annotation_hide
                state = "HIDDEN" if layer.annotation_hide else "VISIBLE"
                self.report({'INFO'}, f"2D Sketch Layer: {state}")

        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class JNM_OT_jump_to_frame(Operator):
    """Jump playhead directly to a specific frame (e.g. clicking a 2D Sketch Keyframe pill button)"""
    bl_idname = "jnm_anim.jump_to_frame"
    bl_label = "Jump to Frame"
    bl_options = {'REGISTER'}

    frame: bpy.props.IntProperty(name="Frame", default=1)

    def execute(self, context):
        context.scene.frame_set(self.frame)
        return {'FINISHED'}


class JNM_OT_toggle_2d_sketch_timeline(Operator):
    """Switch the bottom Timeline / Dope Sheet to show ONLY your 2D Sketch (Grease Pencil / Annotation) Keyframe Diamonds, or toggle back to normal 3D Rig Timeline!"""
    bl_idname = "jnm_anim.toggle_2d_sketch_timeline"
    bl_label = "Show 2D Sketch Timeline (Separate from 3D Keys)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        screen = context.screen or (context.window_manager.windows[0].screen if context.window_manager.windows else None)
        if not screen:
            return {'CANCELLED'}

        dope_areas = [a for a in screen.areas if a.type == 'DOPESHEET_EDITOR']
        if not dope_areas:
            self.report({'WARNING'}, "No Timeline / Dope Sheet panel open.")
            return {'CANCELLED'}

        # Ensure annotation layer exists so it appears in the Grease Pencil Dope Sheet
        ensure_jnm_annotation_layer(context)

        switched_to_2d = False
        for area in dope_areas:
            sp = area.spaces.active
            if sp.mode != 'GPENCIL':
                sp.mode = 'GPENCIL'
                if hasattr(sp, "dopesheet") and sp.dopesheet:
                    sp.dopesheet.show_gpencil = True
                switched_to_2d = True
            else:
                sp.mode = 'TIMELINE'
                switched_to_2d = False
            area.tag_redraw()

        if switched_to_2d:
            self.report({'INFO'}, "Timeline switched to 2D SKETCH KEYFRAMES (Grease Pencil mode) — Click again to return to 3D Timeline")
        else:
            self.report({'INFO'}, "Timeline switched back to 3D Keyframe Timeline")
        return {'FINISHED'}


classes = (
    JNM_OT_switch_shot_nav_cam,
    JNM_OT_setup_dual_cam_graph_layout,
    JNM_OT_sketch_draw_over,
    JNM_OT_jump_to_frame,
    JNM_OT_toggle_2d_sketch_timeline,
)


def register():
    bpy.types.WindowManager.jnm_sketch_mode_active = bpy.props.BoolProperty(
        name="2D Sketch Pen Active",
        default=False,
    )
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.WindowManager, "jnm_sketch_mode_active"):
        del bpy.types.WindowManager.jnm_sketch_mode_active

# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM Studio Lighting, Performance Mode Toggle & 1-Click MP4 Playblast / Final Render Suite
#  Designed so animators never have to touch Blender's confusing Render / Shader / Output tabs!
#
#  Features:
#  1. 1-Click Toggle: "⚡ Fast Animation Mode (60 FPS)" vs. "✨ Nice Studio Render Mode":
#     - FAST ANIM MODE:
#       * Viewport Shading = Clean Solid + MatCap / Studio + Cavity (Crisp silhouettes at 60fps!)
#       * Enables Render Simplify (Max Subdivision = 0 in Viewport, 2 in Render) & Frame Dropping
#         so heavy character rigs play back at full real-time framerate!
#     - NICE RENDER MODE:
#       * Viewport Shading = Live EEVEE Rendered with Raytracing, Fast GI, Soft Shadows, and Studio Lights!
#       * Automatically creates the JNM 3-Point Studio Lighting Rig (if none exists yet) so your
#         character immediately looks like a polished studio demo reel shot!
#  2. 1-Click Studio Lighting & Backdrop Presets (Auto-aimed at your Character):
#     - 🎬 Classic Pixar / Studio 3-Point (Warm Key Light + Cool Soft Fill + Crisp Back Rim Light)
#     - 🌅 Golden Hour Sunset (Warm Orange Rim/Key + Deep Sky Blue Fill)
#     - 🌙 Moody Rim / Hero Dramatic (High-Contrast Cool Key + Electric Cyan/Magenta Rim Lights)
#     - ☀️ Clean Daylight Turntable (Bright Even Outdoor Sun + Soft Sky Dome Bounce)
#     - Optional Studio Infinity Backdrop Cyc (curved studio floor so characters cast grounded shadows!)
#     - Live Master Controls: Rotate Entire Light Rig 360°, Key/Fill/Rim Brightness, Backdrop Toggle
#  3. 1-Click MP4 Video Output (Playblast vs. Final Nice Render):
#     - Automatically configures H.264 `.mp4` output into your `shots/renders` folder
#     - `[🎬 1-Click Fast Playblast (.mp4)]`: Renders a Maya-style viewport playblast in seconds
#       (automatically hiding rig bones/gizmos during the capture and opening the video player!)
#     - `[✨ 1-Click Final Nice Render (.mp4)]`: Renders the full EEVEE Studio-lit `.mp4` animation
#       and opens the finished video!
#
# ##### END GPL LICENSE BLOCK #####

import os
import math
import datetime
import bpy
from bpy.types import Operator
from bpy.props import EnumProperty, FloatProperty, BoolProperty, StringProperty
from mathutils import Vector, Euler

LIGHT_COL_NAME = "JNM_Studio_Lighting"
LIGHT_ROOT_NAME = "JNM_LightRig_Pivot"
BACKDROP_NAME = "JNM_Studio_Backdrop"

DEFAULT_RENDER_DIR = r"C:\Users\Jose\Projects\animation\Blender\shots\renders"


def ensure_render_output_settings(scene, filename_prefix="JNM_Shot"):
    """Automatically configure Blender's confusing Output Properties to save an H.264 MP4 video!"""
    wm = bpy.context.window_manager
    out_dir = getattr(wm, "jnm_render_output_dir", DEFAULT_RENDER_DIR)
    if not out_dir:
        out_dir = DEFAULT_RENDER_DIR
    os.makedirs(out_dir, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(out_dir, f"{filename_prefix}_{timestamp}.mp4")

    rnd = scene.render
    rnd.filepath = out_path
    rnd.use_file_extension = True

    # Handle Blender 5.0+ media_type vs Blender 3.x/4.x file_format = 'FFMPEG'
    img_settings = rnd.image_settings
    if hasattr(img_settings, "media_type"):
        try:
            img_settings.media_type = 'VIDEO'
        except Exception:
            pass
    try:
        img_settings.file_format = 'FFMPEG'
    except Exception:
        pass

    if hasattr(rnd, "ffmpeg"):
        rnd.ffmpeg.format = 'MPEG4'
        rnd.ffmpeg.codec = 'H264'
        rnd.ffmpeg.constant_rate_factor = 'HIGH'
        rnd.ffmpeg.ffmpeg_preset = 'GOOD'
        rnd.ffmpeg.audio_codec = 'AAC'

    return out_path


def find_character_target_center(scene):
    """Find the center point of the active character rig (or default to (0, 0, 1.0))."""
    for obj in scene.objects:
        if obj.type == 'ARMATURE' and "meta" not in obj.name.lower() and not obj.hide_viewport:
            pos = obj.matrix_world.translation
            return Vector((pos.x, pos.y, max(0.9, pos.z + 0.9)))
    return Vector((0.0, 0.0, 1.0))


def create_or_update_backdrop_cyc(col, show=True, color=(0.14, 0.15, 0.18, 1.0)):
    """Create or update a clean, unselectable Studio Floor / Infinity Backdrop so characters cast grounded shadows!"""
    bd = bpy.data.objects.get(BACKDROP_NAME)
    if not show:
        if bd:
            bd.hide_viewport = True
            bd.hide_render = True
        return None

    if not bd:
        mesh = bpy.data.meshes.new(BACKDROP_NAME)
        # Create a smooth curved studio floor + infinity wall
        verts = []
        faces = []
        width = 14.0
        steps = 16
        # Floor from Y = -6 to Y = +2, curving up to Z = +8 at Y = +6
        profile = []
        for i in range(steps + 1):
            t = i / float(steps)
            if t < 0.5:
                # Flat floor
                u = t / 0.5
                y = -6.0 + u * 7.0
                z = 0.0
            else:
                # Smooth quarter-circle curve up into background wall
                u = (t - 0.5) / 0.5
                ang = u * (math.pi * 0.5)
                radius = 5.0
                y = 1.0 + math.sin(ang) * radius
                z = radius - math.cos(ang) * radius
            profile.append((y, z))

        for y, z in profile:
            verts.append((-width, y, z))
            verts.append((width, y, z))

        for i in range(steps):
            v0 = i * 2
            v1 = v0 + 1
            v2 = v0 + 3
            v3 = v0 + 2
            faces.append((v0, v1, v2, v3))

        mesh.from_pydata(verts, [], faces)
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.update()

        bd = bpy.data.objects.new(BACKDROP_NAME, mesh)
        col.objects.link(bd)

    bd.hide_viewport = False
    bd.hide_render = False
    bd.hide_select = True  # Never accidentally click the floor while animating!

    # Assign clean matte studio material
    mat_name = "JNM_Studio_Backdrop_Mat"
    mat = bpy.data.materials.get(mat_name)
    if not mat:
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
    if mat.node_tree:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = color
            if "Roughness" in bsdf.inputs:
                bsdf.inputs["Roughness"].default_value = 0.85
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = 0.15

    if len(bd.data.materials) == 0:
        bd.data.materials.append(mat)
    else:
        bd.data.materials[0] = mat

    return bd


def build_studio_lighting_preset(context, preset='STUDIO_3PT'):
    """Create or update the JNM 3-Point Studio Lighting Rig & World Environment."""
    scene = context.scene
    wm = context.window_manager

    col = bpy.data.collections.get(LIGHT_COL_NAME)
    if not col:
        col = bpy.data.collections.new(LIGHT_COL_NAME)
        scene.collection.children.link(col)
    col.hide_viewport = False
    col.hide_render = False

    # Hide default point 'Light' if present so it doesn't clash
    def_light = bpy.data.objects.get("Light")
    if def_light and def_light.type == 'LIGHT' and def_light.name not in col.objects:
        def_light.hide_viewport = True
        def_light.hide_render = True

    # Create or get Pivot Empty at character center so user can rotate the entire 3-point rig 360° with 1 slider!
    pivot = bpy.data.objects.get(LIGHT_ROOT_NAME)
    if not pivot:
        pivot = bpy.data.objects.new(LIGHT_ROOT_NAME, None)
        pivot.empty_display_type = 'CIRCLE'
        pivot.empty_display_size = 1.5
        col.objects.link(pivot)
    pivot.location = (0.0, 0.0, 0.0)
    pivot.rotation_euler = (0.0, 0.0, math.radians(getattr(wm, "jnm_light_rig_angle", 0.0)))
    pivot.hide_select = True

    target_pt = find_character_target_center(scene)

    # Preset configurations: (key_color, key_energy, fill_color, fill_energy, rim_color, rim_energy, world_color, world_strength, floor_color)
    presets = {
        'STUDIO_3PT': (
            (1.0, 0.94, 0.88), 380.0,    # Warm Key Light
            (0.72, 0.85, 1.0), 140.0,    # Cool Soft Fill
            (0.95, 0.98, 1.0), 320.0,    # Crisp Back Rim Light
            (0.08, 0.09, 0.12), 0.55,    # Soft Studio Ambient World
            (0.14, 0.15, 0.18, 1.0),     # Slate Studio Cyc Floor
        ),
        'GOLDEN_HOUR': (
            (1.0, 0.68, 0.36), 460.0,    # Golden Sunset Key
            (0.45, 0.62, 0.95), 150.0,   # Skylight Blue Fill
            (1.0, 0.82, 0.50), 380.0,    # Warm Hair/Rim Glow
            (0.16, 0.11, 0.14), 0.65,    # Dusk Ambient
            (0.18, 0.15, 0.14, 1.0),     # Warm Earth Floor
        ),
        'HERO_DRAMATIC': (
            (0.85, 0.92, 1.0), 340.0,    # High-Contrast Cool Key
            (0.25, 0.30, 0.48), 55.0,    # Deep Moody Fill
            (0.20, 0.82, 1.0), 480.0,    # Electric Cyan Hero Rim
            (0.03, 0.04, 0.06), 0.30,    # Dark Cinema Ambient
            (0.06, 0.07, 0.09, 1.0),     # Dark Obsidian Floor
        ),
        'DAYLIGHT_CLEAN': (
            (1.0, 0.98, 0.94), 450.0,    # Bright Outdoor Sun Key
            (0.82, 0.91, 1.0), 220.0,    # Bright Sky Bounce Fill
            (1.0, 1.0, 0.98), 260.0,     # Soft Daylight Rim
            (0.24, 0.30, 0.38), 0.85,    # Bright Sky Dome
            (0.24, 0.25, 0.27, 1.0),     # Light Neutral Studio Floor
        ),
    }

    k_col, k_eng, f_col, f_eng, r_col, r_eng, w_col, w_str, fl_col = presets.get(preset, presets['STUDIO_3PT'])
    mult = getattr(wm, "jnm_light_intensity_mult", 1.0)

    light_specs = [
        ("JNM_Key_Light", k_col, k_eng * mult, (-3.2, -3.4, 3.6), 2.2),
        ("JNM_Fill_Light", f_col, f_eng * mult, (3.6, -2.8, 2.2), 3.2),
        ("JNM_Rim_Light", r_col, r_eng * mult, (0.6, 3.4, 3.4), 1.8),
    ]

    for l_name, l_color, l_energy, l_pos, l_size in light_specs:
        l_obj = bpy.data.objects.get(l_name)
        if not l_obj or l_obj.type != 'LIGHT':
            l_data = bpy.data.lights.get(l_name) or bpy.data.lights.new(name=l_name, type='AREA')
            l_obj = bpy.data.objects.new(name=l_name, object_data=l_data)
            col.objects.link(l_obj)

        l_obj.parent = pivot
        l_obj.location = l_pos
        l_obj.hide_viewport = False
        l_obj.hide_render = False
        l_obj.hide_select = True  # Keep out of the way of bone clicking!

        # Aim light toward character center
        direction = target_pt - Vector(l_pos)
        l_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

        ld = l_obj.data
        ld.type = 'AREA'
        ld.color = l_color
        ld.energy = l_energy
        ld.size = l_size
        if hasattr(ld, "use_shadow"):
            ld.use_shadow = True

    # Configure World ambient fill
    world = scene.world
    if not world:
        world = bpy.data.worlds.new("JNM_Studio_World")
        scene.world = world
    world.use_nodes = True
    if world.node_tree:
        bg_node = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
        if bg_node:
            bg_node.inputs[0].default_value = (w_col[0], w_col[1], w_col[2], 1.0)
            bg_node.inputs[1].default_value = w_str * mult

    # Create or update Studio Backdrop Floor
    show_floor = getattr(wm, "jnm_light_show_backdrop", True)
    create_or_update_backdrop_cyc(col, show=show_floor, color=fl_col)

    # Configure EEVEE for high-quality soft shadows & fast GI
    if hasattr(scene, "eevee"):
        ev = scene.eevee
        if hasattr(ev, "use_shadows"):
            ev.use_shadows = True
        if hasattr(ev, "use_raytracing"):
            ev.use_raytracing = True
        if hasattr(ev, "use_fast_gi"):
            ev.use_fast_gi = True
        if hasattr(ev, "taa_render_samples"):
            ev.taa_render_samples = 64
        if hasattr(ev, "taa_samples"):
            ev.taa_samples = 16


def sync_live_lighting_controls(self, context):
    """Live update when user drags Light Angle, Brightness Multiplier, or Backdrop Floor toggle."""
    wm = context.window_manager
    pivot = bpy.data.objects.get(LIGHT_ROOT_NAME)
    if pivot:
        pivot.rotation_euler = (0.0, 0.0, math.radians(wm.jnm_light_rig_angle))

    preset = getattr(wm, "jnm_active_light_preset", 'STUDIO_3PT')
    build_studio_lighting_preset(context, preset=preset)

    if context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


class JNM_OT_set_performance_render_mode(Operator):
    """1-Click Toggle between:
    - FAST_ANIM: 60 FPS Smooth Animation Mode (Clean Solid + Studio MatCap + Cavity, Render Simplify ON, Frame Drop ON)
    - NICE_RENDER: Live Studio Render Mode (Builds 3-Point Studio Lighting Rig, Soft Shadows, Fast GI, and switches viewports to EEVEE Rendered!)"""
    bl_idname = "jnm_anim.set_performance_render_mode"
    bl_label = "Switch Fast Animation vs. Nice Studio Render Mode"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="Mode",
        items=[
            ('TOGGLE', "Toggle Fast Anim <-> Nice Render", ""),
            ('FAST_ANIM', "⚡ Fast Animation Mode (60 FPS)", "Maximum viewport speed for animating (Solid Studio + Simplify Subdiv)"),
            ('NICE_RENDER', "✨ Nice Studio Render Mode", "Live EEVEE Studio Lighting, Soft Shadows & Raytraced Bounce"),
        ],
        default='TOGGLE',
    )

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager

        target = self.mode
        if target == 'TOGGLE':
            curr = getattr(wm, "jnm_current_perf_mode", 'FAST_ANIM')
            target = 'NICE_RENDER' if curr == 'FAST_ANIM' else 'FAST_ANIM'

        wm.jnm_current_perf_mode = target

        if target == 'FAST_ANIM':
            # 1. Enable Simplify for fast 60fps rig playback
            scene.render.use_simplify = True
            scene.render.simplify_subdivision = 0
            scene.render.simplify_subdivision_render = 2
            scene.sync_mode = 'FRAME_DROP'

            # 2. Switch all 3D Viewports to clean, crisp Solid Studio shading with Cavity highlights
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        sp = area.spaces.active
                        if hasattr(sp, "shading"):
                            sp.shading.type = 'SOLID'
                            sp.shading.light = 'STUDIO'
                            sp.shading.color_type = 'MATERIAL'
                            sp.shading.show_cavity = True
                            sp.shading.cavity_type = 'BOTH'
                            sp.shading.show_shadows = False
                        area.tag_redraw()

            self.report({'INFO'}, "⚡ Switched to FAST ANIMATION MODE (60 FPS Solid Studio + Simplify ON)")

        else:
            # 1. Restore full subdivision quality and build/verify Studio 3-Point Lighting Rig
            scene.render.use_simplify = False
            preset = getattr(wm, "jnm_active_light_preset", 'STUDIO_3PT')
            build_studio_lighting_preset(context, preset=preset)

            # 2. Switch 3D Viewports (except Dedicated Ref Cam) to EEVEE RENDERED shading
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        sp = area.spaces.active
                        if sp.use_local_camera and sp.camera and sp.camera.name == "JNM_Ref_Cam":
                            continue
                        if hasattr(sp, "shading"):
                            sp.shading.type = 'RENDERED'
                            sp.shading.use_scene_lights = True
                            sp.shading.use_scene_world = True
                        area.tag_redraw()

            self.report({'INFO'}, f"✨ Switched to NICE STUDIO RENDER MODE (EEVEE + {preset.replace('_', ' ').title()} Lighting)")

        return {'FINISHED'}


class JNM_OT_apply_lighting_preset(Operator):
    """Apply a 1-Click Studio Lighting & Backdrop Preset (Classic 3-Point, Golden Hour, Dramatic Rim, or Clean Daylight)"""
    bl_idname = "jnm_anim.apply_lighting_preset"
    bl_label = "Apply Studio Lighting Preset"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(
        name="Lighting Preset",
        items=[
            ('STUDIO_3PT', "Classic 3-Point Studio", "Warm Key + Cool Fill + Crisp Rim Light"),
            ('GOLDEN_HOUR', "Golden Hour Sunset", "Warm Sunset Key/Rim + Deep Sky Blue Fill"),
            ('HERO_DRAMATIC', "Dramatic Hero Rim", "High-Contrast Moody Key + Electric Cyan Rim"),
            ('DAYLIGHT_CLEAN', "Clean Daylight", "Bright Even Outdoor Sun + Sky Dome Bounce"),
        ],
        default='STUDIO_3PT',
    )

    def execute(self, context):
        wm = context.window_manager
        wm.jnm_active_light_preset = self.preset
        build_studio_lighting_preset(context, preset=self.preset)
        # Automatically switch into Nice Render view so user immediately sees the new lighting!
        bpy.ops.jnm_anim.set_performance_render_mode(mode='NICE_RENDER')
        return {'FINISHED'}


class JNM_OT_quick_render_video(Operator):
    """1-Click MP4 Video Generator (No confusing Blender Output settings needed!):
    - PLAYBLAST: Instantly records a clean viewport Playblast MP4 (auto-hides rig controls/gizmos) in seconds and opens the video!
    - FINAL_RENDER: Renders your full EEVEE Studio-Lit MP4 animation and opens the video player!
    - STILL_FRAME: Renders a high-res current frame image and opens the Render Viewer!"""
    bl_idname = "jnm_anim.quick_render_video"
    bl_label = "1-Click Playblast / Final Render (.mp4)"
    bl_options = {'REGISTER'}

    render_type: EnumProperty(
        name="Render Type",
        items=[
            ('PLAYBLAST', "🎬 1-Click Fast Playblast (.mp4)", "Maya-style instant viewport playblast to MP4 (auto-hides rig bones!)"),
            ('FINAL_RENDER', "✨ 1-Click Nice Final Render (.mp4)", "Full EEVEE Studio-Lit MP4 video render"),
            ('STILL_FRAME', "📸 Render Current Frame Preview", "Render a single high-quality still frame in the Render Window"),
        ],
        default='PLAYBLAST',
    )

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager

        if self.render_type == 'STILL_FRAME':
            if not bpy.data.collections.get(LIGHT_COL_NAME):
                build_studio_lighting_preset(context, preset=getattr(wm, "jnm_active_light_preset", 'STUDIO_3PT'))
            bpy.ops.render.render('INVOKE_DEFAULT', use_viewport=True)
            self.report({'INFO'}, "Rendering current frame preview...")
            return {'FINISHED'}

        prefix = "Playblast" if self.render_type == 'PLAYBLAST' else "StudioRender"
        out_path = ensure_render_output_settings(scene, filename_prefix=prefix)

        if self.render_type == 'PLAYBLAST':
            # Temporarily hide overlays & gizmos on the active 3D Viewport during playblast, then restore!
            v3d_area = None
            if context.screen:
                # Prefer the Shot Cam viewport if open, else largest 3D viewport
                v3d_list = [
                    a for a in context.screen.areas
                    if a.type == 'VIEW_3D' and not (a.spaces.active.use_local_camera and a.spaces.active.camera and a.spaces.active.camera.name == "JNM_Ref_Cam")
                ]
                shot_v3d = [a for a in v3d_list if a.spaces.active.region_3d and a.spaces.active.region_3d.view_perspective == 'CAMERA']
                v3d_area = shot_v3d[0] if shot_v3d else (v3d_list[0] if v3d_list else None)

            if v3d_area:
                sp = v3d_area.spaces.active
                orig_overlay = sp.overlay.show_overlays
                orig_gizmo = sp.show_gizmo
                orig_hud = getattr(wm, "jnm_ref_nav_hud_enabled", False)
                try:
                    sp.overlay.show_overlays = False
                    sp.show_gizmo = False
                    wm.jnm_ref_nav_hud_enabled = False
                    with context.temp_override(area=v3d_area):
                        bpy.ops.render.opengl(animation=True, view_context=True)
                finally:
                    sp.overlay.show_overlays = orig_overlay
                    sp.show_gizmo = orig_gizmo
                    wm.jnm_ref_nav_hud_enabled = orig_hud
            else:
                bpy.ops.render.opengl(animation=True, view_context=True)

            # Open the newly created MP4 playblast automatically!
            try:
                bpy.ops.render.play_rendered_anim()
            except Exception:
                pass
            if os.path.exists(out_path):
                try:
                    os.startfile(out_path)
                except Exception:
                    pass

            self.report({'INFO'}, f"🎬 Playblast saved & opened: {out_path}")
            return {'FINISHED'}

        elif self.render_type == 'FINAL_RENDER':
            # Ensure studio lighting exists before starting final render
            if not bpy.data.collections.get(LIGHT_COL_NAME):
                build_studio_lighting_preset(context, preset=getattr(wm, "jnm_active_light_preset", 'STUDIO_3PT'))
            bpy.ops.render.render('INVOKE_DEFAULT', animation=True, use_viewport=True)
            self.report({'INFO'}, f"✨ Rendering Final MP4 to: {out_path}")
            return {'FINISHED'}

        return {'FINISHED'}


class JNM_OT_open_renders_folder(Operator):
    """Open your saved MP4 Playblasts & Studio Renders folder in Windows Explorer"""
    bl_idname = "jnm_anim.open_renders_folder"
    bl_label = "Open Renders Folder"
    bl_options = {'REGISTER'}

    def execute(self, context):
        out_dir = getattr(context.window_manager, "jnm_render_output_dir", DEFAULT_RENDER_DIR) or DEFAULT_RENDER_DIR
        os.makedirs(out_dir, exist_ok=True)
        try:
            os.startfile(out_dir)
        except Exception:
            pass
        self.report({'INFO'}, f"Opened folder: {out_dir}")
        return {'FINISHED'}


classes = (
    JNM_OT_set_performance_render_mode,
    JNM_OT_apply_lighting_preset,
    JNM_OT_quick_render_video,
    JNM_OT_open_renders_folder,
)


def register():
    bpy.types.WindowManager.jnm_current_perf_mode = StringProperty(
        name="Current Performance Mode",
        default='FAST_ANIM',
    )
    bpy.types.WindowManager.jnm_active_light_preset = StringProperty(
        name="Active Lighting Preset",
        default='STUDIO_3PT',
    )
    bpy.types.WindowManager.jnm_light_rig_angle = FloatProperty(
        name="Rotate Lights 360°",
        description="Rotate the entire 3-Point Studio Lighting Rig around your character (-180° to +180°)",
        default=0.0,
        min=-180.0,
        max=180.0,
        subtype='ANGLE',
        update=sync_live_lighting_controls,
    )
    bpy.types.WindowManager.jnm_light_intensity_mult = FloatProperty(
        name="Brightness",
        description="Master brightness multiplier for Key, Fill, Rim, and Ambient lights",
        default=1.0,
        min=0.1,
        max=3.0,
        update=sync_live_lighting_controls,
    )
    bpy.types.WindowManager.jnm_light_show_backdrop = BoolProperty(
        name="Studio Floor Backdrop",
        description="Show a curved studio infinity floor under your character to catch grounded shadows",
        default=True,
        update=sync_live_lighting_controls,
    )
    bpy.types.WindowManager.jnm_render_output_dir = StringProperty(
        name="Renders Folder",
        description="Folder where 1-Click MP4 Playblasts and Final Renders are automatically saved",
        default=DEFAULT_RENDER_DIR,
        subtype='DIR_PATH',
    )

    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for prop in (
        "jnm_current_perf_mode",
        "jnm_active_light_preset",
        "jnm_light_rig_angle",
        "jnm_light_intensity_mult",
        "jnm_light_show_backdrop",
        "jnm_render_output_dir",
    ):
        if hasattr(bpy.types.WindowManager, prop):
            delattr(bpy.types.WindowManager, prop)

# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM RefViewer — Video Reference, Screen-Pinned Nav Cam HUD,
#  Dedicated Ref Cam 2-Panel Layout, and .bmk Bookmark Sync Suite!
#
#  Features:
#  1. Screen-Pinned Nav Cam HUD (Stuck to Top-Right / Any X-Y of your Perspective Nav Cam!):
#     - Uses a native Blender 5.3 GPU 2D Screen Overlay (`SpaceView3D.draw_handler_add`)!
#     - You can orbit, pan, and zoom your Perspective Nav Cam freely while the video reference
#       stays 100% locked to the corner (or wherever you drag Pos X / Pos Y & Size)!
#  2. Dedicated Ref Cam + 2-Panel Side-by-Side Layout (`[Ref Cam | Nav Cam]`):
#     - Creates a dedicated `JNM_Ref_Cam` camera far away (`Z = -500m`) with its own locked
#       Video Reference plane and splits your viewport into `[Ref Cam (Left) | Nav Cam (Right)]`
#       using `space.use_local_camera = True` so your Shot Cam is untouched!
#  3. Interactive X / Y Drag Operator (`[Drag Ref Position in Viewport]`):
#     - Lets you click and drag the mouse directly in the viewport to slide the Reference
#       video anywhere on X / Y, or scroll the wheel to resize it!
#  4. Native Reference Bookmarks (`.bmk` Auto-Import, `< Prev` / `Next >` Flip, & Export)
#
# ##### END GPL LICENSE BLOCK #####

import os
import json
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from bpy.types import Operator
from bpy.props import StringProperty, IntProperty, FloatProperty, BoolProperty, EnumProperty

CONFIG_DIR = os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender", "scripts", "JNM_AnimTools_Data")
REF_FOLDERS_JSON = os.path.join(CONFIG_DIR, "ref_folders.json")

DEFAULT_REF_FOLDERS = [
    r"C:\Users\Jose\Projects\animation\ref",
    r"C:\Users\Jose\Projects\animation\Blender\shots",
]

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".png", ".jpg", ".jpeg")
REF_EMPTY_NAME = "JNM_RefMP_3D_Plane"
REF_CAM_NAME = "JNM_Ref_Cam"

_REF_CACHE = []
_GPU_DRAW_HANDLE = None


def ensure_ref_dirs():
    os.makedirs(CONFIG_DIR, exist_ok=True)


def load_ref_folders():
    ensure_ref_dirs()
    if os.path.exists(REF_FOLDERS_JSON):
        try:
            with open(REF_FOLDERS_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return [p for p in data if os.path.isdir(p)]
        except Exception:
            pass
    valid = [p for p in DEFAULT_REF_FOLDERS if os.path.isdir(p)]
    save_ref_folders(valid)
    return valid


def save_ref_folders(folders):
    ensure_ref_dirs()
    try:
        with open(REF_FOLDERS_JSON, "w", encoding="utf-8") as f:
            json.dump(folders, f, indent=2)
    except Exception:
        pass


def scan_reference_clips(force_refresh=False):
    global _REF_CACHE
    if _REF_CACHE and not force_refresh:
        return _REF_CACHE

    folders = load_ref_folders()
    found = []
    seen = set()

    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, _, files in os.walk(folder):
            for fname in sorted(files):
                ext = os.path.splitext(fname)[1].lower()
                if ext not in VIDEO_EXTS:
                    continue
                full_p = os.path.normpath(os.path.join(root, fname))
                if full_p in seen:
                    continue
                seen.add(full_p)
                parent_dir = os.path.basename(root)
                has_bmk = os.path.exists(os.path.splitext(full_p)[0] + ".bmk")
                bmk_tag = " [★ .bmk]" if has_bmk else ""
                is_vid = ext in (".mp4", ".mov", ".mkv", ".avi", ".webm")
                prefix = "🎬" if is_vid else "🖼️"
                label = f"{prefix} {fname} ({parent_dir}){bmk_tag}"
                found.append((full_p, label, full_p))

    def _sort_key(item):
        p, lbl, _ = item
        has_bmk = "[★ .bmk]" in lbl
        is_vid = p.lower().endswith((".mp4", ".mov", ".mkv", ".avi", ".webm"))
        return (0 if has_bmk else (1 if is_vid else 2), lbl)

    found.sort(key=_sort_key)
    if not found:
        found.append(("NONE", "No Reference Media Found (Click Browse or + Folder)", ""))

    _REF_CACHE = found
    return _REF_CACHE


def get_ref_enum_items(self, context):
    return scan_reference_clips(force_refresh=False)


def parse_bmk_file(bmk_path):
    if not os.path.exists(bmk_path):
        return []
    frames = set()
    try:
        with open(bmk_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line.startswith("frames="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    for tok in val.split(","):
                        tok = tok.strip()
                        if tok.lstrip("-").isdigit():
                            frames.add(int(tok))
    except Exception:
        pass
    return sorted(frames)


def write_bmk_file(bmk_path, media_path, frames, current_frame=1):
    frames_str = ",".join(str(int(f)) for f in sorted(set(frames))) + ","
    media_posix = media_path.replace("\\", "/")
    content = (
        "[main]\n"
        f"mediaPath={media_posix}\n"
        f'frames="{frames_str}"\n'
        "ranges=@Invalid()\n"
        f"current={int(current_frame)}\n"
        "start=-1\n"
        "end=-1\n"
    )
    with open(bmk_path, "w", encoding="utf-8") as f:
        f.write(content)


def get_scene_bookmarks(scene):
    raw = getattr(scene, "jnm_ref_bookmarks_csv", "")
    if not raw:
        return []
    res = set()
    for tok in raw.split(","):
        tok = tok.strip()
        if tok.lstrip("-").isdigit():
            res.add(int(tok))
    return sorted(res)


def set_scene_bookmarks(scene, frames, sync_markers=True):
    sorted_f = sorted(set(int(f) for f in frames))
    scene.jnm_ref_bookmarks_csv = ",".join(str(f) for f in sorted_f)

    if sync_markers:
        for m in list(scene.timeline_markers):
            if m.name.startswith("BMK_"):
                scene.timeline_markers.remove(m)
        for f in sorted_f:
            scene.timeline_markers.new(name=f"BMK_{f}", frame=f)


# =============================================================================
# 1. DEDICATED REF CAM & SHOT CAM BACKGROUND HELPERS
# =============================================================================

def get_or_create_dedicated_ref_cam(scene):
    """Create or return the dedicated `JNM_Ref_Cam` object for 2-Panel Ref Cam | Nav Cam layout."""
    cam_obj = bpy.data.objects.get(REF_CAM_NAME)
    if not cam_obj or cam_obj.type != 'CAMERA':
        cam_data = bpy.data.cameras.get(REF_CAM_NAME) or bpy.data.cameras.new(REF_CAM_NAME)
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = 4.0
        cam_data.show_background_images = True
        cam_data.passepartout_alpha = 0.92
        cam_obj = bpy.data.objects.new(REF_CAM_NAME, cam_data)
        scene.collection.objects.link(cam_obj)

    # Place far below the ground floor so the 3D characters never appear inside Ref Cam!
    cam_obj.location = (0.0, 0.0, -500.0)
    cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    cam_obj.hide_select = True
    return cam_obj


def get_camera_bg_slot(cam_obj, create=True):
    if not cam_obj or cam_obj.type != 'CAMERA':
        return None
    cam_data = cam_obj.data
    cam_data.show_background_images = True
    bg = None
    for item in cam_data.background_images:
        if item.image and item.image.get("jnm_is_ref_mp", False):
            bg = item
            break
    if not bg and len(cam_data.background_images) > 0:
        bg = cam_data.background_images[0]
    if not bg and create:
        bg = cam_data.background_images.new()
    return bg


def get_active_ref_image():
    for img in bpy.data.images:
        if img.get("jnm_is_ref_mp", False):
            return img
    return None


# =============================================================================
# 2. SCREEN-PINNED 2D GPU OVERLAY IN NAV CAM (STUCK TO CORNER WHILE NAVIGATING!)
# =============================================================================

def is_shot_camera_object(self, obj):
    return obj and obj.type == 'CAMERA' and obj.name != REF_CAM_NAME


def get_designated_shot_cam(scene):
    shot_cam = getattr(scene, "jnm_shot_camera", None)
    if shot_cam and shot_cam.type == 'CAMERA' and shot_cam.name != REF_CAM_NAME:
        return shot_cam
    if scene.camera and scene.camera.name != REF_CAM_NAME:
        return scene.camera
    for o in scene.objects:
        if o.type == 'CAMERA' and o.name != REF_CAM_NAME:
            return o
    return None


def draw_nav_cam_pinned_ref_hud():
    """
    Draws the loaded Reference Video / Image pinned in 2D Screen Space inside any
    Perspective / Nav Cam 3D Viewport!
    - Never moves when you orbit, pan, or zoom the 3D camera!
    - NEVER draws inside the Dedicated Ref Cam OR inside the designated Shot Cam!
    """
    context = bpy.context
    wm = getattr(context, "window_manager", None)
    scene = getattr(context, "scene", None)
    if not wm or not getattr(wm, "jnm_ref_nav_hud_enabled", False):
        return

    space = getattr(context, "space_data", None)
    region = getattr(context, "region", None)
    if not space or space.type != 'VIEW_3D' or not region:
        return

    r3d = space.region_3d
    if r3d and r3d.view_perspective == 'CAMERA':
        active_view_cam = space.camera if space.use_local_camera else (scene.camera if scene else space.camera)
        # 1. Never double-draw corner PiP inside the Dedicated Ref Cam
        if active_view_cam and active_view_cam.name == REF_CAM_NAME:
            return
        # 2. If 'Hide Ref in Shot Cam' is enabled (Default: True), NEVER draw Ref HUD in Shot Cam!
        if scene and getattr(scene, "jnm_hide_ref_in_shot_cam", True):
            shot_cam = get_designated_shot_cam(scene)
            if not shot_cam or active_view_cam == shot_cam or not space.use_local_camera:
                return

    img = get_active_ref_image()
    if not img or img.size[0] <= 0 or img.size[1] <= 0:
        return

    # Ensure movie frame stays synced with timeline frame via the hidden Ref Cam's image_user
    ref_cam = bpy.data.objects.get(REF_CAM_NAME)
    if ref_cam and ref_cam.type == 'CAMERA' and ref_cam.data.background_images:
        bg = ref_cam.data.background_images[0]
        if bg and bg.image_user:
            # Touch filepath_from_user to force Blender's movie cache to decode current frame
            try:
                _ = img.filepath_from_user(image_user=bg.image_user)
            except Exception:
                pass

    try:
        tex = gpu.texture.from_image(img)
    except Exception:
        return
    if not tex:
        return

    rw, rh = float(region.width), float(region.height)
    aspect = float(img.size[0]) / max(1.0, float(img.size[1]))

    scale = getattr(wm, "jnm_ref_scale", 0.35)
    box_w = rw * scale
    box_h = box_w / aspect
    if box_h > rh * 0.85:
        box_h = rh * 0.85
        box_w = box_h * aspect

    # Map Pos X (-1..+1) and Pos Y (-1..+1) to screen coordinates (so +0.6, +0.6 is Top-Right corner!)
    norm_x = (getattr(wm, "jnm_ref_offset_x", 0.65) + 1.0) * 0.5
    norm_y = (getattr(wm, "jnm_ref_offset_y", 0.65) + 1.0) * 0.5

    # Reserve 45px margin from N-panel / header edges
    margin = 20.0
    usable_w = max(10.0, rw - box_w - margin * 2.0)
    usable_h = max(10.0, rh - box_h - margin * 2.0)

    x0 = margin + norm_x * usable_w
    y0 = margin + norm_y * usable_h
    x1 = x0 + box_w
    y1 = y0 + box_h

    flip_x = getattr(wm, "jnm_ref_flip_x", False)
    u0, u1 = (1.0, 0.0) if flip_x else (0.0, 1.0)
    alpha = getattr(wm, "jnm_ref_opacity", 0.92)

    coords = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    uvs = ((u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0))

    gpu.state.blend_set('ALPHA')
    try:
        # Use sRGB color-managed shader if available in Blender 5.3, fallback to IMAGE_COLOR
        try:
            shader = gpu.shader.from_builtin('IMAGE_COLOR_SCENE_LINEAR_TO_REC709_SRGB')
        except Exception:
            shader = gpu.shader.from_builtin('IMAGE_COLOR')
        batch = batch_for_shader(shader, 'TRI_FAN', {"pos": coords, "texCoord": uvs})
        shader.bind()
        shader.uniform_sampler("image", tex)
        shader.uniform_float("color", (1.0, 1.0, 1.0, alpha))
        batch.draw(shader)
    except Exception:
        pass
    finally:
        gpu.state.blend_set('NONE')


def ensure_gpu_hud_handler():
    global _GPU_DRAW_HANDLE
    if _GPU_DRAW_HANDLE is None:
        _GPU_DRAW_HANDLE = bpy.types.SpaceView3D.draw_handler_add(
            draw_nav_cam_pinned_ref_hud, (), 'WINDOW', 'POST_PIXEL'
        )


def remove_gpu_hud_handler():
    global _GPU_DRAW_HANDLE
    if _GPU_DRAW_HANDLE is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_GPU_DRAW_HANDLE, 'WINDOW')
        except Exception:
            pass
        _GPU_DRAW_HANDLE = None


def sync_ref_live_settings(self, context):
    """Live callback whenever user drags Ref Opacity, Size, Pos X/Y, Flip, Start Frame, Trim Offset, or Hide in Shot Cam!"""
    scene = context.scene
    wm = context.window_manager
    shot_cam = get_designated_shot_cam(scene)
    hide_in_shot = getattr(scene, "jnm_hide_ref_in_shot_cam", True)

    # Ensure JNM_Ref_Cam is hidden from viewport/render in 3D space so its camera wireframe never appears in Shot Cam!
    ref_cam = bpy.data.objects.get(REF_CAM_NAME)
    if ref_cam:
        ref_cam.hide_render = True
        ref_cam.hide_select = True
        # Move far away and scale wireframe to 0 so it can never be seen inside Shot Cam frustum
        ref_cam.location = (0.0, 0.0, -5000.0)
        if hasattr(ref_cam.data, "display_size"):
            ref_cam.data.display_size = 0.001

    # Always remove / hide ref background image on Shot Cam when hide_in_shot is True!
    if shot_cam and shot_cam.type == 'CAMERA':
        for bg in list(shot_cam.data.background_images):
            if bg.image and bg.image.get("jnm_is_ref_mp", False):
                if hide_in_shot:
                    shot_cam.data.background_images.remove(bg)
                else:
                    bg.show_background_image = wm.jnm_ref_nav_hud_enabled
                    bg.alpha = wm.jnm_ref_opacity
                    bg.scale = wm.jnm_ref_scale
                    bg.offset[0] = wm.jnm_ref_offset_x
                    bg.offset[1] = wm.jnm_ref_offset_y
                    bg.use_flip_x = wm.jnm_ref_flip_x

    # Update Dedicated Ref Cam background image
    if ref_cam and ref_cam.type == 'CAMERA':
        bg = get_camera_bg_slot(ref_cam, create=False)
        if bg:
            bg.alpha = 1.0
            bg.scale = 1.0
            bg.offset[0] = 0.0
            bg.offset[1] = 0.0
            bg.use_flip_x = wm.jnm_ref_flip_x
            bg.display_depth = 'FRONT'
            bg.frame_method = 'FIT'
            if bg.image_user:
                bg.image_user.frame_start = wm.jnm_ref_start_frame
                bg.image_user.frame_offset = wm.jnm_ref_video_offset
                bg.image_user.use_auto_refresh = True

    if context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


class JNM_OT_ref_mp_load(Operator):
    """Load the selected Video / Image Reference into:
    - NAV_PINNED_HUD: Stuck to the corner of your Nav Cam (never moves when you orbit/pan, drag X/Y freely!)
    - REF_CAM_SPLIT: Dedicated 2-Panel Layout [Ref Cam (Left) | Nav Cam (Right)]!"""
    bl_idname = "jnm_anim.ref_mp_load"
    bl_label = "Load Video / Image Reference (JNM RefViewer)"
    bl_options = {'REGISTER', 'UNDO'}

    custom_filepath: StringProperty(name="Custom Filepath", default="", options={'SKIP_SAVE'})
    target_mode: EnumProperty(
        name="Display Mode",
        items=[
            ('NAV_PINNED_HUD', "Pin to Nav Cam Corner (HUD)", "Stuck to the corner of your Nav Cam — never moves when you orbit!"),
            ('REF_CAM_SPLIT', "Dedicated Ref Cam (2-Panel Split)", "Creates a dedicated Ref Cam panel alongside your Nav Cam"),
        ],
        default='NAV_PINNED_HUD',
    )

    def execute(self, context):
        wm = context.window_manager
        scene = context.scene
        filepath = self.custom_filepath if self.custom_filepath else getattr(wm, "jnm_selected_ref_path", "")

        if not filepath or filepath == "NONE" or not os.path.exists(filepath):
            self.report({'WARNING'}, "Please select a valid video/image reference or click Browse.")
            return {'CANCELLED'}

        # Clear old tag on previous images
        for old_img in bpy.data.images:
            if "jnm_is_ref_mp" in old_img:
                del old_img["jnm_is_ref_mp"]

        img = bpy.data.images.load(filepath, check_existing=True)
        img["jnm_is_ref_mp"] = True
        frame_dur = getattr(img, "frame_duration", 1) or 1
        is_movie = (img.source == 'MOVIE' or frame_dur > 1)

        # Always attach to Dedicated Ref Cam so its ImageUser drives frame-by-frame movie decoding!
        ref_cam = get_or_create_dedicated_ref_cam(scene)
        bg_ref = get_camera_bg_slot(ref_cam, create=True)
        if bg_ref:
            bg_ref.source = 'IMAGE'
            bg_ref.image = img
            bg_ref.show_background_image = True
            bg_ref.frame_method = 'FIT'
            bg_ref.display_depth = 'FRONT'
            bg_ref.alpha = 1.0
            bg_ref.scale = 1.0
            bg_ref.offset[0] = 0.0
            bg_ref.offset[1] = 0.0
            bg_ref.use_flip_x = wm.jnm_ref_flip_x
            if bg_ref.image_user:
                bg_ref.image_user.use_auto_refresh = True
                bg_ref.image_user.frame_duration = frame_dur if is_movie else 10000
                bg_ref.image_user.frame_start = wm.jnm_ref_start_frame
                bg_ref.image_user.frame_offset = wm.jnm_ref_video_offset

        # Auto-assign designated Shot Cam if not yet set
        if not getattr(scene, "jnm_shot_camera", None):
            shot_c = get_designated_shot_cam(scene)
            if shot_c:
                scene.jnm_shot_camera = shot_c

        # Remove any old ref background image from Shot Cam if Hide in Shot Cam is ON!
        shot_cam = get_designated_shot_cam(scene)
        if shot_cam and getattr(scene, "jnm_hide_ref_in_shot_cam", True):
            for bg in list(shot_cam.data.background_images):
                if bg.image and bg.image.get("jnm_is_ref_mp", False):
                    shot_cam.data.background_images.remove(bg)

        ensure_gpu_hud_handler()

        if self.target_mode == 'NAV_PINNED_HUD':
            wm.jnm_ref_nav_hud_enabled = True
            # Default to clean Top-Right corner if currently centered
            if abs(wm.jnm_ref_offset_x) < 0.05 and abs(wm.jnm_ref_offset_y) < 0.05:
                wm.jnm_ref_scale = 0.35
                wm.jnm_ref_offset_x = 0.75
                wm.jnm_ref_offset_y = 0.75
                wm.jnm_ref_opacity = 0.95

        elif self.target_mode == 'REF_CAM_SPLIT':
            bpy.ops.jnm_anim.ref_mp_toggle_ref_cam_layout()

        # Check for companion .bmk bookmark file!
        bmk_path = os.path.splitext(filepath)[0] + ".bmk"
        bmk_frames = parse_bmk_file(bmk_path)
        if bmk_frames:
            set_scene_bookmarks(scene, bmk_frames, sync_markers=True)

        if is_movie and frame_dur > 1 and getattr(wm, "jnm_ref_auto_range", True):
            scene.frame_start = wm.jnm_ref_start_frame
            scene.frame_end = wm.jnm_ref_start_frame + frame_dur - 1

        sync_ref_live_settings(wm, context)
        bmk_msg = f" + {len(bmk_frames)} .bmk Bookmarks!" if bmk_frames else ""
        self.report({'INFO'}, f"Loaded '{os.path.basename(filepath)}' ({frame_dur}f){bmk_msg}")
        return {'FINISHED'}


class JNM_OT_ref_mp_toggle_ref_cam_layout(Operator):
    """Toggle Dedicated 2-Panel Reference Layout:
    - Splits the 3D Viewport into [Dedicated Ref Cam (Left) | Free Nav Cam (Right)]!
    - The Left panel uses `use_local_camera = True` locked to `JNM_Ref_Cam` (overlays OFF, full-frame reference video),
      so your Shot Cam and Nav Cam remain completely independent!
    - Click again to close the Dedicated Ref Cam panel back to a single Nav Cam!"""
    bl_idname = "jnm_anim.ref_mp_toggle_ref_cam_layout"
    bl_label = "Toggle 2-Panel Ref Cam | Nav Cam Layout"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        screen = context.screen or (context.window_manager.windows[0].screen if context.window_manager.windows else None)
        if not screen:
            return {'CANCELLED'}

        scene = context.scene
        ref_cam = get_or_create_dedicated_ref_cam(scene)

        # Ensure current selected ref clip is loaded into ref_cam if not yet loaded
        if not get_active_ref_image():
            wm = context.window_manager
            sel_path = getattr(wm, "jnm_selected_ref_path", "")
            if sel_path and sel_path != "NONE" and os.path.exists(sel_path):
                img = bpy.data.images.load(sel_path, check_existing=True)
                img["jnm_is_ref_mp"] = True
                bg = get_camera_bg_slot(ref_cam, create=True)
                bg.image = img
                if bg.image_user:
                    bg.image_user.use_auto_refresh = True
                    bg.image_user.frame_duration = getattr(img, "frame_duration", 1) or 10000

        v3d_areas = [a for a in screen.areas if a.type == 'VIEW_3D']
        if not v3d_areas:
            return {'CANCELLED'}

        # Check if a Ref Cam panel is already open
        ref_cam_areas = [
            a for a in v3d_areas
            if a.spaces.active.use_local_camera and a.spaces.active.camera == ref_cam
        ]

        if ref_cam_areas and len(v3d_areas) >= 2 and hasattr(context, "temp_override"):
            # Close the Ref Cam panel!
            for ra in ref_cam_areas:
                try:
                    with context.temp_override(area=ra):
                        bpy.ops.screen.area_close()
                except Exception:
                    pass
            self.report({'INFO'}, "Closed Dedicated Ref Cam Panel -> Returned to Single Nav Cam")
            return {'FINISHED'}

        # Otherwise split the primary 3D View into [Ref Cam (Left) | Nav Cam (Right)]
        if len(v3d_areas) == 1 and hasattr(context, "temp_override"):
            target_v3d = v3d_areas[0]
            try:
                with context.temp_override(area=target_v3d):
                    bpy.ops.screen.area_split(direction='VERTICAL', factor=0.42)
            except Exception:
                pass
            v3d_areas = [a for a in screen.areas if a.type == 'VIEW_3D']

        if len(v3d_areas) >= 2:
            sorted_v3d = sorted(v3d_areas, key=lambda a: a.x)
            left_area = sorted_v3d[0]
            right_area = sorted_v3d[-1]

            sp_left = left_area.spaces.active
            sp_left.use_local_camera = True
            sp_left.camera = ref_cam
            if sp_left.region_3d:
                sp_left.region_3d.view_perspective = 'CAMERA'
            sp_left.lock_camera = False
            if hasattr(sp_left, "overlay"):
                sp_left.overlay.show_overlays = False
            if hasattr(sp_left, "show_gizmo"):
                sp_left.show_gizmo = False

            sp_right = right_area.spaces.active
            sp_right.use_local_camera = False
            if sp_right.region_3d:
                sp_right.region_3d.view_perspective = 'PERSP'
            if hasattr(sp_right, "overlay"):
                sp_right.overlay.show_overlays = True
            if hasattr(sp_right, "show_gizmo"):
                sp_right.show_gizmo = True

            left_area.tag_redraw()
            right_area.tag_redraw()
            self.report({'INFO'}, "Opened 2-Panel Layout: [Dedicated Ref Cam (Left) | Nav Cam (Right)]")
        return {'FINISHED'}


class JNM_OT_ref_mp_drag_hud_modal(Operator):
    """Click and move your mouse in the 3D Viewport to drag the Pinned Reference HUD anywhere on X / Y!
    - Move Mouse: Drag Reference X / Y Position
    - Scroll Wheel Up / Down: Resize Reference HUD
    - Left-Click or Enter: Confirm Position"""
    bl_idname = "jnm_anim.ref_mp_drag_hud_modal"
    bl_label = "Drag Reference HUD Position (X/Y) & Size"
    bl_options = {'REGISTER'}

    def invoke(self, context, event):
        wm = context.window_manager
        wm.jnm_ref_nav_hud_enabled = True
        ensure_gpu_hud_handler()
        self.start_mouse = (event.mouse_x, event.mouse_y)
        self.start_offset = (wm.jnm_ref_offset_x, wm.jnm_ref_offset_y)
        self.region_w = max(100.0, float(context.region.width)) if context.region else 1000.0
        self.region_h = max(100.0, float(context.region.height)) if context.region else 800.0
        context.window_manager.modal_handler_add(self)
        context.area.header_text_set("DRAG REFERENCE HUD: Move Mouse = X/Y Position | Scroll Wheel = Size | Left-Click / Enter = Confirm | Esc = Cancel")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        wm = context.window_manager
        if event.type == 'MOUSEMOVE':
            dx = (event.mouse_x - self.start_mouse[0]) / (self.region_w * 0.45)
            dy = (event.mouse_y - self.start_mouse[1]) / (self.region_h * 0.45)
            wm.jnm_ref_offset_x = max(-1.0, min(1.0, self.start_offset[0] + dx))
            wm.jnm_ref_offset_y = max(-1.0, min(1.0, self.start_offset[1] + dy))
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        elif event.type == 'WHEELUPMOUSE':
            wm.jnm_ref_scale = min(1.0, wm.jnm_ref_scale + 0.03)
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        elif event.type == 'WHEELDOWNMOUSE':
            wm.jnm_ref_scale = max(0.1, wm.jnm_ref_scale - 0.03)
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        elif event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS':
            if context.area:
                context.area.header_text_set(None)
                context.area.tag_redraw()
            return {'FINISHED'}

        elif event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            wm.jnm_ref_offset_x, wm.jnm_ref_offset_y = self.start_offset
            if context.area:
                context.area.header_text_set(None)
                context.area.tag_redraw()
            return {'CANCELLED'}

        return {'RUNNING_MODAL'}


class JNM_OT_ref_mp_browse(Operator):
    """Browse and load any Video (.mp4, .mov, .mkv, .avi) or Model Sheet Image (.png, .jpg) from disk"""
    bl_idname = "jnm_anim.ref_mp_browse"
    bl_label = "Browse Reference Video / Image..."
    bl_options = {'REGISTER', 'UNDO'}

    filepath: StringProperty(name="File Path", subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.mp4;*.mov;*.mkv;*.avi;*.webm;*.png;*.jpg;*.jpeg;*.bmk", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if not self.filepath or not os.path.exists(self.filepath):
            return {'CANCELLED'}
        target_path = self.filepath
        if target_path.lower().endswith(".bmk"):
            bmk_frames = parse_bmk_file(target_path)
            if bmk_frames:
                set_scene_bookmarks(context.scene, bmk_frames, sync_markers=True)
            base_no_ext = os.path.splitext(target_path)[0]
            for ext in (".mp4", ".mov", ".mkv", ".avi"):
                if os.path.exists(base_no_ext + ext):
                    target_path = base_no_ext + ext
                    break
            else:
                self.report({'INFO'}, f"Imported {len(bmk_frames)} Bookmarks from '{os.path.basename(self.filepath)}'")
                return {'FINISHED'}

        return bpy.ops.jnm_anim.ref_mp_load(custom_filepath=target_path, target_mode='NAV_PINNED_HUD')


class JNM_OT_ref_mp_placement_preset(Operator):
    """3x3 Visual Screen Grid Positioner for the Pinned Reference HUD (Top-Left, Top-Center, Top-Right, Mid-Left, Center, Mid-Right, Bot-Left, Bot-Center, Bot-Right)"""
    bl_idname = "jnm_anim.ref_mp_placement_preset"
    bl_label = "Reference HUD 3x3 Grid Position"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(
        name="3x3 Grid Slot",
        items=[
            ('TOP_LEFT', "↖ Top-Left", "Snap Reference HUD to Top-Left corner"),
            ('TOP_CENTER', "↑ Top-Center", "Snap Reference HUD to Top-Center"),
            ('TOP_RIGHT', "↗ Top-Right", "Snap Reference HUD to Top-Right corner"),
            ('MID_LEFT', "← Mid-Left", "Snap Reference HUD to Middle-Left edge"),
            ('CENTER', "✛ Center Overlay", "Center Reference HUD in viewport"),
            ('MID_RIGHT', "→ Mid-Right", "Snap Reference HUD to Middle-Right edge"),
            ('BOTTOM_LEFT', "↙ Bot-Left", "Snap Reference HUD to Bottom-Left corner"),
            ('BOTTOM_CENTER', "↓ Bot-Center", "Snap Reference HUD to Bottom-Center"),
            ('BOTTOM_RIGHT', "↘ Bot-Right", "Snap Reference HUD to Bottom-Right corner"),
            ('FULL_OVERLAY', "Full Draw-Over (45% Alpha)", "Full-screen semi-transparent overlay"),
            ('TOGGLE_VIS', "Show / Hide Reference HUD", "Toggle visibility of the reference HUD"),
        ],
        default='TOP_RIGHT',
    )

    def execute(self, context):
        wm = context.window_manager
        scene = context.scene
        ensure_gpu_hud_handler()

        grid_coords = {
            'TOP_LEFT': (-0.92, 0.92),
            'TOP_CENTER': (0.0, 0.92),
            'TOP_RIGHT': (0.92, 0.92),
            'MID_LEFT': (-0.92, 0.0),
            'CENTER': (0.0, 0.0),
            'MID_RIGHT': (0.92, 0.0),
            'BOTTOM_LEFT': (-0.92, -0.92),
            'BOTTOM_CENTER': (0.0, -0.92),
            'BOTTOM_RIGHT': (0.92, -0.92),
        }

        if self.preset in grid_coords:
            wm.jnm_ref_nav_hud_enabled = True
            wm.jnm_ref_grid_slot = self.preset
            gx, gy = grid_coords[self.preset]
            wm.jnm_ref_offset_x = gx
            wm.jnm_ref_offset_y = gy
            if wm.jnm_ref_scale > 0.75:
                wm.jnm_ref_scale = 0.35
            if wm.jnm_ref_opacity < 0.6:
                wm.jnm_ref_opacity = 0.95
        elif self.preset == 'FULL_OVERLAY':
            wm.jnm_ref_nav_hud_enabled = True
            wm.jnm_ref_grid_slot = 'FULL_OVERLAY'
            wm.jnm_ref_scale = 0.92
            wm.jnm_ref_offset_x = 0.0
            wm.jnm_ref_offset_y = 0.0
            wm.jnm_ref_opacity = 0.45
        elif self.preset == 'TOGGLE_VIS':
            wm.jnm_ref_nav_hud_enabled = not getattr(wm, "jnm_ref_nav_hud_enabled", True)

        sync_ref_live_settings(wm, context)
        return {'FINISHED'}


class JNM_OT_ref_mp_bookmark_action(Operator):
    """JNM RefViewer Bookmark Manager: Add/Remove Bookmark, Flip Prev/Next Bookmark, or Export .bmk"""
    bl_idname = "jnm_anim.ref_mp_bookmark_action"
    bl_label = "JNM RefViewer Bookmark Action"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name="Bookmark Action",
        items=[
            ('ADD_TOGGLE', "Bookmark Current Frame (★)", "Add or remove a Reference bookmark at the current frame"),
            ('PREV', "< Prev Bookmark", "Jump playhead to the previous Reference Bookmark"),
            ('NEXT', "Next Bookmark >", "Jump playhead to the next Reference Bookmark"),
            ('EXPORT_BMK', "Save .bmk File", "Save current bookmarks to a .bmk file next to the video"),
            ('CLEAR', "Clear Bookmarks", "Remove all reference bookmarks"),
        ],
        default='ADD_TOGGLE',
    )

    def execute(self, context):
        scene = context.scene
        wm = context.window_manager
        curr = int(scene.frame_current)
        bmks = get_scene_bookmarks(scene)

        if self.action == 'ADD_TOGGLE':
            if curr in bmks:
                bmks.remove(curr)
                set_scene_bookmarks(scene, bmks, sync_markers=True)
                self.report({'INFO'}, f"Removed Reference Bookmark at frame {curr}")
            else:
                bmks.append(curr)
                set_scene_bookmarks(scene, bmks, sync_markers=True)
                self.report({'INFO'}, f"★ Added Reference Bookmark at frame {curr}")

        elif self.action == 'PREV':
            prev_list = [f for f in bmks if f < curr]
            if prev_list:
                scene.frame_set(prev_list[-1])
            elif bmks:
                scene.frame_set(bmks[-1])
            else:
                self.report({'WARNING'}, "No Reference Bookmarks set yet.")

        elif self.action == 'NEXT':
            next_list = [f for f in bmks if f > curr]
            if next_list:
                scene.frame_set(next_list[0])
            elif bmks:
                scene.frame_set(bmks[0])
            else:
                self.report({'WARNING'}, "No Reference Bookmarks set yet.")

        elif self.action == 'EXPORT_BMK':
            ref_path = getattr(wm, "jnm_selected_ref_path", "")
            if not ref_path or ref_path == "NONE" or not os.path.exists(ref_path):
                self.report({'WARNING'}, "Select a Reference video first to export its .bmk file.")
                return {'CANCELLED'}
            bmk_path = os.path.splitext(ref_path)[0] + ".bmk"
            write_bmk_file(bmk_path, ref_path, bmks, current_frame=curr)
            scan_reference_clips(force_refresh=True)
            self.report({'INFO'}, f"Saved JNM RefViewer Bookmarks to '{os.path.basename(bmk_path)}'")

        elif self.action == 'CLEAR':
            set_scene_bookmarks(scene, [], sync_markers=True)
            self.report({'INFO'}, "Cleared all Reference Bookmarks.")

        return {'FINISHED'}


classes = (
    JNM_OT_ref_mp_load,
    JNM_OT_ref_mp_toggle_ref_cam_layout,
    JNM_OT_ref_mp_drag_hud_modal,
    JNM_OT_ref_mp_browse,
    JNM_OT_ref_mp_placement_preset,
    JNM_OT_ref_mp_bookmark_action,
)


def register():
    ensure_ref_dirs()
    scan_reference_clips(force_refresh=True)

    bpy.types.Scene.jnm_ref_bookmarks_csv = StringProperty(
        name="Reference Bookmarks CSV",
        default="",
    )
    bpy.types.Scene.jnm_shot_camera = bpy.props.PointerProperty(
        name="Designated Shot Cam",
        description="Designate your Shot Camera — the Reference Video HUD and Ref Cam are automatically hidden from this Shot Camera!",
        type=bpy.types.Object,
        poll=is_shot_camera_object,
    )
    bpy.types.Scene.jnm_hide_ref_in_shot_cam = BoolProperty(
        name="Hide Ref in Shot Cam",
        description="Never show the Reference Video HUD inside your designated Shot Camera view (keeps Shot Cam 100% clean!)",
        default=True,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_grid_slot = StringProperty(
        name="Active Grid Slot",
        default="TOP_RIGHT",
    )
    bpy.types.WindowManager.jnm_selected_ref_path = EnumProperty(
        name="Reference Video / Image",
        description="Choose a reference video clip or model sheet from your reference folders",
        items=get_ref_enum_items,
    )
    bpy.types.WindowManager.jnm_ref_nav_hud_enabled = BoolProperty(
        name="Pin Reference HUD to Nav Cam",
        description="Draw the Reference Video pinned in 2D Screen Space on top of your Perspective Nav Cam (never moves when you orbit!)",
        default=True,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_opacity = FloatProperty(
        name="Opacity",
        default=0.95,
        min=0.05,
        max=1.0,
        subtype='FACTOR',
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_scale = FloatProperty(
        name="HUD Size",
        default=0.35,
        min=0.1,
        max=1.0,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_offset_x = FloatProperty(
        name="Pos X",
        default=0.85,
        min=-1.0,
        max=1.0,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_offset_y = FloatProperty(
        name="Pos Y",
        default=0.85,
        min=-1.0,
        max=1.0,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_flip_x = BoolProperty(
        name="Mirror Flip H",
        description="Horizontally flip the reference video",
        default=False,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_in_front = BoolProperty(
        name="In Front",
        description="Draw reference HUD in front of 3D geometry",
        default=True,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_start_frame = IntProperty(
        name="Timeline Start",
        description="Blender timeline frame where the video starts playing",
        default=1,
        min=-1000,
        max=10000,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_video_offset = IntProperty(
        name="Video In-Point",
        description="Trim offset into the source video file (frames)",
        default=0,
        min=0,
        max=50000,
        update=sync_ref_live_settings,
    )
    bpy.types.WindowManager.jnm_ref_auto_range = BoolProperty(
        name="Sync Timeline Range",
        description="Automatically set scene Start/End frames to match the loaded video duration",
        default=True,
    )

    for cls in classes:
        bpy.utils.register_class(cls)

    ensure_gpu_hud_handler()


def unregister():
    remove_gpu_hud_handler()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for s_prop in ("jnm_ref_bookmarks_csv", "jnm_shot_camera", "jnm_hide_ref_in_shot_cam"):
        if hasattr(bpy.types.Scene, s_prop):
            delattr(bpy.types.Scene, s_prop)
    for prop in (
        "jnm_selected_ref_path",
        "jnm_ref_grid_slot",
        "jnm_ref_nav_hud_enabled",
        "jnm_ref_opacity",
        "jnm_ref_scale",
        "jnm_ref_offset_x",
        "jnm_ref_offset_y",
        "jnm_ref_flip_x",
        "jnm_ref_in_front",
        "jnm_ref_start_frame",
        "jnm_ref_video_offset",
        "jnm_ref_auto_range",
    ):
        if hasattr(bpy.types.WindowManager, prop):
            delattr(bpy.types.WindowManager, prop)

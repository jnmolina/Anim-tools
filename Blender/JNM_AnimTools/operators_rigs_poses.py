# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM 1-Click Character Rig Spawner & Reference Manager + Studio Pose Library
#  - 1-Click Rig Spawner:
#      * Scans user-configurable folders for character & body-mechanics rigs (.blend)
#      * Supports custom folders (+ Add Folder / Remove Folder persisted in config JSON)
#      * 1-Click "Reference (Link + Auto Library Override)" or "Append (Local Copy)"
#      * Smart Collection detector (picks CH-*, GRP-*, MASTER*, or primary rig collection,
#        automatically hides WGT/Widgets/Hidden trash, selects Armature & enters Pose Mode!)
#  - JNM PoseLib (Pose Manager & Mirror Tool):
#      * Save Pose (Selected Bones or Whole Rig) to persistent JSON library (grouped by Character or Global)
#      * 1-Click Apply Pose (100% or custom Blend % slider!)
#      * 1-Click Mirror / Flip Pose (Left <-> Right)
#      * Copy / Paste / Paste Flipped Pose in memory
#
# ##### END GPL LICENSE BLOCK #####

import os
import json
import re
import bpy
from bpy.types import Operator
from bpy.props import StringProperty, EnumProperty, FloatProperty, BoolProperty

CONFIG_DIR = os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender", "scripts", "JNM_AnimTools_Data")
RIG_FOLDERS_JSON = os.path.join(CONFIG_DIR, "rig_folders.json")
POSE_LIB_DIR = os.path.join(CONFIG_DIR, "PoseLibrary")

DEFAULT_RIG_FOLDERS = [
    os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender_Workstation_Sync", "rigs"),
    os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender_Workstation_Sync", "P2Design"),
    r"C:\Users\Jose\Projects\animation\Blender\rigs",
    r"C:\Users\Jose\Projects\blender\P2Design\Alive! Animation\Course-files\files - Blender 4.x\03",
    r"C:\Users\Jose\Projects\blender\P2Design\Alive! Animation\Course-files\files - Blender 4.x\04",
    r"C:\Users\Jose\Projects\blender\P2Design\Alive! Animation\Course-files\files - Blender 4.x\05",
]

# Skip work-in-progress shot files or non-rig blends when scanning
SKIP_FILENAME_PATTERNS = (
    "jm_",
    "all_rigs.blend",
    "03-02", "03-04", "03-05", "03-06", "03-07", "03-09", "03-10", "03-11",
    "03-13", "03-15", "03-16", "03-18", "03-20", "03-21", "03-22", "03-24", "03-26", "03-27", "03-28",
    "04-03", "04-06", "04-07", "04-08", "04-09", "04-10", "04-11", "04-MECH",
    "05-03", "05-04", "05-07", "05-08", "05-09", "test.blend",
)

FRIENDLY_RIG_NAMES = {
    "sky.blend": "Body Mechanics: Sky Mannequin (Full Biped)",
    "sky_armless.blend": "Body Mechanics: Sky Armless (Walker/Jumper)",
    "sky_merged_mesh.blend": "Body Mechanics: Sky Mannequin (Merged Mesh)",
    "ball.legs.blend": "Body Mechanics: Ultimate Ball with Legs",
    "ball.tail.blend": "Body Mechanics: Ball with Tail (Fox/Squirrel Overlap)",
    "pendulum.blend": "Fundamentals: Pendulum Rig",
    "ball.blend": "Fundamentals: Bouncing Ball Rig",
    "soccer_ball_rig.blend": "Fundamentals: Soccer Ball Rig",
    "03-03-ball.blend": "P2Design: Alive! Bouncing Ball",
    "03-08-squirrel.blend": "P2Design: Alive! Squirrel Quadruped Rig",
    "04-01-mech-final.blend": "P2Design: Alive! Mech Robot Walker Rig",
    "05-05-run blocking.blend": "P2Design: Alive! Body Mechanics Ninja Mannequin",
    "trident-rig_final.blend": "P2Design: Trident Prop Rig",
    "baqir-rig.blend": "Character: Baqir Stylized Fighter",
    "ellie.blend": "Character: Ellie (Blender Studio Sprite Fright)",
    "phil.blend": "Character: Phil (Blender Studio Sprite Fright)",
    "rex_packed.blend": "Character: Rex (Blender Studio Sprite Fright)",
    "sprite.blend": "Character: Sprite (Blender Studio Sprite Fright)",
    "rain_rig.blend": "Character: Rain v2.4 (Blender Studio Cloud Rig)",
    "snow_v03.blend": "Character: Snow v3 (Blender Studio Stylised Hero)",
    "rig_spidergwen_1.2.blend": "Character: Spider-Gwen (Spider-Verse Rig)",
    "xpea_miles_morales_rig_v4.blend": "Character: Miles Morales v4 (Spider-Verse Rig)",
    "xp_spiderman_2099_rig.blend": "Character: Spider-Man 2099 (Spider-Verse Rig)",
    "crimson-ronin.blend": "P2Design: Crimson Ronin Character Rig",
    "kibali.blend": "P2Design: Kibali Character Rig",
    "2d camera rig.blend": "P2Design: 2D Camera Rig",
    "p2m_big.blend": "P2Design: P2M Mannequin (Big)",
    "p2m_female.blend": "P2Design: P2M Mannequin (Female)",
    "p2m_regular.blend": "P2Design: P2M Mannequin (Regular)",
    "p2m_strong.blend": "P2Design: P2M Mannequin (Strong)",
    "akali1.4.blend": "Character: Akali v1.4 (League Rig)",
    "akali1.3 (3.x).blend": "Character: Akali v1.3 (Blender 3.x)",
    "ash.blend": "Character: Ash Ketchum Rig",
    "daffyduck_rig.blend": "Character: Daffy Duck Rig",
    "rig - delta_1.0.blend": "Character: Delta 1.0 (Agora Rig)",
    "rig - acomm_robot_gun_1.0.blend": "Prop/Creature: Agora Robot Gun 1.0",
    "rig - lego_alpha_1.5.blend": "Character: Lego Alpha 1.5 (Agora Rig)",
    "rig - lego_base_1.1.blend": "Character: Lego Base 1.1 (Agora Rig)",
}

_RIG_CACHE = []


def ensure_data_dirs():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(POSE_LIB_DIR, exist_ok=True)


def load_rig_folders():
    ensure_data_dirs()
    if os.path.exists(RIG_FOLDERS_JSON):
        try:
            with open(RIG_FOLDERS_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return [p for p in data if os.path.isdir(p)]
        except Exception:
            pass
    valid_defaults = [p for p in DEFAULT_RIG_FOLDERS if os.path.isdir(p)]
    save_rig_folders(valid_defaults)
    return valid_defaults


def save_rig_folders(folders):
    ensure_data_dirs()
    try:
        with open(RIG_FOLDERS_JSON, "w", encoding="utf-8") as f:
            json.dump(folders, f, indent=2)
    except Exception:
        pass


def scan_available_rigs(force_refresh=False):
    global _RIG_CACHE
    if _RIG_CACHE and not force_refresh:
        return _RIG_CACHE

    folders = load_rig_folders()
    found = []
    seen_paths = set()

    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, _, files in os.walk(folder):
            for fname in sorted(files):
                if not fname.lower().endswith(".blend"):
                    continue
                low = fname.lower()
                if any(pat.lower() in low for pat in SKIP_FILENAME_PATTERNS):
                    continue
                full_path = os.path.normpath(os.path.join(root, fname))
                if full_path in seen_paths:
                    continue
                seen_paths.add(full_path)

                label = FRIENDLY_RIG_NAMES.get(low)
                if not label:
                    base = os.path.splitext(fname)[0].replace("_", " ").replace("-", " ").title()
                    parent_folder = os.path.basename(root)
                    label = f"Rig: {base} ({parent_folder})"

                found.append((full_path, label, full_path))

    # Sort Body Mechanics & Fundamentals first, then P2Design, then Characters
    def _sort_key(item):
        lbl = item[1]
        if lbl.startswith("Body Mechanics:"):
            return (0, lbl)
        if lbl.startswith("P2Design:"):
            return (1, lbl)
        if lbl.startswith("Fundamentals:"):
            return (2, lbl)
        return (3, lbl)

    found.sort(key=_sort_key)
    if not found:
        found.append(("NONE", "No Rigs Found (Click + Add Rig Folder)", ""))

    _RIG_CACHE = found
    return _RIG_CACHE


def get_rig_enum_items(self, context):
    return scan_available_rigs(force_refresh=False)


def choose_best_rig_collection(col_names):
    """Given all collection names inside a rig .blend file, pick the top-level character collection."""
    if not col_names:
        return None

    # Priority 1: Collections starting with CH-, GRP-, MASTER
    for prefix in ("CH-", "GRP-", "MASTER"):
        for c in col_names:
            if c.upper().startswith(prefix):
                return c

    # Priority 2: Specific known top collections
    for c in col_names:
        low = c.lower()
        if any(k in low for k in ("xpea_miles", "xp_spider", "baqir")):
            return c

    # Priority 3: Any collection with 'rig' in it that is NOT a widget/helper collection
    for c in col_names:
        low = c.lower()
        if "rig" in low and not any(bad in low for bad in ("wgt", "widget", "shape", "helper", "hidden", "backup")):
            return c

    # Priority 4: First non-widget, non-hidden, non-camera/light collection
    for c in col_names:
        low = c.lower()
        if not any(bad in low for bad in ("wgt", "widget", "hidden", "cam", "light", "backup", "lattice")):
            return c

    return col_names[0]


def hide_widget_trash_collections(root_col):
    """Hide any WGT / Widgets / Backup / Helpers sub-collections or objects, but NEVER hide a collection containing a real rig armature!"""
    for sub in root_col.children_recursive:
        if not sub:
            continue
        low = sub.name.lower()
        has_real_rig = any(
            o and o.type == 'ARMATURE' and "meta" not in o.name.lower()
            for o in sub.objects
        )
        if has_real_rig:
            sub.hide_viewport = False
            sub.hide_select = False
        elif any(bad in low for bad in ("wgt", "widget", "backup", "helper", "shape", "lattice", "proxy")):
            sub.hide_viewport = True
            sub.hide_render = True

    for obj in root_col.all_objects:
        if not obj:
            continue
        low = obj.name.lower()
        if obj.type == 'ARMATURE' and "meta" in low:
            obj.hide_viewport = True
            obj.hide_render = True
        elif obj.type == 'MESH':
            if low.startswith("wgt") or "meshcage" in low:
                obj.hide_viewport = True
                obj.hide_render = True
            else:
                # Lock character geometry selection so clicking the character body always selects the Rig controls!
                obj.hide_select = True


def activate_all_scene_rigs_in_pose_mode(context, remove_default_cube=False):
    """
    1-Click Maya Rig Setup:
    - Turns off 'Lock Object Modes' so you can click freely across multiple rigs
    - Unhides any collection containing a real character armature (fixes Ball.tail 'Hidden' collection!)
    - Hides metarigs (like Spider-Gwen's Backup metarig) and WGT widget meshes
    - Locks character mesh selection (hide_select = True) so clicking the body always grabs the Rig controls
    - Selects ALL character armatures in the scene and puts them into Multi-Object Pose Mode together!
    """
    scene = context.scene
    if hasattr(scene.tool_settings, "lock_object_mode"):
        scene.tool_settings.lock_object_mode = False

    for col in bpy.data.collections:
        low = col.name.lower()
        has_real_rig = any(
            o and o.type == 'ARMATURE' and "meta" not in o.name.lower()
            for o in col.objects
        )
        if has_real_rig:
            col.hide_viewport = False
            col.hide_select = False
        elif any(bad in low for bad in ("wgt", "widget", "backup", "helper", "shape", "lattice", "proxy")):
            col.hide_viewport = True

    real_rigs = []
    for obj in bpy.data.objects:
        low = obj.name.lower()
        if obj.type == 'ARMATURE':
            if "meta" in low:
                obj.hide_viewport = True
            else:
                obj.hide_viewport = False
                obj.hide_select = False
                try:
                    obj.hide_set(False)
                except Exception:
                    pass
                real_rigs.append(obj)
        elif obj.type == 'MESH':
            if low.startswith("wgt") or "meshcage" in low:
                obj.hide_viewport = True
            elif obj.name != "Cube":
                obj.hide_select = True

    if remove_default_cube and real_rigs and "Cube" in bpy.data.objects:
        cube = bpy.data.objects["Cube"]
        if not cube.animation_data:
            bpy.data.objects.remove(cube, do_unlink=True)

    try:
        if context.active_object and context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    for obj in list(context.view_layer.objects):
        try:
            obj.select_set(False)
        except Exception:
            pass

    for rig in real_rigs:
        try:
            rig.select_set(True)
        except Exception:
            pass

    if real_rigs:
        context.view_layer.objects.active = real_rigs[-1]
        try:
            bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            pass

    if context.screen:
        for area in context.screen.areas:
            area.tag_redraw()

    return real_rigs


class JNM_OT_activate_all_rigs_pose_mode(Operator):
    """1-Click Ready to Animate! Unlocks all rigs in the scene, locks character meshes so you can't accidentally click them, hides metarigs/widgets, and puts ALL characters into Pose Mode together!"""
    bl_idname = "jnm_anim.activate_all_rigs_pose_mode"
    bl_label = "1-Click Ready to Animate (Unlock & Pose All Rigs)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        rigs = activate_all_scene_rigs_in_pose_mode(context, remove_default_cube=True)
        if not rigs:
            self.report({'WARNING'}, "No Character Rigs found in scene — Spawn one below first!")
            return {'CANCELLED'}
        names = ", ".join(r.name for r in rigs)
        self.report({'INFO'}, f"Ready to Animate! Active in Pose Mode ({len(rigs)} rig(s)): {names}")
        return {'FINISHED'}


class JNM_OT_spawn_character_rig(Operator):
    """1-Click Character Rig Importer / Maya-Style Reference Loader:
    Automatically imports the chosen rig (or any custom .blend file), hides WGT widget clutter,
    creates a Library Override if Referenced, selects the Armature, and switches straight to Pose Mode!"""
    bl_idname = "jnm_anim.spawn_character_rig"
    bl_label = "1-Click Spawn Character Rig"
    bl_options = {'REGISTER', 'UNDO'}

    custom_filepath: StringProperty(name="Custom Filepath", default="", options={'SKIP_SAVE'})

    def execute(self, context):
        wm = context.window_manager
        scene = context.scene
        filepath = self.custom_filepath if self.custom_filepath else getattr(wm, "jnm_selected_rig_path", "")
        import_mode = getattr(wm, "jnm_rig_import_mode", 'APPEND')

        if not filepath or filepath == "NONE" or not os.path.exists(filepath):
            self.report({'WARNING'}, "Please select a valid Character Rig from the dropdown or add a rig folder.")
            return {'CANCELLED'}

        # Leave edit/pose mode first if currently active
        if context.active_object and context.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass

        is_link = (import_mode == 'REFERENCE')

        # Inspect collections inside the target .blend file
        with bpy.data.libraries.load(filepath, link=False) as (data_from, _):
            avail_cols = list(data_from.collections)
            avail_objs = list(data_from.objects)

        target_col_name = choose_best_rig_collection(avail_cols)
        imported_armature = None
        imported_col = None

        if target_col_name:
            with bpy.data.libraries.load(filepath, link=is_link) as (data_from, data_to):
                data_to.collections = [target_col_name]

            if data_to.collections and data_to.collections[0]:
                loaded_col = data_to.collections[0]

                if is_link:
                    # Link + Make Library Override (Maya Reference workflow)
                    scene.collection.children.link(loaded_col)
                    try:
                        override_col = loaded_col.override_hierarchy_create(
                            scene,
                            context.view_layer,
                            do_fully_editable=True,
                        )
                        # Unlink the raw linked collection if override created a new one
                        if override_col and override_col != loaded_col:
                            try:
                                scene.collection.children.unlink(loaded_col)
                            except Exception:
                                pass
                            imported_col = override_col
                        else:
                            imported_col = loaded_col
                    except Exception:
                        imported_col = loaded_col
                else:
                    # Append (Local Copy - full direct access)
                    scene.collection.children.link(loaded_col)
                    imported_col = loaded_col
        else:
            # Fallback for .blend files that don't use collections: load all non-camera/light objects
            with bpy.data.libraries.load(filepath, link=False) as (data_from, data_to):
                data_to.objects = [o for o in avail_objs if not o.lower().startswith(("cam", "light", "sun"))]
            imported_col = bpy.data.collections.new(os.path.splitext(os.path.basename(filepath))[0])
            scene.collection.children.link(imported_col)
            for obj in data_to.objects:
                if obj:
                    imported_col.objects.link(obj)

        # Clean up WGT / Widget / Meta-rig visibility and activate ALL scene rigs in Multi-Object Pose Mode!
        if imported_col:
            hide_widget_trash_collections(imported_col)

        real_rigs = activate_all_scene_rigs_in_pose_mode(context, remove_default_cube=True)

        rig_title = os.path.basename(filepath)
        mode_lbl = "Referenced (Library Override)" if is_link else "Appended (Local Rig)"
        self.report({'INFO'}, f"Spawned '{rig_title}' [{mode_lbl}] -> Ready in Pose Mode!")
        return {'FINISHED'}


class JNM_OT_add_rig_folder(Operator):
    """Add any custom folder on your computer to the JNM 1-Click Rig Spawner library"""
    bl_idname = "jnm_anim.add_rig_folder"
    bl_label = "Add Custom Rig Folder"
    bl_options = {'REGISTER'}

    directory: StringProperty(
        name="Rig Folder Path",
        description="Choose a folder containing character .blend rigs",
        subtype='DIR_PATH',
    )

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        folder = os.path.normpath(self.directory)
        if not os.path.isdir(folder):
            self.report({'WARNING'}, f"Invalid folder: {folder}")
            return {'CANCELLED'}

        folders = load_rig_folders()
        if folder not in folders:
            folders.append(folder)
            save_rig_folders(folders)

        rigs = scan_available_rigs(force_refresh=True)
        self.report({'INFO'}, f"Added Rig Folder '{folder}' ({len(rigs)} total rigs available)")
        return {'FINISHED'}


class JNM_OT_refresh_rig_library(Operator):
    """Rescan all configured Rig Folders for new .blend files"""
    bl_idname = "jnm_anim.refresh_rig_library"
    bl_label = "Refresh Rig Library"
    bl_options = {'REGISTER'}

    def execute(self, context):
        rigs = scan_available_rigs(force_refresh=True)
        self.report({'INFO'}, f"Refreshed JNM Rig Library: {len(rigs)} rigs found.")
        return {'FINISHED'}


class JNM_OT_browse_single_rig_file(Operator):
    """Browse and 1-Click Spawn any individual .blend rig file from disk"""
    bl_idname = "jnm_anim.browse_single_rig_file"
    bl_label = "Browse & Spawn .blend Rig..."
    bl_options = {'REGISTER', 'UNDO'}

    filepath: StringProperty(
        name="Rig .blend File",
        subtype='FILE_PATH',
    )
    filter_glob: StringProperty(default="*.blend", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if not self.filepath or not os.path.exists(self.filepath):
            return {'CANCELLED'}
        return bpy.ops.jnm_anim.spawn_character_rig(custom_filepath=self.filepath)


# =============================================================================
# JNM POSELIB (POSE MANAGER & MIRROR TOOL)
# =============================================================================
_POSE_CLIPBOARD = {}
_POSE_ENUM_CACHE = []


def get_active_armature(context):
    obj = getattr(context, "active_object", None)
    if obj and obj.type == 'ARMATURE':
        return obj
    for o in getattr(context, "selected_objects", []) or []:
        if o.type == 'ARMATURE':
            return o
    return None


def flip_bone_name(name):
    """Swap Left/Right Blender & Maya naming conventions (.L <-> .R, _L <-> _R, left <-> right)."""
    # Match .L / .R / _L / _R / -L / -R at end or before .001
    patterns = [
        (r'(\.[Ll])(\.\d+)?$', lambda m: ('.R' if m.group(1)[1].isupper() else '.r') + (m.group(2) or '')),
        (r'(\.[Rr])(\.\d+)?$', lambda m: ('.L' if m.group(1)[1].isupper() else '.l') + (m.group(2) or '')),
        (r'(_[Ll])(\.\d+)?$', lambda m: ('_R' if m.group(1)[1].isupper() else '_r') + (m.group(2) or '')),
        (r'(_[Rr])(\.\d+)?$', lambda m: ('_L' if m.group(1)[1].isupper() else '_l') + (m.group(2) or '')),
        (r'\bLeft\b', 'Right'),
        (r'\bRight\b', 'Left'),
        (r'\bleft\b', 'right'),
        (r'\bright\b', 'left'),
        (r'\bL_', 'R_'),
        (r'\bR_', 'L_'),
    ]
    for pat, repl in patterns:
        if re.search(pat, name):
            return re.sub(pat, repl, name, count=1)
    return name


def capture_pose_dict(context, selected_only=True):
    """Capture bone transforms (location, rotation_euler, rotation_quaternion, scale, custom props) into a JSON-serializable dict."""
    arm = get_active_armature(context)
    if not arm or not arm.pose:
        return None, None

    bones = list(context.selected_pose_bones) if (selected_only and context.selected_pose_bones) else list(arm.pose.bones)
    if not bones:
        bones = list(arm.pose.bones)

    pose_data = {}
    for pb in bones:
        b_dict = {
            "location": list(pb.location),
            "rotation_mode": pb.rotation_mode,
            "rotation_euler": list(pb.rotation_euler),
            "rotation_quaternion": list(pb.rotation_quaternion),
            "rotation_axis_angle": list(pb.rotation_axis_angle),
            "scale": list(pb.scale),
        }
        pose_data[pb.name] = b_dict

    return arm, pose_data


def apply_pose_dict(context, pose_data, blend_factor=1.0, flipped=False, key_applied=True):
    """Apply or blend a captured pose dictionary onto the active armature (with optional Left<->Right mirror flip!)."""
    arm = get_active_armature(context)
    if not arm or not arm.pose or not pose_data:
        return 0

    scene = context.scene
    frame = scene.frame_current
    auto_key = scene.tool_settings.use_keyframe_insert_auto or key_applied

    # If specific bones are selected in Pose Mode, only apply to selected bones!
    sel_names = {pb.name for pb in (context.selected_pose_bones or [])}
    filter_to_sel = len(sel_names) > 0

    applied_count = 0
    for src_bone_name, b_data in pose_data.items():
        dst_bone_name = flip_bone_name(src_bone_name) if flipped else src_bone_name
        if filter_to_sel and dst_bone_name not in sel_names:
            continue

        pb = arm.pose.bones.get(dst_bone_name)
        if not pb:
            continue

        loc = list(b_data.get("location", [0.0, 0.0, 0.0]))
        rot_eul = list(b_data.get("rotation_euler", [0.0, 0.0, 0.0]))
        rot_quat = list(b_data.get("rotation_quaternion", [1.0, 0.0, 0.0, 0.0]))
        scale = list(b_data.get("scale", [1.0, 1.0, 1.0]))

        # Mirror X-axis translation and Y/Z rotation components for standard Rigify / CloudRig / Blender bone roll conventions
        if flipped:
            loc[0] = -loc[0]
            rot_eul[1] = -rot_eul[1]
            rot_eul[2] = -rot_eul[2]
            rot_quat[2] = -rot_quat[2]
            rot_quat[3] = -rot_quat[3]

        # Blend between current pose (0.0) and target stored pose (1.0)
        a = blend_factor
        pb.location = tuple(pb.location[i] + (loc[i] - pb.location[i]) * a for i in range(3))
        pb.scale = tuple(pb.scale[i] + (scale[i] - pb.scale[i]) * a for i in range(3))

        if pb.rotation_mode == 'QUATERNION':
            from mathutils import Quaternion
            q_curr = pb.rotation_quaternion.copy()
            q_targ = Quaternion(rot_quat)
            pb.rotation_quaternion = q_curr.slerp(q_targ, max(0.0, min(1.0, a)))
            if a > 1.0 or a < 0.0:
                pb.rotation_quaternion = Quaternion(tuple(q_curr[i] + (q_targ[i] - q_curr[i]) * a for i in range(4))).normalized()
        else:
            pb.rotation_euler = tuple(pb.rotation_euler[i] + (rot_eul[i] - pb.rotation_euler[i]) * a for i in range(3))

        if auto_key:
            try:
                pb.keyframe_insert(data_path="location", frame=frame)
                rot_path = "rotation_quaternion" if pb.rotation_mode == 'QUATERNION' else "rotation_euler"
                pb.keyframe_insert(data_path=rot_path, frame=frame)
                pb.keyframe_insert(data_path="scale", frame=frame)
            except Exception:
                pass

        applied_count += 1

    if context.screen:
        for area in context.screen.areas:
            area.tag_redraw()

    return applied_count


def scan_saved_poses(force_refresh=False):
    global _POSE_ENUM_CACHE
    if _POSE_ENUM_CACHE and not force_refresh:
        return _POSE_ENUM_CACHE

    ensure_data_dirs()
    items = []
    for fname in sorted(os.listdir(POSE_LIB_DIR)):
        if not fname.lower().endswith(".json"):
            continue
        full_p = os.path.join(POSE_LIB_DIR, fname)
        label = os.path.splitext(fname)[0]
        try:
            with open(full_p, "r", encoding="utf-8") as f:
                meta = json.load(f)
                rig_tag = meta.get("rig_name", "")
                bone_cnt = len(meta.get("bones", {}))
                if rig_tag:
                    label = f"{label}  [{rig_tag} • {bone_cnt}b]"
        except Exception:
            pass
        items.append((full_p, label, full_p))

    if not items:
        items.append(("NONE", "No Saved Poses Yet (Type name & click + Save Pose)", ""))

    _POSE_ENUM_CACHE = items
    return _POSE_ENUM_CACHE


def get_pose_enum_items(self, context):
    return scan_saved_poses(force_refresh=False)


class JNM_OT_pose_library_save(Operator):
    """Save the current Character Pose (Selected Bones or Entire Rig) to the JNM Studio Pose Library"""
    bl_idname = "jnm_anim.pose_library_save"
    bl_label = "Save Pose to JNM Library"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        wm = context.window_manager
        pose_name = getattr(wm, "jnm_new_pose_name", "").strip()
        if not pose_name:
            pose_name = f"Pose_Frame_{context.scene.frame_current:03d}"

        arm, pose_dict = capture_pose_dict(context, selected_only=True)
        if not arm or not pose_dict:
            self.report({'WARNING'}, "Select an Armature in Pose Mode to save a pose.")
            return {'CANCELLED'}

        ensure_data_dirs()
        safe_name = re.sub(r'[^a-zA-Z0-9_\-\. ]', '_', pose_name).strip()
        out_path = os.path.join(POSE_LIB_DIR, f"{safe_name}.json")

        payload = {
            "pose_name": pose_name,
            "rig_name": arm.name,
            "frame": context.scene.frame_current,
            "bones": pose_dict,
        }
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        scan_saved_poses(force_refresh=True)
        wm.jnm_selected_pose_path = out_path
        self.report({'INFO'}, f"Saved Pose '{pose_name}' ({len(pose_dict)} bones) to JNM Pose Library!")
        return {'FINISHED'}


class JNM_OT_pose_library_apply(Operator):
    """Apply or Blend the selected Pose from the JNM Pose Library onto the active Character Rig (with optional Mirror Flip!)"""
    bl_idname = "jnm_anim.pose_library_apply"
    bl_label = "Apply Saved Pose"
    bl_options = {'REGISTER', 'UNDO'}

    blend_pct: FloatProperty(name="Blend %", default=100.0, min=-50.0, max=150.0)
    flipped: BoolProperty(name="Mirror / Flip L<->R", default=False)

    def execute(self, context):
        wm = context.window_manager
        pose_path = getattr(wm, "jnm_selected_pose_path", "")
        if not pose_path or pose_path == "NONE" or not os.path.exists(pose_path):
            self.report({'WARNING'}, "No saved pose selected.")
            return {'CANCELLED'}

        with open(pose_path, "r", encoding="utf-8") as f:
            payload = json.load(f)

        bones_dict = payload.get("bones", {})
        cnt = apply_pose_dict(
            context,
            bones_dict,
            blend_factor=self.blend_pct / 100.0,
            flipped=self.flipped,
            key_applied=True,
        )
        flip_tag = " [FLIPPED L<->R]" if self.flipped else ""
        self.report({'INFO'}, f"Applied Pose '{payload.get('pose_name', '')}' ({self.blend_pct:.0f}%){flip_tag} to {cnt} bone(s)")
        return {'FINISHED'}


class JNM_OT_pose_library_delete(Operator):
    """Delete the selected Pose from the JNM Studio Pose Library"""
    bl_idname = "jnm_anim.pose_library_delete"
    bl_label = "Delete Saved Pose"
    bl_options = {'REGISTER'}

    def execute(self, context):
        wm = context.window_manager
        pose_path = getattr(wm, "jnm_selected_pose_path", "")
        if pose_path and pose_path != "NONE" and os.path.exists(pose_path):
            os.remove(pose_path)
            scan_saved_poses(force_refresh=True)
            self.report({'INFO'}, "Deleted saved pose.")
        return {'FINISHED'}


class JNM_OT_pose_quick_clipboard(Operator):
    """JNM PoseLib Quick Clipboard: Copy Pose, Paste Pose, Paste Flipped (L<->R), or Mirror Selected Controls in place!"""
    bl_idname = "jnm_anim.pose_quick_clipboard"
    bl_label = "Quick Copy / Paste / Flip Pose"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name="Action",
        items=[
            ('COPY', "Copy Pose", "Copy current pose of selected/all bones to clipboard"),
            ('PASTE', "Paste Pose", "Paste copied pose onto current frame"),
            ('PASTE_FLIPPED', "Paste Flipped (L<->R)", "Paste copied pose mirrored across Left <-> Right"),
            ('FLIP_IN_PLACE', "Flip Current Pose (L<->R)", "Immediately mirror current pose Left <-> Right in place"),
        ],
        default='COPY',
    )

    def execute(self, context):
        global _POSE_CLIPBOARD
        if self.action == 'COPY':
            arm, p_dict = capture_pose_dict(context, selected_only=True)
            if not p_dict:
                self.report({'WARNING'}, "Select an Armature in Pose Mode to copy pose.")
                return {'CANCELLED'}
            _POSE_CLIPBOARD = p_dict
            self.report({'INFO'}, f"Copied Pose ({len(p_dict)} bones)")
            return {'FINISHED'}

        elif self.action in {'PASTE', 'PASTE_FLIPPED'}:
            if not _POSE_CLIPBOARD:
                self.report({'WARNING'}, "Pose clipboard is empty — Click 'Copy' first.")
                return {'CANCELLED'}
            is_flip = (self.action == 'PASTE_FLIPPED')
            cnt = apply_pose_dict(context, _POSE_CLIPBOARD, blend_factor=1.0, flipped=is_flip, key_applied=True)
            self.report({'INFO'}, f"Pasted {'Flipped ' if is_flip else ''}Pose on {cnt} bone(s)")
            return {'FINISHED'}

        elif self.action == 'FLIP_IN_PLACE':
            arm, p_dict = capture_pose_dict(context, selected_only=False)
            if not p_dict:
                self.report({'WARNING'}, "Select an Armature in Pose Mode to flip pose.")
                return {'CANCELLED'}
            cnt = apply_pose_dict(context, p_dict, blend_factor=1.0, flipped=True, key_applied=True)
            self.report({'INFO'}, f"Flipped Pose Left <-> Right on {cnt} bone(s)")
            return {'FINISHED'}

        return {'FINISHED'}


def update_live_pose_blend(self, context):
    pose_path = getattr(self, "jnm_selected_pose_path", "")
    if not pose_path or pose_path == "NONE" or not os.path.exists(pose_path):
        return
    bpy.ops.jnm_anim.pose_library_apply(blend_pct=self.jnm_pose_blend_slider, flipped=False)


classes = (
    JNM_OT_activate_all_rigs_pose_mode,
    JNM_OT_spawn_character_rig,
    JNM_OT_add_rig_folder,
    JNM_OT_refresh_rig_library,
    JNM_OT_browse_single_rig_file,
    JNM_OT_pose_library_save,
    JNM_OT_pose_library_apply,
    JNM_OT_pose_library_delete,
    JNM_OT_pose_quick_clipboard,
)


def register():
    ensure_data_dirs()
    scan_available_rigs(force_refresh=True)
    scan_saved_poses(force_refresh=True)

    bpy.types.WindowManager.jnm_selected_rig_path = EnumProperty(
        name="Character Rig",
        description="Choose a character or body-mechanics rig from your configured rig folders",
        items=get_rig_enum_items,
    )
    bpy.types.WindowManager.jnm_rig_import_mode = EnumProperty(
        name="Import Mode",
        items=[
            ('APPEND', "Append (Local Rig - Easiest)", "Imports a clean local copy of the rig into your shot"),
            ('REFERENCE', "Reference (Link + Override)", "Maya Reference style: Links rig from source file and creates a Library Override"),
        ],
        default='APPEND',
    )
    bpy.types.WindowManager.jnm_new_pose_name = StringProperty(
        name="Pose Name",
        description="Name for saving a new pose into the JNM Pose Library",
        default="Idle_Pose_01",
    )
    bpy.types.WindowManager.jnm_selected_pose_path = EnumProperty(
        name="Saved Poses",
        description="Choose a saved pose from your JNM Studio Pose Library",
        items=get_pose_enum_items,
    )
    bpy.types.WindowManager.jnm_pose_blend_slider = FloatProperty(
        name="Blend Saved Pose %",
        description="Interactive slider to blend current pose toward the selected saved pose (0% to 100%+)",
        default=100.0,
        min=0.0,
        max=125.0,
        subtype='PERCENTAGE',
        update=update_live_pose_blend,
    )

    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for prop in (
        "jnm_selected_rig_path",
        "jnm_rig_import_mode",
        "jnm_new_pose_name",
        "jnm_selected_pose_path",
        "jnm_pose_blend_slider",
    ):
        if hasattr(bpy.types.WindowManager, prop):
            delattr(bpy.types.WindowManager, prop)

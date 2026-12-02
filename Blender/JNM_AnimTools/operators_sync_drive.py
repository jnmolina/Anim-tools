# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM 1-Click Workstation Google Drive Sync (via rclone)
#  - Syncs C:\Users\<user>\Projects\animation\Blender_Workstation_Sync <-> gdrive_workstation:
#  - Supports 2-Way Safe Merge (Pull newer + Push newer, never deletes!), Pull Only, or Push Only
#  - Automatically syncs:
#      * Character Rigs (rigs/ & P2Design/) + live-refreshes JNM 1-Click Rig Spawner
#      * JNM PoseLibrary (Blender_Setup/PoseLibrary <-> JNM_AnimTools_Data/PoseLibrary)
#      * Blender Setup (userpref.blend, JNM_AnimTools.zip, maya-workflow-kit-*.zip)
#  - Runs in a background thread so Blender stays responsive!
#  - Accessible from:
#      1. Maya Mode Help menu / Blender Edit & Help menus -> "Sync Workstation (Google Drive)"
#      2. JNM Anim Sidebar & ~ Popup HUD -> ? / Setup Tab
#      3. F3 Search -> "Sync Workstation (Google Drive)"
#
# ##### END GPL LICENSE BLOCK #####

import os
import glob
import shutil
import zipfile
import threading
import subprocess
import bpy
from bpy.types import Operator
from bpy.props import EnumProperty

from .operators_rigs_poses import (
    CONFIG_DIR,
    POSE_LIB_DIR,
    load_rig_folders,
    save_rig_folders,
    scan_available_rigs,
)

DRIVE_REMOTE_NAME = "gdrive_workstation"
LOCAL_SYNC_ROOT = os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender_Workstation_Sync")

_DRIVE_SYNC_STATE = {
    "running": False,
    "status": "Idle",
    "last_mode": "",
    "pending_message": None,
    "refresh_rigs": False,
}


def find_rclone_exe():
    """Find rclone.exe on PATH or in WinGet's local package directory."""
    exe = shutil.which("rclone")
    if exe and os.path.exists(exe):
        return exe

    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_link = os.path.join(local_app, "Microsoft", "WinGet", "Links", "rclone.exe")
        if os.path.exists(winget_link):
            return winget_link
        pattern = os.path.join(local_app, "Microsoft", "WinGet", "Packages", "Rclone*", "*", "rclone.exe")
        matches = glob.glob(pattern)
        if matches:
            return matches[0]
    return None


def _redraw_all_windows():
    wm = getattr(bpy.context, "window_manager", None)
    if not wm:
        return
    for win in wm.windows:
        if win.screen:
            for area in win.screen.areas:
                area.tag_redraw()


def _copy_newer_tree(src_dir, dst_dir):
    """Copy missing or newer files from src_dir to dst_dir without deleting anything."""
    if not os.path.isdir(src_dir):
        return 0
    os.makedirs(dst_dir, exist_ok=True)
    copied = 0
    for root, _, files in os.walk(src_dir):
        rel = os.path.relpath(root, src_dir)
        out_root = dst_dir if rel == "." else os.path.join(dst_dir, rel)
        os.makedirs(out_root, exist_ok=True)
        for fname in files:
            s_path = os.path.join(root, fname)
            d_path = os.path.join(out_root, fname)
            if (not os.path.exists(d_path)) or (os.path.getmtime(s_path) > os.path.getmtime(d_path) + 2.0):
                try:
                    shutil.copy2(s_path, d_path)
                    copied += 1
                except Exception:
                    pass
    return copied


def _ensure_synced_rig_folders_registered():
    """Merge Blender_Workstation_Sync/rigs and P2Design into rig_folders.json without losing existing folders."""
    folders = load_rig_folders()
    changed = False
    for sub in ("rigs", "P2Design"):
        cand = os.path.normpath(os.path.join(LOCAL_SYNC_ROOT, sub))
        if os.path.isdir(cand):
            if not any(os.path.normcase(os.path.normpath(f)) == os.path.normcase(cand) for f in folders):
                folders.insert(0, cand)
                changed = True
    if changed:
        save_rig_folders(folders)


def _unpack_new_p2design_zips():
    """Unpack any P2Design zip archives locally if not already extracted."""
    p2d = os.path.join(LOCAL_SYNC_ROOT, "P2Design")
    if not os.path.isdir(p2d):
        return
    for fname in os.listdir(p2d):
        if not fname.lower().endswith(".zip"):
            continue
        base = os.path.splitext(fname)[0]
        target_check = os.path.join(p2d, base)
        if os.path.isdir(target_check):
            continue
        zpath = os.path.join(p2d, fname)
        out_dir = p2d if base.lower() == "p2m_library" else target_check
        try:
            with zipfile.ZipFile(zpath, "r") as zf:
                zf.extractall(out_dir)
        except Exception:
            pass


def _finish_drive_sync_on_main_thread():
    msg = _DRIVE_SYNC_STATE.get("pending_message")
    need_refresh = _DRIVE_SYNC_STATE.get("refresh_rigs", False)
    _DRIVE_SYNC_STATE["pending_message"] = None
    _DRIVE_SYNC_STATE["refresh_rigs"] = False

    if need_refresh:
        try:
            _ensure_synced_rig_folders_registered()
            scan_available_rigs(force_refresh=True)
        except Exception:
            pass

    _DRIVE_SYNC_STATE["running"] = False
    _redraw_all_windows()

    if msg:
        wm = getattr(bpy.context, "window_manager", None)
        if not bpy.app.background and wm and len(wm.windows) > 0:
            def _draw_popup(self, context):
                for line in msg.split("\n"):
                    if line.strip():
                        self.layout.label(text=line.strip())
            try:
                wm.popup_menu(_draw_popup, title="JNM Workstation Drive Sync", icon='INFO')
            except Exception:
                print("[JNM Drive Sync]", msg)
        else:
            print("[JNM Drive Sync]", msg)
    return None


def _run_rclone(rclone_exe, args):
    creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    proc = subprocess.run(
        [rclone_exe] + args,
        capture_output=True,
        text=True,
        timeout=900,
        creationflags=creationflags,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _background_drive_sync_worker(mode='TWO_WAY', userpref_path="", jnm_zip_path=""):
    try:
        rclone_exe = find_rclone_exe()
        if not rclone_exe:
            _DRIVE_SYNC_STATE["status"] = "rclone not found!"
            _DRIVE_SYNC_STATE["pending_message"] = (
                "rclone.exe was not found on this machine.\n"
                "Install it with: winget install Rclone.Rclone"
            )
            bpy.app.timers.register(_finish_drive_sync_on_main_thread, first_interval=0.05)
            return

        os.makedirs(LOCAL_SYNC_ROOT, exist_ok=True)
        setup_dir = os.path.join(LOCAL_SYNC_ROOT, "Blender_Setup")
        os.makedirs(setup_dir, exist_ok=True)
        remote_pose_dir = os.path.join(setup_dir, "PoseLibrary")

        notes = []

        # --- PULL PHASE (Drive -> Local, non-destructive --update) ---
        if mode in ('PULL', 'TWO_WAY'):
            _DRIVE_SYNC_STATE["status"] = "Pulling newer files from Drive..."
            rc, out, err = _run_rclone(
                rclone_exe,
                [
                    "copy", f"{DRIVE_REMOTE_NAME}:", LOCAL_SYNC_ROOT,
                    "--update", "--transfers", "3", "--checkers", "4",
                    "--tpslimit", "4", "--drive-chunk-size", "64M",
                ],
            )
            if rc != 0:
                short_err = (err or out or "Unknown rclone error").strip().splitlines()[-1][:100]
                _DRIVE_SYNC_STATE["status"] = f"Pull failed: {short_err[:50]}"
                _DRIVE_SYNC_STATE["pending_message"] = f"Drive Pull failed:\n{short_err}"
                bpy.app.timers.register(_finish_drive_sync_on_main_thread, first_interval=0.05)
                return

            _unpack_new_p2design_zips()
            pulled_poses = _copy_newer_tree(remote_pose_dir, POSE_LIB_DIR)
            if pulled_poses:
                notes.append(f"Pulled {pulled_poses} pose file(s)")
            _DRIVE_SYNC_STATE["refresh_rigs"] = True
            notes.append("Pulled latest rigs & setup from Google Drive")

        # --- PUSH PHASE (Local -> Drive, non-destructive --update) ---
        if mode in ('PUSH', 'TWO_WAY'):
            _DRIVE_SYNC_STATE["status"] = "Staging local setup & poses..."
            if userpref_path and os.path.exists(userpref_path):
                dst_pref = os.path.join(setup_dir, "userpref.blend")
                if (not os.path.exists(dst_pref)) or (os.path.getmtime(userpref_path) > os.path.getmtime(dst_pref) + 2.0):
                    try:
                        shutil.copy2(userpref_path, dst_pref)
                    except Exception:
                        pass

            if jnm_zip_path and os.path.exists(jnm_zip_path):
                dst_zip = os.path.join(setup_dir, "JNM_AnimTools.zip")
                if (not os.path.exists(dst_zip)) or (os.path.getmtime(jnm_zip_path) > os.path.getmtime(dst_zip) + 2.0):
                    try:
                        shutil.copy2(jnm_zip_path, dst_zip)
                    except Exception:
                        pass

            pushed_poses = _copy_newer_tree(POSE_LIB_DIR, remote_pose_dir)
            if pushed_poses:
                notes.append(f"Staged {pushed_poses} pose file(s)")

            _DRIVE_SYNC_STATE["status"] = "Pushing newer files to Drive..."
            rc, out, err = _run_rclone(
                rclone_exe,
                [
                    "copy", LOCAL_SYNC_ROOT, f"{DRIVE_REMOTE_NAME}:",
                    "--update", "--transfers", "3", "--checkers", "4",
                    "--tpslimit", "4", "--drive-chunk-size", "64M",
                ],
            )
            if rc != 0:
                short_err = (err or out or "Unknown rclone error").strip().splitlines()[-1][:100]
                _DRIVE_SYNC_STATE["status"] = f"Push failed: {short_err[:50]}"
                _DRIVE_SYNC_STATE["pending_message"] = f"Drive Push failed:\n{short_err}"
                bpy.app.timers.register(_finish_drive_sync_on_main_thread, first_interval=0.05)
                return

            notes.append("Pushed newer rigs, poses & setup to Google Drive")

        _DRIVE_SYNC_STATE["status"] = f"Synced ({mode.replace('_', '-').title()})!"
        _DRIVE_SYNC_STATE["pending_message"] = (
            "Workstation Drive Sync complete!\n"
            + "\n".join(f"• {n}" for n in notes)
        )
        bpy.app.timers.register(_finish_drive_sync_on_main_thread, first_interval=0.05)

    except Exception as e:
        _DRIVE_SYNC_STATE["status"] = f"Sync error: {str(e)[:55]}"
        _DRIVE_SYNC_STATE["pending_message"] = f"Workstation Drive Sync error:\n{e}"
        bpy.app.timers.register(_finish_drive_sync_on_main_thread, first_interval=0.05)


class JNM_OT_sync_workstation_drive(Operator):
    """1-Click Sync your Blender Workstation (Rigs, P2Design, PoseLibrary & Setup) with Google Drive via rclone"""
    bl_idname = "jnm_anim.sync_workstation_drive"
    bl_label = "Sync Workstation (Google Drive)"
    bl_options = {'REGISTER'}

    mode: EnumProperty(
        name="Sync Mode",
        items=[
            ('TWO_WAY', "2-Way Sync (Pull + Push Newer)", "Safely merges newer files both ways without deleting anything"),
            ('PULL', "Pull from Drive", "Download newer rigs, poses & setup from Google Drive"),
            ('PUSH', "Push to Drive", "Upload newer rigs, poses & setup to Google Drive"),
        ],
        default='TWO_WAY',
        options={'SKIP_SAVE'},
    )

    def execute(self, context):
        if _DRIVE_SYNC_STATE["running"]:
            self.report({'INFO'}, f"Drive sync already running: {_DRIVE_SYNC_STATE['status']}")
            return {'FINISHED'}

        _DRIVE_SYNC_STATE["running"] = True
        _DRIVE_SYNC_STATE["last_mode"] = self.mode
        _DRIVE_SYNC_STATE["status"] = f"Starting {self.mode.replace('_', '-').title()} sync..."
        _redraw_all_windows()

        # Gather Blender paths on main thread before spawning worker
        cfg_dir = bpy.utils.user_resource('CONFIG')
        userpref_path = os.path.join(cfg_dir, "userpref.blend") if cfg_dir else ""
        jnm_zip_path = os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender", "scripts", "JNM_AnimTools.zip")

        if bpy.app.background:
            _background_drive_sync_worker(
                mode=self.mode,
                userpref_path=userpref_path,
                jnm_zip_path=jnm_zip_path,
            )
            _finish_drive_sync_on_main_thread()
        else:
            t = threading.Thread(
                target=_background_drive_sync_worker,
                kwargs={
                    "mode": self.mode,
                    "userpref_path": userpref_path,
                    "jnm_zip_path": jnm_zip_path,
                },
                daemon=True,
            )
            t.start()

        self.report({'INFO'}, f"Workstation Drive Sync ({self.mode}) started in background...")
        return {'FINISHED'}


class JNM_OT_open_workstation_sync_folder(Operator):
    """Open the local Blender_Workstation_Sync folder in File Explorer"""
    bl_idname = "jnm_anim.open_workstation_sync_folder"
    bl_label = "Open Workstation Sync Folder"
    bl_options = {'REGISTER'}

    def execute(self, context):
        os.makedirs(LOCAL_SYNC_ROOT, exist_ok=True)
        try:
            os.startfile(LOCAL_SYNC_ROOT)
        except Exception as e:
            self.report({'WARNING'}, f"Could not open folder: {e}")
        return {'FINISHED'}


def draw_topbar_drive_sync_menu_item(self, context):
    layout = self.layout
    op = layout.operator(
        "jnm_anim.sync_workstation_drive",
        text="Sync Workstation (Google Drive)",
        icon='URL',
    )
    op.mode = 'TWO_WAY'


classes = (
    JNM_OT_sync_workstation_drive,
    JNM_OT_open_workstation_sync_folder,
)


def _attach_to_maya_help_menu():
    mt = getattr(bpy.types, "ALLSET_MT_MainHelpMenu", None)
    if mt is not None:
        try:
            mt.remove(draw_topbar_drive_sync_menu_item)
        except Exception:
            pass
        try:
            mt.append(draw_topbar_drive_sync_menu_item)
        except Exception:
            pass
    return None


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_edit.append(draw_topbar_drive_sync_menu_item)
    bpy.types.TOPBAR_MT_help.append(draw_topbar_drive_sync_menu_item)
    _attach_to_maya_help_menu()
    if not bpy.app.timers.is_registered(_attach_to_maya_help_menu):
        bpy.app.timers.register(_attach_to_maya_help_menu, first_interval=1.8)


def unregister():
    try:
        if bpy.app.timers.is_registered(_attach_to_maya_help_menu):
            bpy.app.timers.unregister(_attach_to_maya_help_menu)
    except Exception:
        pass
    for mt_name in ("TOPBAR_MT_edit", "TOPBAR_MT_help", "ALLSET_MT_MainHelpMenu"):
        mt = getattr(bpy.types, mt_name, None)
        if mt is not None:
            try:
                mt.remove(draw_topbar_drive_sync_menu_item)
            except Exception:
                pass
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

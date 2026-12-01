# ##### BEGIN GPL LICENSE BLOCK #####
#
#  JNM 1-Click Sync / Updater for Maya Workflow Kit (5hyuns/maya-workflow-kit-for-blender)
#  - Checks GitHub Releases (5hyuns/maya-workflow-kit-for-blender/releases/latest)
#  - Compares against currently installed `allset` version in Blender's user_default extensions
#  - Downloads the latest maya-workflow-kit-*.zip in a background thread (non-blocking!)
#  - Installs over the existing extension (preserving shelves, hotkeys, and Maya kit settings)
#  - Accessible from:
#      1. Top Menu: Edit -> Sync Maya Workflow Kit (GitHub)
#      2. Top Menu: Help -> Sync Maya Workflow Kit (GitHub)
#      3. JNM Anim Sidebar & ~ Popup HUD -> ? / Setup Tab
#      4. F3 Search -> "Sync Maya Workflow Kit"
#
# ##### END GPL LICENSE BLOCK #####

import os
import re
import json
import threading
import subprocess
import urllib.request
import bpy
from bpy.types import Operator
from bpy.props import BoolProperty

MWK_API_URL = "https://api.github.com/repos/5hyuns/maya-workflow-kit-for-blender/releases/latest"
MWK_DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Projects", "animation", "Blender", "extensions", "maya-workflow-kit")

_SYNC_STATE = {
    "running": False,
    "status": "Idle",
    "latest_tag": "",
    "installed_version": "",
    "pending_zip": None,
    "pending_tag": None,
    "pending_message": None,
    "pending_level": "INFO",
}


def get_installed_mwk_version():
    """Read the installed Maya Workflow Kit (`allset`) version from blender_manifest.toml."""
    try:
        user_ext = bpy.utils.user_resource('EXTENSIONS', path=os.path.join("user_default", "allset"))
        manifest_path = os.path.join(user_ext, "blender_manifest.toml") if user_ext else ""
        if manifest_path and os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as f:
                content = f.read()
            m = re.search(r'^\s*version\s*=\s*"([^"]+)"', content, re.MULTILINE)
            if m:
                return m.group(1).strip()
    except Exception:
        pass
    return "Not Installed"


def _parse_ver_tuple(ver_str):
    cleaned = ver_str.lstrip("vV").strip()
    parts = re.findall(r'\d+', cleaned)
    return tuple(int(p) for p in parts) if parts else (0,)


def _redraw_all_windows():
    wm = getattr(bpy.context, "window_manager", None)
    if not wm:
        return
    for win in wm.windows:
        if win.screen:
            for area in win.screen.areas:
                area.tag_redraw()


def _finish_install_on_main_thread():
    """Runs on Blender's main thread via bpy.app.timers once background download finishes."""
    zip_path = _SYNC_STATE.get("pending_zip")
    tag = _SYNC_STATE.get("pending_tag") or ""
    msg = _SYNC_STATE.get("pending_message")

    _SYNC_STATE["pending_zip"] = None
    _SYNC_STATE["pending_tag"] = None
    _SYNC_STATE["pending_message"] = None

    if zip_path and os.path.exists(zip_path):
        _SYNC_STATE["status"] = f"Installing {tag}..."
        _redraw_all_windows()
        installed_ok = False
        err_detail = ""

        # Method 1: Native Blender 5.x extension install operator
        if hasattr(bpy.ops, "extensions") and hasattr(bpy.ops.extensions, "package_install_files"):
            try:
                res = bpy.ops.extensions.package_install_files(
                    filepath=zip_path,
                    repo='user_default',
                    enable_on_install=True,
                    overwrite=True,
                )
                if 'FINISHED' in res:
                    installed_ok = True
            except Exception as e:
                err_detail = str(e)

        # Method 2: Fallback via Blender CLI subprocess (preserves all settings/shelves)
        if not installed_ok:
            try:
                proc = subprocess.run(
                    [
                        bpy.app.binary_path,
                        "--command", "extension", "install-file",
                        "-r", "user_default", "--enable", zip_path,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if proc.returncode == 0:
                    installed_ok = True
                else:
                    err_detail = proc.stderr.strip() or proc.stdout.strip()
            except Exception as e:
                err_detail = str(e)

        if installed_ok:
            new_ver = get_installed_mwk_version()
            _SYNC_STATE["installed_version"] = new_ver
            _SYNC_STATE["status"] = f"Updated to v{new_ver}! (Restart Blender if UI needs refresh)"
            msg = f"Maya Workflow Kit synced to v{new_ver}! Shelves & settings kept. Restart Blender if any UI menus need refresh."
        else:
            _SYNC_STATE["status"] = f"Install failed: {err_detail[:80]}"
            msg = f"Maya Workflow Kit download succeeded, but install failed: {err_detail}"

    _SYNC_STATE["running"] = False
    _redraw_all_windows()

    # Show clean popup notification to the user (only when GUI window is active!)
    if msg:
        wm = getattr(bpy.context, "window_manager", None)
        if not bpy.app.background and wm and len(wm.windows) > 0:
            def _draw_popup(self, context):
                for line in msg.split(". "):
                    if line.strip():
                        self.layout.label(text=line.strip())
            try:
                wm.popup_menu(_draw_popup, title="JNM Sync: Maya Workflow Kit", icon='INFO')
            except Exception:
                print("[JNM Sync MWK]", msg)
        else:
            print("[JNM Sync MWK]", msg)

    return None


def _background_sync_worker(force_reinstall=False):
    try:
        installed = get_installed_mwk_version()
        _SYNC_STATE["installed_version"] = installed
        _SYNC_STATE["status"] = "Checking GitHub releases..."

        req = urllib.request.Request(
            MWK_API_URL,
            headers={
                "User-Agent": "JNM-AnimTools-Blender-Sync",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            release = json.loads(resp.read().decode("utf-8"))

        tag = release.get("tag_name", "").strip()
        _SYNC_STATE["latest_tag"] = tag

        asset = None
        for a in release.get("assets", []):
            name = a.get("name", "")
            if name.startswith("maya-workflow-kit-") and name.endswith(".zip") and not name.endswith("-legacy.zip"):
                asset = a
                break

        if not asset:
            _SYNC_STATE["status"] = f"No .zip found in {tag}"
            _SYNC_STATE["pending_message"] = f"Could not find maya-workflow-kit-*.zip in release {tag}."
            bpy.app.timers.register(_finish_install_on_main_thread, first_interval=0.05)
            return

        installed_tup = _parse_ver_tuple(installed) if installed != "Not Installed" else (0,)
        latest_tup = _parse_ver_tuple(tag)

        if not force_reinstall and installed != "Not Installed" and installed_tup >= latest_tup:
            _SYNC_STATE["status"] = f"Up to date (v{installed})"
            _SYNC_STATE["pending_message"] = f"Maya Workflow Kit is already up to date (v{installed}). Hold Shift or click Force Re-Sync to reinstall anyway."
            bpy.app.timers.register(_finish_install_on_main_thread, first_interval=0.05)
            return

        os.makedirs(MWK_DOWNLOAD_DIR, exist_ok=True)
        zip_path = os.path.join(MWK_DOWNLOAD_DIR, asset["name"])

        if not os.path.exists(zip_path) or force_reinstall:
            _SYNC_STATE["status"] = f"Downloading {tag}..."
            dl_req = urllib.request.Request(
                asset["browser_download_url"],
                headers={"User-Agent": "JNM-AnimTools-Blender-Sync"},
            )
            with urllib.request.urlopen(dl_req, timeout=120) as dl_resp, open(zip_path, "wb") as out_f:
                out_f.write(dl_resp.read())

        _SYNC_STATE["pending_zip"] = zip_path
        _SYNC_STATE["pending_tag"] = tag
        bpy.app.timers.register(_finish_install_on_main_thread, first_interval=0.05)

    except Exception as e:
        _SYNC_STATE["status"] = f"Sync error: {str(e)[:60]}"
        _SYNC_STATE["pending_message"] = f"Failed to sync Maya Workflow Kit from GitHub: {e}"
        bpy.app.timers.register(_finish_install_on_main_thread, first_interval=0.05)


class JNM_OT_sync_maya_workflow_kit(Operator):
    """1-Click Download & Sync the latest Maya Workflow Kit for Blender release from GitHub (keeps shelves, hotkeys, and settings!)"""
    bl_idname = "jnm_anim.sync_maya_workflow_kit"
    bl_label = "Sync Maya Workflow Kit (Latest GitHub)"
    bl_options = {'REGISTER'}

    force_reinstall: BoolProperty(
        name="Force Re-Install",
        description="Re-download and re-install even if the latest version is already installed",
        default=False,
        options={'SKIP_SAVE'},
    )

    def invoke(self, context, event):
        if event and event.shift:
            self.force_reinstall = True
        return self.execute(context)

    def execute(self, context):
        if _SYNC_STATE["running"]:
            self.report({'INFO'}, f"Maya Workflow Kit sync already in progress: {_SYNC_STATE['status']}")
            return {'FINISHED'}

        _SYNC_STATE["running"] = True
        _SYNC_STATE["status"] = "Checking GitHub..."
        _redraw_all_windows()

        # In headless/background test mode, run synchronously; in GUI mode, run in background thread!
        if bpy.app.background:
            _background_sync_worker(force_reinstall=self.force_reinstall)
            _finish_install_on_main_thread()
        else:
            t = threading.Thread(
                target=_background_sync_worker,
                kwargs={"force_reinstall": self.force_reinstall},
                daemon=True,
            )
            t.start()

        self.report({'INFO'}, "Checking GitHub for the latest Maya Workflow Kit release...")
        return {'FINISHED'}


def draw_topbar_sync_menu_item(self, context):
    layout = self.layout
    layout.separator()
    ver = get_installed_mwk_version()
    lbl = f"Sync Maya Workflow Kit (v{ver})" if ver != "Not Installed" else "Install Maya Workflow Kit (GitHub)"
    layout.operator("jnm_anim.sync_maya_workflow_kit", text=lbl, icon='FILE_REFRESH')


classes = (
    JNM_OT_sync_maya_workflow_kit,
)


def _attach_to_maya_help_menu():
    """Safely append our Sync menu item into Maya Workflow Kit's Help menu (ALLSET_MT_MainHelpMenu) when Maya Mode is active."""
    mt = getattr(bpy.types, "ALLSET_MT_MainHelpMenu", None)
    if mt is not None:
        try:
            mt.remove(draw_topbar_sync_menu_item)
        except Exception:
            pass
        try:
            mt.append(draw_topbar_sync_menu_item)
        except Exception:
            pass
    return None


def register():
    _SYNC_STATE["installed_version"] = get_installed_mwk_version()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_edit.append(draw_topbar_sync_menu_item)
    bpy.types.TOPBAR_MT_help.append(draw_topbar_sync_menu_item)
    # Also hook into Maya Workflow Kit's Help menu once all extensions have registered
    _attach_to_maya_help_menu()
    if not bpy.app.timers.is_registered(_attach_to_maya_help_menu):
        bpy.app.timers.register(_attach_to_maya_help_menu, first_interval=1.5)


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
                mt.remove(draw_topbar_sync_menu_item)
            except Exception:
                pass
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

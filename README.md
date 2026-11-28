# JNM AnimTools — Blender Animator Workstation Suite (v2.2)

**Author:** Jose N. Molina ([jnmolina.com](http://jnmolina.com) • [@jnmolina](https://github.com/jnmolina))  
**Co-Engineered & Built With:** **Antigravity** (Google DeepMind Agentic AI Assistant)  
**Compatibility:** Blender `3.3`, `3.6`, `4.0`, `4.x`, `5.0`, `5.3+` (Supports both Legacy Actions and Blender 5.x+ Layered Actions / `channelbags`)

---

## Overview

**JNM AnimTools for Blender** is a complete Maya-inspired character animation workstation and tool suite for Blender, evolving Jose N. Molina's original Autodesk Maya toolset (`JNM Keys`, `JNM FindTime`, `JNM MoveKeys`, `JNM ReTime`, `JNM SetSelect`, `JNM MoTrails`) into a single, zero-clutter Blender add-on.

> **Built with Antigravity:**  
> This Blender Animator Workstation Suite was designed, architected, and implemented in collaboration with **Antigravity** (Google DeepMind's agentic AI coding assistant), featuring live Blender 5.3 integration, cross-version F-Curve compatibility, exact De Casteljau cubic-Bezier curve subdivision, and custom GPU 2D screen-space video reference overlays.

---

## Core Modules & Features

### 1. Left-Hand Animator Keymap & Axis-Lock Gizmos (`operators_gizmodal.py`, `keymap_setup.py`)
All essential posing, timing, and camera navigation keys live under your **left hand** so your right hand never leaves the mouse or tablet pen:

| Shortcut | Function | Behavior |
| :--- | :--- | :--- |
| **`W` / `E` / `R`** | **Move / Rotate / Scale Gizmo + Axis Lock** | Activates the visual 3D Gizmo. Tap **`X` / `Y` / `Z`** (or `Shift + X/Y/Z` for plane lock) within 1.75s to enter instant axis-constrained modal transform, or hold **`W` / `E` / `R` + drag mouse**! (`E -> E` triggers Trackball rotate). |
| **`Q`** | **Box Select Tool** | Switches back to clean Box Select mode. |
| **`Alt + W / E / R / Q`** | **Reset Move / Rotate / Scale / All** | Resets selected bones/objects back to rest pose and auto-updates keyframes on the current frame. |
| **`1` / `2`** | **Flip Prev / Next Keyframe (3D + 2D)** | Left-hand keyframe flipping across both 3D rig keyframes and 2D sketch drawings (`Alt + 1` / `Alt + 2` flips strictly through 2D sketch keys). |
| **`3` / `4`** | **Step Prev / Next Frame** | Left-hand frame-by-frame stepping (hold to scrub; `Alt + MouseWheel` also scrubs frames). |
| **`S`** | **Set Keyframe** | Immediately sets a keyframe on active Keying Set or LocRotScale channels without popup menus. |
| **`Z`** | **Cut Curve Keyframe (0% Distortion)** | Uses **De Casteljau cubic-Bezier subdivision** (`fcurve_utils.py`) to insert a keyframe on existing F-Curves **without altering the curve shape or neighboring tangents** (`0.0000` curve error). |
| **`Shift + 1` / `Shift + 2`** | **JNM MoveKeys (`<<<` / `>>>`)** | Nudges selected keys (or key at playhead) Left/Right by your active Step (`1s`, `2s`, `3s`, `4s`, or Custom). If on an empty frame, **magnet-pulls** the next/previous keyframe to the playhead. |
| **`C`** | **Flip Shot Cam $\leftrightarrow$ Nav Cam** | Toggles active 3D Viewport between **Shot Cam** (locked camera, clean overlays OFF, Ref HUD hidden) and **Nav Cam** (free perspective, rig controls & gizmos ON). |
| **`Alt + V`** | **Toggle 3-View $\leftrightarrow$ 1-View Layout** | 2-way toggle between **`[Shot Cam (Left) | Nav Cam (Right)] + [Graph Editor (Bottom)]`** and a single full-width 3D Viewport above the Graph Editor. |
| **`~` (Tilde)** | **JNM Floating Workstation HUD** | Pops up the tabbed JNM Animator Workstation right under your cursor. |
| **`Alt + LMB / MMB / RMB`** | **Maya Orbit / Pan / Dolly Zoom** | Tumbles around your last selected bone/object (`use_rotate_around_active = True`) in both 3D View and Graph Editor. |

---

### 2. JNM Timing, FindTime, MoveKeys, ReTime & SetSelect (`operators_timing.py`)
* **Quick Timing Bar (`1s` | `2s` | `3s` | `4s` | `Custom Step`):**
  * **JNM ReTime:** Evenly spaces selected keyframes onto `1s`, `2s`, `3s`, `4s`, or any custom frame step starting from the first selected key.
  * **JNM SetSelect:** Bakes curve-preserving keys every $N$ frames between selected keys, or selects every $N$-th keyframe to thin out dense curves.
  * **Non-Destructive Stepped Preview:** Preview smooth curves on `2s`, `3s`, or `4s` using F-Curve Stepped modifiers, and return to `Smooth 1s` in one click.
* **JNM FindTime (`1/4` | `1/3` | `1/2` | `2/3` | `3/4`):**
  * Jumps the playhead to the exact fractional breakdown frame between the previous and next keyframe (or playback range) with an optional **`Auto-Key`** toggle.

---

### 3. Maya Graph Editor Tangents & JNM Curve Shapers (`operators_graph.py`)
* **1-Click Maya Graph Editor Setup (`Frame & Norm` / `Shift + A`):** Enables Auto-Normalization, Only Selected Keyframe Handles, and Auto-Clamped (Plateau) default tangents.
* **Maya Tangent & Handle Shelf (In Graph Editor Header & Sidebar):**
  * **`Plateau`** (`AUTO_CLAMPED`), **`Spline`** (`AUTO`), **`Linear`**, **`Stepped`** (`CONSTANT`)
  * **`Flatten 0°`** (zero-slope hold), **`Break`** (`FREE` handles), **`Unify`** (`ALIGNED` handles), and **`Euler Fix`** (360° gimbal discontinuity filter).
* **JNM Breakdown & Curve Shapers:**
  * Quick breakdown preset buttons (`-20%` overshoot, `25%`, `33%`, `50%`, `67%`, `75%`, `+20%` overshoot) + **Live Breakdown Slider**.
  * **`Ease In`**, **`Ease Out`**, **`Soften`**, **`Amplify`**, and **`Smooth`** curve filters.

---

### 4. JNM RefViewer — Screen-Pinned Video Reference, 3x3 Grid & `.bmk` Bookmarks (`operators_reference.py`)
* **Screen-Pinned Nav Cam GPU HUD:** Draws your reference video/image in 2D screen space (`SpaceView3D.draw_handler_add`) so it **stays 100% locked to your screen corner while you orbit, pan, and zoom your Perspective Nav Cam**!
* **3x3 Visual Screen Placement Grid + Free Viewport Drag:** Snap the reference HUD to any of the 9 screen zones (`↖ Top-L`, `↑ Top-C`, `↗ Top-R`, `← Mid-L`, `✛ Center`, `→ Mid-R`, `↙ Bot-L`, `↓ Bot-C`, `↘ Bot-R`), **`Full 45% Overlay`**, or click **`Free Drag X/Y in Viewport`** to slide and scroll-resize it interactively.
* **Designated Shot Cam Exclusion (`Hide Ref in Shot Cam`):** Designate your Shot Camera so the Reference HUD and `JNM_Ref_Cam` are automatically hidden whenever you view or playblast through your Shot Cam.
* **Dedicated 2-Panel `[Ref Cam | Nav Cam]` Layout:** One-click side-by-side layout using an isolated `JNM_Ref_Cam` (`use_local_camera = True`).
* **Native `.bmk` Bookmark Sync:** Automatically imports, flips between (`< Prev` / `Next >`), displays clickable frame pills (`f1`, `f3`, `f6`...), and exports `.bmk` bookmark files.

---

### 5. JNM SpaceSwitch & Gimbal Lock Fixer (`operators_reparent_gimbal.py`)
* **Dynamic Parent Constraint (`Parent to Last Selected`):**
  * Uses a direct `CHILD_OF` constraint with **`[x] Keep Offset`**, **`[x] Keep Anim`**, and **`[x] Bake 1s`**, allowing you to freely animate both the parent AND the child.
  * **Live Channel & Axis Matrix:** Toggle **`Translate`**, **`Rotate`**, and **`Scale`** plus individual **`X` / `Y` / `Z`** axes in real time.
* **World & Aim / Overlap Locators:** Pin planted feet/hands to World Locators or spawn Aim/Overlap target locators for tails, heads, and weapons, then **`Bake Back to Rig & Remove Parent/Locators`** in one click.
* **Lossless Rotation Order Converter & Auto-Gimbal Detector:** Converts any animated control's Rotation Order (`XYZ`, `ZXY`, `YZX`, `YXZ`, `XZY`, `ZYX`, `Quaternion`, or **`Auto-Best`**) while mathematically recalculating every keyframe so your 3D poses never change.

---

### 6. 1-Click character Rig Spawner, 2D Pose Draw-Over & JNM PoseLib (`operators_rigs_poses.py`, `operators_layout.py`)
* **1-Click Rig Spawner:** Scans your rig folders, imports via **Append** or **Reference (Link + Library Override)**, hides widget/metarig clutter, locks character geometry selection (`hide_select = True`) so you only click controls, and enters **Multi-Object Pose Mode**.
* **2D Pose Draw-Over:** Toggle the 2D Sketch Pen (or hold `D + LMB`), insert blank 2D keyframes, toggle Green/Blue Onion Skinning, view clickable 2D Keyframe pills (`f1`, `f5`...), or toggle the dedicated **2D Timeline**.
* **JNM PoseLib:** Copy, Paste, **Paste Flipped (`L <-> R`)**, **Mirror Pose in Place**, or save persistent JSON poses and blend them from `0%` to `125%`.

---

### 7. JNM Studio Lighting, Performance Mode Toggle & 1-Click MP4 Playblast / Final Render (`operators_lighting_render.py`)
* **Always-Visible Performance vs. Look Toggle (`[⚡ Fast Anim (60fps)]` $\leftrightarrow$ `[✨ Nice Studio Look]`):**
  * **Fast Anim Mode:** Switches viewports to clean Solid Studio + Cavity shading, enables Render Simplify (`Max Subdiv = 0` in viewport) and `Frame Drop` sync for smooth 60 FPS animation playback.
  * **Nice Studio Look:** Automatically builds a 3-Point Studio Lighting Rig aimed at your character, enables EEVEE Raytracing, Soft Shadows, and Fast GI, and switches viewports to live Rendered mode.
* **1-Click Studio Lighting & Curved Backdrop Presets:**
  * **`Classic 3-Point`** (Warm Key + Cool Soft Fill + Crisp Back Rim), **`Golden Sunset`**, **`Hero Rim Glow`**, and **`Clean Daylight`**.
  * Includes a live **`Rotate Lights 360°`** turntable slider, **`Brightness`** multiplier, and a non-selectable **`Curved Studio Floor Backdrop`** so your character casts grounded contact shadows.
* **1-Click MP4 Video Output (Zero Blender Output Setup Needed):**
  * Automatically configures H.264 `.mp4` output to `shots/renders/`.
  * **`[🎬 1-Click Fast Playblast (.mp4)]`:** Temporarily hides rig bones/gizmos/HUDs, captures a clean viewport MP4 playblast in seconds, restores your controls, and opens the finished MP4 video!
  * **`[✨ 1-Click Nice Studio Render (.mp4)]`:** Renders the full EEVEE Studio-Lit MP4 animation.

---

## How to Install in Any Future Version of Blender

### Option A: Install via Blender Preferences (`.zip`)
1. Download or locate **`Blender/JNM_AnimTools.zip`** from this repository.
2. In Blender, open **`Edit -> Preferences -> Add-ons`**.
3. Click the top-right dropdown arrow (or `Install...`) -> **`Install from Disk...`** and select **`JNM_AnimTools.zip`**.
4. Enable **`Animation: JNM AnimTools (Animator Workstation Suite)`** and save preferences!

### Option B: Direct Copy to Blender's Add-ons Folder (Windows PowerShell)
Run this one-liner in PowerShell (replace `5.3` with any future Blender version such as `5.4` or `6.0`):

```powershell
Copy-Item -Path ".\Blender\JNM_AnimTools" -Destination "$env:APPDATA\Blender Foundation\Blender\5.3\scripts\addons\JNM_AnimTools" -Recurse -Force
```

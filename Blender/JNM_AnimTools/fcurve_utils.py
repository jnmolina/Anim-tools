# ##### BEGIN GPL LICENSE BLOCK #####
#
#  Cross-Version Blender F-Curve & Keyframe Utilities (Blender 3.3 - 5.3+)
#  Supports both Legacy Action (action.fcurves) and Layered Action (Blender 5.0+ channelbags)
#
# ##### END GPL LICENSE BLOCK #####

import bpy


def get_action_fcurves(action, slot=None):
    """Return a list of all FCurves in an Action across Blender 3.x, 4.x, and 5.x+."""
    if not action:
        return []
    # Legacy Blender 3.x / 4.x API
    if hasattr(action, "fcurves") and action.fcurves is not None:
        try:
            return list(action.fcurves)
        except Exception:
            pass
    # Blender 5.0+ Layered Action API
    fcurves = []
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", []):
                if slot is not None and hasattr(strip, "channelbag"):
                    try:
                        cb = strip.channelbag(slot)
                        if cb and hasattr(cb, "fcurves"):
                            fcurves.extend(cb.fcurves)
                            continue
                    except Exception:
                        pass
                if hasattr(strip, "channelbags"):
                    for cb in strip.channelbags:
                        if hasattr(cb, "fcurves"):
                            fcurves.extend(cb.fcurves)
    return fcurves


def get_context_fcurves(context, only_visible=False, only_selected_channels=False, only_selected_keys=False):
    """
    Retrieve relevant FCurves from the current context (selected objects / active pose bones).
    Works seamlessly in VIEW_3D, GRAPH_EDITOR, and DOPESHEET_EDITOR across Blender 3.3 - 5.3+.
    """
    # Try native context lists first if in Graph Editor / Dope Sheet
    fcurves = []
    if only_visible and hasattr(context, "visible_fcurves") and context.visible_fcurves:
        fcurves = list(context.visible_fcurves)
    elif hasattr(context, "editable_fcurves") and context.editable_fcurves:
        fcurves = list(context.editable_fcurves)

    if not fcurves:
        objs = list(getattr(context, "selected_objects", []) or [])
        active = getattr(context, "active_object", None)
        if active and active not in objs:
            objs.append(active)

        seen = set()
        for obj in objs:
            if not obj or not getattr(obj, "animation_data", None):
                continue
            act = obj.animation_data.action
            if not act:
                continue
            slot = getattr(obj.animation_data, "action_slot", None)
            obj_fcs = get_action_fcurves(act, slot=slot)

            # Filter to selected pose bones if in Pose Mode
            if obj.type == "ARMATURE" and obj.mode == "POSE":
                sel_bones = getattr(context, "selected_pose_bones", None)
                if sel_bones:
                    bone_prefixes = tuple(f'pose.bones["{b.name}"]' for b in sel_bones)
                    filtered = [fc for fc in obj_fcs if fc.data_path.startswith(bone_prefixes)]
                    if filtered:
                        obj_fcs = filtered

            for fc in obj_fcs:
                if fc.as_pointer() not in seen and not fc.lock:
                    seen.add(fc.as_pointer())
                    fcurves.append(fc)

    if only_selected_channels:
        sel_ch = [fc for fc in fcurves if getattr(fc, "select", False)]
        if sel_ch:
            fcurves = sel_ch

    if only_selected_keys:
        fcurves = [
            fc for fc in fcurves
            if any(kp.select_control_point for kp in fc.keyframe_points)
        ]

    return fcurves


def get_target_fcurves(context):
    """
    Smart target curve resolution (mirrors Morgan Loomis ml_utilities & JNM Maya tools):
    1. If any FCurves have selected keyframes, operate on those curves.
    2. Else if any channels are selected in the channel list, operate on those channels.
    3. Else operate on all unlocked curves of selected objects / selected pose bones.
    """
    all_fcs = get_context_fcurves(context)
    with_sel_keys = [
        fc for fc in all_fcs
        if any(kp.select_control_point for kp in fc.keyframe_points)
    ]
    if with_sel_keys:
        return with_sel_keys, True

    with_sel_chan = [fc for fc in all_fcs if getattr(fc, "select", False)]
    if with_sel_chan:
        return with_sel_chan, False

    return all_fcs, False


def get_all_key_frames_sorted(fcurves, selected_only=False):
    """Return sorted unique integer/float frame timestamps across given FCurves."""
    frames = set()
    for fc in fcurves:
        for kp in fc.keyframe_points:
            if not selected_only or kp.select_control_point:
                frames.add(round(kp.co.x, 4))
    return sorted(frames)


def solve_cubic_bezier_t(x0, x1, x2, x3, target_x):
    """Solve B_x(t) = target_x for t in [0, 1] using 32-step binary search (monotonic time axis)."""
    if target_x <= x0:
        return 0.0
    if target_x >= x3:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(32):
        t = 0.5 * (lo + hi)
        u = 1.0 - t
        bx = (u * u * u * x0) + (3.0 * u * u * t * x1) + (3.0 * u * t * t * x2) + (t * t * t * x3)
        if bx < target_x:
            lo = t
        else:
            hi = t
    return 0.5 * (lo + hi)


def insert_key_preserve_curve_on_fcurve(fc, frame, select_new=True):
    """
    Insert a keyframe on `fc` at `frame` by subdividing the active segment using De Casteljau's
    algorithm so the curve shape and tangent handles do NOT change at all (Maya Insert Key / i+MMB).
    """
    kps = fc.keyframe_points
    n = len(kps)
    if n == 0:
        kp = kps.insert(frame, 0.0, options={'FAST'})
        kp.select_control_point = select_new
        fc.update()
        return True

    # Check if key already exists at `frame`
    for kp in kps:
        if abs(kp.co.x - frame) < 1e-3:
            kp.select_control_point = select_new
            return True

    # Before first key or after last key: evaluate and insert
    if frame < kps[0].co.x or frame > kps[-1].co.x:
        val = fc.evaluate(frame)
        kp = kps.insert(frame, val, options={'FAST'})
        kp.select_control_point = select_new
        fc.update()
        return True

    # Find segment [i, i+1] containing `frame`
    seg_idx = -1
    for i in range(n - 1):
        if kps[i].co.x < frame < kps[i + 1].co.x:
            seg_idx = i
            break

    if seg_idx == -1:
        return False

    kp0 = kps[seg_idx]
    kp1 = kps[seg_idx + 1]
    interp = kp0.interpolation

    if interp == 'CONSTANT':
        val = kp0.co.y
        kp_new = kps.insert(frame, val, options={'FAST'})
        kp_new.interpolation = 'CONSTANT'
        kp_new.select_control_point = select_new
        fc.update()
        return True

    if interp == 'LINEAR':
        val = fc.evaluate(frame)
        kp_new = kps.insert(frame, val, options={'FAST'})
        kp_new.interpolation = 'LINEAR'
        kp_new.select_control_point = select_new
        fc.update()
        return True

    # Cubic Bezier De Casteljau Subdivision
    p0 = (kp0.co.x, kp0.co.y)
    p1 = (kp0.handle_right.x, kp0.handle_right.y)
    p2 = (kp1.handle_left.x, kp1.handle_left.y)
    p3 = (kp1.co.x, kp1.co.y)

    # Prevent horizontal handle overshoot if handles exceed segment X span
    dx = p3[0] - p0[0]
    if dx > 1e-5:
        if (p1[0] - p0[0]) + (p3[0] - p2[0]) > dx:
            scale = dx / ((p1[0] - p0[0]) + (p3[0] - p2[0]))
            p1 = (p0[0] + (p1[0] - p0[0]) * scale, p0[1] + (p1[1] - p0[1]) * scale)
            p2 = (p3[0] - (p3[0] - p2[0]) * scale, p3[1] - (p3[1] - p2[1]) * scale)

    t = solve_cubic_bezier_t(p0[0], p1[0], p2[0], p3[0], frame)
    u = 1.0 - t

    q0 = (u * p0[0] + t * p1[0], u * p0[1] + t * p1[1])
    q1 = (u * p1[0] + t * p2[0], u * p1[1] + t * p2[1])
    q2 = (u * p2[0] + t * p3[0], u * p2[1] + t * p3[1])

    r0 = (u * q0[0] + t * q1[0], u * q0[1] + t * q1[1])
    r1 = (u * q1[0] + t * q2[0], u * q1[1] + t * q2[1])

    val = fc.evaluate(frame)

    # Save neighboring handle types and outer handles before inserting
    kp0_left_type = kp0.handle_left_type
    kp0_left_co = (kp0.handle_left.x, kp0.handle_left.y)
    kp0_right_type = kp0.handle_right_type

    kp1_right_type = kp1.handle_right_type
    kp1_right_co = (kp1.handle_right.x, kp1.handle_right.y)
    kp1_left_type = kp1.handle_left_type

    # Insert new keyframe with FAST so Blender doesn't auto-recalculate neighbor handles yet
    kps.insert(frame, val, options={'FAST'})

    # Re-fetch segment points
    kp_left = kps[seg_idx]
    kp_mid = kps[seg_idx + 1]
    kp_right = kps[seg_idx + 2]

    # Convert AUTO / AUTO_CLAMPED on the split boundaries to ALIGNED so exact Bezier geometry is locked
    kp_left.handle_left_type = 'ALIGNED' if kp0_left_type in {'AUTO', 'AUTO_CLAMPED'} else kp0_left_type
    kp_left.handle_right_type = 'ALIGNED' if kp0_right_type in {'AUTO', 'AUTO_CLAMPED'} else kp0_right_type
    kp_left.handle_left = kp0_left_co
    kp_left.handle_right = q0

    kp_mid.interpolation = 'BEZIER'
    kp_mid.handle_left_type = 'ALIGNED'
    kp_mid.handle_right_type = 'ALIGNED'
    kp_mid.handle_left = r0
    kp_mid.handle_right = r1

    kp_right.handle_left_type = 'ALIGNED' if kp1_left_type in {'AUTO', 'AUTO_CLAMPED'} else kp1_left_type
    kp_right.handle_right_type = 'ALIGNED' if kp1_right_type in {'AUTO', 'AUTO_CLAMPED'} else kp1_right_type
    kp_right.handle_left = q2
    kp_right.handle_right = kp1_right_co

    # Deselect old keys if we want focus on the newly cut key
    if select_new:
        kp_mid.select_control_point = True
        kp_mid.select_left_handle = True
        kp_mid.select_right_handle = True

    return True

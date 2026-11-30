# -*- coding: utf-8 -*-
"""
Local shoulder skinning refinement for 41-bone Tripo / AI-rigged anime characters (Blender 4.x).

What it does:
1. Enables Dual Quaternion skinning (`use_deform_preserve_volume = True`) on the target Armature modifier.
2. Builds a feathered vertex mask (`Shoulder_CorrectiveMask`) strictly limited to the shoulder / upper-arm
   transition band, explicitly excluding Head, Neck, hand, and all facial shape-key vertices.
3. Smooths harsh automatic-rig weight boundaries across Spine02 / Clavicle / UpperarmTwist01 / UpperarmTwist02
   while keeping every modified vertex normalized and capped to at most 4 bone influences.
4. Inserts and binds a masked `CORRECTIVE_SMOOTH` modifier right after the `ARMATURE` modifier.

Usage inside Blender Python:
    from fix_tripo_shoulder import fix_character_shoulders
    fix_character_shoulders(rig_obj)

Tip:
    Before turning on `preserve_volume=True` for extreme 135-155 deg overhead poses, inspect whether the
    source auto-rig leaked `UpperarmTwist01` weights deep into the ribcage/chest; strip torso bleed first
    if overhead chest bulging appears.
"""
import bpy


def fix_character_shoulders(
    rig,
    meshes=None,
    *,
    preserve_volume=True,
    smooth_blend=0.45,
    smooth_iterations=1,
    corrective_factor=0.50,
    corrective_iterations=5,
    report=True,
):
    """Apply localized shoulder weight blending and masked Corrective Smooth to a 41-bone character."""
    bones = rig.data.bones
    targets = list(bpy.context.scene.objects if meshes is None else meshes)

    for obj in targets:
        if obj.type != "MESH":
            continue
        arm = next((m for m in obj.modifiers if m.type == "ARMATURE" and m.object == rig), None)
        if not arm:
            continue

        arm.use_deform_preserve_volume = preserve_volume
        if obj.modifiers.get("Shoulder Corrective"):
            continue

        vertices = obj.data.vertices
        to_rig = rig.matrix_world.inverted() @ obj.matrix_world
        neighbors = [[] for _ in vertices]
        for edge in obj.data.edges:
            i, j = edge.vertices
            neighbors[i].append(j)
            neighbors[j].append(i)

        weights = [
            {
                obj.vertex_groups[g.group].name: g.weight
                for g in v.groups
                if g.weight > 0.0 and obj.vertex_groups[g.group].name in bones
            }
            for v in vertices
        ]

        keys = obj.data.shape_keys
        facial_key_verts = set()
        if keys and len(keys.key_blocks) > 1:
            blocks = list(keys.key_blocks)[1:]
            for v in vertices:
                idx = v.index
                if any((k.data[idx].co - k.relative_key.data[idx].co).length_squared > 1e-14 for k in blocks):
                    facial_key_verts.add(idx)

        mask = obj.vertex_groups.get("Shoulder_CorrectiveMask") or obj.vertex_groups.new(
            name="Shoulder_CorrectiveMask"
        )
        reweighted = set()

        for side in ("L_", "R_"):
            req = (side + "Clavicle", side + "Upperarm", side + "Forearm")
            if any(name not in bones for name in req):
                continue

            allowed = {
                "Spine02",
                *(side + n for n in ("Clavicle", "Upperarm", "UpperarmTwist01", "UpperarmTwist02")),
            }
            shoulder = bones[side + "Upperarm"].head_local
            clav = bones[side + "Clavicle"].head_local
            elbow = bones[side + "Forearm"].head_local
            axis = elbow - shoulder
            clav_len = (shoulder - clav).length
            if axis.length_squared < 1e-12 or clav_len < 1e-6:
                continue
            outward = (shoulder - clav).normalized()

            side_candidates = []
            for v, w in zip(vertices, weights):
                if v.index in facial_key_verts or not w:
                    continue
                if set(w) - allowed - {side + "ForearmTwist01"}:
                    continue
                p = to_rig @ v.co - shoulder
                t = p.dot(axis) / axis.length_squared
                radial = (p - axis * max(0.0, min(1.0, t))).length / axis.length
                amt = max(
                    0.0,
                    min(
                        1.0,
                        (0.50 - radial) / 0.20,
                        (1.12 - t) / 0.14,
                        (p.dot(outward) / clav_len + 0.52) / 0.28,
                    ),
                )
                if amt <= 0.0:
                    continue
                mask.add([v.index], amt, "REPLACE")
                if not (set(w) - allowed):
                    side_candidates.append((v.index, amt))

            for _ in range(max(1, smooth_iterations)):
                updates = {}
                for idx, amt in side_candidates:
                    w = weights[idx]
                    adj = [weights[j] for j in neighbors[idx] if weights[j] and not (set(weights[j]) - allowed)]
                    if not adj:
                        continue
                    blend = smooth_blend * amt
                    vals = {
                        n: (1.0 - blend) * w.get(n, 0.0) + blend * sum(a.get(n, 0.0) for a in adj) / len(adj)
                        for n in allowed
                    }
                    top = sorted(((n, x) for n, x in vals.items() if x > 1e-6), key=lambda item: -item[1])[:4]
                    total = sum(x for _, x in top)
                    if total > 0.0:
                        updates[idx] = {n: x / total for n, x in top}
                for idx, new_w in updates.items():
                    weights[idx] = new_w
                    reweighted.add(idx)

            for idx in reweighted:
                v = vertices[idx]
                for g in list(v.groups):
                    name = obj.vertex_groups[g.group].name
                    if name in bones:
                        obj.vertex_groups[name].remove([idx])
                for name, val in weights[idx].items():
                    vg = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
                    vg.add([idx], val, "REPLACE")

        mod = obj.modifiers.new("Shoulder Corrective", "CORRECTIVE_SMOOTH")
        mod.vertex_group = mask.name
        mod.smooth_type = "LENGTH_WEIGHTED"
        mod.rest_source = "BIND"
        mod.factor = corrective_factor
        mod.iterations = corrective_iterations
        mod.use_only_smooth = True

        with bpy.context.temp_override(object=obj, active_object=obj):
            bpy.ops.object.modifier_move_to_index(
                modifier=mod.name,
                index=list(obj.modifiers).index(arm) + 1,
            )
            bpy.ops.object.correctivesmooth_bind(modifier=mod.name)

        if not mod.is_bind:
            raise RuntimeError(f"Shoulder Corrective Smooth bind failed on {obj.name}")
        if report:
            print(f"[fix_tripo_shoulder] {obj.name}: reweighted={len(reweighted)}, preserve_volume={preserve_volume}")

"""
topopt.py — generative design via 3D topology optimization (SIMP).

This is the real "generative design" (Fusion-style): define a design box, anchor
some faces, apply a load, set a target volume fraction, and a finite-element
optimiser (SIMP — Solid Isotropic Material with Penalisation) removes material
from the lightly-loaded regions, leaving an organic, load-following structure.

A faithful NumPy/SciPy port of Liu & Tovar's compact 3D code (top3d). The result
density field is thresholded and surfaced with marching cubes into a printable STL.

Coarse grids only (this is an exact FE solve each iteration) — kept modest so it
runs in seconds-to-a-minute on CPU. Runs in a worker thread.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from skimage.measure import marching_cubes
import struct
import os

_FACES = ("x0", "x1", "y0", "y1", "z0", "z1")


def _lk_h8(nu):
    """24x24 stiffness matrix of a unit trilinear hex element (top3d lk_H8)."""
    A = np.array([[32, 6, -8, 6, -6, 4, 3, -6, -10, 3, -3, -3, -4, -8],
                  [-48, 0, 0, -24, 24, 0, 0, 0, 12, -12, 0, 12, 12, 12]])
    k = (1.0 / 144.0) * (A.T @ np.array([1.0, nu]))

    def m(idx):  # 1-based k indices -> 0-based
        return np.array([[k[i - 1] for i in row] for row in idx])

    K1 = m([[1,2,2,3,5,5],[2,1,2,4,6,7],[2,2,1,4,7,6],[3,4,4,1,8,8],[5,6,7,8,1,2],[5,7,6,8,2,1]])
    K2 = m([[9,8,12,6,4,7],[8,9,12,5,3,5],[10,10,13,7,4,6],[6,5,11,9,2,10],[4,3,5,2,9,12],[11,4,6,12,10,13]])
    K3 = m([[6,7,4,9,12,8],[7,6,4,10,13,10],[5,5,3,8,12,9],[9,10,2,6,11,5],[12,13,10,11,6,4],[2,12,9,4,5,3]])
    K4 = m([[14,11,11,13,10,10],[11,14,11,12,9,8],[11,11,14,12,8,9],[13,12,12,14,7,7],[10,9,8,7,14,11],[10,8,9,7,11,14]])
    K5 = m([[1,2,8,3,5,4],[2,1,8,4,6,11],[8,8,1,5,11,6],[3,4,5,1,8,2],[5,6,11,8,1,8],[4,11,6,2,8,1]])
    K6 = m([[14,11,7,13,10,12],[11,14,7,12,9,2],[7,7,14,10,2,9],[13,12,10,14,7,11],[10,9,2,7,14,7],[12,2,9,11,7,14]])
    top = np.hstack([K1, K2, K3, K4])
    row2 = np.hstack([K2.T, K5, K6, K3.T])
    row3 = np.hstack([K3.T, K6, K5.T, K2.T])
    row4 = np.hstack([K4, K3, K2, K1.T])
    KE = (1.0 / ((nu + 1) * (1 - 2 * nu))) * np.vstack([top, row2, row3, row4])
    return KE


def _node1(ix, iy, iz, nelx, nely):
    """1-based global node id at grid coord (matches top3d numbering)."""
    return iz * (nely + 1) * (nelx + 1) + ix * (nely + 1) + iy + 1


def _face_nodes(face, nelx, nely, nelz):
    """Yield (ix,iy,iz) grid coords on the given face."""
    rng = [(ix, iy, iz)
           for iz in range(nelz + 1) for ix in range(nelx + 1) for iy in range(nely + 1)]
    sel = {
        "x0": lambda c: c[0] == 0, "x1": lambda c: c[0] == nelx,
        "y0": lambda c: c[1] == 0, "y1": lambda c: c[1] == nely,
        "z0": lambda c: c[2] == 0, "z1": lambda c: c[2] == nelz,
    }[face]
    return [c for c in rng if sel(c)]


def optimize(nelx=32, nely=16, nelz=8, volfrac=0.3, penal=3.0, rmin=1.5,
             fixed_face="x0", load_face="x1", load_dir=(0, 0, -1), n_iter=40):
    """Run SIMP topology optimization. Returns the density field (nelx,nely,nelz)
    and the objective history."""
    nu = 0.3
    Emin, E0 = 1e-9, 1.0
    nele = nelx * nely * nelz
    ndof = 3 * (nelx + 1) * (nely + 1) * (nelz + 1)
    KE = _lk_h8(nu)

    # --- element DOF map (top3d template, 0-based) ---
    ely, elx, elz = np.meshgrid(np.arange(nely), np.arange(nelx), np.arange(nelz), indexing="ij")
    # first node (1-based) of each element, element order = iy fastest, then ix, then iz
    n1 = (elz * (nely + 1) * (nelx + 1) + elx * (nely + 1) + ely + 1).flatten(order="F")
    edofVec = (3 * n1 + 1).astype(np.int64)  # 1-based x-dof of first node
    zoff = 3 * (nely + 1) * (nelx + 1)
    t = np.array([0, 1, 2,
                  3 * nely + 3, 3 * nely + 4, 3 * nely + 5,
                  3 * nely + 0, 3 * nely + 1, 3 * nely + 2,
                  -3, -2, -1])
    t = np.concatenate([t, zoff + t])
    edofMat = (edofVec[:, None] + t[None, :] - 1).astype(np.int64)  # 0-based dofs, (nele,24)

    iK = np.kron(edofMat, np.ones((24, 1), dtype=np.int64)).flatten()
    jK = np.kron(edofMat, np.ones((1, 24), dtype=np.int64)).flatten()

    # --- boundary conditions ---
    fixed = set()
    for (ix, iy, iz) in _face_nodes(fixed_face, nelx, nely, nelz):
        base = 3 * (_node1(ix, iy, iz, nelx, nely) - 1)
        fixed.update((base, base + 1, base + 2))
    fixed = np.array(sorted(fixed), dtype=np.int64)
    free = np.setdiff1d(np.arange(ndof), fixed)

    # load: distribute over the load face, in load_dir
    F = np.zeros(ndof)
    lf = _face_nodes(load_face, nelx, nely, nelz)
    d = np.array(load_dir, dtype=float)
    d = d / (np.linalg.norm(d) or 1.0)
    per = 1.0 / max(1, len(lf))
    for (ix, iy, iz) in lf:
        base = 3 * (_node1(ix, iy, iz, nelx, nely) - 1)
        F[base:base + 3] += d * per

    # --- density filter weights (sparse H) ---
    iH, jH, sH = [], [], []
    br = int(np.ceil(rmin)) - 1
    def eid(ex, ey, ez):
        return ez * (nelx * nely) + ex * nely + ey  # element order: ey fastest, ex, ez
    for ez in range(nelz):
        for ex in range(nelx):
            for ey in range(nely):
                e1 = eid(ex, ey, ez)
                for kz in range(max(ez - br, 0), min(ez + br + 1, nelz)):
                    for kx in range(max(ex - br, 0), min(ex + br + 1, nelx)):
                        for ky in range(max(ey - br, 0), min(ey + br + 1, nely)):
                            e2 = eid(kx, ky, kz)
                            w = rmin - np.sqrt((ex-kx)**2 + (ey-ky)**2 + (ez-kz)**2)
                            if w > 0:
                                iH.append(e1); jH.append(e2); sH.append(w)
    H = coo_matrix((sH, (iH, jH)), shape=(nele, nele)).tocsc()
    Hs = np.asarray(H.sum(1)).flatten()

    # --- optimization loop (OC) ---
    x = np.full(nele, volfrac)
    xPhys = x.copy()
    history = []
    for it in range(n_iter):
        sK = ((KE.flatten()[:, None]) * (Emin + xPhys**penal * (E0 - Emin))[None, :]).flatten(order="F")
        K = coo_matrix((sK, (iK, jK)), shape=(ndof, ndof)).tocsc()
        K = (K + K.T) * 0.5
        U = np.zeros(ndof)
        U[free] = spsolve(K[free, :][:, free], F[free])

        Ue = U[edofMat]                       # (nele, 24)
        ce = np.einsum("ij,jk,ik->i", Ue, KE, Ue)
        obj = float(((Emin + xPhys**penal * (E0 - Emin)) * ce).sum())
        dc = (-penal * xPhys**(penal - 1) * (E0 - Emin)) * ce
        dv = np.ones(nele)
        # sensitivity filtering
        dc = np.asarray(H @ (dc / Hs)).flatten()
        dv = np.asarray(H @ (dv / Hs)).flatten()

        # optimality criteria update
        l1, l2, move = 0.0, 1e9, 0.2
        while (l2 - l1) / (l1 + l2 + 1e-12) > 1e-3:
            lmid = 0.5 * (l1 + l2)
            xnew = np.maximum(0.0, np.maximum(x - move,
                     np.minimum(1.0, np.minimum(x + move, x * np.sqrt(-dc / dv / lmid)))))
            xPhys = np.asarray(H @ xnew).flatten() / Hs
            if xPhys.sum() > volfrac * nele:
                l1 = lmid
            else:
                l2 = lmid
        x = xnew
        history.append(obj)

    return xPhys.reshape((nelx, nely, nelz), order="F"), history


def _binary_stl(path, verts, faces):
    tris = verts[faces]
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    nn = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, nn, out=np.zeros_like(n), where=nn != 0)
    m = len(faces)
    with open(path, "wb") as f:
        f.write(b"JARVIS generative design".ljust(80, b"\0"))
        f.write(struct.pack("<I", m))
        rec = np.concatenate([n, tris.reshape(m, 9)], axis=1).astype("<f4")
        buf = bytearray()
        for i in range(m):
            buf += rec[i].tobytes() + b"\x00\x00"
        f.write(buf)


def generate(out_stl, size_mm=(120, 60, 30), resolution=32, volfrac=0.3,
             fixed_face="x0", load_face="x1", load_dir=(0, 0, -1), n_iter=40,
             lattice_infill=False, cell_mm=8.0, wall_level=0.3):
    """Full generative-design run -> printable STL. size_mm is the design box;
    resolution sets the longest-axis element count. If lattice_infill, the
    optimized envelope is filled with a gyroid lattice (the combined workflow).
    Returns info dict."""
    Lx, Ly, Lz = (float(max(5.0, s)) for s in size_mm)
    longest = max(Lx, Ly, Lz)
    res = max(8, min(int(resolution), 48))
    h = longest / res
    nelx = max(4, int(round(Lx / h)))
    nely = max(4, int(round(Ly / h)))
    nelz = max(4, int(round(Lz / h)))
    if nelx * nely * nelz > 60000:
        return {"error": "Design grid too large; lower resolution."}

    try:
        dens, hist = optimize(nelx, nely, nelz, volfrac=volfrac,
                              fixed_face=fixed_face, load_face=load_face,
                              load_dir=tuple(load_dir), n_iter=n_iter)
    except Exception as e:
        return {"error": f"Topology optimization failed: {e}"}

    try:
        if lattice_infill:
            # Combine in the implicit domain: keep gyroid struts only inside the
            # optimized envelope. S>0 where (|gyroid|<wall) AND (density>0.5).
            import lattice as _lat
            from scipy.ndimage import zoom
            cell = float(max(2.0, cell_mm))
            spacing = cell / _lat.VOXELS_PER_CELL
            fx, fy, fz = (max(8, int(np.ceil(L / spacing)) + 1) for L in (Lx, Ly, Lz))
            if fx * fy * fz > _lat._MAX_VOXELS:
                sc = (fx * fy * fz / _lat._MAX_VOXELS) ** (1 / 3)
                spacing *= sc
                fx, fy, fz = (max(8, int(np.ceil(L / spacing)) + 1) for L in (Lx, Ly, Lz))
            k = 2 * np.pi / cell
            X, Y, Z = np.meshgrid(np.arange(fx) * spacing * k,
                                  np.arange(fy) * spacing * k,
                                  np.arange(fz) * spacing * k, indexing="ij")
            g = _lat._PATTERNS["gyroid"](X, Y, Z)
            dfine = zoom(dens, (fx / nelx, fy / nely, fz / nelz), order=1)
            S = np.minimum(float(wall_level) - np.abs(g), dfine - 0.5)
            field = np.pad(S, 1, mode="constant", constant_values=-1.0)
            verts, faces, _, _ = marching_cubes(field, level=0.0, spacing=(spacing,) * 3)
            verts = verts - spacing
        else:
            # threshold -> surface. Pad so marching cubes closes at the box faces.
            field = np.pad(dens, 1, mode="constant", constant_values=0.0)
            verts, faces, _, _ = marching_cubes(field, level=0.5, spacing=(h, h, h))
            verts = verts - h
    except (ValueError, RuntimeError) as e:
        return {"error": f"Surface extraction failed (try higher volfrac): {e}"}
    if len(faces) == 0:
        return {"error": "Optimized shape came out empty — raise volume fraction."}

    os.makedirs(os.path.dirname(out_stl) or ".", exist_ok=True)
    _binary_stl(out_stl, verts, faces.astype(np.int64))
    reduction = 1.0 - float(dens.mean())
    return {
        "format": "stl", "file_path": out_stl,
        "grid": [nelx, nely, nelz], "triangles": int(len(faces)),
        "volfrac": round(float(dens.mean()), 3),
        "weight_reduction": round(reduction, 3),
        "lattice_infill": bool(lattice_infill),
        "bbox_mm": [round(Lx, 1), round(Ly, 1), round(Lz, 1)],
        "compliance_start": round(hist[0], 2) if hist else None,
        "compliance_end": round(hist[-1], 2) if hist else None,
    }


def summary_line(info):
    if info.get("error"):
        return info["error"]
    b = info["bbox_mm"]
    stiff = ""
    if info.get("compliance_start") and info.get("compliance_end"):
        stiff = f", compliance {info['compliance_start']}->{info['compliance_end']}"
    return (f"generative design {b[0]}x{b[1]}x{b[2]}mm, ~{int(info['volfrac']*100)}% material "
            f"({int(info['weight_reduction']*100)}% lighter){stiff}, {info['triangles']:,} triangles.")

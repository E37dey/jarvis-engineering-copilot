"""
lattice.py — generative / additive design via Triply Periodic Minimal Surfaces.

text-to-cad's "implicit-cad" idea, made concrete: instead of B-rep solids, define
geometry by a math field f(x,y,z) and extract the printable surface with marching
cubes. TPMS lattices (gyroid, Schwarz-P) are the workhorse of lightweighting —
smooth, self-supporting (great for FDM), and tunable from dense to airy by one
'wall_level' knob.

Output is a watertight triangle mesh (STL) — the natural representation for a
lattice (its STEP B-rep would be enormous and pointless). The block can later be
intersected with a part to infill it.

Pure numpy + scikit-image; runs in a worker thread so the audio loop never stalls.
"""
import os
import struct
import numpy as np
from skimage.measure import marching_cubes

# Field functions take grids scaled so one 2*pi period == one lattice cell.
_PATTERNS = {
    # Gyroid: the classic — fully self-supporting, no flat overhangs.
    "gyroid": lambda x, y, z: (np.sin(x) * np.cos(y)
                               + np.sin(y) * np.cos(z)
                               + np.sin(z) * np.cos(x)),
    # Schwarz Primitive: cubic, stiffer, larger open pores.
    "schwarz": lambda x, y, z: np.cos(x) + np.cos(y) + np.cos(z),
}

VOXELS_PER_CELL = 13  # resolution; smooth enough while keeping the mesh streamable
_MAX_VOXELS = 9_000_000  # memory guard (~9M cells)


def list_patterns():
    return list(_PATTERNS.keys())


def _binary_stl(path, verts, faces):
    """Write a binary STL from (N,3) verts + (M,3) face indices, vectorised."""
    tris = verts[faces]                       # (M, 3, 3)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    norms = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, norms, out=np.zeros_like(n), where=norms != 0)
    m = len(faces)
    with open(path, "wb") as f:
        f.write(b"JARVIS gyroid lattice".ljust(80, b"\0"))
        f.write(struct.pack("<I", m))
        # Assemble each 50-byte record: normal(3) + 3 verts(9) + attr(2)
        buf = bytearray()
        rec = np.concatenate([n, tris.reshape(m, 9)], axis=1).astype("<f4")
        for i in range(m):
            buf += rec[i].tobytes() + b"\x00\x00"
        f.write(buf)


def generate_lattice(out_stl, size_mm=(40.0, 40.0, 40.0), cell_mm=8.0,
                     wall_level=0.3, pattern="gyroid"):
    """Generate a TPMS lattice block and write it to out_stl.

    size_mm: (x,y,z) overall block size.
    cell_mm: unit-cell period (smaller = finer mesh, denser features).
    wall_level: sheet half-thickness in field units (0.1 airy ... 0.8 dense).
    Returns a dict with file_path, measured relative_density, triangle count, bbox.
    """
    pattern = (pattern or "gyroid").lower()
    field = _PATTERNS.get(pattern)
    if field is None:
        return {"error": f"Unknown pattern '{pattern}'. Try: {', '.join(_PATTERNS)}"}

    Lx, Ly, Lz = (float(max(2.0, s)) for s in size_mm)
    cell = float(max(1.0, cell_mm))
    wall = float(min(0.95, max(0.05, wall_level)))

    # Voxel grid; clamp resolution so we never blow memory.
    spacing = cell / VOXELS_PER_CELL
    nx, ny, nz = (int(np.ceil(L / spacing)) + 1 for L in (Lx, Ly, Lz))
    if nx * ny * nz > _MAX_VOXELS:
        scale = (nx * ny * nz / _MAX_VOXELS) ** (1 / 3)
        spacing *= scale
        nx, ny, nz = (int(np.ceil(L / spacing)) + 1 for L in (Lx, Ly, Lz))

    # Sample the field. k converts mm -> radians so one cell == 2*pi.
    k = 2 * np.pi / cell
    xs = np.arange(nx) * spacing * k
    ys = np.arange(ny) * spacing * k
    zs = np.arange(nz) * spacing * k
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    f = field(X, Y, Z)

    # Sheet solid = { |f| < wall }. S>0 inside, S<0 outside; iso=0 is the wall.
    S = wall - np.abs(f)
    inside_fraction = float(np.count_nonzero(S > 0)) / S.size

    # Pad a 1-voxel "outside" border so the mesh closes cleanly at the box faces.
    S = np.pad(S, 1, mode="constant", constant_values=-1.0)

    try:
        verts, faces, _normals, _vals = marching_cubes(S, level=0.0, spacing=(spacing,) * 3)
    except (ValueError, RuntimeError) as e:
        return {"error": f"Lattice surface extraction failed: {e}"}
    if len(faces) == 0:
        return {"error": "Lattice came out empty — try a larger wall_level or smaller cell."}

    # Undo the 1-voxel pad offset so geometry starts near origin.
    verts = verts - spacing

    os.makedirs(os.path.dirname(out_stl) or ".", exist_ok=True)
    _binary_stl(out_stl, verts, faces.astype(np.int64))

    return {
        "format": "stl",
        "file_path": out_stl,
        "pattern": pattern,
        "triangles": int(len(faces)),
        "relative_density": round(inside_fraction, 3),
        "cell_mm": cell,
        "wall_level": wall,
        "bbox_mm": [round(Lx, 1), round(Ly, 1), round(Lz, 1)],
    }


def summary_line(info):
    if info.get("error"):
        return info["error"]
    b = info["bbox_mm"]
    return (f"{info['pattern']} lattice {b[0]}x{b[1]}x{b[2]}mm, "
            f"{info['cell_mm']}mm cells, ~{int(info['relative_density']*100)}% relative density "
            f"({info['triangles']:,} triangles).")

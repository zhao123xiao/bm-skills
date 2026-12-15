"""Read-only evidence checks. Public functions return data and never edit frozen inputs."""

import csv
import json
import secrets
from collections import Counter
from hashlib import sha256
from io import BytesIO
from math import isfinite
from pathlib import Path

from scene_state import file_digest


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(Path(path).read_bytes())


def table(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def indexed(rows):
    result = {}
    for row in rows:
        i = row["i"]
        require(type(i) == int and i >= 0 and i not in result, "duplicate or invalid frame")
        result[i] = row
    require(result, "no evidence")
    return result


def verify_inputs(root, inputs):
    root = Path(root).resolve(strict=True)
    require(inputs, "empty frozen manifest")
    for name, expected in inputs.items():
        p = (root / name).resolve(strict=True)
        require(p.is_relative_to(root) and file_digest(p) == expected, f"frozen input mismatch {name}")
    return len(inputs)


def frame_path(directory, i, rows):
    path = Path(directory) / f"f{i:06d}.png"
    require(i in rows and file_digest(path) == rows[i]["sha256"], f"unbound render {i}")
    return path


def anonymous_png(path, expected):
    """Return an in-memory image without filenames, stamps, EXIF or other PNG metadata."""
    from PIL import Image

    raw = Path(path).read_bytes()
    require(sha256(raw).hexdigest() == expected, "changed image")
    with Image.open(BytesIO(raw)) as im:
        pixels = im.convert("RGB")
        pixels.info.clear()
        out = BytesIO()
        pixels.save(out, format="PNG")
        return out.getvalue()


def blind_mapping(old, new, indices):
    require(len(indices) > 0 and len(set(indices)) == len(indices), "invalid blind scope")
    return [
        {"i": i, "new": secrets.choice("AB"), "old_sha": old[i]["sha256"], "new_sha": new[i]["sha256"]}
        for i in indices
    ]


def blind_pairs(mapping, old_dir, new_dir):
    for i, key in indexed(mapping).items():
        require(key["new"] in ("A", "B"), "bad label")
        pair = {}
        for label in ("A", "B"):
            new = key["new"] == label
            pair[label] = anonymous_png(
                Path(new_dir if new else old_dir) / f"f{i:06d}.png", key["new_sha" if new else "old_sha"]
            )
        yield i, pair


def tally(mapping, votes, old_rows, new_rows, *, copies=None):
    keys = indexed(mapping)
    decisions = indexed(votes)
    require(keys.keys() == decisions.keys(), "incomplete or unexpected blind votes")
    by_frame = {}
    for i, key in keys.items():
        choice = decisions[i]["choice"]
        label = key["new"]
        require(label in ("A", "B") and choice in ("A", "B", "tie", "unknown"), "invalid vote")
        require(
            key["new_sha"] == new_rows[i]["sha256"] and key["old_sha"] == old_rows[i]["sha256"],
            f"unbound vote {i}",
        )
        if copies is not None:
            for k in ("A", "B"):
                require(
                    file_digest(Path(copies) / f"{k}{i}.png")
                    == key["new_sha" if k == label else "old_sha"],
                    f"wrong blind copy {i}",
                )
        by_frame[i] = choice if choice in ("tie", "unknown") else "new" if choice == label else "old"
    return dict(
        counts=dict(Counter(by_frame.values())),
        by_frame=by_frame,
        old_preferred=sorted(i for i, v in by_frame.items() if v == "old"),
    )


def regression(rows, previous, threshold, expected_frames):
    require(len(rows) == len(previous) == expected_frames and expected_frames > 0, "wrong score count")
    low = []
    regressed = []
    recovered = []
    segments = []
    runs = 0
    worst = (float("inf"), 0)
    last = -1
    for i, (r, p) in enumerate(zip(rows, previous)):
        require(
            int(r["i"]) == int(p["i"]) == i
            and r["pts"] == p["pts"]
            and int(r["pts"]) > last
            and r["shot"] == p["shot"],
            f"frame timing mismatch {i}",
        )
        last = int(r["pts"])
        a = float(p["frozen"])
        b = float(r["frozen"])
        require(
            -1.000001 <= a <= 1.000001
            and -1.000001 <= b <= 1.000001
            and float(r["previous"]) == a
            and int(r["frozen_flag"]) == int(b < threshold),
            f"score mismatch {i}",
        )
        worst = min(worst, (b, i))
        if b < threshold:
            contiguous = low and low[-1] == i - 1
            if not contiguous:
                runs += 1
            if not contiguous or segments[-1]["shot"] != r["shot"]:
                segments.append(dict(shot=r["shot"], start=i))
            segments[-1]["end"] = i
            low.append(i)
            if a >= threshold:
                regressed.append(i)
        elif a < threshold:
            recovered.append(i)
    return dict(
        low=len(low),
        minimum=worst[0],
        worst=worst[1],
        runs=runs,
        segments=segments,
        regressed=regressed,
        recovered=len(recovered),
    )


def collision_summary(data, blend, *, required_parts, times, volumes=(), positive=False):
    require(data["scene"] == blend, "wrong collision scene")
    require(
        required_parts and all(data["parts"].get(part) for part in required_parts),
        "missing collision group",
    )
    require(times and [t for t, _ in data["samples"]] == list(times), "sampling drift")
    actual = {}
    solids = 0
    smoke = 0
    for t, pairs in data["samples"]:
        require(isfinite(t) and isinstance(pairs, list), "invalid collision sample")
        for pair in pairs:
            parts = pair.split(" | ")
            require(len(parts) == 4, "unclassified hit")
            if set(parts[-2:]).intersection(volumes):
                smoke += 1
            else:
                solids += 1
            actual.setdefault(pair, [t, t, 0])
            actual[pair][1] = t
            actual[pair][2] += 1
    require(actual == data["summary"], "collision summary drift")
    require(not positive or solids > 0, "positive control failed")
    return dict(samples=len(times), solid_hits=solids, volume_hits=smoke)


def inside_closed_mesh(points, triangles, epsilon=1e-7):
    """Winding solid angle on an oriented, closed surface. Test both directions after BVH."""
    from collections import Counter
    from math import atan2, pi, sqrt

    edges = Counter()
    faces = []
    for triangle in triangles:
        a, b, c = map(tuple, triangle)
        faces.append((a, b, c))
        edges.update([(a, b), (b, c), (c, a)])
    require(
        faces and points and all(a != b and n == 1 and edges[b, a] == 1 for (a, b), n in edges.items()),
        "unclosed or nonmanifold mesh",
    )

    def dot(u, v):
        return sum(x * y for x, y in zip(u, v))

    result = []
    for p in points:
        angle = 0
        for face in faces:
            a, b, c = [[q[k] - p[k] for k in range(3)] for q in face]
            x, y, z = [sqrt(dot(v, v)) for v in [a, b, c]]
            require(min(x, y, z) > epsilon, "ambiguous surface contact")
            num = dot(a, [b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0]])
            den = x * y * z + dot(a, b) * z + dot(b, c) * x + dot(c, a) * y
            require(
                isfinite(num) and isfinite(den) and not (abs(num) < epsilon * x * y * z and den <= 0),
                "ambiguous point on surface",
            )
            angle += 2 * atan2(num, den)
        result.append(abs(angle) > 2 * pi)
    return result

# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Associate heads to riders to motorcycles, passengers included (FR-28).

Ported from the helmet model's training project, which owns the annotation
policy this logic depends on: every person on a motorcycle is a separate
`rider` box with exactly one head box (`helmet` / `no_helmet`). The obvious
"head belongs to exactly one rider, else drop it" rule silently drops
passengers, because a passenger's rider box overlaps the driver's -- and a
helmetless passenger behind a compliant driver is the case that matters
most.
"""
from __future__ import annotations

# Head -> rider containment threshold. Same value the training project's original
# single-rider association used, so single-rider behaviour is unchanged.
HEAD_IN_RIDER = 0.70
RIDER_IN_MOTO = 0.15

# A head must sit ABOVE the top of its motorcycle's box. Looser for a
# passenger: they sit further back, so in image space their head lands lower
# relative to the motorcycle box.
HEAD_ABOVE_MOTO_RIDER = 0.35
HEAD_ABOVE_MOTO_PILLION = 0.45

# Two head boxes this close together are one head detected twice (once
# helmet, once no_helmet), not a passenger. Fraction of the head box width.
DUP_HEAD_DIST = 0.6

# More heads than this on one motorcycle = a crowd/occlusion mess, not a
# passenger. Three-up riding exists but is rare and its evidence is poor.
MAX_HEADS_PER_MOTO = 3


def box_containment(inner, outer) -> float:
    """Fraction of `inner`'s area that lies inside `outer`.

    Not IoU: a head box is ~3% of a motorcycle box's area, so IoU is always
    ~0.03 and useless as a threshold.
    """
    x1 = max(inner[0], outer[0]); y1 = max(inner[1], outer[1])
    x2 = min(inner[2], outer[2]); y2 = min(inner[3], outer[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return inter / area if area > 0 else 0.0


def _centre(b):
    return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)


def _dedup_heads(heads):
    """Drop duplicate heads: two head boxes whose centres nearly coincide.

    Without this, one head detected twice (helmet + no_helmet) reads as a
    passenger and produces a violation that never happened. Higher
    confidence wins.
    """
    kept = []
    for h in sorted(heads, key=lambda h: -h[2]):          # conf menurun
        hx, hy = _centre(h[0])
        w = max(h[0][2] - h[0][0], 1.0)
        if any(abs(hx - _centre(k[0])[0]) < DUP_HEAD_DIST * w and
               abs(hy - _centre(k[0])[1]) < DUP_HEAD_DIST * w for k in kept):
            continue
        kept.append(h)
    return kept


def associate(heads, riders, motos):
    """Associate head -> rider -> motorcycle, passengers included.

    heads:  [(box, cls, conf)]   riders/motos: [(box, track_id)]
    Returns one dict per kept head. One motorcycle may yield more than one
    record per frame (driver + passenger).
    """
    out = []
    heads = _dedup_heads(heads)

    # Group by motorcycle first, decide roles after: "front-most" only means
    # something relative to the other heads on the same motorcycle.
    by_moto: dict[int, dict] = {}

    for h_box, h_cls, h_conf in heads:
        cands = [r for r in riders if box_containment(h_box, r[0]) > HEAD_IN_RIDER]
        if not cands:
            continue

        # A passenger's head often sits inside BOTH rider boxes (they overlap).
        # Take the best containment instead of discarding the head as ambiguous
        # -- discarding is exactly what would lose a helmetless passenger.
        r_box = max(cands, key=lambda r: box_containment(h_box, r[0]))[0]

        m_cands = [m for m in motos if box_containment(r_box, m[0]) > RIDER_IN_MOTO]
        if len(m_cands) != 1:
            continue
        m_box, m_tid = m_cands[0][0], m_cands[0][1]

        by_moto.setdefault(m_tid, {"m_box": m_box, "items": []})
        by_moto[m_tid]["items"].append((h_box, h_cls, h_conf, r_box))

    for m_tid, rec in by_moto.items():
        m_box = rec["m_box"]
        moto_h = m_box[3] - m_box[1]

        # Highest head in the image = driver. Holds well at MSK, weakly at KEL
        # (measured in SHE: 21% of KEL two-head motorcycles have near-level
        # heads), so `role` is a hint for the reviewer, never a basis for a
        # sanction.
        items = sorted(rec["items"], key=lambda it: it[0][1])

        if len(items) > MAX_HEADS_PER_MOTO:
            continue

        for idx, (h_box, h_cls, h_conf, r_box) in enumerate(items):
            role = "rider" if idx == 0 else "passenger"
            limit = HEAD_ABOVE_MOTO_RIDER if role == "rider" else HEAD_ABOVE_MOTO_PILLION
            if h_box[3] > m_box[1] + limit * moto_h:
                continue  # geometric sanity check failed
            out.append({
                "moto_tid": m_tid,
                "head_box": h_box,
                "moto_box": m_box,
                "rider_box": r_box,
                "cls": h_cls,
                "conf": h_conf,
                "role": role,
                "n_heads": len(items),
            })
    return out

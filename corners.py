"""Bounded, directional incident areas for the track view. No gate or issue IDs."""
from collections import defaultdict
from math import atan2, degrees, hypot, isfinite
from statistics import median


def _number(x):
    return isinstance(x, (int, float)) and isfinite(x)


def _pair(x):
    if isinstance(x, (tuple, list)) and len(x) == 2 and all(map(_number, x)):
        return tuple(x)


def _pos(e):
    v = e.get('position')
    return v % 1 if _number(v) and 0 <= v <= 1 else None


def _length(events, order):
    # dist is cumulative, not reset on each lap. Only take differences within
    # continuous segments. Median filters occasional jumps and short cuts.
    estimates = []
    for i, j in zip(order, order[1:]):
        a, b = events[i], events[j]
        u, v = _pos(a), _pos(b)
        if u is None or v is None or a.get('seg') != b.get('seg'):
            continue
        if not (_number(a.get('dist')) and _number(b.get('dist'))):
            continue
        distance = b['dist'] - a['dist']
        fraction = (v - u) % 1
        if distance > 500 and min(fraction, 1 - fraction) < .005:
            fraction = 1 + ((v - u + .5) % 1 - .5)
        if distance > 50 and fraction >= .01:
            length = distance / fraction
            if 500 <= length <= 80000:
                estimates.append(length)
    if len(estimates) >= 3:
        return median(estimates)


def _angle(vec):
    if vec and hypot(*vec) > .01:
        return degrees(atan2(vec[1], vec[0]))


def _directions(lines):
    # Fallback for older snapshots lacking the velocity direction. Recorded
    # track edges are normally ~6 m long. Avoid inventing a direction at gaps.
    cache = defaultdict(list)
    for a, b in lines:
        if not _pair(a) or not _pair(b):
            continue
        dx, dz = b[0]-a[0], b[1]-a[1]
        if not 1 <= hypot(dx, dz) <= 200:
            continue
        steps = max(1, int(hypot(dx, dz)/6))
        angle = _angle((dx, dz))
        for k in range(steps):
            x = a[0] + (k+.5)*dx/steps
            z = a[1] + (k+.5)*dz/steps
            cache[x//12, z//12].append((x, z, angle))
    return cache


def _near(cache, pt):
    x, z = pt
    d, angle = 12., None
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for u, v, a in cache.get((x//12+i, z//12+j), ()):
                dist = hypot(x-u, z-v)
                if dist < d:
                    d, angle = dist, a
    return angle


def _arc(a, b, period):
    """Smallest joint interval around nearby values, including across S/F."""
    if a is None or b is None:
        return b if a is None else a
    shift = period * round((sum(a)-sum(b))/(2*period))
    return min(a[0],b[0]+shift), max(a[1],b[1]+shift)


def _merge(a, b, radius, length):
    # Bound the whole envelope so a row of events cannot chain around the lap.
    ax, az, au, av, ap, ah = a
    bx, bz, bu, bv, bp, bh = b
    x, z, u, v = min(ax,bx), min(az,bz), max(au,bu), max(av,bv)
    diameter = hypot(u-x, v-z)
    if diameter > radius:
        return None
    heading = _arc(ah,bh,360)
    if heading and heading[1]-heading[0] > 120:
        return None
    loc = _arc(ap,bp,1)
    if loc:
        fraction = loc[1]-loc[0]
        if fraction > (.05 if length is None else min(.15, 190/length)):
            return None
    return x,z,u,v,loc,heading


def group(events, lines):
    """Return lists of original indices in time order, earliest area first.

    An area is a spatial neighborhood, not a numbered circuit corner.
    Preserve every incident exactly once, even if a position is unavailable.
    """
    order = sorted(range(len(events)), key=lambda i: events[i]['start']
                   if _number(events[i].get('start')) else i)
    ranks = {i:n for n,i in enumerate(order)}
    length = _length(events, order)
    clusters, unknown = [], []
    cache = None
    for i in order:
        e = events[i]
        point = _pair(e.get('point'))
        if not point:
            unknown.append([i])
            continue
        angle = _angle(_pair(e.get('heading')))
        if angle is None and lines:
            if cache is None:
                cache = _directions(lines)
            angle = _near(cache, point)
        pos = _pos(e)
        clusters.append(((*point,*point,None if pos is None else (pos,pos),
                          None if angle is None else (angle,angle)), [i]))
    # Collapse overlapping lap markers before trying to join adjacent sections.
    # A spatial index keeps the first pass cheap on endurance sessions.
    for radius in (16, 48, 145):
        grid = defaultdict(list)
        merged = []
        for region, members in clusters:
            x,z,u,v = region[:4]
            cell = x//radius,z//radius
            best = None
            for dx in (-1,0,1):
                for dz in (-1,0,1):
                    for k in grid.get((cell[0]+dx,cell[1]+dz), ()):
                        other = merged[k][0]
                        combined = _merge(region, other, radius, length)
                        if combined is None:
                            continue
                        d = hypot(x+u-other[0]-other[2], z+v-other[1]-other[3])
                        if best is None or d < best[0]:
                            best = d,k,combined
            if best is None:
                grid[cell].append(len(merged))
                merged.append((region,members))
            else:
                _, k, combined = best
                existing = merged[k][1]
                existing.extend(members)
                merged[k] = combined,existing
        clusters = merged
    areas = [sorted(g,key=ranks.get) for _,g in clusters]+unknown
    return sorted(areas,key=lambda g:ranks[g[0]])

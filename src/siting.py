"""Greedy maximal-coverage site selection on a population grid.

Given population cells, a set of already-covered cells and candidate sites, pick sites one at a
time, each time the one that adds the most not-yet-covered people within the radius. Greedy is
within (1 - 1/e) of the optimum for this problem and is easy to explain, which matters more here
than the last percent.
"""
import heapq

import numpy as np
from scipy.spatial import cKDTree


def cells_within(cell_xy, site_xy, radius):
    """For each site, the indices of cells whose centre lies within radius (metres)."""
    if len(site_xy) == 0:
        return []
    tree = cKDTree(cell_xy)
    return [np.asarray(ix, dtype=np.int64) for ix in tree.query_ball_point(site_xy, r=radius)]


def covered_mask(cell_xy, point_xy, radius):
    """Boolean mask of cells within radius of any point."""
    if len(point_xy) == 0:
        return np.zeros(len(cell_xy), dtype=bool)
    dist, _ = cKDTree(point_xy).query(cell_xy, k=1, distance_upper_bound=radius * 1.0001)
    return dist <= radius


def greedy_max_coverage(weights, site_cells, already_covered, k):
    """Pick up to k sites.

    weights: population per cell (1-d array)
    site_cells: list of index arrays, one per candidate site
    already_covered: boolean mask of cells that count as covered before any new site
    Returns a list of (site_index, people_added) in pick order.
    """
    weights = np.asarray(weights, dtype=np.float64)
    covered = np.array(already_covered, dtype=bool, copy=True)
    if covered.shape != weights.shape:
        raise ValueError("already_covered must have one entry per cell")
    # Max-heap of (-gain, site). Gains only shrink as cells get covered, so a stale entry
    # that is still the best after recomputing is the true best (lazy greedy).
    heap = []
    for j, ix in enumerate(site_cells):
        g = weights[ix][~covered[ix]].sum() if len(ix) else 0.0
        if g > 0:
            heap.append((-g, j))
    heapq.heapify(heap)
    picks = []
    while heap and len(picks) < k:
        neg_g, j = heapq.heappop(heap)
        ix = site_cells[j]
        g = weights[ix][~covered[ix]].sum()
        if g <= 0:
            continue
        if heap and g < -heap[0][0]:
            heapq.heappush(heap, (-g, j))
            continue
        covered[ix] = True
        picks.append((j, float(g)))
    return picks


def set_gain(weights, site_cells, already_covered, sites):
    """People newly covered if all given sites were added at once."""
    covered = np.array(already_covered, dtype=bool, copy=True)
    new = np.zeros_like(covered)
    for j in sites:
        ix = site_cells[j]
        new[ix] = True
    new &= ~covered
    return float(np.asarray(weights, dtype=np.float64)[new].sum())

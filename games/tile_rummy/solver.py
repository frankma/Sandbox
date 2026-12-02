"""Tile Rummy: the tile set, the rules for valid sets, and a solver for the best play.

The page (index.html) carries a JavaScript port of this module; the tests here pin down the rules
and the solver, and test_port.py runs the JavaScript copy against them.

Tiles
-----
106 tiles: numbers 1-13 in four colours, two copies of each (104), plus two jokers. A tile is a
``Tile(id, colour, number)``; a joker has ``colour = number = None``.

Sets
----
* A group is 3 or 4 tiles of one number in different colours.
* A run is 3 or more consecutive numbers in one colour; 1 is low only (no 13-1 wrap).
* A joker stands in for any tile. A set needs at least one real tile.

Solver
------
``best_play(table, rack, opened)`` finds the play that keeps every table tile in a valid set and
plays as many rack tiles as possible (ties: highest face value). Before a player has opened, the
table is out of bounds and the solver instead looks for the highest-scoring sets from the rack
alone; an opening needs at least ``OPENING_POINTS``.

The search walks tile kinds in order (number, then colour). Every set is started at its lowest
real tile, and the tiles it needs further on are reserved, so when the walk leaves a kind its count
is final. A joker fills a run position only where no real tile is free: swapping a joker for a real
tile never makes a set invalid, so this loses nothing. States are memoised on the kind index, the
reservations ahead and the jokers used.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Optional

COLOURS = ("black", "red", "blue", "green")
NUMBERS = range(1, 14)
COPIES = 2
JOKERS = 2
HAND = 14
OPENING_POINTS = 30
JOKER_PENALTY = 30
KINDS = 13 * 4


@dataclass(frozen=True)
class Tile:
    id: int
    colour: Optional[int] = None
    number: Optional[int] = None

    @property
    def joker(self) -> bool:
        return self.number is None

    def __repr__(self):
        return "J" if self.joker else f"{'kRbG'[self.colour]}{self.number}"


def make_deck() -> list:
    """The 106 tiles in a fixed order: ids 0-103 are numbered tiles, 104-105 the jokers."""
    tiles = [Tile(i, c, n) for i, (copy, n, c) in enumerate(
        (copy, n, c) for copy in range(COPIES) for n in NUMBERS for c in range(4))]
    tiles += [Tile(len(tiles) + j) for j in range(JOKERS)]
    return tiles


def mulberry32(seed: int):
    """The same small seeded generator as the page, so a seed deals the same game in both."""
    state = seed & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & 0xFFFFFFFF
        t = state
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def shuffled_deck(seed: int) -> list:
    """Fisher-Yates shuffle of the deck, driven by mulberry32(seed)."""
    deck, rnd = make_deck(), mulberry32(seed)
    for i in range(len(deck) - 1, 0, -1):
        j = int(rnd() * (i + 1))
        deck[i], deck[j] = deck[j], deck[i]
    return deck


def deal(players: int, seed: int):
    """Deal HAND tiles to each player in turn from the shuffled deck; return (racks, pool)."""
    if not 2 <= players <= 4:
        raise ValueError("2 to 4 players")
    deck = shuffled_deck(seed)
    racks = [deck[p * HAND:(p + 1) * HAND] for p in range(players)]
    return racks, deck[players * HAND:]


# ---------- sets ----------

def set_value(tiles: Iterable[Tile]) -> Optional[int]:
    """Points a set is worth (a joker counts as the tile it stands for), or None if not a valid set.

    When a set reads both ways (a real tile and two jokers), or a run's jokers could sit at either
    end, the higher value counts.
    """
    tiles = list(tiles)
    reals = [t for t in tiles if not t.joker]
    size = len(tiles)
    if size < 3 or not reals:
        return None
    best = None
    numbers = {t.number for t in reals}
    colours = [t.colour for t in reals]
    if size <= 4 and len(numbers) == 1 and len(set(colours)) == len(colours):
        best = reals[0].number * size
    if size <= 13 and len(set(colours)) == 1 and len(numbers) == len(reals):
        lo, hi = min(numbers), max(numbers)
        start = min(lo, 14 - size)          # slide the jokers up as far as the run allows
        if start >= 1 and start + size - 1 >= hi:
            value = sum(range(start, start + size))
            best = value if best is None else max(best, value)
    return best


def is_valid_set(tiles) -> bool:
    return set_value(tiles) is not None


def table_is_valid(sets) -> bool:
    return all(is_valid_set(s) for s in sets)


def rack_points(rack: Iterable[Tile]) -> int:
    """What a rack left at the end costs: face values, a joker 30."""
    return sum(JOKER_PENALTY if t.joker else t.number for t in rack)


# ---------- solver ----------

class BudgetExceeded(Exception):
    pass


def _kind(colour, number):
    return (number - 1) * 4 + colour


def _counts(tiles):
    counts, jokers = [0] * KINDS, 0
    for t in tiles:
        if t.joker:
            jokers += 1
        else:
            counts[_kind(t.colour, t.number)] += 1
    return counts, jokers


def _options(k, free, jokers_left):
    """Sets whose lowest real tile is kind k. Each is (key, slots, value, jokers): slots lists the
    kinds the set uses beyond k itself, value its points, jokers how many it uses."""
    n, c = k // 4 + 1, k % 4
    out = []
    # runs in colour c: lead jokers, then real tiles (a joker only where none is free), tail jokers
    for lead in range(0, min(jokers_left, n - 1) + 1):
        used_j, slots, taken = lead, [], {}
        m = n
        while True:
            length = lead + (m - n + 1)
            for tail in range(0, jokers_left - used_j + 1):
                if length + tail >= 3 and m + tail <= 13:
                    start = n - lead
                    value = sum(range(start, m + tail + 1))
                    out.append((("r", lead, m, tail), tuple(slots), value, used_j + tail))
            m += 1
            if m > 13:
                break
            km = _kind(c, m)
            if free[km] - taken.get(km, 0) > 0:
                slots.append(km)
                taken[km] = taken.get(km, 0) + 1
            elif used_j < jokers_left:
                used_j += 1
            else:
                break
    # groups of number n whose lowest real colour is c
    higher = [cc for cc in range(c + 1, 4) if free[_kind(cc, n)] > 0]
    for mask in range(1 << len(higher)):
        others = [higher[b] for b in range(len(higher)) if mask >> b & 1]
        reals = 1 + len(others)
        for js in range(0, min(jokers_left, 4 - reals) + 1):
            if 3 <= reals + js <= 4:
                colours = sum(1 << cc for cc in others)      # absolute, so keys compare across calls
                out.append((("g", colours, js), tuple(_kind(cc, n) for cc in others), n * (reals + js), js))
    return out


def best_play(table, rack, opened=True, budget=300_000):
    """Best legal arrangement of table + rack tiles.

    table: tiles already on the table (all must stay in valid sets); ignored before opening.
    Returns (sets, played) where sets is a list of lists of Tile (the whole new table when opened,
    only the new sets before opening) and played the rack tiles used. Returns ([], []) before
    opening when no play reaches OPENING_POINTS. Raises BudgetExceeded past `budget` states.
    """
    table, rack = list(table), list(rack)
    if not opened:
        table = []
    T, TJ = _counts(table)
    R, RJ = _counts(rack)
    J = TJ + RJ
    avail = [T[k] + R[k] for k in range(KINDS)]
    states = [0]

    # score: opened -> (rack tiles played, face value); not opened -> (set points, tiles)
    def score(tiles, face, points):
        return (tiles, face) if opened else (points, tiles)

    @lru_cache(maxsize=None)
    def walk(k, reserved, jused):
        """Best (score, sets) from kind k on; reserved[i] counts tiles of kind k+i already
        claimed by earlier sets."""
        states[0] += 1
        if states[0] > budget:
            raise BudgetExceeded
        while k < KINDS and avail[k] == 0:
            k, reserved = k + 1, reserved[1:]
        if k == KINDS:
            if jused < TJ:
                return None
            extra = jused - TJ
            return (score(extra, extra * JOKER_PENALTY, 0), ())
        return at_kind(k, reserved, jused, None)

    def at_kind(k, reserved, jused, last_key):
        n = k // 4 + 1
        used_here = reserved[0]
        best = None
        if used_here >= T[k]:      # close this kind: its count is final
            res = walk(k + 1, reserved[1:], jused)
            if res is not None:
                played = used_here - T[k]
                s = res[0]
                add = score(played, played * n, 0)
                best = (tuple(a + b for a, b in zip(s, add)), res[1])
        if used_here < avail[k]:
            free = [avail[k + i] - reserved[i] if k + i < KINDS else 0 for i in range(len(reserved))]
            free = [0] * k + free
            free[k] -= 1                   # this copy starts the set
            for key, slots, value, js in _options(k, free, J - jused):
                if last_key is not None and key < last_key:
                    continue
                new = list(reserved)
                new[0] += 1
                for s in slots:
                    new[s - k] += 1
                res = at_kind(k, tuple(new), jused + js, key)
                if res is None:
                    continue
                s = tuple(a + b for a, b in zip(res[0], score(0, 0, value)))
                cand = (s, ((k, key, slots, js),) + res[1])
                if best is None or cand[0] > best[0]:
                    best = cand
        return best

    res = walk(0, tuple([0] * KINDS), 0)
    if res is None:
        return [], []
    (primary, _), plan = res
    if not opened and primary < OPENING_POINTS:
        return [], []
    return _realise(plan, table, rack)


def _realise(plan, table, rack):
    """Turn the solver's plan (kinds and joker counts) back into tiles, table tiles first."""
    pools = {}
    for t in table + rack:          # table tiles first, so they are used before rack ones
        pools.setdefault(None if t.joker else _kind(t.colour, t.number), []).append(t)
    sets, used = [], set()

    def take(kind):
        tile = pools[kind].pop(0)
        used.add(tile.id)
        return tile

    for k, key, slots, js in plan:
        n, c = k // 4 + 1, k % 4
        if key[0] == "g":
            tiles = [take(k)] + [take(s) for s in slots] + [take(None) for _ in range(js)]
        else:
            _, lead, end, tail = key
            tiles = [take(None) for _ in range(lead)] + [take(k)]
            slot_set = list(slots)
            for m in range(n + 1, end + 1):
                km = _kind(c, m)
                tiles.append(take(km) if km in slot_set and not slot_set.remove(km) else take(None))
            tiles += [take(None) for _ in range(tail)]
        sets.append(tiles)
    played = [t for t in rack if t.id in used]
    return sets, played

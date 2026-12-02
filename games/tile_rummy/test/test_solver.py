import itertools
import random
from unittest import TestCase

from tile_rummy.solver import (
    BudgetExceeded, OPENING_POINTS, Tile, best_play, deal, is_valid_set, make_deck, rack_points,
    set_value, shuffled_deck, table_is_valid)

K, R, B, G = range(4)
_ids = itertools.count(1000)


def t(colour, number):
    return Tile(next(_ids), colour, number)


def j():
    return Tile(next(_ids))


def can_partition(tiles):
    """Brute force: can these tiles be split into valid sets?"""
    if not tiles:
        return True
    first, rest = tiles[0], tiles[1:]
    for size in range(2, min(12, len(rest)) + 1):
        for combo in itertools.combinations(range(len(rest)), size):
            if is_valid_set([first] + [rest[i] for i in combo]):
                left = [x for i, x in enumerate(rest) if i not in combo]
                if can_partition(left):
                    return True
    return False


def brute_best(table, rack):
    for k in range(len(rack), -1, -1):
        for sub in itertools.combinations(rack, k):
            if can_partition(list(table) + list(sub)):
                return k
    return None


class TestDeck(TestCase):
    def test_deck_has_106_tiles_two_of_each_and_two_jokers(self):
        deck = make_deck()
        self.assertEqual(len(deck), 106)
        self.assertEqual(sum(x.joker for x in deck), 2)
        kinds = {}
        for x in deck:
            if not x.joker:
                kinds[(x.colour, x.number)] = kinds.get((x.colour, x.number), 0) + 1
        self.assertEqual(len(kinds), 52)
        self.assertEqual(set(kinds.values()), {2})
        self.assertEqual(len({x.id for x in deck}), 106)

    def test_seeded_shuffle_is_repeatable_and_a_permutation(self):
        a, b = shuffled_deck(7), shuffled_deck(7)
        self.assertEqual([x.id for x in a], [x.id for x in b])
        self.assertNotEqual([x.id for x in a], [x.id for x in shuffled_deck(8)])
        self.assertEqual(sorted(x.id for x in a), list(range(106)))

    def test_deal_gives_fourteen_each_and_the_rest_to_the_pool(self):
        racks, pool = deal(4, 3)
        self.assertEqual([len(r) for r in racks], [14] * 4)
        self.assertEqual(len(pool), 106 - 56)
        with self.assertRaises(ValueError):
            deal(5, 3)


class TestSets(TestCase):
    def test_groups(self):
        self.assertTrue(is_valid_set([t(K, 7), t(R, 7), t(B, 7)]))
        self.assertTrue(is_valid_set([t(K, 7), t(R, 7), t(B, 7), t(G, 7)]))
        self.assertFalse(is_valid_set([t(K, 7), t(K, 7), t(B, 7)]))       # repeated colour
        self.assertFalse(is_valid_set([t(K, 7), t(R, 7)]))                 # too short
        self.assertEqual(set_value([t(K, 7), t(R, 7), t(B, 7)]), 21)

    def test_runs(self):
        self.assertTrue(is_valid_set([t(R, 1), t(R, 2), t(R, 3)]))
        self.assertTrue(is_valid_set([t(R, n) for n in range(1, 14)]))
        self.assertFalse(is_valid_set([t(R, 12), t(R, 13), t(R, 1)]))    # no wrap
        self.assertFalse(is_valid_set([t(R, 4), t(R, 5), t(B, 6)]))      # mixed colours
        self.assertFalse(is_valid_set([t(R, 4), t(R, 5), t(R, 7)]))      # gap
        self.assertFalse(is_valid_set([t(R, 4), t(R, 4), t(R, 5)]))      # repeat

    def test_jokers(self):
        self.assertTrue(is_valid_set([t(R, 4), j(), t(R, 6)]))
        self.assertTrue(is_valid_set([t(R, 7), t(B, 7), j()]))
        self.assertTrue(is_valid_set([t(R, 13), j(), j()]))               # 11-12-13
        self.assertFalse(is_valid_set([j(), j(), j()][:2] + [j()]))       # no real tile
        self.assertFalse(is_valid_set([t(R, 4), j(), t(R, 8)]))           # gap too wide
        self.assertEqual(set_value([t(R, 13), j(), j()]), 39)            # 13 group beats 11-13 run
        self.assertEqual(set_value([t(R, 5), j(), j()]), 18)             # 5-6-7 beats 5+5+5
        self.assertEqual(set_value([t(R, 4), j(), t(R, 6)]), 15)

    def test_table_and_rack_points(self):
        self.assertTrue(table_is_valid([[t(R, 1), t(R, 2), t(R, 3)], [t(K, 9), t(R, 9), j()]]))
        self.assertFalse(table_is_valid([[t(R, 1), t(R, 2)]]))
        self.assertEqual(rack_points([t(R, 5), j(), t(B, 13)]), 48)


class TestSolver(TestCase):
    def test_opening_needs_thirty_points_from_the_rack(self):
        rack = [t(R, 10), t(R, 11), t(R, 12), t(B, 2)]
        sets, played = best_play([], rack, opened=False)
        self.assertEqual(len(played), 3)
        self.assertGreaterEqual(sum(set_value(s) for s in sets), OPENING_POINTS)
        self.assertEqual(best_play([], [t(R, 1), t(R, 2), t(R, 3)], opened=False), ([], []))

    def test_opening_ignores_the_table(self):
        table = [t(R, 4), t(R, 5), t(R, 6)]
        sets, played = best_play(table, [t(R, 7)], opened=False)
        self.assertEqual(played, [])

    def test_lay_off_onto_a_run(self):
        table = [t(R, 5), t(R, 6), t(R, 7)]
        sets, played = best_play(table, [t(R, 8), t(B, 2)])
        self.assertEqual([repr(x) for x in played], ["R8"])
        self.assertTrue(table_is_valid(sets))

    def test_rearranging_frees_a_tile_from_a_group(self):
        table = [t(K, 5), t(R, 5), t(B, 5), t(G, 5), t(R, 6), t(R, 7), t(R, 8)]
        rack = [t(R, 4)]
        sets, played = best_play(table, rack)
        self.assertEqual(len(played), 1)
        self.assertTrue(table_is_valid(sets))
        self.assertEqual(sorted(x.id for s in sets for x in s), sorted(x.id for x in table + rack))

    def test_table_jokers_must_stay_on_the_table(self):
        joker = j()
        table = [t(R, 5), joker, t(R, 7)]
        sets, played = best_play(table, [t(R, 6)])
        self.assertEqual(len(played), 1)
        self.assertIn(joker.id, {x.id for s in sets for x in s})
        self.assertTrue(table_is_valid(sets))

    def test_nothing_to_play(self):
        table = [t(R, 5), t(R, 6), t(R, 7)]
        sets, played = best_play(table, [t(B, 1), t(G, 12)])
        self.assertEqual(played, [])
        self.assertTrue(table_is_valid(sets))

    def test_budget(self):
        racks, pool = deal(2, 11)
        with self.assertRaises(BudgetExceeded):
            best_play(pool[:40], racks[0], budget=5)

    def test_matches_brute_force_on_small_positions(self):
        rng = random.Random(5)
        nonzero = 0
        for _ in range(150):
            table = []
            for _ in range(rng.randint(0, 2)):          # random valid sets on the table
                if rng.random() < 0.5:
                    c, lo = rng.randrange(3), rng.randint(1, 4)
                    table += [t(c, n) for n in range(lo, lo + 3)]
                else:
                    n = rng.randint(1, 6)
                    table += [t(c, n) for c in rng.sample(range(4), 3)]
            if table and rng.random() < 0.3:
                table[rng.randrange(len(table))] = j()
            rack = [t(rng.randrange(3), rng.randint(1, 6)) for _ in range(rng.randint(2, 5))]
            if rng.random() < 0.2:
                rack.append(j())
            want = brute_best(table, rack)
            sets, played = best_play(table, rack)
            self.assertEqual(len(played), want, (table, rack, sets))
            self.assertTrue(table_is_valid(sets))
            self.assertEqual(len([x for s in sets for x in s]), len(table) + len(played), (table, rack, sets))
            nonzero += want > 0
        self.assertGreater(nonzero, 20)

    def test_full_games_positions_stay_valid(self):
        racks, pool = deal(4, 2)
        table_tiles = []
        sets, played = best_play([], racks[0] + racks[1], opened=False)
        for s in sets:
            table_tiles += s
        sets, played = best_play(table_tiles, racks[2])
        self.assertTrue(table_is_valid(sets))
        self.assertEqual(len([x for s in sets for x in s]), len(table_tiles) + len(played))

"""Run the page's JavaScript engine (between the ENGINE markers in index.html) against solver.py.

Needs a JavaScript shell: node, or macOS's built-in jsc. Skipped when neither is found.
"""
import json
import pathlib
import shutil
import subprocess
import tempfile
from unittest import SkipTest, TestCase

from tile_rummy.solver import (
    BudgetExceeded, best_play, make_deck, set_value, shuffled_deck)

PAGE = pathlib.Path(__file__).resolve().parents[1] / "index.html"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"


def js_shell():
    node = shutil.which("node")
    if node:
        return [node], "console.log"
    if pathlib.Path(JSC).exists():
        return [JSC], "print"
    raise SkipTest("no JavaScript shell (node or jsc)")


def run_js(body):
    cmd, out = js_shell()
    html = PAGE.read_text()
    engine = html[html.index("// ENGINE START"):html.index("// ENGINE END")]
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(engine + "\nconst __out = (x) => " + out + "(JSON.stringify(x));\n" + body)
    res = subprocess.run(cmd + [f.name], capture_output=True, text=True, timeout=300)
    pathlib.Path(f.name).unlink()
    if res.returncode:
        raise AssertionError(res.stderr)
    return json.loads(res.stdout.strip().splitlines()[-1])


def positions(count=40):
    """Positions from simulated games where every player plays the solver's best move."""
    from tile_rummy.solver import deal
    out = []
    for seed in range(1, 40):
        racks, pool = deal(4, seed)
        table, opened = [], [False] * 4
        for turn in range(60):
            p = turn % 4
            try:
                sets, played = best_play(table, racks[p], opened[p])
            except BudgetExceeded:
                break
            out.append(([x.id for x in table], [x.id for x in racks[p]], opened[p]))
            if played:
                table = table + [x for s in sets for x in s] if not opened[p] else [x for s in sets for x in s]
                opened[p] = True
                ids = {x.id for x in played}
                racks[p] = [x for x in racks[p] if x.id not in ids]
                if not racks[p]:
                    break
            elif pool:
                racks[p].append(pool.pop())
            if len(out) >= count:
                return out
    return out


class TestPort(TestCase):
    def test_same_shuffle(self):
        got = run_js("__out([1, 2, 12345].map((s) => shuffledDeck(s).map((t) => t.id)));")
        self.assertEqual(got, [[t.id for t in shuffled_deck(s)] for s in (1, 2, 12345)])

    def test_same_set_values(self):
        deck = make_deck()
        rng = __import__("random").Random(3)
        cases = [rng.sample(range(106), rng.randint(2, 6)) for _ in range(400)]
        cases += [[0, 4, 8], [104, 0, 105], [48, 104, 105], [1, 5, 9, 13, 104]]
        got = run_js(f"const d = makeDeck(); __out({json.dumps(cases)}.map((c) => setValue(c.map((i) => d[i]))));")
        self.assertEqual(got, [set_value([deck[i] for i in c]) for c in cases])

    def test_same_best_play(self):
        deck = make_deck()
        cases = positions()
        got = run_js(f"""
const d = makeDeck();
__out({json.dumps(cases)}.map(([table, rack, opened]) => {{
  const r = bestPlay(table.map((i) => d[i]), rack.map((i) => d[i]), opened);
  const flat = r.sets.flat();
  return [r.played.length, r.played.reduce((s, t) => s + (t.joker ? 30 : t.number), 0),
          r.sets.reduce((s, x) => s + setValue(x), 0), flat.length, r.sets.every((s) => setValue(s) !== null)];
}}));""")
        for (table, rack, opened), (n, face, points, size, valid) in zip(cases, got):
            sets, played = best_play([deck[i] for i in table], [deck[i] for i in rack], opened)
            with self.subTest(table=table, rack=rack, opened=opened):
                self.assertTrue(valid)
                self.assertEqual(n, len(played))
                if opened:
                    self.assertEqual(face, sum(30 if t.joker else t.number for t in played))
                    self.assertEqual(size, len(table) + n)
                else:
                    self.assertEqual(points, sum(set_value(s) for s in sets))

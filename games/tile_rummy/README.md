# Tile Rummy

A tile-rummy game in one page ([index.html](index.html)): you against one to three computer opponents,
with a Hint button that finds your best play.

## Rules

- **Tiles:** 106 in all. Numbers 1-13 in four colours, two of each (104), plus two jokers. Each player starts with 14.
- **Sets:** a group is 3 or 4 tiles of one number in different colours. A run is 3 or more consecutive numbers in one
  colour, with 1 low only (no 13-1 wrap). A joker stands in for any tile.
- **Opening:** your first play must be new sets from your own rack worth at least 30 points. Until then, the table is
  out of bounds.
- **A turn:** play tiles, rearranging any sets on the table, so that every set is valid and at least one rack tile went
  down. If you can't, draw a tile. Table tiles never go back to a rack.
- **Timer:** 60 seconds per turn (can be switched off). When time runs out, the table resets and you draw a tile.
- **Winning:** the first empty rack wins. Everyone else loses their rack's points (a joker costs 30), and the winner
  gains the total. If the pool is empty and a full round passes with no play, the lowest rack wins.

## Computer players and hints

| Level | Plays |
|---|---|
| Easy | New sets from its own rack |
| Medium | Easy, plus single tiles added to sets already on the table |
| Hard | The best play from the full search below, which is also what Hint shows |

[solver.py](solver.py) holds the full search. It walks tile kinds in order (number, then colour). It starts each set at
its lowest real tile and reserves the tiles the set needs further on, and it memoises on the reservations ahead. It
returns the arrangement that keeps every table tile in a valid set and plays the most rack tiles, with ties going to the
higher face value. Before a player opens, it instead looks for the highest-scoring sets from the rack alone. A search
budget caps very large positions, and the page then falls back to the medium player.

## Tests

```bash
python -m pytest games/tile_rummy
```

`test_solver.py` checks the tile set, the set rules and the solver, including a comparison with brute force on random
small positions. `test_port.py` runs the page's JavaScript copy of the engine (the block between the `ENGINE` markers in
`index.html`) in `node` or macOS's built-in `jsc`, and checks that it gives the same shuffles, set values and best plays
as the Python version.

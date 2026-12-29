"""Where things go in the sky. Nothing here is decoration: places come out of meaning.

A question lands beside the older question it is most like. Around it, its facts sit closer
together the more alike they are, and each new fact is joined to its nearest star. That is
all a constellation is. Once placed, a star never moves.
"""
import math

WIDE, TALL = 250, 215  # the room one constellation needs, with its name underneath
ROWS = (-TALL, 0, TALL)
REACH = 92  # how far a fact may be from its question
CLOSE = 25  # two stars are never closer than this
ALIKE = 0.22  # below this, two questions have nothing to do with each other


def likeness(one, other):
    dot = sum(a * b for a, b in zip(one, other))
    return dot / math.sqrt(sum(a * a for a in one) * sum(b * b for b in other))


def place_question(meaning, others):
    """others: [(x, y, meaning)]. Returns the free spot nearest to the most similar question, or the
    free spot nearest to the middle when nothing is similar. The sky fills up from the middle outwards."""
    if not others:
        return 0.0, 0.0
    alike, x, y = max((likeness(meaning, other), x, y) for x, y, other in others)
    pull = max(0.0, alike - ALIKE) * 2.2
    best = None
    for row in ROWS:
        taken = [c for c, d, _ in others if abs(d - row) < 100]
        for step in range(-20 - 10 * len(others), 21 + 10 * len(others)):
            a = step * 25
            if any(abs(a - c) < WIDE for c in taken):
                continue
            cost = pull * math.hypot((a - x) / WIDE, (row - y) / TALL) + abs(a) / WIDE + 0.3 * abs(row) / TALL
            if best is None or cost < best[0]:
                best = (cost, a, row)
    _, a, row = best
    wobble = math.sin(a * 0.37 + row * 1.3) * 9  # rows, but not on a string
    return round(a + math.cos(a * 0.53 + row) * 10, 1), round(row + wobble, 1)


def _crosses(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def place_fact(meaning, stars, lines):
    """stars: [(x, y, meaning)], the question first. lines: [(i, j)]. Returns x, y and the star to join."""
    middle = stars[0]
    start = math.sin(middle[0] * 12.9 + middle[1] * 78.2) * 40  # no two constellations begin the same way
    wanted = [30 + 105 * min(1, max(0, (0.95 - likeness(meaning, other)) / 0.75)) for _, _, other in stars]
    best = None
    for far in range(34, REACH + 1, 8):
        for step in range(40):
            turn = math.tau * (step + start + (far % 16) / 16) / 40
            spot = (middle[0] + far * 1.12 * math.cos(turn), middle[1] + far * 0.78 * math.sin(turn))
            away = [math.hypot(spot[0] - x, spot[1] - y) for x, y, _ in stars]
            if min(away) < CLOSE:
                continue
            near = away.index(min(away))
            if any(near not in line and _crosses(spot, stars[near], stars[line[0]], stars[line[1]]) for line in lines):
                continue
            cost = sum((have - want) ** 2 for have, want in zip(away, wanted))
            if best is None or cost < best[0]:
                best = (cost, round(spot[0], 1), round(spot[1], 1), near)
    return best[1:] if best else (middle[0] + REACH, middle[1], 0)

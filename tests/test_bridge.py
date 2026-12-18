"""The profit bridge must add up exactly, whatever the data."""
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from detective.bridge import Line, bridge

seg = st.sampled_from(["A", "B", "C", "D"])
line = st.builds(lambda s, q, p, c: Line((s,), D(q), D(p) * q, D(c) * q),
                 seg, st.integers(1, 500), st.integers(1, 9000), st.integers(0, 9000))


@settings(max_examples=300)
@given(st.lists(line, max_size=12), st.lists(line, max_size=12), st.integers(0, 10**7), st.integers(0, 10**7))
def test_bridge_adds_up_exactly(before, after, f0, f1):
    b = bridge(before, after, D(f0), D(f1), ("product",))
    total = sum((e.amount for e in b.effects), D(0))
    assert total == b.profit1 - b.profit0
    for e in b.effects:
        assert sum((i.amount for i in e.items), D(0)) == e.amount


def test_textbook_example():
    # one product: 100 units at 10 (cost 6) -> 120 units at 9 (cost 6.5)
    b = bridge([Line(("X",), D(100), D(1000), D(600))], [Line(("X",), D(120), D(1080), D(780))], D(0), D(0), ("product",))
    eff = {e.key: e.amount for e in b.effects}
    assert eff["volume"] == D(80)            # 20 more units x old margin 4
    assert eff["price"] == D(-120)           # 120 units x -1
    assert eff["unit_cost"] == D(-60)        # 120 units x -0.5
    assert eff["mix"] == 0 and eff["new"] == 0 and eff["exited"] == 0


def test_new_and_exited_segments():
    b = bridge([Line(("Old",), D(10), D(100), D(50))], [Line(("New",), D(5), D(100), D(40))], D(0), D(0), ("product",))
    eff = {e.key: e.amount for e in b.effects}
    assert eff["new"] == D(60) and eff["exited"] == D(-50)

"""Desktop checks: python3 -m unittest discover tests"""
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "selftest")]

import petlink  # noqa: E402
import selftest  # noqa: E402
from petlink import Pet, PetLink  # noqa: E402


class Air:
    """Fake radio space: every device hears every other, minus random loss."""

    def __init__(self, loss=0.0, rssi=-40):
        self.loss, self.rssi, self.radios = loss, rssi, []
        self.mute = set()  # radios nobody can hear

    def radio(self):
        r = FakeRadio()
        self.radios.append(r)
        return r

    def tick(self):  # one advertising interval
        for tx in self.radios:
            for rx in self.radios:
                if tx is not rx and tx.adv and tx not in self.mute and random.random() >= self.loss:
                    rx.inbox.append((self.rssi, tx.adv))


class FakeRadio:
    def __init__(self):
        self.adv, self.inbox = None, []

    def advertise(self, adv):
        self.adv = adv

    def read(self):
        got, self.inbox = self.inbox, []
        return got


class World:
    def __init__(self, n=2, **air):
        self.air = Air(**air)
        self.links = [PetLink(self.air.radio(), id=i + 1) for i in range(n)]
        self.events = [[] for _ in range(n)]
        self.now = 0

    def run(self, ms):
        for _ in range(ms // 100):
            self.now += 100
            self.air.tick()
            for link, log in zip(self.links, self.events):
                log += [(e, p.name) for e, p in link.update(self.now)]


class Packets(unittest.TestCase):
    def test_vectors(self):
        for v in json.loads((ROOT / "tests/vectors.json").read_text()):
            with self.subTest(v["what"]):
                f = dict(v["fields"])
                f["pet"] = Pet(**f["pet"]) if f["pet"] else None
                self.assertEqual(petlink.pack(**f).hex(), v["hex"])
                dev, is_open, to, xfer, ack_to, ack_xfer, pet = petlink.unpack(bytes.fromhex(v["hex"]))
                self.assertEqual((dev, is_open, to, xfer, ack_to, ack_xfer),
                                 tuple(f[k] for k in ("dev", "open", "to", "xfer", "ack_to", "ack_xfer")))
                self.assertEqual(vars(pet) if pet else None, v["fields"]["pet"])

    def test_ignores_others(self):
        good = petlink.pack(7)
        for bad in (b"", good[:-1], b"\x02\x01\x06", good[:4] + b"XX" + good[6:], good[:6] + b"\x21" + good[7:]):
            self.assertIsNone(petlink.unpack(bad))


class Hops(unittest.TestCase):
    def test_hop(self):
        w = World()
        w.links[0].offer(Pet("Mochi", health=42))
        w.run(1000)
        self.assertEqual(w.events, [[], []])  # not held together long enough yet
        w.run(3000)
        self.assertEqual(w.events, [[("left", "Mochi")], [("arrived", "Mochi")]])

    def test_far_apart(self):
        w = World(rssi=-70)
        w.links[0].offer(Pet("Mochi"))
        w.run(10000)
        self.assertEqual(w.events, [[], []])

    def test_no_room(self):
        w = World()
        w.links[1].open = False
        w.links[0].offer(Pet("Mochi"))
        w.run(20000)
        self.assertEqual(w.events, [[], []])

    def test_swap(self):
        w = World()
        w.links[0].offer(Pet("A"))
        w.links[1].offer(Pet("B"))
        w.run(5000)
        for log, mine, theirs in ((w.events[0], "A", "B"), (w.events[1], "B", "A")):
            self.assertEqual(sorted(log), [("arrived", theirs), ("left", mine)])

    def test_only_one_of_three_gets_it(self):
        w = World(n=3)
        w.links[0].offer(Pet("Mochi"))
        w.run(5000)
        self.assertEqual(len(w.events[1]) + len(w.events[2]), 1)

    def test_lossy(self):
        random.seed(1)
        for _ in range(200):
            w = World(loss=0.6)
            w.links[0].offer(Pet("Mochi"))
            w.run(20000)
            self.assertEqual(w.events, [[("left", "Mochi")], [("arrived", "Mochi")]])

    def test_unheard_acknowledgement_heals_on_retry(self):
        w = World()
        pet = Pet("Mochi")
        w.links[0].offer(pet)
        while not w.events[1]:
            w.run(100)
        w.air.mute.add(w.air.radios[1])
        w.run(11000)
        self.assertEqual(w.events[0], [("returned", "Mochi")])
        w.air.mute.clear()
        w.links[1].open = True
        w.links[0].offer(pet)
        w.run(5000)
        self.assertEqual(w.events, [[("returned", "Mochi"), ("left", "Mochi")], [("arrived", "Mochi")]])


class SelfTestRun(unittest.TestCase):
    def test_both_sides_pass(self):
        random.seed(2)
        for _ in range(20):
            air = Air(loss=0.3)
            sides = [selftest.SelfTest(PetLink(air.radio())) for _ in range(2)]
            for now in range(0, 120000, 100):
                air.tick()
                for s in sides:
                    s.update(now)
            self.assertEqual([s.result for s in sides], ["PASS", "PASS"])


if __name__ == "__main__":
    unittest.main()

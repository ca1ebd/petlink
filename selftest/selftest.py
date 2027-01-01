"""Two-device check. Run it on both, hold them together, and wait for PASS on both.

The device with the higher ID makes a test pet. It hops back and forth HOPS times, losing
1 health at each stop, so both sides know exactly what every arrival should look like.
"""
from petlink import Pet, PetLink

HOPS = 10
REST_MS = 1000


class SelfTest:
    def __init__(self, link=None):
        self.link = link or PetLink()
        self.pet = None
        self.rest_at = None     # when the pet arrived; None once it is on offer
        self.started = False
        self.hops = 0
        self.result = ""
        self.note = ""

    def fail(self, why):
        self.result, self.note = "FAIL", why

    def update(self, now):
        for event, pet in self.link.update(now):
            print(event, pet.name, "hops", pet.hops, "health", pet.health)
            if event == "arrived":
                if self.pet:
                    self.fail("two pets")
                elif pet.name != "Testy" or pet.health != 100 - (pet.hops - 1):
                    self.fail("wrong pet data")
                elif pet.hops <= self.hops:
                    self.fail("old pet came back")
                self.started = True
                self.hops = pet.hops
                pet.health -= 1     # this "engine" telling the pet its health
                self.pet, self.rest_at = pet, now
            elif event == "left":
                self.hops = pet.hops + 1
                self.pet = None
            elif event == "returned":
                self.rest_at = now  # keep trying
        self.link.open = self.pet is None

        if not self.started and self.link.peers and self.link.id > max(self.link.peers):
            self.started = True
            self.pet, self.rest_at = Pet("Testy", health=100), now
        if self.hops >= HOPS and not self.result:
            self.result = "PASS"
            print("PASS")
        if self.pet and self.rest_at is not None and not self.result and now - self.rest_at >= REST_MS:
            self.link.offer(self.pet)
            self.rest_at = None

    def lines(self, now):
        """Status text for a screen, top to bottom."""
        peer = self.link.nearest()
        return (
            "PetLink self-test",
            "me %04x" % self.link.id,
            "signal %d, need %d" % (peer.rssi, self.link.near) if peer else "looking for a friend...",
            "hold %d%%" % (self.link.progress(now) * 100),
            "pet: " + ("travelling" if self.link.travelling else "HERE" if self.pet else "not here"),
            "hops %d / %d" % (self.hops, HOPS),
            (self.result + " " + self.note).strip(),
        )

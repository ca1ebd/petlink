"""PetLink v1: move a pet between nearby devices over Bluetooth LE. See PROTOCOL.md.

    link = PetLink()
    link.offer(pet)                 # let the pet hop to the next device held close
    for event, pet in link.update():  # call every frame
        ...                         # "arrived", "left" or "returned"

Runs on MicroPython (CoreS3, Tufty, ...). The logic also runs on desktop Python for tests.
"""
import os
import struct
import time

NEAR_RSSI = -50     # dBm that counts as "held together"; calibrate with the self-test
FAR_MARGIN = 8      # must drop this far below NEAR_RSSI to stop being near
DWELL_MS = 1500     # how long to hold together before a pet hops
GONE_MS = 1500      # silence after which a peer no longer counts as near
GIVE_MS = 10000     # give up on an unanswered hop, and keep the pet

HEADER = b"\x1e\xff\xff\xffPH"  # 30 bytes follow, manufacturer data, test company ID, magic
VERSION = 1
FORMAT = "<BHHBHBHBBBB10s"
SIZE = 31

SPECIES = ("blob", "cat", "dog", "bird", "dragon", "robot")

_ticks = getattr(time, "ticks_ms", None) or (lambda: int(time.monotonic() * 1000))
_diff = getattr(time, "ticks_diff", None) or (lambda a, b: a - b)


class Pet:
    def __init__(self, name, species=0, color=0xFF, health=100, hops=0, id=None):
        self.id = id or struct.unpack("<H", os.urandom(2))[0] or 1
        self.name = name
        self.species = species  # index into SPECIES; draw unknown ones as a blob
        self.color = color      # RGB332
        self.health = health    # 0-100, set by whichever engine hosts the pet
        self.hops = hops        # device changes so far


def pack(dev, open=False, to=0, xfer=0, ack_to=0, ack_xfer=0, pet=None):
    p = (pet.id, pet.species, pet.color, max(0, min(100, int(pet.health))), pet.hops,
         pet.name.encode()[:10]) if pet else (0, 0, 0, 0, 0, b"")
    return HEADER + struct.pack(FORMAT, VERSION << 4 | bool(open), dev, to, xfer, ack_to, ack_xfer, *p)


def unpack(adv):
    """Return (dev, open, to, xfer, ack_to, ack_xfer, pet or None), or None if not PetLink v1."""
    if len(adv) != SIZE or adv[:6] != HEADER or adv[6] >> 4 != VERSION:
        return None
    flags, dev, to, xfer, ack_to, ack_xfer, pid, species, color, health, hops, name = struct.unpack(FORMAT, adv[6:])
    pet = None
    if to and pid:
        text = "".join(chr(c) if 32 <= c < 127 else "?" for c in name.split(b"\0")[0])
        pet = Pet(text, species, color, min(100, health), hops, pid)
    return dev, bool(flags & 1), to, xfer, ack_to, ack_xfer, pet


class Radio:
    """Advertise one packet and scan for everyone else's, both all the time."""

    def __init__(self):
        self.inbox = []
        self.session = None
        try:  # Tufty: its framework switches Bluetooth off unless we go through it
            from badgeware.radio import radio
            self.session = radio
            self.ble = radio.open(self._irq)
        except ImportError:
            import bluetooth
            self.ble = bluetooth.BLE()
            self.ble.active(True)
            self.ble.irq(self._irq)
        self.ble.gap_scan(0, 30000, 30000, False)

    def _irq(self, event, data):
        if event == 5 and len(self.inbox) < 32:  # scan result
            adv = bytes(data[4])
            if adv[:6] == HEADER:
                self.inbox.append((data[3], adv))

    def read(self):
        got, self.inbox = self.inbox, []
        return got

    def advertise(self, adv):
        self.ble.gap_advertise(100000, adv_data=adv, connectable=False)

    def close(self):
        self.ble.gap_advertise(None)
        self.ble.gap_scan(None)
        if self.session:
            self.session.close()
        else:
            self.ble.active(False)


class Peer:
    def __init__(self, rssi, now):
        self.rssi = rssi    # smoothed
        self.seen = now
        self.since = None   # when it came near, or None
        self.open = False


class PetLink:
    def __init__(self, radio=None, near=NEAR_RSSI, id=None):
        self.radio = radio or Radio()
        self.near = near
        self.id = id or struct.unpack("<H", os.urandom(2))[0] or 1
        self.open = True    # room for a pet? Cleared on each arrival; set it again when there is
        self.peers = {}     # device id -> Peer
        self._pet = None
        self._to = self._xfer = self._began = 0
        self._next = os.urandom(1)[0]
        self._retry = None  # (peer, pet id, xfer) of a hop that timed out
        self._taken = []    # recent (peer, xfer) we accepted, so repeats aren't new pets
        self._ack = (0, 0)
        self._sent = None

    def offer(self, pet):
        """Send this pet to the first open device held close. It stays yours until "left"."""
        if self._pet:
            raise ValueError("already offering a pet")
        self._pet = pet

    def cancel(self):
        """Withdraw the offer. False if the pet is already mid-hop."""
        if self._to:
            return False
        self._pet = None
        return True

    @property
    def travelling(self):
        return bool(self._to)

    def nearest(self):
        """Closest peer, or None. Handy for a signal meter."""
        return max(self.peers.values(), key=lambda p: p.rssi) if self.peers else None

    def progress(self, now=None):
        """0.0-1.0: how long the closest device has been held near. Draw a syncing bar with it."""
        now = _ticks() if now is None else now
        held = [_diff(now, p.since) for p in self.peers.values() if p.since is not None]
        return min(1.0, max(held) / DWELL_MS) if held else 0.0

    def update(self, now=None):
        now = _ticks() if now is None else now
        # Publish first: an acknowledgement goes out one call after "arrived" was
        # returned, when the game has already stored the pet.
        adv = pack(self.id, self.open, self._to, self._xfer if self._to else 0,
                   self._ack[0], self._ack[1], self._pet if self._to else None)
        if adv != self._sent:
            self.radio.advertise(adv)
            self._sent = adv

        events = []
        for rssi, data in self.radio.read():
            packet = unpack(data)
            if packet and packet[0] != self.id:
                self._packet(packet, rssi, now, events)

        for dev in list(self.peers):
            quiet = _diff(now, self.peers[dev].seen)
            if quiet > GONE_MS:
                self.peers[dev].since = None
            if quiet > 5000:
                del self.peers[dev]

        if self._to and _diff(now, self._began) > GIVE_MS:
            self._retry = (self._to, self._pet.id, self._xfer)
            events.append(("returned", self._finish()))
        elif self._pet and not self._to:
            self._start(now)
        return events

    def close(self):
        self.radio.close()

    def _start(self, now):
        ready = [(p.rssi, dev) for dev, p in self.peers.items()
                 if p.open and p.since is not None and _diff(now, p.since) >= DWELL_MS]
        if not ready:
            return
        self._to = max(ready)[1]
        self._began = now
        if self._retry and self._retry[:2] == (self._to, self._pet.id):
            self._xfer = self._retry[2]  # same hop again: if it did arrive, it is only acknowledged
        else:
            self._next = self._next % 255 + 1
            self._xfer = self._next
        self._retry = None

    def _finish(self):
        pet, self._pet, self._to = self._pet, None, 0
        return pet

    def _packet(self, packet, rssi, now, events):
        dev, is_open, to, xfer, ack_to, ack_xfer, pet = packet
        peer = self.peers.get(dev)
        if peer is None:
            peer = self.peers[dev] = Peer(rssi, now)
        peer.rssi += (rssi - peer.rssi) * 0.3
        peer.seen = now
        peer.open = is_open
        if peer.rssi < self.near - FAR_MARGIN:
            peer.since = None
        elif peer.rssi >= self.near and peer.since is None:
            peer.since = now

        if to == self.id and pet:
            key = (dev, xfer)
            if key in self._taken:
                self._ack = key
            elif self.open:
                self._ack = key
                self._taken = self._taken[-7:] + [key]
                self.open = False
                pet.hops = min(255, pet.hops + 1)
                events.append(("arrived", pet))
        if self._to == dev and (ack_to, ack_xfer) == (self.id, self._xfer):
            events.append(("left", self._finish()))

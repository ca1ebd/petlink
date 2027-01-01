# petlink

A tiny shared protocol for a pet-game bake-off: pets hop between devices held close together.
Build whatever game you like, as long as it speaks [PetLink v1](PROTOCOL.md).

## Use it

Copy `petlink.py` next to your game (MicroPython; anything else can implement `PROTOCOL.md`).

```python
from petlink import Pet, PetLink

link = PetLink()
pets = [Pet("Mochi", species=1, color=0xE3)]

# when the player presses "send":
link.offer(pets[0])

# every frame:
for event, pet in link.update():
    if event == "arrived":
        pets.append(pet)        # save it here
    elif event == "left":
        pets.remove(pet)        # delete it here, not before
    elif event == "returned":
        pass                    # the hop failed and the pet is still yours
link.open = len(pets) < 3       # is there room for a visitor?

pet.health = 80                 # your engine decides, 0-100
link.progress()                 # 0-1, for a "syncing" bar
link.cancel()                   # withdraw an offer
link.close()                    # on exit
```

## Test together

1. Put the self-test on both devices and start it.
2. **Apart:** each screen shows the other's signal. Nothing should hop.
3. **Together:** hold them back to back. A test pet hops back and forth 10 times and loses 1 health
   per stop. Both screens turn green and say **PASS**.

If nothing hops when they touch, read the signal shown on screen and set `near` a little below it, as in
`PetLink(near=-60)`. If pets hop from across the table, raise it.

| Device | Install |
|---|---|
| CoreS3 (UIFlow2) | `petlink.py` and `selftest/selftest.py` to `/flash/libs/`; `selftest/cores3.py` to `/flash/apps/petlink_test.py`. Open it from APP.LIST |
| Tufty (MonaOS) | The contents of `selftest/tufty/`, plus `petlink.py` and `selftest/selftest.py`, to `/apps/petlink_test/` |
| Something else | Call `SelfTest().update(ms)` in a loop and show `.lines(ms)` |

Reset the device between runs. Desktop tests, no hardware needed: `python3 -m unittest discover tests`

## Bake-off rules

- Any look, any gameplay, any way of working out health.
- Your device must pass the self-test.
- Protocol changes go through a pull request that you both agree on.

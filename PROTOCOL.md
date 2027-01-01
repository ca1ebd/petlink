# PetLink v1

Every device broadcasts one 31-byte Bluetooth LE advertisement and scans for everyone else's.
There is no pairing and no connection. Closeness is judged from signal strength (RSSI).

## Packet

Legacy, non-connectable advertisement, sent every 100 ms. Little-endian.

| Offset | Size | Field | Meaning |
|---|---|---|---|
| 0 | 6 | header | `1E FF FF FF 50 48`: AD length, manufacturer data, test company ID `FFFF`, `"PH"` |
| 6 | 1 | flags | High 4 bits: version, `1`. Bit 0: open, there's room for a pet |
| 7 | 2 | dev | Sender's ID: random, non-zero, picked at start-up |
| 9 | 2 | to | Device being given a pet, or 0 |
| 11 | 1 | xfer | Hop number, 1–255, new for each hop |
| 12 | 2 | ack_to | Device whose pet was last received, or 0 |
| 14 | 1 | ack_xfer | That hop's `xfer` |
| 15 | 16 | pet | Below; zeros when `to` is 0 |

| Offset | Size | Pet field | Meaning |
|---|---|---|---|
| 15 | 2 | id | Random, non-zero, the pet's for life |
| 17 | 1 | species | 0 blob, 1 cat, 2 dog, 3 bird, 4 dragon, 5 robot. Draw unknown ones as a blob |
| 18 | 1 | color | RGB332 |
| 19 | 1 | health | 0–100 |
| 20 | 1 | hops | Device changes so far; the receiver adds 1 |
| 21 | 10 | name | ASCII, zero-padded |

Ignore anything with a different length, header or version. `tests/vectors.json` has example packets.

## A hop

1. A has a pet on offer. B is open and has been near for 1.5 s. A sets `to`, `xfer` and the pet.
2. B stores the pet, then sets `ack_to` and `ack_xfer`.
3. A sees its own ID and `xfer` acknowledged, and deletes the pet.

- B remembers recent (`dev`, `xfer`) pairs. It acknowledges a repeat but does not add the pet again.
- After 10 s with no acknowledgement, A keeps the pet. Retrying with the same device reuses the `xfer`.
- Giving and acknowledging are separate fields, so two devices can swap pets at the same time.

**Near** means smoothed RSSI (each new reading weighted 0.3) reaches −50 dBm. It ends below −58 dBm
or after 1.5 s of silence. Radios differ, so each device sets its own threshold.

**Known limit:** if B takes the pet but A hears no acknowledgement for 10 s, or A restarts mid-hop,
both have it. Retrying the hop fixes the first case.

## Health

Health is the only stat devices share. The host engine sets it from 0 to 100 by any rules it likes.
On arrival, start from the number the pet brought. At 0 the pet has fainted, but it can still travel.
Hunger, mood and anything else stay on the device and are not sent.

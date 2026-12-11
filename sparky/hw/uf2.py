# UF2: the file format a Pico (and many other boards) takes by drag and drop.
#
# A UF2 file is a list of 512-byte blocks. Each block carries up to 476 bytes
# of program, the address it goes to, its number, and usually the chip family
# it's for. Sparky reads every block before flashing, so a broken download or
# a file for the wrong chip is caught on the computer, not on the board.
# Spec: https://github.com/microsoft/uf2

import struct
from dataclasses import dataclass, field

from .boards import FAMILY_NAMES

BLOCK = 512
MAGIC_START0 = 0x0A324655      # "UF2\n"
MAGIC_START1 = 0x9E5D5157
MAGIC_END = 0x0AB16F30
FLAG_NOT_MAIN_FLASH = 0x00000001
FLAG_FILE_CONTAINER = 0x00001000
FLAG_FAMILY_ID = 0x00002000
FLAG_MD5 = 0x00004000
FLAG_EXTENSION_TAGS = 0x00008000
HEADER = struct.Struct("<IIIIIIII")   # 32 bytes
MAX_PAYLOAD = 476


class UF2Error(ValueError):
    pass


@dataclass
class UF2Info:
    blocks: int = 0
    families: dict = field(default_factory=dict)    # family id -> block count
    start: int = 0
    end: int = 0                                     # one past the last byte written
    payload_bytes: int = 0
    gaps: int = 0                                    # holes between blocks (fine, but noted)
    flags: int = 0

    def family_names(self):
        return [FAMILY_NAMES.get(f, f"0x{f:08x}") for f in self.families]

    def main_family(self):
        """The family most blocks are for, ignoring RP2350's 'absolute' marker blocks."""
        if not self.families:
            return 0
        return max(self.families, key=lambda f: self.families[f])

    def describe(self):
        size = self.payload_bytes
        where = f"0x{self.start:08x} to 0x{self.end:08x}"
        fam = ", ".join(self.family_names()) or "no chip named"
        return f"{self.blocks} blocks, {size:,} bytes for {fam}, at {where}"


def read(data):
    """Check every block of a UF2 file. Returns UF2Info or raises UF2Error
    with a sentence a kid can act on."""
    if not data:
        raise UF2Error("The file is empty. Download it again.")
    if len(data) % BLOCK:
        raise UF2Error("The file is cut short (it isn't a whole number of UF2 blocks). "
                       "Download it again.")
    info = UF2Info()
    seen = {}
    expected_total = None
    ranges = []
    for i in range(0, len(data), BLOCK):
        block = data[i:i + BLOCK]
        (m0, m1, flags, addr, size, number, total, family) = HEADER.unpack_from(block, 0)
        (mend,) = struct.unpack_from("<I", block, BLOCK - 4)
        n = i // BLOCK
        if m0 != MAGIC_START0 or m1 != MAGIC_START1 or mend != MAGIC_END:
            raise UF2Error(f"Block {n} isn't a UF2 block. This isn't a UF2 file, or it's damaged.")
        if size > MAX_PAYLOAD:
            raise UF2Error(f"Block {n} says it holds {size} bytes; UF2 blocks hold at most 476.")
        if total == 0 or number >= total:
            raise UF2Error(f"Block {n} has a bad block number ({number} of {total}).")
        info.flags |= flags
        if flags & FLAG_NOT_MAIN_FLASH:
            continue
        fam = family if flags & FLAG_FAMILY_ID else 0
        if expected_total is None:
            expected_total = (fam, total)
        seen.setdefault(fam, set()).add(number)
        info.families[fam] = info.families.get(fam, 0) + 1
        info.blocks += 1
        info.payload_bytes += size
        ranges.append((addr, addr + size))
    if not ranges:
        raise UF2Error("This UF2 file has nothing for the board's flash.")
    # every family's blocks must be complete (RP2350 files can hold two families)
    for i in range(0, len(data), BLOCK):
        (_m0, _m1, flags, _a, _s, number, total, family) = HEADER.unpack_from(data, i)
        if flags & FLAG_NOT_MAIN_FLASH:
            continue
        fam = family if flags & FLAG_FAMILY_ID else 0
        if len(seen.get(fam, ())) != total:
            raise UF2Error(f"The file is missing blocks ({len(seen.get(fam, ()))} of {total}). "
                           "Download it again.")
    ranges.sort()
    info.start, info.end = ranges[0][0], max(r[1] for r in ranges)
    last = ranges[0][1]
    for a, b in ranges[1:]:
        if a < last:
            raise UF2Error(f"Two blocks write to the same place (0x{a:08x}). The file is broken.")
        if a > last:
            info.gaps += 1
        last = b
    return info


def from_bin(data, base_address, family_id, payload=256):
    """Wrap a raw program image as UF2 (like uf2conv.py). 256-byte payloads
    match flash pages, which is what the Pico bootloader expects."""
    if not data:
        raise UF2Error("There's nothing to convert: the file is empty.")
    if payload <= 0 or payload > MAX_PAYLOAD:
        raise UF2Error("UF2 payloads must be 1 to 476 bytes.")
    total = (len(data) + payload - 1) // payload
    flags = FLAG_FAMILY_ID if family_id else 0
    out = bytearray()
    for n in range(total):
        chunk = data[n * payload:(n + 1) * payload]
        header = HEADER.pack(MAGIC_START0, MAGIC_START1, flags, base_address + n * payload,
                             payload, n, total, family_id)
        body = chunk + bytes(MAX_PAYLOAD - len(chunk))
        out += header + body + struct.pack("<I", MAGIC_END)
    return bytes(out)


def to_bin(data):
    """The flat image a UF2 file writes, gaps filled with 0xFF. Returns (start, bytes)."""
    info = read(data)
    image = bytearray(b"\xff" * (info.end - info.start))
    for i in range(0, len(data), BLOCK):
        (_m0, _m1, flags, addr, size, *_rest) = HEADER.unpack_from(data, i)
        if flags & FLAG_NOT_MAIN_FLASH:
            continue
        image[addr - info.start:addr - info.start + size] = data[i + 32:i + 32 + size]
    return info.start, bytes(image)


def parse_info_txt(text):
    """INFO_UF2.TXT on a bootloader drive -> {'Model': ..., 'Board-ID': ...}."""
    out = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
        elif line.strip() and "Bootloader" not in out:
            out["Bootloader"] = line.strip()
    return out

# What is this file, and is it safe to send to a board?
#
# Sparky looks inside a firmware file before it plans a flash: UF2 blocks,
# Intel HEX checksums, the ESP image header. The answer is a Firmware with a
# kind, a size and any problems found.

from dataclasses import dataclass, field
from pathlib import Path

from . import uf2

UF2, HEX, ESP_BIN, BIN, ELF, PYTHON, SKETCH, SPARK = (
    "uf2", "hex", "esp-bin", "bin", "elf", "python", "sketch", "spark")

KIND_WORDS = {
    UF2: "a drag-and-drop UF2 file",
    HEX: "an Intel HEX program (Arduino AVR)",
    ESP_BIN: "an ESP firmware image",
    BIN: "a raw binary image",
    ELF: "a compiler output file (ELF)",
    PYTHON: "a MicroPython program",
    SKETCH: "an Arduino sketch",
    SPARK: "a Sparky program",
}

ESP_IMAGE_MAGIC = 0xE9
ESP_CHIP_IDS = {0x0000: "esp32", 0x0002: "esp32s2", 0x0005: "esp32c3", 0x0009: "esp32s3",
                0x000C: "esp32c2", 0x000D: "esp32c6", 0x0010: "esp32h2", 0x0012: "esp32p4"}

MAX_FILE = 64 * 1024 * 1024       # nothing a hobby board takes is bigger


class FirmwareError(ValueError):
    pass


@dataclass
class Firmware:
    path: Path
    kind: str
    size: int = 0                  # bytes that end up on the board
    start: int = 0                 # first address, when the file says
    uf2: object = None             # UF2Info
    esp_chip: str = ""             # from the ESP image header, when it says
    problems: list = field(default_factory=list)

    def words(self):
        return KIND_WORDS.get(self.kind, self.kind)


def parse_hex(text):
    """Check an Intel HEX file. Returns (start, end, data_bytes)."""
    base = 0
    lo, hi, total = None, 0, 0
    ended = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if ended:
            raise FirmwareError(f"Line {number}: there's more after the end-of-file record.")
        if not line.startswith(":"):
            raise FirmwareError(f"Line {number} doesn't start with ':'. This isn't a HEX file.")
        try:
            record = bytes.fromhex(line[1:])
        except ValueError:
            raise FirmwareError(f"Line {number} has characters that aren't hex digits.")
        if len(record) < 5 or len(record) != record[0] + 5:
            raise FirmwareError(f"Line {number} is the wrong length.")
        if sum(record) & 0xFF:
            raise FirmwareError(f"Line {number} fails its checksum. The file is damaged.")
        count, addr, kind = record[0], (record[1] << 8) | record[2], record[3]
        data = record[4:4 + count]
        if kind == 0x00:
            a = base + addr
            lo = a if lo is None else min(lo, a)
            hi = max(hi, a + count)
            total += count
        elif kind == 0x01:
            ended = True
        elif kind == 0x02:
            base = ((data[0] << 8) | data[1]) << 4
        elif kind == 0x04:
            base = ((data[0] << 8) | data[1]) << 16
        elif kind in (0x03, 0x05):
            pass
        else:
            raise FirmwareError(f"Line {number} has an unknown record type {kind:02x}.")
    if not ended:
        raise FirmwareError("The HEX file has no end record. It was cut short.")
    if lo is None:
        raise FirmwareError("The HEX file has no program in it.")
    return lo, hi, total


def inspect(path):
    """Look inside a file or sketch folder and say what it is."""
    path = Path(path)
    if path.is_dir():
        inos = list(path.glob("*.ino"))
        if not inos:
            raise FirmwareError(f"{path.name} has no .ino sketch inside.")
        return Firmware(path, SKETCH)
    if not path.is_file():
        raise FirmwareError(f"Sparky can't find {path}.")
    size = path.stat().st_size
    if size > MAX_FILE:
        raise FirmwareError(f"{path.name} is {size // (1024 * 1024)} MB. That's too big "
                            "to be firmware for a small board.")
    suffix = path.suffix.lower()
    if suffix == ".ino":
        return Firmware(path.parent, SKETCH)
    if suffix == ".spark":
        return Firmware(path, SPARK, size)
    if suffix == ".py":
        text = path.read_bytes()
        try:
            compile(text, str(path), "exec")
        except SyntaxError as err:
            fw = Firmware(path, PYTHON, size)
            fw.problems.append(f"Line {err.lineno}: {err.msg}. Fix it before sending.")
            return fw
        return Firmware(path, PYTHON, size)
    data = path.read_bytes()
    if suffix == ".uf2" or data[:4] == uf2.MAGIC_START0.to_bytes(4, "little"):
        try:
            info = uf2.read(data)
        except uf2.UF2Error as err:
            raise FirmwareError(str(err))
        return Firmware(path, UF2, info.end - info.start, info.start, uf2=info)
    if data[:4] == b"\x7fELF":
        fw = Firmware(path, ELF, size)
        fw.problems.append("Boards don't take ELF files directly. Use the .uf2, .bin or .hex "
                           "file next to it.")
        return fw
    if suffix in (".hex", ".ihex") or data[:1] == b":":
        try:
            lo, hi, total = parse_hex(data.decode("ascii"))
        except UnicodeDecodeError:
            raise FirmwareError("The HEX file has bytes that aren't text. It's damaged.")
        return Firmware(path, HEX, hi - lo, lo)
    if data[:1] == bytes([ESP_IMAGE_MAGIC]) and len(data) >= 16:
        fw = Firmware(path, ESP_BIN, size)
        if len(data) >= 14:
            chip_id = int.from_bytes(data[12:14], "little")
            # older ESP32 images leave the extended header empty: chip id 0
            fw.esp_chip = ESP_CHIP_IDS.get(chip_id, "")
        return fw
    if suffix == ".bin":
        return Firmware(path, BIN, size)
    raise FirmwareError(f"Sparky doesn't know what {path.name} is. It flashes .uf2, .bin, "
                        ".hex, .py and Arduino sketches.")

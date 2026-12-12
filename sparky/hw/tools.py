# The outside programs a flash may need, found once and named in plain words.

import importlib.util
import shutil
import sys
from dataclasses import dataclass


@dataclass
class Tools:
    arduino_cli: list = None       # command prefix, or None
    esptool: list = None
    serial_ok: bool = False        # pyserial is importable

    @classmethod
    def find(cls):
        arduino = None
        try:
            from ..arduino.cli import ArduinoCLI
            cli = ArduinoCLI.find()
            if cli is not None:
                arduino = cli.base()
        except Exception:          # a broken Arduino install must not stop UF2 flashing
            arduino = None
        return cls(arduino, find_esptool(), importlib.util.find_spec("serial") is not None)

    def missing(self, method):
        """None when the method can run here, else one sentence on what to get."""
        from . import boards as B
        if method == B.ARDUINO and not self.arduino_cli:
            return ("Arduino tools aren't set up yet. Open the Arduino panel and press "
                    "'Set up Arduino'.")
        if method == B.ESPTOOL and not self.esptool:
            return ("esptool isn't installed. In a terminal run: "
                    f"{sys.executable} -m pip install esptool")
        if method in (B.MICROPYTHON,) and not self.serial_ok:
            return ("Talking to MicroPython needs pyserial. In a terminal run: "
                    f"{sys.executable} -m pip install pyserial")
        return None


def find_esptool():
    if importlib.util.find_spec("esptool") is not None:
        return [sys.executable, "-m", "esptool"]
    for name in ("esptool", "esptool.py"):
        found = shutil.which(name)
        if found:
            return [found]
    return None

# Files on a MicroPython board: list, read, delete, check free space and
# send, over the same raw REPL that uploads main.py. No mpremote needed.

import ast

from .repl import ReplError

DIR = 0x4000


def _safe(name):
    name = name.replace("\\", "/")
    if not name or ".." in name.split("/") or any(c in name for c in "\r\n\x00"):
        raise ReplError("That file name isn't allowed on the board.")
    return name


class BoardFiles:
    def __init__(self, repl):
        self.repl = repl

    def ls(self, path="/"):
        """[(name, size, is_dir)], folders first, then by name."""
        out = self.repl.exec(
            f"import os\nfor e in os.ilistdir({_safe(path)!r}):\n"
            " s=e[3] if len(e)>3 else 0\n print(repr((e[0],e[1],s)))")
        entries = []
        for line in out.splitlines():
            line = line.strip()
            if line:
                name, kind, size = ast.literal_eval(line)
                entries.append((name, size, kind == DIR))
        return sorted(entries, key=lambda e: (not e[2], e[0].lower()))

    def get(self, name):
        out = self.repl.exec(
            f"try:\n import binascii as h\nexcept ImportError:\n import ubinascii as h\n"
            f"f=open({_safe(name)!r},'rb')\nwhile 1:\n b=f.read(192)\n if not b:break\n"
            " print(h.hexlify(b).decode())\nf.close()")
        return bytes.fromhex("".join(out.split()))

    def put(self, name, data, progress=None):
        self.repl.put(_safe(name), data, progress)

    def rm(self, name):
        safe = _safe(name)
        if not safe.strip("/"):
            raise ReplError("Sparky won't delete the whole drive.")
        self.repl.exec(f"import os\ntry:\n os.remove({safe!r})\nexcept OSError:\n"
                       f" os.rmdir({safe!r})")

    def mkdir(self, name):
        self.repl.exec(f"import os\nos.mkdir({_safe(name)!r})")

    def df(self):
        """(total bytes, free bytes) of the board's drive."""
        out = self.repl.exec("import os\ns=os.statvfs('/')\nprint(s[0]*s[2],s[0]*s[3])")
        total, free = (int(x) for x in out.split())
        return total, free


def size_words(n):
    for unit in ("bytes", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return f"{n} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024

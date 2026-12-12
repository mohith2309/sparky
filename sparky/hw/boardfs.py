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

    def info(self):
        """What the board says about itself: MicroPython version, chip, speed,
        free memory and its unique id. Anything the board can't tell is left out."""
        out = self.repl.exec(
            "import os\nd={}\n"
            "try:\n u=os.uname()\n d['version']=u.release\n d['machine']=u.machine\n"
            " d['system']=u.sysname\nexcept Exception:\n pass\n"
            "try:\n import machine\n d['freq']=machine.freq()\nexcept Exception:\n pass\n"
            "try:\n import machine,binascii\n"
            " d['id']=binascii.hexlify(machine.unique_id()).decode()\nexcept Exception:\n pass\n"
            "try:\n import gc\n gc.collect()\n d['ram_free']=gc.mem_free()\n"
            " d['ram_used']=gc.mem_alloc()\nexcept Exception:\n pass\n"
            "print(repr(d))")
        line = out.strip().splitlines()[-1] if out.strip() else "{}"
        try:
            data = ast.literal_eval(line)
        except (ValueError, SyntaxError):
            raise ReplError("The board answered with something Sparky didn't understand.")
        if isinstance(data.get("freq"), tuple):     # some ports give (cpu, bus, ...)
            data["freq"] = data["freq"][0]
        return {k: v for k, v in data.items() if v not in (None, "")}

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


def info_words(info):
    """[(label, words)] for the board info, in the order a person reads it."""
    rows = []
    if "machine" in info:
        rows.append(("Board", info["machine"]))
    if "version" in info:
        rows.append(("MicroPython", info["version"]))
    if "freq" in info:
        rows.append(("Speed", f"{info['freq'] / 1_000_000:g} MHz"))
    if "ram_free" in info:
        total = info["ram_free"] + info.get("ram_used", 0)
        rows.append(("Memory free", f"{size_words(info['ram_free'])} of {size_words(total)}"))
    if "id" in info:
        rows.append(("Unique id", info["id"]))
    return rows

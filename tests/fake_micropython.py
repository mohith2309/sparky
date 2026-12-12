# A pretend MicroPython board for the tests: a raw REPL that really runs the
# code it gets, against a drive kept in a dict.

import io


class FakeMicroPython:
    """A raw REPL that really runs the code it gets, against a pretend drive."""

    def __init__(self, files=None, block=4096, blocks=256, about=None):
        self.drive = dict(files or {})
        # what os.uname / machine / gc say; None: a board too old to answer
        self.about = about      # "/main.py" -> bytes; "/lib" -> None (a folder)
        self.block, self.blocks = block, blocks
        self.out = bytearray()
        self.buf = b""

    # serial port side
    def write(self, data):
        for byte in data:
            b = bytes([byte])
            if b == b"\x01":
                self.out += b"raw REPL; CTRL-B to exit\r\n>"
            elif b == b"\x04" and self.buf:
                code, self.buf = self.buf.decode(), b""
                self.out += b"OK"
                printed, err = self.run(code)
                self.out += printed.encode() + b"\x04" + err.encode() + b"\x04>"
            elif b not in (b"\x02", b"\x03", b"\r", b"\x04"):
                self.buf += b

    def read(self, n):
        chunk, self.out = bytes(self.out[:n]), self.out[n:]
        return chunk

    in_waiting = 0

    def reset_input_buffer(self):
        self.out = bytearray()

    # the board side
    def _path(self, name):
        return "/" + name.strip("/") if name not in ("", "/") else "/"

    def run(self, code):
        out = io.StringIO()
        fs = self
        handles = getattr(self, "handles", {})
        self.handles = handles

        class OS:
            @staticmethod
            def ilistdir(path):
                base = fs._path(path).rstrip("/") + "/"
                for full, data in sorted(fs.drive.items()):
                    if full.startswith(base) and "/" not in full[len(base):]:
                        yield (full[len(base):], 0x4000 if data is None else 0x8000, 0,
                               0 if data is None else len(data))

            @staticmethod
            def remove(name):
                p = fs._path(name)
                if fs.drive.get(p, b"") is None or p not in fs.drive:
                    raise OSError(2)
                del fs.drive[p]

            @staticmethod
            def rmdir(name):
                p = fs._path(name)
                if p not in fs.drive or any(k.startswith(p + "/") for k in fs.drive):
                    raise OSError(39)
                del fs.drive[p]

            @staticmethod
            def mkdir(name):
                fs.drive[fs._path(name)] = None

            @staticmethod
            def stat(name):
                return (0x8000, 0, 0, 0, 0, 0, len(fs.drive[fs._path(name)]))

            @staticmethod
            def statvfs(_path):
                used = sum(len(d) for d in fs.drive.values() if d) // fs.block
                return (fs.block, fs.block, fs.blocks, fs.blocks - used, 0, 0, 0, 0, 0, 255)

        class File(io.BytesIO):
            def __init__(self, name, mode):
                self.name, self.mode = fs._path(name), mode
                if "r" in mode and self.name not in fs.drive:
                    raise OSError(2)
                super().__init__(fs.drive.get(self.name) or b"" if "r" in mode else b"")

            def close(self):
                if "w" in self.mode:
                    fs.drive[self.name] = self.getvalue()
                super().close()

        import binascii

        about = self.about or {}
        if "release" in about:
            from types import SimpleNamespace
            OS.uname = staticmethod(lambda: SimpleNamespace(
                sysname=about.get("sysname", "rp2"), release=about["release"],
                machine=about.get("machine", "Raspberry Pi Pico with RP2040")))

        class Machine:
            @staticmethod
            def freq():
                if "freq" not in about:
                    raise AttributeError("freq")
                return about["freq"]

            @staticmethod
            def unique_id():
                return about.get("uid", b"\xe6\x61\x38\x10")

        class GC:
            @staticmethod
            def collect():
                pass

            @staticmethod
            def mem_free():
                return about.get("free", 180000)

            @staticmethod
            def mem_alloc():
                return about.get("used", 12000)

        def fake_import(name, *a, **k):
            if name == "os":
                return OS
            if name == "machine" and about:
                return Machine
            if name == "gc" and about:
                return GC
            if name in ("binascii", "ubinascii"):
                return binascii
            return __import__(name, *a, **k)

        g = handles.setdefault("g", {})
        g["__builtins__"] = dict(__builtins__.__dict__ if hasattr(__builtins__, "__dict__")
                                 else __builtins__, open=File, __import__=fake_import,
                                 print=lambda *a, **k: print(*a, **k, file=out))
        try:
            exec(code, g)
        except Exception as err:
            return out.getvalue(), f"Traceback:\n{type(err).__name__}: {err}\n"
        return out.getvalue(), ""

    def close(self):
        pass

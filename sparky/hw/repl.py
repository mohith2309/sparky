# Put .py files on a MicroPython board over its USB serial REPL.
#
# This is the "raw REPL" protocol that mpremote and Thonny use, written out
# so Sparky needs no extra tool: Ctrl-C stops the running program, Ctrl-A
# enters raw mode, each chunk of code is sent and ended with Ctrl-D, and the
# board answers "OK", then its output, then 0x04, then any error, then 0x04.

import time

CTRL_A, CTRL_B, CTRL_C, CTRL_D = b"\x01", b"\x02", b"\x03", b"\x04"
RAW_PROMPT = b"raw REPL; CTRL-B to exit\r\n>"
CHUNK = 256


class ReplError(RuntimeError):
    pass


class RawRepl:
    """`port` is anything with read(n), write(b), in_waiting and
    reset_input_buffer(): a pyserial Serial, or a fake in the tests."""

    def __init__(self, port, timeout=10.0, clock=time.monotonic, sleep=time.sleep):
        self.port = port
        self.timeout = timeout
        self.clock = clock
        self.sleep = sleep

    def read_until(self, ending, timeout=None):
        deadline = self.clock() + (self.timeout if timeout is None else timeout)
        data = b""
        while not data.endswith(ending):
            chunk = self.port.read(1)
            if chunk:
                data += chunk
                continue
            if self.clock() > deadline:
                raise ReplError("The board stopped answering. Unplug it, plug it back in "
                                "and try again.")
            self.sleep(0.01)
        return data

    def enter(self):
        self.port.write(b"\r" + CTRL_C + CTRL_C)        # stop whatever is running
        self.sleep(0.1)
        self.port.reset_input_buffer()
        self.port.write(b"\r" + CTRL_A)
        got = self.read_until(RAW_PROMPT, timeout=5)
        if RAW_PROMPT not in got:
            raise ReplError("The board didn't answer like MicroPython. Is MicroPython "
                            "installed on it?")

    def exec(self, code):
        """Run code on the board in raw mode and return what it printed."""
        if isinstance(code, str):
            code = code.encode("utf-8")
        for i in range(0, len(code), CHUNK):
            self.port.write(code[i:i + CHUNK])
            self.sleep(0.01)
        self.port.write(CTRL_D)
        if self.read_until(b"OK", timeout=5)[-2:] != b"OK":
            raise ReplError("The board didn't accept the code.")
        out = self.read_until(CTRL_D)[:-1]
        err = self.read_until(CTRL_D)[:-1]
        self.read_until(b">")
        if err:
            raise ReplError(_friendly(err.decode("utf-8", "replace")))
        return out.decode("utf-8", "replace")

    def put(self, name, data, progress=None):
        """Write a file onto the board's own drive, then check its size."""
        if isinstance(data, str):
            data = data.encode("utf-8")
        safe = name.replace("\\", "/")
        if not safe or ".." in safe.split("/") or any(c in safe for c in "\r\n'\""):
            raise ReplError("That file name isn't allowed on the board.")
        self.exec(f"f=open({safe!r},'wb')\nw=f.write")
        step = 128
        for i in range(0, len(data), step):
            self.exec(f"w({data[i:i + step]!r})")
            if progress:
                progress(min(len(data), i + step), len(data))
        self.exec("f.close()")
        size = self.exec(f"import os\nprint(os.stat({safe!r})[6])").strip()
        if size != str(len(data)):
            raise ReplError(f"{name} arrived as {size} bytes instead of {len(data)}. Try again.")

    def leave(self, reset=True):
        self.port.write(CTRL_B)
        if reset:
            self.port.write(CTRL_D)     # soft reset: main.py starts running


def _friendly(error):
    last = error.strip().splitlines()[-1] if error.strip() else error
    if "OSError: 28" in last or "ENOSPC" in last:
        return "The board's drive is full. Delete some files from it first."
    if "MemoryError" in last:
        return "The board ran out of memory. Make the file smaller."
    return f"The board said: {last}"

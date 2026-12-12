# A build saved as a small JSON file (.sparkbuild): which board, which parts,
# any pins you chose yourself and the idea it started from. Open it again and
# the wiring, parts list and code come back exactly the same.

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import boards as B
from .pins import PARTS, plan_pins

SUFFIX = ".sparkbuild"
VERSION = 1


class BuildError(ValueError):
    pass


@dataclass
class Build:
    board: str = "uno"
    parts: list = field(default_factory=list)
    fixed: dict = field(default_factory=dict)
    idea: str = ""
    name: str = "My build"
    notes: str = ""

    def plan(self):
        return plan_pins(self.board, self.parts, self.fixed)

    def to_json(self):
        return json.dumps({"sparky_build": VERSION, **asdict(self)}, indent=2) + "\n"

    def save(self, path):
        path = Path(path)
        if path.suffix != SUFFIX:
            path = path.with_suffix(SUFFIX)
        path.write_text(self.to_json(), encoding="utf-8")
        return path


def from_idea(idea, board=None):
    return Build(board=board or idea.boards[0], parts=list(idea.parts), idea=idea.id,
                 name=idea.name)


def loads(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise BuildError(f"This build file is damaged (line {err.lineno}).") from None
    if not isinstance(data, dict) or "sparky_build" not in data:
        raise BuildError("This isn't a Sparky build file.")
    if data["sparky_build"] > VERSION:
        raise BuildError("This build was made by a newer Sparky. Update Sparky to open it.")
    board = str(data.get("board", ""))
    try:
        B.get(board)
    except KeyError:
        raise BuildError(f"This build uses a board Sparky doesn't know: '{board}'.") from None
    parts = [str(p) for p in data.get("parts", [])]
    unknown = [p for p in parts if p not in PARTS]
    if unknown:
        raise BuildError(f"This build has parts Sparky doesn't know: {', '.join(unknown)}.")
    fixed = {str(k): str(v) for k, v in (data.get("fixed") or {}).items()}
    return Build(board, parts, fixed, str(data.get("idea", "")),
                 str(data.get("name", "My build")), str(data.get("notes", "")))


def load(path):
    return loads(Path(path).read_text(encoding="utf-8"))

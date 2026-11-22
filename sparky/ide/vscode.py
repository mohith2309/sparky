# VS Code extension support: color themes and snippets.
#
# A .vsix file is a zip with extension/package.json describing what it
# "contributes". Sparky reads only the parts it can use safely — color
# themes and code snippets — and never runs any code from an extension.
# Extensions can come from a .vsix file or from Open VSX (open-vsx.org),
# the open marketplace that VS Code-compatible editors share.

import json
import plistlib
import posixpath
import re
import shutil
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from xml.parsers.expat import ExpatError

from ..paths import USER_DIR

VSCODE_DIR = USER_DIR / "vscode-extensions"
OPEN_VSX = "https://open-vsx.org/api/-/search"
MAX_FILE = 5 * 1024 * 1024
MAX_TOTAL = 20 * 1024 * 1024    # all theme and snippet files of one extension together
MAX_FILES = 200
USER_AGENT = "Sparky-IDE/2.0 (+https://sparky-code.web.app)"


def ssl_context():
    """HTTPS certificates that also work inside bundled apps."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


# ---------- tolerant JSON (VS Code files allow comments and trailing commas) ----------

def parse_jsonc(text):
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    cleaned = re.sub(r",(\s*[}\]])", r"\1", "".join(out))
    return json.loads(cleaned)


# ---------- installing ----------

class ExtensionError(Exception):
    pass


def _safe_join(root, relative):
    relative = posixpath.normpath(relative.replace("\\", "/")).lstrip("/")
    if relative.startswith(".."):
        raise ExtensionError(f"unsafe path in extension: {relative}")
    return root / relative


def _inside(root, relative):
    """root/relative, but never a file outside root (no "..", no absolute paths, no links out)."""
    if not isinstance(relative, str) or not relative:
        raise ExtensionError("unsafe path in extension")
    path = _safe_join(root, relative)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ExtensionError(f"unsafe path in extension: {relative}")
    return path


# The publisher and name come from the .vsix itself, so anyone can write anything
# there. Marketplace names use letters, digits and - _ + $ ~ only: no dots and no
# slashes, so "<publisher>.<name>" is always one folder right inside VSCODE_DIR.
_NAME_PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+$~-]{0,99}")


def _name_part(value, what):
    if not isinstance(value, str) or not _NAME_PART.fullmatch(value):
        raise ExtensionError(f"That extension's {what} isn't a valid extension name.")
    return value


def _member(path):
    """The zip member "extension/<path>" for a path in package.json, or None if it points outside."""
    member = posixpath.normpath("extension/" + path.replace("\\", "/").lstrip("./"))
    return member if member.startswith("extension/") else None


def _contributions(contributes, kind):
    entries = contributes.get(kind) if isinstance(contributes, dict) else None
    if not isinstance(entries, list):
        return []
    return [e for e in entries if isinstance(e, dict) and isinstance(e.get("path"), str)
            and e["path"] and _member(e["path"])]


def install_vsix(vsix_path):
    """Install themes and snippets from a .vsix. Returns the extension summary."""
    try:
        archive = zipfile.ZipFile(vsix_path)
    except (zipfile.BadZipFile, OSError) as err:
        raise ExtensionError(f"That isn't a VS Code extension file ({err}).")
    with archive:
        try:
            with archive.open("extension/package.json") as member:
                raw = member.read(MAX_FILE + 1)     # stop early: a tiny .vsix can inflate to gigabytes
            if len(raw) > MAX_FILE:
                raise ExtensionError("That .vsix has an oversized extension/package.json.")
            manifest = parse_jsonc(raw.decode("utf-8-sig"))
        except KeyError:
            raise ExtensionError("That .vsix has no extension/package.json.")
        except (ValueError, UnicodeDecodeError):
            raise ExtensionError("That .vsix has a damaged extension/package.json.")
        if not isinstance(manifest, dict):
            raise ExtensionError("That .vsix has a damaged extension/package.json.")
        fallback = re.sub(r"[^A-Za-z0-9]+", "-", Path(vsix_path).stem).strip("-") or "extension"
        publisher = _name_part(manifest.get("publisher", "unknown"), "publisher")
        name = _name_part(manifest.get("name", fallback), "name")
        ext_id = f"{publisher}.{name}".lower()
        contributes = manifest.get("contributes", {})
        themes = _contributions(contributes, "themes")
        snippets = _contributions(contributes, "snippets")
        if not themes and not snippets:
            raise ExtensionError(f'"{manifest.get("displayName", name)}" has no color '
                                 "themes or snippets — Sparky can use only those.")

        VSCODE_DIR.mkdir(parents=True, exist_ok=True)
        target = _inside(VSCODE_DIR, ext_id)
        if target.parent.resolve() != VSCODE_DIR.resolve() or target.is_symlink():
            raise ExtensionError(f"unsafe path in extension: {ext_id}")
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        wanted = {_member(x["path"]) for x in themes + snippets}
        names = set(archive.namelist())
        budget = {"files": 0, "bytes": 0}   # Codex Security scan 2026-11-21: cap the whole install, not only each file.

        def copy(member):
            info = archive.getinfo(member)
            if info.file_size > MAX_FILE:
                raise ExtensionError(f"{member} is too big to be a theme or snippet file.")
            budget["files"] += 1
            budget["bytes"] += info.file_size
            if budget["files"] > MAX_FILES or budget["bytes"] > MAX_TOTAL:
                raise ExtensionError("That .vsix has too many or too big theme and snippet files.")
            dest = _inside(target, member[len("extension/"):])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(member))

        def copy_next_to(member, relative):
            if isinstance(relative, str) and relative:
                inc = posixpath.normpath(posixpath.join(posixpath.dirname(member),
                                                        relative.replace("\\", "/")))
                if inc.startswith("extension/") and inc in names:
                    copy(inc)

        try:
            for member in wanted:
                if member in names:
                    copy(member)
                    # themes may "include" a base theme file next to them
                    try:
                        data = parse_jsonc(archive.read(member).decode("utf-8-sig"))
                    except (ValueError, UnicodeDecodeError):
                        data = {}
                    if isinstance(data, dict):
                        copy_next_to(member, data.get("include"))
                        copy_next_to(member, data.get("tokenColors"))
        except Exception:
            shutil.rmtree(target, ignore_errors=True)     # leave no half-installed extension behind
            raise

    summary = {
        "id": ext_id,
        "name": manifest.get("displayName") or name,
        "publisher": publisher,
        "version": manifest.get("version", ""),
        "description": manifest.get("description", ""),
        "themes": [{"label": str(t.get("label") or t.get("id") or Path(t["path"]).stem),
                    "ui": str(t.get("uiTheme", "vs-dark")),
                    "path": _member(t["path"])[len("extension/"):]} for t in themes],
        "snippets": [{"language": str(s.get("language", "")),
                      "path": _member(s["path"])[len("extension/"):]} for s in snippets],
    }
    (target / "sparky-extension.json").write_text(json.dumps(summary, indent=2))
    return summary


def installed():
    if not VSCODE_DIR.is_dir():
        return []
    found = []
    for meta in sorted(VSCODE_DIR.glob("*/sparky-extension.json")):
        try:
            data = json.loads(meta.read_text())
        except (OSError, ValueError):
            continue
        # an extension is only ever the folder it was installed into
        if isinstance(data, dict) and data.get("id") == meta.parent.name:
            found.append(data)
    return found


def uninstall(ext_id):
    target = VSCODE_DIR / ext_id
    if target.is_dir() and target.parent == VSCODE_DIR:
        shutil.rmtree(target)


# ---------- themes ----------

def _next_to(path, relative, root):
    """A file a theme refers to, kept inside its own extension folder."""
    return _inside(root, posixpath.join(path.parent.relative_to(root).as_posix(), str(relative)))


def _load_theme_file(path, depth=0, root=None):
    root = root or path.parent
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".tmtheme":
        plist = plistlib.loads(text.encode("utf-8"))
        return {"tokenColors": plist.get("settings", [])}
    data = parse_jsonc(text)
    if not isinstance(data, dict):
        raise ExtensionError("That theme file isn't a VS Code theme.")
    if depth < 3 and data.get("include"):
        base = _load_theme_file(_next_to(path, data["include"], root), depth + 1, root)
        merged = dict(base)
        merged["colors"] = {**base.get("colors", {}), **data.get("colors", {})}
        merged["tokenColors"] = list(base.get("tokenColors", [])) + \
            list(data.get("tokenColors", []) if isinstance(data.get("tokenColors"), list) else [])
        for key in ("type", "name"):
            if key in data:
                merged[key] = data[key]
        data = merged
    if isinstance(data.get("tokenColors"), str):
        extra = _load_theme_file(_next_to(path, data["tokenColors"], root), depth + 1, root)
        data["tokenColors"] = extra.get("tokenColors", [])
    return data


def all_themes():
    """[(theme key, label, is_dark)] for every installed VS Code theme."""
    themes = []
    for ext in installed():
        for t in ext["themes"]:
            key = f"vscode:{ext['id']}:{t['label']}"
            themes.append((key, t["label"], t["ui"] not in ("vs", "hc-light")))
    return themes


def _hex(color, under=None):
    """VS Code colors are #rgb, #rrggbb or #rrggbbaa; Qt wants opaque #rrggbb."""
    if not isinstance(color, str) or not color.startswith("#"):
        return None
    c = color[1:]
    if len(c) in (3, 4):
        c = "".join(ch * 2 for ch in c)
    if len(c) == 6:
        return "#" + c.lower()
    if len(c) == 8:
        rgb, alpha = c[:6], int(c[6:], 16) / 255
        base = (under or "#000000").lstrip("#")
        mixed = [round(int(rgb[i:i + 2], 16) * alpha + int(base[i:i + 2], 16) * (1 - alpha))
                 for i in (0, 2, 4)]
        return "#" + "".join(f"{v:02x}" for v in mixed)
    return None


def _mix(a, b, amount):
    a, b = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - amount) + int(b[i:i + 2], 16) * amount):02x}"
                         for i in (0, 2, 4))


def theme_palette(key, light, dark):
    """Turn an installed VS Code theme into a Sparky palette."""
    _, ext_id, label = key.split(":", 2)
    ext = next((e for e in installed() if e["id"] == ext_id), None)
    if ext is None:
        return None
    entry = next((t for t in ext["themes"] if t["label"] == label), None)
    if entry is None:
        return None
    root = VSCODE_DIR / ext_id
    try:
        theme = _load_theme_file(_inside(root, entry["path"]), root=root)
    except (OSError, ValueError, ExtensionError, ExpatError):
        return None          # a broken or unsafe theme falls back to Sparky's own
    is_dark = entry["ui"] not in ("vs", "hc-light")
    p = dict(dark if is_dark else light)
    colors = theme.get("colors", {})

    def pick(*keys, under=None):
        for k in keys:
            value = _hex(colors.get(k), under)
            if value:
                return value
        return None

    editor_bg = pick("editor.background") or p["editor_bg"]
    p["editor_bg"] = editor_bg
    p["text"] = pick("editor.foreground", "foreground", under=editor_bg) or p["text"]
    p["bg"] = pick("titleBar.activeBackground", "sideBar.background",
                   "editorGroupHeader.tabsBackground", under=editor_bg) or editor_bg
    p["panel"] = pick("sideBar.background", "panel.background", under=editor_bg) or p["panel"]
    p["panel2"] = pick("input.background", "dropdown.background", "tab.inactiveBackground",
                       under=editor_bg) or _mix(p["panel"], p["text"], 0.08)
    p["border"] = pick("panel.border", "sideBar.border", "editorGroup.border",
                       "contrastBorder", under=editor_bg) or _mix(editor_bg, p["text"], 0.15)
    p["muted"] = pick("descriptionForeground", "tab.inactiveForeground",
                      "sideBar.foreground", under=editor_bg) or _mix(p["text"], editor_bg, 0.4)
    p["faint"] = _mix(p["muted"], editor_bg, 0.35)
    p["accent"] = pick("button.background", "activityBarBadge.background", "focusBorder",
                       under=editor_bg) or p["accent"]
    p["accent2"] = pick("textLink.foreground", "progressBar.background",
                        under=editor_bg) or p["accent2"]
    p["line_hl"] = pick("editor.lineHighlightBackground", under=editor_bg) or \
        _mix(editor_bg, p["text"], 0.05)
    p["sel"] = pick("editor.selectionBackground", under=editor_bg) or _mix(editor_bg, p["accent2"], 0.3)
    p["gutter"] = pick("editorLineNumber.foreground", under=editor_bg) or p["muted"]
    p["run_hl"] = _mix(editor_bg, p["accent2"], 0.22)
    p["err_hl"] = _mix(editor_bg, p["accent"], 0.22)

    wanted = {
        "syn_com": ("comment",),
        "syn_str": ("string",),
        "syn_num": ("constant.numeric", "constant"),
        "syn_cmd": ("keyword.control", "keyword", "storage.type", "storage"),
        "syn_word": ("support.function", "entity.name.function", "variable.language",
                     "support", "variable"),
    }
    scopes = {}
    for rule in theme.get("tokenColors", []):
        if not isinstance(rule, dict):
            continue
        fg = _hex(rule.get("settings", {}).get("foreground"), editor_bg)
        scope = rule.get("scope")
        if not fg or not scope:
            continue
        for s in ([scope] if isinstance(scope, str) else scope):
            for part in str(s).split(","):
                scopes.setdefault(part.strip(), fg)
    for token, candidates in wanted.items():
        for scope in candidates:
            if scope in scopes:
                p[token] = scopes[scope]
                break
    p["theme_name"] = label
    return p


# ---------- snippets ----------

LANGUAGE_ALIASES = {"javascript": ("javascript", "javascriptreact"),
                    "python": ("python",), "html": ("html",), "css": ("css",),
                    "json": ("json", "jsonc"), "markdown": ("markdown",),
                    "sparky": ("sparky",)}


def snippets_for(language_id):
    """{prefix: (body, description)} from every installed extension."""
    names = LANGUAGE_ALIASES.get(language_id, (language_id,))
    found = {}
    for ext in installed():
        for entry in ext["snippets"]:
            if entry["language"] not in names:
                continue
            try:
                data = parse_jsonc(_inside(VSCODE_DIR / ext["id"], entry["path"])
                                   .read_text(encoding="utf-8-sig"))
            except (OSError, ValueError, ExtensionError):
                continue
            if not isinstance(data, dict):
                continue
            for title, snip in data.items():
                if not isinstance(snip, dict) or "body" not in snip:
                    continue
                body = snip["body"]
                body = "\n".join(body) if isinstance(body, list) else str(body)
                prefixes = snip.get("prefix", title)
                for prefix in ([prefixes] if isinstance(prefixes, str) else prefixes):
                    found.setdefault(str(prefix), (body, snip.get("description", title)))
    return found


# ---------- Open VSX marketplace ----------

def search_open_vsx(query, category=None, size=24):
    params = {"query": query, "size": size, "sortBy": "relevance", "sortOrder": "desc"}
    if category:
        params["category"] = category
    url = OPEN_VSX + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=20, context=ssl_context()) as response:
        data = json.loads(response.read().decode("utf-8"))
    results = []
    for e in data.get("extensions", []):
        download = e.get("files", {}).get("download")
        if not download:
            continue
        results.append({
            "id": f"{e.get('namespace')}.{e.get('name')}".lower(),
            "name": e.get("displayName") or e.get("name"),
            "publisher": e.get("namespace"),
            "version": e.get("version", ""),
            "description": e.get("description", ""),
            "downloads": e.get("downloadCount", 0),
            "download": download,
        })
    return results


def download_and_install(url):
    if urllib.parse.urlsplit(str(url)).scheme != "https":
        raise ExtensionError("Extensions can only be downloaded over HTTPS.")
    VSCODE_DIR.mkdir(parents=True, exist_ok=True)
    temp = VSCODE_DIR / "_download.vsix"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60, context=ssl_context()) as response, \
            open(temp, "wb") as f:
        total = 0
        while True:
            chunk = response.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > 80 * 1024 * 1024:
                raise ExtensionError("That extension is too big to download.")
            f.write(chunk)
    try:
        return install_vsix(temp)
    finally:
        temp.unlink(missing_ok=True)

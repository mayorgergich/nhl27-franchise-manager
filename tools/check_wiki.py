"""Checks the pages in wiki/: python tools/check_wiki.py [--net]

- every bold label in capitals is in a text of the app (QML, Python, presets), every other bold text is in KNOWN below
- every link between pages, every link into the guides and every #heading leads somewhere, and every picture is in docs/
- every page is on Home and in the sidebar, and has the same parts
--net also asks GitHub whether the addresses outside the wiki answer."""
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
WIKI = ROOT / "wiki"
REPO = "https://github.com/mayorgergich/nhl27-franchise-manager"
RAW = "https://raw.githubusercontent.com/mayorgergich/nhl27-franchise-manager/main/"
# bold, but not a label of the app: where it comes from
KNOWN = {
    "Windows": ["Extract All", "More info", "Run anyway", "Properties"],
    "GitHub": ["Assets"],
    "the game": ["Customize > Active Roster", "Custom"],
    "columns of the CSV files": ["Team", "ID", "First", "Last", "Pos", "Age", "League"],
}
CAPITALS = {"NHL", "FFmpeg", "AWAY", "CSV", "PNG", "JPG", "USB", "NTFS", "THREES", "ALTERNATE", "BETA"}     # capitals in a sentence that are no label; ALTERNATE, THREES: the game
LABEL = re.compile(r"^[^a-z]*[A-Z][^a-z]*$")
BOLD = re.compile(r"\*\*(.+?)\*\*")
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")


def words(text):
    return re.sub(r"[^\w&?'+]+", " ", text).casefold().strip()


def app_texts():
    out = []
    for folder in ("app", "nhl27core", "music"):
        for f in (ROOT / folder).rglob("*"):
            if f.suffix in (".qml", ".py") and f.name != "shots.py":  # shots.py only takes the pictures
                s = f.read_text(encoding="utf-8")
                out += [(words(m[1] if m[1] is not None else m[2]), f"{f.relative_to(ROOT)}:{s.count(chr(10), 0, m.start()) + 1}")
                        for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'', s)]
            elif f.suffix == ".nhl27preset":
                out += [(words(x), f.name) for x in re.findall(r'"([^"\n]+)"', f.read_text(encoding="utf-8"))]
    return out


def anchors(text):
    """The #names GitHub gives to the headings."""
    out = set()
    for h in re.findall(r"^#+ (.+)$", re.sub(r"```.*?```", "", text, flags=re.S), re.M):
        h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h).replace("*", "").replace("`", "").lower()
        out.add(re.sub(r"[^\w\- ]", "", h).replace(" ", "-"))
    return out


def main():
    texts, bad, used, net = app_texts(), [], {}, set()
    known = {x for v in KNOWN.values() for x in v}
    pages = {f.stem: f.read_text(encoding="utf-8") for f in sorted(WIKI.glob("*.md"))}
    linked = {}
    for name, text in pages.items():
        plain = re.sub(r"```.*?```", "", text, flags=re.S)
        for m in BOLD.finditer(plain):
            bold = m[1].strip()
            if bold in known or name == "_Sidebar":
                continue
            body = re.sub(r"[:.,]+$", "", bold)
            if not LABEL.match(body):
                used.setdefault("not a label", []).append(f"{name}: {bold}")
                continue
            for part in body.split(" > "):
                w = words(part)
                hit = next((at for t, at in texts if t == w), None) or next((at for t, at in texts if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", t)), None)
                if w and not hit:
                    bad.append(f"{name}: label not in the app: {part}")
                used.setdefault(part, []).append(hit)
        prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", plain)
        for m in re.finditer(r"(?<![\w.])[A-Z][A-Z']+(?: (?:[A-Z][A-Z']*|\d+)(?!\w))*(?!\w)", prose):    # labels inside a sentence or a longer bold text
            w = words(m[0])
            if m[0] not in CAPITALS and not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", t) for t, _ in texts):
                bad.append(f"{name}: capitals not in the app: {m[0]}")
        for m in LINK.finditer(plain):
            picture, _, to = m.groups()
            address, _, at = to.partition("#")
            if picture:
                if not address.startswith(RAW) or not (ROOT / address[len(RAW):]).is_file():
                    bad.append(f"{name}: no such picture: {to}")
                net.add(address)
            elif address == REPO + "/wiki" or address.startswith(REPO + "/wiki/"):
                page = unquote(address[len(REPO + "/wiki/"):]) or "Home"
                linked.setdefault(name, set()).add(page)
                if page not in pages:
                    bad.append(f"{name}: no such page: {page}")
                elif at and at not in anchors(pages[page]):
                    bad.append(f"{name}: no such heading: {page}#{at}")
            elif address == REPO or address.startswith(REPO + "/blob/main/"):
                f = ROOT / (address[len(REPO + "/blob/main/"):] or "README.md")
                if not f.is_file() or at and at not in anchors(f.read_text(encoding="utf-8")):
                    bad.append(f"{name}: no such place: {to}")
                net.add(address)
            elif address.startswith("https://"):
                net.add(address)
            else:
                bad.append(f"{name}: odd address: {to}")
        if name not in ("Home", "_Sidebar"):
            if not re.match(r"# .+\?|# It doesn't work\. .+\?", text):
                bad.append(f"{name}: the title is not a question")
            for lot in ("Home", "_Sidebar"):
                if f"/wiki/{name})" not in pages[lot]:
                    bad.append(f"{name}: not in {lot}")
    if "--net" in sys.argv:
        for a in sorted(net):
            try:
                with urllib.request.urlopen(urllib.request.Request(a, method="HEAD", headers={"User-Agent": "check"}), timeout=20) as r:
                    print(r.status, a)
            except OSError as e:
                bad.append(f"does not answer: {a} ({e})")
    if "-v" in sys.argv:
        for k, v in sorted(used.items()):
            print(f"{k}: {v if k == 'not a label' else v[0]}")
    print("\n".join(bad) or f"{len(pages)} files, {len(used)} labels: all good")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())

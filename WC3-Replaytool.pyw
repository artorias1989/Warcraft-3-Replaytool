#!/usr/bin/env python3
"""
WC3-Replaytool
--------------
Liest Warcraft-III-Replays (.w3g, Reforged inkl. 2.0.x) und zeigt pro Spieler Hotkeys/Kontrollgruppen,
APM, Einheiten & Gebäude, geschätzte Ausgaben und den Ingame-Chat; benennt Replays sinnvoll um.

Start:  Doppelklick (pythonw) oder  python WC3-Replaytool.pyw [replay.w3g]
Test ohne GUI:  python WC3-Replaytool.pyw --text replay.w3g
Benötigt nur die Python-Standardbibliothek (Python 3.8+).
Eigene Einheitennamen (Rechtsklick in der Oberfläche) landen in
WC3-Replaytool_Namen.json neben diesem Programm und lassen sich dort auch von Hand bearbeiten.
"""
import base64
import bisect
import collections
import datetime
import json
import math
import os
import queue
import re
import struct
import sys
import urllib.parse
import threading
import time
import zlib

# ---------------------------------------------------------------------------
# Einheiten-/Gebäudenamen
# ---------------------------------------------------------------------------

_FILE_LOCK = threading.RLock()


def write_json_atomic(path, data, **kw):
    """JSON sicher schreiben: erst in eine Zwischendatei, dann ersetzen – ein Absturz oder gleichzeitiges
    Lesen sieht nie eine halb geschriebene Datei. Wirft OSError bei Fehlern."""
    tmp = path + ".tmp"
    with _FILE_LOCK:
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, **kw)
                f.flush()
                os.fsync(f.fileno())
        except (OSError, TypeError, ValueError):
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:           # Windows: Datei gerade von Virenscanner/Leser geöffnet
                if attempt == 4:
                    raise
                import time
                time.sleep(0.05)

NAMES = {
    # Human
    "Hamg": "Archmage", "Hmkg": "Mountain King", "Hpal": "Paladin", "Hblm": "Blood Mage",
    "hpea": "Peasant", "hfoo": "Footman", "hkni": "Knight", "hrif": "Rifleman",
    "hmtm": "Mortar Team", "hgyr": "Flying Machine", "hgry": "Gryphon Rider",
    "hmpr": "Priest", "hsor": "Sorceress", "hmtt": "Siege Engine", "hspt": "Spell Breaker",
    "hdhw": "Dragonhawk Rider", "hwat": "Water Elemental", "hphx": "Phoenix",
    "htow": "Town Hall", "hkee": "Keep", "hcas": "Castle", "hhou": "Farm",
    "halt": "Altar of Kings", "hbar": "Barracks", "hbla": "Blacksmith", "hlum": "Lumber Mill",
    "hwtw": "Scout Tower", "hgtw": "Guard Tower", "hctw": "Cannon Tower", "hatw": "Arcane Tower",
    "harm": "Workshop", "hars": "Arcane Sanctum", "hgra": "Gryphon Aviary", "hvlt": "Arcane Vault",
    # Orc
    "Obla": "Blademaster", "Ofar": "Far Seer", "Otch": "Tauren Chieftain", "Oshd": "Shadow Hunter",
    "opeo": "Peon", "ogru": "Grunt", "ohun": "Troll Headhunter", "otbk": "Troll Berserker",
    "ocat": "Demolisher", "oshm": "Shaman", "odoc": "Troll Witch Doctor", "ospw": "Spirit Walker",
    "orai": "Raider", "okod": "Kodo Beast", "owyv": "Wind Rider", "otbr": "Troll Batrider",
    "otau": "Tauren", "osw1": "Spirit Wolf",
    "ogre": "Great Hall", "ostr": "Stronghold", "ofrt": "Fortress", "oalt": "Altar of Storms",
    "obar": "Barracks", "ofor": "War Mill", "otto": "Tauren Totem", "osld": "Spirit Lodge",
    "obea": "Beastiary", "otrb": "Orc Burrow", "ovln": "Voodoo Lounge", "owtw": "Watch Tower",
    # Undead
    "Udea": "Death Knight", "Ulic": "Lich", "Udre": "Dreadlord", "Ucrl": "Crypt Lord",
    "uaco": "Acolyte", "ugho": "Ghoul", "ucry": "Crypt Fiend", "ugar": "Gargoyle",
    "uabo": "Abomination", "umtw": "Meat Wagon", "unec": "Necromancer", "uban": "Banshee",
    "uobs": "Obsidian Statue", "ubsp": "Destroyer", "ufro": "Frost Wyrm", "ushd": "Shade",
    "uske": "Skeleton Warrior", "uskm": "Skeletal Mage",
    "unpl": "Necropolis", "unp1": "Halls of the Dead", "unp2": "Black Citadel",
    "uaod": "Altar of Darkness", "usep": "Crypt", "ugrv": "Graveyard", "uzig": "Ziggurat",
    "uzg1": "Spirit Tower", "uzg2": "Nerubian Tower", "utod": "Temple of the Damned",
    "uslh": "Slaughterhouse", "utom": "Tomb of Relics", "ubon": "Boneyard", "usap": "Sacrificial Pit",
    # Night Elf
    "Edem": "Demon Hunter", "Ekee": "Keeper of the Grove", "Emoo": "Priestess of the Moon",
    "Ewar": "Warden",
    "ewsp": "Wisp", "esen": "Huntress", "earc": "Archer", "edry": "Dryad",
    "edoc": "Druid of the Claw", "edot": "Druid of the Talon", "ehip": "Hippogryph",
    "ehpr": "Hippogryph Rider", "echm": "Chimaera", "efdr": "Faerie Dragon",
    "emtg": "Mountain Giant", "ebal": "Glaive Thrower", "efon": "Treant",
    "etol": "Tree of Life", "etoa": "Tree of Ages", "etoe": "Tree of Eternity",
    "emow": "Moon Well", "eaom": "Ancient of War", "eaoe": "Ancient of Lore",
    "eaow": "Ancient of Wind", "etrp": "Ancient Protector", "edob": "Hunter's Hall",
    "eate": "Altar of Elders", "eden": "Ancient of Wonders", "edos": "Chimaera Roost",
    "egol": "Entangled Gold Mine",
    # Neutral
    "Nalc": "Alchemist", "Nbrn": "Dark Ranger", "Nbst": "Beastmaster", "Nfir": "Firelord",
    "Nngs": "Naga Sea Witch", "Npbm": "Pandaren Brewmaster", "Nplh": "Pit Lord", "Ntin": "Tinker",
    "ngme": "Goblin Merchant", "ntav": "Tavern", "ngol": "Gold Mine", "nmer": "Mercenary Camp",
    "ngad": "Goblin Laboratory", "nmrk": "Marketplace",
    "Npal": "Forsaken Paladin",     # Taverne, seit Forsaken-Kingdom-Update
    "ngsp": "Goblin Sapper", "nzep": "Goblin Zeppelin", "ngir": "Goblin Shredder",
    "ugol": "Haunted Gold Mine", "nfoh": "Fountain of Health",
    # Beschwörungen
    "ndr1": "Dark Minion", "ucs1": "Carrion Beetle", "osp1": "Serpent Ward", "ohwd": "Healing Ward",
    "oeye": "Sentry Ward", "otot": "Stasis Trap", "nlv1": "Lava Spawn", "nqb1": "Quilbeast",
    "nwe1": "Hawk", "ngz1": "Bear", "ninf": "Infernal", "nbal": "Doom Guard", "espv": "Spirit of Vengeance",
    "hpxe": "Phoenix Egg", "ncg1": "Clockwerk Goblin", "ncgb": "Pocket Factory", "nowl": "Owl Scout",
    # häufige Söldner / übernommene Creeps
    "nfsh": "Forest Troll High Priest", "nfsp": "Forest Troll Shadow Priest", "nftr": "Forest Troll",
    "nftb": "Forest Troll Berserker", "nftk": "Forest Troll Warlord",
    "nogr": "Ogre Warrior", "nogm": "Ogre Mauler", "nogl": "Ogre Lord", "nomg": "Ogre Magi",
    "ngno": "Gnoll", "ngnb": "Gnoll Brute", "ngna": "Gnoll Poacher", "ngns": "Gnoll Assassin",
    "ngnw": "Gnoll Warden", "ngnv": "Gnoll Overseer",
    "nkob": "Kobold", "nkog": "Kobold Geomancer", "nkot": "Kobold Tunneler", "nkol": "Kobold Taskmaster",
    "nsat": "Satyr", "nsts": "Satyr Shadowdancer", "nstl": "Satyr Soulstealer", "nsth": "Satyr Hellcaller",
    "ndtr": "Dark Troll", "ndtp": "Dark Troll Shadow Priest", "ndtt": "Dark Troll Trapper",
    "ndtb": "Dark Troll Berserker", "ndth": "Dark Troll High Priest", "ndtw": "Dark Troll Warlord",
    "nhrr": "Harpy Rogue", "nhrw": "Harpy Windwitch", "nhrh": "Harpy Storm-hag", "nhrq": "Harpy Queen",
    "ncea": "Centaur Archer", "ncen": "Centaur Outrunner", "ncer": "Centaur Drudge",
    "ncim": "Centaur Impaler", "ncks": "Centaur Sorcerer", "ncnk": "Centaur Khan",
    "nrog": "Rogue", "nban": "Bandit", "nbrg": "Brigand", "nass": "Assassin", "nenf": "Enforcer",
    "nbld": "Bandit Lord", "nwiz": "Apprentice Wizard", "nwzr": "Rogue Wizard", "nwzg": "Renegade Wizard",
    "nwzd": "Dark Wizard", "nmrl": "Murloc Tiderunner", "nmrr": "Murloc Huntsman", "nmfs": "Murloc Flesheater",
    "nmrm": "Murloc Nightcrawler", "nmmu": "Murloc Mutant",
    "nfrl": "Furbolg", "nfrs": "Furbolg Shaman", "nfrb": "Furbolg Tracker", "nfrg": "Furbolg Champion",
    "nfre": "Furbolg Elder Shaman", "nfra": "Furbolg Ursa Warrior",
}

# Forschungen (Stufen tauchen als mehrfacher Auftrag auf)
NAMES.update({
    "Rhme": "Iron Forged Swords", "Rhra": "Black Gunpowder", "Rhar": "Iron Plating",
    "Rhla": "Studded Leather Armor", "Rhac": "Improved Masonry", "Rhde": "Defend",
    "Rhan": "Animal War Training", "Rhpt": "Priest Adept Training", "Rhst": "Sorceress Adept Training",
    "Rhri": "Long Rifles", "Rhlh": "Improved Lumber Harvesting", "Rhfl": "Flare",
    "Rhgb": "Flying Machine Bombs", "Rhse": "Magic Sentry",
    "Rome": "Steel Melee Weapons", "Rora": "Steel Ranged Weapons", "Roar": "Steel Armor",
    "Rwdm": "War Drums Damage Increase", "Ropg": "Pillage", "Robs": "Berserker Strength",
    "Rowd": "Witch Doctor Adept Training", "Rost": "Shaman Adept Training",
    "Rowt": "Spirit Walker Adept Training", "Roen": "Ensnare", "Rovs": "Envenomed Spears",
    "Rolf": "Liquid Fire", "Rotr": "Troll Regeneration", "Rorb": "Reinforced Defenses",
    "Rosp": "Spiked Barricades", "Robk": "Berserker Upgrade",
    "Rume": "Unholy Strength", "Rura": "Creature Attack", "Ruar": "Unholy Armor",
    "Rucr": "Creature Carapace", "Rune": "Necromancer Adept Training", "Ruba": "Banshee Adept Training",
    "Rufb": "Freezing Breath", "Rusf": "Stone Form", "Rubu": "Burrow", "Rusl": "Skeletal Longevity",
    "Rupc": "Disease Cloud", "Rusm": "Skeletal Mastery", "Rusp": "Destroyer Form",
    "Ruac": "Cannibalize", "Rugf": "Ghoul Frenzy", "Ruwb": "Web",
    "Resm": "Strength of the Moon", "Rema": "Moon Armor", "Resw": "Strength of the Wild",
    "Rerh": "Reinforced Hides", "Reuv": "Ultravision", "Rews": "Well Spring",
    "Renb": "Nature's Blessing", "Reib": "Improved Bows", "Remk": "Marksmanship",
    "Resc": "Sentinel", "Remg": "Upgrade Moon Glaive", "Redt": "Druid of the Talon Adept Training",
    "Redc": "Druid of the Claw Adept Training", "Reht": "Hippogryph Taming",
    "Recb": "Corrosive Breath", "Rehs": "Hardened Skin", "Rers": "Resistant Skin",
})
# häufige Gegenstände aus Läden
ITEMS = {
    "hslv": "Healing Salve", "plcl": "Lesser Clarity Potion", "shea": "Scroll of Healing",
    "stwp": "Scroll of Town Portal", "pnvl": "Potion of Invulnerability", "dust": "Dust of Appearance",
    "phea": "Potion of Healing", "pman": "Potion of Mana", "sreg": "Scroll of Regeneration",
    "tret": "Tome of Retraining", "rnec": "Rod of Necromancy", "spre": "Staff of Preservation",
    "spro": "Scroll of Protection", "cnob": "Circlet of Nobility", "skul": "Sacrificial Skull",
    "tgrh": "Tiny Great Hall", "stel": "Staff of Teleportation", "moon": "Moonstone",
    "ritd": "Ritual Dagger", "shas": "Scroll of Speed", "ocor": "Orb of Corruption",
    "oli2": "Orb of Lightning",
}
NAMES.update(ITEMS)

BUILDINGS = {
    "htow", "hkee", "hcas", "hhou", "halt", "hbar", "hbla", "hlum", "hwtw", "hgtw", "hctw", "hatw",
    "harm", "hars", "hgra", "hvlt",
    "ogre", "ostr", "ofrt", "oalt", "obar", "ofor", "otto", "osld", "obea", "otrb", "ovln", "owtw",
    "unpl", "unp1", "unp2", "uaod", "usep", "ugrv", "uzig", "uzg1", "uzg2", "utod", "uslh", "utom",
    "ubon", "usap", "ugol",
    "etol", "etoa", "etoe", "emow", "eaom", "eaoe", "eaow", "etrp", "edob", "eate", "eden", "edos", "egol",
    "ntav", "ngme", "nmer", "ngad", "nmrk", "ngol",
}
UPGRADES = {"hkee", "hcas", "hgtw", "hctw", "hatw", "ostr", "ofrt", "unp1", "unp2", "uzg1", "uzg2",
            "etoa", "etoe"}
MAIN_HALLS = {"htow", "ogre", "unpl", "etol"}
TINY_HALLS = {"tcas", "tgrh"}           # Gegenstände „Tiny Castle“ / „Tiny Great Hall“ -> Haupthaus per Item


def is_tiny_hall(code):
    if code in TINY_HALLS:
        return True
    name = NAMES.get(code, "")
    return category(code) == "Items" and name.startswith("Tiny ") and any(
        w in name for w in ("Castle", "Hall", "Necropolis", "Tree of"))
NEUTRAL_BUILDINGS = {"ntav", "ngme", "nmer", "ngad", "nmrk", "ngol", "nfoh"}
RACE_LETTER = {"Human": "h", "Orc": "o", "Undead": "u", "Night Elf": "e"}
WORKERS = {"hpea", "opeo", "uaco", "ewsp"}

# Standardkosten (Gold, Holz) – Ausbauten nur der Aufpreis. Werte nach klassischem
# Melee-Stand; Blizzard-Balancepatches können einzelne Werte geändert haben.
# Hier anpassen, wenn etwas nicht stimmt.
COSTS = {
    "hpea": (75, 0), "hfoo": (135, 0), "hrif": (205, 30), "hkni": (245, 60), "hmpr": (135, 10),
    "hsor": (155, 20), "hspt": (215, 30), "hmtm": (180, 70), "hgyr": (90, 30), "hmtt": (195, 60),
    "hgry": (280, 70), "hdhw": (200, 30),
    "htow": (385, 185), "hkee": (320, 210), "hcas": (360, 210), "hhou": (80, 20), "halt": (180, 50),
    "hbar": (160, 60), "hbla": (140, 60), "hlum": (120, 0), "hwtw": (30, 20), "hgtw": (70, 50),
    "hctw": (170, 100), "hatw": (70, 50), "harm": (140, 140), "hars": (150, 140), "hgra": (140, 150),
    "hvlt": (130, 30),
    "opeo": (75, 0), "ogru": (200, 0), "ohun": (135, 20), "ocat": (220, 50), "oshm": (130, 20),
    "odoc": (145, 25), "ospw": (195, 35), "orai": (180, 40), "okod": (255, 60), "owyv": (265, 40),
    "otbr": (160, 40), "otau": (280, 80),
    "ogre": (385, 185), "ostr": (315, 190), "ofrt": (325, 190), "oalt": (180, 50), "obar": (180, 50),
    "ofor": (205, 0), "otto": (135, 155), "osld": (150, 150), "obea": (145, 140), "otrb": (160, 40),
    "ovln": (130, 30), "owtw": (110, 80),
    "uaco": (75, 0), "ugho": (120, 0), "ucry": (215, 40), "ugar": (185, 30), "uabo": (240, 70),
    "umtw": (230, 50), "unec": (145, 0), "uban": (155, 30), "uobs": (200, 35), "ufro": (385, 120),
    "unpl": (255, 0), "unp1": (320, 210), "unp2": (325, 230), "uaod": (180, 50), "usep": (200, 50),
    "ugrv": (215, 0), "uzig": (150, 0), "uzg1": (145, 40), "uzg2": (100, 20), "utod": (155, 140),
    "uslh": (140, 135), "utom": (130, 30), "ubon": (175, 200), "usap": (75, 150),
    "ewsp": (60, 0), "earc": (130, 10), "esen": (195, 20), "ebal": (210, 65), "edry": (145, 60),
    "edoc": (255, 80), "edot": (135, 20), "ehip": (160, 20), "efdr": (155, 25), "emtg": (425, 100),
    "etol": (340, 185), "etoa": (320, 180), "etoe": (330, 200), "emow": (180, 40), "eaom": (150, 60),
    "eaoe": (155, 145), "eaow": (150, 140), "etrp": (135, 80), "edob": (210, 100), "eate": (180, 50),
    "eden": (90, 30), "edos": (140, 190),
}

CATEGORIES = ["Heroes", "Units", "Buildings", "Upgrades", "Research", "Items"]

# Item-Preise (Gold) – Standardwerte. Liegt die itemdata.slk aus dem eigenen Spiel vor (CascView-Export),
# werden stattdessen die exakten Preise der installierten Spielversion verwendet.
ITEM_COSTS = {
    "hslv": 100, "plcl": 70, "shea": 250, "stwp": 350, "phea": 150, "pman": 200, "dust": 75,
    "tret": 300, "cnob": 175, "bspd": 150, "pinv": 100, "pnvl": 150,
}
ITEM_COSTS_EXACT = False
NAMES.setdefault("oli2", "Orb of Lightning")


def _parse_slk(text):
    """Minimaler SYLK-Leser -> Liste von Zeilen (dict Spaltenname -> Wert)."""
    cells, x, y = {}, 1, 1
    for line in text.splitlines():
        if not line.startswith("C;"):
            continue
        val = None
        for part in line.split(";")[1:]:
            if part[:1] == "X":
                x = int(part[1:])
            elif part[:1] == "Y":
                y = int(part[1:])
            elif part[:1] == "K":
                val = part[1:].strip('"')
        if val is not None:
            cells[(y, x)] = val
    if not cells:
        return []
    header = {x: v for (y, x), v in cells.items() if y == 1}
    rows = collections.defaultdict(dict)
    for (y, x), v in cells.items():
        if y > 1 and x in header:
            rows[y][header[x]] = v
    return list(rows.values())


def _prices_file():
    return _data_file("Prices")


def _skip_scan_dir(name):
    """Ordner, die beim Suchen nach Spieldaten nie etwas enthalten (eigener Cache, Build-Ordner)."""
    low = name.lower()
    return low.endswith("_iconcache") or low in ("__pycache__", "build", "dist", ".git")


def _newer(path, than):
    try:
        return os.path.getmtime(path) > than
    except OSError:
        return False


def refresh_game_data(folders, force=False):
    """Namen und Preise erneut aus den angegebenen Ordnern übernehmen – nur neuere Dateien, mit force
    (Import-Knopf) auch ältere, z. B. wenn jemand eine fehlende Datei später dazulegt."""
    load_game_data(folders, rescan=True, force=force)
    load_game_costs(folders, rescan=True, force=force)


def load_game_costs(folders, rescan=False, force=False):
    """Preise aus den eigenen Spieldaten. Wie bei den Icons reicht es, die SLK-Dateien einmal bereitzustellen:
    Die gelesenen Preise werden in WC3-Replaytool_Preise.json gespeichert, danach können die Dateien weg."""
    global ITEM_COSTS_EXACT
    stored = {}
    try:
        with open(_prices_file(), encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        stored = {}
    found = {}
    # Schon übernommen? Dann nicht bei jedem Start Tausende Dateien durchsuchen (Icon-Cache, Export …).
    # Neu eingelesen wird nur, was neuer ist als der gespeicherte Stand: SLK-Dateien direkt im Tool-Ordner
    # (bei jedem Start geprüft) oder im Icon-Export (beim Icon-Import, rescan=True).
    have = stored.get("items") and stored.get("units")
    since = os.path.getmtime(_prices_file()) if have and os.path.isfile(_prices_file()) else 0
    try:
        for fn in os.listdir(app_dir()):
            if fn.lower() in SLK_FILES and _newer(os.path.join(app_dir(), fn), since):
                found[fn.lower()] = os.path.join(app_dir(), fn)
    except OSError:
        pass
    for folder in (folders if (rescan or not have) else []):
        if not folder or not os.path.isdir(folder):
            continue
        old_rules = {}                                     # _balance = Werte alter Spielversionen: nur als Notlösung
        for root_dir, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not _skip_scan_dir(d)]
            for fn in files:
                low = fn.lower()
                if low in SLK_FILES and low not in found \
                        and _newer(os.path.join(root_dir, fn), 0 if force else since):
                    (old_rules if "_balance" in root_dir.lower() else found).setdefault(low, os.path.join(root_dir, fn))
        for low, path in old_rules.items():
            found.setdefault(low, path)
    items, units = dict(stored.get("items", {})), dict(stored.get("units", {}))
    research = dict(stored.get("research", {}))
    changed = False
    try:
        if "itemdata.slk" in found:
            with open(found["itemdata.slk"], encoding="latin-1") as f:
                for row in _parse_slk(f.read()):
                    code, gold = row.get("itemID"), row.get("goldcost")
                    if code and gold not in (None, "", "-"):
                        items[code] = int(float(gold))
            changed = True
        if "unitbalance.slk" in found:
            with open(found["unitbalance.slk"], encoding="latin-1") as f:
                for row in _parse_slk(f.read()):
                    code = row.get("unitBalanceID")
                    g, w = row.get("goldcost"), row.get("lumbercost")
                    if code and g not in (None, "", "-") and w not in (None, "", "-"):
                        units[code] = [int(float(g)), int(float(w))]
            changed = True
        if "upgradedata.slk" in found:                       # Forschungskosten je Stufe: Basis + Zuschlag
            with open(found["upgradedata.slk"], encoding="latin-1") as f:
                for row in _parse_slk(f.read()):
                    code = row.get("upgradeid")
                    vals = [row.get(k) for k in ("goldbase", "goldmod", "lumberbase", "lumbermod")]
                    if code and all(v not in (None, "", "-") for v in vals):
                        research[code] = [int(float(v)) for v in vals]
            changed = True
    except (OSError, ValueError):
        pass
    if changed:                                              # einmal übernehmen und dauerhaft merken
        try:
            write_json_atomic(_prices_file(), {"items": items, "units": units, "research": research},
                              indent=1, sort_keys=True)
        except OSError:
            pass
    if items:
        ITEM_COSTS.update(items)
        ITEM_COSTS_EXACT = True
    for code, (g, w) in units.items():
        if code in COSTS and code not in UPGRADE_FROM:
            COSTS[code] = (g, w)
        elif code[:1] in "HOUEN" and code[:1].isupper() and g:   # Heldenpreise (2./3. Held) aus den Spieldaten
            HERO_PRICES[code] = (g, w)
    # Ausbauten (Keep, Festung, Türme …): die Spieldaten enthalten den Gesamtpreis inkl. Vorstufe –
    # bezahlt wird beim Ausbau nur der Unterschied
    for code, base in UPGRADE_FROM.items():
        if code in units and base in units:
            g, w = units[code][0] - units[base][0], units[code][1] - units[base][1]
            if g >= 0 and w >= 0:
                COSTS[code] = (g, w)
    RESEARCH_COSTS.update({k: tuple(v) for k, v in research.items()})
    PRICE_STATUS.update(items=len(items), units=len(units), research=len(research), exact=bool(items))
    return found


PRICE_STATUS = {"items": 0, "units": 0, "research": 0, "exact": False}
SLK_FILES = ("itemdata.slk", "unitbalance.slk", "upgradedata.slk")
RESEARCH_COSTS = {}             # Forschung -> (Gold Basis, Gold je Stufe, Holz Basis, Holz je Stufe)


def research_cost(code, level):
    """Kosten (Gold, Holz) einer Forschungsstufe – nur mit importierter upgradedata.slk bekannt."""
    c = RESEARCH_COSTS.get(code)
    if not c:
        return None
    return c[0] + (level - 1) * c[1], c[2] + (level - 1) * c[3]
DATA_STATUS = {"names": 0, "art": 0, "lang": ""}


def _gamedata_file():
    return _data_file("GameData")


def _clean_game_text(t):
    t = re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", t)              # Farbcodes |cffxxxxxx … |r
    return t.strip().strip('"').strip()


# Namens- und Icon-Zuordnungsdateien, die auch außerhalb eines „units“-Ordners erkannt werden
GAME_TXT = re.compile(r"(human|orc|undead|nightelf|neutral|campaign|common|item)?(unit|ability|upgrade|item)?"
                      r"(skin)?(strings|func|skin)\.txt")


def load_game_data(folders, rescan=False, force=False):
    """Namen (…strings.txt) und Icon-Zuordnung (…func.txt) aus dem eigenen Spiel übernehmen – einmalig,
    danach in WC3-Replaytool_Spieldaten.json gespeichert. Englische Texte haben Vorrang vor deutschen."""
    try:
        with open(_gamedata_file(), encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        stored = {}
    names, art = dict(stored.get("names", {})), dict(stored.get("art", {}))
    lang = {"deutsch": "German", "englisch": "English"}.get(stored.get("lang", ""), stored.get("lang", ""))
    strings, funcs = [], []
    # Einzelne Spieldateien direkt im Tool-Ordner (z. B. abilityskinstrings.txt aus CascView) – auch dann
    # übernehmen, wenn schon Daten gespeichert sind, sofern sie neuer sind als der gespeicherte Stand.
    known_mtime = 0
    try:
        known_mtime = os.path.getmtime(_gamedata_file()) if names else 0
        for fn in os.listdir(app_dir()):
            low, full = fn.lower(), os.path.join(app_dir(), fn)
            if low.endswith(".txt") and os.path.getmtime(full) > known_mtime:
                if low.endswith("strings.txt"):
                    strings.append(full)
                elif low.endswith(("func.txt", "skin.txt")):
                    funcs.append(full)
    except OSError:
        pass
    # schon übernommen -> nur beim Icon-Import (rescan) erneut suchen, und dann nur neuere Dateien
    for folder in (folders if (rescan or not names) else []):
        if not folder or not os.path.isdir(folder):
            continue
        for root_dir, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not _skip_scan_dir(d)]
            low_root = root_dir.lower().replace("\\", "/")
            in_units = "/units" in low_root or low_root.endswith("units")
            for fn in files:
                low, full = fn.lower(), os.path.join(root_dir, fn)
                if not in_units and not GAME_TXT.fullmatch(low):
                    continue
                if not _newer(full, 0 if force else known_mtime):
                    continue
                if low.endswith("strings.txt") and full not in strings:
                    strings.append(full)
                elif low.endswith(("func.txt", "skin.txt")) and full not in funcs:
                    funcs.append(full)
    if strings or funcs:
        new_names, new_art = {}, {}
        # andere Sprachen zuerst einlesen, englische danach (überschreiben) – so gewinnt Englisch, falls beides da ist
        strings.sort(key=lambda p_: (2 if "enus" in p_.lower() else 0 if "_locales" in p_.lower() or
                                     "dede" in p_.lower() else 1, "_balance" not in p_.lower(), p_))
        for path in strings:
            code = None
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("[") and "]" in line:
                            code = line[1:line.index("]")]
                        elif code and line.lower().startswith("name="):
                            raw = line[5:].strip()
                            if raw.startswith('"'):                # "Name, mit Komma",…
                                end = raw.find('"', 1)
                                raw = raw[1:end] if end > 0 else raw[1:]
                            else:                                  # Stufe 1,Stufe 2,Stufe 3 -> erste
                                raw = raw.split(",")[0]
                            val = _clean_game_text(raw)
                            if val:
                                new_names[code] = val
            except OSError:
                continue
        for path in funcs:
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    parse_func_art(f.read(), new_art)
            except OSError:
                continue
        if new_names or new_art:
            names.update(new_names)
            art.update(new_art)
            lang = "German" if strings and all("dede" in p_.lower() for p_ in strings) else ("English" if strings else lang)
            try:
                write_json_atomic(_gamedata_file(), {"names": names, "art": art, "lang": lang},
                                  ensure_ascii=False, indent=0, sort_keys=True)
            except OSError:
                pass
    for code, name in names.items():
        NAMES[code] = name                         # Namen aus dem Spiel; eigene Umbenennungen bleiben vorrangig
    for code, btn in art.items():
        if btn.startswith("btn"):
            have = ICON_CANDIDATES.get(code, "")
            if btn[3:] not in have.split():
                ICON_CANDIDATES[code] = (have + " " + btn[3:]).strip()
    DATA_STATUS.update(names=len(names), art=len(art), lang=lang)


def parse_func_art(text, art):
    """[Code] … Art=ReplaceableTextures\\CommandButtons\\BTNxyz.blp -> art[code] = "btnxyz"."""
    code = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and "]" in line:
            code = line[1:line.index("]")]
        elif code and line.lower().startswith("art=") and code not in art:
            first = line[4:].split(",")[0].strip().strip('"')
            if first:
                art[code] = os.path.splitext(first.replace("/", "\\").split("\\")[-1])[0].lower()
TIER_UPGRADES = {"hkee", "hcas", "ostr", "ofrt", "unp1", "unp2", "etoa", "etoe"}
UPGRADE_FROM = {"hkee": "htow", "hcas": "hkee", "ostr": "ogre", "ofrt": "ostr", "unp1": "unpl", "unp2": "unp1",
                "etoa": "etol", "etoe": "etoa", "hgtw": "hwtw", "hctw": "hwtw", "hatw": "hwtw",
                "uzg1": "uzig", "uzg2": "uzig"}

# Heldenfähigkeiten (Code -> Name). Unbekannte (z. B. neue Helden) erscheinen als Code und lassen
# sich per Rechtsklick benennen.
NAMES.update({
    "AHbz": "Blizzard", "AHwe": "Summon Water Elemental", "AHab": "Brilliance Aura", "AHmt": "Mass Teleport",
    "AHtb": "Storm Bolt", "AHtc": "Thunder Clap", "AHbh": "Bash", "AHav": "Avatar",
    "AHhb": "Holy Light", "AHds": "Divine Shield", "AHad": "Devotion Aura", "AHre": "Resurrection",
    "AHfs": "Flame Strike", "AHbn": "Banish", "AHdr": "Siphon Mana", "AHpx": "Phoenix",
    "AOwk": "Wind Walk", "AOmi": "Mirror Image", "AOcr": "Critical Strike", "AOww": "Bladestorm",
    "AOcl": "Chain Lightning", "AOfs": "Far Sight", "AOsf": "Feral Spirit", "AOeq": "Earthquake",
    "AOsh": "Shockwave", "AOws": "War Stomp", "AOae": "Endurance Aura", "AOre": "Reincarnation",
    "AOhw": "Healing Wave", "AOhx": "Hex", "AOsw": "Serpent Ward", "AOvd": "Big Bad Voodoo",
    "AUdc": "Death Coil", "AUdp": "Death Pact", "AUau": "Unholy Aura", "AUan": "Animate Dead",
    "AUcs": "Carrion Swarm", "AUsl": "Sleep", "AUav": "Vampiric Aura", "AUin": "Inferno",
    "AUfn": "Frost Nova", "AUfa": "Frost Armor", "AUfu": "Frost Armor", "AUdr": "Dark Ritual",
    "AUdd": "Death and Decay", "AUim": "Impale", "AUts": "Spiked Carapace", "AUcb": "Carrion Beetles",
    "AUls": "Locust Swarm",
    "AEmb": "Mana Burn", "AEim": "Immolation", "AEev": "Evasion", "AEme": "Metamorphosis",
    "AEer": "Entangling Roots", "AEfn": "Force of Nature", "AEah": "Thorns Aura", "AEtq": "Tranquility",
    "AHfa": "Searing Arrows", "AEst": "Scout", "AEar": "Trueshot Aura", "AEsf": "Starfall",
    "AEbl": "Blink", "AEfk": "Fan of Knives", "AEsh": "Shadow Strike", "AEsv": "Spirit of Vengeance",
    "ANfl": "Forked Lightning", "ANfa": "Frost Arrows", "ANms": "Mana Shield", "ANto": "Tornado",
    "ANsi": "Silence", "ANba": "Black Arrow", "ANdr": "Life Drain", "ANch": "Charm",
    "ANbf": "Breath of Fire", "ANdh": "Drunken Haze", "ANdb": "Drunken Brawler", "ANef": "Storm, Earth, and Fire",
    "ANsg": "Summon Bear", "ANsq": "Summon Quilbeast", "ANsw": "Summon Hawk", "ANst": "Stampede",
    "ANrf": "Rain of Fire", "ANht": "Howl of Terror", "ANca": "Cleaving Attack", "ANdo": "Doom",
    "ANsy": "Pocket Factory", "ANcs": "Cluster Rockets", "ANcp": "Righteous Fury", "AHcr": "Consecration",
    "AHpa": "Sacred Aura", "AHcl": "Cleansing Fire", "ANeg": "Engineering Upgrade", "ANrg": "Robo-Goblin",
    "ANso": "Soul Burn", "ANlm": "Summon Lava Spawn", "ANic": "Incinerate", "ANvc": "Volcano",
    "ANhs": "Healing Spray", "ANab": "Acid Bomb", "ANcr": "Chemical Rage", "ANtm": "Transmute",
})


HERO_SKILLS = {
    "Hamg": "AHbz AHwe AHab AHmt", "Hmkg": "AHtb AHtc AHbh AHav", "Hpal": "AHhb AHds AHad AHre",
    "Hblm": "AHfs AHbn AHdr AHpx", "Obla": "AOwk AOmi AOcr AOww", "Ofar": "AOcl AOfs AOsf AOeq",
    "Otch": "AOsh AOws AOae AOre", "Oshd": "AOhw AOhx AOsw AOvd", "Udea": "AUdc AUdp AUau AUan",
    "Udre": "AUcs AUsl AUav AUin", "Ulic": "AUfn AUfa AUfu AUdr AUdd", "Ucrl": "AUim AUts AUcb AUls",
    "Edem": "AEmb AEim AEev AEme", "Ekee": "AEer AEfn AEah AEtq", "Emoo": "AHfa AEst AEar AEsf",
    "Ewar": "AEbl AEfk AEsh AEsv", "Nngs": "ANfl ANfa ANms ANto", "Nbrn": "ANsi ANba ANdr ANch",
    "Npbm": "ANbf ANdh ANdb ANef", "Nbst": "ANsg ANsq ANsw ANst", "Nplh": "ANrf ANht ANca ANdo",
    "Ntin": "ANsy ANcs ANeg ANrg", "Nfir": "ANso ANlm ANic ANvc", "Nalc": "ANhs ANab ANcr ANtm",
}
HERO_SKILLS["Npal"] = "ANcp AHcr AHpa AHcl"       # Forsaken Paladin (Codes aus abilityskin.txt)
SKILL_HERO = {sk: hero for hero, sks in HERO_SKILLS.items() for sk in sks.split()}
# Varianten derselben Fähigkeit: Tinker nach „Engineering Upgrade“ (Stufe 1–3), Firelord-Incinerate in Reforged
SKILL_ALIAS = {"ANs1": "ANsy", "ANs2": "ANsy", "ANs3": "ANsy", "ANc1": "ANcs", "ANc2": "ANcs", "ANc3": "ANcs",
               "ANg1": "ANrg", "ANg2": "ANrg", "ANg3": "ANrg", "ANia": "ANic"}


ULTIMATES = set("AHmt AHav AHre AHpx AOww AOeq AOre AOvd AUan AUin AUdd AUls AEme AEtq AEsf AEsv "
                "ANto ANch ANef ANst ANdo ANrg ANvc ANtm AHcl".split())


def is_skill(code):
    return len(code) == 4 and code[0] == "A" and code[1] in "HOUEN"


RESULT_WIN, RESULT_LOSS = "Win", "Loss"

# Versorgung (Food) je Einheit; Helden 5, Beschwörungen 0
FOOD = {
    "hpea": 1, "hfoo": 2, "hrif": 3, "hkni": 4, "hmpr": 2, "hsor": 2, "hspt": 3, "hmtm": 3, "hgyr": 1,
    "hmtt": 3, "hgry": 4, "hdhw": 3,
    "opeo": 1, "ogru": 3, "ohun": 2, "otbk": 2, "ocat": 4, "oshm": 2, "odoc": 2, "ospw": 3, "orai": 3,
    "okod": 4, "owyv": 4, "otbr": 2, "otau": 5,
    "uaco": 1, "ugho": 2, "ucry": 3, "ugar": 2, "uabo": 4, "umtw": 4, "unec": 2, "uban": 2, "uobs": 3,
    "ubsp": 3, "ufro": 7,
    "ewsp": 1, "earc": 2, "esen": 3, "ebal": 3, "edry": 3, "edoc": 4, "edot": 2, "ehip": 2, "ehpr": 4,
    "echm": 5, "efdr": 2, "emtg": 7,
    "ngsp": 2, "nzep": 0, "ngir": 3,
}
MAX_SUPPLY = 100                       # mehr Versorgung (Food) gibt es im Spiel nicht
ARMY_POOL = {"otbk": "ohun", "ubsp": "uobs"}    # Berserker-Upgrade / Destroyer: zählen wie die Ausgangseinheit
ARMY_CAP_FROM = {"ehpr": "ehip"}       # Hippogryph Rider entsteht aus Hippogryph + Archer (nicht ausgebildet)
START_UNITS = {"Undead": {"ugho": 1}}  # Untote beginnen mit einem Ghul
ARMY_GRACE_MS = 20000                  # Einheit gilt nach ihrer letzten Erwähnung noch so lange als lebend
# Erfahrung, die ein Held insgesamt für Stufe 1..10 braucht (Melee-Standard)
HERO_XP = [0, 0, 200, 500, 900, 1400, 2000, 2700, 3500, 4400, 5400]


def is_research(code):
    return len(code) == 4 and code[0] == "R" and code[1] in "heouw" and code[2:].islower()


def category(code):
    if is_research(code):
        return "Research"
    if code in ITEMS or code in ITEM_COSTS:        # ITEM_COSTS: alle Gegenstände aus der itemdata.slk
        return "Items"
    if is_hero(code):
        return "Heroes"
    if code in UPGRADES:
        return "Upgrades"
    if code in BUILDINGS:
        return "Buildings"
    if code in NAMES and code[0] in "heoun":
        return "Units"
    return "Items"


def chat_channel(mode):
    if mode == 0:
        return "All"
    if mode == 1:
        return "Allies"
    if mode == 2:
        return "Observers"
    return "Private"


def w3c_url(name):
    return "https://w3champions.com/player/" + urllib.parse.quote(name, safe="")


# Morph-/Stufenformen -> gemeinsamer Name (Basis-Code)
FAMILY = {
    "ospm": "ospw",               # Spirit Walker (ätherisch)
    "edcm": "edoc",               # Druid of the Claw (Bär)
    "edtm": "edot",               # Druid of the Talon (Krähe)
    "ucrm": "ucry",               # Crypt Fiend (eingegraben)
    "ugrm": "ugar",               # Gargoyle (Steinform)
    "Edmm": "Edem",               # Demon Hunter (Metamorphose)
    "hmil": "hpea",               # Militia -> Peasant
    "Nrob": "Ntin",               # Tinker (Robo-Goblin)
    "hrtt": "hmtt",               # Siege Engine mit Barrage
    "hwt2": "hwat", "hwt3": "hwat",  # Wasserelementar Stufe 2/3
    "osw2": "osw1", "osw3": "osw1",  # Geisterwölfe
    "ndr2": "ndr1", "ndr3": "ndr1",  # Dark Minion
    "ucs2": "ucs1", "ucs3": "ucs1", "ucsB": "ucs1", "ucsC": "ucs1",  # Aaskäfer (auch eingegraben)
    "osp2": "osp1", "osp3": "osp1", "osp4": "osp1",  # Schlangenschutz
    "nlv2": "nlv1", "nlv3": "nlv1", "nqb2": "nqb1", "nqb3": "nqb1", "nqb4": "nqb1",
    "nwe2": "nwe1", "nwe3": "nwe1", "ngz2": "ngz1", "ngz3": "ngz1", "ngz4": "ngz1",
    "ncg2": "ncg1", "ncg3": "ncg1", "now2": "nowl", "now3": "nowl",
}
# Söldnerlager gibt es je Tileset unter nmr0 .. nmr9
FAMILY.update({"nmr%d" % i: "nmer" for i in range(10)})

RACE_BY_PREFIX = {"h": "Human", "o": "Orc", "u": "Undead", "e": "Night Elf"}
SLOT_RACES = [(0x01, "Human"), (0x02, "Orc"), (0x04, "Night Elf"), (0x08, "Undead"), (0x20, "Random")]

PLAYER_COLORS = ["#ff0303", "#0042ff", "#1ce6b9", "#540081", "#fffc01", "#fe8a0e", "#20c000",
                 "#e55bb0", "#959697", "#7ebff1", "#106246", "#4e2a04", "#9b0000", "#0000c3",
                 "#00eaff", "#be00fe", "#ebcd87", "#f8a48b", "#bfff80", "#dcb9eb", "#282828",
                 "#ebf0ff", "#00781e", "#a46f33"]

UNKNOWN = "?"

# Aktionen, die für APM zählen: echte Befehle, Auswahlen, Gruppen, Menütasten.
# Nicht gezählt: automatisch mitgesendete Aktionen (0x19/0x1A Untergruppe,
# 0x16 Abwählen, 0x7A Begleitdaten zu Befehlen) sowie Pausen/Chat/Sync.
# Zauber-Befehle (0xD0000 + n) je Held -> Fähigkeit. Aus echten Replays abgeleitet; Umschalter (Autocast
# an/aus) und Gegenstands-Befehle sind bewusst nicht dabei. Nicht aufgeführte Zauber werden nicht gezählt.
HERO_CASTS = {
    "Hamg": {0x079: "AHbz", 0x081: "AHwe"},
    "Hmkg": {0x07F: "AHtb", 0x080: "AHtc"},
    "Hpal": {0x07C: "AHhb"},
    "Hblm": {0x207: "AHdr", 0x208: "AHfs"},
    "Obla": {0x09B: "AOmi", 0x0A1: "AOwk"},
    "Ofar": {0x097: "AOcl", 0x09E: "AOsf"},
    "Otch": {0x09D: "AOsh", 0x09F: "AOws"},
    "Oshd": {0x215: "AOhw", 0x216: "AOhx", 0x218: "AOsw"},
    "Udea": {0x0FE: "AUdc"},
    "Ulic": {0x102: "AUfn", 0x101: "AUfu", 0x0FB: "AUdr"},
    "Ucrl": {0x24A: "AUcb", 0x24B: "AUim"},
    "Edem": {0x0D3: "AEmb"},
    "Ekee": {0x0CB: "AEer", 0x0D0: "AEfn"},
    "Emoo": {0x0D5: "AEst"},
    "Ewar": {0x22D: "AEbl", 0x22E: "AEfk", 0x22F: "AEsh"},
    "Nbst": {0x272: "ANsg", 0x273: "ANsq"},
    "Nngs": {0x26B: "ANfl"},
    "Nplh": {0x26C: "ANht"},
    "Ntin": {0x2B2: "ANsy"},
    "Nfir": {0x2BB: "ANlm"},
    "Npal": {0x2DE: "AHcr", 0x2E2: "ANcp"},
}
IGNORED_ORDERS = set()          # Befehls-IDs (unteres Byte von 0xD00xx), die keine Zauber sind
APM_ACTIONS = {0x10, 0x11, 0x12, 0x13, 0x14, 0x16, 0x17, 0x18, 0x1C, 0x1D, 0x1E,
               0x61, 0x66, 0x67, 0x68}


def family(code):
    return FAMILY.get(code, code)


def app_dir():
    """Ordner des Programms – beim Python-Skript der Skriptordner, bei der .exe der Ordner der .exe."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _data_file(suffix):
    """Datei neben dem Programm. Gibt es nur die Datei unter dem alten Namen (WC3 Hotkey Viewer),
    wird sie einmalig auf den neuen Namen umbenannt, damit nichts verloren geht."""
    folder = app_dir()
    new = os.path.join(folder, "WC3-Replaytool_%s.json" % suffix)
    if os.path.exists(new):
        return new
    german = OLD_DATA_NAMES.get(suffix, suffix)
    for old in (os.path.join(folder, "WC3-Replaytool_%s.json" % german),
                os.path.join(folder, "WC3_Hotkey_Viewer_%s.json" % german)):
        if os.path.exists(old):
            try:
                os.rename(old, new)
            except OSError:
                return old
            break
    return new


OLD_DATA_NAMES = {"Notes": "Notizen", "Names": "Namen", "Prices": "Preise", "GameData": "Spieldaten", "Settings": "Einstellungen",
                  "StatsCache": "Statistik-Cache"}


def _names_file():
    return _data_file("Names")


def load_overrides():
    """Eigene Namen des Nutzers (Code -> Name), gespeichert neben dem Programm."""
    try:
        with open(_names_file(), encoding="utf-8") as f:
            data = json.load(f)
        return {str(k): str(v) for k, v in data.items() if str(v).strip()}
    except (OSError, ValueError, AttributeError):
        return {}


def save_overrides():
    write_json_atomic(_names_file(), dict(sorted(OVERRIDES.items())), ensure_ascii=False, indent=2)


OVERRIDES = load_overrides()


def display_name(code):
    if code == UNKNOWN:
        return "Unknown"
    fam = family(code)
    name = OVERRIDES.get(fam) or NAMES.get(fam)
    if name:
        return name
    if is_skill(fam):
        return "Unknown ability (%s)" % fam
    return "%s (?)" % fam


def is_hero(code):
    return code[:1].isupper() and code != UNKNOWN and not is_research(code)


def readable(color, bg_lum=0.1):
    """Dunkle Spielerfarben (Lila, Dunkelgrau …) auf dunklem Grund aufhellen."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    lum = (0.299 * r * r + 0.587 * g * g + 0.114 * b * b) ** 0.5 / 255   # wahrgenommene Helligkeit
    if lum >= 0.42:
        return color
    k = 0.45
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * k) for c in (r, g, b))


def key_of_group(g):
    """Gruppe 0..9 im Replay -> Taste 1..9,0"""
    return str((g + 1) % 10)


class Content(collections.Counter):
    """Zähler Code -> Anzahl, zusätzlich .est = davon geschätzt."""
    def __init__(self):
        super().__init__()
        self.est = collections.Counter()


def fmt_time(ms):
    s = ms // 1000
    return "%d:%02d" % (s // 60, s % 60) if s < 3600 else "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
class ReplayError(Exception):
    pass


# feste Längen (Bytes nach der Aktions-ID), Stand Reforged 2.0.x
ACTION_LEN = {
    0x01: 0, 0x02: 0, 0x03: 1, 0x04: 0, 0x05: 0, 0x07: 4,
    0x10: 14, 0x11: 22, 0x12: 30, 0x13: 38, 0x14: 43,
    0x18: 2, 0x19: 12, 0x1A: 0, 0x1B: 9, 0x1C: 9, 0x1D: 8, 0x1E: 5,
    0x20: 0, 0x21: 8, 0x22: 0, 0x23: 0, 0x24: 0, 0x25: 0, 0x26: 0, 0x27: 5, 0x28: 5,
    0x29: 0, 0x2A: 0, 0x2B: 0, 0x2C: 0, 0x2D: 5, 0x2E: 4, 0x2F: 0, 0x30: 0, 0x31: 0, 0x32: 0,
    0x50: 5, 0x51: 9, 0x61: 0, 0x62: 12, 0x66: 0, 0x67: 0, 0x68: 12, 0x69: 16, 0x6A: 16,
    0x75: 1,
    0x7A: 16,   # neu in Reforged 2.0: Objekt-ID, Fähigkeit, Ziel-/Bau-ID
}


class Player:
    def __init__(self, pid, name):
        self.pid = pid
        self.name = name
        self.team = None
        self.color = 0
        self.race_flags = 0
        self.observer = False
        self.assignments = []                     # (zeit_ms, gruppe, [objekte])
        self.presses = collections.Counter()      # gruppe -> anzahl
        self.actions = 0
        self.apm_times = []                       # Zeitpunkte (ms) gezählter Aktionen
        self.left_ms = None                       # Zeitpunkt des Verlassens
        self.orders = []                          # (zeit_ms, code) Ausbilden/Bauen/Forschen/Kaufen
        self.cancels = 0                          # "Abbrechen"-Befehle
        self.queue_cancels = []                   # (zeit_ms, code) aus der Warteschlange entfernt
        self.transfers = []                       # (zeit_ms, empfänger_platz, gold, holz) an Verbündete geschickt
        self.item_point_uses = []                 # Zeitpunkte: Gegenstand auf einen Punkt benutzt (z. B. Tiny Hall)
        self.cancelled = []                       # (auftrag_ms, code, abbruch_ms) abgebrochene Forschung/Ausbau
        self.skills = []                          # (zeit_ms, held-objekt oder None, fähigkeit)
        self.leave = None                         # (reihenfolge, zeit_ms, grund, ergebnis)
        self.casts = []                           # (zeit_ms, befehls-id, fokussiertes objekt) – Zauber u. Ä.
        self.pauses = 0                           # Pausen ausgelöst

    @property
    def slot_race(self):
        for bit, name in SLOT_RACES:
            if self.race_flags & bit:
                return name
        return "?"


class Replay:
    def __init__(self, path, header_only=False):
        self.path = path
        self.players = {}
        self.types = {}            # (objid1, objid2) -> letzter gesehener Typ-Code
        self.type_hist = collections.defaultdict(list)   # obj -> [(zeit, code)] bei jedem Typwechsel
        self.use_guesses = True
        self._epochs = collections.defaultdict(collections.Counter)  # pid -> {frozenset(auswahl): anzahl}
        self._guesses = None
        self._sources = collections.defaultdict(set)   # pid -> Objekte, die Befehle dieses Spielers ausführten
        self._boxed = collections.defaultdict(set)     # pid -> Objekte aus Mehrfachauswahlen (nur eigene möglich)
        self._box_lists = collections.defaultdict(list)  # pid -> [(zeit, objekte)] je Mehrfachauswahl
        self._seen_t = {}                                # objekt -> [erste, letzte Erwähnung] (ms)
        self.map_name = ""
        self.map_path = ""             # Pfad der Karte, wie er im Replay steht (relativ zu „Warcraft III“)
        self.length_ms = 0
        self.version = 0
        self.build = 0
        self.warnings = []
        self.chat = []             # (zeit_ms, pid, kanal, text)
        self.end_ms = 0
        self._header_only = header_only
        self._parse()

    # -- Rohdaten ----------------------------------------------------------
    def _decompress(self, raw):
        if not raw.startswith(b"Warcraft III recorded game"):
            raise ReplayError("Not a Warcraft III replay file.")
        hsize, _csize, _hver, dsize, nblocks = struct.unpack_from("<5I", raw, 28)
        ident, self.version, self.build, _flags, self.length_ms = struct.unpack_from("<4sIHHI", raw, 48)
        reforged = ident == b"PX3W" and self.version >= 10032
        pos, out = hsize, bytearray()
        for _ in range(nblocks):
            if reforged:
                c, u, _ = struct.unpack_from("<III", raw, pos)
                pos += 12
            else:
                c, u, _ = struct.unpack_from("<HHI", raw, pos)
                pos += 8
            try:
                blk = zlib.decompressobj().decompress(raw[pos:pos + c])
            except zlib.error:
                self.warnings.append("Damaged data block – rest skipped.")
                break
            pos += c
            out += blk[:u] if len(blk) >= u else blk + bytes(u - len(blk))
        return bytes(out)

    @staticmethod
    def _decode_string(enc):
        out, i = bytearray(), 0
        while i < len(enc):
            mask = enc[i]
            i += 1
            for j in range(7):
                if i >= len(enc):
                    break
                b = enc[i]
                i += 1
                out.append(b if mask & (1 << (j + 1)) else (b - 1) & 0xFF)
        return bytes(out)

    def _parse(self):
        with open(self.path, "rb") as f:
            raw = f.read()
        d = self._decompress(raw)

        def cstr(p):
            e = d.index(b"\0", p)
            return d[p:e].decode("utf-8", "replace"), e + 1

        p = 4
        if d[p] != 0:
            raise ReplayError("Unexpected replay format (host record missing).")
        pid = d[p + 1]
        name, p = cstr(p + 2)
        p += 1 + d[p]
        self.players[pid] = Player(pid, name)
        _game, p = cstr(p)
        p += 1
        e = d.index(b"\0", p)
        dec = self._decode_string(d[p:e])
        p = e + 1
        for part in dec.split(b"\0"):
            low = part.lower()
            if low.endswith(b".w3x") or low.endswith(b".w3m"):
                self.map_path = part.lstrip(b"\xff").decode("utf-8", "replace")
                n = part.decode("utf-8", "replace").replace("\\", "/").split("/")[-1]
                n = n.rsplit(".", 1)[0]
                if n.startswith("(") and ")" in n:
                    n = n.split(")", 1)[1]
                n = n.replace("_", " ")
                n = re.sub(r"^\d+\s*w3c\s*\d+\s*\d+\s*", "", n, flags=re.I)   # W3Champions: "44 w3c 260919 1153 …"
                self.map_name = n.strip()
                break
        p += 12
        while d[p] == 0x16:
            pid = d[p + 1]
            name, p = cstr(p + 2)
            p += 1 + d[p] + 4
            self.players[pid] = Player(pid, name)
        while d[p] in (0x38, 0x39):
            p += 6 + struct.unpack_from("<I", d, p + 2)[0]
        if d[p] != 0x19:
            raise ReplayError("Game start record not found (format changed?).")
        ln = struct.unpack_from("<H", d, p + 1)[0]
        self.slot_pid = {}
        for i in range(d[p + 3]):
            s = d[p + 4 + 9 * i: p + 13 + 9 * i]
            self.slot_pid[i] = s[0]                         # Platznummer -> Spieler (für Ressourcen-Übergaben)
            pl = self.players.get(s[0])
            if pl and s[2] == 2:
                pl.team, pl.color, pl.race_flags = s[4], s[5], s[6]
                pl.observer = s[4] >= 24
        try:                                    # Zufallswert des Spiels: gleich in allen Aufnahmen desselben Spiels
            self.seed = struct.unpack_from("<I", d, p + 4 + 9 * d[p + 3])[0]
        except struct.error:
            self.seed = None
        p += 3 + ln
        if not self._header_only:
            self._parse_actions(d, p)
            self._apply_cancels()

    def _apply_cancels(self):
        """Abgebrochene Aufträge aus der Liste nehmen (zählen dann nirgends mit). Forschungen und Ausbauten
        (Tier, Türme) werden gemerkt, damit die Zeitachse sie blass zeigen kann; Einheiten fallen einfach weg."""
        for pl in self.players.values():
            if not pl.queue_cancels:
                continue
            for t_c, code in pl.queue_cancels:
                fam = family(code)
                cat = category(fam)
                window = 150000 if cat == "Buildings" else 240000    # nur passende, noch laufende Aufträge
                idx = next((i for i in range(len(pl.orders) - 1, -1, -1)
                            if t_c - window <= pl.orders[i][0] <= t_c and family(pl.orders[i][1]) == fam), None)
                if idx is None:
                    continue
                t_o, c_o = pl.orders.pop(idx)
                if cat in ("Research", "Upgrades", "Buildings"):
                    pl.cancelled.append((t_o, c_o, t_c))

    def _parse_actions(self, d, p):
        t = 0
        unknown = collections.Counter()
        n = len(d)
        sel = collections.defaultdict(list)                       # pid -> aktuelle Auswahl
        learning = {}                                             # pid -> (held, fähigkeit) aus 0x7A
        leaves = 0
        grp = collections.defaultdict(dict)                       # pid -> {gruppe: objekte}
        focus = {}                                                # pid -> fokussiertes Objekt (Untergruppe)
        epochs = self._epochs

        def remember(pid):
            if len(sel[pid]) > 1:
                epochs[pid][frozenset(sel[pid])] += 1
        while p < n:
            r = d[p]
            if r in (0x1A, 0x1B, 0x1C):
                p += 5
            elif r in (0x1E, 0x1F):
                ln, dt = struct.unpack_from("<HH", d, p + 1)
                t += dt
                q, end = p + 5, p + 3 + ln
                while q < end:
                    pid = d[q]
                    bl = struct.unpack_from("<H", d, q + 1)[0]
                    a, be = q + 3, q + 3 + bl
                    pl = self.players.get(pid)
                    while a < be:
                        aid = d[a]
                        a += 1
                        if pl:
                            pl.actions += 1
                            if aid in APM_ACTIONS and not (aid == 0x16 and d[a] != 1):
                                pl.apm_times.append(t)
                        if aid in (0x16, 0x17):
                            g = d[a]
                            cnt = struct.unpack_from("<H", d, a + 1)[0]
                            objs = [struct.unpack_from("<II", d, a + 3 + 8 * i) for i in range(cnt)]
                            seen_t = self._seen_t
                            for o in objs:
                                st_ = seen_t.get(o)
                                if st_:
                                    st_[1] = t
                                else:
                                    seen_t[o] = [t, t]
                            if aid == 0x17:
                                grp[pid][g] = objs
                                if pl:
                                    pl.assignments.append((t, g, objs))
                            elif g == 1:                    # Einheiten zur Auswahl hinzufügen
                                if cnt > 1:
                                    self._boxed[pid].update(objs)
                                    self._box_lists[pid].append((t, objs))
                                cur = sel[pid]
                                sel[pid] = cur + [o for o in objs if o not in cur]
                                remember(pid)
                            else:                           # Einheiten abwählen
                                gone = set(objs)
                                sel[pid] = [o for o in sel[pid] if o not in gone]
                            a += 3 + 8 * cnt
                        elif aid == 0x18:
                            if pl:
                                pl.presses[d[a]] += 1
                            sel[pid] = list(grp[pid].get(d[a], []))
                            remember(pid)
                            a += 2
                        elif aid == 0x19:
                            it, o1, o2 = struct.unpack_from("<4sII", d, a)
                            code = it[::-1].decode("latin-1")
                            obj = (o1, o2)
                            st_ = self._seen_t.get(obj)
                            if st_:
                                st_[1] = t
                            else:
                                self._seen_t[obj] = [t, t]
                            self.types[obj] = code
                            focus[pid] = obj
                            hist = self.type_hist[obj]
                            if not hist or hist[-1][1] != code:
                                hist.append((t, code))
                            a += 12
                        elif aid == 0x51 and pl:                       # Gold/Holz an einen Verbündeten
                            pl.transfers.append((t, d[a], int.from_bytes(d[a + 1:a + 5], "little"),
                                                 int.from_bytes(d[a + 5:a + 9], "little")))
                            a += ACTION_LEN[aid]
                        elif aid == 0x1E and pl:                       # Auftrag aus Warteschlange entfernt
                            it = d[a + 1:a + 5]
                            if all(48 <= x < 123 for x in it):
                                pl.queue_cancels.append((t, it[::-1].decode("latin-1")))
                            a += ACTION_LEN[aid]
                        elif aid in (0x10, 0x11) and pl:
                            it = d[a + 2:a + 6]
                            if all(48 <= x < 123 for x in it):
                                code = it[::-1].decode("latin-1")
                                if code[0] != "A" and (aid == 0x10 or code in BUILDINGS):
                                    pl.orders.append((t, code))
                                elif aid == 0x10 and is_skill(code):
                                    hero = learning.get(pid)
                                    pl.skills.append((t, hero[0] if hero and hero[1] == code else None, code))
                            elif aid == 0x10 and it == b"\x08\x00\x0d\x00":   # Befehl 851976 = Abbrechen
                                pl.cancels += 1
                            elif it[2:4] == b"\x0d\x00":                      # Befehl 0xD0000 + n
                                oid = it[0] | it[1] << 8
                                if oid >= 0x22 and oid not in IGNORED_ORDERS:
                                    pl.casts.append((t, oid, focus.get(pid)))   # Zauber/Item-Befehl
                                if aid == 0x11 and 0x28 <= oid <= 0x2D:      # Gegenstand auf einen Punkt benutzt
                                    pl.item_point_uses.append(t)
                            a += ACTION_LEN[aid]
                        elif aid == 0x12 and pl:                       # Befehl mit Ziel-Objekt
                            it = d[a + 2:a + 6]
                            if it[2:4] == b"\x0d\x00":
                                oid = it[0] | it[1] << 8
                                if oid >= 0x22 and oid not in IGNORED_ORDERS:
                                    pl.casts.append((t, oid, focus.get(pid)))
                            a += ACTION_LEN[aid]
                        elif aid == 0x01 and pl:                       # Pause
                            pl.pauses += 1
                        elif aid == 0x7A:
                            src = struct.unpack_from("<II", d, a)
                            st_ = self._seen_t.get(src)
                            if st_:
                                st_[1] = t
                            else:
                                self._seen_t[src] = [t, t]
                            self._sources[pid].add(src)
                            if d[a + 8:a + 12] == b"reHA":                 # "AHer" = Fähigkeit lernen
                                learning[pid] = (src, d[a + 12:a + 16][::-1].decode("latin-1"))
                            a += 16
                        elif aid in ACTION_LEN:
                            a += ACTION_LEN[aid]
                        elif aid == 0x06:
                            a = d.index(b"\0", a) + 1
                        elif aid == 0x77:              # Reforged-Zusatzdaten am Spielstart (Text + 4 Bytes)
                            a = d.index(b"\0", a + 2) + 1 + 4
                        elif aid == 0x60:
                            a = d.index(b"\0", a + 8) + 1
                        elif aid == 0x6B:
                            for _ in range(3):
                                a = d.index(b"\0", a) + 1
                            a += 4
                        else:
                            unknown[aid] += 1
                            break       # Rest dieses Blocks überspringen
                    q = be
                p = end
            elif r == 0x22:
                p += 2 + d[p + 1]
            elif r == 0x20:
                ln = struct.unpack_from("<H", d, p + 2)[0]
                body = d[p + 4:p + 4 + ln]
                if body[:1] == b"\x20" and len(body) >= 5:
                    mode = struct.unpack_from("<I", body, 1)[0]
                    text = body[5:].split(b"\0")[0].decode("utf-8", "replace").strip()
                    entry = (t, d[p + 1], mode, text)
                    # Reforged speichert manche Nachrichten doppelt (je Empfänger) – nur einmal übernehmen
                    if text and not (self.chat and self.chat[-1][1:] == entry[1:] and t - self.chat[-1][0] < 2000):
                        self.chat.append(entry)
                p += 4 + ln
            elif r == 0x17:
                reason, lpid, result = struct.unpack_from("<IBI", d, p + 1)
                pl = self.players.get(lpid)
                if pl and pl.left_ms is None:
                    pl.left_ms = t
                if pl and pl.leave is None:
                    pl.leave = (leaves, t, reason, result)
                leaves += 1
                p += 14
            elif r == 0x23:
                p += 11
            elif r == 0x2F:
                p += 9
            elif r == 0x00:
                break
            else:
                self.warnings.append("Unknown record 0x%02X at byte %d – analysed up to here." % (r, p))
                break
        if unknown:
            self.warnings.append("Unknown actions skipped: " +
                                 ", ".join("0x%02X (%d×)" % kv for kv in unknown.most_common()))
        self.end_ms = t
        if not self.length_ms:
            self.length_ms = t

    # -- Auswertung --------------------------------------------------------
    def type_of(self, obj, t=None):
        """(Code, geschätzt?) – mit Zeitangabe: Typ zu diesem Zeitpunkt (Ausbaustufe/Morph)."""
        hist = self.type_hist.get(obj)
        if hist:
            if t is None:
                return family(hist[-1][1]), False
            code = hist[0][1]
            for ht, hc in hist:
                if ht > t:
                    break
                code = hc
            return family(code), False
        if self.use_guesses:
            g = self.guesses().get(obj)
            if g:
                return g[0], True
        return UNKNOWN, False

    def content(self, objs, t=None):
        c = Content()
        for o in objs:
            code, est = self.type_of(o, t)
            c[code] += 1
            if est:
                c.est[code] += 1
        return c

    def guesses(self):
        """Schätzt den Typ von Einheiten, die nie einzeln im Fokus waren.

        Im Replay steht der Typ nur für die Einheit, die im Auswahlfenster vorne
        steht. Eine unbekannte Einheit gehört fast immer zum selben Typ wie eine
        bekannte Einheit, mit der sie immer wieder zusammen ausgewählt wurde.
        Gezählt wird, welcher (Nicht-Helden-)Typ in den Auswahlen des Spielers
        am beständigsten neben ihr auftaucht.
        """
        if self._guesses is not None:
            return self._guesses
        owners = collections.defaultdict(set)
        for pl in self.players.values():
            for _t, _g, objs in pl.assignments:
                for o in objs:
                    if o not in self.type_hist:
                        owners[o].add(pl.pid)
        index = collections.defaultdict(list)
        for pid, eps in self._epochs.items():
            for members, w in eps.items():
                for o in members:
                    if pid in owners.get(o, ()):
                        index[o].append((members, w))
        result = {}
        for o, eps in index.items():
            share, cover, total = collections.Counter(), collections.Counter(), 0
            for members, w in eps:
                kinds = {family(self.types[x]) for x in members
                         if x != o and x in self.types and not is_hero(self.types[x])}
                if not kinds:
                    continue
                total += w
                for k in sorted(kinds):                    # feste Reihenfolge -> jedes Mal dasselbe Ergebnis
                    share[k] += w / len(kinds)
                    cover[k] += w
            if total:
                # Gleichstand eindeutig auflösen (sonst hing das Ergebnis von Pythons Zufalls-Hash ab)
                best = max(sorted(share), key=lambda k: (round(share[k], 9), cover[k]))
                result[o] = (best, cover[best] / total)
        self._guesses = result
        return result

    def active_players(self):
        return [pl for pl in sorted(self.players.values(), key=lambda x: (x.team if x.team is not None else 99, x.pid))
                if not pl.observer and pl.team is not None and (pl.assignments or pl.actions)]

    def play_time(self, pl):
        return max(pl.left_ms or self.end_ms or self.length_ms, 1)

    def apm(self, pl):
        """Durchschnittliche APM über die Spielzeit des Spielers."""
        return round(len(pl.apm_times) * 60000 / self.play_time(pl))

    def apm_curve(self, pl, step_ms=60000):
        """APM pro Zeitabschnitt (Standard: pro Minute)."""
        end = self.play_time(pl)
        n = max(1, -(-end // step_ms))
        buckets = [0] * n
        for t in pl.apm_times:
            buckets[min(int(t // step_ms), n - 1)] += 1
        out = []
        for i, c in enumerate(buckets):
            span = min(step_ms, end - i * step_ms)
            out.append(c * 60000 / span if span >= 15000 else None)   # angebrochene Minute <15 s weglassen
        return out

    def apm_peak(self, pl):
        """Höchste Minuten-APM, ohne die Startminute (Arbeiter-Spam verfälscht sie)."""
        curve = self.apm_curve(pl)
        vals = [(v, i) for i, v in enumerate(curve) if v is not None and (i > 0 or len(curve) == 1)]
        if not vals:
            return 0, 0
        v, i = max(vals)
        return round(v), i + 1

    def owned_objects(self, pl):
        """Objekte, die sicher diesem Spieler gehören: in Kontrollgruppen, in Mehrfachauswahl
        oder als Ausführende seiner Befehle. (Einzeln angeklickte Gegner zählen nicht.)"""
        own = set(self._sources.get(pl.pid, ())) | self._boxed.get(pl.pid, set())
        for _t, _g, objs in pl.assignments:
            own.update(objs)
        letter = RACE_LETTER.get(self.race_of(pl).split(" (")[0])
        result = set()
        for o in own:
            hist = self.type_hist.get(o)
            code = hist[-1][1] if hist else None
            if code:
                if family(code) in NEUTRAL_BUILDINGS:
                    continue
                if letter and code[0].lower() in "houe" and code[0].lower() != letter:
                    continue          # Einheit eines Verbündeten oder Gegners
            result.add(o)
        return result

    def spell_casts(self, pl):
        """Je eigenem Held: Counter Fähigkeit -> Anzahl Zauber (nur bekannte Befehle, siehe HERO_CASTS)."""
        out = collections.defaultdict(collections.Counter)
        for _t, oid, obj in pl.casts:
            code = self.types.get(obj) if obj else None
            if not code:
                continue
            hero = family(code)
            skill = HERO_CASTS.get(hero, {}).get(oid)
            if skill:
                out[hero][skill] += 1
        return out

    def apm_phases(self, pl, bounds=(6 * 60000, 15 * 60000)):
        """APM in Früh-/Mittel-/Spätphase (0–6, 6–15, ab 15 Min.). None, wenn die Phase nicht gespielt wurde."""
        end = self.play_time(pl)
        edges = [0, bounds[0], bounds[1], end]
        out = []
        for i in range(3):
            a, b = edges[i], min(edges[i + 1], end)
            if b - a < 30000:
                out.append(None)
                continue
            n = sum(1 for t in pl.apm_times if a <= t < b)
            out.append(round(n / ((b - a) / 60000)))
        return out

    def key_timings(self, pl):
        """Wichtige Zeitpunkte (ms) aus den Befehlen: Helden, Tech-Stufen, Expansion, erste Kampfeinheit."""
        out = []
        own = set(self.own_heroes(pl))               # nur Helden, die es wirklich gab (keine abgebrochenen)
        heroes_seen = set()
        for t, c in pl.orders:
            c = family(c)
            if c in own and c not in heroes_seen and len(heroes_seen) < 3:
                heroes_seen.add(c)
                out.append((t, "hero", c, "%s hero: %s" % (("1st", "2nd", "3rd")[len(heroes_seen) - 1],
                                                          display_name(c))))
        first_unit = next(((t, family(c)) for t, c in pl.orders
                           if category(family(c)) == "Units" and family(c) not in WORKERS), None)
        if first_unit:
            out.append((first_unit[0], "unit", first_unit[1], "1st combat unit: %s" % display_name(first_unit[1])))
        for codes, label in (({"hkee", "ostr", "unp1", "etoa"}, "Tier 2"), ({"hcas", "ofrt", "unp2", "etoe"}, "Tier 3")):
            hit = next(((t, family(c)) for t, c in pl.orders if family(c) in codes), None)
            if hit:
                out.append((hit[0], "tier", hit[1], label))
        expo = next(((t, c) for t, c, _n, cat in self.build_order(pl) if c in MAIN_HALLS), None)
        tiny = min(self.tiny_expos(pl), default=None)
        if tiny and (not expo or tiny[0] < expo[0]):
            out.append((tiny[0], "expo", tiny[1], "Expansion (%s)" % display_name(tiny[1])))
        elif expo:
            out.append((expo[0], "expo", expo[1], "Expansion"))
        return sorted(out)

    def production(self, pl):
        """Je Code: Aufträge, gesehene Objekte, erster Auftrag, Kategorie."""
        rows = {}

        def row(code):
            return rows.setdefault(code, {"code": code, "orders": 0, "seen": 0, "seen_est": 0,
                                          "first": None, "cat": category(code)})
        for t, code in pl.orders:
            r = row(family(code))
            r["orders"] += 1
            if r["first"] is None:
                r["first"] = t
        for o in self.owned_objects(pl):
            hist = self.type_hist.get(o)
            if hist:
                for code in {family(c) for _t, c in hist}:
                    row(code)["seen"] += 1
            elif self.use_guesses and o in self.guesses():
                r = row(self.guesses()[o][0])
                r["seen"] += 1
                r["seen_est"] += 1
        for r in rows.values():
            if r["cat"] == "Heroes":
                # Helden gibt es nur einmal: mehrfaches Klicken am Altar und Spiegelbilder nicht mitzählen
                r["orders"] = min(r["orders"], 1)
                r["seen"] = min(r["seen"], 1)
                r["seen_est"] = 0
        lvls = self.research_levels(pl)               # Forschung: wirksame Stufen statt jedes Klicks
        for code, r in rows.items():
            if r["cat"] == "Research" and code in lvls:
                r["orders"] = len(lvls[code])
        return rows

    def transfers_of(self, pl):
        """Ressourcen-Übergaben dieses Spielers: (gesendet [(zeit, an, gold, holz)], erhalten [(zeit, von, …)])."""
        sent = [(t, self.players.get(self.slot_pid.get(slot)), g, w) for t, slot, g, w in pl.transfers]
        got = [(t, o, g, w) for o in self.players.values() if o is not pl
               for t, slot, g, w in o.transfers if self.slot_pid.get(slot) == pl.pid]
        return sent, sorted(got, key=lambda e: e[0])

    def tiny_expos(self, pl):
        """Haupthäuser aus „Tiny“-Gegenständen: [(zeit, item_code)]. Zeit = erstes Benutzen eines Gegenstands auf
        einen Punkt (= Aufstellen) bis 3 Min. nach dem Kauf; sonst der Kaufzeitpunkt."""
        out, uses = [], sorted(pl.item_point_uses)
        for t, c in pl.orders:
            c = family(c)
            if is_tiny_hall(c):
                use = next((u for u in uses if t <= u <= t + 180000), None)
                if use is not None:
                    uses.remove(use)
                out.append((use if use is not None else t, c))
        return out

    def research_levels(self, pl):
        """Forschung -> [(Zeit, Stufe), …] wie in der Zeitachse: Mehrfachklicks (< 30 s) und Klicks über die
        höchste Stufe hinaus zählen nicht."""
        last, out = {}, {}
        for t, code in pl.orders:
            c = family(code)
            if category(c) != "Research":
                continue
            if c in last and t - last[c] < 30000:
                continue
            lv = out.setdefault(c, [])
            if len(lv) >= RESEARCH_MAX.get(c, 1):
                continue
            last[c] = t
            lv.append((t, len(lv) + 1))
        return out

    def upgrade_orders(self, pl):
        """Ausbauten (Tier, Türme), die wirklich bezahlt wurden -> [(zeit, code)]. Je vorhandenem Ausgangsgebäude
        höchstens einer: doppelte Klicks auf „Fortress“ & Co. zählen nur einmal."""
        start = {"Human": "htow", "Orc": "ogre", "Undead": "unpl", "Night Elf": "etol"}.get(
            self.race_of(pl).split(" (")[0])
        have = collections.Counter(family(c) for _t, c in pl.orders if category(family(c)) == "Buildings")
        if start:
            have[start] += 1                                  # Hauptgebäude zu Spielbeginn
        out = []
        last = {}
        for t, code in pl.orders:
            code = family(code)
            base = UPGRADE_FROM.get(code)
            if code in TIER_UPGRADES and code in last and t - last[code] < 60000:
                continue                                      # Doppelklick – ein Ausbau dauert länger
            if base and have[base] > 0:
                last[code] = t
                have[base] -= 1
                have[code] += 1
                out.append((t, code))
        return out

    def upgrade_spending(self, pl):
        """Gold/Holz für Ausbauten (Tier, Türme) und Forschungen (Waffen, Rüstung, Adept Training …)
        -> (gold, holz, forschungsstufen ohne bekannten preis)."""
        gold = wood = missing = 0
        for _t, code in self.upgrade_orders(pl):
            g, w = COSTS.get(code, (0, 0))
            gold += g
            wood += w
        for c, lvls in self.research_levels(pl).items():
            for _t, lv in lvls:
                cost = research_cost(c, lv)
                if cost:
                    gold += cost[0]
                    wood += cost[1]
                else:
                    missing += 1
        return gold, wood, missing

    def research_costs(self, pl):
        """Forschung -> (Gold, Holz) für alle beauftragten Stufen; None, wenn der Preis unbekannt ist."""
        out = {}
        for c, lvls in self.research_levels(pl).items():
            costs = [research_cost(c, lv) for _t, lv in lvls]
            out[c] = None if None in costs else (sum(g for g, _w in costs), sum(w for _g, w in costs))
        return out

    def hero_costs(self, pl):
        """Held -> (Zeit, Gold, Holz) fürs Anheuern: der erste Held ist kostenlos (auch aus der Taverne), jeder
        weitere kostet am Altar 400/100, in der Taverne 425/135. Wiederbelebungen sind nicht enthalten."""
        first = {}
        for t, code in pl.orders:
            code = family(code)
            if category(code) == "Heroes" and code not in first:
                first[code] = t
        out = {}
        for i, (code, t) in enumerate(sorted(first.items(), key=lambda kv: kv[1])):
            out[code] = (t,) + ((0, 0) if i == 0 else hero_price(code))
        return out

    def spending_curve(self, pl, step_ms=60000):
        """Kumulierte geschätzte Ausgaben (Gold, Holz) je Minute – gleiche Basis wie spending()."""
        end = self.play_time(pl)
        n = max(1, -(-end // step_ms)) + 1
        gold, wood = [0] * n, [0] * n
        paid = [(t, family(c)) for t, c in pl.orders if category(family(c)) in ("Units", "Buildings")]
        for t, code in paid + self.upgrade_orders(pl):
            if code in COSTS:
                i = min(n - 1, int(-(-t // step_ms)))     # Auftrag zählt ab der folgenden Minutenmarke
                g, w = COSTS[code]
                gold[i] += g
                wood[i] += w
        for t, g, w in self.hero_costs(pl).values():
            i = min(n - 1, int(-(-t // step_ms)))
            gold[i] += g
            wood[i] += w
        for c, lvls in self.research_levels(pl).items():
            for t, lv in lvls:
                cost = research_cost(c, lv)
                if cost:
                    i = min(n - 1, int(-(-t // step_ms)))
                    gold[i] += cost[0]
                    wood[i] += cost[1]
        for i in range(1, n):
            gold[i] += gold[i - 1]
            wood[i] += wood[i - 1]
        return gold, wood

    def spending(self, pl):
        """Geschätzte Ausgaben (Gold, Holz) aus Aufträgen für Einheiten, Gebäude, Ausbauten."""
        gold = wood = 0
        for r in self.production(pl).values():
            if r["cat"] in ("Units", "Buildings") and r["code"] in COSTS:
                g, w = COSTS[r["code"]]
                n = r["orders"]
                gold += g * n
                wood += w * n
        for _t, code in self.upgrade_orders(pl):              # Ausbauten ohne Doppelklicks
            g, w = COSTS.get(code, (0, 0))
            gold += g
            wood += w
        for _t, g, w in self.hero_costs(pl).values():
            gold += g
            wood += w
        for cost in self.research_costs(pl).values():
            if cost:
                gold += cost[0]
                wood += cost[1]
        return gold, wood

    def results(self):
        """pid -> "Sieg"/"Niederlage"/None. Abgeleitet aus den Verlassen-Einträgen: Ergebniscode 0x09
        bedeutet gewonnen; sonst hat das Team verloren, das als erstes komplett das Spiel verlassen hat."""
        if getattr(self, "_results", None) is not None:
            return self._results
        players = [pl for pl in self.active_players()]
        teams = collections.defaultdict(list)
        for pl in players:
            teams[pl.team].append(pl)
        out = {pl.pid: None for pl in players}
        self._resigned = set()                  # Niederlage nur geschätzt (selbst gegangen, Ausgang offen)
        winners = {pl.team for pl in players if pl.leave and pl.leave[3] == 0x09}
        if len(winners) == 1:
            for pl in players:
                out[pl.pid] = RESULT_WIN if pl.team in winners else RESULT_LOSS
        elif len(teams) >= 2:
            gone = {}
            for team, members in teams.items():
                if all(m.leave for m in members):
                    gone[team] = max(m.leave[0] for m in members)
            remaining = [tm for tm in teams if tm not in gone]
            if len(remaining) == 1 and gone:
                for pl in players:
                    out[pl.pid] = RESULT_WIN if pl.team == remaining[0] else RESULT_LOSS
            elif not remaining and len(gone) >= 2:
                order = sorted(gone.items(), key=lambda kv: kv[1])
                # das zuletzt verbleibende Team hat gewonnen, wenn es klar nach den anderen ging
                last_team, last_idx = order[-1]
                if all(idx < last_idx for tm, idx in order[:-1]):
                    first_left = {tm for tm, idx in order[:-1]}
                    lone = [m for m in teams[last_team]]
                    # verließen alle gleichzeitig (Spielende beim Speichern), zählt die Reihenfolge davor
                    if any(m.leave[2] != 0x0C for m in teams[order[0][0]]):
                        for pl in players:
                            out[pl.pid] = RESULT_LOSS if pl.team in first_left else RESULT_WIN
                    del lone
        if len(teams) >= 2 and all(v is None for v in out.values()):
            # Kein Ergebnis im Replay: Wer selbst gegangen ist (Grund 0x01), während sein Team noch
            # spielte, hat aufgegeben -> Niederlage für ihn. Mitspieler bleiben offen.
            for team, members in teams.items():
                if all(m.leave for m in members) and all(m.leave[2] == 0x01 for m in members):
                    continue
                for m in members:
                    if m.leave and m.leave[2] == 0x01:
                        out[m.pid] = RESULT_LOSS
                        self._resigned.add(m.pid)
        self._results = out
        return out

    def hero_skills(self, pl):
        """[(zeit, held-code, fähigkeit, stufe, umgelernt)] – Stufe = Anzahl gelernter Fähigkeiten.
        Nach einem Buch des Umlernens lernt der Held alles neu; das wird erkannt und markiert.
        Lernversuche über das Maximum (3 Stufen, Ultimate 1) hat das Spiel abgelehnt – die fallen weg."""
        raw = self._filter_skills(self._hero_skills_owned(pl), [t for t, code in pl.orders if code == "tret"])
        tomes = [t for t, code in pl.orders if code == "tret"]
        out, level = [], collections.Counter()
        i = 0
        while i < len(raw):
            t, hero, skill = raw[i]
            j = i + 1                       # Serie desselben Helden mit höchstens 3 s Abstand
            while j < len(raw) and raw[j][1] == hero and raw[j][0] - raw[j - 1][0] <= 3000:
                j += 1
            tome = [tt for tt in tomes if t - 120000 <= tt <= raw[j - 1][0]]
            if tome:                        # Umlernen beginnt erst nach dem Kauf des Buchs
                start = next((k for k in range(i, j) if raw[k][0] >= tome[-1]), i)
                for k in range(i, start):
                    level[raw[k][1]] += 1
                    out.append(raw[k] + (level[raw[k][1]], False))
                i = start
            if j - i >= 2 and tome:
                for k in range(i, j):
                    out.append(raw[k] + (k - i + 1, True))
                level[hero] = j - i
            else:
                for k in range(i, j):
                    level[raw[k][1]] += 1
                    out.append(raw[k] + (level[raw[k][1]], False))
            i = j
        return out

    @staticmethod
    def _filter_skills(raw, tomes):
        ranks = collections.defaultdict(collections.Counter)
        known_level = collections.Counter()           # Heldenstufe vor dem Umlernen (bleibt erhalten)
        out = []
        last_t = {}
        for t, hero, skill in raw:
            # Buch des Umlernens: danach beginnt die Zählung für diesen Helden neu
            if any(last_t.get(hero, -1) < tt <= t for tt in tomes):
                known_level[hero] = max(known_level[hero], sum(ranks[hero].values()))
                ranks[hero].clear()
            last_t[hero] = t
            cap = 1 if skill in ULTIMATES else 3
            if ranks[hero][skill] >= cap:
                continue
            # Spielregel: Stufe r einer Fähigkeit braucht Heldenstufe 2r-1, das Ultimate Stufe 6.
            # Die Heldenstufe ist mindestens die Zahl der gelernten Punkte (inkl. diesem). Liegt sie
            # darunter, hat das Spiel den Klick abgelehnt (z. B. Doppelklick auf dieselbe Fähigkeit).
            new_rank = ranks[hero][skill] + 1
            level_after = max(sum(ranks[hero].values()) + 1, known_level[hero])
            need = 6 if skill in ULTIMATES else 2 * new_rank - 1
            if hero != UNKNOWN and level_after < need:
                continue
            ranks[hero][skill] += 1
            out.append((t, hero, skill))
        return out

    def _hero_skills_owned(self, pl):
        """Gelernte Fähigkeiten der Helden, die diesem Spieler gehören. Vergibt ein Verbündeter die Punkte
        (geteilte Kontrolle, oder der Besitzer hat das Spiel verlassen), zählt der Held trotzdem bei dem,
        der ihn gekauft hat."""
        def bought(p):
            return {family(c) for _t, c in p.orders if is_hero(family(c))}
        team = [p for p in self.active_players() if p.team == pl.team and p is not pl]
        mine = bought(pl)
        theirs = {p.pid: bought(p) for p in team}
        ally_heroes = set().union(*theirs.values()) - mine
        out = [e for e in self._hero_skills_raw(pl) if e[1] not in ally_heroes]
        for p in team:                                    # von Verbündeten geskillte eigene Helden
            out += [e for e in self._hero_skills_raw(p) if e[1] in mine and e[1] not in theirs[p.pid]]
        return sorted(out, key=lambda e: e[0])

    def _hero_skills_raw(self, pl):
        out = []
        own_heroes = [r["code"] for r in sorted(self.production(pl).values(),
                                                 key=lambda r: (r["first"] is None, r["first"] or 0))
                      if r["cat"] == "Heroes"]
        for t, obj, skill in pl.skills:
            skill = SKILL_ALIAS.get(skill, skill)
            # Die Fähigkeit verrät den Helden sicherer als das Objekt im Replay (das ist oft nur
            # der Held, der gerade im Auswahlfenster vorne steht).
            hero = SKILL_HERO.get(skill)
            if not hero:
                src = self.type_of(obj)[0] if obj else UNKNOWN
                unknown_heroes = [h for h in own_heroes if h not in HERO_SKILLS]
                if is_hero(src) and src not in HERO_SKILLS:
                    hero = src
                elif unknown_heroes:
                    hero = unknown_heroes[0]
                else:
                    hero = UNKNOWN
            out.append((t, hero, skill))
        return out

    def build_order(self, pl, until_ms=None):
        """Aufträge in Reihenfolge, gleiche direkt aufeinanderfolgende zusammengefasst:
        [(zeit, code, anzahl, kategorie)]"""
        out = []
        last_build = {}
        for t, code in pl.orders:
            if until_ms is not None and t > until_ms:
                break
            code = family(code)
            if category(code) == "Buildings":
                # derselbe Bauauftrag kurz hintereinander = neu platziert/erneut erteilt, nicht zweimal gebaut
                if t - last_build.get(code, -10 ** 9) < 15000:
                    last_build[code] = t
                    continue
                last_build[code] = t
            if out and out[-1][1] == code and t - out[-1][0] < 20000:
                out[-1] = (out[-1][0], code, out[-1][2] + 1, out[-1][3])
            else:
                out.append((t, code, 1, category(code)))
        return out

    def item_spending(self, pl):
        """Gold für gekaufte Gegenstände -> (summe, anzahl käufe ohne bekannten preis)."""
        gold = missing = 0
        for _t, code in pl.orders:
            code = family(code)
            if category(code) != "Items":
                continue
            if code in ITEM_COSTS:
                gold += ITEM_COSTS[code]
            else:
                missing += 1
        return gold, missing

    def own_heroes(self, pl):
        """Helden, die wirklich diesem Spieler gehören: angeheuert/ausgebildet oder von ihm geskillt
        (bei geteilter Kontrolle tauchen sonst Helden des Verbündeten auf)."""
        heroes = {h for _t, h, _s, _l, _r in self.hero_skills(pl) if h != UNKNOWN}
        heroes |= {r["code"] for r in self.production(pl).values() if r["cat"] == "Heroes" and r["orders"] and r["seen"]}
        return heroes

    def largest_army(self, pl):
        """Größte Armee in Supply (Food) inkl. Helden (Held 5, Tauren 5, Grunt 3, Frost Wyrm 7 …); Arbeiter und
        Beschwörungen zählen nicht, mehr als 100 geht nicht. -> (supply, anzahl einheiten, zeit)

        Legt der Spieler seine Armee auf Kontrollgruppen (mindestens die Hälfte der ausgebildeten Kampfeinheiten
        taucht in Gruppen auf), zählen die Einheiten, die zum selben Zeitpunkt nachweislich lebten: von ihrer
        ersten bis zur letzten Erwähnung in Gruppen/Auswahlen (+20 s). Sonst wie bisher aus den Ausbildungs-
        aufträgen. Je Einheitentyp zählen nie mehr Einheiten, als der Spieler selbst ausgebildet hat – bei
        geteilter Kontrolle stecken sonst auch Einheiten des Verbündeten in seinen Gruppen."""
        orders = collections.defaultdict(list)                      # Pool -> Auftragszeiten (aufsteigend)
        for t, code in pl.orders:
            code = family(code)
            if category(code) == "Units" and code not in WORKERS and FOOD.get(code):
                orders[ARMY_POOL.get(code, code)].append(t)

        start = START_UNITS.get(self.race_of(pl).split(" (")[0], {})

        def limit(pool, t):                                         # höchstens so viele wie bis t ausgebildet
            return bisect.bisect_right(orders.get(ARMY_CAP_FROM.get(pool, pool), ()), t) + start.get(pool, 0)

        groups = collections.defaultdict(list)
        bound = set()
        for t, g, objs in pl.assignments:
            groups[g].append((t, set(objs)))
            bound.update(objs)
        dropped = collections.defaultdict(list)                     # objekt -> Zeiten, zu denen es herausfiel
        for lists in groups.values():
            for (_t0, before), (t1, after) in zip(lists, lists[1:], strict=False):
                for o in before - after:
                    dropped[o].append(t1)
        own_heroes = self.own_heroes(pl)
        guesses = self.guesses()
        end = self.play_time(pl)
        heroes, units = {}, []
        for o in self.owned_objects(pl):
            span, hist = self._seen_t.get(o), self.type_hist.get(o)
            code = family(hist[-1][1]) if hist else (guesses.get(o) or (None,))[0]
            if not span or not code:
                continue
            if is_hero(code):
                if hist and code in own_heroes:
                    heroes[code] = min(heroes.get(code, span[0]), span[0])   # Spiegelbilder: nur einmal
                continue
            if category(code) != "Units" or code in WORKERS or not FOOD.get(code):
                continue
            drops = dropped.get(o, ())
            later = [t for t in drops if t >= span[1]]
            # Typ sicher bekannt, fiel aus einer Gruppe und wurde danach (fast) nicht mehr benutzt -> gestorben
            died = span[1] if hist and drops and span[1] <= max(drops) + 60000 else None
            units.append((ARMY_POOL.get(code, code), FOOD[code], span[0], span[1], min(later, default=None),
                          died, o in bound))
        hero_events = [(t0, 5, 1) for t0 in heroes.values()]

        ordered = sum(len(v) for v in orders.values())
        in_groups = collections.Counter(u[0] for u in units if u[6])
        covered = sum(min(n, limit(p, end)) for p, n in in_groups.items())
        if covered * 2 >= ordered:
            # aus Kontrollgruppen: gleichzeitig nachweislich lebende Einheiten
            events = [(t0, 0, None, 0) for t0 in heroes.values()]          # Held kommt dazu
            for pool, food, first, last, drop, _died, _b in units:
                gone = max(first, min(last + ARMY_GRACE_MS, end, drop if drop is not None else end))
                events += [(first, 1, pool, food), (gone + 1, -1, pool, food)]
            events.sort(key=lambda e: (e[0], e[1]))
            hero_times = sorted(heroes.values())
            alive = collections.defaultdict(list)                   # pool -> Food der lebenden Einheiten
            best = (0, 0, None)
            i = 0
            while i < len(events):
                t = events[i][0]
                while i < len(events) and events[i][0] == t:
                    _t, step, pool, food = events[i]
                    if step > 0:
                        alive[pool].append(food)
                    elif step < 0:
                        alive[pool].remove(food)
                    i += 1
                n = bisect.bisect_right(hero_times, t)
                supply = 5 * n
                for pool, foods in alive.items():
                    k = min(len(foods), limit(pool, t))
                    supply += sum(sorted(foods)[:k])
                    n += k
                if supply > best[0]:
                    best = (supply, n, t)
        else:
            # bisherige Weise: Zugänge = Ausbildungsaufträge, Abgänge = Einheit fiel bei einer Neubelegung aus
            # ihrer Kontrollgruppe und wurde danach nicht mehr benutzt
            deaths = collections.defaultdict(list)
            for pool, _food, _first, _last, _drop, died, _b in units:
                if died is not None:
                    deaths[pool].append(died)
            events = list(hero_events)
            for pool, times in orders.items():
                food = FOOD[pool]
                births = sorted(times + [0] * start.get(pool, 0))
                events += [(t, food, 1) for t in births]
                events += [(t + 3000, -food, -1) for t in sorted(deaths[pool])[:len(births)]]
            for pool, n in start.items():
                if pool not in orders:
                    events += [(0, FOOD[pool], 1)] * n
            events.sort()
            supply = n = 0
            best = (0, 0, None)
            for t, food, k in events:
                supply += food
                n += k
                if supply > best[0]:
                    best = (supply, n, t)
        return min(best[0], MAX_SUPPLY), best[1], best[2]

    def overview(self, pl):
        """Kennzahlen für die Startseite. Alles, was das Replay hergibt – Werte aus dem Spielende-Bildschirm
        (eingesammeltes Gold, getötete Einheiten, echte Erfahrung) stehen nicht im Replay."""
        prod = self.production(pl)
        units = sum(r["orders"] for r in prod.values() if r["cat"] == "Units")
        workers = sum(r["orders"] for c, r in prod.items() if r["cat"] == "Units" and c in WORKERS)
        buildings = sum(1 for _t, _c, n, cat in self.build_order(pl) if cat == "Buildings" for _ in range(n))
        levels = {}
        for _t, hero, _sk, lvl, _rt in self.hero_skills(pl):
            if hero != UNKNOWN:
                levels[hero] = max(levels.get(hero, 0), lvl)
        for h in self.own_heroes(pl):                # Helden ohne gelernte Fähigkeit: Stufe 1
            levels.setdefault(h, 1)
        xp = sum(HERO_XP[min(lv, 10)] for lv in levels.values())
        gold, wood = self.spending(pl)
        items = sum(r["orders"] for r in prod.values() if r["cat"] == "Items")
        item_gold, items_unpriced = self.item_spending(pl)
        upg_gold, upg_wood, upg_unpriced = self.upgrade_spending(pl)

        def first_order(codes):
            return next((t for t, c in pl.orders if family(c) in codes), None)
        expo = next((t for t, c, _n, cat in self.build_order(pl) if c in MAIN_HALLS), None)
        tiny = min((t for t, _c in self.tiny_expos(pl)), default=None)          # Expansion per Tiny-Item
        if tiny is not None and (expo is None or tiny < expo):
            expo = tiny
        minutes_played = max(1.0, self.play_time(pl) / 60000)
        exact = {
            "apm": self.apm(pl),
            "actions": len(pl.apm_times),              # gleiche Zählweise wie APM
            "presses_min": sum(pl.presses.values()) / minutes_played,
            "keys_used": sum(1 for g in self.summary(pl) if g["assigned"]),
            "research": sum(r["orders"] for r in prod.values() if r["cat"] == "Research"),
            "tier2": first_order({"hkee", "ostr", "unp1", "etoa"}),
            "tier3": first_order({"hcas", "ofrt", "unp2", "etoe"}),
            "expo": expo,
            "chat": sum(1 for _t, pid, _m, _x in self.chat if pid == pl.pid),
            # Aufträge für Kampfeinheiten (ohne Arbeiter und Helden) und Arbeiter – direkt aus den Befehlen
            "combat": sum(r["orders"] for c, r in prod.items() if r["cat"] == "Units" and c not in WORKERS),
            "combat_supply": sum(r["orders"] * FOOD.get(c, 0) for c, r in prod.items()
                                 if r["cat"] == "Units" and c not in WORKERS),
            "workers_ordered": sum(r["orders"] for c, r in prod.items() if r["cat"] == "Units" and c in WORKERS),
        }
        army, army_units, army_t = self.largest_army(pl)
        supply = sum(r["orders"] * FOOD.get(c, 0) for c, r in prod.items() if r["cat"] == "Units")
        minutes = max(1.0, self.play_time(pl) / 60000)
        return {"units": units, "workers": workers, "buildings": buildings, "levels": levels, "xp": xp,
                "gold": gold, "wood": wood, "items": items, "army": army, "army_units": army_units,
                "army_t": army_t, "supply": supply, "xp_min": xp / minutes, "gold_min": gold / minutes,
                "wood_min": wood / minutes, "item_gold": item_gold, "items_unpriced": items_unpriced,
                "gold_total": gold + item_gold, "upg_gold": upg_gold, "upg_wood": upg_wood,
                "upg_unpriced": upg_unpriced, **self._transfer_sums(pl), **exact}

    def _transfer_sums(self, pl):
        sent, got = self.transfers_of(pl)
        return {"sent_g": sum(e[2] for e in sent), "sent_l": sum(e[3] for e in sent),
                "recv_g": sum(e[2] for e in got), "recv_l": sum(e[3] for e in got)}

    def race_of(self, pl):
        c = collections.Counter()
        for _t, _g, objs in pl.assignments:
            for o in objs:
                code = self.types.get(o)
                if code and code[0].lower() in RACE_BY_PREFIX and not code.startswith("N"):
                    c[RACE_BY_PREFIX[code[0].lower()]] += 1
        if not c:       # keine Kontrollgruppen benutzt -> Rasse aus Bau-/Ausbildungsaufträgen
            for _t, code in getattr(pl, "orders", ()):
                if code and code[0] in RACE_BY_PREFIX and code in COSTS:
                    c[RACE_BY_PREFIX[code[0]]] += 1
        if c:
            race = c.most_common(1)[0][0]
            return race + (" (Random)" if pl.slot_race == "Random" else "")
        return pl.slot_race

    def summary(self, pl):
        """Pro Gruppe: Endstand, frühere Inhalte, Anzahl Belegungen/Aufrufe."""
        groups = {}
        for t, g, objs in pl.assignments:
            info = groups.setdefault(g, {"final": None, "history": [], "ever": collections.Counter()})
            content = self.content(objs, t)
            info["final"] = self.content(objs)
            info["history"].append((t, content))
            for k in content:
                info["ever"][k] += 1
        out = []
        for g in range(10):   # Gruppe 0..9 = Taste 1..9,0
            info = groups.get(g)
            out.append({
                "group": g, "key": key_of_group(g),
                "final": info["final"] if info else Content(),
                "history": info["history"] if info else [],
                "ever": info["ever"] if info else collections.Counter(),
                "assigned": len(info["history"]) if info else 0,
                "pressed": pl.presses.get(g, 0),
            })
        return out


def sort_content(counter):
    """Helden zuerst, dann nach Anzahl."""
    def k(item):
        code, cnt = item
        return (0 if is_hero(code) else 1, code == UNKNOWN, -cnt, display_name(code))
    return sorted(counter.items(), key=k)


def est_note(content, code, n):
    e = getattr(content, "est", {}).get(code, 0)
    if not e:
        return ""
    return "estimated" if e == n else "%d estimated" % e


def content_text(content):
    if not content:
        return "—"
    parts = []
    for c, n in sort_content(content):
        txt = ("%d× %s" % (n, display_name(c))) if n > 1 else display_name(c)
        note = est_note(content, c, n)
        parts.append(txt + (" (%s)" % note if note else ""))
    return ", ".join(parts)


def text_report(rep):
    lines = ["%s  |  Map: %s  |  Duration: %s  |  Build %d" % (
        os.path.basename(rep.path), rep.map_name or "?", fmt_time(rep.length_ms), rep.build)]
    for pl in rep.active_players():
        lines.append("")
        peak, minute = rep.apm_peak(pl)
        result = rep.results().get(pl.pid)
        lines.append("%s  (%s, Team %d)  –  APM %d (peak %d in min. %d)%s" % (
            pl.name, rep.race_of(pl), (pl.team or 0) + 1, rep.apm(pl), peak, minute,
            "  –  " + result if result else ""))
        skills = rep.hero_skills(pl)
        if skills:
            lines.append("  Skills: " + ", ".join("%s %s%s" % (fmt_time(t), display_name(sk), "*" if rt else "")
                                                    for t, _h, sk, _l, rt in skills))
        bo = rep.build_order(pl, 6 * 60000)
        if bo:
            lines.append("  Build order (6 min.): " + ", ".join(
                "%s %s%s" % (fmt_time(t), display_name(c), " ×%d" % n if n > 1 else "") for t, c, n, _cat in bo))
        for g in rep.summary(pl):
            if not g["assigned"] and not g["pressed"]:
                continue
            lines.append("  [%s] %-60s  assigned %d×, pressed %d×" % (
                g["key"], content_text(g["final"]), g["assigned"], g["pressed"]))
        prod = rep.production(pl)
        gold, wood = rep.spending(pl)
        lines.append("  Spending (estimate): %d gold, %d lumber  ·  Cancels: %d" % (gold, wood, pl.cancels))
        for cat in CATEGORIES:
            items = sorted((r for r in prod.values() if r["cat"] == cat and (r["orders"] or r["seen"])),
                           key=lambda r: (-max(r["orders"], r["seen"]), display_name(r["code"])))
            if items:
                lines.append("  %s: %s" % (cat, ", ".join(
                    "%s %d/%d" % (display_name(r["code"]), r["orders"], r["seen"]) for r in items)))
    lines.append("")
    lines.append("(numbers for units/buildings: orders/seen)")
    if rep.chat:
        lines.append("")
        lines.append("Chat:")
        for t, pid, mode, text in rep.chat:
            pl = rep.players.get(pid)
            lines.append("  %6s  [%s] %s: %s" % (fmt_time(t), chat_channel(mode),
                                                 pl.name.split("#")[0] if pl else "?", text))
    for w in rep.warnings:
        lines.append("Note: " + w)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Icons aus einem selbst exportierten Ordner (CascView-Export der eigenen Installation)
# ---------------------------------------------------------------------------
# Einheitencode -> mögliche Icon-Dateinamen (ohne "btn", Kleinbuchstaben), erster vorhandener gewinnt
ICON_CANDIDATES = {
 # Human
 "Hamg":"heroarchmage","Hmkg":"heromountainking","Hpal":"heropaladin","Hblm":"herobloodelfprince",
 "hpea":"peasant","hfoo":"footman","hkni":"knight","hrif":"rifleman","hmtm":"mortarteam","hgyr":"flyingmachine",
 "hgry":"gryphonrider","hmpr":"priest","hsor":"sorceress","hmtt":"seigeengine siegeengine","hspt":"spellbreaker",
 "hdhw":"dragonhawk","hwat":"summonwaterelemental waterelemental","hphx":"marksoffire phoenix","hmil":"militia",
 "htow":"townhall","hkee":"keep","hcas":"castle","hhou":"farm","halt":"altarofkings","hbar":"humanbarracks",
 "hbla":"blacksmith","hlum":"humanlumbermill","hwtw":"humanwatchtower","hgtw":"guardtower","hctw":"cannontower",
 "hatw":"humanarcanetower","harm":"workshop","hars":"arcanesanctum","hgra":"gryphonaviary","hvlt":"arcanevault",
 # Orc
 "Obla":"heroblademaster","Ofar":"herofarseer","Otch":"herotaurenchieftain","Oshd":"shadowhunter",
 "opeo":"peon","ogru":"grunt","ohun":"headhunter","otbk":"headhunterberserker berserker","ocat":"demolisher catapult",
 "oshm":"shaman","odoc":"witchdoctor","ospw":"spiritwalker","orai":"raider","okod":"kotobeast kodobeast",
 "owyv":"wyvernrider wyvern","otbr":"trollbatrider batrider","otau":"tauren","osw1":"spiritwolf",
 "ogre":"greathall","ostr":"stronghold","ofrt":"fortress","oalt":"altarofstorms","obar":"barracks",
 "ofor":"forge","otto":"taurentotem","osld":"spiritlodge","obea":"bestiary beastiary","otrb":"trollburrow",
 "ovln":"voodoolounge","owtw":"orctower watchtower",
 # Undead
 "Udea":"herodeathknight","Ulic":"herolich lichversion2","Udre":"herodreadlord","Ucrl":"herocryptlord",
 "uaco":"acolyte","ugho":"ghoul","ucry":"cryptfiend","ugar":"gargoyle","uabo":"abomination","umtw":"meatwagon",
 "unec":"necromancer","uban":"banshee","uobs":"obsidianstatue","ubsp":"destroyer","ufro":"frostwyrm",
 "ushd":"shade","uske":"skeletonwarrior skeletonfighter","uskm":"skeletonmage","ucs1":"carrionscarabs carrionbeetle",
 "unpl":"necropolis","unp1":"hallofthedead","unp2":"blackcitadel","uaod":"altarofdarkness","usep":"crypt",
 "ugrv":"graveyard","uzig":"ziggurat","uzg1":"zigguratupgrade spirittower","uzg2":"nerubianziggurat nerubiantower",
 "utod":"templeofthedamned","uslh":"slaughterhouse","utom":"tombofrelics","ubon":"boneyard",
 "usap":"sacrificialpit","ugol":"hauntedgoldmine goldmine",
 # Night Elf
 "Edem":"herodemonhunter","Ekee":"keeperofthegrove","Emoo":"heromoonpriestess","Ewar":"herowarden",
 "ewsp":"wisp","earc":"archer","esen":"huntress","ebal":"glaivethrower","edry":"dryad","edoc":"druidoftheclaw",
 "edot":"druidofthetalon","ehip":"hippogriff","ehpr":"hippogriffrider","echm":"chimaera","efdr":"faeriedragon",
 "emtg":"mountaingiant","efon":"treant ent","espv":"spiritofvengeance avengingwatcher",
 "etol":"treeoflife","etoa":"treeofages","etoe":"treeofeternity","emow":"moonwell","eaom":"ancientoftheearth ancientofwar",
 "eaoe":"ancientoflore","eaow":"ancientofthemoon ancientofwind","etrp":"treeoflifeupgrade ancientprotector",
 "edob":"huntershall","eate":"altarofelders","eden":"ancientofwonders","edos":"chimaeraroost","egol":"entanglemine entangledgoldmine",
 # Neutral
 "Nalc":"heroalchemist","Nbrn":"bansheeranger","Nbst":"beastmaster","Nfir":"heroavatarofflame","Nngs":"nagaseawitch",
 "Npbm":"pandarenbrewmaster","Nplh":"pitlord","Ntin":"herotinker",
 "ngme":"merchant goblinmerchant","ntav":"tavern","nmer":"mercenarycamp","ngad":"goblinlaboratory","nmrk":"marketplace",
 "ngol":"goldmine","ngsp":"goblinsapper","nzep":"goblinzeppelin","ngir":"goblinshredder",
 "ndr1":"darkminion","osp1":"serpentward","ohwd":"healingward","oeye":"sentryward","otot":"stasistrap",
 "nlv1":"lavaspawn","nqb1":"quillbeast","nwe1":"wareagle","ngz1":"grizzlybear","ninf":"infernal",
 "nbal":"doomguard","ncg1":"clockwerkgoblin","ncgb":"pocketfactory","nowl":"scout",
 "nfsh":"foresttrollshadowpriest foresttrollhighpriest","nfsp":"foresttrollshadowpriest","nftr":"foresttroll",
 "nftb":"foresttrollberserker berserkerfortrolls","nftk":"foresttrollwarlord","nogr":"ogre","nogm":"ogremauler ogre",
 "nogl":"ogrelord","nomg":"ogremagi",
 # Items
 "hslv":"healingsalve","plcl":"lesserclaritypotion","shea":"scrollofhealing","stwp":"scrolluber scrolloftownportal",
 "pnvl":"potionofinvulnerability lesserinvulneralbility","dust":"dustofappearance","phea":"potionofhealing potiongreensmall",
 "pman":"potionofmana potionbluesmall","sreg":"scrollofregeneration","tret":"tomeofretraining tomebrown",
 "rnec":"rodofnecromancy","spre":"staffofpreservation","spro":"scrollofprotection","cnob":"circlet",
 "skul":"sacrificialskull","tgrh":"greathall","stel":"staffofteleportation","moon":"moonstone",
 "ritd":"sacrificialdagger","shas":"scrollofhaste","ocor":"orbofcorruption",
}
RACE_SYMBOL_SIZE = 56                                  # Rassen-Symbol in der Übersicht (px)
RACE_HERO = {"Human": "hspt", "Orc": "otau", "Undead": "ufro", "Night Elf": "edry"}   # Rassen-Symbol in der Übersicht
# (Spell Breaker, Tauren, Frost Wyrm, Dryad)
# Eigenes „Random“-Medaillon (selbst gezeichnet, 56 px)
# Eigene Reiter-Symbole (selbst gezeichnet, 22 px): gekreuzte Schwerter = Übersicht, Sanduhr = Zeitachse
TAB_ICONS_PNG = {
    "overview": (
        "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"
    ),
    "timeline": (
        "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"
        "AElFTkSuQmCC"
    ),
}
RANDOM_MEDAL_PNG = (
    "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"
    "5ZoKzgnOLOZkunDsQkCz4+gkhomGYLQmGI7Bl5bTCzkrbYfvga+gnxbb4R376nzonlG2TvnMtzSzCxkLqxkr7YxmJyMZaHJdMGis"
    "5qE7ZjizAstrGb6v6PUT0ev3nwB+BDTVZQctvnXuHUONRkMK7PxyX9x8zRCLqz1W2hnKU+sSbWwhz7kuTKmfC+qxx517a+zbHrHc"
    "1pxbyhCiqK/kGhZaZr1EeGI+BwRhIMhzRz9z7N5S4WP3T3D7nhqtvubkfMrcSsZS89JJcH+gSXODc5Blmu3TVa7fMcr3XlwhrgQW"
    "62Sz2Tqnjfki8DrQVZe5IS/P8+kortwwVK+73Xv3iqWVNW7eXuHQ8RWkkOsRTXG+V+yrNLdkmaUzcHRSy+aJkAduHWFmIuTkXMpy"
    "K6cSFEVciyTVhQ+TAjp9w9iQz4fvG+fv3zUKwnHsfMKZhQGLqynLaxnNTs5aN6c30GSZwZhCOa21PHpgE/O9GtNbrmF5adEN0kys"
    "tdvfBL4NzAPpRYC2ZFHmef6OmZnp6r3vut394LlXxa6NMYFnOD3fwVMe1hYO39hCLLSGLLdk2jLILMttTT+1vH13g4fvGENKydEz"
    "ffqJYbjuo4RgtZ2jPMFDt4/wjx6eZHrc5+jZHq+dT1hYKYCttHPaPU0n0YVZ5gZtLAJHluccuGmSkUbMmXaD++5+u3vh0GHZbLVW"
    "tDZfAF4BVgCrLg85Pc8TWZaNCilueOWVYw6cWO5KHtw/wvEzLVrdDKUktlTBi84/N5BpS5oVEUcnMZxbSvE8wSN3TXDvzWPMraRc"
    "WM3QxrF7a8TvP7qJ26+vc/pCws9Odji/nLLcylhey2l1crqJoZ9o0kyTa7sedGRZzsx4xAcObONbBztcWFjh0Isvu8EgE51O9+vA"
    "t8pz/OTKswljrZWAzrL8xqkNE6OB79newIrUKO6/ZZhDx1dIM1dk+leALEyWwmTzIiBYbKWcmuuzcUOF33lgI4Ev2LutyifeN0Wz"
    "m/Hcq2ucmu8XwFo5zU5Op6/pDQyDVJPlRUXbmiL3zHNNtSL43d/axQ9e6XFuKaUSKuuQcmV19aS19gvAEWD5YieGuiJxMJ7nkWUZ"
    "WZ7vHx0d8TwFC2tGVOOIe29s8NOjy+S6AGlL0bEOjC0iDG0cuXEFm9qRpIbjZ7ucvtBn1+aYoarkJ0eaHD7ZYWUtY2UtL+X/kp9L"
    "c11ELGXtRwhHlhsC5fjko7t59bzh0Otd4opwDiGaq600TdM/BX5Ysjd4q/NBY601SqmsnyS1IAj21us150knzi5rJkZj7rtpiJeO"
    "rzBIi2jGlgG4s5RxYglSlwKUF+8XmxnHz3Y4fqbL3HJKu6dZbee0uoU5JqkmzQyZNljjyr1ukaIwy2ok+Scf2s3skuPpl1vUIoVD"
    "um6nJ9udzjeA/wUcB1qXH4KqN6kS5M45K6XsrbXbU9Uo2hzHsfWUEKcWc4ZrMQ/fMcaJ82usttPyjJ11Ngugdr2LIs0dSVp0U3QT"
    "Q7uv6SaatV5Ot28K6c80WX4pxiyyk2LALM/ZMhnzyQ/u4ednNd9/sVmAE8Im/b5sNpvPAn8BHAYulI1+v/AI2wCpc07jWFtrdzY3"
    "6vXJOKpYTzpxdtViCPjA3ZNIDMfPtjHGopRYT3PW96Zx64HyIDMMUkMy0PQHxf9pVgbQZfq1DgxHnudYa3nozhkevXcH332pzfNH"
    "O1RjBULYwWAgV1ZXDzvHF4GDwGxpmu5qmhBMqUKZc6652mzNxFE8Wa1VXeAJFtesmF2CW69rcPeNozQ7KRdW+hhTVLuL01mHdZeK"
    "xBcLR7kx66porMXZi/FRkWdqXQC7Yccwn3jfDurVCl/5UZPZhQG1SDqAfj+Rq6vNV5x1Xyqb9l4HulfbhHDRVDXQBwbOueXVZnMs"
    "CIKZeq0ulLAu1U701RS9vua9b9/A/uuG0May1ByQ5RpjCqd8KZW9lDBfzFCsdWitMab4feALbt09xkcf2MH1O8c5vhDw+mqDuYUl"
    "4lA56xDdbk+sNpsvOOf+AvhJue/W3qp/7Rf1ydiyabVbAl1sNlsqy7JN1WrVi+OKe/c9d/DMc6+Kl08NCMKYu26c4N5bJtg5U6Ma"
    "KtLc0B/kRcvkFZe1Bilgw0jILbtGefD2Gd5/91a2zYxy6GTK1344z9D4Rt57z23u0Is/wzhEq9VK253OU8ATwPPAsVJUzN+mlUsC"
    "DWCHlNxgLffEceW9M1NTM0HgE4aBE0LQH1jhcEwO+1wzE7Bx1KMaFnupl2QMMrNeb40qRYtXXCnO49f6jjOLGa+e6TG/kpRVOOXA"
    "kRst0jRjba0zp7X+K+CZUlBOAu1f1mJ5taVNBcTAjFJqjzHmFuDukeHh/ZMbxutxHCEEztoiZ0xzK4qOQUkjFtQjj9CHahRgrSsA"
    "p5Z2X7PSzukmOdY5fCWc7xWnTdpYkaYZ7XannQwGh4AfAC8CrwJzpVWZq5n41bxcKb9d51yzjPPmBoPB/PLKqu73+jWHiD3licBX"
    "omjAE04by1pfs7KW89qZFnfd+yDNRPH0s0fopoJukoNwVAJF6EuhpBDaGNHtDUSz2Vpda7cPaa2/DfxVaZJHyiA6udqe7l+1IVZc"
    "xuakUmqLMWYHcB2wx/O9a+u16nQcRbVKWMEv27GK0qFmeLhBOsjoJX0kAl1GP3meM0hT0kHaTQaDeWPMayVTx0pTnAUWL2PN/V33"
    "bIsy+4iBMQ+mNWwENgGby2va9/1xz1M1z/MqUkrfaKOEEAgpjTU6z7VJtDY9Y/RyyczZ8joHnC8/WymB5b9qO/Nvouv+ItCwFKJR"
    "pdQ4MGaMGQWGgTpQBSpAUN6XlU65B3RKJVwtwSyX/7eB9NcFdvH1/wBLdW/Q9cfwPgAAAABJRU5ErkJggg=="
)


def round_race_png(race, size=RACE_SYMBOL_SIZE):
    """Rundes Rassen-Symbol (Helden-Icon im Kreis mit Eisen-/Goldring) als PNG-Datei im Icon-Cache."""
    out = icon_cache_path("racecircle2-%s-%s" % (race.replace(" ", ""), RACE_HERO[race]), size)
    if os.path.isfile(out):
        return out
    try:
        from PIL import Image, ImageDraw
        src = icon_cache_path(icon_key(RACE_HERO[race]), 48)
        if not os.path.isfile(src):
            return None
        S = 4                                             # in 4-facher Größe zeichnen -> glatte Kanten
        # Ganzes Icon (nur der schmale Spielrahmen wird abgeschnitten), etwas verkleinert in den Kreis gesetzt,
        # damit möglichst wenig vom Bild verloren geht
        inner = 36 * S
        im = Image.open(src).convert("RGBA").crop((3, 3, 45, 45)).resize((inner, inner), Image.LANCZOS)
        circle = (3 * S, 3 * S, 45 * S - 1, 45 * S - 1)
        mask = Image.new("L", (48 * S, 48 * S), 0)
        ImageDraw.Draw(mask).ellipse(circle, fill=255)
        layer = Image.new("RGBA", mask.size, (0, 0, 0, 0))
        off = (48 * S - inner) // 2
        layer.paste(im, (off, off), im)
        res = Image.new("RGBA", mask.size, (0, 0, 0, 0))
        ImageDraw.Draw(res).ellipse(circle, fill=(16, 16, 19, 255))              # dunkler Grund
        res.alpha_composite(Image.composite(layer, Image.new("RGBA", mask.size, (0, 0, 0, 0)), mask))
        d = ImageDraw.Draw(res)
        d.ellipse((1 * S, 1 * S, 47 * S - 1, 47 * S - 1), outline=(28, 26, 24, 255), width=3 * S)   # Eisenring
        d.ellipse(circle, outline=(201, 163, 90, 255), width=S)                                   # Goldkante
        res = res.resize((size, size), Image.LANCZOS)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        res.save(out)
        return out
    except Exception as e:  # noqa: BLE001
        log_error("Round race icon: %s" % e)
        return None
RACE_EMBLEM_NAMES = {"human": "Human", "orc": "Orc", "undead": "Undead", "nightelf": "Night Elf"}


def race_emblem_path(race, size=RACE_SYMBOL_SIZE):
    return icon_cache_path("raceemblem-" + race.replace(" ", ""), size)


def import_race_emblems(folder, size=RACE_SYMBOL_SIZE):
    """Runde Rassen-Wappen (z. B. HUMAN.png, ORC.png, UNDEAD.png, NIGHT_ELF.png) aus dem Icon-Ordner
    in den Cache übernehmen. Gibt die Anzahl zurück."""
    if not folder or not os.path.isdir(folder):
        return 0
    found = {}
    for root_dir, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not _skip_scan_dir(d)]
        for fn in files:
            base, ext = os.path.splitext(fn)
            key = "".join(ch for ch in base.lower() if ch.isalpha())
            if ext.lower() in ICON_EXTS and key in RACE_EMBLEM_NAMES:
                found[RACE_EMBLEM_NAMES[key]] = os.path.join(root_dir, fn)
    n = 0
    try:
        from PIL import Image
    except ImportError:
        return 0
    for race, path in found.items():
        try:
            out = race_emblem_path(race, size)
            if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(path):
                continue
            im = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            im.save(out)
            n += 1
        except Exception as e:  # noqa: BLE001
            log_error("Race emblem %s: %s" % (path, e))
    return n


def random_race_png(base_path, race, size=RACE_SYMBOL_SIZE):
    """Rassen-Symbol mit kleinem Fragezeichen-Medaillon oben rechts (für Random-Spieler, wie bei W3Champions)."""
    out = icon_cache_path("racerandom-" + race.replace(" ", ""), size)
    try:
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(base_path):
            return out
        from PIL import Image, ImageDraw
        S = 4
        res = Image.open(base_path).convert("RGBA").resize((size * S, size * S), Image.LANCZOS)
        b = int(size * 0.44) * S                              # Abzeichen oben rechts
        bx, by = size * S - b - S, S
        d = ImageDraw.Draw(res)
        d.ellipse((bx - S, by + S, bx + b + S, by + b + 3 * S), fill=(0, 0, 0, 160))           # Schatten
        d.ellipse((bx, by, bx + b, by + b), fill=(20, 18, 14, 255))                               # dunkler Rand
        d.ellipse((bx + 2 * S, by + 2 * S, bx + b - 2 * S, by + b - 2 * S), fill=(226, 184, 75, 255))  # Gold
        d.ellipse((bx + 2 * S, by + 2 * S, bx + b - 2 * S, by + b // 2), fill=(240, 208, 120, 255))    # Glanz
        d.ellipse((bx + 2 * S, by + 2 * S, bx + b - 2 * S, by + b - 2 * S), outline=(120, 86, 24, 255),
                  width=S)
        font = None
        from PIL import ImageFont
        for name in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
            try:
                font = ImageFont.truetype(name, int(b * 0.78))
                break
            except OSError:
                continue
        if font is None:
            font = ImageFont.load_default()
        d.text((bx + b / 2, by + b / 2 + S), "?", fill=(26, 20, 10, 255), font=font, anchor="mm")
        res = res.resize((size, size), Image.LANCZOS)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        res.save(out)
        return out
    except Exception as e:  # noqa: BLE001
        log_error("Random race icon: %s" % e)
        return None


def scaled_png(path, size):
    """Verkleinerte Kopie eines Cache-Bildes (z. B. Rassen-Wappen für die Reiter), selbst im Cache abgelegt."""
    base = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(os.path.dirname(path), "%s@%d.png" % (base, size))
    try:
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(path):
            return out
        from PIL import Image
        Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS).save(out)
        return out
    except Exception as e:  # noqa: BLE001
        log_error("Scaled icon: %s" % e)
        return path


RACE_ICON = {"Human":"humancaptureflag","Orc":"orccaptureflag","Undead":"undeadcaptureflag","Night Elf":"nightelfcaptureflag"}


# Forschungen (Icon der ersten Stufe) – abgeglichen mit dem CascView-Export
ICON_CANDIDATES.update({
    "Rhme": "steelmelee", "Rhra": "humanmissileupone", "Rhar": "humanarmorupone", "Rhla": "leatherupgradeone",
    "Rhac": "imbuedmasonry", "Rhde": "defend", "Rhan": "animalwartraining", "Rhpt": "priestadept",
    "Rhst": "sorceressadept", "Rhri": "dwarvenlongrifle", "Rhlh": "humanlumberupgrade1", "Rhfl": "flare",
    "Rhfs": "fragmentationbombs", "Rhse": "magicalsentry", "Rhss": "controlmagic", "Rhfc": "flakcannons",
    "Rhcd": "cloudoffog", "Rhrt": "scatterrockets", "Rhhb": "stormhammer", "Rhpm": "packbeast",
    "Rome": "orcmeleeupone", "Rora": "steelranged", "Roar": "steelarmor", "Rwdm": "drum", "Ropg": "pillage",
    "Robs": "berserk", "Rowd": "witchdoctoradept", "Rost": "shamanadept", "Rowt": "spiritwalkeradepttraining",
    "Roen": "ensnare", "Rovs": "envenomedspear", "Rolf": "liquidfire", "Rotr": "regenerate",
    "Rorb": "reinforcedburrows", "Rosp": "spikedbarricades", "Robk": "headhunterberserker",
    "Rolu": "orclumberupgradetwo", "Ropm": "packbeast",
    "Rume": "unholystrength", "Rura": "creatureattack", "Ruar": "unholyarmor", "Rucr": "creaturecarapace",
    "Rune": "necromanceradept", "Ruba": "bansheeadept", "Rufb": "freezingbreath", "Rusf": "stoneform",
    "Rubu": "cryptfiendburrow", "Rusl": "skeletallongevity", "Rupc": "plaguecloud", "Rusp": "destroyer",
    "Ruac": "cannibalize", "Rugf": "ghoulfrenzy", "Ruwb": "web", "Rupm": "packbeast",
    "Resm": "strengthofthemoon", "Rema": "moonarmor", "Resw": "strengthofthewild", "Rerh": "reinforcedhides",
    "Reuv": "ultravision", "Rews": "wellspring", "Renb": "naturesblessing", "Reib": "improvedbows",
    "Remk": "marksmanship", "Resc": "sentinel", "Remg": "upgrademoonglaive", "Redt": "dotadepttraining",
    "Redc": "docadepttraining", "Reht": "tamehippogriff", "Recb": "corrosivebreath", "Rehs": "hardenedskin",
    "Rers": "resistantskin", "Repm": "packbeast",
})

# Weitere Gegenstände (Läden und Drops) – abgeglichen mit dem CascView-Export
ICON_CANDIDATES.update({
    "bspd": "bootsofspeed", "wneg": "wandofneutralization", "oli2": "orboflightning", "gemt": "gem",
    "prvt": "periapt", "ssan": "staffofsanctuary", "sneg": "staffofnegation", "ofir": "orboffire",
    "ofro": "orboffrost", "oven": "orbofvenom", "odef": "orbofdarkness", "oslo": "orbofslowness",
    "rde1": "ringgreen", "rde2": "ringgreen", "belv": "boots", "bgst": "belt", "ciri": "robeofthemagi",
    "evtl": "talisman", "penr": "pendantofenergy", "rst1": "gauntletsofogrepower", "rin1": "mantleofintelligence",
    "clsd": "cloak", "mcou": "medalionofcourage", "lhst": "lionhorn", "pclr": "potionofclarity",
    "pres": "potionofrestoration", "sror": "snazzyscrollpurple", "fgsk": "bookofthedead", "wild": "amuletofthewild",
    "whwd": "healingward", "vamp": "potionofvampirism", "ssil": "staffofsilence", "mnst": "manastone",
    "hlst": "healthstone", "tcas": "tinycastle", "spsh": "spellshieldamulet", "rej1": "minorrejuvpotion",
    "rej2": "lesserrejuvpotion", "rej3": "rejuvpotion", "rej4": "lesserrejuvscroll", "rej5": "greaterrejuvpotion",
    "rej6": "greaterrejuvscroll", "pghe": "potiongreen", "pgma": "potionblue", "pnvu": "potionofdivinity",
    "pomn": "potionofomniscience", "sman": "snazzyscroll", "shar": "snazzyscrollgreen", "dsum": "bookofsummoning",
    "ankh": "ankh", "kpin": "sobimask", "lgdh": "hornofdoom", "ward": "talisman", "brac": "runedbracers",
    "rwiz": "pendantofmana", "rlif": "ringskull", "crys": "orbofdarkness", "gcel": "runedgauntlets",
    "ratc": "clawsofattack", "rat6": "clawsofattack", "rat9": "clawsofattack", "ratf": "clawsofattack",
})
NAMES.update({"bspd": "Boots of Speed", "wneg": "Wand of Negation", "gemt": "Gem of True Seeing",
              "prvt": "Periapt of Vitality", "pinv": "Potion of Invisibility", "ssan": "Staff of Sanctuary"})

# Heldenfähigkeiten (Dateinamen aus dem Spiel-Export, ohne „BTN“)
ICON_CANDIDATES.update({
    "AHbz": "blizzard", "AHwe": "summonwaterelemental", "AHab": "brilliance",
    "AHmt": "massteleport", "AHtb": "stormbolt", "AHtc": "thunderclap",
    "AHbh": "bash", "AHav": "avatar", "AHhb": "holybolt",
    "AHds": "divineintervention divineshield", "AHad": "devotion", "AHre": "resurrection",
    "AHfs": "walloffire", "AHbn": "banish", "AHdr": "manadrain",
    "AHpx": "markoffire phoenix", "AOwk": "windwalkon windwalk", "AOmi": "mirrorimage",
    "AOcr": "criticalstrike", "AOww": "whirlwind", "AOcl": "chainlightning",
    "AOfs": "farsight", "AOsf": "spiritwolf", "AOeq": "earthquake",
    "AOsh": "shockwave", "AOws": "warstomp", "AOae": "command",
    "AOre": "reincarnation", "AOhw": "healingwave", "AOhx": "hex",
    "AOsw": "serpentward", "AOvd": "bigbadvoodoospell voodoo", "AUdc": "deathcoil",
    "AUdp": "deathpact", "AUau": "unholyaura", "AUan": "animatedead",
    "AUcs": "carrionswarm", "AUsl": "sleep", "AUav": "vampiricaura",
    "AUin": "infernal", "AUfn": "glacier", "AUfa": "frostarmor",
    "AUfu": "frostarmor", "AUdr": "darkritual", "AUdd": "deathanddecay",
    "AUim": "impale", "AUts": "thornyshieldoff thornyshield", "AUcb": "carrionscarabs carrionscarabson",
    "AUls": "locustswarm", "AEmb": "manaburn", "AEim": "immolationon immolation",
    "AEev": "evasion", "AEme": "metamorphosis", "AEer": "entanglingroots",
    "AEfn": "eatree forceofnature", "AEah": "thorns", "AEtq": "tranquility",
    "AHfa": "searingarrowson searingarrows", "AEst": "scout", "AEar": "trueshot",
    "AEsf": "starfall", "AEbl": "blink", "AEfk": "fanofknives",
    "AEsh": "shadowstrike", "AEsv": "avengingwatcher spiritofvengeance", "ANfl": "monsoon chainlightning forkedlightning",
    "ANfa": "coldarrowson coldarrows", "ANms": "neutralmanashieldon manashield", "ANto": "tornado",
    "ANsi": "silence", "ANba": "theblackarrowonoff theblackarrow", "ANdr": "lifedrain",
    "ANch": "charm", "ANbf": "breathoffire", "ANdh": "strongdrink drunkenhaze",
    "ANdb": "drunkendodge drunkenbrawler", "ANef": "stormearth&fire", "ANsg": "grizzlybear",
    "ANsq": "quillbeast", "ANsw": "wareagle", "ANst": "stampede",
    "ANrf": "fire rainoffire", "ANht": "howlofterror", "ANca": "cleavingattack",
    "ANdo": "doom", "ANsy": "pocketfactory", "ANcs": "clusterrockets",
    "ANeg": "engineeringupgrade", "ANrg": "robogoblin", "ANso": "soulburn",
    "ANlm": "lavaspawn", "ANic": "incinerateon incinerate", "ANvc": "volcano",
    "ANhs": "healingspray", "ANab": "acidbomb", "ANcr": "chemicalrage",
    "ANtm": "transmute",
})

ICON_CANDIDATES.update({"ANcp": "righteousfury", "AHcr": "consecration", "AHpa": "sacredaura",
                        "AHcl": "cleansingfire"})                  # Forsaken Paladin

# Neuer Tavernenheld – mögliche Dateinamen, falls ein späterer Export ihn enthält
# Forschungen mit eigenem Namen und Bild je Stufe (Namen aus den Spieldaten, Bilder aus dem Icon-Export).
# Stufe 2/3 bekommen einen eigenen Code "Rost#2" – so passen Icon und Name (z. B. Master Training).
UPGRADE_LEVELS = {
    "Rhme": (("Iron Forged Swords", "steelmelee"), ("Steel Forged Swords", "thoriummelee"),
             ("Mithril Forged Swords", "arcanitemelee")),
    "Rhra": (("Black Gunpowder", "humanmissileupone"), ("Refined Gunpowder", "humanmissileuptwo"),
             ("Imbued Gunpowder", "humanmissileupthree")),
    "Rhar": (("Iron Plating", "humanarmorupone"), ("Steel Plating", "humanarmoruptwo"),
             ("Mithril Plating", "humanarmorupthree")),
    "Rhla": (("Studded Leather Armor", "leatherupgradeone"), ("Reinforced Leather Armor", "leatherupgradetwo"),
             ("Dragonhide Armor", "leatherupgradethree")),
    "Rhac": (("Improved Masonry", "stonearchitecture"), ("Advanced Masonry", "arcanitearchitecture"),
             ("Imbued Masonry", "imbuedmasonry")),
    "Rhlh": (("Improved Lumber Harvesting", "humanlumberupgrade1"),
             ("Advanced Lumber Harvesting", "humanlumberupgrade2")),
    "Rhpt": (("Priest Adept Training", "priestadept"), ("Priest Master Training", "priestmaster")),
    "Rhst": (("Sorceress Adept Training", "sorceressadept"), ("Sorceress Master Training", "sorceressmaster")),
    "Rome": (("Steel Melee Weapons", "orcmeleeupone"), ("Thorium Melee Weapons", "orcmeleeuptwo"),
             ("Arcanite Melee Weapons", "orcmeleeupthree")),
    "Rora": (("Steel Ranged Weapons", "steelranged"), ("Thorium Ranged Weapons", "thoriumranged"),
             ("Arcanite Ranged Weapons", "arcaniteranged")),
    "Roar": (("Steel Armor", "steelarmor"), ("Thorium Armor", "thoriumarmor"), ("Arcanite Armor", "arcanitearmor")),
    "Rosp": (("Spiked Barricades", "spikedbarricades"), ("Improved Spiked Barricades", "improvedspikedbarricades"),
             ("Advanced Spiked Barricades", "advancedspikedbarricades")),
    "Rost": (("Shaman Adept Training", "shamanadept"), ("Shaman Master Training", "shamanmaster")),
    "Rowd": (("Witch Doctor Adept Training", "witchdoctoradept"),
             ("Witch Doctor Master Training", "witchdoctormaster")),
    "Rowt": (("Spirit Walker Adept Training", "spiritwalkeradepttraining"),
             ("Spirit Walker Master Training", "spiritwalkermastertraining")),
    "Rume": (("Unholy Strength", "unholystrength"), ("Improved Unholy Strength", "improvedunholystrength"),
             ("Advanced Unholy Strength", "advancedunholystrength")),
    "Rura": (("Creature Attack", "creatureattack"), ("Improved Creature Attack", "improvedcreatureattack"),
             ("Advanced Creature Attack", "advancedcreatureattack")),
    "Ruar": (("Unholy Armor", "unholyarmor"), ("Improved Unholy Armor", "improvedunholyarmor"),
             ("Advanced Unholy Armor", "advancedunholyarmor")),
    "Rucr": (("Creature Carapace", "creaturecarapace"), ("Improved Creature Carapace", "improvedcreaturecarapace"),
             ("Advanced Creature Carapace", "advancedcreaturecarapace")),
    "Rune": (("Necromancer Adept Training", "necromanceradept"),
             ("Necromancer Master Training", "necromancermaster")),
    "Ruba": (("Banshee Adept Training", "bansheeadept"), ("Banshee Master Training", "bansheemaster")),
    "Resm": (("Strength of the Moon", "strengthofthemoon"),
             ("Improved Strength of the Moon", "improvedstrengthofthemoon"),
             ("Advanced Strength of the Moon", "advancedstrengthofthemoon")),
    "Resw": (("Strength of the Wild", "strengthofthewild"),
             ("Improved Strength of the Wild", "improvedstrengthofthewild improvedstrenghtofthewild"),
             ("Advanced Strength of the Wild", "advancedstrengthofthewild")),
    "Rema": (("Moon Armor", "moonarmor"), ("Improved Moon Armor", "improvedmoonarmor"),
             ("Advanced Moon Armor", "advancedmoonarmor")),
    "Rerh": (("Reinforced Hides", "reinforcedhides"), ("Improved Reinforced Hides", "improvedreinforcedhides"),
             ("Advanced Reinforced Hides", "advancedreinforcedhides")),
    "Redt": (("Druid of the Talon Adept Training", "dotadepttraining"),
             ("Druid of the Talon Master Training", "dotmastertraining")),
    "Redc": (("Druid of the Claw Adept Training", "docadepttraining"),
             ("Druid of the Claw Master Training", "docmastertraining")),
}
for _c, _lv in UPGRADE_LEVELS.items():
    for _i, (_n, _btn) in enumerate(_lv[1:], start=2):
        NAMES.setdefault("%s#%d" % (_c, _i), _n)
        ICON_CANDIDATES["%s#%d" % (_c, _i)] = _btn


# Forschungen mit mehreren Stufen (Anzahl laut Spieldaten); alle anderen Forschungen gibt es nur einmal.
RESEARCH_MAX = {"Rhme": 3, "Rhra": 3, "Rhar": 3, "Rhla": 3, "Rhac": 3, "Rhlh": 2, "Rhpt": 2, "Rhst": 2,
                "Rume": 3, "Rura": 3, "Ruar": 3, "Rucr": 3, "Rune": 2, "Ruba": 2, "Rome": 3, "Rora": 3,
                "Roar": 3, "Rowd": 2, "Rost": 2, "Rosp": 3, "Rotr": 3, "Rowt": 2, "Resm": 3, "Resw": 3,
                "Rema": 3, "Rerh": 3, "Redt": 2, "Redc": 2}
for _c, _n in (("Rows", "Pulverize Damage Increase"), ("Resi", "Abolish Magic"), ("Rhhb", "Storm Hammers"),
               ("Ropm", "Backpack"), ("Repm", "Backpack"), ("Rupm", "Backpack"), ("Rhpm", "Backpack")):
    NAMES.setdefault(_c, _n)
ICON_CANDIDATES["Rows"] = "smash"                      # Pulverize Damage Increase


TRANSFER_COL = "#4fb3d9"        # Ressourcen-Übergaben in der Zeitachse
HERO_COST_ALTAR = (400, 100)    # 2. und 3. Held vom Altar (der erste ist kostenlos)
HERO_COST_TAVERN = (425, 135)   # 2. und 3. Held aus der Taverne (neutrale Helden, Code beginnt mit N)
HERO_PRICES = {}                # genaue Preise aus den Spieldaten, falls importiert


def hero_price(code):
    if code in HERO_PRICES:
        return HERO_PRICES[code]
    return HERO_COST_TAVERN if code.startswith("N") else HERO_COST_ALTAR


def upgrade_level_code(code, level):
    """Code für Name/Icon einer Forschungsstufe: Stufe 1 = normaler Code, ab 2 z. B. "Rost#2"."""
    if level and level >= 2 and code in UPGRADE_LEVELS and level <= len(UPGRADE_LEVELS[code]):
        return "%s#%d" % (code, level)
    return code


ICON_CANDIDATES["Npal"] = "forsakenpaladin heroforsakenpaladin forsakenpaladinhero heropaladinforsaken"

ICON_EXTS = (".dds", ".blp", ".png", ".tga", ".jpg", ".jpeg")


def _icon_cache_dir():
    return os.path.join(app_dir(), "WC3-Replaytool_IconCache")


def find_icon_folder():
    """Typische Orte für den exportierten Icon-Ordner."""
    here = app_dir()
    for c in (os.path.join(here, "Icons"), os.path.join(os.path.expanduser("~"), "Downloads", "Icons"),
              os.path.join(os.path.expanduser("~"), "Desktop", "Icons")):
        if os.path.isdir(c):
            return c
    # CascView-Export direkt in den Tool-Ordner (z. B. _hd.w3mod\\replaceabletextures\\commandbuttons)
    for sub in os.listdir(here) if os.path.isdir(here) else []:
        full = os.path.join(here, sub)
        if os.path.isdir(full) and sub.lower().endswith(".w3mod"):
            return full
    return ""


def folder_signature(folder):
    """Kurzer „Fingerabdruck“ eines Ordners (Anzahl Bilddateien + neuestes Änderungsdatum)."""
    count, newest = 0, 0
    for root_dir, _dirs, files in os.walk(folder):
        for fn in files:
            if fn.lower().endswith(ICON_EXTS + (".txt", ".slk")):     # Icons und Spieldaten
                count += 1
                try:
                    newest = max(newest, int(os.path.getmtime(os.path.join(root_dir, fn))))
                except OSError:
                    pass
    return "%d-%d" % (count, newest)


class LocalIcons:
    """Sucht im Icon-Ordner (beliebig tief) nach BTN*-Dateien und liefert verkleinerte PNGs aus einem Cache."""

    def __init__(self, folder):
        self.folder = folder
        self.files = None
        self.error = ""

    def _scan(self):
        if self.files is not None:
            return
        self.files = {}
        self.custom = {}                                  # eigene Bilder, benannt nach Code (z. B. Npal.png)
        later = set()                                     # Ersatzbilder, die ein echtes BTN-Bild verdrängen darf
        for root_dir, _dirs, files in os.walk(self.folder):
            hd = "_hd" in root_dir.lower()
            for fn in files:
                low = fn.lower()
                if not low.endswith(ICON_EXTS):
                    continue
                base = low.rsplit(".", 1)[0]
                if low.startswith("btn"):
                    if base not in self.files or hd or base in later:   # HD-Version bevorzugen
                        self.files[base] = os.path.join(root_dir, fn)
                        later.discard(base)
                elif len(base) == 4:
                    self.custom[base] = os.path.join(root_dir, fn)
                elif "btn" in base and not base.startswith("disbtn"):
                    # z. B. „Wc3BTNConsecration.png“ (Download) oder „PASBTN…“ (passiv) – nur als Ersatz
                    alt = base[base.index("btn"):]
                    if alt not in self.files:
                        self.files[alt] = os.path.join(root_dir, fn)
                        later.add(alt)

    def source(self, code=None, race=None):
        self._scan()
        if code and code.lower() in self.custom:        # eigenes Bild hat Vorrang
            return self.custom[code.lower()]
        names = (RACE_ICON.get(race) if race else ICON_CANDIDATES.get(family(code)) or
                 ICON_CANDIDATES.get(code) or "")
        for n in names.split():
            path = self.files.get("btn" + n)
            if path:
                return path
        return None

    def png(self, size, code=None, race=None):
        src = self.source(code, race)
        if not src:
            return None
        out = icon_cache_path(icon_key(code, race), size)
        if not os.path.isfile(out):
            # immer alle Größen: der Import überspringt Icons, die schon da sind
            _write_sizes(src, icon_key(code, race), sorted({size, *ICON_SIZES}))
        return out

    def import_all(self, progress=None):
        """Übernimmt alle bekannten Icons verkleinert in den eigenen Cache. Danach wird der
        (große) Export-Ordner nicht mehr gebraucht. -> Anzahl übernommener Icons"""
        self._scan()
        jobs = [(code, None) for code in ICON_CANDIDATES] + [(None, race) for race in RACE_ICON]
        jobs += [(c, None) for c in self.custom if c not in {k.lower() for k in ICON_CANDIDATES}]
        done = 0
        for i, (code, race) in enumerate(jobs):
            if code and code.lower() in self.custom:
                code = next((k for k in ICON_CANDIDATES if k.lower() == code.lower()), code)
            if all(os.path.isfile(icon_cache_path(icon_key(code, race), z)) for z in ICON_SIZES):
                done += 1
                continue
            src = self.source(code, race)
            if src:
                try:
                    _write_sizes(src, icon_key(code, race), ICON_SIZES)
                    done += 1
                except Exception as e:  # noqa: BLE001 – defekte Datei überspringen
                    self.error = str(e)
            if progress and i % 10 == 0:
                progress(i + 1, len(jobs))
        try:
            with open(os.path.join(_icon_cache_dir(), "uebernommen.txt"), "w", encoding="utf-8") as f:
                f.write("Icons imported from: %s\n" % self.folder)
        except OSError:
            pass
        return done


ICON_SIZES = (20, 22, 24, 48)


def icon_key(code=None, race=None):
    if race:
        return "race-" + race.replace(" ", "")
    return family(code)


def icon_cache_path(key, size):
    return os.path.join(_icon_cache_dir(), "%s_%d.png" % (key, size))


def _write_sizes(src, key, sizes):
    from PIL import Image
    os.makedirs(_icon_cache_dir(), exist_ok=True)
    img = Image.open(src).convert("RGBA")
    for size in sizes:
        img.resize((size, size), Image.LANCZOS).save(icon_cache_path(key, size))


def repair_icon_cache():
    """Fehlende kleine Größen aus dem 48er-Bild ergänzen (ältere Versionen legten manche Icons nur groß an).
    -> Anzahl ergänzter Icons. Braucht den Export-Ordner nicht."""
    try:
        names = set(os.listdir(_icon_cache_dir()))
    except OSError:
        return 0
    n = 0
    for fn in sorted(names):
        key = fn[:-7]
        if not fn.endswith("_48.png") or key.startswith(("raceemblem", "racecircle", "racerandom")):
            continue
        need = [z for z in ICON_SIZES if "%s_%d.png" % (key, z) not in names]
        if need:
            try:
                _write_sizes(os.path.join(_icon_cache_dir(), fn), key, need)
                n += 1
            except Exception:  # noqa: BLE001 – ohne Pillow oder bei defektem Bild: überspringen
                pass
    return n


def icons_imported():
    return os.path.isfile(os.path.join(_icon_cache_dir(), "uebernommen.txt"))


# ---------------------------------------------------------------------------
# Kartenvorschau: Bild aus der Karte (.w3x/.w3m = MPQ-Archiv) lesen
# ---------------------------------------------------------------------------
def _mpq_crypt_table():
    table = [0] * 0x500
    seed = 0x00100001
    for i in range(0x100):
        idx = i
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            t1 = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            t2 = seed & 0xFFFF
            table[idx] = t1 | t2
            idx += 0x100
    return table


_MPQ_TABLE = None


def _mpq_hash(name, kind):
    global _MPQ_TABLE
    if _MPQ_TABLE is None:
        _MPQ_TABLE = _mpq_crypt_table()
    s1, s2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in name.upper().replace("/", "\\"):
        c = ord(ch)
        s1 = (_MPQ_TABLE[(kind << 8) + c] ^ (s1 + s2)) & 0xFFFFFFFF
        s2 = (c + s1 + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return s1


def _mpq_decrypt(data, key):
    out = bytearray(len(data) // 4 * 4)
    s2 = 0xEEEEEEEE
    for i in range(0, len(out), 4):
        s2 = (s2 + _MPQ_TABLE[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = struct.unpack_from("<I", data, i)[0]
        v = (v ^ (key + s2)) & 0xFFFFFFFF
        key = (((~key << 0x15) + 0x11111111) | (key >> 0x0B)) & 0xFFFFFFFF
        s2 = (v + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
        struct.pack_into("<I", out, i, v)
    return bytes(out)


def mpq_read(path, wanted):
    """Liest eine Datei aus einem MPQ-Archiv (Warcraft-III-Karte). Unterstützt unverschlüsselte Dateien
    mit zlib/bzip2-Kompression – das deckt Vorschaubilder normaler Karten ab. -> bytes oder None"""
    import bz2
    with open(path, "rb") as f:
        raw = f.read()
    off = raw.find(b"MPQ\x1a")
    while off >= 0 and off % 512:
        off = raw.find(b"MPQ\x1a", off + 1)
    if off < 0:
        return None
    _hs, _arch, _ver, sector_shift, ht_pos, bt_pos, ht_n, bt_n = struct.unpack_from("<IIHHIIII", raw, off + 4)
    _mpq_hash("", 0)                                           # Tabelle aufbauen
    ht = _mpq_decrypt(raw[off + ht_pos:off + ht_pos + ht_n * 16], _mpq_hash("(hash table)", 3))
    bt = _mpq_decrypt(raw[off + bt_pos:off + bt_pos + bt_n * 16], _mpq_hash("(block table)", 3))
    a, b = _mpq_hash(wanted, 1), _mpq_hash(wanted, 2)
    start = _mpq_hash(wanted, 0) % ht_n
    block = None
    for i in range(ht_n):
        ha, hb, _loc, _plat, bi = struct.unpack_from("<IIHHI", ht, ((start + i) % ht_n) * 16)
        if bi == 0xFFFFFFFF:
            break
        if ha == a and hb == b and bi < bt_n:
            block = bi
            break
    if block is None:
        return None
    fpos, csize, fsize, flags = struct.unpack_from("<IIII", bt, block * 16)
    if not flags & 0x80000000 or flags & 0x00010000:           # nicht vorhanden / verschlüsselt
        return None
    data = raw[off + fpos:off + fpos + csize]

    def unpack(chunk, size):
        if len(chunk) >= size:
            return chunk[:size]
        method = chunk[0]
        body = chunk[1:]
        if method & 0x02:
            return zlib.decompress(body)
        if method & 0x10:
            return bz2.decompress(body)
        raise ValueError("Compression %#x not supported" % method)
    if flags & 0x01000000:                                     # eine einzige Einheit
        return unpack(data, fsize) if flags & 0x0200 else data[:fsize]
    if not flags & 0x0200 and not flags & 0x0100:
        return data[:fsize]
    sector = 512 << sector_shift
    n = (fsize + sector - 1) // sector
    offsets = struct.unpack_from("<%dI" % (n + 1), data, 0)
    out = bytearray()
    for i in range(n):
        size = min(sector, fsize - i * sector)
        out += unpack(data[offsets[i]:offsets[i + 1]], size)
    return bytes(out)


MAP_PREVIEW_FILES = ("war3mapPreview.tga", "war3mapMap.blp", "war3mapMap.tga", "war3mapPreview.dds",
                     "war3mapMap.dds")


def map_preview_png(map_path, size=128):
    """Erzeugt (einmalig) ein PNG der Kartenvorschau im Icon-Cache. -> Pfad oder None"""
    key = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(map_path))
    out = os.path.join(_icon_cache_dir(), "maps", "%s_%d.png" % (key, size))
    if os.path.isfile(out):
        return out
    try:
        from PIL import Image
        import io
    except ImportError:
        return None
    for name in MAP_PREVIEW_FILES:
        try:
            data = mpq_read(map_path, name)
            if not data:
                continue
            img = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception:  # noqa: BLE001 – nächste Variante versuchen
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        img.resize((size, size), Image.LANCZOS).save(out)
        return out
    return None


_MAPS_INDEX = {}


def _maps_index(maps):
    """Alle Kartendateien eines Maps-Ordners – einmal pro Sitzung (bzw. alle 2 Minuten) eingelesen."""
    import time
    hit = _MAPS_INDEX.get(maps)
    if hit and time.time() - hit[0] < 120:
        return hit[1]
    found = []
    for root_dir, _d, files in os.walk(maps):
        found.extend((root_dir, fn) for fn in files if fn.lower().endswith((".w3x", ".w3m")))
    _MAPS_INDEX[maps] = (time.time(), found)
    return found


def find_map_file(rep):
    """Sucht die Kartendatei des Replays auf der Festplatte (Dokumente\\Warcraft III\\Maps …)."""
    rel = (rep.map_path or "").replace("\\", "/")
    bases = []
    p = os.path.abspath(rep.path)
    while True:                                                # Ordner "Warcraft III" über dem Replay
        parent = os.path.dirname(p)
        if parent == p:
            break
        if os.path.basename(parent).lower() == "warcraft iii":
            bases.append(parent)
            break
        p = parent
    bases += wc3_data_dirs()
    for base in bases:
        if rel:
            cand = os.path.join(base, *rel.split("/"))
            if os.path.isfile(cand):
                return cand
    # sonst: gleicher Dateiname bzw. gleicher Kartenname irgendwo im Maps-Ordner
    want_file = os.path.basename(rel).lower()
    want_name = re.sub(r"[^a-z0-9]", "", (rep.map_name or "").lower())
    for base in bases:
        maps = os.path.join(base, "Maps")
        if not os.path.isdir(maps):
            continue
        best = None
        for root_dir, fn in _maps_index(maps):
            low = fn.lower()
            if low == want_file:
                return os.path.join(root_dir, fn)
            stem = re.sub(r"^\(\d+\)|^\d+_w3c_\d+_\d+_|^w3c_(s\d+_)?(\d+_)?", "", low.rsplit(".", 1)[0])
            if want_name and re.sub(r"[^a-z0-9]", "", stem) == want_name and best is None:
                best = os.path.join(root_dir, fn)
        if best:
            return best
    return None


# ---------------------------------------------------------------------------
# Replays umbenennen
# ---------------------------------------------------------------------------
DEFAULT_TEMPLATE = "{date_eu} {time} - {teams} - {map}"
OLD_DEFAULT_TEMPLATE = "{date} {time} - {teams} - {map} - {mode}"     # frühere Standardvorlage
# Bausteine für die Drag-&-Drop-Vorlage: (Platzhalter, Anzeige)
NAME_PARTS = [("date_eu", "Date (EU)"), ("date_us", "Date (US)"), ("time", "Time"), ("teams", "Players"), ("map", "Map"), ("mode", "Mode"),
              ("races", "Races"), ("duration", "Duration"), ("result", "Result")]
TEMPLATE_HELP = ("{date_eu} 30.11.2026 · {date_us} 11-30-2026 · {time} 22.21 · {teams} artorias+Relax vs MagicGnome+TheGLOVE · "
                 "{map} TurtleRock S2 · {mode} 2on2 · {races} Orc+Human vs Human+NightElf · "
                 "{duration} 18m19s · {result} Win/Loss of the first (your own) team")
RACE_SHORT = {"Human": "Human", "Orc": "Orc", "Undead": "Undead", "Night Elf": "NightElf", "Random": "Random"}
_WC3_NAME = re.compile(r"Replay_(\d{4})_(\d{2})_(\d{2})_(\d{2})(\d{2})")
_OWN_NAME = re.compile(r"(?:^|\D)(\d{4})-(\d{2})-(\d{2}) (\d{2})\.(\d{2})")
_EU_NAME = re.compile(r"(?:^|\D)(\d{2})\.(\d{2})\.(\d{4}) (\d{2})\.(\d{2})")     # TT.MM.JJJJ HH.MM
_US_NAME = re.compile(r"(?:^|\D)(\d{2})-(\d{2})-(\d{4}) (\d{2})\.(\d{2})")       # MM-TT-JJJJ HH.MM


def replay_datetime(path):
    """Spielzeit aus dem WC3-Dateinamen (Replay_JJJJ_MM_TT_HHMM), aus einem schon umbenannten
    Namen oder ersatzweise aus dem Änderungsdatum der Datei."""
    base = os.path.basename(path)
    for rx, order in ((_WC3_NAME, (0, 1, 2)), (_OWN_NAME, (0, 1, 2)), (_EU_NAME, (2, 1, 0)), (_US_NAME, (2, 0, 1))):
        m = rx.search(base)
        if m:
            g = list(map(int, m.groups()))
            try:
                return datetime.datetime(g[order[0]], g[order[1]], g[order[2]], g[3], g[4])
            except ValueError:
                pass
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


def _safe(text):
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", text)
    return re.sub(r"\s+", " ", text).strip(" .")


def game_mode(team_sizes):
    sizes = sorted(team_sizes, reverse=True)
    if len(sizes) > 2 and max(sizes) == 1:
        return "FFA"
    if len(sizes) == 1:
        # nur ein Team erkannt (z. B. Gegner nicht im Replay oder fehlerhafter Spielstart) -> NonN
        return "%don%d" % (sizes[0], sizes[0])
    if len(sizes) == 2 and sizes[0] != sizes[1]:
        # z. B. 2on1: auf Battle.net nur durch einen fehlerhaften Spielstart möglich -> als 2on2 zählen
        return "%don%d" % (sizes[0], sizes[0])
    return "on".join(str(n) for n in sizes) if sizes else "unknown"


def race_short(rep, pl):
    race = pl.slot_race if rep._header_only else rep.race_of(pl).split(" (")[0]
    return RACE_SHORT.get(race, race)


def match_fields(rep, me=""):
    """Platzhalterwerte für den Dateinamen. Das Team mit dem eigenen Namen kommt zuerst."""
    teams = collections.defaultdict(list)
    for pl in rep.players.values():
        if pl.team is not None and not pl.observer:
            teams[pl.team].append(pl)
    me = me.strip().lower()

    def mine(team):
        return any(pl.name.lower() == me or pl.name.split("#")[0].lower() == me for pl in team)
    order = sorted(teams.values(), key=lambda tm: (not (me and mine(tm)), tm[0].team))
    for tm in order:
        tm.sort(key=lambda pl: (not (me and mine([pl])), pl.pid))
    when = replay_datetime(rep.path)
    secs = rep.length_ms // 1000
    fields = {
        "date": when.strftime("%Y-%m-%d"),
        "date_eu": when.strftime("%d.%m.%Y"),
        "date_us": when.strftime("%m-%d-%Y"),
        "time": when.strftime("%H.%M"),
        "teams": " vs ".join("+".join(pl.name.split("#")[0] for pl in tm) for tm in order),
        "map": rep.map_name or "Map",
        "mode": game_mode([len(tm) for tm in order]),
        "races": " vs ".join("+".join(race_short(rep, pl) for pl in tm) for tm in order),
        "duration": "%dm%02ds" % (secs // 60, secs % 60),
        "result": (rep.results().get(order[0][0].pid) or "unclear") if order and not rep._header_only else "",
        "team1": "+".join(pl.name.split("#")[0] for pl in order[0]) if order else "",
        "team2": " vs ".join("+".join(pl.name.split("#")[0] for pl in tm) for tm in order[1:]),
    }
    flat = [pl.name.split("#")[0] for tm in order for pl in tm]
    for k in range(1, 5):
        fields["player%d" % k] = flat[k - 1] if k <= len(flat) else ""
    for old_key, key in TEMPLATE_ALIASES.items():      # ältere (deutsche) Platzhalter weiter erlauben
        fields[old_key] = fields[key]
    return fields


TEMPLATE_ALIASES = {"datum": "date", "uhrzeit": "time", "karte": "map", "modus": "mode", "rassen": "races",
                    "dauer": "duration", "ergebnis": "result"}


def current_template(cfg=None):
    """Gespeicherte Vorlage; die alte Standardvorlage (mit Modus) wird zur neuen."""
    tpl = (cfg if cfg is not None else load_settings()).get("vorlage") or DEFAULT_TEMPLATE
    if tpl == OLD_DEFAULT_TEMPLATE:
        return DEFAULT_TEMPLATE
    return tpl.replace("{date}", "{date_eu}")          # frühere Datumsangabe -> europäisches Format


def new_replay_name(path, template=DEFAULT_TEMPLATE, me=""):
    # Rasse bei Random und das Ergebnis stehen erst in den Aktionen – nur dann ganz einlesen
    rep = Replay(path, header_only=not any(p in template for p in ("{races}", "{result}", "{rassen}", "{ergebnis}")))
    fields = match_fields(rep, me)
    try:
        name = template.format(**fields)
    except (KeyError, IndexError, ValueError) as e:
        raise ReplayError("Invalid template: %s" % e)
    name = re.sub(r"(\s*-\s*){2,}", " - ", _safe(name)).strip(" -")    # leere Bausteine (z. B. Player 4)
    name = _safe(name)[:180] or "Replay"
    return name + ".w3g"


def plan_renames(paths, template=DEFAULT_TEMPLATE, me=""):
    """Liefert [(alter Pfad, neuer Pfad oder None, Fehlertext)] ohne Namenskollisionen."""
    plan, taken = [], set()
    moving = {os.path.normcase(os.path.abspath(p)) for p in paths}
    for path in paths:
        try:
            name = new_replay_name(path, template, me)
        except Exception as e:  # noqa: BLE001 – defekte Datei: überspringen, Grund anzeigen
            plan.append((path, None, str(e)))
            continue
        folder = os.path.dirname(path)
        stem, n = name[:-4], 1
        target = os.path.join(folder, name)
        while True:
            key = os.path.normcase(os.path.abspath(target))
            same = key == os.path.normcase(os.path.abspath(path))
            if same or (key not in taken and (not os.path.exists(target) or key in moving)):
                break
            n += 1
            target = os.path.join(folder, "%s (%d).w3g" % (stem, n))
        taken.add(os.path.normcase(os.path.abspath(target)))
        plan.append((path, target, ""))
    return plan


def apply_renames(plan):
    """Benennt in zwei Schritten um (über Zwischennamen), damit sich Dateien nicht gegenseitig blockieren."""
    done, errors, temp = [], [], []
    for old, new, _err in plan:
        if not new or os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
            continue
        tmp = old + ".umbenennen.tmp"
        try:
            os.rename(old, tmp)
            temp.append((old, tmp, new))
        except OSError as e:
            errors.append("%s: %s" % (os.path.basename(old), e.strerror or e))
    for old, tmp, new in temp:
        try:
            if os.path.exists(new):
                raise OSError(17, "Target already exists")
            os.rename(tmp, new)
            done.append((old, new))
        except OSError as e:
            os.rename(tmp, old)
            errors.append("%s: %s" % (os.path.basename(old), e.strerror or e))
    return done, errors


def _settings_file():
    return _data_file("Settings")


_SETTINGS_LAST = {}


def load_settings():
    """Einstellungen lesen. Klappt das kurzzeitig nicht (Datei gerade gesperrt o. Ä.), gilt der zuletzt
    gelesene Stand – sonst könnte ein späteres Speichern alle Einstellungen überschreiben."""
    global _SETTINGS_LAST
    path = _settings_file()
    with _FILE_LOCK:
        for _attempt in range(3):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    _SETTINGS_LAST = data
                    return dict(data)
                break
            except FileNotFoundError:
                return dict(_SETTINGS_LAST)
            except (OSError, ValueError):
                import time
                time.sleep(0.03)
        return dict(_SETTINGS_LAST)


def save_settings(data):
    global _SETTINGS_LAST
    with _FILE_LOCK:
        try:
            write_json_atomic(_settings_file(), data, ensure_ascii=False, indent=2)
            _SETTINGS_LAST = dict(data)
        except OSError as e:
            log_error("Settings could not be saved: %s" % e)


# ---------------------------------------------------------------------------
# Statistik über viele Replays
# ---------------------------------------------------------------------------
STATS_VERSION = 16


def _stats_cache_file():
    return _data_file("StatsCache")


def key_label(content):
    """Kurze Beschreibung einer Kontrollgruppe für die Statistik."""
    codes = [c for c in content if c != UNKNOWN]
    if not codes:
        return "Unknown"
    heroes = [c for c in codes if is_hero(c)]
    units = [c for c in codes if category(c) == "Units"]
    buildings = [c for c in codes if category(c) in ("Buildings", "Upgrades")]
    if heroes:
        return "Heroes + army" if units else "Heroes"
    if buildings and not units:
        if all(c in MAIN_HALLS or c in UPGRADES and c[0] in "hoeu" and c not in
               ("hgtw", "hctw", "hatw", "uzg1", "uzg2") for c in buildings):
            return "Main building"
        return ", ".join(sorted({display_name(c) for c in buildings}))[:60]
    if units and all(c in WORKERS or c == "hmil" for c in units):
        return "Workers"
    top = sorted(units, key=lambda c: -content[c])[:2]
    return ", ".join(display_name(c) for c in top) if top else "Mixed"


def key_icon(content):
    """Ein typischer Code für das Icon einer Kontrollgruppe (passend zu key_label)."""
    codes = [c for c in content if c != UNKNOWN]
    if not codes:
        return None
    by_n = lambda cs: max(cs, key=lambda c: content[c])
    heroes = [c for c in codes if is_hero(c)]
    if heroes:
        return by_n(heroes)
    units = [c for c in codes if category(c) == "Units"]
    buildings = [c for c in codes if category(c) in ("Buildings", "Upgrades")]
    if buildings and not units:
        halls = [c for c in buildings if c in MAIN_HALLS or c in UPGRADES]
        return by_n(halls) if halls and key_label(content) == "Main building" else by_n(buildings)
    return by_n(units) if units else codes[0]


def replay_summary(path):
    rep = Replay(path)
    res = rep.results()
    players = []
    for pl in rep.active_players():
        keys, presses, key_icons = {}, {}, {}
        for g in rep.summary(pl):
            if g["assigned"]:
                keys[g["key"]] = key_label(g["final"])
                key_icons[g["key"]] = key_icon(g["final"])
            if g["pressed"]:
                presses[g["key"]] = g["pressed"]
        tm = {}
        heroes = []
        for t, kind, code, label in rep.key_timings(pl):
            if kind == "hero":
                heroes.append(code)
                tm.setdefault("hero%d" % len(heroes), t)
            elif kind == "tier":
                tm.setdefault("tier2" if code in ("hkee", "ostr", "unp1", "etoa") else "tier3", t)
            else:
                tm.setdefault(kind, t)
        ov = rep.overview(pl)
        players.append({"name": pl.name, "team": pl.team, "race": rep.race_of(pl).split(" (")[0],
                        "random": "Random" in rep.race_of(pl),
                        "resigned": pl.pid in getattr(rep, "_resigned", ()),
                        "apm": rep.apm(pl), "result": res.get(pl.pid), "keys": keys, "presses": presses,
                        "key_icons": key_icons,
                        "heroes": heroes, "timings": tm, "combat": ov["combat"],
                        "combat_supply": ov["combat_supply"], "workers": ov["workers_ordered"],
                        "left": pl.leave[1] if pl.leave else None})
    teams = collections.Counter(p["team"] for p in players)
    names = {pl.pid: pl.name for pl in rep.players.values()}
    chat = [(t, names.get(pid, "?"), mode, text) for t, pid, mode, text in rep.chat][:400]
    return {"date": replay_datetime(path).isoformat(timespec="minutes"), "map": rep.map_name,
            "mode": game_mode(list(teams.values())), "length": rep.length_ms, "players": players,
            "seed": rep.seed, "chat": chat}


_SUMMARY_LOCK = threading.Lock()
_SUMMARY_MEM = {"files": None}


def _summary_cache():
    """Zwischenspeicher einmal von der Platte lesen und danach im Speicher halten (unter _SUMMARY_LOCK)."""
    if _SUMMARY_MEM["files"] is None:
        try:
            with open(_stats_cache_file(), encoding="utf-8") as f:
                cache = json.load(f)
            ok = cache.get("version") == STATS_VERSION
            _SUMMARY_MEM["files"] = cache.get("files", {}) if ok else {}
        except (OSError, ValueError):
            _SUMMARY_MEM["files"] = {}
    return _SUMMARY_MEM["files"]


def collect_summaries(paths, progress=None, background=False):
    """Liest Zusammenfassungen; bereits gelesene Replays kommen aus dem Cache. Thread-sicher: die Sperre gilt
    nur kurz je Datei, das Einlesen selbst läuft ohne Sperre (Statistik und Hintergrund blockieren sich nicht)."""
    out, changed = [], 0
    for i, path in enumerate(paths):
        try:
            st = os.stat(path)
        except OSError:
            continue
        key = os.path.normcase(os.path.abspath(path))
        stamp = [st.st_size, int(st.st_mtime)]
        with _SUMMARY_LOCK:
            entry = _summary_cache().get(key)
        if not entry or entry.get("stamp") != stamp:
            try:
                entry = {"stamp": stamp, "data": replay_summary(path)}
            except Exception as e:  # noqa: BLE001 – defekte Replays überspringen
                entry = {"stamp": stamp, "data": None, "error": str(e)}
            if background:
                time.sleep(0.01)                     # Fenster bleibt flüssig, während im Hintergrund gelesen wird
            with _SUMMARY_LOCK:
                _summary_cache()[key] = entry
            changed += 1
            if changed % 100 == 0:                  # zwischendurch sichern (große Ordner)
                _save_summary_cache()
        if entry.get("data"):
            out.append(dict(entry["data"], path=path))
        if progress and (i % 5 == 0 or i == len(paths) - 1):
            progress(i + 1, len(paths))
    if changed:
        _save_summary_cache()
    return out


def _save_summary_cache():
    with _SUMMARY_LOCK:
        files = dict(_summary_cache())
        try:
            write_json_atomic(_stats_cache_file(), {"version": STATS_VERSION, "files": files})
        except (OSError, TypeError, ValueError):
            pass


def guess_me(summaries):
    """Der Spieler, der in den meisten Replays vorkommt, ist sehr wahrscheinlich der Besitzer."""
    c = collections.Counter(p["name"] for s in summaries for p in s["players"])
    return c.most_common(1)[0][0] if c else ""


def _is_me(name, me):
    me = me.strip().lower()
    return bool(me) and (name.lower() == me or name.split("#")[0].lower() == me)


def apply_manual_results(summaries, me):
    """Von Hand eingetragene Ergebnisse (nur für Spiele ohne erkanntes Ergebnis) einrechnen.
    Gilt für das eigene Team; das andere Team bekommt das Gegenteil. Der Cache bleibt unverändert."""
    if not load_notes():
        return list(summaries)
    out = []
    for s in summaries:
        manual = note_of(s["path"], cached=True).get("result") if s.get("path") else None
        mine = next((p for p in s["players"] if _is_me(p["name"], me)), None) if manual else None
        if manual in (RESULT_WIN, RESULT_LOSS) and mine and (not mine.get("result") or mine.get("resigned")):
            other = RESULT_LOSS if manual == RESULT_WIN else RESULT_WIN
            s = dict(s, manual=True, players=[
                dict(p, result=manual if p is mine else p.get("result") if p.get("result") and not p.get("resigned")
                     else (manual if p["team"] == mine["team"] else other), resigned=False)
                for p in s["players"]])
        out.append(s)
    return out


def compute_stats(summaries, me, mode=None, mate=None):
    """mate: nur Spiele, in denen dieser Spieler im eigenen Team war."""
    games = []
    for s in sorted(summaries, key=lambda s: s["date"]):
        mine = next((p for p in s["players"] if _is_me(p["name"], me)), None)
        if not mine or (mode and s["mode"] != mode):
            continue
        if mate and not any(p["team"] == mine["team"] and p is not mine and
                            p["name"].split("#")[0].lower() == mate.lower() for p in s["players"]):
            continue
        games.append((s, mine))
    st = {"games": len(games), "list": games, "win": 0, "loss": 0, "open": 0, "apm": [],
          "by_mode": collections.defaultdict(lambda: [0, 0, 0]), "by_map": collections.defaultdict(lambda: [0, 0, 0]),
          "by_matchup": collections.defaultdict(lambda: [0, 0, 0]),
          "mates": collections.defaultdict(lambda: [0, 0, 0]), "foes": collections.defaultdict(lambda: [0, 0, 0]),
          "keys": collections.defaultdict(collections.Counter), "presses": collections.defaultdict(list),
          "key_icons": collections.defaultdict(lambda: collections.defaultdict(collections.Counter)),
          "by_length": collections.defaultdict(lambda: [0, 0, 0]),
          "first_hero": collections.defaultdict(lambda: [0, 0, 0]),
          "combo": collections.defaultdict(lambda: [0, 0, 0]),
          "hero_vs": collections.defaultdict(lambda: [0, 0, 0]),
          "map_race": collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0])),
          "results": [],
          "mates_race": collections.defaultdict(collections.Counter),
          "foes_race": collections.defaultdict(collections.Counter)}

    def rt(p):                          # Rasse, bei Random mit Kennzeichen (für Random-Symbole mit „?“)
        return p["race"] + (" (Random)" if p.get("random") and p["race"] != "Random" else "")

    def add(table, key, won, lost):
        table[key][0] += 1
        if won:
            table[key][1] += 1
        elif lost:
            table[key][2] += 1
    for s, mine in games:
        won = mine["result"] == RESULT_WIN
        lost = mine["result"] == RESULT_LOSS
        if mine["result"] == RESULT_WIN:
            st["win"] += 1
        elif mine["result"] == RESULT_LOSS:
            st["loss"] += 1
        else:
            st["open"] += 1
        st["apm"].append((s["date"], mine["apm"], won, mine["result"]))
        foes = [p for p in s["players"] if p["team"] != mine["team"]]
        mates = [p for p in s["players"] if p["team"] == mine["team"] and p is not mine]
        add(st["by_mode"], s["mode"], won, lost)
        add(st["by_map"], s["map"] or "?", won, lost)
        add(st["by_matchup"], "%s vs %s" % (rt(mine), "+".join(sorted(rt(p) for p in foes)) or "?"), won, lost)
        for p in mates:
            add(st["mates"], p["name"].split("#")[0], won, lost)
            st["mates_race"][p["name"].split("#")[0]][rt(p)] += 1
        for p in foes:
            add(st["foes"], p["name"].split("#")[0], won, lost)
            st["foes_race"][p["name"].split("#")[0]][rt(p)] += 1
        for k in "1234567890":
            if k in mine["keys"]:
                st["keys"][k][mine["keys"][k]] += 1
                ic = (mine.get("key_icons") or {}).get(k)
                if ic:
                    st["key_icons"][k][mine["keys"][k]][ic] += 1
            st["presses"][k].append(mine["presses"].get(k, 0))
        add(st["by_length"], length_bucket(s.get("length") or 0), won, lost)
        heroes = mine.get("heroes") or []
        foe_races = "+".join(sorted(rt(p) for p in foes)) or "?"
        if heroes:
            add(st["first_hero"], heroes[0], won, lost)
            add(st["combo"], " + ".join(heroes), won, lost)
            add(st["hero_vs"], "%s|%s" % (heroes[0], foe_races), won, lost)
        mr = st["map_race"][s["map"] or "?"]
        for r_ in {p["race"] for p in foes} or {"?"}:
            add(mr, r_, won, lost)
        st["results"].append((s["date"], mine["result"], s.get("length") or 0))
    return st


LENGTH_BUCKETS = ((10, "under 10 min"), (15, "10–15 min"), (20, "15–20 min"), (30, "20–30 min"), (10 ** 6, "30+ min"))


def length_bucket(ms):
    m = ms / 60000
    return next(label for limit, label in LENGTH_BUCKETS if m < limit)


def sessions(results, gap_h=2):
    """Spiele in Sitzungen gruppieren (Pause > gap_h Stunden = neue Sitzung). results: (datum, ergebnis, ms)."""
    out = []
    last = None
    for date, res, ms in sorted(results):
        try:
            d = datetime.datetime.fromisoformat(date)
        except ValueError:
            continue
        if last is None or (d - last).total_seconds() > gap_h * 3600:
            out.append({"start": d, "end": d, "games": 0, "win": 0, "loss": 0, "ms": 0})
        cur = out[-1]
        cur["end"] = d
        cur["games"] += 1
        cur["ms"] += ms
        cur["win"] += res == RESULT_WIN
        cur["loss"] += res == RESULT_LOSS
        last = d + datetime.timedelta(milliseconds=ms)
    return out


NEUTRAL_RACES = ("Human", "Orc", "Undead", "Night Elf")


def saved_folders(cfg=None):
    """Gespeicherte Replay-Ordner -> [{"name", "pfad", "neutral"}]."""
    lst = (cfg if cfg is not None else load_settings()).get("ordner_liste") or []
    return [f for f in lst if isinstance(f, dict) and f.get("pfad")]


def saved_folder_of(path, cfg=None):
    """Eintrag des gespeicherten Ordners für path (oder None)."""
    key = os.path.normcase(os.path.normpath(path or ""))
    for f in saved_folders(cfg):
        if os.path.normcase(os.path.normpath(f["pfad"])) == key:
            return f
    return None


def neutral_teams(s):
    """Spieler eines Spiels nach Teams -> [[spieler team 1], [spieler team 2], …] (Team-Nummer aufsteigend)."""
    teams = collections.OrderedDict()
    for p in sorted(s["players"], key=lambda p: p["team"]):
        teams.setdefault(p["team"], []).append(p)
    return list(teams.values())


def neutral_winner(s):
    """Index des Siegerteams (in neutral_teams) oder None, wenn kein Ergebnis erkannt wurde."""
    for i, team in enumerate(neutral_teams(s)):
        if any(p.get("result") == RESULT_WIN for p in team):
            return i
    return None


def compute_neutral(summaries, mode=None):
    """Statistik ohne „eigenen“ Spieler (z. B. für Pro-Replays): alle Spieler werden gleich behandelt."""
    games = [s for s in sorted(summaries, key=lambda s: s["date"]) if not mode or s["mode"] == mode]
    players, heroes, maps = {}, {}, {}
    matrix = collections.defaultdict(lambda: [0, 0, 0])       # (rasse, gegnerrasse) -> [spiele, siege, niederl.]
    for s in games:
        m = maps.setdefault(s["map"] or "?", {"n": 0, "ms": 0, "race": collections.defaultdict(lambda: [0, 0, 0])})
        m["n"] += 1
        m["ms"] += s.get("length") or 0
        for p in s["players"]:
            won, lost = p.get("result") == RESULT_WIN, p.get("result") == RESULT_LOSS
            d = players.setdefault(p["name"], {"n": 0, "w": 0, "l": 0, "races": collections.Counter(), "apm": [],
                                               "first": collections.Counter(), "last": ""})
            d["n"] += 1
            d["w"] += won
            d["l"] += lost
            d["races"][p["race"]] += 1
            if p.get("apm"):
                d["apm"].append(p["apm"])
            hs = list(dict.fromkeys(p.get("heroes") or []))
            if hs:
                d["first"][hs[0]] += 1
            d["last"] = max(d["last"], s["date"])
            mr = m["race"][p["race"]]
            mr[0] += 1
            mr[1] += won
            mr[2] += lost
            for i, h in enumerate(hs):
                hd = heroes.setdefault(h, {"n": 0, "w": 0, "l": 0, "first": 0, "races": collections.Counter()})
                hd["n"] += 1
                hd["w"] += won
                hd["l"] += lost
                hd["first"] += i == 0
                hd["races"][p["race"]] += 1
            for o in s["players"]:
                if o["team"] != p["team"]:
                    c = matrix[(p["race"], o["race"])]
                    c[0] += 1
                    c[1] += won
                    c[2] += lost
    return {"games": games, "players": players, "heroes": heroes, "maps": maps, "matrix": dict(matrix)}


def neutral_pair(games, a, b):
    """Spiele, in denen a und b beide mitspielen -> (gegeneinander, zusammen); je Eintrag (spiel, a, b)."""
    vs, together = [], []
    for s in games:
        pa = next((p for p in s["players"] if p["name"] == a), None)
        pb = next((p for p in s["players"] if p["name"] == b), None)
        if pa and pb and pa is not pb:
            (together if pa["team"] == pb["team"] else vs).append((s, pa, pb))
    return vs, together


def neutral_relations(games, a):
    """Gegner und Mitspieler von a -> ({name: (spiele, siege a, niederlagen a)}, {…})."""
    foes, mates = collections.defaultdict(lambda: [0, 0, 0]), collections.defaultdict(lambda: [0, 0, 0])
    for s in games:
        pa = next((p for p in s["players"] if p["name"] == a), None)
        if not pa:
            continue
        for p in s["players"]:
            if p is pa:
                continue
            c = (mates if p["team"] == pa["team"] else foes)[p["name"]]
            c[0] += 1
            c[1] += pa.get("result") == RESULT_WIN
            c[2] += pa.get("result") == RESULT_LOSS
    return ({k: tuple(v) for k, v in foes.items()}, {k: tuple(v) for k, v in mates.items()})


def streaks(results):
    """(aktuelle Serie als (+n Siege / -n Niederlagen), längste Siegesserie, längste Niederlagenserie)."""
    cur = best_w = best_l = 0
    for _d, res, _ms in sorted(results):
        if res == RESULT_WIN:
            cur = cur + 1 if cur > 0 else 1
        elif res == RESULT_LOSS:
            cur = cur - 1 if cur < 0 else -1
        else:
            continue
        best_w, best_l = max(best_w, cur), max(best_l, -cur)
    return cur, best_w, best_l


# Ausblendbare Schaltflächen je Bereich: (Schlüssel in den Settings, Symbol, Name). „Settings“ und „Choose folder“
# fehlen absichtlich – die beiden bleiben immer sichtbar.
HIDEABLE_BTNS = (
    ("Top bar", (("statistics", "📊", "Statistics"), ("wc3shot", "📷", "WC3 screenshot"),
                 ("openreplay", "📂", "Open replay"), ("searchchats", "🔍", "Search chats"))),
    ("Replay list", (("refresh", "⟳", "Refresh"), ("favfilter", "☆", "Favorites filter"),
                     ("tagfilter", "🏷", "Tag filter"), ("savedfolders", "📌", "Saved folders"),
                     ("addfolder", "＋", "Add folder"), ("listwatch", "▶", "Watch in WC3"),
                     ("rename", "✎", "Rename"), ("delete", "🗑", "Delete"))),
    ("Overview", (("fav", "☆", "Favorite"), ("tags", "🏷", "Tags & note"), ("chat", "💬", "In-game chat"),
                  ("copy", "📋", "Copy as image"), ("save", "💾", "Save image"), ("watch", "▶", "Watch in WC3"),
                  ("extended", "☰", "Extended mode"), ("estimates", "≈", "Show estimates"),
                  ("chartstop", "⇅", "Charts on top"))))
STATS_TABS = ("Teammates & opponents", "Games", "Nemesis", "Win rates", "Heroes", "Maps × races", "Sessions",
              "Progress", "APM history", "Typical hotkeys")
UPG_ROW = "Gold & lumber for upgrades"          # Ausbauten (Tier, Türme) + Forschungen
AVG_ROWS = {"APM": "apm", "Tier 2 started": "tier2", "Tier 3 started": "tier3", "First expansion": "expo",
            "Combat units ordered (total supply)": "combat", "Workers ordered": "workers"}
def my_averages(summaries, me, mode=None):
    """Durchschnitt der eigenen Werte (für den Vergleich in der Übersicht)."""
    vals = collections.defaultdict(list)
    for s in summaries:
        if mode and s["mode"] != mode:
            continue
        mine = next((p for p in s["players"] if _is_me(p["name"], me)), None)
        if not mine:
            continue
        vals["apm"].append(mine["apm"])
        for k in ("combat", "workers"):
            if mine.get(k) is not None:
                vals[k].append(mine[k])
        for k, v in (mine.get("timings") or {}).items():
            vals[k].append(v)
    return {k: (sum(v) / len(v), len(v)) for k, v in vals.items() if v}


def opponent_profile(summaries, me, name):
    """Alle Spiele gegen (oder mit) einem Spieler: Liste + Bilanz + seine Rassen/Helden/Timings."""
    key = name.split("#")[0].lower()
    games = []
    for s in sorted(summaries, key=lambda s: s["date"]):
        mine = next((p for p in s["players"] if _is_me(p["name"], me)), None)
        other = next((p for p in s["players"] if p["name"].split("#")[0].lower() == key), None)
        if not mine or not other or other is mine:
            continue
        games.append((s, mine, other, other["team"] == mine["team"]))
    races = collections.Counter(o["race"] for _s, _m, o, _t in games)
    heroes = collections.Counter(h for _s, _m, o, _t in games for h in (o.get("heroes") or [])[:1])
    tm = collections.defaultdict(list)
    for _s, _m, o, _t in games:
        for k, v in (o.get("timings") or {}).items():
            tm[k].append(v)
    return {"games": games, "races": races, "first_heroes": heroes,
            "timings": {k: sum(v) / len(v) for k, v in tm.items()},
            "apm": [o["apm"] for _s, _m, o, _t in games]}


def find_duplicates(summaries):
    """Gruppen von Replays desselben Spiels (gleicher Zufallswert, gleiche Karte und Spieler)."""
    groups = collections.defaultdict(list)
    for s in summaries:
        if s.get("seed") is None:
            continue
        key = (s["seed"], s["map"], tuple(sorted(p["name"].lower() for p in s["players"])))
        groups[key].append(s)
    return [g for g in groups.values() if len(g) > 1]


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------
_WC3_DATA = []


def wc3_data_dirs():
    """„Dokumente\\Warcraft III“ – dort legt WC3 Replays ab, egal wo das Spiel installiert ist. Windows wird nach dem
    echten Ort gefragt (Dokumente liegen oft in OneDrive oder auf D:), dazu kommt der übliche Pfad im Profil."""
    if not _WC3_DATA:
        docs = []
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:   # CSIDL_PERSONAL
                docs.append(buf.value)
        except (AttributeError, OSError):
            pass
        docs.append(os.path.join(os.path.expanduser("~"), "Documents"))
        for d in docs:
            d = os.path.join(d, "Warcraft III")
            if os.path.normcase(d) not in [os.path.normcase(x) for x in _WC3_DATA]:
                _WC3_DATA.append(d)
    return list(_WC3_DATA)


def replay_dirs():
    """Alle „BattleNet\\<Konto>\\Replays“-Ordner. Wird jedes Mal neu gelesen, damit neue Konten sofort zählen."""
    out = []
    for data in wc3_data_dirs():
        base = os.path.join(data, "BattleNet")
        try:
            out += [os.path.join(base, acc, "Replays") for acc in os.listdir(base)]
        except OSError:
            pass
    return out


def default_replay_dir():
    found = [d for d in replay_dirs() if os.path.isdir(d)]
    if found:
        return max(found, key=os.path.getmtime)
    for data in wc3_data_dirs():
        if os.path.isdir(os.path.join(data, "Replay")):
            return os.path.join(data, "Replay")
    return os.path.expanduser("~")


# ---------------------------------------------------------------------------
# Programm-Icon (eigener Entwurf: goldene Taste „1“ mit Play-Symbol)
# ---------------------------------------------------------------------------
APP_ICON_PNG_256 = (
    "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"
)
APP_ICON_PNG_64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAMIUlEQVR42u2bf4xc11XHP+fe997M7M7O7O/1erO2Yzux29Li2ApN"
    "iNrEoVDTVqlSUVqJhFJVUBBNCgJCi0RFoRL5I5FIkEBUgQiqBhpqCJaaNjWhSUhKTCUnQNPYSeo49nq93h9e76/59d69hz/ezPpH"
    "Zncda71ep77S04z05s1953vPr3vu98DSw9avy22c13vLEvcE8ADFdes6wpp/D55rQHpBVxko4kHGVNyrGav/Ozw8PFG/YQCtX+cN"
    "gAUcQHf/4Pvw+hsIvyBIr4is6mVXVVR1QoQnvfdfnRgdfvJcmZYCwAKur6+v1xHeLyJ3IIJ6BdQ3NGIVDwMYMQZSMHY76393cnj4"
    "aDMQpJnwXWuuul7gUSNmg/fe19XHLGEyq0oR6gslYoxR70cQPjk+MvT0uSDIOcj57v7+HXj7HyJSUNUECLi8RyIigapWED44PjL0"
    "zJkgyBnC09/f3xl7u19EBt8mwjeGExGrquM+0OtOHjt2rOHggzM0wdW8edAYM6jeLyq8CBiR9Cm91M4//fBe0YXfxapqIsZ0S+z/"
    "Bvhw40lpqENH79obA2O/r6pusfhpjVCNPaWKn59fL6HsjfjWkjFkI4PzuoQmGIv4XWPHh54AgvlVNiJ3IZLGkQVWHYXJmYQN/Rlu"
    "3l5k67oc2YxBtX5/RcNdOme15nn1aJmnXpjmx0MVCq22LsaCzlG94/PAE4AKQEfHxqKNqq+DdNR/JOcK7z3UEs9v3b6Gz9zWR19n"
    "VH+RSxsVRQwiMHYq5h8eH+XBR49jRLC2KQgKiKqWjQYbx8beGAkAbKa2TTAdmkpjmj1WS5T77trAHbt6mJxxnJyqAYqxIWIuTVKo"
    "3uF9FVTIhpYv3DnAtYM57rr/EKqykNU4Y2zOe/8zwJ7UBLxuEWu0GQDWCpPTCb/ziX7u3NXD8YkYa5QokyHb2oUNc4iYS5T1eVxc"
    "oTI3QRJXOD7h+djOTg4NV/jKw0N0tAXNfIKm5qxbgT31N5feZklOw8bW92f4zG19nJxxWKOEUY58+yBhtnDJhG+of5jJk+8YJMy0"
    "EBhlfMrxq7/Yw9YNOcpVv6BvEqO9nLHaTX9mjFCqeG7ZXmRNV0gt9hhjyLX1IcaiPlkFub9DxNDS1oexliTxdBRCPnB9O+WqxxhZ"
    "yBsKTe29ibfduj6b2pR6gqgFG2RIo+VqyIwFVYexEUGUB/V4D1vWZTFm6RhtlsqoRSCXOf0zG2RW6ZZAsEE0/+K5yJxXaA7ON+ae"
    "Xwmh+bN+seRE0uRqWdPCt5CcBRc7WQkCIZ+LUPQs6NJkQ/CqzMzFl0xvgotZmMhmLAcPT/Pg118mDM3ZyyKQJEpXMeKeT/8UYWjx"
    "Xlc8owwu5uqHgWF0osLf7X6FKBuelTWKGGrVhPUDeX7vU+8ikreZBpxpAh3tWbIZm5ar5gEQqjVLe1t0SV1nsBKbllrs6vFYadQU"
    "RcA5XWr3tiL1s4s7gQi5bEBLNiAKV191/aJpQJpFJrxrcztPP7yLYj7i288Ocfe9/02hNcTr2xyAhvpnIsO6/lbybRHd7ZmFyg1v"
    "XxNQhWrN4WqOOFFWYw19BXZtUr/4yQSAVX6KcgWAKwBcAeAKAFcA+Ekdl+XhpyrzO8v0gE+50KLSZQWAc2nBJAoNYRhgUw4EifPE"
    "SXr/re4xLgsAnFesETqKEc4pI2Nljo2WmJ6tEVhDT2eGwf4incUIraUHpOe75QhW9iAj3SUaI6D170vkx84pba0hlZrjnx5/nUf3"
    "HmbfyxOcmKzgYw8CuVzA5oECP3ddO7fd1Mr7rytirZwXCMFKHmUnTimVEgJr8PVNUqmaLCp8RyHi+y+O8oUH9vPs/hGymYAda4p8"
    "ZEsn3bmQmlOOzFZ4YXSav3jkEH/9WMA9nxxg3ZoM1iwNQrBSwjuvFPMR29/ZRb4lrQfEsWNNT45mzDPnlM5ihke+dYhf/8p/UYs9"
    "n92xnk9c3cvGfI6MMafJEapMxQn7xqb5q5eG+LO/P8Km/hZacwa/BAIrAoAxwlw54We39fDUw7vedN97Pasi7JzSXojYvfcwv/al"
    "Z1lTzHL/zmu4ua+dslcqTiklZ5fSAxE+uLaT9/W1c9//HeFvDwzTkQ1RdPX4gEb4Wmx4VVqyloOHp/jcn++jszXiofe/g59uzzNe"
    "TZAkRlyCbWlt/OH8OcNkLSEQ4cvXXY0V4aGDw7RHAW6ROc2FHElfbJDCyHLvQz9kZLzEn1y/kW0decZrCTap0fvxT1G44Wbc9BRa"
    "qyHWzp8IBZLa/GQt4Z53r+PG3gKzsVvU0ZrzIyLovBt3cblBwVt24b0qrdmAHx6cZPf33mDnph4+NNDFyWpMaA0ax+Suvoa1n/sj"
    "Bj7/x4R9/STTp0D9PElDJP0fI8Jd7xys5woXqgF1GU9N1xAUEUMSl6lVZuoTLm+Jy3vIZCz//vwwczM1Pr6xl9DI6VlE8JUyqFK4"
    "8RY2/Olf0vPLn0ZsgJudBmPAGKwIs7Fje1eebV1tlJxfUAvMUvporXBkaIpanJINRITy7ChxdRYxQZ2jszyXMQbvYd9LE+RzIe/p"
    "yFM59+WNSYFIYkw2R/ftd7D+yw9QuOlWfLmEL5fqPkHJWsv13QVi5xfU12BxlYQotBw/Mcsrh06yeVMPpVKMtZ7S1DHCTIEwk18+"
    "jpDC7GyVN0Zm6GvN0JkJSBZQXzG2zgX2RP1Xsfa3v0jhpluZ2PMNqkcOzYOwvjW7qA8IluThKSCGp597g2J7K71dLZTKcUqfKZ+i"
    "Vp5aXo6cwly5Qi60805NFkktRSzqHGKE/Lb3khlYz9F7v4ibGEMlpCVIeQJ6oWFQVZmqGOZKMd/cc4APfWAj6weL6bm/a0RZXbYI"
    "EAVCoSVgeDym5pWMEdxCINTDoFiLJjGT39nNye/8C640B0GAqDIdO/wiIAaL8QlUIbBweEy4YZMlLtX45387wJZrutiyqZP29iyB"
    "Nct22OEVCq2Wga6IFw/MMVqpsTGfI0nOsWFV1DskCEGE2Rf3Mb77a5RfexmTa0FsAN4jCD+eKTVNhhpKEaTS+3Ew2oxVGFqYLMH/"
    "HBFuulaYLcNLB8b40cExMlGQ5tvLmAPkIqBkKCvsG53iHYVW5nDz3lq9BxFMEFIbPsLY7q8xs+8ZxBiCQnt6vx4GZ5KE50enyRjz"
    "JhAExk9rgMgrmjILTbNVyQTwg9cNXXlla79SiQOcpvm9c7q8JH8Pa9uVYk549NAYv7Shl6DhY1SxLXm0VmP8sUeY3LsHX5rBtLal"
    "t13aBpCo0hEFPH50gh+dmqMtDM7cE4gqOJWDUCdFhx3FKev0N0FyTamy9c/XRlN8egpKNoTQpCayXFdkwQi0t4B3hueO1GiLDDv7"
    "O5mOE6wxmDBk/LGvM/3sXkwYYTK5FLW6gE6VrDHMxo4/+MFrzMSO4LSW1hs/fFUT+cNyeXpmni3e3XfVN8WYj6n3rplzbDCzqwl0"
    "55Wre5SuvBKY5WeLG4FKLDz3qqEcK/e9dzO3r+9hvBrjymVsYLHZ3PyKN8zHqdISpCH57udfYe+xkxTP3gs4ETGq+uT4iaGfr09V"
    "B2DNVTcL8tRSdHkRSFx6iVwEvrycpudlAkh8mtr+/rvXcefmNYTWUkocifPzdm1EiIyhJTAcminzpf2v858jp84VPu0eMSbwTj86"
    "MXp0DxDImb1C3X0Dj4mxH12yYaIOhK4EJb6O72zsuKG3yK9s6mNHdxsdUTifJpcTx9G5Kk8cm+AfD51gvBJTCJsILyZQ7783Pjp0"
    "a6NF6MyWGe0aHOyXqr4gRnqX0oSVboww9fzeo6xtybA+n6U9Coi9MlKucXi2zFQ1oTW0RMacK3zKp1WdES/bx8aOHmq0zMi5HWP1"
    "PsHvikh2tfUNNVLamvfUnE8THAErQsYaAkl5h9qsaQo8+I+Mjxz7drOmqbPb5voGbhGRb4iY3rpTZDW1zUmDczAfPt9UDm+0zSHG"
    "WPX+FOgd4yeOfWuxtrmzQCj29W0ICR8QMbedUQhxq6BN6nzwsQ0av6r/rib+7omJ4YN1bU54S62zfQMfRuSzquw0YvKrvHO23hTk"
    "SyDPeNWvnhwd+te32jp7bq3AA3R1Da4lYAei1wrapyp29SiDkDb3yijKq966/ZPHjx9p1gTOBbahX46HqOZ8otj/AzsJiZBU1vV3"
    "AAAAAElFTkSuQmCC"
)
APP_ICON_ICO = (
    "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"
)


def app_icon_file():
    """Legt WC3-Replaytool.ico neben dem Programm ab (für Titelleiste und Desktop-Verknüpfung)."""
    path = os.path.join(app_dir(), "WC3-Replaytool.ico")
    if not os.path.isfile(path):
        try:
            with open(path, "wb") as f:
                f.write(base64.b64decode(APP_ICON_ICO))
        except OSError:
            return None
    return path


APP_ID = "Hakan.WC3Replaytool"


def set_app_id():
    """Eigene Taskleisten-Gruppe (Windows). Muss VOR dem ersten Fenster passieren – sonst landet das Tool
    in der allgemeinen pythonw-Gruppe und teilt sich Symbol und Gruppe mit anderen Python-Programmen."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:  # noqa: BLE001
            pass


def apply_app_icon(root):
    import tkinter as tk
    if sys.platform.startswith("win"):
        ico = app_icon_file()
        if ico:
            try:
                root.iconbitmap(default=ico)
            except Exception:  # noqa: BLE001
                pass
    try:
        imgs = [tk.PhotoImage(data=APP_ICON_PNG_256), tk.PhotoImage(data=APP_ICON_PNG_64)]
        root.iconphoto(True, *imgs)
        root._app_icons = imgs              # Referenz halten
    except Exception:  # noqa: BLE001
        pass
    if sys.platform.startswith("win"):
        root.after(100, lambda: _set_taskbar_icon(root))


def _set_taskbar_icon(root):
    """Großes und kleines Fenster-Icon direkt aus der .ico setzen – das große zeigt die Taskleiste."""
    ico = app_icon_file()
    if not ico:
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.GetParent.restype = wintypes.HWND
        user32.GetParent.argtypes = [wintypes.HWND]
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
        for kind, metric in ((1, 11), (0, 49)):         # ICON_BIG / SM_CXICON, ICON_SMALL / SM_CXSMICON
            size = user32.GetSystemMetrics(metric)
            h = user32.LoadImageW(None, ico, IMAGE_ICON, size, size, LR_LOADFROMFILE)
            if h:
                user32.SendMessageW(hwnd, WM_SETICON, kind, h)
    except Exception as e:  # noqa: BLE001
        log_error("Taskbar icon: %s" % e)


_PS_APPID = r"""
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IWcrPropertyStore {
    int GetCount(out uint c);
    int GetAt(uint i, out WcrPropertyKey k);
    int GetValue(ref WcrPropertyKey k, out WcrPropVariant v);
    int SetValue(ref WcrPropertyKey k, ref WcrPropVariant v);
    int Commit();
}
[StructLayout(LayoutKind.Sequential, Pack = 4)]
public struct WcrPropertyKey { public Guid fmtid; public uint pid; }
[StructLayout(LayoutKind.Explicit, Size = 16)]
public struct WcrPropVariant { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }
public static class WcrAppId {
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SHGetPropertyStoreFromParsingName(string path, IntPtr pbc, int flags, ref Guid iid,
                                                        out IWcrPropertyStore store);
    public static void Set(string lnk, string id) {
        Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
        IWcrPropertyStore st;
        int hr = SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2, ref iid, out st);
        if (hr != 0) Marshal.ThrowExceptionForHR(hr);
        WcrPropertyKey k = new WcrPropertyKey();
        k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"); k.pid = 5;   // System.AppUserModel.ID
        WcrPropVariant v = new WcrPropVariant();
        v.vt = 31; v.p = Marshal.StringToCoTaskMemUni(id);                         // VT_LPWSTR
        hr = st.SetValue(ref k, ref v); if (hr != 0) Marshal.ThrowExceptionForHR(hr);
        hr = st.Commit(); if (hr != 0) Marshal.ThrowExceptionForHR(hr);
        Marshal.ReleaseComObject(st);
    }
}
'@
"""


def _desktop_lnk_ps():
    return "$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'WC3-Replaytool.lnk'\n"


def _run_powershell(script):
    """PowerShell-Skript (als temporäre .ps1) ausführen. Wirft bei Fehlern eine Ausnahme."""
    import subprocess
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".ps1", prefix="wc3rt_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig") as f:
            f.write(script)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path],
                           capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout or b"").decode("utf-8", "replace").strip()[-400:] or
                               "PowerShell error %d" % r.returncode)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "WC3-Replaytool"


def autostart_command(in_tray):
    """Befehlszeile für den Windows-Autostart (.exe direkt, sonst pythonw + Skript)."""
    if getattr(sys, "frozen", False):
        cmd = '"%s"' % os.path.abspath(sys.executable)
    else:
        exe = sys.executable
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        cmd = '"%s" "%s"' % (pyw if os.path.isfile(pyw) else exe, os.path.abspath(__file__))
    return cmd + (" --tray" if in_tray else "")


def autostart_get():
    """Aktueller Autostart-Eintrag (HKCU Run) oder None."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            return winreg.QueryValueEx(k, AUTOSTART_NAME)[0]
    except OSError:
        return None


def autostart_set(on, in_tray=False):
    """Autostart ein-/ausschalten (nur für den angemeldeten Benutzer, keine Adminrechte nötig). -> ok"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            if on:
                winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, autostart_command(in_tray))
            else:
                try:
                    winreg.DeleteValue(k, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as e:
        log_error("Autostart: %s" % e)
        return False


def create_desktop_shortcut():
    """Desktop-Verknüpfung mit eigenem Icon und eigener Taskleisten-Kennung (Windows). -> (ok, meldung)"""
    if not sys.platform.startswith("win"):
        return False, "Only possible on Windows."
    if getattr(sys, "frozen", False):                 # als .exe gestartet: Verknüpfung direkt auf die .exe
        exe = os.path.abspath(sys.executable)
        script = exe
        args = ""
    else:
        script = os.path.abspath(__file__)
        exe = sys.executable
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(pyw):
            exe = pyw
        args = '"' + script + '"'
    ico = app_icon_file() or ""

    def q(x):
        return x.replace("'", "''")
    ps = (_desktop_lnk_ps() +
          "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)\n"
          "$s.TargetPath = '" + q(exe) + "'\n$s.Arguments = '" + q(args) + "'\n"
          "$s.WorkingDirectory = '" + q(os.path.dirname(script)) + "'\n$s.IconLocation = '" + q(ico) + "'\n"
          "$s.Save()\n")
    try:
        _run_powershell(ps)
    except Exception as e:  # noqa: BLE001
        return False, "Shortcut could not be created: " + str(e)
    if set_shortcut_app_id():
        return True, "The “WC3-Replaytool” shortcut is now on your desktop."
    return True, ("The “WC3-Replaytool” shortcut is now on your desktop (the taskbar ID "
                  "could not be set – see the error log).")


def set_shortcut_app_id():
    """Gibt der Desktop-Verknüpfung dieselbe Taskleisten-Kennung wie dem Programm. So gehören das laufende
    Fenster und eine angeheftete Verknüpfung zusammen, und andere Python-Programme bekommen nicht das Icon."""
    if not sys.platform.startswith("win"):
        return False
    try:
        _run_powershell(_PS_APPID + _desktop_lnk_ps() +
                        "if (Test-Path -LiteralPath $lnk) { [WcrAppId]::Set($lnk, '" + APP_ID + "') }\n")
        return True
    except Exception as e:  # noqa: BLE001
        log_error("Taskbar ID for shortcut: %s" % e)
        return False


def upgrade_shortcut_once():
    """Ältere Desktop-Verknüpfung einmalig mit der Taskleisten-Kennung versehen (im Hintergrund)."""
    if not sys.platform.startswith("win"):
        return
    cfg = load_settings()
    if cfg.get("verknuepfung_kennung") == APP_ID:
        return

    def work():
        if set_shortcut_app_id():
            c = load_settings()
            c["verknuepfung_kennung"] = APP_ID
            save_settings(c)
    import threading
    threading.Thread(target=work, daemon=True).start()


def enable_dpi_awareness():
    """Windows: DPI-Modus vor dem Erzeugen der Fenster festlegen.

    Python unter Windows meldet sich teils als „pro Monitor DPI-bewusst“. Tk 8.6 kann das aber nicht:
    Bei zwei Monitoren mit unterschiedlicher Skalierung zeichnet es dann Inhalte an falsche Stellen
    (leere Bereiche, Teile des Fensters auf dem anderen Monitor). Deshalb wird für die Fenster dieses
    Programms „systemweit DPI-bewusst“ erzwungen – Windows skaliert auf dem zweiten Monitor sauber mit."""
    if not sys.platform.startswith("win"):
        return
    import ctypes
    user32 = ctypes.windll.user32
    system_aware = ctypes.c_void_p(-2)                    # DPI_AWARENESS_CONTEXT_SYSTEM_AWARE
    for fn in ("SetThreadDpiAwarenessContext", "SetProcessDpiAwarenessContext"):
        try:
            f = getattr(user32, fn)
            f.restype = ctypes.c_void_p
            f.argtypes = [ctypes.c_void_p]
            if f(system_aware):
                return
        except Exception:  # noqa: BLE001 – ältere Windows-Versionen
            pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def virtual_screen(root):
    """(x, y, breite, höhe) des gesamten Desktops über alle Monitore."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            gm = ctypes.windll.user32.GetSystemMetrics
            x, y, w, h = gm(76), gm(77), gm(78), gm(79)        # SM_XVIRTUALSCREEN … SM_CYVIRTUALSCREEN
            if w > 0 and h > 0:
                return x, y, w, h
        except Exception:  # noqa: BLE001
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def restore_window(root):
    """Fenstergröße/-position und Maximiert-Zustand vom letzten Mal wiederherstellen."""
    try:
        _restore_window(root)
    except Exception:  # noqa: BLE001 – kaputte Einstellung darf den Start nie verhindern
        root.geometry("1240x900")


def _restore_window(root):
    cfg = load_settings()
    geo = cfg.get("fenster", "")
    # Tk schreibt Positionen links/oberhalb des Hauptmonitors als "+-1282" – beide Formen verstehen
    m = re.match(r"^(\d+)x(\d+)([+-])(-?\d+)([+-])(-?\d+)$", geo or "")
    vx, vy, vw, vh = virtual_screen(root)
    if m and m.group(3) == "+" and m.group(5) == "+":
        w, h, x, y = int(m.group(1)), int(m.group(2)), int(m.group(4)), int(m.group(6))
        w, h = min(max(w, 900), max(vw, 900)), min(max(h, 600), max(vh, 600))
        # Titelleiste muss sichtbar auf irgendeinem Monitor liegen, sonst (z. B. Monitor abgesteckt) nur die Größe
        if vx - 50 <= x <= vx + vw - 150 and vy - 50 <= y <= vy + vh - 80:
            root.geometry("%dx%d+%d+%d" % (w, h, x, y))      # "+-1282" = links vom Hauptmonitor
        else:
            root.geometry("%dx%d" % (w, h))
    else:
        root.geometry("1240x900")
    if cfg.get("fenster_maximiert"):
        try:
            root.state("zoomed")                 # Windows
        except Exception:  # noqa: BLE001
            try:
                root.attributes("-zoomed", True)  # Linux
            except Exception:  # noqa: BLE001
                pass


_INSTANCE = {"mutex": None}


def _show_signal_file():
    return os.path.join(app_dir(), "WC3-Replaytool_Show.json")


def claim_single_instance():
    """True, wenn dies die erste laufende Instanz ist (Windows: benannter Mutex). Sonst False."""
    if not sys.platform.startswith("win"):
        return True
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        h = k32.CreateMutexW(None, False, "Local\\WC3-Replaytool-single-instance")
        already = ctypes.get_last_error() == 183            # ERROR_ALREADY_EXISTS
        if already:
            if h:
                k32.CloseHandle(ctypes.c_void_p(h))
            return False
        _INSTANCE["mutex"] = h                              # Handle offen halten, solange das Tool läuft
        return True
    except Exception:  # noqa: BLE001 – im Zweifel normal starten
        return True


def signal_running_instance(path=None):
    """Der laufenden Instanz sagen: Fenster zeigen (und ggf. ein Replay öffnen)."""
    try:
        write_json_atomic(_show_signal_file(), {"path": os.path.abspath(path) if path else None,
                                                "time": time.time()})
    except Exception as e:  # noqa: BLE001
        log_error("Single instance signal: %s" % e)


def tray_available():
    try:
        import pystray  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 – optional
        return False


class TrayIcon:
    """Symbol im Infobereich (System Tray) über das optionale Paket pystray. Das Symbol läuft in einem eigenen
    Thread; seine Befehle landen in einer Warteschlange, die das Tk-Fenster abholt (Tk ist nicht threadsicher)."""

    def __init__(self, root, on_open, on_quit):
        self.root, self.on_open, self.on_quit = root, on_open, on_quit
        self.icon = None
        self.jobs = queue.Queue()
        self.always = False                             # Symbol dauerhaft zeigen (auch bei sichtbarem Fenster)

    def show(self):
        if self.icon is not None:
            return True
        try:
            import pystray
            from PIL import Image
            path = app_icon_file()
            img = Image.open(path).convert("RGBA") if path else Image.new("RGBA", (32, 32), (226, 184, 75, 255))
            menu = pystray.Menu(
                pystray.MenuItem("Open WC3-Replaytool", lambda *_a: self.jobs.put("open"), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", lambda *_a: self.jobs.put("quit")))
            self.icon = pystray.Icon("WC3-Replaytool", img, "WC3-Replaytool", menu)
            threading.Thread(target=self.icon.run, daemon=True).start()
        except Exception as e:  # noqa: BLE001
            log_error("Tray: %s" % e)
            self.icon = None
            return False
        self.root.after(250, self.poll)
        return True

    def hide(self):
        icon, self.icon = self.icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                pass

    def poll(self):
        if self.icon is None:
            return
        try:
            while True:
                job = self.jobs.get_nowait()
                if job == "open":
                    if not self.always:
                        self.hide()
                        self.on_open()
                        return
                    self.on_open()                      # Symbol bleibt, weiter auf Klicks hören
                if job == "quit":
                    self.hide()
                    self.on_quit()
                    return
        except Exception:  # noqa: BLE001 – Warteschlange leer
            pass
        self.root.after(250, self.poll)


def remember_window(root):
    """Merkt sich die normale Fenstergröße laufend und speichert sie beim Schließen.
    Optional: „×“ schickt das Tool in den Infobereich statt es zu beenden."""
    last = {"geo": None, "was_max": False}

    def maximized():
        try:
            if root.state() == "zoomed":
                return True
        except Exception:  # noqa: BLE001
            pass
        try:
            return bool(root.attributes("-zoomed"))
        except Exception:  # noqa: BLE001
            return False

    def on_configure(event):
        if event.widget is root and not maximized() and root.state() == "normal":
            last["geo"] = root.geometry()

    def save_geometry():
        cfg = load_settings()
        zoomed = maximized()
        geo = last["geo"] or (None if zoomed else root.geometry())
        if geo:
            cfg["fenster"] = geo
        cfg["fenster_maximiert"] = zoomed
        save_settings(cfg)
        return cfg, zoomed

    def quit_app():
        tray.hide()
        try:
            root.destroy()
        except Exception:  # noqa: BLE001
            pass

    def restore():
        try:
            root.deiconify()
            if last["was_max"]:
                try:
                    root.state("zoomed")
                except Exception:  # noqa: BLE001
                    pass
            root.lift()
            root.focus_force()
        except Exception:  # noqa: BLE001
            pass

    tray = TrayIcon(root, restore, quit_app)

    def on_close():
        cfg, zoomed = save_geometry()
        if cfg.get("tray_beim_schliessen") and tray.show():     # nur verstecken, Symbol im Infobereich
            last["was_max"] = zoomed
            root.withdraw()
            return
        quit_app()

    root.bind("<Configure>", on_configure, add="+")
    root.protocol("WM_DELETE_WINDOW", on_close)

    def to_tray():
        """Beim Start (Autostart mit --tray) direkt in den Infobereich."""
        if tray.show():
            last["was_max"] = bool(load_settings().get("fenster_maximiert"))
            root.withdraw()
        else:
            restore()

    def bring_to_front():
        """Aus dem Tray/minimiert holen und vor alle Fenster bringen (zweiter Programmstart)."""
        if not tray.always:
            tray.hide()
        restore()
        try:
            if root.state() == "iconic":
                root.deiconify()
            root.attributes("-topmost", True)                 # Windows lässt sonst oft nur blinken
            root.after(300, lambda: root.attributes("-topmost", False))
        except Exception:  # noqa: BLE001
            pass
    def set_always(on):
        """Tray-Symbol dauerhaft zeigen (auch wenn das Fenster in der Taskleiste sichtbar ist)."""
        tray.always = bool(on)
        if tray.always:
            tray.show()
        else:
            try:
                visible = root.state() != "withdrawn"
            except Exception:  # noqa: BLE001
                visible = True
            if visible:
                tray.hide()
    to_tray.bring_to_front = bring_to_front
    to_tray.set_always = set_always
    set_always(load_settings().get("tray_immer", False))
    return to_tray


# ---------------------------------------------------------------------------
# Modernes Aussehen: Streifen/Hover in Tabellen, Hover für Knöpfe, dunkle Fensterleiste
# ---------------------------------------------------------------------------
STRIPE_BG, ROW_HOVER_BG = "#21262e", "#2a303a"
ROW_BG_TAGS = {"win", "loss", "active", "hover"}            # Zeilen mit eigener Hintergrundfarbe: kein Streifen


def _restripe(tv):
    """Jede zweite Zeile leicht abgesetzt (nur oberste Ebene, Zeilen mit eigener Farbe bleiben)."""
    import tkinter as tk
    try:
        vars(tv).pop("_stripe_job", None)
        tv.tag_configure("odd", background=STRIPE_BG)
        tv.tag_configure("hover", background=ROW_HOVER_BG)
        for i, item in enumerate(tv.get_children("")):
            old = tuple(tv.item(item, "tags"))
            tags = tuple(t for t in old if t != "odd")
            if i % 2 and not ROW_BG_TAGS.intersection(tags):
                tags += ("odd",)
            if tags != old:                                  # nur schreiben, was sich ändert
                tv.item(item, tags=tags)
    except tk.TclError:
        pass


def style_tables(root):
    """Alle Treeviews: Streifen nach dem Befüllen (gebündelt per after_idle) und Zeile unter der Maus hervorheben."""
    import tkinter as tk
    from tkinter import ttk
    if not isinstance(ttk.Treeview, type) or getattr(ttk.Treeview, "_striped", False):
        return
    orig_insert = ttk.Treeview.insert

    def insert(self, parent, index, iid=None, **kw):
        item = orig_insert(self, parent, index, iid=iid, **kw)
        if not vars(self).get("_stripe_job"):
            try:
                self._stripe_job = self.after_idle(lambda t=self: _restripe(t))
            except tk.TclError:
                pass
        return item
    ttk.Treeview.insert = insert
    ttk.Treeview._striped = True
    hover = {}

    def unhover(tv):
        item = hover.pop(str(tv), None)
        if item:
            try:
                if tv.exists(item):
                    tags = [t for t in tv.item(item, "tags") if t != "hover"]
                    if tv.index(item) % 2 and not ROW_BG_TAGS.intersection(tags) and not tv.parent(item):
                        tags.append("odd")
                    tv.item(item, tags=tags)
            except tk.TclError:
                pass

    def motion(e):
        tv = e.widget
        try:
            item = tv.identify_row(e.y)
        except (tk.TclError, AttributeError):
            return
        if hover.get(str(tv)) == item:
            return
        unhover(tv)
        if not item:
            return
        try:
            tags = list(tv.item(item, "tags"))
            if ROW_BG_TAGS.intersection(tags):
                return                                       # farbige Zeile (Sieg/Niederlage) bleibt wie sie ist
            tv.tag_configure("hover", background=ROW_HOVER_BG)
            tv.item(item, tags=[t for t in tags if t != "odd"] + ["hover"])
            hover[str(tv)] = item
        except tk.TclError:
            pass
    root.bind_class("Treeview", "<Motion>", motion, add="+")
    root.bind_class("Treeview", "<Leave>", lambda e: unhover(e.widget), add="+")


def _shade(color, amount):
    """Farbe aufhellen (amount > 0) – für den Hover-Zustand der Knöpfe."""
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (TypeError, ValueError):
        return color
    return "#%02x%02x%02x" % tuple(min(255, int(c + (255 - c) * amount)) for c in (r, g, b))


def style_buttons(root):
    """Flache tk-Knöpfe hellen beim Darüberfahren etwas auf (Windows zeigt sonst keinen Hover)."""
    import tkinter as tk

    def enter(e):
        b = e.widget
        try:
            if str(b.cget("state")) == "disabled" or str(b.cget("relief")) != "flat":
                return
            rest = b.cget("bg")
            b._hover = (rest, _shade(rest, 0.08))
            b.config(bg=b._hover[1])
        except (tk.TclError, AttributeError):
            pass

    def leave(e):
        b = e.widget
        hv = vars(b).pop("_hover", None)
        if not hv:
            return
        try:
            if b.cget("bg") == hv[1]:                        # Farbe nicht inzwischen vom Programm geändert
                b.config(bg=hv[0])
        except tk.TclError:
            pass
    root.bind_class("Button", "<Enter>", enter, add="+")
    root.bind_class("Button", "<Leave>", leave, add="+")


def _dark_titlebar(win, bg="#14171c", fg="#e6e1d3"):
    """Windows 10/11: dunkle Titelleiste; Windows 11 zusätzlich in der Hintergrundfarbe des Tools."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(win.wm_frame(), 16)                         # das äußere Windows-Fenster mit der Titelleiste
        if not hwnd or vars(win).get("_dark_hwnd") == hwnd:    # dieses Fenster ist schon dunkel
            return
        dwm = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32
        handle = ctypes.c_void_p(hwnd)
        on = ctypes.c_int(1)
        ok = dwm.DwmSetWindowAttribute(handle, 20, ctypes.byref(on), ctypes.sizeof(on)) == 0
        if not ok:                                             # ältere Windows-10-Builds
            ok = dwm.DwmSetWindowAttribute(handle, 19, ctypes.byref(on), ctypes.sizeof(on)) == 0
        for attr, col in ((35, bg), (36, fg)):                 # Win 11: Farbe von Leiste und Titeltext
            val = ctypes.c_int(int(col[5:7] + col[3:5] + col[1:3], 16))    # COLORREF = 0x00BBGGRR
            dwm.DwmSetWindowAttribute(handle, attr, ctypes.byref(val), ctypes.sizeof(val))
        user32.SetWindowPos(handle, None, 0, 0, 0, 0, 0x0037)  # Rahmen neu zeichnen
        if ok:
            win._dark_hwnd = hwnd
    except Exception:  # noqa: BLE001 – rein kosmetisch
        pass


def dark_titlebars(root):
    """Dunkle Titelleiste für das Hauptfenster und jedes neue Fenster. Tk legt das äußere Windows-Fenster erst
    beim Anzeigen an und ersetzt es manchmal danach noch – deshalb mehrere Versuche je Fenster."""
    import tkinter as tk

    def attempt(w):
        try:
            if w.winfo_exists() and not w.overrideredirect():
                _dark_titlebar(w)
        except tk.TclError:
            pass

    def schedule(w):
        for ms in (1, 80, 400, 1500):
            w.after(ms, attempt, w)
    root.update_idletasks()
    attempt(root)
    schedule(root)
    if not isinstance(tk.Toplevel, type) or getattr(tk.Toplevel, "_dark_patched", False):
        return
    orig_init = tk.Toplevel.__init__

    def init(self, *a, **kw):
        orig_init(self, *a, **kw)
        schedule(self)
    tk.Toplevel.__init__ = init
    tk.Toplevel._dark_patched = True


def run_gui(initial=None, start_in_tray=False):
    import tkinter as tk
    import webbrowser
    from tkinter import ttk, filedialog, messagebox, simpledialog

    BG, PANEL, CARD, LINE = "#14171c", "#1d2128", "#262b34", "#363c48"
    HOVER = "#2e343e"                                       # Knöpfe/Reiter unter der Maus
    WOOD = "#7fb35a"
    WIN, LOSS = "#6fbf5a", "#d9634f"
    TEAM_COLORS = ["#4f8fd9", "#e0913a", "#9b6fd0", "#3fb3a3"]      # Linienfarbe je Team
    FG, DIM, GOLD, EMPTY = "#e6e1d3", "#8f97a3", "#e2b84b", "#5b626e"
    FONT = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"

    _cfg0 = load_settings()
    load_game_costs([app_dir(), _cfg0.get("icon_ordner", ""),
                     find_icon_folder()])
    load_game_data([app_dir(), _cfg0.get("icon_ordner", ""),
                    find_icon_folder()])
    set_app_id()
    enable_dpi_awareness()
    root = tk.Tk()
    if start_in_tray:
        root.withdraw()                                 # Autostart: Fenster gar nicht erst zeigen

    def report_error(exc, val, tb):
        import traceback
        log_error("".join(traceback.format_exception(exc, val, tb)))
        try:
            hint.config(text="An error occurred – details in WC3-Replaytool_Errors.log")
        except Exception:  # noqa: BLE001
            pass
    root.report_callback_exception = report_error
    apply_app_icon(root)
    upgrade_shortcut_once()
    root.title("WC3-Replaytool")
    restore_window(root)
    root.minsize(900, 600)
    root.configure(bg=BG)

    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, font=(FONT, 10))
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Dim.TLabel", foreground=DIM)
    st.configure("Title.TLabel", font=(FONT, 15, "bold"), foreground=GOLD)
    # Knöpfe: ttk-Knöpfe flach wie die übrigen (gleiche Farben, kein Rahmen, Hover etwas heller)
    st.configure("TButton", background=CARD, foreground=FG, borderwidth=0, padding=(12, 6), relief="flat",
                 bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, focuscolor=CARD, focusthickness=0)
    st.map("TButton", background=[("pressed", LINE), ("active", HOVER)],
           bordercolor=[("pressed", LINE), ("active", HOVER)], lightcolor=[("pressed", LINE), ("active", HOVER)],
           darkcolor=[("pressed", LINE), ("active", HOVER)], foreground=[("disabled", EMPTY)])
    # Bildlaufleisten überall gleich (dunkler Schieber auf heller Bahn) – auch beim Darüberfahren
    st.configure("Vertical.TScrollbar", background=BG, troughcolor="#bab5ab", bordercolor="#9e9a91",
                 arrowcolor=FG, lightcolor=BG, darkcolor=BG)
    st.map("Vertical.TScrollbar", background=[("pressed", BG), ("active", BG), ("disabled", BG)],
           troughcolor=[("active", "#bab5ab"), ("disabled", "#bab5ab")],
           lightcolor=[("active", BG)], darkcolor=[("active", BG)])
    # Auswahlfelder dunkel (Settings, Head-to-head) samt aufgeklappter Liste
    st.configure("TCombobox", fieldbackground=PANEL, background=CARD, foreground=FG, arrowcolor=FG, insertcolor=FG,
                 bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL, selectbackground=PANEL, selectforeground=FG)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", FG)],
           background=[("active", LINE)], arrowcolor=[("active", FG)])
    for opt_, col_ in (("background", PANEL), ("foreground", FG), ("selectBackground", LINE),
                       ("selectForeground", GOLD)):
        root.option_add("*TCombobox*Listbox." + opt_, col_)
    st.configure("TCheckbutton", background=BG, foreground=FG)
    st.map("TCheckbutton", background=[("active", BG)])
    # Reiter: flach, der aktive bekommt eine goldene Unterstreichung (statt Kästchen-Rahmen)
    def _tab_img(fill, line=None):
        # Größer als ein Reiter: Tk kachelt kleine Bilder in tausenden Einzelschritten (war 30x langsamer)
        img = tk.PhotoImage(width=600, height=60)
        img.put(fill, to=(0, 0, 600, 60))
        if line:
            img.put(line, to=(0, 58, 600, 60))              # 2 px Linie unten
        return img
    tab_imgs = (_tab_img(BG), _tab_img(BG, GOLD), _tab_img(PANEL, LINE))
    images_keep = getattr(root, "_keep_imgs", [])
    images_keep.extend(tab_imgs)
    root._keep_imgs = images_keep                           # Bilder gegen den Garbage Collector sichern
    try:
        st.element_create("Flat.tab", "image", tab_imgs[0], ("selected", tab_imgs[1]), ("active", tab_imgs[2]),
                          border=(0, 0, 0, 2), width=8, height=8, sticky="nsew")
        for sty in ("TNotebook.Tab", "Sub.TNotebook.Tab"):
            st.layout(sty, [("Flat.tab", {"sticky": "nswe", "children": [
                ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
                    ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    except tk.TclError:
        pass                                                # alter Tk: normale Reiter
    for sty in ("TNotebook", "Sub.TNotebook"):
        st.configure(sty, background=BG, borderwidth=0, bordercolor=LINE, lightcolor=BG, darkcolor=BG,
                     tabmargins=(0, 0, 0, 0))
    st.configure("TNotebook.Tab", background=BG, foreground=DIM, padding=(16, 8), font=(FONT, 10, "bold"))
    st.map("TNotebook.Tab", foreground=[("selected", FG), ("active", FG)],
           padding=[("selected", (16, 8))], expand=[("selected", (0, 0, 0, 0))])   # Text soll nicht springen
    st.configure("Sub.TNotebook.Tab", background=BG, foreground=DIM, padding=(12, 6), font=(FONT, 9, "bold"))
    st.map("Sub.TNotebook.Tab", foreground=[("selected", GOLD), ("active", FG)],
           padding=[("selected", (12, 6))], expand=[("selected", (0, 0, 0, 0))])
    # Tabellen: etwas höhere Zeilen, flache Kopfzeile, Streifen + Hervorhebung unter der Maus (s. u.)
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=28, borderwidth=0,
                 bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
    st.configure("Treeview.Heading", background=CARD, foreground=DIM, borderwidth=0, relief="flat",
                 bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, padding=(6, 5), font=(FONT, 9, "bold"))
    st.map("Treeview.Heading", background=[("active", HOVER)], foreground=[("active", FG)])
    st.map("Treeview", background=[("selected", LINE)], foreground=[("selected", GOLD)])
    style_tables(root)
    style_buttons(root)
    dark_titlebars(root)

    last_folder = load_settings().get("letzter_ordner", "")
    images = {}

    def make_icons():
        """Quelle für noch nicht übernommene Icons (Export-Ordner) – None, wenn keiner da ist."""
        cfg = load_settings()
        folder = cfg.get("icon_ordner") or find_icon_folder()
        if not folder or not os.path.isdir(folder):
            return None
        try:
            import PIL  # noqa: F401
        except ImportError:
            return None
        return LocalIcons(folder)
    icon_src = {"icons": make_icons(), "on": load_settings().get("icons_an", True)}

    # --- Nur-Symbole-Modus: Schaltflächen zeigen nur ihr Symbol, der Name erscheint beim Darüberfahren ---
    _cfg1 = load_settings()
    if not _cfg1.get("standard_v2"):           # einmalig: Nur-Symbole + Wesentliches als neue Standardansicht
        _cfg1.update(nur_symbole=True, erweitert=False, standard_v2=True)
        _cfg1.pop("nur_wesentliches", None)
        save_settings(_cfg1)
    icon_mode = {"on": bool(_cfg1.get("nur_symbole", True))}
    tray_ctl = {"set": None}                            # Tray-Symbol dauerhaft an/aus (aus den Settings)
    icon_btns = []                                      # Schaltflächen, die beim Umschalten angepasst werden
    btn_icons = {"Open replay…": "📂", "Choose folder…": "📁", "In-game chat": "💬", "Search chats": "🔍",
                 "Settings": "⚙", "Rename…": "✎", "Copy chat": "📋"}      # Knöpfe ohne eigenes Symbol im Text
    st.configure("Icon.TButton", padding=(10, 6), width=3)   # ttk-Knöpfe sonst mind. 11 Zeichen breit
    st.map("Icon.TButton", background=[("active", LINE)])
    tip = {"win": None, "label": None, "job": None}

    def tip_hide(_e=None):
        if tip["job"] is not None:
            try:
                root.after_cancel(tip["job"])
            except (tk.TclError, ValueError):
                pass
            tip["job"] = None
        if tip["win"] is not None:
            try:
                tip["win"].withdraw()
            except tk.TclError:
                tip["win"] = None

    def tip_show(b):
        tip["job"] = None
        try:
            if not icon_mode["on"] or not b.winfo_exists() or not vars(b).get("tip_text"):
                return
            if tip["win"] is None or not tip["win"].winfo_exists():
                w_ = tk.Toplevel(root)
                w_.is_tooltip = True                    # zählt nicht als Nebenfenster („Close all windows“)
                w_.withdraw()
                w_.overrideredirect(True)
                try:
                    w_.attributes("-topmost", True)
                except tk.TclError:
                    pass
                tip["label"] = tk.Label(w_, bg=PANEL, fg=FG, font=(FONT, 9), padx=8, pady=3,
                                        highlightthickness=1, highlightbackground=LINE)
                tip["label"].pack()
                tip["win"] = w_
            tip["label"].config(text=b.tip_text)
            tip["win"].update_idletasks()
            width = tip["label"].winfo_reqwidth()
            top_ = b.winfo_toplevel()                     # im Fenster halten (auch auf dem 2. Bildschirm)
            x = min(b.winfo_rootx(), top_.winfo_rootx() + top_.winfo_width() - width - 4)
            y = b.winfo_rooty() + b.winfo_height() + 4    # unter dem Knopf – nie unter dem Mauszeiger
            tip["win"].geometry("+%d+%d" % (max(0, x), y))
            tip["win"].deiconify()
            tip["win"].lift()
        except tk.TclError:
            pass

    def tip_enter(b):
        tip_hide()
        if icon_mode["on"]:
            tip["job"] = root.after(400, lambda: tip_show(b))

    def split_icon(text):
        """„📊 Statistics“ -> („📊“, „Statistics“); Texte ohne Symbol holen es sich aus btn_icons."""
        text = text.strip()
        head, _sep, rest = text.partition(" ")
        if rest.strip() and not any(ch.isalnum() for ch in head):
            return head, rest.strip()
        return btn_icons.get(text), text

    def btn_text(b, text, icon=None, tip_text=None):
        """Text einer Schaltfläche setzen. Im Nur-Symbole-Modus steht nur das Symbol drauf (icon=… für ein
        eigenes, z. B. „✕ 3“), der Name (oder tip_text) erscheint dann beim Darüberfahren."""
        ic, name = split_icon(text)
        b.full_text, b.icon_arg, b.tip_arg = text, icon, tip_text
        b.tip_text = tip_text or name
        short = icon if icon else ic
        use_icon = bool(icon_mode["on"] and short)
        try:
            pic = vars(b).get("own_icon")                   # eigenes Bild statt Schriftzeichen (nur im Symbol-Modus)
            if pic:
                b.config(image=pic if use_icon else "", text=name)
            else:
                b.config(text=short if use_icon else text)
            if b.winfo_class() == "TButton":
                b.config(style="Icon.TButton" if use_icon else "TButton")
        except tk.TclError:
            return b
        if not vars(b).get("tip_bound"):
            b.tip_bound = True
            b.bind("<Enter>", lambda _e: tip_enter(b), add="+")
            b.bind("<Leave>", tip_hide, add="+")
            b.bind("<ButtonPress>", tip_hide, add="+")

            def gone(e):
                if e.widget is b:
                    tip_hide()
                    if b in icon_btns:
                        icon_btns.remove(b)
            b.bind("<Destroy>", gone, add="+")
            icon_btns.append(b)
        return b

    def apply_icon_mode(on):
        icon_mode["on"] = bool(on)
        tip_hide()
        for b in list(icon_btns):
            try:
                btn_text(b, b.full_text, b.icon_arg, b.tip_arg)
            except tk.TclError:
                if b in icon_btns:
                    icon_btns.remove(b)

    def auto_import():
        """Icons aus dem Export-Ordner übernehmen – beim ersten Start und immer dann, wenn im Ordner
        Dateien dazugekommen sind (z. B. neue BTN-Bilder) und noch Icons fehlen. Alles im Hintergrund."""
        ic = icon_src["icons"]
        if not ic or not icon_src["on"]:
            return
        import threading
        state_ = {"done": False, "ran": False, "sig": None}

        def work():                            # im Hintergrund, damit das Fenster nicht hängt
            try:
                missing = [c for c in ICON_CANDIDATES if not os.path.isfile(icon_cache_path(icon_key(c), 20))]
                cfg = load_settings()
                sig = folder_signature(ic.folder)
                state_["sig"] = sig
                unchanged = sig == cfg.get("icons_sig")      # nichts Neues im Ordner
                tried = set(cfg.get("icons_missing") or [])
                new_codes = [c for c in missing if c not in tried]   # neu hinzugekommene Icons (Tool-Update)
                if icons_imported() and unchanged and not new_codes:
                    return
                # Spieldaten (Namen, Preise) aus dem Export mit übernehmen, falls dort neue Dateien liegen
                before = (DATA_STATUS.get("names"), PRICE_STATUS.get("items"), PRICE_STATUS.get("units"))
                refresh_game_data([ic.folder])
                emblems = import_race_emblems(ic.folder)
                state_["data"] = before != (DATA_STATUS.get("names"), PRICE_STATUS.get("items"),
                                            PRICE_STATUS.get("units"))
                state_["data"] = state_["data"] or bool(emblems)
                if missing or not icons_imported():
                    state_["ran"] = True
                    ic.files = None            # Ordner neu einlesen
                    ic.import_all()
            except Exception as e:  # noqa: BLE001
                ic.error = str(e)
            finally:
                state_["done"] = True

        def check():
            if not state_["done"]:
                if state_["ran"]:
                    hint.config(text="Importing icons from the game export …")
                root.after(400, check)
                return
            cfg = load_settings()
            cfg["icons_missing"] = sorted(c for c in ICON_CANDIDATES
                                          if not os.path.isfile(icon_cache_path(icon_key(c), 20)))
            if state_["sig"]:
                cfg["icons_sig"] = state_["sig"]
            save_settings(cfg)
            if state_["ran"] or state_.get("data"):
                images.clear()
                if state.get("replay"):
                    render(keep_hint=True)
                hint.config(text="Icons imported from the game export." if not state_.get("data") else
                            "Imported from the game export: %s." % ", ".join(
                                x for x, ok in (("icons", state_["ran"]), ("names/prices/race emblems", state_.get("data"))) if ok))
        threading.Thread(target=work, daemon=True).start()
        root.after(400, check)

    def race_symbol(race, random_pick=False, size=RACE_SYMBOL_SIZE):
        key = ("racesym", race, random_pick, size)
        if key not in images:
            img = None
            try:
                if race in RACE_HERO and icon_src["on"]:
                    path = race_emblem_path(race) if os.path.isfile(race_emblem_path(race)) else None
                    path = path or round_race_png(race)        # Wappen bevorzugt, sonst rundes Einheiten-Icon
                    if path and random_pick:                    # Random: Rassen-Symbol mit „?“ oben drauf
                        path = random_race_png(path, race) or path
                    if path and size != RACE_SYMBOL_SIZE:       # kleinere Fassung, z. B. für die Reiter
                        path = scaled_png(path, size)
                    img = tk.PhotoImage(file=path) if path else None
                if img is None and (random_pick or race == "Random") and size == RACE_SYMBOL_SIZE:
                    img = tk.PhotoImage(data="".join(RANDOM_MEDAL_PNG))
            except tk.TclError:
                img = None
            images[key] = img
        return images[key]

    repair_icon_cache()

    def pale_icon(code, size=22):
        """Blasse Version eines Icons (abgebrochene Aufträge)."""
        key = (code, "pale", size)
        if key not in images:
            img = None
            try:
                path = icon_cache_path(icon_key(code), size)
                if os.path.isfile(path):
                    import io as io_
                    from PIL import Image, ImageEnhance
                    im = Image.open(path).convert("RGBA")
                    im = ImageEnhance.Color(im).enhance(0.15)
                    im = ImageEnhance.Brightness(im).enhance(0.55)
                    a_ = im.getchannel("A").point(lambda v: int(v * 0.6))
                    im.putalpha(a_)
                    buf = io_.BytesIO()
                    im.save(buf, "PNG")
                    img = tk.PhotoImage(data=buf.getvalue())
            except Exception:  # noqa: BLE001
                img = None
            images[key] = img
        return images[key]

    def icon(code=None, size=20, race=None):
        """PhotoImage für Einheit/Gebäude/Held/Item (oder Rasse) – None, wenn kein Icon da ist.
        Zuerst aus dem eigenen Icon-Cache, nur falls nötig aus dem Export-Ordner."""
        if not icon_src["on"] or (code in (None, UNKNOWN) and not race):
            return None
        key = (code, race, size)
        if key not in images:
            img = None
            try:
                path = icon_cache_path(icon_key(code, race), size)
                if not os.path.isfile(path):
                    path = None
                    custom = os.path.join(_icon_cache_dir(), "%s.png" % icon_key(code, race))
                    if os.path.isfile(custom):               # eigenes Bild direkt im Cache-Ordner
                        _write_sizes(custom, icon_key(code, race), ICON_SIZES)
                        path = icon_cache_path(icon_key(code, race), size)
                    elif icon_src["icons"] and not icons_imported():
                        # nach dem Import liegt alles Vorhandene im Cache – den Export nicht erneut durchsuchen
                        path = icon_src["icons"].png(size, code, race)
                if path:
                    img = tk.PhotoImage(file=path)
            except Exception:  # noqa: BLE001 – Icons sind Zusatz, nie ein Absturzgrund
                img = None
            images[key] = img
        return images[key]

    map_cache = {}

    def map_picture(rep, size=128):
        """Kartenvorschau aus der Kartendatei (falls auf der Festplatte vorhanden) – sonst None."""
        key = (rep.map_path, rep.map_name, size)
        if key not in map_cache:
            img = None
            try:
                mp = find_map_file(rep)
                png = map_preview_png(mp, size) if mp else None
                if png:
                    img = tk.PhotoImage(file=png)
            except Exception:  # noqa: BLE001 – Vorschau ist Zusatz
                img = None
            map_cache[key] = img
        return map_cache[key]

    state = {"replay": None, "folder": last_folder if last_folder and os.path.isdir(last_folder)
             else default_replay_dir(), "files": [], "tab_players": []}
    _cfg0 = load_settings()                             # beide Optionen stehen in den Settings
    show_empty = tk.BooleanVar(value=bool(_cfg0.get("leere_tasten", False)))
    show_guesses = tk.BooleanVar(value=bool(_cfg0.get("einheiten_schaetzen", True)))

    # --- Kopfzeile ---
    top = ttk.Frame(root, padding=(14, 12, 14, 6))
    top.pack(fill="x")
    title_box = ttk.Frame(top)
    title_box.pack(side="left")
    ttk.Label(title_box, text="WC3-Replaytool", style="Title.TLabel").pack(side="left")
    tb_row = tk.Frame(title_box, bg=BG)                 # 📊 Statistik (und ✕) direkt neben dem Titel
    tb_row.pack(side="left", padx=(14, 0))
    stats_btn = btn_text(ttk.Button(tb_row, command=lambda: stats_dialog()), "📊 Statistics")
    # Erscheint nur, wenn Nebenfenster offen sind (Statistik, Profile, Chat …): schließt alle auf einmal
    close_all_btn = tk.Button(tb_row, relief="flat", borderwidth=0, cursor="hand2", bg=CARD, fg=FG,
                              activebackground=LINE, activeforeground=GOLD, font=(FONT, 9), padx=10, pady=3,
                              command=lambda: close_all_windows())

    def other_windows():
        return [w_ for w_ in root.winfo_children() if w_.winfo_class() == "Toplevel" and w_.winfo_exists()
                and not vars(w_).get("is_tooltip")]

    def close_all_windows():
        for w_ in other_windows():
            try:
                w_.destroy()
            except tk.TclError:
                pass
        watch_windows()

    def watch_windows():
        try:
            n_ = len(other_windows())
            if n_:
                if vars(close_all_btn).get("full_text") != "✕  Close all windows (%d)" % n_:
                    btn_text(close_all_btn, "✕  Close all windows (%d)" % n_, icon="✕ %d" % n_)
                if not close_all_btn.winfo_manager():
                    close_all_btn.pack(side="left", padx=(8, 0))
            elif close_all_btn.winfo_manager():
                close_all_btn.pack_forget()
        except tk.TclError:
            return
    def poll_windows():
        watch_windows()
        root.after(700, poll_windows)
    root.after(700, poll_windows)
    from tkinter import font as tkfont
    bf = tkfont.Font(root=root, font=st.lookup("TButton", "font") or (FONT, 10))
    cam_h = bf.metrics("linespace")
    top_pics = {k_: tk.PhotoImage(data=base64.b64encode(top_icon_png(k_, cam_h))) for k_ in TOP_ICONS}

    def top_button(key, cmd):
        """Knopf oben rechts mit eigenem Symbol; die Bildfläche ist so groß wie der Text der Nachbarknöpfe."""
        b = ttk.Button(top, command=cmd)
        b.own_icon = tk.PhotoImage(data=base64.b64encode(top_icon_png(key, cam_h, 3 * bf.measure("0"))))
        return b
    btn_text(top_button("settings", lambda: settings_window()), "Settings").pack(
        side="right", anchor="n", pady=(4, 0), padx=(0, 6))
    chats_btn = btn_text(top_button("searchchats", lambda: chat_search_dialog()), "Search chats")
    open_btn = btn_text(top_button("openreplay", lambda: open_file()), "Open replay…")

    def hidden_btns():
        return set(load_settings().get("versteckte_knoepfe", []))

    def update_top_btns():
        """Schaltflächen der Kopfzeile nach den Settings ein-/ausblenden (Reihenfolge von rechts nach links)."""
        hid = hidden_btns()
        for b_, key_ in ((chats_btn, "searchchats"), (open_btn, "openreplay"), (shot_btn, "wc3shot")):
            b_.pack_forget()
            if key_ not in hid:
                b_.pack(side="right", anchor="n", pady=(4, 0), padx=(0, 6))
        for b_ in (stats_btn, close_all_btn):               # ✕ kommt über watch_windows von selbst wieder
            b_.pack_forget()
        if "statistics" not in hid:
            stats_btn.pack(side="left")
        watch_windows()

    # --- 📷 Screenshot von Warcraft III: Knopf links neben „Open replay“ + Tastenkombination
    shot_btn = top_button("wc3shot", lambda: shoot("button"))
    shot = {"busy": False, "hotkey": None, "name": None, "win": None}
    shot_jobs = queue.Queue()

    def shot_key():
        k_ = load_settings().get("screenshot_taste", SHOT_KEY_DEFAULT)
        return k_ if k_ in SHOT_KEYS else SHOT_KEY_DEFAULT

    def shot_mode():
        m_ = load_settings().get("screenshot_art", "snip")
        return m_ if m_ in SHOT_MODES else "snip"

    def update_shot():
        """Tastenkombination nach den Settings (neu) anmelden."""
        name = shot_key()
        if name != shot["name"]:
            if shot["hotkey"]:
                shot["hotkey"].stop()
            shot["name"] = name
            shot["hotkey"] = HotkeyThread(name, lambda: shoot("key")) if SHOT_KEYS[name] else None
        works = bool(shot["hotkey"] and shot["hotkey"].ok)
        btn_text(shot_btn, "📷 WC3 screenshot",
                 tip_text="Screenshot of Warcraft III" + ("  ·  in game: " + name if works else ""))

    def shoot(source):
        """Aufnahme im Hintergrund – wird auch aus dem Tasten-Thread aufgerufen, deshalb hier kein Tk."""
        if shot["busy"]:
            return
        shot["busy"] = True

        def work():
            try:
                path, img, pos = take_wc3_screenshot(screenshot_folder())
                img.wc3_pos = pos
                shot_jobs.put((source, path, img, None))
            except ShotError as e:
                shot_jobs.put((source, None, None, str(e)))
            except Exception as e:  # noqa: BLE001 – dem Nutzer zeigen statt still scheitern
                shot_jobs.put((source, None, None, "Screenshot failed: %s" % e))
            finally:
                shot["busy"] = False
        threading.Thread(target=work, daemon=True).start()

    def shot_sound(ok):
        try:
            import winsound
            winsound.MessageBeep(0x40 if ok else 0x10)
        except (ImportError, RuntimeError):
            pass

    def choose_area(path, img):
        """Ausschnitt wählen wie im Snipping Tool: Das aufgenommene Spielbild liegt abgedunkelt über dem ganzen
        Bildschirm, mit der Maus wird ein Rechteck gezogen. (Das echte Snipping Tool kann sich nicht über WC3 im
        Vollbild legen – das Spiel minimiert sich dabei.)"""
        win = tk.Toplevel(root)
        win.is_tooltip = True                               # kein Nebenfenster („Close all windows“)
        win.overrideredirect(True)
        w, h = img.size
        win.geometry("%dx%d+%d+%d" % ((w, h) + img.wc3_pos))
        win.attributes("-topmost", True)

        def photo(im):
            return tk.PhotoImage(data=b"P6 %d %d 255\n" % im.size + im.tobytes(), format="ppm")
        win.pics = bright, dark, part = photo(img), photo(img.point(lambda v: v * 45 // 100)), tk.PhotoImage()
        cv = tk.Canvas(win, width=w, height=h, highlightthickness=0, borderwidth=0, cursor="crosshair", bg="black")
        cv.pack(fill="both", expand=True)
        cv.create_image(0, 0, image=dark, anchor="nw")
        part_id = cv.create_image(0, 0, image=part, anchor="nw")
        frame = cv.create_rectangle(0, 0, 0, 0, outline=GOLD, width=2, state="hidden")
        cv.create_rectangle(w // 2 - 330, 24, w // 2 + 330, 64, fill=PANEL, outline=LINE, tags="hint")
        cv.create_text(w // 2, 44, fill=FG, font=(FONT, 11), tags="hint",
                       text="Drag to choose the area   ·   Enter: whole picture   ·   Esc: cancel")
        sel = {"from": None, "done": False}

        def box(e):
            (x0, y0), x1, y1 = sel["from"], min(max(e.x, 0), w), min(max(e.y, 0), h)
            return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

        def press(e):
            sel["from"] = (min(max(e.x, 0), w), min(max(e.y, 0), h))
            cv.itemconfigure("hint", state="hidden")

        def drag(e):
            if not sel["from"]:
                return
            b = box(e)
            if b[2] > b[0] and b[3] > b[1]:
                part.tk.call(part, "copy", bright, "-from", *b, "-to", 0, 0, "-shrink")
                cv.coords(part_id, b[0], b[1])
                cv.coords(frame, *b)
                cv.itemconfigure(frame, state="normal")

        def finish(area):
            if sel["done"]:
                return
            sel["done"] = True
            win.destroy()
            try:
                if area is None:                            # abgebrochen: das eben angelegte Bild wieder löschen
                    os.remove(path)
                    return
                res = img.crop(area)
                if res.size != img.size:
                    res.save(path, compress_level=1)
            except OSError as e:
                messagebox.showwarning("WC3 screenshot", "The picture could not be saved:\n%s" % e, parent=root)
                return
            shot_preview(path, res, copy_image_to_clipboard(res))

        def release(e):
            if sel["from"]:
                b = box(e)
                if b[2] - b[0] > 5 and b[3] - b[1] > 5:
                    finish(b)
                else:                                       # nur geklickt: weiter auswählen lassen
                    sel["from"] = None
                    cv.itemconfigure("hint", state="normal")
        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", drag)
        cv.bind("<ButtonRelease-1>", release)
        cv.bind("<Button-3>", lambda _e: finish(None))
        win.bind("<Escape>", lambda _e: finish(None))
        win.bind("<Return>", lambda _e: finish((0, 0, w, h)))
        win.update_idletasks()
        win.lift()
        win.focus_force()

    def poll_shots():
        try:
            while True:
                source, path, img, err = shot_jobs.get_nowait()
                shot_sound(not err)
                if not err and source == "button" and shot_mode() == "snip":
                    choose_area(path, img)
                elif not err:
                    copied = copy_image_to_clipboard(img)
                    if source == "button":                  # per Taste bleibt man im Spiel: nur der Ton
                        shot_preview(path, img, copied)
                elif source == "button":
                    messagebox.showwarning("WC3 screenshot", err, parent=root)
        except queue.Empty:
            pass
        root.after(200, poll_shots)

    def shot_preview(path, img, copied):
        """Kleine Vorschau mit Speicherort."""
        import io
        if shot["win"] is not None and shot["win"].winfo_exists():
            shot["win"].destroy()
        win = shot["win"] = tk.Toplevel(root)
        win.title("WC3 screenshot")
        win.configure(bg=BG)
        small = img.copy()
        small.thumbnail((640, 400))
        buf = io.BytesIO()
        small.save(buf, "PNG")
        win.pic = tk.PhotoImage(data=base64.b64encode(buf.getvalue()).decode("ascii"))
        tk.Label(win, image=win.pic, bg=BG).pack(padx=14, pady=(14, 8))
        tk.Label(win, text="%s%s" % (path, "\nAlso copied – paste it with Ctrl+V, e.g. in Discord." if copied else ""),
                 bg=BG, fg=DIM, font=(FONT, 9), justify="left", wraplength=640).pack(anchor="w", padx=14)
        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=14, pady=12)
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(row, text="📂 Show in Explorer", command=lambda: show_in_explorer([path])).pack(
            side="right", padx=(0, 6))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.attributes("-topmost", True)                    # über dem Spiel zeigen, danach normal
        win.after(400, lambda: win.attributes("-topmost", False))
        win.focus_force()
    root.after(200, poll_shots)
    update_shot()
    update_top_btns()
    game = {"files": None}

    def poll_game():
        """Spiel gefunden und lädt -> WC3 nach vorne holen (in den Settings einschaltbar)."""
        if load_settings().get("wc3_nach_vorne"):
            now, old = running_game_files(), game["files"]
            game["files"] = now
            if old is not None and any(f not in old or size < old[f] for f, size in now.items()):
                threading.Thread(target=wc3_to_front, daemon=True).start()
        else:
            game["files"] = None
        root.after(500, poll_game)
    root.after(500, poll_game)
    info = ttk.Label(root, text="", style="Dim.TLabel", padding=(14, 0, 14, 8))   # nur sichtbar mit Text

    def set_info(text):
        """Infozeile unter dem Kopf – ohne Text ausgeblendet, damit keine Lücke entsteht."""
        try:
            info.config(text=text)
            if text and not info.winfo_manager():
                info.pack(fill="x", before=body)
            elif not text and info.winfo_manager():
                info.pack_forget()
        except tk.TclError:
            pass

    try:
        root.configure(cursor="arrow")               # fester Standard-Zeiger (kein „geerbter“ Zeiger)
    except tk.TclError:
        pass
    body = ttk.Frame(root, padding=(14, 0, 14, 14))
    body.pack(fill="both", expand=True)

    # --- Replay-Liste links ---
    # Eigener Trennbalken statt tk.PanedWindow: Dessen Verschiebe-Mauszeiger „vererbt“ sich unter Windows
    # auf das ganze Fenster und blieb oft lange sichtbar. Hier gehört der Zeiger nur zum schmalen Balken.
    left = ttk.Frame(body, style="Panel.TFrame", padding=8)
    try:
        list_width = max(180, int(load_settings().get("listen_breite", 300)))
    except (TypeError, ValueError):
        list_width = 300
    left.configure(width=list_width)
    left.pack_propagate(False)
    left.pack(side="left", fill="y")
    sash = tk.Frame(body, width=8, bg=BG, cursor="sb_h_double_arrow", highlightthickness=0, borderwidth=0)
    sash.pack(side="left", fill="y")
    sash_line = tk.Frame(sash, width=2, bg=BG)
    sash_line.place(relx=0.5, rely=0, relheight=1, anchor="n")
    folder_row = tk.Frame(left, bg=PANEL)
    folder_row.pack(fill="x", pady=(0, 6))
    folder_btns = tk.Frame(folder_row, bg=PANEL)           # Statistik + Aktualisieren rechts nebeneinander
    folder_btns.pack(side="right", anchor="n")
    btn_text(ttk.Button(folder_btns, command=lambda: reload_list()), "⟳ Refresh").pack(side="right")
    folder_lbl = ttk.Label(folder_row, text="", style="Dim.TLabel", background=PANEL, wraplength=150)
    folder_lbl.pack(side="left", fill="x", expand=True, anchor="n")

    def left_resized(event):
        folder_lbl.config(wraplength=max(60, event.width - 140))   # Ordnerpfad an die Spaltenbreite anpassen
    left.bind("<Configure>", left_resized, add="+")

    def save_list_width(_event=None):
        try:
            w = left.winfo_width()
        except tk.TclError:
            return
        if w > 50:
            cfg = load_settings()
            if cfg.get("listen_breite") != w:
                cfg["listen_breite"] = w
                save_settings(cfg)

    def sash_drag(event):
        avail = body.winfo_width() - 420
        w = event.x_root - left.winfo_rootx()
        w = max(180, min(w, max(180, avail)))
        if abs(w - left.winfo_width()) >= 2:
            left.configure(width=w)

    sash.bind("<B1-Motion>", sash_drag)
    sash.bind("<ButtonRelease-1>", save_list_width)
    sash.bind("<Enter>", lambda _e: sash_line.config(bg=LINE))
    sash.bind("<Leave>", lambda _e: sash_line.config(bg=BG))
    search_row = tk.Frame(left, bg=PANEL)
    search_row.pack(fill="x", pady=(0, 6))
    search_var = tk.StringVar()
    search_entry = tk.Entry(search_row, textvariable=search_var, bg=BG, fg=FG, insertbackground=FG,
                            relief="flat", highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD,
                            font=(FONT, 10))
    search_entry.pack(side="left", fill="x", expand=True, ipady=4)
    search_clear = tk.Label(search_row, text=" ✕ ", bg=PANEL, fg=DIM, cursor="hand2", font=(FONT, 10))
    search_clear.pack(side="left")
    search_ph = tk.Label(search_entry, text="🔍  Search: player, map, date, #tag, ★ …", bg=BG, fg=EMPTY,
                         font=(FONT, 9))
    search_ph.place(x=6, rely=0.5, anchor="w")
    search_ph.bind("<Button-1>", lambda _e: search_entry.focus_set())
    # Filter: nur Favoriten / nur bestimmte Tags
    flt_list = {"fav": False, "tags": set()}
    filter_row = tk.Frame(left, bg=PANEL)
    filter_row.pack(fill="x", pady=(0, 6))
    btn_text(ttk.Button(filter_row, command=lambda: choose_folder()), "Choose folder…").pack(side="right")

    def flt_btn(text, cmd, tip_text):
        b = tk.Button(filter_row, command=cmd, bg=CARD, fg=FG, activebackground=LINE,
                      activeforeground=FG, relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 9),
                      padx=8, pady=3)
        btn_text(b, text, tip_text=tip_text)
        b.pack(side="left", padx=(0, 6))
        return b

    def toggle_fav_filter():
        flt_list["fav"] = not flt_list["fav"]
        apply_filter()

    def all_tags():
        c = collections.Counter()
        for entry in load_notes().values():
            if isinstance(entry, dict):
                for t in entry.get("tags", []):
                    c[t] += 1
        return sorted(c.items(), key=lambda kv: kv[0].lower())

    def tag_menu():
        m = tk.Menu(root, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD,
                    selectcolor=GOLD)
        tags = all_tags()
        if not tags:
            m.add_command(label="No tags yet – add them with “🏷 Tags & note…” in the overview", state="disabled")
        for t, n in tags:
            var = tk.BooleanVar(value=t in flt_list["tags"])

            def flip(t=t, var=var):
                (flt_list["tags"].add if var.get() else flt_list["tags"].discard)(t)
                apply_filter()
            m.add_checkbutton(label="#%s   (%d)" % (t, n), variable=var, command=flip)
            m._vars = getattr(m, "_vars", []) + [var]
        if flt_list["tags"]:
            m.add_separator()
            m.add_command(label="Show all (clear tag filter)",
                          command=lambda: (flt_list["tags"].clear(), apply_filter()))
        try:
            m.tk_popup(tag_btn.winfo_rootx(), tag_btn.winfo_rooty() + tag_btn.winfo_height())
        finally:
            m.grab_release()
    fav_btn = flt_btn("☆ Favorites", toggle_fav_filter, "Show favorites only")
    tag_btn = flt_btn("🏷 Tags ▾", tag_menu, "Filter by tags")
    folders_btn = flt_btn("📌 Folders ▾", lambda: folders_menu(), "Saved folders – click to switch")
    add_box = tk.Frame(filter_row, bg=PANEL)               # feste Größe = Kästchen von ☆ (im Icons-Modus)
    add_folder_btn = tk.Button(add_box, command=lambda: folder_dialog(), bg=CARD, fg=FG, activebackground=LINE,
                               activeforeground=FG, relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 11),
                               padx=8, pady=0)
    btn_text(add_folder_btn, "＋ Add folder", tip_text="Add a saved folder (path, name, statistics mode)")
    add_folder_btn.pack(fill="both", expand=True)

    def size_add_btn():
        """Dünnes ＋ etwas größer geschrieben, das Kästchen aber exakt so groß wie das von ☆ Favorites."""
        try:
            if icon_mode["on"]:
                root.update_idletasks()
                add_box.config(width=fav_btn.winfo_reqwidth(), height=fav_btn.winfo_reqheight())
                add_box.pack_propagate(False)
            else:
                add_box.pack_propagate(True)
        except tk.TclError:
            pass

    def update_folder_btns():
        """Schaltflächen über der Replay-Liste ein-/ausblenden · 📌 nur, wenn es gespeicherte Ordner gibt."""
        hid = hidden_btns()
        folder_btns.pack_forget()
        if "refresh" not in hid:
            folder_btns.pack(side="right", anchor="n", before=folder_lbl)
        for b_, key_ in ((fav_btn, "favfilter"), (tag_btn, "tagfilter"), (folders_btn, "savedfolders"),
                         (add_box, "addfolder")):
            b_.pack_forget()
            if key_ not in hid and (b_ is not folders_btn or saved_folders()):
                b_.pack(side="left", padx=(0, 6))
        size_add_btn()

    def update_list_btns():
        """Watch/Rename/Delete unter der Replay-Liste ein-/ausblenden; ein einzelner Knopf nutzt die ganze Breite."""
        hid = hidden_btns()
        for b_ in (lwatch_btn, rename_btn, delete_btn):
            b_.grid_remove()
        list_btns.pack_forget()
        low = [b_ for b_, key_ in ((rename_btn, "rename"), (delete_btn, "delete")) if key_ not in hid]
        if "listwatch" not in hid:
            lwatch_btn.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6 if low else 0))
        for i_, b_ in enumerate(low):
            b_.grid(row=1, column=i_, columnspan=1 if len(low) == 2 else 2, sticky="ew", padx=(6 if i_ else 0, 0))
        if low or "listwatch" not in hid:
            list_btns.pack(side="bottom", fill="x", pady=(8, 0), before=keys_lbl)

    def update_buttons():
        """Nach dem Speichern der Settings alles neu ein-/ausblenden."""
        hid = hidden_btns()
        clear = (flt_list["fav"] and "favfilter" in hid) or (flt_list["tags"] and "tagfilter" in hid)
        if "favfilter" in hid:                              # ein unsichtbarer Filter darf nicht aktiv bleiben
            flt_list["fav"] = False
        if "tagfilter" in hid:
            flt_list["tags"].clear()
        update_top_btns()
        update_folder_btns()
        update_list_btns()
        if clear:
            apply_filter()

    def show_filter_state():
        on = flt_list["fav"]
        btn_text(fav_btn, "★ Favorites" if on else "☆ Favorites",
                 tip_text="Favorites only (click to show all)" if on else "Show favorites only")
        fav_btn.config(bg=GOLD if on else CARD, fg="#111111" if on else FG)
        tg = sorted(flt_list["tags"], key=str.lower)
        label = "🏷 Tags ▾" if not tg else "🏷 #%s%s ▾" % (tg[0], " +%d" % (len(tg) - 1) if len(tg) > 1 else "")
        btn_text(tag_btn, label, tip_text="Tag filter: " + ", ".join("#" + t for t in tg) if tg else "Filter by tags")
        tag_btn.config(bg=GOLD if tg else CARD, fg="#111111" if tg else FG)
    lb_box = tk.Frame(left, bg=PANEL)
    lb_box.pack(side="top", fill="both", expand=True)
    lb = tk.Listbox(lb_box, width=10, bg=PANEL, fg=FG, selectbackground=LINE, selectforeground=GOLD,
                    highlightthickness=0, borderwidth=0, activestyle="none", font=(FONT, 10),
                    selectmode="extended", exportselection=False)
    lb_sb = ttk.Scrollbar(lb_box, orient="vertical", command=lb.yview)      # Bildlaufleiste wie in der Übersicht
    lb.configure(yscrollcommand=lb_sb.set)
    lb_sb.pack(side="right", fill="y")
    lb.pack(side="left", fill="both", expand=True)
    list_btns = tk.Frame(left, bg=PANEL)
    list_btns.pack(side="bottom", fill="x", pady=(8, 0))
    list_btns.columnconfigure(0, weight=3)
    list_btns.columnconfigure(1, weight=2)
    lwatch_btn = btn_text(tk.Button(list_btns, command=lambda: watch_replay(), bg="#24502c", fg=FG,
                                    activebackground="#2f6a3a", activeforeground=FG, relief="flat", borderwidth=0,
                                    cursor="hand2", font=(FONT, 10, "bold"), pady=6), "▶  Watch in Warcraft III…")
    rename_btn = btn_text(ttk.Button(list_btns, command=lambda: rename_dialog()), "Rename…")
    delete_btn = btn_text(tk.Button(list_btns, command=lambda: delete_selected(), bg="#5a2626", fg=FG,
                                    activebackground="#7a3030", activeforeground=FG, relief="flat", borderwidth=0,
                                    cursor="hand2", font=(FONT, 10), pady=6), "🗑 Delete…")
    keys_lbl = ttk.Label(left, text="Ctrl/Shift + click: several · Del: delete · Ctrl+F: search", style="Dim.TLabel",
                         background=PANEL, font=(FONT, 8))
    keys_lbl.pack(side="bottom", anchor="w", pady=(4, 0))
    update_list_btns()

    # --- Spieler-Tabs rechts ---
    right = ttk.Frame(body, padding=(4, 0, 0, 0))
    right.pack(side="left", fill="both", expand=True)
    nb = ttk.Notebook(right)
    nb.pack(fill="both", expand=True)
    empty_lbl = tk.Label(nb, text="Select a replay on the left to view it.", bg=BG, fg=DIM, font=(FONT, 12))
    empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
    hint = ttk.Label(right, text="", style="Dim.TLabel", wraplength=800)
    hint.pack(fill="x", pady=(6, 0))

    def refresh_list():
        folder = state["folder"]
        sf = saved_folder_of(folder)
        folder_lbl.config(text=("📌 %s\n%s" % (sf["name"], folder)) if sf and sf.get("name") else folder)
        try:
            btn_text(folders_btn, "📌 %s ▾" % sf["name"] if sf and sf.get("name") else "📌 Folders ▾",
                     tip_text="Saved folders – click to switch")
            folders_btn.config(bg=GOLD if sf else CARD, fg="#111111" if sf else FG)
            update_folder_btns()
        except (NameError, tk.TclError):
            pass
        cfg = load_settings()
        if (cfg.get("letzter_ordner") != folder and os.path.isdir(folder)
                and os.path.normcase(folder) != os.path.normcase(os.path.expanduser("~"))):
            cfg["letzter_ordner"] = folder          # beim nächsten Start wieder diesen Ordner öffnen
            save_settings(cfg)
        files = []
        try:
            for fn in os.listdir(folder):
                if fn.lower().endswith(".w3g"):
                    full = os.path.join(folder, fn)
                    files.append((os.path.getmtime(full), full))
        except OSError:
            pass
        files.sort(reverse=True)
        state["all_files"] = [f for _m, f in files]
        _KEY_CACHE.clear()                          # Dateien können sich geändert haben
        apply_filter()
        root.after(1500, refresh_averages)          # etwas später, damit der Start nicht gebremst wird

    search_names = {}                         # Pfad -> Spielernamen (für nicht umbenannte Replays)

    def search_text(path):
        name = os.path.basename(path)
        nt = note_of(path, cached=True)
        text = name + " " + " ".join("#" + t for t in nt.get("tags", [])) + " " + nt.get("note", "") + \
            (" ★ fav" if nt.get("fav") else "")
        if " vs " not in name:                # Dateiname verrät nichts – Spieler aus dem Replay-Kopf lesen
            if path not in search_names:
                try:
                    rep = Replay(path, header_only=True)
                    search_names[path] = " ".join(p.name for p in rep.players) + " " + (rep.map_name or "")
                except Exception:  # noqa: BLE001
                    search_names[path] = ""
            text += " " + search_names[path]
        return text.lower()

    avg_job = {"running": False, "again": False, "result": None}

    def refresh_averages():
        """Eigene Durchschnittswerte im Hintergrund berechnen (für den Vergleich in der Übersicht)."""
        if avg_job["running"]:
            avg_job["again"] = True
            return
        paths = list(state.get("all_files", []))
        me_name = load_settings().get("eigener_name", "").strip()
        if not paths or not me_name:
            return
        avg_job["running"] = True
        import threading

        def work():
            try:
                sums = collect_summaries(paths, background=True)
                modes = {s_["mode"] for s_ in sums}
                avg_job["result"] = {m: my_averages(sums, me_name, m) for m in modes}
            except Exception as e:  # noqa: BLE001
                log_error("Averages: %s" % e)
                avg_job["result"] = None
            finally:
                avg_job["running"] = False

        def check():
            if avg_job["running"]:
                root.after(500, check)
                return
            if avg_job["result"] is not None:
                changed = avg_job["result"] != state.get("averages")
                state["averages"] = avg_job["result"]
                if changed and state.get("replay"):
                    render(keep_hint=True)
            if avg_job["again"]:
                avg_job["again"] = False
                refresh_averages()
        threading.Thread(target=work, daemon=True).start()
        root.after(500, check)

    def apply_filter(*_a):
        """Liste nach dem Suchtext filtern (alle Wörter müssen vorkommen, Groß/klein egal)."""
        words = search_var.get().lower().split()
        search_ph.place_forget() if search_var.get() or root.focus_get() == search_entry else \
            search_ph.place(x=6, rely=0.5, anchor="w")
        search_clear.config(fg=FG if words else DIM)
        keep = {state["files"][i] for i in lb.curselection() if i < len(state["files"])}
        allf = state.get("all_files", [])
        state["files"] = [f for f in allf if all(w in search_text(f) for w in words)] if words else list(allf)
        if flt_list["fav"]:
            state["files"] = [f for f in state["files"] if note_of(f, cached=True).get("fav")]
        if flt_list["tags"]:                    # mindestens einer der gewählten Tags
            state["files"] = [f for f in state["files"]
                              if flt_list["tags"] & set(note_of(f, cached=True).get("tags", []))]
        show_filter_state()
        lb.delete(0, "end")
        for i, f in enumerate(state["files"]):
            nt = note_of(f, cached=True)
            mark = ("★ " if nt.get("fav") else "") + ("🏷 " if nt.get("tags") or nt.get("note") else "")
            lb.insert("end", mark + os.path.basename(f))
            if nt.get("fav"):
                lb.itemconfig(i, fg=GOLD)
            if f in keep:
                lb.selection_set(i)
        if words or flt_list["fav"] or flt_list["tags"]:
            hint.config(text="Filter: %d of %d replays" % (len(state["files"]), len(allf)))

    _search_job = {"id": None}

    def search_changed(*_a):                  # kurz warten, damit nicht bei jedem Buchstaben neu gefiltert wird
        if _search_job["id"]:
            root.after_cancel(_search_job["id"])
        _search_job["id"] = root.after(150, apply_filter)

    def clear_search(_e=None):
        search_var.set("")
        apply_filter()
        hint.config(text="")
        lb.focus_set()

    search_var.trace_add("write", search_changed)
    search_entry.bind("<Escape>", clear_search)
    search_entry.bind("<FocusIn>", lambda _e: search_ph.place_forget())
    search_entry.bind("<FocusOut>", lambda _e: apply_filter() if not search_var.get() else None)
    search_entry.bind("<Down>", lambda _e: (lb.focus_set(), lb.selection_clear(0, "end"), lb.selection_set(0),
                                            on_select()) if state["files"] else None)
    search_clear.bind("<Button-1>", clear_search)
    root.bind_all("<Control-f>", lambda _e: (search_entry.focus_set(), search_entry.select_range(0, "end")))

    def load(path):
        try:
            rep = Replay(path)
        except Exception as e:  # noqa: BLE001 – Fehler dem Nutzer zeigen
            messagebox.showerror("Replay could not be read", "%s\n\n%s" % (os.path.basename(path), e),
                                 parent=root)
            return
        state["replay"] = rep
        state["new_replay"] = True
        mark_in_list(path)
        render()

    def mark_in_list(path):
        """Geöffnetes Replay links in der Liste markieren (ohne erneut zu laden)."""
        try:
            norm = os.path.normcase(os.path.abspath(path))
            idx = next((i for i, f in enumerate(state["files"]) if os.path.normcase(os.path.abspath(f)) == norm),
                       None)
            if idx is None:                                 # Replay aus einem anderen Ordner -> nichts markieren
                lb.selection_clear(0, "end")
                return
            if idx in lb.curselection():                    # schon markiert (auch Mehrfachauswahl) -> lassen
                return
            lb.selection_clear(0, "end")
            lb.selection_set(idx)
            lb.activate(idx)
            lb.see(idx)
        except tk.TclError:
            pass

    def load_front(path):
        """Replay im Hauptfenster öffnen und das Hauptfenster nach vorne holen (sonst liegt es verdeckt)."""
        load(path)
        try:
            if root.state() == "iconic":
                root.deiconify()
            root.lift()
            root.focus_force()
        except tk.TclError:
            pass

    def reload_list():
        """Ordner neu einlesen; die Auswahl und das geöffnete Replay bleiben markiert."""
        keep = {state["files"][i] for i in lb.curselection() if i < len(state["files"])}
        if state["replay"]:
            keep.add(state["replay"].path)
        before = len(state["files"])
        refresh_list()
        for i, f in enumerate(state["files"]):
            if f in keep:
                lb.selection_set(i)
        diff = len(state["files"]) - before
        hint.config(text="Replay folder refreshed – %d replays%s." % (
            len(state["files"]), " (%+d)" % diff if diff else ""))

    root.bind("<F5>", lambda _e: reload_list())

    def open_file():
        start = load_settings().get("dialog_replay")      # eigener „zuletzt“-Ordner für Open replay
        path = filedialog.askopenfilename(parent=root, title="Open replay",
                                          initialdir=start if start and os.path.isdir(start) else state["folder"],
                                          filetypes=[("Warcraft III Replay", "*.w3g"), ("All files", "*.*")])
        if path:                                    # nur dieses Replay anzeigen – der Ordner links bleibt
            c = load_settings()
            c["dialog_replay"] = os.path.dirname(path)
            save_settings(c)
            load(path)

    def choose_folder():
        start = load_settings().get("dialog_ordner")      # eigener „zuletzt“-Ordner für Choose folder
        d = filedialog.askdirectory(parent=root, title="Choose replay folder",
                                    initialdir=start if start and os.path.isdir(start) else state["folder"])
        if d:
            c = load_settings()
            c["dialog_ordner"] = os.path.dirname(os.path.normpath(d)) or d     # übergeordneter Ordner
            save_settings(c)
            state["folder"] = d
            refresh_list()

    def on_select(_e=None):
        sel = lb.curselection()
        if len(sel) == 1:                     # bei Mehrfachauswahl nicht ständig neu laden
            load(state["files"][sel[0]])

    def delete_selected(_event=None):
        paths = [state["files"][i] for i in lb.curselection() if i < len(state["files"])]
        if not paths:
            messagebox.showinfo("Delete replays", "Please select one or more replays on the left.", parent=root)
            return "break"
        names = [os.path.basename(p) for p in paths]
        listing = "\n".join(names[:12]) + ("\n… and %d more" % (len(names) - 12) if len(names) > 12 else "")
        where = "moved to the Recycle Bin" if sys.platform.startswith("win") else "permanently deleted"
        if not messagebox.askyesno(
                "Delete replays",
                "Really delete %s?\n\n%s\n\nThe files will be %s." % (
                    "this replay" if len(paths) == 1 else "these %d replays" % len(paths), listing, where),
                icon="warning", default="no", parent=root):
            return "break"
        first = min(lb.curselection())
        failed = move_to_recycle_bin(paths)
        removed = [p for p in paths if p not in failed]
        if state["replay"] and state["replay"].path in removed:
            state["replay"] = None
            set_info("")
            render()
        refresh_list()
        if state["files"]:
            i = min(first, len(state["files"]) - 1)
            lb.selection_set(i)
            lb.see(i)
        msg = "%d replay%s %s." % (len(removed), "" if len(removed) == 1 else "s", where)
        hint.config(text=msg)
        if failed:
            messagebox.showwarning("Delete replays", msg + "\n\nNot deleted (maybe opened by WC3):\n" +
                                   "\n".join(os.path.basename(p) for p in failed[:15]), parent=root)
        return "break"

    lb.bind("<Delete>", delete_selected)

    def watch_replay(_event=None, path=None):
        if path is None:
            sel = [state["files"][i] for i in lb.curselection() if i < len(state["files"])]
            path = sel[0] if len(sel) == 1 else (state["replay"].path if state["replay"] and not sel else None)
        if not path:
            messagebox.showinfo("Watch replay", "Please select exactly one replay on the left.", parent=root)
            return "break"
        if not messagebox.askyesno(
                "Watch replay",
                "Do you really want to watch this replay in Warcraft III?\n\n%s\n\n"
                "Warcraft III will be started. If the game is already running, close it first." %
                os.path.basename(path), icon="question", default="no", parent=root):
            return "break"
        exe = find_wc3_exe()
        if not exe:
            messagebox.showinfo("Watch replay", "Warcraft III could not be found automatically.\n\n"
                                "Please select „Warcraft III.exe“ once (usually in\n"
                                "C:\\Program Files (x86)\\Warcraft III\\_retail_\\x86_64).", parent=root)
            exe = filedialog.askopenfilename(parent=root, title="Select Warcraft III.exe",
                                             filetypes=[("Warcraft III", "*.exe")])
            if not exe:
                return "break"
            cfg = load_settings()
            cfg["wc3_exe"] = exe
            save_settings(cfg)
        ok, msg = start_replay(exe, path)
        if ok:
            hint.config(text="Warcraft III is starting the replay …")
        else:
            messagebox.showerror("Watch replay", msg, parent=root)
        return "break"


    def toggle_fav(paths, on):
        for p_ in paths:
            set_note(p_, fav=on)
        apply_filter()
        if state.get("replay") and state["replay"].path in paths:
            render(keep_hint=True)

    def notes_dialog(path):
        nt = note_of(path)
        win = tk.Toplevel(root)
        win.title("Tags & note – %s" % os.path.basename(path))
        place(win, 560, 360)
        win.configure(bg=BG)
        frm = tk.Frame(win, bg=BG, padx=16, pady=14)
        frm.pack(fill="both", expand=True)
        fav_var = tk.BooleanVar(value=bool(nt.get("fav")))
        ttk.Checkbutton(frm, text="★ Favorite", variable=fav_var).pack(anchor="w")
        tk.Label(frm, text="Tags (separated by commas, e.g. good game, rush, learn)", bg=BG, fg=DIM,
                 font=(FONT, 9)).pack(anchor="w", pady=(10, 2))
        tag_var = tk.StringVar(value=", ".join(nt.get("tags", [])))
        tk.Entry(frm, textvariable=tag_var, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                 font=(FONT, 10)).pack(fill="x", ipady=4)
        tk.Label(frm, text="Note", bg=BG, fg=DIM, font=(FONT, 9)).pack(anchor="w", pady=(10, 2))
        txt = tk.Text(frm, height=6, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 10),
                      wrap="word")
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", nt.get("note", ""))

        def save():
            tags = [t.strip().lstrip("#") for t in tag_var.get().split(",") if t.strip().lstrip("#")]
            set_note(path, fav=bool(fav_var.get()), tags=tags, note=txt.get("1.0", "end").strip())
            win.destroy()
            apply_filter()
            if state.get("replay") and state["replay"].path == path:
                render(keep_hint=True)
        btns = tk.Frame(frm, bg=BG)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="Save", command=save).pack(side="right")
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))

    def chat_search_dialog():
        paths = list(state.get("all_files") or state["files"])
        if not paths:
            messagebox.showinfo("Search chats", "There are no replays in the selected folder.", parent=root)
            return
        win = tk.Toplevel(root)
        win.title("Search chats – %s" % state["folder"])
        place(win, 1000, 620)
        win.configure(bg=BG)
        msg = tk.Label(win, text="", bg=BG, fg=DIM, font=(FONT, 9), anchor="w", padx=14)
        msg.pack(fill="x", pady=(10, 0))

        def progress(i, n):
            msg.config(text="Reading replays … %d / %d" % (i, n))
            win.update()
        sums = collect_summaries(paths, progress)
        bar = tk.Frame(win, bg=BG, padx=14, pady=8)
        bar.pack(fill="x")
        q = tk.StringVar()
        ent = tk.Entry(bar, textvariable=q, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                       highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD, font=(FONT, 11))
        ent.pack(fill="x", ipady=5)
        ent.focus_set()
        tv = ttk.Treeview(win, columns=("time", "who", "text"), show="tree headings")
        tv.heading("#0", text="Replay")
        tv.column("#0", width=300)
        for c, label, wd in (("time", "Time", 60), ("who", "Player", 130), ("text", "Message", 480)):
            tv.heading(c, text=label)
            tv.column(c, width=wd, anchor="e" if c == "time" else "w")
        tv.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        paths_of = {}

        def run(*_a):
            words = q.get().lower().split()
            tv.delete(*tv.get_children())
            paths_of.clear()
            n = 0
            for s_ in sorted(sums, key=lambda x: x["date"], reverse=True):
                for t, who, _mode, text in s_.get("chat") or []:
                    if words and not all(w in (text + " " + who).lower() for w in words):
                        continue
                    iid = tv.insert("", "end", text=os.path.basename(s_["path"]),
                                    values=(fmt_time(t), who.split("#")[0], text))
                    paths_of[iid] = s_["path"]
                    n += 1
                    if n >= 2000:
                        break
            msg.config(text="%d messages found in %d replays%s" % (
                n, len(sums), "" if words else "  ·  type to search (player or text)"))
        job = {"id": None}

        def later(*_a):
            if job["id"]:
                win.after_cancel(job["id"])
            job["id"] = win.after(200, run)
        q.trace_add("write", later)

        def open_game(_e=None):
            sel = tv.selection()
            if sel and sel[0] in paths_of:
                load(paths_of[sel[0]])
        tv.bind("<Double-1>", open_game)
        tk.Label(win, text="Double-click a message to open the replay", bg=BG, fg=EMPTY,
                 font=(FONT, 8)).pack(pady=(0, 8))
        run()

    def duplicates_dialog():
        paths = list(state.get("all_files") or state["files"])
        if not paths:
            return
        hint.config(text="Looking for duplicate replays …")
        root.update_idletasks()
        groups = find_duplicates(collect_summaries(paths))
        hint.config(text="")
        if not groups:
            messagebox.showinfo("Duplicate replays", "No duplicate replays found – every game is there only once.",
                                parent=root)
            return
        win = tk.Toplevel(root)
        win.title("Duplicate replays (%d games)" % len(groups))
        place(win, 900, 520)
        win.configure(bg=BG)
        tk.Label(win, text="These files contain the same game. Selected files (✓) can be moved to the "
                           "Recycle Bin – the renamed copy is kept by default.", bg=BG, fg=DIM, font=(FONT, 9),
                 wraplength=860, justify="left").pack(anchor="w", padx=14, pady=(12, 6))
        tv = ttk.Treeview(win, columns=("size", "mark"), show="tree headings", selectmode="none")
        tv.heading("#0", text="File")
        tv.column("#0", width=640)
        tv.heading("size", text="Size")
        tv.column("size", width=90, anchor="e")
        tv.heading("mark", text="Delete")
        tv.column("mark", width=70, anchor="center")
        tv.pack(fill="both", expand=True, padx=14)
        marked, path_of = set(), {}
        for g in groups:
            g = sorted(g, key=lambda s_: (" vs " not in os.path.basename(s_["path"]), s_["path"]))
            parent = tv.insert("", "end", text="%s  ·  %s" % (g[0]["date"].replace("T", " "), g[0]["map"]),
                               open=True)
            for k, s_ in enumerate(g):
                try:
                    size = "%d KB" % (os.path.getsize(s_["path"]) // 1024)
                except OSError:
                    size = "?"
                iid = tv.insert(parent, "end", text=os.path.basename(s_["path"]), values=(size, "✓" if k else ""))
                path_of[iid] = s_["path"]
                if k:
                    marked.add(iid)

        def toggle(e):
            iid = tv.identify_row(e.y)
            if iid in path_of:
                if iid in marked:
                    marked.discard(iid)
                else:
                    marked.add(iid)
                tv.set(iid, "mark", "✓" if iid in marked else "")
        tv.bind("<Button-1>", toggle)

        def delete():
            files = [path_of[i] for i in marked]
            if not files:
                return
            if not messagebox.askyesno("Duplicate replays", "Move %d file(s) to the Recycle Bin?" % len(files),
                                       icon="warning", default="no", parent=win):
                return
            failed = move_to_recycle_bin(files)
            win.destroy()
            refresh_list()
            hint.config(text="%d duplicate replay(s) moved to the Recycle Bin." % (len(files) - len(failed)))
        btns = tk.Frame(win, bg=BG, padx=14, pady=10)
        btns.pack(fill="x")
        ttk.Button(btns, text="Move selected to Recycle Bin", command=delete).pack(side="right")
        ttk.Button(btns, text="Close", command=win.destroy).pack(side="right", padx=(0, 6))

    def add_plus_entry(menu):
        """Menüeintrag „Add folder…“ (ohne Plus-Zeichen – im Menü ist es kaum zu erkennen)."""
        menu.add_command(label="Add folder…", command=lambda: folder_dialog())

    def switch_folder(path):
        if not os.path.isdir(path):
            messagebox.showwarning("Saved folders", "This folder does not exist (anymore):\n%s" % path,
                                   parent=root)
            return
        state["folder"] = path
        refresh_list()

    def add_folder_entries(menu, with_add=True):
        """Gespeicherte Ordner (+ Hinzufügen) und Bearbeiten/Entfernen in ein Menü schreiben."""
        cur = saved_folder_of(state["folder"])
        lst = saved_folders()
        for f in lst:
            mark = "● " if f is cur or (cur and f["pfad"] == cur["pfad"]) else "    "
            menu.add_command(label="%s%s%s" % (mark, f.get("name") or f["pfad"], "   👁" if f.get("neutral") else ""),
                             command=lambda p_=f["pfad"]: switch_folder(p_))
        if lst and (with_add or cur):
            menu.add_separator()
        if with_add:
            add_plus_entry(menu)
        if cur:
            menu.add_command(label="✎ Edit “%s”…" % (cur.get("name") or "folder"),
                             command=lambda: folder_dialog(cur))
            menu.add_command(label="✕ Remove “%s” from the list" % (cur.get("name") or "folder"),
                             command=lambda: remove_saved_folder(cur))

    def folders_menu():
        menu = tk.Menu(root, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
        add_folder_entries(menu)
        try:
            menu.tk_popup(folders_btn.winfo_rootx(), folders_btn.winfo_rooty() + folders_btn.winfo_height())
        finally:
            menu.grab_release()

    def remove_saved_folder(entry):
        if not messagebox.askyesno("Saved folders", "Remove “%s” from the saved folders?\n\nThe folder and its "
                                   "replays stay untouched." % (entry.get("name") or entry["pfad"]), parent=root):
            return
        c = load_settings()
        c["ordner_liste"] = [f for f in saved_folders(c) if os.path.normcase(f["pfad"]) !=
                             os.path.normcase(entry["pfad"])]
        save_settings(c)
        refresh_list()

    def folder_dialog(entry=None):
        """Ordner dauerhaft speichern: Pfad, Name und ob die Statistik im Neutral mode startet."""
        win = tk.Toplevel(root)
        win.title("Edit saved folder" if entry else "Add folder")
        win.configure(bg=BG)
        win.transient(root)
        place(win, 560, 300)
        f = tk.Frame(win, bg=BG, padx=16, pady=14)
        f.pack(fill="both", expand=True)
        path_var = tk.StringVar(value=entry["pfad"] if entry else state["folder"])
        name_var = tk.StringVar(value=entry.get("name", "") if entry else "")
        neutral_var = tk.BooleanVar(value=bool(entry.get("neutral")) if entry else False)
        tk.Label(f, text="Folder", bg=BG, fg=FG, font=(FONT, 10, "bold")).grid(row=0, column=0, sticky="w")
        pe = tk.Entry(f, textvariable=path_var, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                      highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD, font=(FONT, 10), width=52)
        pe.grid(row=1, column=0, sticky="ew", ipady=3)

        def browse():
            start = path_var.get() if os.path.isdir(path_var.get()) else state["folder"]
            d = filedialog.askdirectory(parent=win, initialdir=start, title="Choose folder")
            if d:
                path_var.set(os.path.normpath(d))
                if not name_var.get().strip():
                    name_var.set(os.path.basename(os.path.normpath(d)))
        ttk.Button(f, text="Browse…", command=browse).grid(row=1, column=1, padx=(8, 0))
        tk.Label(f, text="Name", bg=BG, fg=FG, font=(FONT, 10, "bold")).grid(row=2, column=0, sticky="w",
                                                                             pady=(12, 0))
        ne = tk.Entry(f, textvariable=name_var, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                      highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD, font=(FONT, 10), width=30)
        ne.grid(row=3, column=0, sticky="w", ipady=3)
        tk.Label(f, text="Statistics", bg=BG, fg=FG, font=(FONT, 10, "bold")).grid(row=4, column=0, sticky="w",
                                                                                   pady=(12, 0))
        ttk.Checkbutton(f, text="👁 Start the statistics in neutral mode (e.g. for replays of pros)",
                        variable=neutral_var).grid(row=5, column=0, columnspan=2, sticky="w")
        err = tk.Label(f, text="", bg=BG, fg=LOSS, font=(FONT, 9))
        err.grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
        f.columnconfigure(0, weight=1)

        def save():
            path = os.path.normpath(path_var.get().strip().strip('"'))
            if not path_var.get().strip() or not os.path.isdir(path):
                err.config(text="Please choose an existing folder.")
                return
            name = name_var.get().strip() or os.path.basename(path) or path
            c = load_settings()
            lst = [f_ for f_ in saved_folders(c) if os.path.normcase(os.path.normpath(f_["pfad"])) not in (
                os.path.normcase(path), os.path.normcase(os.path.normpath(entry["pfad"])) if entry else "")]
            new = {"name": name, "pfad": path, "neutral": bool(neutral_var.get())}
            if entry:                                       # beim Bearbeiten an derselben Stelle lassen
                old = [os.path.normcase(os.path.normpath(f_["pfad"])) for f_ in saved_folders(c)]
                key = os.path.normcase(os.path.normpath(entry["pfad"]))
                lst.insert(old.index(key) if key in old else len(lst), new)
            else:
                lst.append(new)
            c["ordner_liste"] = lst
            save_settings(c)
            win.destroy()
            switch_folder(path)
        foot = tk.Frame(win, bg=BG, padx=16, pady=10)
        foot.pack(fill="x", side="bottom")
        ttk.Button(foot, text="Save", command=save).pack(side="right")
        ttk.Button(foot, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        win.bind("<Return>", lambda _e: save())
        win.bind("<Escape>", lambda _e: win.destroy())
        ne.focus_set()

    def list_menu(event):
        idx = lb.nearest(event.y)
        if idx >= 0 and idx not in lb.curselection():
            lb.selection_clear(0, "end")
            lb.selection_set(idx)
        menu = tk.Menu(root, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
        menu.add_command(label="▶ Watch in Warcraft III…", command=watch_replay)
        menu.add_separator()
        sel_paths = [state["files"][i] for i in lb.curselection() if i < len(state["files"])]
        all_fav = bool(sel_paths) and all(note_of(p_).get("fav") for p_ in sel_paths)
        menu.add_command(label="☆ Remove favorite" if all_fav else "★ Mark as favorite",
                         command=lambda: toggle_fav(sel_paths, not all_fav))
        if len(sel_paths) == 1:
            menu.add_command(label="🏷 Tags & note…", command=lambda: notes_dialog(sel_paths[0]))
        menu.add_command(label="📂 Show in Explorer", command=lambda: show_in_explorer(sel_paths))
        menu.add_separator()
        menu.add_command(label="Rename selected…", command=rename_dialog)
        menu.add_command(label="Delete selected…   (Del)", command=delete_selected)
        menu.add_separator()
        menu.add_command(label="Select all", command=lambda: lb.selection_set(0, "end"))
        menu.add_command(label="Find duplicate replays…", command=lambda: duplicates_dialog())
        menu.add_separator()
        if saved_folders():                         # Untermenü nur mit gespeicherten Ordnern, „Add“ steht darunter
            sub = tk.Menu(menu, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
            add_folder_entries(sub, with_add=False)
            menu.add_cascade(label="📌 Saved folders", menu=sub)
        add_plus_entry(menu)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    lb.bind("<Button-3>", list_menu)
    lb.bind("<Control-a>", lambda _e: (lb.selection_set(0, "end"), "break")[1])

    def rename_dialog():
        paths = [state["files"][i] for i in lb.curselection()]
        if not paths:
            messagebox.showinfo("Rename replays", "Please select one or more replays on the left.", parent=root)
            return
        settings = load_settings()
        win = tk.Toplevel(root)
        win.title("Rename replays (%d)" % len(paths))
        place(win, 1000, 700)
        win.configure(bg=BG)

        form = tk.Frame(win, bg=BG, padx=14, pady=10)
        form.pack(fill="x")
        tpl = tk.StringVar(value=current_template(settings))
        me = tk.StringVar(value=settings.get("eigener_name", ""))
        sep_var = tk.StringVar(value=settings.get("vorlage_trenner", " - "))
        labels = dict(NAME_PARTS)

        # --- Baukasten: Bausteine per Drag & Drop anordnen ---
        tk.Label(form, text="Name parts", bg=BG, fg=DIM).grid(row=0, column=0, sticky="nw", pady=(8, 0))
        bar = tk.Frame(form, bg=PANEL, highlightthickness=1, highlightbackground=LINE, height=40)
        bar.grid(row=0, column=1, sticky="we", padx=8)
        btns_r = tk.Frame(form, bg=BG)
        btns_r.grid(row=0, column=2, sticky="n")
        ttk.Button(btns_r, text="Standard", command=lambda: set_parts_from(DEFAULT_TEMPLATE, True)).pack(fill="x")
        ttk.Button(btns_r, text="Clear", command=lambda: (parts.clear(), parts_changed())).pack(fill="x", pady=(4, 0))
        tk.Label(form, text="Available", bg=BG, fg=DIM).grid(row=1, column=0, sticky="nw", pady=(10, 0))
        pal = tk.Frame(form, bg=BG, height=30)
        pal.grid(row=1, column=1, sticky="we", padx=8, pady=(8, 0))
        tk.Label(form, text="Drag parts into the bar or click them to add · drag inside the bar to reorder · "
                            "drag out of the bar or click × to remove", bg=BG, fg=EMPTY,
                 font=(FONT, 8)).grid(row=2, column=1, sticky="w", padx=8, pady=(4, 0))
        sep_row = tk.Frame(form, bg=BG)
        sep_row.grid(row=3, column=1, sticky="w", padx=8, pady=(8, 0))
        tk.Label(form, text="Separator", bg=BG, fg=DIM).grid(row=3, column=0, sticky="w", pady=(8, 0))
        for val, txt in ((" - ", "  -  "), ("_", "  _  "), (" ", " space "), (" · ", "  ·  ")):
            tk.Radiobutton(sep_row, text=txt, value=val, variable=sep_var, bg=BG, fg=FG, selectcolor=CARD,
                           activebackground=BG, activeforeground=GOLD, indicatoron=False, relief="flat",
                           borderwidth=0, padx=8, pady=2, font=(FONT, 10, "bold"),
                           command=lambda: parts_changed()).pack(side="left", padx=(0, 6))
        tk.Label(form, text="Template", bg=BG, fg=DIM).grid(row=4, column=0, sticky="w", pady=(10, 0))
        ttk.Entry(form, textvariable=tpl, width=70).grid(row=4, column=1, sticky="we", padx=8, pady=(10, 0))
        tk.Label(form, text="Your name", bg=BG, fg=DIM).grid(row=5, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(form, textvariable=me, width=30).grid(row=5, column=1, sticky="w", padx=8, pady=(6, 0))
        tk.Label(form, text="optional – your team is then always listed first", bg=BG,
                 fg=EMPTY, font=(FONT, 8)).grid(row=6, column=1, sticky="w", padx=8)
        tk.Label(form, text=TEMPLATE_HELP, bg=BG, fg=EMPTY, font=(FONT, 8), wraplength=900,
                 justify="left").grid(row=7, column=0, columnspan=3, sticky="w", pady=(6, 0))
        form.columnconfigure(1, weight=1)

        parts = []                      # Reihenfolge der Bausteine in der Leiste
        busy = {"sync": False}

        def build_template():
            sep = sep_var.get()
            out = ""
            for i, k in enumerate(parts):
                if i:
                    out += " " if parts[i - 1] in ("date", "date_eu", "date_us") and k == "time" else sep
                out += "{%s}" % k
            return out

        def parts_changed():
            busy["sync"] = True
            tpl.set(build_template())
            busy["sync"] = False
            draw_bar()

        def set_parts_from(text, write=False):
            parts[:] = [k for k in re.findall(r"\{(\w+)\}", text) if k in labels]
            for v in (" - ", "_", " · "):        # Trenner aus der Vorlage übernehmen
                if v.strip() and v.strip() in re.sub(r"\{\w+\}", "", text):
                    sep_var.set(v)
                    break
            if write:
                parts_changed()
            else:
                draw_bar()

        def tpl_edited(*_a):
            if not busy["sync"]:
                set_parts_from(tpl.get())

        drag = {"src": None, "key": None, "idx": None, "moved": False, "ghost": None, "x0": 0, "y0": 0}
        marker = tk.Frame(bar, bg=GOLD, width=3)
        chips = []

        def chip(parent, key, in_bar):
            f = tk.Frame(parent, bg=CARD if in_bar else LINE, padx=8, pady=3, cursor="fleur")
            lab = tk.Label(f, text=labels.get(key, key), bg=f["bg"], fg=GOLD if in_bar else FG,
                           font=(FONT, 10, "bold" if in_bar else "normal"), cursor="fleur")
            lab.pack(side="left")
            widgets = [f, lab]
            if in_bar:
                x = tk.Label(f, text=" ×", bg=f["bg"], fg=DIM, cursor="hand2", font=(FONT, 10))
                x.pack(side="left")
                x.bind("<Button-1>", lambda _e, k=key: (parts.remove(k), parts_changed()) if k in parts else None)
            for w_ in widgets:
                w_.bind("<ButtonPress-1>", lambda e, k=key, b=in_bar: drag_start(e, k, b))
                w_.bind("<B1-Motion>", drag_move)
                w_.bind("<ButtonRelease-1>", drag_end)
            return f

        def flow(container, widgets, pad=6):
            """Bausteine wie Text umbrechen (place), Höhe des Behälters anpassen."""
            off = 6 if container is bar else 0
            width = max(container.winfo_width(), 300) - 2 * off - 4
            x = y = 0
            row_h = 0
            for w_ in widgets:
                ww, hh = w_.winfo_reqwidth(), w_.winfo_reqheight()
                if x and x + ww > width:
                    x, y = 0, y + row_h + pad
                    row_h = 0
                w_.place(x=x + off, y=y + off)
                x += ww + pad
                row_h = max(row_h, hh)
            container.configure(height=max(y + row_h, 26) + 2 * off)

        def draw_bar():
            for c in chips:
                c.destroy()
            chips.clear()
            for k in parts:
                chips.append(chip(bar, k, True))
            if not parts:
                chips.append(tk.Label(bar, text="Drop parts here", bg=PANEL, fg=EMPTY, font=(FONT, 9)))
            for w_ in pal.winfo_children():
                w_.destroy()
            pal_chips = [chip(pal, k, False) for k, _l in NAME_PARTS if k not in parts]
            win.update_idletasks()
            flow(bar, chips)
            flow(pal, pal_chips)
        bar.bind("<Configure>", lambda _e: flow(bar, chips) if chips else None, add="+")
        pal.bind("<Configure>", lambda _e: flow(pal, pal.winfo_children()), add="+")

        def over_bar(e):
            bx, by = bar.winfo_rootx(), bar.winfo_rooty()
            return bx - 20 <= e.x_root <= bx + bar.winfo_width() + 20 and by - 25 <= e.y_root <= by + bar.winfo_height() + 25

        def target_index(e):
            pos = 0
            for i, _k in enumerate(parts):
                c = chips[i]
                top_, bot = c.winfo_rooty(), c.winfo_rooty() + c.winfo_height()
                mid = c.winfo_rootx() + c.winfo_width() / 2
                if e.y_root > bot + 3 or (e.y_root >= top_ - 3 and e.x_root > mid):
                    pos = i + 1
            return pos

        def drag_start(e, key, in_bar):
            drag.update(src="bar" if in_bar else "pal", key=key, moved=False, x0=e.x_root, y0=e.y_root,
                        idx=parts.index(key) if in_bar and key in parts else None)

        def drag_move(e):
            if not drag["key"]:
                return
            if not drag["moved"] and abs(e.x_root - drag["x0"]) + abs(e.y_root - drag["y0"]) < 6:
                return
            drag["moved"] = True
            if drag["ghost"] is None:
                drag["ghost"] = tk.Label(win, text=labels.get(drag["key"], drag["key"]), bg=GOLD, fg="#111111",
                                         font=(FONT, 10, "bold"), padx=8, pady=3)
            drag["ghost"].place(x=e.x_root - win.winfo_rootx() + 12, y=e.y_root - win.winfo_rooty() + 8)
            drag["ghost"].lift()
            if over_bar(e) and parts:
                i = target_index(e)
                if i < len(chips):
                    x, y_ = chips[i].winfo_x() - 4, chips[i].winfo_y()
                else:
                    x, y_ = chips[-1].winfo_x() + chips[-1].winfo_width() + 2, chips[-1].winfo_y()
                marker.place(x=x, y=y_, height=chips[0].winfo_height())
                marker.lift()
            else:
                marker.place_forget()

        def drag_end(e):
            key, src = drag["key"], drag["src"]
            if drag["ghost"] is not None:
                drag["ghost"].destroy()
            marker.place_forget()
            moved = drag["moved"]
            drag.update(key=None, ghost=None, moved=False)
            if not key:
                return
            if not moved:                               # einfacher Klick
                if src == "pal" and key not in parts:
                    parts.append(key)
                    parts_changed()
                return
            if over_bar(e):
                i = target_index(e)
                if src == "bar" and key in parts:
                    old = parts.index(key)
                    parts.remove(key)
                    if i > old:
                        i -= 1
                if key not in parts:
                    parts.insert(i, key)
            elif src == "bar" and key in parts:         # aus der Leiste gezogen -> entfernen
                parts.remove(key)
            parts_changed()

        set_parts_from(tpl.get())

        frame = tk.Frame(win, bg=BG, padx=14)
        frame.pack(fill="both", expand=True)
        tv = ttk.Treeview(frame, columns=("new",), show="headings")   # nur der neue Name (keine Doppelung)
        tv.heading("new", text="Preview – new file name")
        tv.column("new", width=920)
        tv.tag_configure("same", foreground=DIM)
        tv.tag_configure("bad", foreground=LOSS)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        status = tk.Label(win, text="", bg=BG, fg=DIM, anchor="w", padx=14)
        status.pack(fill="x", pady=(6, 0))
        plan_box = {"plan": []}

        def preview(*_a):
            plan = plan_renames(paths, tpl.get(), me.get())
            plan_box["plan"] = plan
            tv.delete(*tv.get_children())
            bad = 0
            same = 0
            for old, new, err in plan:
                if new is None:
                    tv.insert("", "end", values=("⚠ %s – %s" % (os.path.basename(old), err),), tags=("bad",))
                elif os.path.normcase(new) == os.path.normcase(old):
                    tv.insert("", "end", values=("%s   (already named like this)" % os.path.basename(new),),
                              tags=("same",))
                    same += 1
                else:
                    tv.insert("", "end", values=(os.path.basename(new),))
                bad += new is None
            status.config(text="%d files%s%s" % (len(plan), " · %d unchanged" % same if same else "",
                                                 " · %d will be skipped" % bad if bad else ""))

        def run():
            done, errors = apply_renames(plan_box["plan"])
            save_settings(dict(load_settings(), vorlage=tpl.get(), vorlage_trenner=sep_var.get(),
                               eigener_name=me.get()))
            renamed = {os.path.normcase(o): n for o, n in done}
            cur = state["replay"]
            if cur and os.path.normcase(cur.path) in renamed:
                cur.path = renamed[os.path.normcase(cur.path)]
            refresh_list()
            for i, f in enumerate(state["files"]):
                if f in renamed.values():
                    lb.selection_set(i)
            win.destroy()
            msg = "%d replays renamed." % len(done)
            if errors:
                messagebox.showwarning("Rename replays", msg + "\n\nNot renamed:\n" + "\n".join(errors[:15]),
                                       parent=root)
            hint.config(text=msg)

        foot = tk.Frame(win, bg=BG, padx=14, pady=10)
        foot.pack(fill="x")
        ttk.Button(foot, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(foot, text="Rename", command=run).pack(side="right", padx=(0, 6))
        tpl.trace_add("write", preview)
        tpl.trace_add("write", tpl_edited)
        me.trace_add("write", preview)
        preview()

    lb.bind("<<ListboxSelect>>", on_select)

    def make_copyable(txt):
        """Textfeld: gut sichtbare Markierung, Strg+C / Strg+A und Rechtsklick-Menü zum Kopieren."""
        txt.configure(selectbackground=GOLD, selectforeground=BG, inactiveselectbackground="#8a7230",
                      exportselection=True, cursor="xterm")

        def copy(all_text=False):
            try:
                text = txt.get("1.0", "end-1c") if all_text else txt.get("sel.first", "sel.last")
            except tk.TclError:                      # nichts markiert -> alles
                text = txt.get("1.0", "end-1c")
            root.clipboard_clear()
            root.clipboard_append(text.strip("\n"))
            hint.config(text="Chat copied to the clipboard.")
            return "break"

        def select_all():
            txt.tag_add("sel", "1.0", "end-1c")
            return "break"
        txt.bind("<Button-1>", lambda _e: txt.focus_set(), add="+")
        txt.bind("<Control-c>", lambda _e: copy())
        txt.bind("<Control-C>", lambda _e: copy())
        txt.bind("<Control-a>", lambda _e: select_all())
        txt.bind("<Control-A>", lambda _e: select_all())

        def menu(event):
            m = tk.Menu(root, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
            m.add_command(label="Copy selection", command=copy)
            m.add_command(label="Select all", command=select_all)
            m.add_command(label="Copy entire chat", command=lambda: copy(True))
            try:
                m.tk_popup(event.x_root, event.y_root)
            finally:
                m.grab_release()
        txt.bind("<Button-3>", menu)
        return copy

    def chat_page(parent, rep, pl):
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(0, 6))
        only = tk.BooleanVar(value=False)
        channels = sorted({chat_channel(m) for _t, _p, m, _x in rep.chat},
                          key=["All", "Allies", "Observers", "Private"].index)
        shown = {c: tk.BooleanVar(value=True) for c in channels}
        ttk.Checkbutton(bar, text="only %s" % pl.name.split("#")[0], variable=only,
                        command=lambda: fill()).pack(side="left")
        for c in channels:
            ttk.Checkbutton(bar, text=c, variable=shown[c], command=lambda: fill()).pack(side="left", padx=(14, 0))
        body = tk.Frame(parent, bg=BG)
        body.pack(fill="both", expand=True)
        txt = tk.Text(body, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                      font=(FONT, 10), padx=10, pady=8, spacing1=2, spacing3=2, height=10)
        copy = make_copyable(txt)
        btn_text(ttk.Button(bar, command=lambda: copy(True)), "Copy chat").pack(side="right")
        tk.Label(bar, text="Select + Ctrl+C or right-click", bg=BG, fg=EMPTY,
                 font=(FONT, 8)).pack(side="right", padx=10)
        sb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.tag_configure("time", foreground=DIM)
        txt.tag_configure("chan", foreground=EMPTY)
        txt.tag_configure("mine", background=CARD)
        for o in rep.players.values():
            txt.tag_configure("p%d" % o.pid, foreground=readable(PLAYER_COLORS[o.color % len(PLAYER_COLORS)]),
                              font=(FONT, 10, "bold"))

        def fill():
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            n = 0
            for t, pid, mode, text in rep.chat:
                if (only.get() and pid != pl.pid) or not shown[chat_channel(mode)].get():
                    continue
                o = rep.players.get(pid)
                extra = ("mine",) if pid == pl.pid else ()
                txt.insert("end", "%6s  " % fmt_time(t), ("time",) + extra)
                txt.insert("end", "[%s] " % chat_channel(mode), ("chan",) + extra)
                txt.insert("end", (o.name.split("#")[0] if o else "?") + ": ", ("p%d" % pid,) + extra)
                txt.insert("end", text + "\n", extra)
                n += 1
            if not n:
                txt.insert("end", "Nothing was written in this replay." if not rep.chat
                           else "No matching messages.", "time")
            txt.tag_raise("sel")                 # Markierung immer sichtbar, auch über farbigen Namen
            txt.configure(state="disabled")
        fill()

    settings_tab = {"i": 0}                             # zuletzt benutzter Reiter (bis zum Beenden)

    def settings_window():
        """Einstellungen, nach Themen auf Reiter verteilt. „Save“ übernimmt alle Reiter auf einmal."""
        cfg = load_settings()
        win = tk.Toplevel(root)
        win.title("Settings")
        place(win, 720, 560)
        win.configure(bg=BG)
        foot = tk.Frame(win, bg=BG, padx=16, pady=12)
        foot.pack(fill="x", side="bottom")                    # Knöpfe zuerst: bleiben immer sichtbar
        book = ttk.Notebook(win)
        book.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        tray_ok = tray_available()
        is_win = sys.platform.startswith("win")

        def page(title):
            fr = tk.Frame(book, bg=BG, padx=12, pady=6)
            book.add(fr, text=title)
            return fr

        def section(parent, title):
            tk.Label(parent, text=title, bg=BG, fg=GOLD, font=(FONT, 10, "bold")).pack(anchor="w", pady=(14, 2))

        def note(parent, text, left=0, color=None):
            lb_ = tk.Label(parent, text=text, bg=BG, fg=color or EMPTY, font=(FONT, 8), wraplength=620,
                           justify="left")
            lb_.pack(anchor="w", padx=(left, 0), pady=(1, 0))
            return lb_

        def check(parent, text, value, hint_=None, enabled=True):
            var = tk.BooleanVar(value=bool(value))
            cb = ttk.Checkbutton(parent, text=text, variable=var)
            cb.pack(anchor="w", pady=(6, 0))
            if not enabled:
                cb.state(["disabled"])
            if hint_:
                note(parent, hint_, 20)
            return var

        # --- General
        pg = page("General")
        section(pg, "You")
        name_row = tk.Frame(pg, bg=BG)
        name_row.pack(anchor="w", pady=(4, 0))
        me = tk.StringVar(value=cfg.get("eigener_name", ""))
        tk.Label(name_row, text="Your player name", bg=BG, fg=FG).pack(side="left", padx=(0, 10))
        ttk.Entry(name_row, textvariable=me, width=32).pack(side="left")
        note(pg, "e.g. artorias or artorias#22760 – your tab is then shown first, the statistics evaluate you, and "
                 "your team comes first when renaming.")
        section(pg, "New replays")
        watch = check(pg, "Watch replay folder: open new replays automatically", cfg.get("beobachten"),
                      "Watches the folder shown on the left while the tool is running.\n"
                      "New files are only touched once Warcraft III has finished writing them.")
        auto = check(pg, "Also rename new replays automatically", cfg.get("auto_umbenennen"),
                     "Uses the template from “Rename selected…”")
        last = check(pg, "Also rename LastReplay.w3g", cfg.get("lastreplay_umbenennen"),
                     "Keeps the last game before WC3 overwrites it")
        section(pg, "Control groups")
        empty_on = check(pg, "Show empty keys", show_empty.get(), "Also show the keys 1–0 a player never used")
        guess_on = check(pg, "Estimate unknown units", show_guesses.get(),
                         "Guess the type of units the replay does not name (marked as estimated)")

        # --- Warcraft III
        pg = page("Warcraft III")
        section(pg, "Game start")
        front_row = tk.Frame(pg, bg=BG)
        front_row.pack(fill="x")
        front_box = tk.Frame(front_row, bg=BG)
        front_box.pack(side="left")
        front_on = check(front_box, "Bring Warcraft III to the front when a game starts", cfg.get("wc3_nach_vorne"))
        dir_lbl = tk.Label(front_row, bg=BG, font=(FONT, 9, "bold"))      # rechts: ● grün/rot – Ordner gefunden?
        dir_lbl.pack(side="right", pady=(6, 0))
        dir_dot = tk.Canvas(front_row, bg=BG, width=cam_h, height=cam_h, highlightthickness=0)
        dir_dot.pack(side="right", padx=(0, 6), pady=(6, 0))
        dot_id = dir_dot.create_oval(2, 2, cam_h - 3, cam_h - 3, width=0)
        note(pg, "e.g. when a match is found while the game is minimized. The tool must be running.", 20)
        dir_note = note(pg, "", 20)

        def show_dir_state():
            """Ampel für den Replay-Ordner von WC3 – alle 2 s neu, solange das Fenster offen ist."""
            found = [d for d in replay_dirs() if os.path.isdir(d)]
            dir_dot.itemconfigure(dot_id, fill=WIN if found else LOSS)
            dir_lbl.config(text="Folder found" if found else "Folder not found", fg=WIN if found else LOSS)
            dir_note.config(text=max(found, key=os.path.getmtime) if found else
                            "Start Warcraft III once and log in to Battle.net – the game then creates the folder "
                            "“Documents\\Warcraft III\\BattleNet”.")
            win.after(2000, show_dir_state)
        show_dir_state()
        section(pg, "Screenshot")
        key_row = tk.Frame(pg, bg=BG)
        key_row.pack(anchor="w", pady=(6, 0))
        key_var = tk.StringVar(value=shot_key())
        mode_var = tk.StringVar(value=SHOT_MODES[shot_mode()])
        for i_, (label_, var_, values_) in enumerate((("Shortcut in game", key_var, list(SHOT_KEYS)),
                                                      ("Camera button in the tool", mode_var, list(SHOT_MODES.values())))):
            tk.Label(key_row, text=label_, bg=BG, fg=FG).grid(row=i_, column=0, sticky="w", padx=(0, 12), pady=3)
            ttk.Combobox(key_row, textvariable=var_, values=values_, state="readonly", width=32).grid(
                row=i_, column=1, sticky="w", pady=3)
        note(pg, "The shortcut saves the whole picture without leaving the game. Pictures are stored in "
                 "Pictures\\WC3-Screenshots and copied to the clipboard.")

        # --- Schaltflächen und Reiter
        pg = page("Buttons & tabs")
        icons_only = check(pg, "Icons only mode", icon_mode["on"],
                           "Buttons show just their symbol (e.g. 📊 ⚙ 📂) – hover over one to see its name")
        hid_btns, hid_tabs = hidden_btns(), set(cfg.get("versteckte_reiter", []))
        show_btn, show_tab = {}, {}

        def boxes(title, items, target, hid):
            section(pg, title)
            gr = tk.Frame(pg, bg=BG)
            gr.pack(anchor="w")
            for i_, (key_, text_) in enumerate(items):
                target[key_] = tk.BooleanVar(value=key_ not in hid)
                cb = ttk.Checkbutton(gr, text=text_, variable=target[key_])
                if key_ in top_pics:                       # gleiches Bild wie auf dem Knopf
                    cb.config(text=" " + split_icon(text_)[1], image=top_pics[key_], compound="left")
                cb.grid(
                    row=i_ // 4, column=i_ % 4, sticky="w", padx=(0, 14), pady=2)
            for c_ in range(4):
                gr.columnconfigure(c_, minsize=160)
        for title_, btns_ in HIDEABLE_BTNS:
            boxes(title_, [(k_, "%s %s" % (ic_, n_)) for k_, ic_, n_ in btns_], show_btn, hid_btns)
        boxes("Statistics tabs", [(n_, n_) for n_ in STATS_TABS], show_tab, hid_tabs)
        all_row = tk.Frame(pg, bg=BG)
        all_row.pack(anchor="w", fill="x", pady=(10, 0))
        ttk.Button(all_row, text="Show all", command=lambda: [v_.set(True) for v_ in (
            *show_btn.values(), *show_tab.values())]).pack(side="left", padx=(0, 12))
        tk.Label(all_row, text="Unticked = hidden. “Settings” and “Choose folder” always stay visible.\n"
                               "Statistics tabs apply to newly opened statistics.", bg=BG, fg=EMPTY,
                 font=(FONT, 8), justify="left").pack(side="left")

        # --- Windows
        pg = page("Windows")
        section(pg, "System tray")
        tray_on = check(pg, "Close button (×) minimizes to the system tray instead of quitting",
                        cfg.get("tray_beim_schliessen"),
                        "Click the tray icon to open the tool again · right-click it → Quit to exit" if tray_ok else
                        "Needs the Python package “pystray” (install: py -m pip install pystray), the .exe from "
                        "EXE-erstellen.bat already contains it.", tray_ok)
        tray_always = check(pg, "Always show the tray icon (also while the window is open)", cfg.get("tray_immer"),
                            None, tray_ok)
        section(pg, "Start")
        as_on = check(pg, "Start with Windows", autostart_get() if is_win else False, None, is_win)
        as_tray = check(pg, "Start minimized in the system tray", cfg.get("autostart_tray", False),
                        "Applies to the start with Windows", tray_ok)
        single_on = check(pg, "Allow only one running instance", cfg.get("einzelinstanz", True),
                          "Starting the tool a second time brings the open window to the front instead (also from the "
                          "tray)")
        section(pg, "Desktop")
        sc_row = tk.Frame(pg, bg=BG)
        sc_row.pack(anchor="w", pady=(6, 0))
        sc_msg = tk.Label(sc_row, text="", bg=BG, fg=DIM, font=(FONT, 8))

        def do_shortcut():
            ok, text = create_desktop_shortcut()
            sc_msg.config(text=text, fg=WIN if ok else LOSS)
        ttk.Button(sc_row, text="Create desktop shortcut with icon", command=do_shortcut).pack(side="left")
        sc_msg.pack(side="left", padx=10)

        # --- Icons und Preise
        pg = page("Icons & prices")
        info_pic = tk.PhotoImage(data=base64.b64encode(info_png(cam_h)))
        info = {"win": None, "for": None, "pinned": False}

        def info_hide(_e=None):
            if info["win"] is not None:
                info["win"].destroy()
            info.update({"win": None, "for": None, "pinned": False})

        def info_show(btn, files, stored, pin):
            """Infofenster unter dem „i“: welche Dateien, wo sie liegen, was schon da ist, wie man sie bekommt."""
            if info["win"] is not None:
                again = info["for"] is btn
                if again and not pin:
                    return
                if again and not info["pinned"]:            # Klick auf das offene Fenster: festhalten
                    info["pinned"] = True
                    info["hint"].config(text="Click the “i” again or press Esc to close")
                    return
                info_hide()
                if again:
                    return
            w_ = tk.Toplevel(win, bg=LINE)
            w_.withdraw()
            w_.overrideredirect(True)
            w_.transient(win)
            bx = tk.Frame(w_, bg=PANEL, padx=14, pady=10)
            bx.pack(padx=1, pady=1)

            def text(row, col, t, fg=FG, size=9, bold=False, **grid):
                lb_ = tk.Label(bx, text=t, bg=PANEL, fg=fg, justify="left", anchor="w", padx=5,
                               wraplength=590 if col == 0 else 0,
                               font=(FONT, size, "bold") if bold else (FONT, size))
                lb_.grid(row=row, column=col, sticky="w", **grid)
                return lb_
            text(0, 0, "Files the tool needs", GOLD, 10, True, columnspan=3, pady=(0, 4))
            r = 1
            for name_, what_, where_, have_ in files():
                text(r, 0, name_, FG, 9, True, padx=(0, 12))
                text(r, 1, what_, DIM, padx=(0, 12))
                text(r, 2, {True: "✓ imported", False: "✗ missing", None: "optional"}[have_],
                     {True: WIN, False: LOSS, None: EMPTY}[have_], 9, have_ is not None)
                text(r + 1, 0, where_, EMPTY, 8, columnspan=3, pady=(0, 5))
                r += 2
            kept, about = stored()                          # wo das Importierte liegt – für Umzug/neuen PC
            there = all(os.path.exists(os.path.join(app_dir(), k_)) for k_ in kept)
            text(r, 0, "Already imported before?", GOLD, 10, True, columnspan=3, pady=(6, 2))
            text(r + 1, 0, about, FG, 9, columnspan=3)
            text(r + 2, 0, ("✓ Found in " if there else "✗ Not found in ") + app_dir() +
                 ("" if there else "\nNo copy available? Then import the files once as described below. The tool "
                                   "creates the rest itself."),
                 WIN if there else LOSS, 9, columnspan=3, pady=(2, 5))
            r += 3
            text(r, 0, "You don't have these files?", GOLD, 10, True, columnspan=3, pady=(6, 2))
            text(r + 1, 0, "They are part of your own Warcraft III installation. A program such as CascView (by Ladislav "
                           "Zezula) can copy them out:\n"
                           "1.  Close Warcraft III and start CascView.\n"
                           "2.  File > Open Storage, then choose your Warcraft III folder.\n"
                           "3.  Extract the files listed above. If one is not in the folder shown, search for its name.\n"
                           "4.  Put everything into one folder. Subfolders don't matter.\n"
                           "5.  Choose this folder here and click “Import icons, prices and names”. "
                           "Everything is imported in one go.", FG, 9, columnspan=3)
            link = text(r + 2, 0, "Open the CascView website", GOLD, 9, columnspan=3, pady=(6, 0))
            link.config(cursor="hand2", font=(FONT, 9, "underline"))
            link.bind("<Button-1>", lambda _e: webbrowser.open("http://www.zezula.net/en/casc/main.html"))
            info["hint"] = text(r + 3, 0, "Click the “i” again or press Esc to close" if pin else
                                "Click the “i” to keep this window open", EMPTY, 8, columnspan=3, pady=(4, 0))
            info.update({"win": w_, "for": btn, "pinned": pin})
            w_.update_idletasks()
            ww, wh = w_.winfo_reqwidth(), w_.winfo_reqheight()
            x, y = btn.winfo_rootx() + btn.winfo_width() + 8, btn.winfo_rooty() - 6      # rechts neben dem „i“
            try:                                            # auf dem Bildschirm halten (auch auf dem 2.)
                vx, vy, vw, vh = virtual_screen(root)
                if x + ww + 8 > vx + vw:                    # kein Platz: links daneben, nie unter die Maus
                    x = max(vx, btn.winfo_rootx() - ww - 8)
                y = max(vy, min(y, vy + vh - wh - 48))
            except Exception:  # noqa: BLE001
                pass
            w_.geometry("+%d+%d" % (x, y))
            w_.deiconify()
            w_.lift()

        def info_section(title, files, stored):
            row = tk.Frame(pg, bg=BG)
            row.pack(anchor="w", pady=(14, 2))
            tk.Label(row, text=title, bg=BG, fg=GOLD, font=(FONT, 10, "bold")).pack(side="left")
            b = tk.Label(row, image=info_pic, bg=BG, cursor="hand2")
            b.pic = info_pic                                # festhalten, sonst verschwindet das Bild
            b.pack(side="left", padx=(8, 0))
            b.is_info = True
            b.bind("<Enter>", lambda _e: None if info["pinned"] else info_show(b, files, stored, False))
            b.bind("<Leave>", lambda _e: None if info["pinned"] else info_hide())
            b.bind("<Button-1>", lambda _e: info_show(b, files, stored, True))

        def icon_files():
            return (("btn….dds", "Pictures of heroes, units, buildings, items and abilities",
                     "war3.w3mod\\_hd.w3mod\\replaceabletextures\\commandbuttons  (the whole folder)", icons_imported()),
                    ("abilityskin.txt", "Which picture belongs to which ability",
                     "war3.w3mod\\units", True if DATA_STATUS["art"] else None),
                    ("HUMAN.png, ORC.png, UNDEAD.png, NIGHT_ELF.png", "Your own race emblems",
                     "Not from the game. Any pictures with these names",
                     True if all(os.path.isfile(race_emblem_path(r_)) for r_ in RACE_EMBLEM_NAMES.values()) else None))

        def icon_store():
            return ((os.path.join("WC3-Replaytool_IconCache", "uebernommen.txt"),),   # erst nach dem Import vorhanden
                    "Imported icons are stored in the folder “WC3-Replaytool_IconCache”. It must be in the same folder "
                    "as the tool, otherwise the tool cannot find the icons. If you move the tool or change to a new PC, copy this "
                    "folder along and restart the tool. You then don't need to import again.")

        def price_store():
            return (("WC3-Replaytool_Prices.json", "WC3-Replaytool_GameData.json"),
                    "Imported prices are stored in “WC3-Replaytool_Prices.json”, names in "
                    "“WC3-Replaytool_GameData.json”. Both must be in the same folder as the tool. If you move the tool "
                    "or change to a new PC, copy them along and restart the tool. You then don't need to import again.")

        def price_files():
            exact = PRICE_STATUS["exact"]
            return (("itemdata.slk", "Prices of items", "war3.w3mod\\units", bool(exact and PRICE_STATUS["items"])),
                    ("unitbalance.slk", "Prices of units, heroes and buildings", "war3.w3mod\\units",
                     bool(PRICE_STATUS["units"])),
                    ("upgradedata.slk", "Prices of research and upgrades", "war3.w3mod\\units",
                     bool(PRICE_STATUS.get("research"))),
                    ("…strings.txt", "Names of everything, e.g. humanunitstrings.txt, itemstrings.txt",
                     "war3.w3mod\\_locales\\enus.w3mod\\units  (all files ending in strings.txt)",
                     bool(DATA_STATUS["names"])))
        win.bind("<Escape>", info_hide, add="+")
        win.bind("<Unmap>", lambda e: info_hide() if e.widget is win else None, add="+")
        win.bind("<Configure>", lambda e: info_hide() if e.widget is win else None, add="+")
        book.bind("<<NotebookTabChanged>>", info_hide, add="+")
        info_section("Icons", icon_files, icon_store)
        icons_on = check(pg, "Show icons", cfg.get("icons_an", True))
        icon_dir = tk.StringVar(value=cfg.get("icon_ordner", "") or find_icon_folder())
        irow = tk.Frame(pg, bg=BG)
        irow.pack(fill="x", pady=(8, 0))
        ttk.Entry(irow, textvariable=icon_dir, width=46).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(irow, text="…", width=3, command=lambda: icon_dir.set(
            filedialog.askdirectory(parent=win, initialdir=icon_dir.get() or os.path.expanduser("~"),
                                    title="Icon folder (CascView export)") or icon_dir.get())).pack(side="left")
        note(pg, "One folder with all files exported from Warcraft III: icons, prices and names (subfolders don't "
                 "matter).\nHover over an “i” to see which files are needed.")
        imp_row = tk.Frame(pg, bg=BG)
        imp_row.pack(anchor="w", pady=(10, 0))
        imp_msg = tk.Label(imp_row, text="Already imported – the export folder can be deleted."
                           if icons_imported() else "", bg=BG, fg=WIN, font=(FONT, 8), wraplength=460, justify="left")

        def do_import():
            folder = icon_dir.get().strip()
            if not os.path.isdir(folder):
                imp_msg.config(text="Folder not found.", fg=LOSS)
                return
            try:
                import PIL  # noqa: F401
            except ImportError:
                imp_msg.config(text="Pillow missing: pip install pillow", fg=LOSS)
                return

            def prog(i, n):
                imp_msg.config(text="Importing icons … %d / %d" % (i, n), fg=DIM)
                win.update()
            n = LocalIcons(folder).import_all(prog)
            imp_msg.config(text="Reading names and prices …", fg=DIM)
            win.update()
            refresh_game_data([folder], force=True)
            import_race_emblems(folder)
            images.clear()
            imp_msg.config(text="%d icons imported%s – you can now delete the folder “%s”." % (
                n, ", names and prices updated" if DATA_STATUS["names"] or PRICE_STATUS["exact"] else "",
                os.path.basename(folder.rstrip("\\/"))), fg=WIN)
            names_lbl.config(text=names_text(), fg=WIN if DATA_STATUS["names"] else EMPTY)
            price_lbl.config(text=price_text(), fg=WIN if PRICE_STATUS["exact"] else EMPTY)
            if state.get("replay"):
                render(keep_hint=True)
        ttk.Button(imp_row, text="Import icons, prices and names", command=do_import).pack(side="left")
        imp_msg.pack(side="left", padx=10)

        def names_text():
            return ("Names from your game data: %d (%s) imported ✓" % (DATA_STATUS["names"], DATA_STATUS["lang"])
                    if DATA_STATUS["names"] else
                    "Names: built-in list. For all names, put the …strings.txt files into the folder above and import")

        def price_text():
            return (("Prices from your game data: %d items, %d units/buildings, %s imported ✓"
                     % (PRICE_STATUS["items"], PRICE_STATUS["units"],
                        "%d research" % PRICE_STATUS["research"] if PRICE_STATUS.get("research")
                        else "no research costs (needs upgradedata.slk)")) if PRICE_STATUS["exact"] else
                    "Prices: default values. For exact prices, put the .slk files into the folder above and import")
        info_section("Prices and names", price_files, price_store)
        price_lbl = note(pg, price_text(), 0, WIN if PRICE_STATUS["exact"] else EMPTY)
        names_lbl = note(pg, names_text(), 0, WIN if DATA_STATUS["names"] else EMPTY)

        def save():
            cfg2 = load_settings()
            cfg2.update(eigener_name=me.get().strip(), beobachten=watch.get(), auto_umbenennen=auto.get(),
                        lastreplay_umbenennen=last.get(), icons_an=icons_on.get(), icon_ordner=icon_dir.get().strip(),
                        tray_beim_schliessen=bool(tray_on.get() and tray_ok),
                        tray_immer=bool(tray_always.get() and tray_ok),
                        autostart=bool(as_on.get() and is_win), autostart_tray=bool(as_tray.get() and tray_ok),
                        einzelinstanz=bool(single_on.get()), nur_symbole=bool(icons_only.get()),
                        versteckte_knoepfe=[k_ for k_, v_ in show_btn.items() if not v_.get()],
                        versteckte_reiter=[n_ for n_, v_ in show_tab.items() if not v_.get()],
                        leere_tasten=bool(empty_on.get()), einheiten_schaetzen=bool(guess_on.get()),
                        screenshot_taste=key_var.get(), wc3_nach_vorne=bool(front_on.get()),
                        screenshot_art=next(k_ for k_, n_ in SHOT_MODES.items() if n_ == mode_var.get()))
            show_empty.set(empty_on.get())
            show_guesses.set(guess_on.get())
            if is_win and (bool(autostart_get()) != as_on.get() or as_on.get()):
                autostart_set(as_on.get(), bool(as_tray.get() and tray_ok))
            cfg2.pop("sprache", None)
            save_settings(cfg2)
            images.clear()
            icon_src["icons"] = make_icons()
            icon_src["on"] = icons_on.get()
            apply_icon_mode(icons_only.get())
            update_buttons()
            update_shot()
            if shot["hotkey"] and not shot["hotkey"].ok:
                messagebox.showwarning("WC3 screenshot", "The shortcut %s is already used by another program. "
                                       "Please choose a different one." % shot["name"], parent=win)
            if tray_ctl["set"]:
                tray_ctl["set"](cfg2.get("tray_immer"))
            state["watch"] = None              # Beobachtung mit aktuellem Ordnerinhalt neu starten
            if state["replay"]:
                state["new_replay"] = True
                render()
            if win.winfo_exists():                          # Fenster bleibt offen, nur kurz bestätigen
                saved_lbl.config(text="✓ Settings saved")
                if saved_job["id"]:
                    win.after_cancel(saved_job["id"])
                saved_job["id"] = win.after(2500, saved_done)

        def saved_done():
            saved_job["id"] = None
            saved_lbl.config(text="")
        saved_job = {"id": None}
        ttk.Button(foot, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(foot, text="Save", command=save).pack(side="right", padx=(0, 6))
        saved_lbl = tk.Label(foot, text="", bg=BG, fg=WIN, font=(FONT, 10, "bold"))
        saved_lbl.pack(side="right", padx=(0, 14))
        tk.Frame(foot, bg=LINE, height=1).place(relx=0, rely=0, relwidth=1)
        try:
            book.select(settings_tab["i"])
        except tk.TclError:
            pass
        book.bind("<<NotebookTabChanged>>", lambda _e: settings_tab.update(i=book.index("current")), add="+")
        fit_content(win)

    def folder_snapshot(folder):
        snap = {}
        try:
            for fn in os.listdir(folder):
                if fn.lower().endswith(".w3g"):
                    full = os.path.join(folder, fn)
                    try:
                        st = os.stat(full)
                        snap[full] = (st.st_size, int(st.st_mtime))
                    except OSError:
                        pass
        except OSError:
            pass
        return snap

    def watch_poll():
        """Alle 3 s: neue oder überschriebene Replays im Ordner erkennen, nach dem Fertigschreiben öffnen."""
        try:
            cfg = load_settings()
            folder = state["folder"]
            w = state.get("watch")
            if not cfg.get("beobachten"):
                state["watch"] = None
                return
            # Schnellweg für große Ordner: hat sich der Ordner nicht verändert und wartet nichts, nur
            # LastReplay.w3g prüfen (wird überschrieben) – und sonst alle 30 s vollständig nachsehen
            try:
                dir_m = os.stat(folder).st_mtime_ns
            except OSError:
                dir_m = None
            if w and w["folder"] == folder and not w["pending"] and dir_m == w.get("dir_m") \
                    and w.get("quick", 0) < 10:
                w["quick"] = w.get("quick", 0) + 1
                last = os.path.join(folder, "LastReplay.w3g")
                try:
                    st = os.stat(last)
                    if w["known"].get(last) == (st.st_size, int(st.st_mtime)):
                        return
                except OSError:
                    return
            snap = folder_snapshot(folder)
            if not w or w["folder"] != folder:
                state["watch"] = {"folder": folder, "known": snap, "pending": {}, "dir_m": dir_m, "quick": 0}
                return
            w["dir_m"], w["quick"] = dir_m, 0
            for path, sig in snap.items():
                if w["known"].get(path) == sig:
                    continue
                if w["pending"].get(path) != sig:         # Datei wächst noch – beim nächsten Mal prüfen
                    w["pending"][path] = sig
                    continue
                w["pending"].pop(path, None)
                w["known"][path] = sig
                try:
                    Replay(path, header_only=True)
                except Exception:  # noqa: BLE001 – noch unvollständig oder defekt
                    w["known"].pop(path, None)
                    continue
                handle_new_replay(path, cfg, w)
            for path in list(w["known"]):
                if path not in snap:
                    w["known"].pop(path, None)
        finally:
            root.after(3000, watch_poll)

    def handle_new_replay(path, cfg, w):
        new = path
        is_last = os.path.basename(path).lower() == "lastreplay.w3g"
        if cfg.get("auto_umbenennen") and (not is_last or cfg.get("lastreplay_umbenennen")):
            plan = plan_renames([path], current_template(cfg), cfg.get("eigener_name", ""))
            done, errors = apply_renames(plan)
            if done:
                new = done[0][1]
                try:
                    st = os.stat(new)
                    w["known"][new] = (st.st_size, int(st.st_mtime))
                except OSError:
                    pass
        refresh_list()
        if new in state["files"]:
            i = state["files"].index(new)
            lb.selection_clear(0, "end")
            lb.selection_set(i)
            lb.see(i)
        load(new)
        hint.config(text="New replay opened: %s" % os.path.basename(new))

    profile_wins = []                                   # alle offenen Spielerprofile (für „Close … windows“)
    stats_wins = []                                     # alle offenen Statistikfenster

    def profile_window(name, summaries=None, me=None):
        """Steckbrief eines Spielers: alle gemeinsamen Spiele, Bilanz, Rassen, Helden, Timings."""
        if summaries is None:
            paths = list(state.get("all_files") or state["files"])
            hint.config(text="Reading replays for the profile …")
            root.update_idletasks()
            summaries = collect_summaries(paths)
        if me is None:
            me = load_settings().get("eigener_name", "").strip() or guess_me(summaries)
        pr = opponent_profile(summaries, me, name)
        win = tk.Toplevel(root)
        profile_wins.append(win)
        win.title("Player profile – %s" % name)
        place(win, 900, 640)
        win.configure(bg=BG)
        head = tk.Frame(win, bg=PANEL, padx=14, pady=10)
        head.pack(fill="x", padx=14, pady=(14, 8))
        tk.Label(head, text=name.split("#")[0], bg=PANEL, fg=GOLD, font=(FONT, 18, "bold")).pack(side="left")
        games = pr["games"]
        vs = [g for g in games if not g[3]]
        mates = [g for g in games if g[3]]

        def record(lst):
            w = sum(1 for _s, m, _o, _t in lst if m["result"] == RESULT_WIN)
            l_ = sum(1 for _s, m, _o, _t in lst if m["result"] == RESULT_LOSS)
            return w, l_
        for lst, label in ((vs, "against"), (mates, "together")):
            if lst:
                w, l_ = record(lst)
                b = tk.Frame(head, bg=PANEL)
                b.pack(side="left", padx=(28, 0))
                tk.Label(b, text="%d–%d" % (w, l_), bg=PANEL, fg=WIN if w > l_ else LOSS if l_ > w else FG,
                         font=(FONT, 16, "bold")).pack(anchor="w")
                tk.Label(b, text="%d games %s" % (len(lst), label), bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")
        info = tk.Frame(win, bg=BG, padx=14)
        info.pack(fill="x")
        lines = []
        if pr["races"]:
            lines.append("Races: " + ", ".join("%s %d×" % kv for kv in pr["races"].most_common()))
        if pr["first_heroes"]:
            lines.append("First hero: " + ", ".join("%s %d×" % (display_name(h), n)
                                                    for h, n in pr["first_heroes"].most_common(4)))
        if pr["apm"]:
            lines.append("Ø APM: %d" % round(sum(pr["apm"]) / len(pr["apm"])))
        tm = pr["timings"]
        tparts = [("1st hero", "hero1"), ("Tier 2", "tier2"), ("2nd hero", "hero2"), ("Tier 3", "tier3"),
                  ("Expansion", "expo")]
        tl = ["%s %s" % (lab, fmt_time(tm[k])) for lab, k in tparts if k in tm]
        if tl:
            lines.append("Ø timings: " + "  ·  ".join(tl))
        for ln in lines or ["No games with this player in the folder."]:
            tk.Label(info, text=ln, bg=BG, fg=FG, font=(FONT, 10), anchor="w").pack(fill="x", pady=1)
        # Zwei Tabellen nebeneinander mit gemeinsamem Scrollen: links Text (Datum zuerst), rechts Bilder.
        # (Bilder gehen in einer Tabelle nur in der ersten Spalte – so stehen sie nach den Spielernamen.)
        box = tk.Frame(win, bg=BG)
        box.pack(fill="both", expand=True, padx=14, pady=(8, 4))
        tv = ttk.Treeview(box, columns=("date", "map", "teams", "role"), show="headings")
        for c, label, wd in (("date", "Date", 125), ("map", "Map", 150), ("teams", "Teams", 280), ("role", "", 75)):
            tv.heading(c, text=label)
            tv.column(c, width=wd, stretch=c == "teams")
        tv2 = ttk.Treeview(box, columns=("res",), show="tree headings")
        tv2.heading("#0", text="Their team: race + heroes")
        tv2.column("#0", width=230, stretch=False)
        tv2.heading("res", text="Your result")
        tv2.column("res", width=85, stretch=False, anchor="center")
        sb = ttk.Scrollbar(box, orient="vertical")
        both = (tv, tv2)

        def yscroll(*a):
            for t_ in both:
                t_.yview(*a)
        sb.configure(command=yscroll)
        def follow(f, l_):
            # Nur die linke Tabelle meldet ihre Position; die rechte folgt, wenn sie abweicht. Die rechte meldet
            # bewusst nichts zurück – gegenseitiges Melden würde eine Endlosschleife auslösen (Tool hängt).
            sb.set(f, l_)
            try:
                if abs(float(tv2.yview()[0]) - float(f)) > 1e-6:
                    tv2.yview_moveto(f)
            except (tk.TclError, ValueError, TypeError):
                pass
        tv.configure(yscrollcommand=follow)

        def wheel(e):
            step = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
            for t_ in both:
                t_.yview_scroll(step * 3, "units")
            return "break"
        sync = {"busy": False}

        def same_sel(src, dst):
            if sync["busy"]:
                return
            sync["busy"] = True
            try:
                sel = src.selection()
                if tuple(dst.selection()) != tuple(sel):
                    dst.selection_set(sel)
                if sel:
                    tv.see(sel[0])                      # z. B. Pfeiltasten in der rechten Tabelle
            finally:
                sync["busy"] = False
        for t_ in both:
            t_.tag_configure("good", foreground=WIN)
            t_.tag_configure("bad", foreground=LOSS)
            t_.bind("<MouseWheel>", wheel)
            t_.bind("<Button-4>", wheel)
            t_.bind("<Button-5>", wheel)
        tv.bind("<<TreeviewSelect>>", lambda _e: same_sel(tv, tv2))
        tv2.bind("<<TreeviewSelect>>", lambda _e: same_sel(tv2, tv))
        sb.pack(side="right", fill="y")
        tv2.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        paths = {}
        slots = max([len(p.get("heroes") or []) for s_, _m, o, _tg in games for p in s_["players"]
                     if p["team"] == o["team"]] + [1])
        team_max = max([sum(1 for p in s_["players"] if p["team"] == o["team"]) for s_, _m, o, _tg in games] + [1])
        tv2.column("#0", width=min(560, team_max * ((slots + 1) * 22 + 13) + 10))
        for n_, (s_, m, o, together) in enumerate(reversed(games)):
            res = m["result"] or "–"
            own_t = [m] + [p for p in s_["players"] if p["team"] == m["team"] and p is not m]
            oth_t = [p for p in s_["players"] if p["team"] != m["team"]]
            teams = "%s  vs  %s" % ("+".join(p["name"].split("#")[0] for p in own_t),
                                    "+".join(p["name"].split("#")[0] for p in oth_t) or "?")
            tok = lambda p: p["race"] + (" (Random)" if p.get("random") and p["race"] != "Random" else "")
            their = [o] + [p for p in s_["players"] if p["team"] == o["team"] and p is not o]
            parts_ = []
            for p in their:                            # je Spieler ein fester Block: Rasse + Heldenplätze, dann Linie
                hs = list(p.get("heroes") or [])[:slots]
                parts_ += [("race", tok(p))] + [("slot", h) for h in hs] + [("blank", None)] * (slots - len(hs))
                parts_.append(("sep", None))
            pic = icon_strip(parts_)
            tags = ("good",) if res == RESULT_WIN else ("bad",) if res == RESULT_LOSS else ()
            iid = "g%d" % n_
            tv.insert("", "end", iid=iid, tags=tags, values=(
                s_["date"].replace("T", " "), s_["map"] or "?", teams, "teammate" if together else "opponent"))
            tv2.insert("", "end", iid=iid, tags=tags, values=(res,),
                       text="" if pic else " + ".join(p["race"] for p in their), **({"image": pic} if pic else {}))
            paths[iid] = s_["path"]

        def open_game(e=None):
            w_ = e.widget if e is not None and e.widget in both else tv
            item = w_.identify_row(e.y) if e is not None else ""
            if not item:
                sel = w_.selection()
                item = sel[0] if sel else ""
            if item in paths:
                load_front(paths[item])
        for t_ in both:
            t_.bind("<Double-1>", open_game)
        tk.Label(win, text="Double-click a game to open it", bg=BG, fg=EMPTY, font=(FONT, 8)).pack(pady=(0, 10))
        hint.config(text="")
        return win

    def stats_dialog():
        folder = state["folder"]
        paths = list(state.get("all_files") or state["files"])     # Statistik immer über den ganzen Ordner
        if not paths:
            messagebox.showinfo("Statistics", "There are no replays in the selected folder.", parent=root)
            return
        win = tk.Toplevel(root)
        stats_wins.append(win)
        win.title("Statistics – %s" % folder)
        place(win, 1100, 760)
        win.configure(bg=BG)
        msg = tk.Label(win, text="", bg=BG, fg=DIM, font=(FONT, 10), anchor="w", padx=14, pady=10)
        msg.pack(fill="x")

        def progress(i, n):
            msg.config(text="Reading replays … %d / %d  (next time it's fast thanks to the cache)" % (i, n))
            win.update()
        raw_summaries = collect_summaries(paths, progress)
        cfg = load_settings()
        me = cfg.get("eigener_name", "").strip()
        guessed = False
        if not me or not any(_is_me(p["name"], me) for s_ in raw_summaries for p in s_["players"]):
            me = guess_me(raw_summaries)
            guessed = True
        summaries = apply_manual_results(raw_summaries, me)
        modes = ["All modes"] + sorted({s_["mode"] for s_ in summaries},
                                       key=lambda m: (len(m), m))
        default_view = cfg.get("statistik_standard") or {}
        mode_var = tk.StringVar(value=default_view.get("mode") if default_view.get("mode") in modes else "All modes")

        bar = tk.Frame(win, bg=BG, padx=14)
        bar.pack(fill="x")
        player_text = "Player: %s%s" % (me.split("#")[0], "  (most frequent – set your own name "
                                                          "under “Settings”)" if guessed else "")
        player_lbl = tk.Label(bar, text=player_text, bg=BG, fg=FG, font=(FONT, 10, "bold"))
        player_lbl.pack(side="left")
        neutral_btn = tk.Button(bar, command=lambda: toggle_neutral(), relief="flat", borderwidth=0, cursor="hand2",
                                bg=CARD, fg=FG, activebackground=LINE, activeforeground=FG, font=(FONT, 9, "bold"),
                                padx=10, pady=3)
        neutral_btn.pack(side="left", padx=(16, 0))

        # Ein Knopf schließt alle offenen Spielerprofile – in jedem Statistikfenster, egal wo sie geöffnet wurden
        sub_wins = profile_wins
        close_btn = tk.Button(bar, command=lambda: close_subs(), relief="flat", borderwidth=0, cursor="hand2",
                              bg=CARD, fg=FG, activebackground=LINE, activeforeground=GOLD, font=(FONT, 9),
                              padx=10, pady=3)

        def refresh_close_btn():
            try:
                if not win.winfo_exists():                   # Statistik schon geschlossen
                    return
            except tk.TclError:
                return
            for lst in (sub_wins, stats_wins):
                keep = []
                for w_ in lst:
                    try:
                        if w_.winfo_exists():
                            keep.append(w_)
                    except tk.TclError:
                        pass
                lst[:] = keep
            alive = sub_wins + [w_ for w_ in stats_wins if w_ is not win]     # Profile + andere Statistiken
            if alive:
                text_ = "✕  Close %d other window%s" % (len(alive), "s" if len(alive) > 1 else "")
                if vars(close_btn).get("full_text") != text_:
                    btn_text(close_btn, text_, icon="✕ %d" % len(alive),
                             tip_text="Close %d other window%s (profiles and other statistics)" % (
                                 len(alive), "s" if len(alive) > 1 else ""))
                if not close_btn.winfo_manager():
                    close_btn.pack(side="left", padx=(16, 0))
            else:
                close_btn.pack_forget()

        def close_subs():                              # alle Profile + alle anderen Statistikfenster schließen
            for w_ in list(sub_wins) + [w_ for w_ in stats_wins if w_ is not win]:
                try:
                    w_.destroy()
                except tk.TclError:
                    pass
            sub_wins.clear()
            refresh_close_btn()

        def open_profile(n):
            if profile_window(n, summaries, me) is not None:
                refresh_close_btn()

        def poll_profiles():                           # auch Profile aus anderen Statistikfenstern erkennen
            try:
                if not win.winfo_exists():
                    return
                refresh_close_btn()
                win.after(700, poll_profiles)
            except tk.TclError:
                pass
        win.after(700, poll_profiles)

        def save_default():
            c = load_settings()
            c["statistik_standard"] = {"mode": mode_var.get()}
            save_settings(c)
            default_view.clear()
            default_view.update(c["statistik_standard"])
            show_default_state()

        def show_default_state(*_a):
            is_def = default_view.get("mode", "All modes") == mode_var.get()
            btn_text(def_btn, "★ Default mode" if is_def else "☆ Save as default mode",
                     tip_text="This mode opens by default" if is_def else "Save this mode as default")
            def_btn.config(bg=GOLD if is_def else CARD, fg="#111111" if is_def else FG)
            for m_, b_ in mode_btns.items():            # aktiver Modus gut sichtbar
                active = m_ == mode_var.get()
                b_.config(bg=GOLD if active else CARD, fg="#111111" if active else FG,
                          font=(FONT, 10, "bold" if active else "normal"))
        def_btn = btn_text(tk.Button(bar, command=save_default, bg=CARD, fg=FG,
                                     activebackground=LINE, activeforeground=FG, relief="flat", borderwidth=0,
                                     cursor="hand2", font=(FONT, 9), padx=10, pady=4), "☆ Save as default mode",
                           tip_text="Save this mode as default")
        def_btn.pack(side="right", padx=(14, 0))

        def choose_mode(m_):
            mode_var.set(m_)
            fill()
            show_default_state()
        mode_btns = {}
        for m_ in reversed(modes):                     # Modus-Knöpfe: All modes | 1on1 | 2on2 …
            b_ = tk.Button(bar, text=m_.replace("All modes", "All"), command=lambda m_=m_: choose_mode(m_),
                           bg=CARD, fg=FG, activebackground=LINE, activeforeground=FG, relief="flat",
                           borderwidth=0, cursor="hand2", font=(FONT, 10), padx=12, pady=3)
            b_.pack(side="right", padx=(4, 0))
            mode_btns[m_] = b_
        tk.Label(bar, text="Mode", bg=BG, fg=DIM).pack(side="right", padx=(0, 6))

        head = tk.Frame(win, bg=PANEL, padx=14, pady=10)
        head.pack(fill="x", padx=14, pady=10)
        body = ttk.Notebook(win, style="Sub.TNotebook")
        body.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        flt = {"mate": None, "mates": "", "foes": "", "nem": ""}      # aktiver Mitspieler-Filter + Suchtexte
        stat_trees = []                                     # Tabellen, deren Markierung ein Klick daneben löscht

        def clear_marks(e):
            for t_ in list(stat_trees):
                try:
                    if not t_.winfo_exists():
                        stat_trees.remove(t_)
                    elif e.widget is not t_ and t_.selection():
                        t_.selection_remove(*t_.selection())
                except tk.TclError:
                    stat_trees.remove(t_)
        win.bind("<Button-1>", clear_marks, add="+")

        def table(parent, title, rows, first="Name", search=None, on_pick=None, active=None, on_open=None,
                  show=lambda k: k, height=10, img=None, img_only=False, min_color=3):
            frame = ttk.Frame(parent)
            ttk.Label(frame, text=title, style="Dim.TLabel").pack(anchor="w")
            if search:                                     # Suchfeld über der Tabelle
                sv = tk.StringVar(value=flt[search])
                row = tk.Frame(frame, bg=BG)
                row.pack(fill="x", pady=(4, 0))
                ent = tk.Entry(row, textvariable=sv, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                               highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD, font=(FONT, 10))
                ent.pack(side="left", fill="x", expand=True, ipady=3)
                ph = tk.Label(ent, text="🔍  Search name …", bg=PANEL, fg=EMPTY, font=(FONT, 9))
                if not sv.get():
                    ph.place(x=6, rely=0.5, anchor="w")
                ph.bind("<Button-1>", lambda _e: ent.focus_set())
                ent.bind("<FocusIn>", lambda _e: ph.place_forget())
                ent.bind("<FocusOut>", lambda _e: None if sv.get() else ph.place(x=6, rely=0.5, anchor="w"))
                ent.bind("<Escape>", lambda _e: sv.set(""))
            tv = ttk.Treeview(frame, columns=("n", "w", "l", "q"), show="tree headings", height=height)
            tv.heading("#0", text=first)
            tv.column("#0", width=150, minwidth=60)
            keys_of = {}
            for c, label in (("n", "Games"), ("w", "Wins"), ("l", "Losses"), ("q", "Rate")):
                tv.heading(c, text=label)
                tv.column(c, width=58, minwidth=40, stretch=False, anchor="e")

            def fit_cols(e):
                # Erste Spalte an die tatsächliche Breite anpassen – sonst wird die Tabelle beim ersten Anzeigen
                # in schmalen Fenstern rechts abgeschnitten, bis man das Fenster einmal vergrößert
                try:
                    w0 = max(60, e.width - 4 * 58 - 4)
                    if abs(int(tv.column("#0", "width")) - w0) > 1:
                        tv.column("#0", width=w0)
                except (tk.TclError, ValueError):
                    pass
            tv.bind("<Configure>", fit_cols, add="+")
            tv.tag_configure("good", foreground=WIN)
            tv.tag_configure("bad", foreground=LOSS)
            tv.tag_configure("active", background=LINE, foreground=GOLD)
            stat_trees.append(tv)

            def populate(*_a):
                words = (sv.get() if search else "").lower().split()
                if search:
                    flt[search] = sv.get()
                tv.delete(*tv.get_children())
                for name, (n, w, l) in sorted(rows.items(), key=lambda kv: (-kv[1][0], kv[0])):
                    if words and not all(wd in show(name).lower() for wd in words):
                        continue
                    decided = w + l                     # Quote nur aus Spielen mit erkanntem Ergebnis
                    rate = round(100 * w / decided) if decided else None
                    tag = () if rate is None or decided < min_color else (
                        ("good",) if rate >= 55 else ("bad",) if rate <= 45 else ())
                    if active and name.lower() == active.lower():
                        tag = ("active",)
                    pic = img(name) if img else None
                    label = "" if (pic and img_only) else (" " + show(name)) if pic else show(name)
                    iid = tv.insert("", "end", text=label, tags=tag,
                                    values=(n, w, l, "%d %%" % rate if rate is not None else "–"),
                                    **({"image": pic} if pic else {}))
                    keys_of[iid] = name
            populate()
            if search:
                sv.trace_add("write", populate)
            if on_pick:
                def click(e):
                    if tv.identify_region(e.x, e.y) in ("heading", "separator"):
                        return
                    item = tv.identify_row(e.y)
                    name = keys_of.get(item) if item else None
                    # nochmal auf den aktiven Namen oder ins Leere -> Filter aus
                    on_pick(None if not name or (active and name.lower() == active.lower()) else name)
                tv.bind("<ButtonRelease-1>", click)
                tv.configure(cursor="hand2")
            if on_open:                                   # Doppelklick / Rechtsklick -> Steckbrief
                def open_row(e):
                    item = tv.identify_row(e.y)
                    if item in keys_of:
                        on_open(keys_of[item])
                tv.bind("<Double-1>", open_row)
                tv.bind("<Button-3>", open_row)
            tv.pack(fill="both", expand=True, pady=(4, 0))
            return frame

        def pick_mate(name):
            if name == flt["mate"]:
                return
            flt["mate"] = name
            fill()

        def set_result(path, result):
            set_note(path, result=result)
            summaries[:] = apply_manual_results(raw_summaries, me)
            fill()

        def build_games_tab(parent, st):
            top = tk.Frame(parent, bg=BG)
            top.pack(fill="x")
            ttk.Label(top, text="All games, newest first – right-click a white (unknown) game to enter the result "
                                "yourself · double-click opens the replay", style="Dim.TLabel").pack(side="left")
            gtv = ttk.Treeview(parent, columns=("teams", "map", "mode", "len", "res"), show="tree headings")
            gtv.heading("#0", text="Matchup")
            gtv.column("#0", width=190, stretch=False)
            for c, label, wd, anc in (("teams", "Players", 330, "w"), ("map", "Map", 190, "w"),
                                      ("mode", "Mode", 60, "center"), ("len", "Length", 65, "e"),
                                      ("res", "Result", 95, "center")):
                gtv.heading(c, text=label)
                gtv.column(c, width=wd, anchor=anc, stretch=c in ("teams", "map"))
            gtv.tag_configure("win", background="#1f3d27", foreground="#d8f0d0")
            gtv.tag_configure("loss", background="#4a2226", foreground="#f3d6d2")
            gtv.tag_configure("open", foreground="#ffffff")
            sb = ttk.Scrollbar(parent, orient="vertical", command=gtv.yview)
            gtv.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y", pady=(4, 0))
            gtv.pack(fill="both", expand=True, pady=(4, 0))
            info = {}
            for s_, mine_ in reversed(st["list"]):
                res = mine_.get("result")
                foes_ = [p for p in s_["players"] if p["team"] != mine_["team"]]
                mates_ = [mine_] + [p for p in s_["players"] if p["team"] == mine_["team"] and p is not mine_]
                tok = lambda p: p["race"] + (" (Random)" if p.get("random") and p["race"] != "Random" else "")
                pic = icon_strip([("race", tok(p)) for p in mates_] + [("vs", None)] + [("race", tok(p)) for p in foes_])
                names = "%s  vs  %s" % ("+".join(p["name"].split("#")[0] for p in mates_),
                                        "+".join(p["name"].split("#")[0] for p in foes_))
                manual = bool(s_.get("manual"))
                resigned = bool(mine_.get("resigned"))
                res_txt = (res + (" ✎" if manual else " (left)" if resigned else "")) if res else "?"
                tag = "win" if res == RESULT_WIN else "loss" if res == RESULT_LOSS else "open"
                iid = gtv.insert("", "end", text="" if pic else s_["date"][:10], tags=(tag,),
                                 values=(names, s_["map"] or "?", s_["mode"], fmt_time(s_.get("length") or 0),
                                         res_txt), **({"image": pic} if pic else {}))
                info[iid] = (s_["path"], res, manual or resigned, s_["date"].replace("T", " "), manual)

            def open_sel(_e=None):
                item = gtv.focus()
                if item in info:
                    load_front(info[item][0])
            gtv.bind("<Double-1>", open_sel)

            def row_menu(e):
                item = gtv.identify_row(e.y)
                if item not in info:
                    return
                gtv.selection_set(item)
                gtv.focus(item)
                path, res, editable, date, manual = info[item]
                m = tk.Menu(win, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
                m.add_command(label=date, state="disabled")
                if not res or editable:                # nur ohne sicheres Ergebnis (offen/aufgegeben/von Hand)
                    m.add_separator()
                    m.add_command(label="✔ Mark as win", command=lambda: set_result(path, RESULT_WIN))
                    m.add_command(label="✘ Mark as loss", command=lambda: set_result(path, RESULT_LOSS))
                    if manual:
                        m.add_command(label="Remove manual result", command=lambda: set_result(path, None))
                m.add_separator()
                m.add_command(label="Open replay", command=lambda: load_front(path))
                m.add_command(label="📂 Show in Explorer", command=lambda: show_in_explorer([path]))
                try:
                    m.tk_popup(e.x_root, e.y_root)
                finally:
                    m.grab_release()
                    gtv.selection_remove(*gtv.selection())    # Farbe wieder sichtbar
            gtv.bind("<Button-3>", row_menu)

            def click(e):                           # Klick ins Leere / erneut auf die Zeile -> Markierung weg
                item = gtv.identify_row(e.y)
                if not item or item in gtv.selection():
                    gtv.after_idle(lambda: gtv.selection_remove(*gtv.selection()))
            gtv.bind("<Button-1>", click, add="+")
            stat_trees.append(gtv)
            parent.bind("<Button-1>", lambda _e: gtv.selection_remove(*gtv.selection()), add="+")
            top.bind("<Button-1>", lambda _e: gtv.selection_remove(*gtv.selection()), add="+")

        prog = {"unit": load_settings().get("verlauf_einheit", "week")}

        def build_progress_tab(parent, st):
            top_ = tk.Frame(parent, bg=BG)
            top_.pack(fill="x")
            btns_ = {}
            cvp = tk.Canvas(parent, bg=PANEL, highlightthickness=0)
            cvp.pack(fill="both", expand=True, pady=(6, 0))

            def buckets():
                out = collections.OrderedDict()
                for date, res, _ms in sorted(st["results"]):
                    try:
                        d = datetime.datetime.fromisoformat(date)
                    except (ValueError, TypeError):
                        continue
                    if prog["unit"] == "week":
                        y_, w_, _ = d.isocalendar()
                        monday = (d - datetime.timedelta(days=d.weekday())).date()
                        key, label = (y_, w_), "W%d\n%s" % (w_, monday.strftime("%d.%m."))
                    else:
                        key, label = (d.year, d.month), d.strftime("%b\n%Y")
                    b = out.setdefault(key, {"label": label, "n": 0, "w": 0, "l": 0})
                    b["n"] += 1
                    b["w"] += res == RESULT_WIN
                    b["l"] += res == RESULT_LOSS
                if not out:
                    return []
                full = []                                  # Wochen/Monate ohne Spiele als leere Lücke
                keys_ = list(out)
                if prog["unit"] == "week":
                    d = datetime.date.fromisocalendar(keys_[0][0], keys_[0][1], 1)
                    last_ = datetime.date.fromisocalendar(keys_[-1][0], keys_[-1][1], 1)
                    while d <= last_:
                        y_, w_, _ = d.isocalendar()
                        full.append(out.get((y_, w_)) or {"label": "W%d\n%s" % (w_, d.strftime("%d.%m.")),
                                                          "n": 0, "w": 0, "l": 0})
                        d += datetime.timedelta(days=7)
                else:
                    y_, m_ = keys_[0]
                    while (y_, m_) <= keys_[-1]:
                        full.append(out.get((y_, m_)) or {"label": datetime.date(y_, m_, 1).strftime("%b\n%Y"),
                                                          "n": 0, "w": 0, "l": 0})
                        y_, m_ = (y_ + 1, 1) if m_ == 12 else (y_, m_ + 1)
                return full

            def draw_p(_e=None):
                cvp.delete("all")
                w, h = cvp.winfo_width(), cvp.winfo_height()
                data_ = buckets()[-40:]
                if w < 200 or h < 150:
                    return
                if not data_:
                    cvp.create_text(w / 2, h / 2, text="No data", fill=DIM)
                    return
                left, right, top, bottom = 50, 54, 24, h - 44
                n_max = max(b["n"] for b in data_)
                slot = (w - left - right) / len(data_)
                bw = max(6, min(46, slot * 0.6))
                for v in (0, 25, 50, 75, 100):                     # rechte Achse: Siegquote
                    y = bottom - (bottom - top) * v / 100
                    cvp.create_line(left, y, w - right, y, fill=LINE, dash=(4, 3) if v == 50 else ())
                    cvp.create_text(w - right + 6, y, text="%d %%" % v, anchor="w", fill=DIM, font=(FONT, 8))
                for v in sorted({0, n_max // 2, n_max}):            # linke Achse: Spiele
                    y = bottom - (bottom - top) * v / max(1, n_max)
                    cvp.create_text(left - 8, y, text=str(v), anchor="e", fill=DIM, font=(FONT, 8))
                pts = []
                for i, b in enumerate(data_):
                    cx = left + slot * (i + 0.5)
                    bh = (bottom - top) * b["n"] / max(1, n_max)
                    cvp.create_rectangle(cx - bw / 2, bottom - bh, cx + bw / 2, bottom, fill="#2c3442", outline="")
                    if slot >= 26 or i % max(1, int(26 // slot) + 1) == 0:
                        cvp.create_text(cx, bottom + 6, text=b["label"], anchor="n", fill=DIM, font=(FONT, 8),
                                        justify="center")
                    dec = b["w"] + b["l"]
                    if dec:
                        rate = 100 * b["w"] / dec
                        pts.append((cx, bottom - (bottom - top) * rate / 100, rate, b))
                if len(pts) > 1:
                    cvp.create_line(*[c for x, y, _r, _b in pts for c in (x, y)], fill=GOLD, width=2)
                for x, y, rate, b in pts:
                    col = WIN if rate >= 55 else LOSS if rate <= 45 else GOLD
                    cvp.create_oval(x - 4, y - 4, x + 4, y + 4, fill=col, outline=PANEL)
                    if slot >= 34:
                        cvp.create_text(x, y - 12, text="%d %%" % round(rate), fill=FG, font=(FONT, 8))
                cvp.create_text(left, 6, anchor="nw", fill=DIM, font=(FONT, 8),
                                text="Bars = games per %s (left axis) · line = win rate (right axis, dashed = 50 %%)"
                                     % prog["unit"])

            def set_unit(u):
                prog["unit"] = u
                c = load_settings()
                c["verlauf_einheit"] = u
                save_settings(c)
                for k_, b_ in btns_.items():
                    b_.config(bg=GOLD if k_ == u else CARD, fg="#111111" if k_ == u else FG)
                draw_p()
            for u, txt in (("week", "Per week"), ("month", "Per month")):
                btns_[u] = tk.Button(top_, text=txt, command=lambda u=u: set_unit(u), relief="flat", borderwidth=0,
                                     bg=CARD, fg=FG, activebackground=LINE, activeforeground=FG, cursor="hand2",
                                     font=(FONT, 9), padx=10, pady=3)
                btns_[u].pack(side="left", padx=(0, 6))
            set_unit(prog["unit"])
            cvp.bind("<Configure>", draw_p)

        lazy_tabs = {}                                    # Reiter, die erst beim ersten Anzeigen aufgebaut werden

        def build_lazy(_e=None):
            try:
                cur = body.select()
            except tk.TclError:
                return
            job = lazy_tabs.pop(str(cur), None)
            if job:
                job()

        def hide_tabs():
            """In den Settings abgewählte Reiter ausblenden (mindestens einer bleibt sichtbar)."""
            hidden = set(load_settings().get("versteckte_reiter", []))
            tabs = body.tabs()
            names = [body.tab(t_, "text").strip() for t_ in tabs]
            if all(n_ in hidden for n_ in names):
                hidden = set()
            for t_, n_ in zip(tabs, names, strict=False):
                if n_ in hidden:
                    body.hide(t_)

        def pick_tab(i):
            """Reiter i wählen – ist er ausgeblendet, den ersten sichtbaren."""
            try:
                tabs = list(body.tabs())
                vis = [t_ for t_ in tabs if body.tab(t_, "state") != "hidden"]
                if not vis:
                    return
                t_ = tabs[min(max(i, 0), len(tabs) - 1)]
                body.select(t_ if t_ in vis else vis[0])
            except tk.TclError:
                pass

        # ------------------------------------------------------------------ Neutral mode (z. B. Pro-Replays)
        saved_f = saved_folder_of(folder, cfg)              # gespeicherter Ordner: eigener Start-Modus
        neutral = {"on": bool(saved_f.get("neutral") if saved_f else cfg.get("statistik_neutral", False)),
                   "a": None, "b": None, "race": "All",
                   "cell": None, "map": None, "gsearch": "", "psearch": ""}
        flt.update(h2h_o="", h2h_m="")
        tok_n = lambda p: p["race"] + (" (Random)" if p.get("random") and p["race"] != "Random" else "")
        short = lambda n: n.split("#")[0]

        def rate_txt(w, l_):
            return "%d %%" % round(100 * w / (w + l_)) if w + l_ else "–"

        def rate_tag(w, l_, min_n=3):
            if w + l_ < min_n:
                return ()
            q = 100 * w / (w + l_)
            return ("good",) if q >= 55 else ("bad",) if q <= 45 else ()

        def games_tree(parent, items, height=None, mark=None):
            """Neutrale Spieleliste: Team 1 vs Team 2, Sieger hervorgehoben. items: Liste von Spielen (neueste
            zuerst). mark: Spielername, dessen Ergebnis die Zeile grün/rot färbt."""
            box = tk.Frame(parent, bg=BG)
            box.pack(fill="both", expand=True, pady=(4, 0))
            tv = ttk.Treeview(box, columns=("date", "teams", "map", "mode", "len", "win"), show="tree headings",
                              **({"height": height} if height else {}))
            tv.heading("#0", text="Races")
            tv.column("#0", width=150, stretch=False)
            for c, label, wd, anc in (("date", "Date", 120, "w"), ("teams", "Team 1  vs  Team 2", 300, "w"),
                                      ("map", "Map", 160, "w"), ("mode", "Mode", 55, "center"),
                                      ("len", "Length", 60, "e"), ("win", "Winner", 150, "w")):
                tv.heading(c, text=label)
                tv.column(c, width=wd, anchor=anc, stretch=c in ("teams", "map"))
            tv.tag_configure("good", foreground=WIN)
            tv.tag_configure("bad", foreground=LOSS)
            sb = ttk.Scrollbar(box, orient="vertical", command=tv.yview)
            tv.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tv.pack(side="left", fill="both", expand=True)
            stat_trees.append(tv)
            paths_ = {}
            for s_ in items:
                teams = neutral_teams(s_)
                wi = neutral_winner(s_)
                parts = []
                for i, team in enumerate(teams):
                    if i:
                        parts.append(("vs", None))
                    parts += [("race", tok_n(p)) for p in team]
                pic = icon_strip(parts)
                tag = ()
                if mark:
                    pm = next((p for p in s_["players"] if p["name"] == mark), None)
                    if pm:
                        tag = ("good",) if pm.get("result") == RESULT_WIN else (
                            "bad",) if pm.get("result") == RESULT_LOSS else ()
                iid = tv.insert("", "end", text="" if pic else " vs ".join(
                    "+".join(p["race"] for p in t) for t in teams), tags=tag, values=(
                    s_["date"].replace("T", " "), "  vs  ".join("+".join(short(p["name"]) for p in t) for t in teams),
                    s_["map"] or "?", s_["mode"], fmt_time(s_.get("length") or 0),
                    "+".join(short(p["name"]) for p in teams[wi]) if wi is not None else "?"),
                    **({"image": pic} if pic else {}))
                paths_[iid] = s_["path"]

            def open_sel(e):
                item = tv.identify_row(e.y)
                if item in paths_:
                    load_front(paths_[item])
            tv.bind("<Double-1>", open_sel)

            def menu(e):
                item = tv.identify_row(e.y)
                if item not in paths_:
                    return
                m = tk.Menu(win, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
                m.add_command(label="Open replay", command=lambda: load_front(paths_[item]))
                m.add_command(label="📂 Show in Explorer", command=lambda: show_in_explorer([paths_[item]]))
                try:
                    m.tk_popup(e.x_root, e.y_root)
                finally:
                    m.grab_release()
            tv.bind("<Button-3>", menu)
            return tv

        def search_entry(parent, key, placeholder, on_change):
            sv = tk.StringVar(value=neutral.get(key, ""))
            ent = tk.Entry(parent, textvariable=sv, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                           highlightthickness=1, highlightbackground=LINE, highlightcolor=GOLD, font=(FONT, 10))
            ph = tk.Label(ent, text=placeholder, bg=PANEL, fg=EMPTY, font=(FONT, 9))
            if not sv.get():
                ph.place(x=6, rely=0.5, anchor="w")
            ph.bind("<Button-1>", lambda _e: ent.focus_set())
            ent.bind("<FocusIn>", lambda _e: ph.place_forget())
            ent.bind("<FocusOut>", lambda _e: None if sv.get() else ph.place(x=6, rely=0.5, anchor="w"))
            ent.bind("<Escape>", lambda _e: sv.set(""))

            def changed(*_a):
                neutral[key] = sv.get()
                on_change(sv.get())
            sv.trace_add("write", changed)
            return ent

        def toggle_neutral():
            neutral["on"] = not neutral["on"]
            c = load_settings()
            sf = saved_folder_of(folder, c)
            if sf:                                      # beim gespeicherten Ordner mitmerken
                sf["neutral"] = neutral["on"]
            else:
                c["statistik_neutral"] = neutral["on"]
            save_settings(c)
            neutral_look()
            fill(new_tab=int(c.get("statistik_reiter_neutral" if neutral["on"] else "statistik_reiter", 0) or 0))

        def neutral_look():
            on = neutral["on"]
            btn_text(neutral_btn, "👁 Neutral mode", tip_text="Neutral mode: on – all players are treated equally"
                     if on else "Neutral mode: off – statistics from your point of view")
            neutral_btn.config(bg=GOLD if on else CARD, fg="#111111" if on else FG)
            player_lbl.config(text="Neutral – all players are treated equally" if on else player_text)

        def set_pair(a=None, b=None, show=True):
            """Spieler für Head-to-head setzen und (auf Wunsch) den Reiter zeigen."""
            if a is not None:
                neutral["a"] = a or None
            if b is not None:
                neutral["b"] = b or None
            if neutral["a"] and neutral["a"] == neutral["b"]:
                neutral["b"] = None
            fill(new_tab=1 if show else None)

        def fill_neutral(mode, tab_idx):
            nt = compute_neutral(summaries, mode)
            games = nt["games"]
            pl = nt["players"]
            decided = sum(1 for s_ in games if neutral_winner(s_) is not None)
            for value, label in ((len(games), "Games"), (len(pl), "Players"),
                                 (fmt_time(sum(s_.get("length") or 0 for s_ in games) // max(1, len(games))),
                                  "Ø length"),
                                 ("%d %%" % round(100 * decided / len(games)) if games else "–", "With result")):
                b = tk.Frame(head, bg=PANEL)
                b.pack(side="left", padx=(0, 34))
                tk.Label(b, text=str(value), bg=PANEL, fg=GOLD, font=(FONT, 20, "bold")).pack(anchor="w")
                tk.Label(b, text=label, bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")
            tk.Label(head, text="Neutral mode: nothing is counted from your point of view – ideal for replays of\n"
                                "other players (e.g. pros). Double-click a player to compare them head-to-head.",
                     bg=PANEL, fg=DIM, font=(FONT, 9), justify="left").pack(side="left", padx=(10, 0))

            # --- Players
            pp_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pp_, text="Players")
            top_ = tk.Frame(pp_, bg=BG)
            top_.pack(fill="x")
            ttk.Label(top_, text="Double-click a player for head-to-head · right-click to choose player A or B",
                      style="Dim.TLabel").pack(side="left")
            ptv_box = tk.Frame(pp_, bg=BG)
            ptv = ttk.Treeview(ptv_box, columns=("n", "w", "l", "q", "apm", "hero", "last"), show="tree headings")
            ptv.heading("#0", text="Player")
            ptv.column("#0", width=230)
            for c, label, wd in (("n", "Games", 60), ("w", "Wins", 55), ("l", "Losses", 60), ("q", "Rate", 55),
                                 ("apm", "Ø APM", 60), ("hero", "Favourite first hero", 170),
                                 ("last", "Last game", 95)):
                ptv.heading(c, text=label)
                ptv.column(c, width=wd, anchor="w" if c in ("hero", "last") else "e", stretch=c == "hero")
            ptv.tag_configure("good", foreground=WIN)
            ptv.tag_configure("bad", foreground=LOSS)
            stat_trees.append(ptv)
            names_of = {}

            def fill_players(text=""):
                words = text.lower().split()
                ptv.delete(*ptv.get_children())
                names_of.clear()
                for name, d in sorted(pl.items(), key=lambda kv: (-kv[1]["n"], kv[0].lower())):
                    if words and not all(w_ in name.lower() for w_ in words):
                        continue
                    pic = races_strip(d["races"])
                    fh = d["first"].most_common(1)
                    iid = ptv.insert("", "end", text=(" " if pic else "") + short(name), tags=rate_tag(d["w"], d["l"]),
                                     values=(d["n"], d["w"], d["l"], rate_txt(d["w"], d["l"]),
                                             round(sum(d["apm"]) / len(d["apm"])) if d["apm"] else "–",
                                             "%s (%d×)" % (display_name(fh[0][0]), fh[0][1]) if fh else "–",
                                             d["last"][:10]), **({"image": pic} if pic else {}))
                    names_of[iid] = name
            search_entry(top_, "psearch", "🔍  Search player …", fill_players).pack(side="right", ipady=3)
            ptv_box.pack(fill="both", expand=True, pady=(6, 0))
            psb = ttk.Scrollbar(ptv_box, orient="vertical", command=ptv.yview)
            ptv.configure(yscrollcommand=psb.set)
            psb.pack(side="right", fill="y")
            ptv.pack(side="left", fill="both", expand=True)
            fill_players(neutral["psearch"])
            ptv.bind("<Double-1>", lambda e: set_pair(a=names_of[ptv.identify_row(e.y)], b="")
                     if ptv.identify_row(e.y) in names_of else None)

            def pmenu(e):
                item = ptv.identify_row(e.y)
                if item not in names_of:
                    return
                n_ = names_of[item]
                m = tk.Menu(win, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
                m.add_command(label="Set as player A", command=lambda: set_pair(a=n_))
                m.add_command(label="Set as player B", command=lambda: set_pair(b=n_))
                try:
                    m.tk_popup(e.x_root, e.y_root)
                finally:
                    m.grab_release()
            ptv.bind("<Button-3>", pmenu)

            # --- Head-to-head
            ph_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(ph_, text="Head-to-head")
            lazy_tabs[str(ph_)] = lambda: build_h2h(ph_, games, pl)

            # --- Matchups
            pm_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pm_, text="Matchups")
            lazy_tabs[str(pm_)] = lambda: build_matchups(pm_, games, nt["matrix"])

            # --- Heroes
            pe_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pe_, text="Heroes")
            lazy_tabs[str(pe_)] = lambda: build_heroes(pe_, games)

            # --- Maps
            pa_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pa_, text="Maps")
            lazy_tabs[str(pa_)] = lambda: build_maps(pa_, games, nt["maps"])

            # --- Alle Spiele
            pg_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pg_, text="All games")
            lazy_tabs[str(pg_)] = lambda: build_all_games(pg_, games)

            msg.config(text="%d replays analysed · Neutral mode%s" % (
                len(summaries), "" if mode is None else " · Filter: " + mode))
            pick_tab(tab_idx)
            build_lazy()

        def build_h2h(parent, games, pl):
            names = [n for n, _d in sorted(pl.items(), key=lambda kv: (-kv[1]["n"], kv[0].lower()))]
            row = tk.Frame(parent, bg=BG)
            row.pack(fill="x")
            combos = {}

            def combo(key, label):
                tk.Label(row, text=label, bg=BG, fg=DIM, font=(FONT, 10, "bold")).pack(side="left", padx=(0, 6))
                cb = ttk.Combobox(row, values=names, width=26, font=(FONT, 10))
                cb.set(neutral[key] or "")
                cb.pack(side="left")

                def chosen(_e=None):
                    v = cb.get().strip()
                    if v and v not in pl:                  # eingetippter Teil eines Namens -> erster Treffer
                        hits = [n for n in names if v.lower() in n.lower()]
                        v = hits[0] if hits else ""
                    set_pair(**{key: v}, show=True)

                def typed(e):
                    if e.keysym in ("Return", "KP_Enter"):
                        chosen()
                        return
                    v = cb.get().lower()
                    cb.configure(values=[n for n in names if v in n.lower()] if v else names)
                cb.bind("<<ComboboxSelected>>", chosen)
                cb.bind("<KeyRelease>", typed)
                combos[key] = cb
            combo("a", "Player A")
            tk.Label(row, text="  vs  ", bg=BG, fg=GOLD, font=(FONT, 11, "bold")).pack(side="left")
            combo("b", "Player B")
            for txt_, cmd_ in (("⇄ Swap", lambda: (neutral.update(a=neutral["b"], b=neutral["a"]), fill(new_tab=1))),
                               ("✕ Clear", lambda: (neutral.update(a=None, b=None), fill(new_tab=1)))):
                tk.Button(row, text=txt_, command=cmd_, bg=CARD, fg=FG, activebackground=LINE, activeforeground=FG,
                          relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 9), padx=10,
                          pady=3).pack(side="left", padx=(10, 0))
            a, b = neutral["a"], neutral["b"]
            if a and a not in pl:
                a = neutral["a"] = None
            if b and b not in pl:
                b = neutral["b"] = None
            content = tk.Frame(parent, bg=BG)
            content.pack(fill="both", expand=True, pady=(10, 0))
            if not a and not b:
                ttk.Label(content, text="Choose player A (and B) above – or double-click a player in the "
                                        "“Players” tab.", style="Dim.TLabel").pack(anchor="w", pady=20)
                return
            if not a:
                a, b = b, None
            if not b:                                          # nur ein Spieler: Gegner + Mitspieler zur Auswahl
                d = pl[a]
                tk.Label(content, text="%s  –  %d games, %d–%d (%s)%s" % (
                    short(a), d["n"], d["w"], d["l"], rate_txt(d["w"], d["l"]),
                    ("  ·  Ø APM %d" % round(sum(d["apm"]) / len(d["apm"]))) if d["apm"] else ""),
                    bg=BG, fg=GOLD, font=(FONT, 12, "bold")).pack(anchor="w")
                foes, mates = neutral_relations(games, a)
                grid = ttk.Frame(content)
                grid.pack(fill="both", expand=True, pady=(8, 0))
                races_of = {n: pl[n]["races"] for n in pl}
                table(grid, "Opponents of %s (wins = %s's wins) – click one to compare" % (short(a), short(a)),
                      foes, search="h2h_o", on_pick=lambda n: set_pair(b=n) if n else None, show=short,
                      img=lambda n: races_strip(races_of.get(n))).grid(row=0, column=0, sticky="nsew")
                table(grid, "Teammates of %s – click one to compare" % short(a), mates, search="h2h_m",
                      on_pick=lambda n: set_pair(b=n) if n else None, show=short,
                      img=lambda n: races_strip(races_of.get(n))).grid(row=0, column=1, sticky="nsew", padx=(10, 0))
                grid.columnconfigure(0, weight=1, uniform="h2")
                grid.columnconfigure(1, weight=1, uniform="h2")
                grid.rowconfigure(0, weight=1)
                return
            vs, together = neutral_pair(games, a, b)
            wa = sum(1 for _s, pa, _pb in vs if pa.get("result") == RESULT_WIN)
            wb = sum(1 for _s, pa, _pb in vs if pa.get("result") == RESULT_LOSS)   # Niederlage A = Sieg B
            score = tk.Frame(content, bg=PANEL, padx=14, pady=10)
            score.pack(fill="x")
            tk.Label(score, text=short(a), bg=PANEL, fg=FG, font=(FONT, 16, "bold")).pack(side="left")
            tk.Label(score, text="  %d – %d  " % (wa, wb), bg=PANEL,
                     fg=WIN if wa > wb else LOSS if wb > wa else GOLD, font=(FONT, 22, "bold")).pack(side="left")
            tk.Label(score, text=short(b), bg=PANEL, fg=FG, font=(FONT, 16, "bold")).pack(side="left")
            extra = ["%d games against each other" % len(vs)]
            if len(vs) > wa + wb:
                extra.append("%d without result" % (len(vs) - wa - wb))
            if vs:
                extra.append("Ø length %s" % fmt_time(sum(s_.get("length") or 0 for s_, _a, _b in vs) // len(vs)))
            if together:
                tw = sum(1 for _s, pa, _pb in together if pa.get("result") == RESULT_WIN)
                tl = sum(1 for _s, pa, _pb in together if pa.get("result") == RESULT_LOSS)
                extra.append("together: %d games, %d–%d" % (len(together), tw, tl))
            tk.Label(score, text="   ·   ".join(extra), bg=PANEL, fg=DIM, font=(FONT, 9)).pack(side="left",
                                                                                         padx=(24, 0))
            if not vs and not together:
                ttk.Label(content, text="These two players never met in the replays of this folder.",
                          style="Dim.TLabel").pack(anchor="w", pady=20)
                return
            grid = ttk.Frame(content)
            grid.pack(fill="x", pady=(8, 0))
            by_map, a_hero, b_hero, a_race, b_race = {}, {}, {}, {}, {}

            def add(dct, key, won, lost):
                n_, w_, l_ = dct.get(key, (0, 0, 0))
                dct[key] = (n_ + 1, w_ + won, l_ + lost)
            for s_, pa, pb in vs:
                wa_, la_ = pa.get("result") == RESULT_WIN, pa.get("result") == RESULT_LOSS
                add(by_map, s_["map"] or "?", wa_, la_)
                add(a_race, tok_n(pa), wa_, la_)
                add(b_race, tok_n(pb), la_, wa_)                    # B gewinnt, wenn A verliert
                if pa.get("heroes"):
                    add(a_hero, pa["heroes"][0], wa_, la_)
                if pb.get("heroes"):
                    add(b_hero, pb["heroes"][0], la_, wa_)
            for i, (title, rows, first, show, im_) in enumerate((
                    ("By map (%s's record)" % short(a), by_map, "Map", lambda k: k, None),
                    ("%s: race" % short(a), a_race, "Race", lambda k: k,
                     lambda k: icon_strip([("race", k)])),
                    ("%s: first hero" % short(a), a_hero, "Hero", display_name, lambda k: icon_strip([("code", k)])),
                    ("%s: race" % short(b), b_race, "Race", lambda k: k, lambda k: icon_strip([("race", k)])),
                    ("%s: first hero" % short(b), b_hero, "Hero", display_name,
                     lambda k: icon_strip([("code", k)])))):
                table(grid, title, rows, first, show=show, img=im_, height=5, min_color=2).grid(
                    row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
                grid.columnconfigure(i, weight=2 if i == 0 else 1, uniform="hh" if i else None)
            ttk.Label(content, text="Games – green/red = result of %s · double-click opens the replay" % short(a),
                      style="Dim.TLabel").pack(anchor="w", pady=(10, 0))
            games_tree(content, [s_ for s_, _a, _b in reversed(vs + together)], mark=a)

        def build_matchups(parent, games, matrix):
            ttk.Label(parent, text="Record of each race (rows) against each opponent race (columns), counted per "
                                   "player and opponent – click a field to see the games", style="Dim.TLabel").pack(
                anchor="w")
            grid = tk.Frame(parent, bg=PANEL, padx=12, pady=10)
            grid.pack(anchor="w", pady=(6, 0))
            listbox = tk.Frame(parent, bg=BG)
            listbox.pack(fill="both", expand=True, pady=(8, 0))

            def show_cell(r1, r2):
                neutral["cell"] = (r1, r2)
                for w_ in listbox.winfo_children():
                    w_.destroy()
                hits = [s_ for s_ in reversed(games) if any(
                    p["race"] == r1 and any(o["race"] == r2 and o["team"] != p["team"] for o in s_["players"])
                    for p in s_["players"])]
                ttk.Label(listbox, text="%s vs %s – %d games" % (r1, r2, len(hits)), style="Dim.TLabel").pack(
                    anchor="w")
                games_tree(listbox, hits)
            tk.Label(grid, text="", bg=PANEL).grid(row=0, column=0)
            for j, rc in enumerate(NEUTRAL_RACES):
                pic = icon_strip([("race", rc)], size=24)
                tk.Label(grid, text="vs " + rc, image=pic, compound="left", bg=PANEL, fg=DIM,
                         font=(FONT, 9, "bold"), padx=6).grid(row=0, column=j + 1, padx=10, pady=(0, 6))
            for i, r1 in enumerate(NEUTRAL_RACES):
                pic = icon_strip([("race", r1)], size=24)
                tk.Label(grid, text=r1, image=pic, compound="left", bg=PANEL, fg=FG, font=(FONT, 10, "bold"),
                         padx=6, anchor="w").grid(row=i + 1, column=0, sticky="w", pady=3)
                for j, r2 in enumerate(NEUTRAL_RACES):
                    n_, w_, l_ = matrix.get((r1, r2), (0, 0, 0))
                    if not n_:
                        txt, colr = "–", EMPTY
                    else:
                        txt = "%d–%d  (%s)" % (w_, l_, rate_txt(w_, l_))
                        tg = rate_tag(w_, l_)
                        colr = WIN if tg == ("good",) else LOSS if tg == ("bad",) else FG
                        if r1 == r2:
                            colr = DIM                        # Spiegel-Matchup: immer etwa 50 %
                    cell = tk.Label(grid, text=txt, bg=CARD, fg=colr, font=(FONT, 10), width=16, pady=6,
                                    cursor="hand2" if n_ else "")
                    cell.grid(row=i + 1, column=j + 1, padx=4, pady=3)
                    if n_:
                        cell.bind("<Button-1>", lambda _e, a_=r1, b_=r2: show_cell(a_, b_))
            if neutral["cell"]:
                show_cell(*neutral["cell"])
            else:
                ttk.Label(listbox, text="Click a field above to list its games.", style="Dim.TLabel").pack(anchor="w")

        def build_heroes(parent, games):
            row = tk.Frame(parent, bg=BG)
            row.pack(fill="x")
            tk.Label(row, text="Race", bg=BG, fg=DIM).pack(side="left", padx=(0, 6))
            htv_box = tk.Frame(parent, bg=BG)
            htv = ttk.Treeview(htv_box, columns=("n", "pick", "first", "w", "l", "q"), show="tree headings")
            htv.heading("#0", text="Hero")
            htv.column("#0", width=220)
            for c, label, wd in (("n", "Games", 65), ("pick", "Picked in", 80), ("first", "As 1st hero", 85),
                                 ("w", "Wins", 60), ("l", "Losses", 65), ("q", "Rate", 60)):
                htv.heading(c, text=label)
                htv.column(c, width=wd, anchor="e", stretch=False)
            htv.tag_configure("good", foreground=WIN)
            htv.tag_configure("bad", foreground=LOSS)
            stat_trees.append(htv)
            race_btns = {}

            def fill_heroes():
                race = neutral["race"]
                for r_, b_ in race_btns.items():
                    b_.config(bg=GOLD if r_ == race else CARD, fg="#111111" if r_ == race else FG)
                stats_, slots = {}, 0
                for s_ in games:
                    for p in s_["players"]:
                        if race != "All" and p["race"] != race:
                            continue
                        slots += 1
                        won, lost = p.get("result") == RESULT_WIN, p.get("result") == RESULT_LOSS
                        for i, h in enumerate(dict.fromkeys(p.get("heroes") or [])):
                            d = stats_.setdefault(h, [0, 0, 0, 0])
                            d[0] += 1
                            d[1] += i == 0
                            d[2] += won
                            d[3] += lost
                htv.delete(*htv.get_children())
                for h, (n_, first, w_, l_) in sorted(stats_.items(), key=lambda kv: (-kv[1][0], kv[0])):
                    pic = icon_strip([("code", h)])
                    htv.insert("", "end", text=(" " if pic else "") + display_name(h), tags=rate_tag(w_, l_),
                               values=(n_, "%d %%" % round(100 * n_ / slots) if slots else "–", first, w_, l_,
                                       rate_txt(w_, l_)), **({"image": pic} if pic else {}))

            def pick_race(r_):
                neutral["race"] = r_
                fill_heroes()
            for r_ in ("All",) + NEUTRAL_RACES:
                b_ = tk.Button(row, text=r_, command=lambda r_=r_: pick_race(r_), bg=CARD, fg=FG,
                               activebackground=LINE, activeforeground=FG, relief="flat", borderwidth=0,
                               cursor="hand2", font=(FONT, 9), padx=10, pady=3)
                b_.pack(side="left", padx=(0, 4))
                race_btns[r_] = b_
            ttk.Label(row, text="“Picked in” = share of all players of this race who played the hero",
                      style="Dim.TLabel").pack(side="right")
            htv_box.pack(fill="both", expand=True, pady=(6, 0))
            hsb = ttk.Scrollbar(htv_box, orient="vertical", command=htv.yview)
            htv.configure(yscrollcommand=hsb.set)
            hsb.pack(side="right", fill="y")
            htv.pack(side="left", fill="both", expand=True)
            fill_heroes()

        def build_maps(parent, games, maps):
            ttk.Label(parent, text="Record of each race per map (all players) – click a map to see its games",
                      style="Dim.TLabel").pack(anchor="w")
            box = tk.Frame(parent, bg=BG)
            box.pack(fill="x", pady=(6, 0))
            mtv = ttk.Treeview(box, columns=("n", "len") + NEUTRAL_RACES, show="tree headings",
                               height=min(12, max(3, len(maps))))
            mtv.heading("#0", text="Map")
            mtv.column("#0", width=200)
            mtv.heading("n", text="Games")
            mtv.column("n", width=60, anchor="e", stretch=False)
            mtv.heading("len", text="Ø length")
            mtv.column("len", width=70, anchor="e", stretch=False)
            for rc in NEUTRAL_RACES:
                mtv.heading(rc, text=rc)
                mtv.column(rc, width=120, anchor="center", stretch=False)
            msb = ttk.Scrollbar(box, orient="vertical", command=mtv.yview)
            mtv.configure(yscrollcommand=msb.set)
            msb.pack(side="right", fill="y")
            mtv.pack(side="left", fill="x", expand=True)
            stat_trees.append(mtv)
            map_of = {}
            for mp, d in sorted(maps.items(), key=lambda kv: (-kv[1]["n"], kv[0])):
                cells = []
                for rc in NEUTRAL_RACES:
                    n_, w_, l_ = d["race"].get(rc, (0, 0, 0))
                    cells.append("%d–%d (%s)" % (w_, l_, rate_txt(w_, l_)) if n_ else "–")
                iid = mtv.insert("", "end", text=mp, values=(d["n"], fmt_time(d["ms"] // max(1, d["n"])), *cells))
                map_of[iid] = mp
            listbox = tk.Frame(parent, bg=BG)
            listbox.pack(fill="both", expand=True, pady=(8, 0))

            def show_map(mp):
                neutral["map"] = mp
                for w_ in listbox.winfo_children():
                    w_.destroy()
                hits = [s_ for s_ in reversed(games) if (s_["map"] or "?") == mp]
                ttk.Label(listbox, text="%s – %d games" % (mp, len(hits)), style="Dim.TLabel").pack(anchor="w")
                games_tree(listbox, hits)
            mtv.bind("<<TreeviewSelect>>", lambda _e: show_map(map_of[mtv.focus()]) if mtv.focus() in map_of
                     else None)
            if neutral["map"] in maps:
                show_map(neutral["map"])

        def build_all_games(parent, games):
            top_ = tk.Frame(parent, bg=BG)
            top_.pack(fill="x")
            ttk.Label(top_, text="All games, newest first · double-click opens the replay",
                      style="Dim.TLabel").pack(side="left")
            holder = tk.Frame(parent, bg=BG)

            def fill_games(text=""):
                for w_ in holder.winfo_children():
                    w_.destroy()
                words = text.lower().split()
                hits = [s_ for s_ in reversed(games) if not words or all(
                    any(wd in p["name"].lower() for p in s_["players"]) or wd in (s_["map"] or "").lower()
                    for wd in words)]
                games_tree(holder, hits)
            search_entry(top_, "gsearch", "🔍  Player or map …", fill_games).pack(side="right", ipady=3)
            holder.pack(fill="both", expand=True)
            fill_games(neutral["gsearch"])

        def fill(*_a, new_tab=None):
            mode = None if mode_var.get() == "All modes" else mode_var.get()
            lazy_tabs.clear()
            for w in head.winfo_children():
                w.destroy()
            try:
                tab_idx = body.index(body.select()) if body.tabs() else 0
            except tk.TclError:
                tab_idx = 0
            if new_tab is not None:
                tab_idx = new_tab
            for t in body.tabs():
                body.forget(t)
                try:
                    win.nametowidget(t).destroy()
                except (KeyError, tk.TclError):
                    pass
            if neutral["on"]:
                fill_neutral(mode, tab_idx)
                return
            st = compute_stats(summaries, me, mode, flt["mate"])
            if flt["mate"]:                                # Hinweis + Knopf zum Zurücksetzen
                badge = tk.Label(head, text="  Only team games with %s   ✕  " % flt["mate"], bg=GOLD, fg=BG,
                                 font=(FONT, 10, "bold"), cursor="hand2", pady=3)
                badge.pack(side="right", anchor="n")
                badge.bind("<Button-1>", lambda _e: pick_mate(None))
            decided = st["win"] + st["loss"]
            apms = [a for _d, a, _w, _r in st["apm"]]
            for value, label in (
                    (st["games"], "Games"), (st["win"], "Wins"), (st["loss"], "Losses"),
                    ("%d %%" % round(100 * st["win"] / decided) if decided else "–", "Win rate"),
                    (round(sum(apms) / len(apms)) if apms else "–", "Ø APM")):
                b = tk.Frame(head, bg=PANEL)
                b.pack(side="left", padx=(0, 34))
                tk.Label(b, text=str(value), bg=PANEL, fg=GOLD, font=(FONT, 20, "bold")).pack(anchor="w")
                tk.Label(b, text=label, bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")
            if st["open"]:
                tk.Label(head, text="%d games without a detectable result" % st["open"], bg=PANEL, fg=EMPTY,
                         font=(FONT, 8)).pack(side="right", anchor="s")
            cur, best_w, best_l = streaks(st["results"])
            sess = sessions(st["results"])
            today = datetime.date.today().isoformat()
            t_games = [r_ for r_ in st["results"] if r_[0][:10] == today]
            info_lines = []
            if cur:
                info_lines.append(("Current streak: %d %s" % (abs(cur), "wins" if cur > 0 else "losses"),
                                   WIN if cur > 0 else LOSS))
            info_lines.append(("Best win streak: %d  ·  worst losing streak: %d" % (best_w, best_l), DIM))
            if t_games:
                info_lines.append(("Today: %d games, %d–%d" % (
                    len(t_games), sum(1 for r_ in t_games if r_[1] == RESULT_WIN),
                    sum(1 for r_ in t_games if r_[1] == RESULT_LOSS)), FG))
            elif sess:
                last = sess[-1]
                info_lines.append(("Last session %s: %d games, %d–%d" % (
                    last["start"].strftime("%Y-%m-%d"), last["games"], last["win"], last["loss"]), DIM))
            sbox = tk.Frame(head, bg=PANEL)
            sbox.pack(side="left", padx=(0, 20))
            for txt, colr in info_lines:
                tk.Label(sbox, text=txt, bg=PANEL, fg=colr, font=(FONT, 9)).pack(anchor="w")
            last10 = sorted(st["results"])[-10:][::-1]
            if last10:                                    # letzte 10 Spiele als Punkte (neu -> alt)
                fbox = tk.Frame(head, bg=PANEL)
                fbox.pack(side="left", padx=(30, 0))
                tk.Label(fbox, text="Last %d games  (newest left)" % len(last10), bg=PANEL, fg=DIM,
                         font=(FONT, 9)).pack(anchor="w")
                d_, gap_ = 20, 6
                fcv = tk.Canvas(fbox, bg=PANEL, highlightthickness=0, width=len(last10) * (d_ + gap_), height=d_ + 6)
                fcv.pack(anchor="w", pady=(4, 0))
                for j, (_dt, res_, _ln) in enumerate(last10):
                    colr = WIN if res_ == RESULT_WIN else LOSS if res_ == RESULT_LOSS else EMPTY
                    x0 = j * (d_ + gap_) + 2
                    fcv.create_oval(x0, 3, x0 + d_, 3 + d_, fill=colr, outline=GOLD if j == 0 else PANEL,
                                    width=2)

            p1 = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(p1, text="Win rates")
            def matchup_img(k):
                mine, _, theirs = k.partition(" vs ")
                return icon_strip([("race", mine), ("vs", None)] + [("race", r_) for r_ in theirs.split("+")])
            for i, (title, rows, first, im_) in enumerate((("By matchup", st["by_matchup"], "Matchup", matchup_img),
                                                           ("By map", st["by_map"], "Map", None),
                                                           ("By mode", st["by_mode"], "Mode", None),
                                                           ("By game length", st["by_length"], "Length", None))):
                table(p1, title, rows, first, img=im_, img_only=bool(im_)).grid(
                    row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
                p1.columnconfigure(i, weight=1, uniform="s")
            p1.rowconfigure(0, weight=1)

            p2 = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(p2, text="Teammates & opponents")
            body.insert(0, p2)                         # Mitspieler & Gegner als erster Reiter, vor den Siegquoten
            table(p2, "Teammates (wins = wins together) – click a name to show only games with them",
                  st["mates"], search="mates", on_pick=pick_mate, active=flt["mate"],
                  img=lambda n: races_strip(st["mates_race"].get(n))).grid(
                row=0, column=0, sticky="nsew")
            table(p2, "Opponents (wins = your wins against them) – double-click for a profile", st["foes"],
                  search="foes", on_open=open_profile,
                  img=lambda n: races_strip(st["foes_race"].get(n))).grid(
                row=0, column=1, sticky="nsew", padx=(10, 0))
            p2.columnconfigure(0, weight=1, uniform="s")
            p2.columnconfigure(1, weight=1, uniform="s")
            p2.rowconfigure(0, weight=1)

            ph = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(ph, text="Heroes")

            def hero_vs_img(k):
                hero, races = k.split("|", 1)
                return icon_strip([("code", hero), ("vs", None)] + [("race", r_) for r_ in races.split("+")])
            for i, (title, rows, first, show, im_) in enumerate((
                    ("Win rate by first hero", st["first_hero"], "First hero", display_name,
                     lambda k: icon_strip([("code", k)])),
                    ("Win rate by hero combination", st["combo"], "Heroes",
                     lambda k: " + ".join(display_name(c) for c in k.split(" + ")),
                     lambda k: icon_strip([("code", c) for c in k.split(" + ")])),
                    ("First hero vs opponent races", st["hero_vs"], "Hero vs Race",
                     lambda k: display_name(k.split("|", 1)[0]), hero_vs_img))):
                table(ph, title, rows, first, show=show, img=im_, img_only=True).grid(
                    row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
                ph.columnconfigure(i, weight=1, uniform="h")
            ph.rowconfigure(0, weight=1)

            pm = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pm, text="Maps × races")
            ttk.Label(pm, text="Your record per map against each opponent race (wins–losses, win rate)",
                      style="Dim.TLabel").pack(anchor="w")
            mgrid = tk.Frame(pm, bg=PANEL, padx=10, pady=8)
            mgrid.pack(fill="x", pady=(4, 0))
            race_cols = ["Human", "Orc", "Undead", "Night Elf"]
            tk.Label(mgrid, text="Map", bg=PANEL, fg=DIM, font=(FONT, 9, "bold")).grid(row=0, column=0, sticky="w")
            for j, rc in enumerate(race_cols):
                tk.Label(mgrid, text="vs " + rc, bg=PANEL, fg=DIM, font=(FONT, 9, "bold")).grid(
                    row=0, column=j + 1, padx=18)
            for i, (mp, per_race) in enumerate(sorted(st["map_race"].items(),
                                                      key=lambda kv: -sum(v[0] for v in kv[1].values()))):
                tk.Label(mgrid, text=mp, bg=PANEL, fg=FG, font=(FONT, 10)).grid(row=i + 1, column=0, sticky="w",
                                                                              pady=2)
                for j, rc in enumerate(race_cols):
                    n, w, l = per_race.get(rc, (0, 0, 0))
                    if not n:
                        txt, colr = "–", EMPTY
                    else:
                        dec = w + l
                        rate = round(100 * w / dec) if dec else None
                        txt = "%d–%d" % (w, l) + ("  (%d %%)" % rate if rate is not None else "")
                        colr = FG if rate is None or dec < 2 else WIN if rate >= 55 else LOSS if rate <= 45 else FG
                    tk.Label(mgrid, text=txt, bg=PANEL, fg=colr, font=(FONT, 10)).grid(row=i + 1, column=j + 1)

            ps_ = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(ps_, text="Sessions")
            stv = ttk.Treeview(ps_, columns=("time", "n", "w", "l", "q", "dur"), show="tree headings")
            stv.heading("#0", text="Date")
            stv.column("#0", width=140)
            for c, label, wd in (("time", "Time", 120), ("n", "Games", 70), ("w", "Wins", 70), ("l", "Losses", 70),
                                 ("q", "Rate", 70), ("dur", "Playing time", 110)):
                stv.heading(c, text=label)
                stv.column(c, width=wd, anchor="e" if c != "time" else "w", stretch=False)
            stv.tag_configure("good", foreground=WIN)
            stv.tag_configure("bad", foreground=LOSS)
            stv.tag_configure("game", foreground=DIM)
            stv.tag_configure("game_good", foreground=WIN)
            stv.tag_configure("game_bad", foreground=LOSS)
            stv.pack(fill="both", expand=True)
            stat_trees.append(stv)
            by_date = []
            for s_, mine_ in st["list"]:
                try:
                    by_date.append((datetime.datetime.fromisoformat(s_["date"]), s_, mine_))
                except (ValueError, TypeError):
                    pass
            by_date.sort(key=lambda x: x[0])
            dates_ = [x[0] for x in by_date]
            game_path, pending = {}, {}
            tok_ = lambda p: p["race"] + (" (Random)" if p.get("random") and p["race"] != "Random" else "")
            for se in reversed(sess):
                dec = se["win"] + se["loss"]
                rate = round(100 * se["win"] / dec) if dec else None
                tag = () if rate is None else ("good",) if rate >= 55 else ("bad",) if rate <= 45 else ()
                parent = stv.insert("", "end", text=se["start"].strftime("%Y-%m-%d  (%a)"), tags=tag, values=(
                    "%s – %s" % (se["start"].strftime("%H:%M"), se["end"].strftime("%H:%M")), se["games"],
                    se["win"], se["loss"], "%d %%" % rate if rate is not None else "–", fmt_time(se["ms"])))
                lo_ = bisect.bisect_left(dates_, se["start"])
                hi_ = bisect.bisect_right(dates_, se["end"])
                if hi_ > lo_:                              # Spiele erst beim Aufklappen eintragen (schneller)
                    pending[parent] = by_date[lo_:hi_][::-1]       # neueste Spiele oben
                    stv.insert(parent, "end", text="  …")

            def expand(parent):
                games_ = pending.pop(parent, None)
                if games_ is None:
                    return
                stv.delete(*stv.get_children(parent))
                for d_, s_, mine_ in games_:
                    res = mine_.get("result")
                    mates_ = [mine_] + [p for p in s_["players"] if p["team"] == mine_["team"] and p is not mine_]
                    foes_ = [p for p in s_["players"] if p["team"] != mine_["team"]]
                    pic = icon_strip([("race", tok_(p)) for p in mates_] + [("vs", None)]
                                     + [("race", tok_(p)) for p in foes_])
                    txt = "  %s   %s  vs  %s   ·  %s" % (
                        d_.strftime("%H:%M"), "+".join(p["name"].split("#")[0] for p in mates_),
                        "+".join(p["name"].split("#")[0] for p in foes_) or "?", s_["map"] or "?")
                    gid = stv.insert(parent, "end", text=txt, tags=(
                        "game_good" if res == RESULT_WIN else "game_bad" if res == RESULT_LOSS else "game",),
                        values=("", "", "", "", res or "?", fmt_time(s_.get("length") or 0)),
                        **({"image": pic} if pic else {}))
                    game_path[gid] = s_["path"]
            stv.bind("<<TreeviewOpen>>", lambda _e: expand(stv.focus()))

            def session_dclick(e):
                item = stv.identify_row(e.y)
                if item in game_path:                    # Spiel -> im Tool öffnen
                    load_front(game_path[item])
                    return "break"
                if item:                                 # Sitzung -> auf-/zuklappen
                    expand(item)
                    stv.item(item, open=not stv.item(item, "open"))
                    return "break"
            stv.bind("<Double-1>", session_dclick)
            tk.Label(ps_, text="Double-click a session to show its games · double-click a game to open it",
                     bg=BG, fg=EMPTY, font=(FONT, 8)).pack(anchor="w", pady=(4, 0))

            p3 = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(p3, text="APM history")
            cv = tk.Canvas(p3, bg=PANEL, highlightthickness=0)
            cv.pack(fill="both", expand=True)
            points = st["apm"]

            def draw(_e=None):
                cv.delete("all")
                w, h = cv.winfo_width(), cv.winfo_height()
                if w < 100 or not points:
                    cv.create_text(w / 2, h / 2, text="No data", fill=DIM)
                    return
                left, right_pad, top, bottom = 46, 16, 20, h - 34
                vals = [a for _d, a, _w, _r in points]
                hi = (max(vals) // 50 + 1) * 50
                lo = max(0, (min(vals) // 50 - 1) * 50)
                sx = (w - left - right_pad) / max(1, len(points) - 1)
                sy = (bottom - top) / max(1, hi - lo)
                for v in range(int(lo), int(hi) + 1, 50):
                    y = bottom - (v - lo) * sy
                    cv.create_line(left, y, w - right_pad, y, fill=LINE)
                    cv.create_text(left - 6, y, text=str(v), anchor="e", fill=DIM, font=(FONT, 8))
                step = max(1, len(points) // 8)
                for i in range(0, len(points), step):
                    cv.create_text(left + i * sx, bottom + 12, text=points[i][0][:10], fill=DIM, font=(FONT, 8))
                avg = []
                for i in range(len(points)):
                    window = vals[max(0, i - 9):i + 1]
                    avg.append(sum(window) / len(window))
                if len(avg) > 1:
                    cv.create_line(*[c for i, v in enumerate(avg) for c in (left + i * sx, bottom - (v - lo) * sy)],
                                   fill=GOLD, width=2, smooth=True)
                for i, (_d, a, won, res) in enumerate(points):
                    x, y = left + i * sx, bottom - (a - lo) * sy
                    col = WIN if res == RESULT_WIN else LOSS if res == RESULT_LOSS else DIM
                    cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill=col, outline=col)
                cv.create_text(w - right_pad, 4, anchor="ne", fill=DIM, font=(FONT, 8),
                               text="Dots = games (green win, red loss) · line = average of the last 10")
            cv.bind("<Configure>", draw)

            p4 = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(p4, text="Typical hotkeys")
            tv = ttk.Treeview(p4, columns=("label", "share", "other", "press"), show="headings")
            for c, label, wd in (("label", "Mostly assigned to", 260), ("share", "Share", 70),
                                 ("other", "Also", 360), ("press", "Ø pressed / game", 130)):
                tv.heading(c, text=label)
                tv.column(c, width=wd, anchor="e" if c in ("share", "press") else "w")
            tv.pack(fill="both", expand=True)
            for k in "1234567890":
                counts = st["keys"][k]
                used = sum(counts.values())
                presses = st["presses"][k]
                avg_p = sum(presses) / len(presses) if presses else 0
                if not used and not avg_p:
                    continue
                top_label, top_n = counts.most_common(1)[0] if counts else ("–", 0)
                others = ", ".join("%s (%d)" % kv for kv in counts.most_common(4)[1:])
                tv.insert("", "end", text=k, values=(
                    "Key %s:  %s" % (k, top_label), "%d %%" % round(100 * top_n / st["games"]) if st["games"] else "–",
                    others, "%.0f" % avg_p))
            pg = ttk.Frame(body, padding=(0, 8, 0, 0))
            body.add(pg, text="Games")
            body.insert(1, pg)                         # direkt nach „Teammates & opponents“
            lazy_tabs[str(pg)] = lambda pg=pg, st=st: build_games_tab(pg, st)

            pn = ttk.Frame(body, padding=(0, 8, 0, 0))     # Nemesis: öfter verloren als gewonnen
            body.add(pn, text="Nemesis")
            body.insert(2, pn)
            nem = {n: v for n, v in st["foes"].items() if v[2] > v[1] and v[0] >= 2}
            if nem:
                table(pn, "Opponents you lose to more often than you beat (at least 2 games) – double-click for a "
                          "profile", nem, search="nem", on_open=open_profile,
                      img=lambda n: races_strip(st["foes_race"].get(n)), min_color=1).pack(fill="both", expand=True)
            else:
                ttk.Label(pn, text="No nemesis yet – there is no opponent (with at least 2 games) you lose to more "
                                   "often than you beat.", style="Dim.TLabel").pack(anchor="w", pady=20)

            pp = ttk.Frame(body, padding=(0, 8, 0, 0))     # Verlauf nach Woche / Monat
            body.add(pp, text="Progress")
            body.insert(body.index(ps_) + 1, pp)
            build_progress_tab(pp, st)
            hide_tabs()
            msg.config(text="%d replays analysed%s%s" % (
                len(summaries), "" if mode is None else " · Filter: " + mode,
                " · with %s: %d games" % (flt["mate"], st["games"]) if flt["mate"] else ""))
            pick_tab(tab_idx)
            build_lazy()
        body.bind("<<NotebookTabChanged>>", build_lazy, add="+")
        neutral_look()
        tab_key = lambda: "statistik_reiter_neutral" if neutral["on"] else "statistik_reiter"
        try:                                        # zuletzt benutzter Reiter
            fill(new_tab=int(cfg.get(tab_key(), 0) or 0))
        except (ValueError, TypeError):
            fill(new_tab=0)

        def remember_tab(_e=None):
            try:
                i = body.index(body.select())
            except tk.TclError:
                return
            c = load_settings()
            if c.get(tab_key()) != i:
                c[tab_key()] = i
                save_settings(c)
        body.bind("<<NotebookTabChanged>>", remember_tab, add="+")
        show_default_state()

    def show_chat():
        rep = state["replay"]
        if not rep:
            messagebox.showinfo("In-game chat", "Please select a replay first.", parent=root)
            return
        win = state.get("chat_win")
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass
        win = tk.Toplevel(root)
        state["chat_win"] = win
        win.title("In-game chat – %s" % os.path.basename(rep.path))
        place(win, 760, 520)
        win.configure(bg=BG)

        bar = tk.Frame(win, bg=BG, padx=12, pady=8)
        bar.pack(fill="x")
        channels = sorted({chat_channel(m) for _t, _p, m, _x in rep.chat},
                          key=["All", "Allies", "Observers", "Private"].index)
        shown = {c: tk.BooleanVar(value=True) for c in channels}
        tk.Label(bar, text="%d messages" % len(rep.chat), bg=BG, fg=GOLD,
                 font=(FONT, 11, "bold")).pack(side="left")
        for c in channels:
            ttk.Checkbutton(bar, text=c, variable=shown[c], command=lambda: fill()).pack(side="left", padx=(14, 0))

        body = tk.Frame(win, bg=BG, padx=12)
        body.pack(fill="both", expand=True)
        txt = tk.Text(body, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                      font=(FONT, 10), padx=10, pady=8, spacing1=2, spacing3=2)
        make_copyable(txt)
        sb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.tag_configure("time", foreground=DIM)
        txt.tag_configure("chan", foreground=EMPTY)
        for pl in rep.players.values():
            txt.tag_configure("p%d" % pl.pid, foreground=PLAYER_COLORS[pl.color % len(PLAYER_COLORS)],
                              font=(FONT, 10, "bold"))

        def fill():
            txt.configure(state="normal")
            txt.delete("1.0", "end")
            n = 0
            for t, pid, mode, text in rep.chat:
                ch = chat_channel(mode)
                if not shown[ch].get():
                    continue
                pl = rep.players.get(pid)
                txt.insert("end", "%6s  " % fmt_time(t), "time")
                txt.insert("end", "[%s] " % ch, "chan")
                txt.insert("end", (pl.name.split("#")[0] if pl else "?") + ": ", "p%d" % pid)
                txt.insert("end", text + "\n")
                n += 1
            if not n:
                txt.insert("end", "Nothing was written in this replay." if not rep.chat
                           else "No messages in the selected channels.", "time")
            txt.tag_raise("sel")
            txt.configure(state="disabled")

        def copy_chat():
            root.clipboard_clear()
            root.clipboard_append(txt.get("1.0", "end").strip())
        foot = tk.Frame(win, bg=BG, padx=12, pady=8)
        foot.pack(fill="x")
        btn_text(ttk.Button(foot, command=copy_chat), "Copy chat").pack(side="right")
        fill()

    def player_menu(pl, event):
        menu = tk.Menu(root, tearoff=0, bg=PANEL, fg=FG, activebackground=LINE, activeforeground=GOLD)
        menu.add_command(label="Open %s's profile on w3champions.com" % pl.name,
                         command=lambda: webbrowser.open(w3c_url(pl.name)))
        menu.add_command(label="Copy player name", command=lambda: copy_name(pl.name))
        menu.add_command(label="Player profile (all games with %s)…" % pl.name.split("#")[0],
                         command=lambda: profile_window(pl.name))
        menu.add_separator()
        rep = state["replay"]
        other = state.get("compare")
        same = bool(other) and other[0].path == rep.path and other[1].pid == pl.pid   # auch nach erneutem Öffnen
        if same:
            menu.add_command(label="Forget comparison (%s)" % pl.name.split("#")[0],
                             command=lambda: forget_compare())
        else:
            menu.add_command(label="Remember for comparison", command=lambda: remember_compare(rep, pl))
        if other and not same:
            menu.add_command(label="Compare with %s (%s)" % (other[1].name.split("#")[0],
                                                               os.path.basename(other[0].path)[:40]),
                             command=lambda: compare_window(other, (rep, pl)))
            menu.add_command(label="Forget comparison (%s)" % other[1].name.split("#")[0],
                             command=lambda: forget_compare())
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def fit_content(win):
        """Fenster so weit vergrößern, dass der ganze Inhalt sichtbar ist (höchstens bis zur Bildschirmhöhe)."""
        try:
            win.update_idletasks()
            need_w, need_h = win.winfo_reqwidth(), win.winfo_reqheight()
            cur_w, cur_h = win.winfo_width(), win.winfo_height()
            max_h = win.winfo_screenheight() - 80
            new_w, new_h = max(cur_w, need_w), min(max(cur_h, need_h), max_h)
            if (new_w, new_h) != (cur_w, cur_h):
                x, y = win.winfo_x(), win.winfo_y()
                y = max(0, min(y, win.winfo_screenheight() - new_h - 60))
                win.geometry("%dx%d+%d+%d" % (new_w, new_h, x, y))
        except Exception:  # noqa: BLE001
            pass

    def place(win, w, h):
        """Neues Fenster öffnen: mit der zuletzt benutzten Größe/Position dieses Fensters, sonst mittig über dem
        Hauptfenster (damit es auf demselben Monitor erscheint). Größe und Position werden beim Schließen gemerkt."""
        key = sys._getframe(1).f_code.co_name          # z. B. "stats_dialog" – gleich in jeder Sprache
        root.update_idletasks()
        saved = (load_settings().get("fenster_dialoge") or {}).get(key) or {}
        done = False
        m = re.match(r"^(\d+)x(\d+)([+-])(-?\d+)([+-])(-?\d+)$", str(saved.get("geo", "")))
        if m:
            sw, sh = int(m.group(1)), int(m.group(2))
            sx = int(m.group(4)) * (-1 if m.group(3) == "-" and not m.group(4).startswith("-") else 1)
            sy = int(m.group(6)) * (-1 if m.group(5) == "-" and not m.group(6).startswith("-") else 1)
            try:
                vx, vy, vw, vh = virtual_screen(root)
                on_screen = vx - 50 <= sx <= vx + vw - 150 and vy - 50 <= sy <= vy + vh - 100
            except Exception:  # noqa: BLE001
                on_screen = False
            if on_screen and sw >= 300 and sh >= 200:
                try:
                    win.geometry("%dx%d+%d+%d" % (sw, sh, sx, sy))
                    if saved.get("max"):
                        win.state("zoomed")
                    done = True
                except Exception:  # noqa: BLE001
                    done = False
        if not done:
            try:
                rx, ry = root.winfo_rootx(), root.winfo_rooty()
                rw, rh = root.winfo_width(), root.winfo_height()
                x = rx + max(0, (rw - w) // 2)
                y = ry + max(0, (rh - h) // 3)
                win.geometry("%dx%d+%d+%d" % (w, h, x, y))
            except Exception:  # noqa: BLE001
                win.geometry("%dx%d" % (w, h))

        def remember(event):
            if event.widget is not win:
                return
            try:
                zoomed = win.state() == "zoomed"
                geo = saved.get("geo") if zoomed and saved.get("geo") else win.geometry()
                cfg = load_settings()
                dialogs = dict(cfg.get("fenster_dialoge") or {})
                dialogs[key] = {"geo": geo, "max": zoomed}
                cfg["fenster_dialoge"] = dialogs
                save_settings(cfg)
            except Exception:  # noqa: BLE001 – Fenster wird gerade geschlossen
                pass
        win.bind("<Destroy>", remember, add="+")
        try:
            win.lift()
            win.focus_force()
        except Exception:  # noqa: BLE001
            pass

    def forget_compare():
        gone = state.pop("compare", None)
        if gone:
            hint.config(text="%s is no longer remembered for comparison." % gone[1].name.split("#")[0])

    def remember_compare(rep, pl):
        state["compare"] = (rep, pl)
        hint.config(text="%s remembered – now right-click another player (also in another replay) "
                         "→ “Compare with %s”." % (pl.name, pl.name.split("#")[0]))

    def compare_window(a, b):
        win = tk.Toplevel(root)
        win.title("Comparison: %s vs %s" % (a[1].name.split("#")[0], b[1].name.split("#")[0]))
        place(win, 1150, 760)
        win.configure(bg=BG)
        sides = []
        for rep_, pl_ in (a, b):
            groups = {g["key"]: g for g in rep_.summary(pl_)}
            minutes = max(1, rep_.play_time(pl_) / 60000)
            sides.append({"rep": rep_, "pl": pl_, "groups": groups, "minutes": minutes,
                          "color": readable(PLAYER_COLORS[pl_.color % len(PLAYER_COLORS)])})

        head = tk.Frame(win, bg=BG, padx=14, pady=10)
        head.pack(fill="x")
        for i, sd in enumerate(sides):
            rep_, pl_ = sd["rep"], sd["pl"]
            box = tk.Frame(head, bg=PANEL, padx=12, pady=8)
            box.grid(row=0, column=i, sticky="nsew", padx=(0, 8) if i == 0 else (8, 0))
            head.columnconfigure(i, weight=1, uniform="c")
            res = rep_.results().get(pl_.pid)
            tk.Label(box, text=pl_.name, bg=PANEL, fg=sd["color"], font=(FONT, 13, "bold")).pack(anchor="w")
            tk.Label(box, text="%s · %s · %s%s" % (rep_.race_of(pl_), rep_.map_name or "?", fmt_time(rep_.length_ms),
                                                   " · " + res if res else ""),
                     bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")
            presses = sum(pl_.presses.values())
            tk.Label(box, text="Ø APM %d   ·   group presses %.0f / min.   ·   %d keys assigned" % (
                rep_.apm(pl_), presses / sd["minutes"], sum(1 for g in sd["groups"].values() if g["assigned"])),
                     bg=PANEL, fg=FG, font=(FONT, 10)).pack(anchor="w", pady=(4, 0))

        nbk = ttk.Notebook(win, style="Sub.TNotebook")
        nbk.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        p1 = ttk.Frame(nbk, padding=(0, 8, 0, 0))
        nbk.add(p1, text="Hotkeys")
        cols = ("a", "ap", "b", "bp")
        tv = ttk.Treeview(p1, columns=cols, show="tree headings")
        tv.heading("#0", text="Key")
        tv.column("#0", width=60, stretch=False)
        for c, label, w in (("a", a[1].name.split("#")[0], 380), ("ap", "pressed / min.", 110),
                            ("b", b[1].name.split("#")[0], 380), ("bp", "pressed / min.", 110)):
            tv.heading(c, text=label)
            tv.column(c, width=w, anchor="e" if c.endswith("p") else "w")
        tv.pack(fill="both", expand=True)
        for k in "1234567890":
            ga, gb = sides[0]["groups"].get(k), sides[1]["groups"].get(k)
            if not any(g and (g["assigned"] or g["pressed"]) for g in (ga, gb)):
                continue

            def cell(g, sd):
                if not g or not g["assigned"]:
                    return "—", "%.1f" % (g["pressed"] / sd["minutes"]) if g and g["pressed"] else "–"
                return content_text(g["final"]), "%.1f" % (g["pressed"] / sd["minutes"])
            ca, pa = cell(ga, sides[0])
            cb, pb = cell(gb, sides[1])
            tv.insert("", "end", text="  " + k, values=(ca, pa, cb, pb))

        p2 = ttk.Frame(nbk, padding=(0, 8, 0, 0))
        nbk.add(p2, text="Build order (6 min.)")
        tv2 = ttk.Treeview(p2, columns=("ta", "a", "tb", "b"), show="headings")
        for c, label, w in (("ta", "Time", 60), ("a", a[1].name.split("#")[0], 420),
                            ("tb", "Time", 60), ("b", b[1].name.split("#")[0], 420)):
            tv2.heading(c, text=label)
            tv2.column(c, width=w, anchor="e" if c.startswith("t") else "w", stretch=not c.startswith("t"))
        tv2.pack(fill="both", expand=True)
        boa = sides[0]["rep"].build_order(sides[0]["pl"], 6 * 60000)
        bob = sides[1]["rep"].build_order(sides[1]["pl"], 6 * 60000)
        for i in range(max(len(boa), len(bob))):
            row = []
            for bo in (boa, bob):
                if i < len(bo):
                    t, code, n, _cat = bo[i]
                    row += [fmt_time(t), display_name(code) + (" ×%d" % n if n > 1 else "")]
                else:
                    row += ["", ""]
            tv2.insert("", "end", values=row)

        p3 = ttk.Frame(nbk, padding=(0, 8, 0, 0))
        nbk.add(p3, text="Skills")
        tv3 = ttk.Treeview(p3, columns=("ta", "a", "tb", "b"), show="headings")
        for c, label, w in (("ta", "Time", 60), ("a", a[1].name.split("#")[0], 420),
                            ("tb", "Time", 60), ("b", b[1].name.split("#")[0], 420)):
            tv3.heading(c, text=label)
            tv3.column(c, width=w, anchor="e" if c.startswith("t") else "w", stretch=not c.startswith("t"))
        tv3.pack(fill="both", expand=True)
        ska = sides[0]["rep"].hero_skills(sides[0]["pl"])
        skb = sides[1]["rep"].hero_skills(sides[1]["pl"])
        for i in range(max(len(ska), len(skb))):
            row = []
            for sk in (ska, skb):
                if i < len(sk):
                    t, hero, skill, lvl, rt = sk[i]
                    row += [fmt_time(t), "%s: %s (St. %d)%s" % (display_name(hero), display_name(skill), lvl,
                                                                " – retrained" if rt else "")]
                else:
                    row += ["", ""]
            tv3.insert("", "end", values=row)

    def copy_name(name):
        root.clipboard_clear()
        root.clipboard_append(name)
        hint.config(text="%s copied to the clipboard." % name)

    def on_tab_right_click(event):
        try:
            idx = nb.index("@%d,%d" % (event.x, event.y))
        except tk.TclError:
            return
        if 0 <= idx < len(state["tab_players"]) and state["tab_players"][idx] is not None:
            player_menu(state["tab_players"][idx], event)

    nb.bind("<Button-3>", on_tab_right_click)

    def rename(code):
        fam = family(code)
        current = OVERRIDES.get(fam) or NAMES.get(fam, "")
        new = simpledialog.askstring(
            "Rename unit",
            "Name for %s (internal code %s).\nLeave empty = restore the default name." % (display_name(code), fam),
            initialvalue=current, parent=root)
        if new is None:
            return
        new = new.strip()
        if new and new != NAMES.get(fam):
            OVERRIDES[fam] = new
        else:
            OVERRIDES.pop(fam, None)
        try:
            save_overrides()
            hint.config(text="Name saved in %s" % _names_file())
        except OSError as e:
            messagebox.showwarning("Not saved", "The name only applies until the tool is closed.\n\n%s" % e, parent=root)
        render(keep_hint=True)

    def keycap(parent, g, color):
        empty = not g["assigned"]
        outer = tk.Frame(parent, bg=LINE if empty else color)
        card = tk.Frame(outer, bg=CARD, padx=10, pady=8)
        card.pack(fill="both", expand=True, padx=(4, 0))
        head = tk.Frame(card, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text=g["key"], bg=LINE, fg=DIM if empty else GOLD,
                 font=(FONT, 16, "bold"), width=2).pack(side="left")
        stats = "assigned %d× · pressed %d×" % (g["assigned"], g["pressed"])
        tk.Label(head, text=stats, bg=CARD, fg=DIM, font=(FONT, 9)).pack(side="left", padx=8)
        lines = tk.Frame(card, bg=CARD)
        lines.pack(fill="both", expand=True, pady=(8, 0))
        if empty:
            tk.Label(lines, text="not assigned", bg=CARD, fg=EMPTY, font=(FONT, 10, "italic")).pack(anchor="w")
        else:
            for code, n in sort_content(g["final"]):
                row = tk.Frame(lines, bg=CARD)
                row.pack(fill="x")
                tk.Label(row, text="%d×" % n, bg=CARD, fg=GOLD, font=(FONT, 10, "bold"), width=3,
                         anchor="e").pack(side="left")
                pic = icon(code, 22)
                if pic:
                    tk.Label(row, image=pic, bg=CARD).pack(side="left", padx=(4, 0), pady=1)
                name = tk.Label(row, text=display_name(code), bg=CARD, fg=DIM if code == UNKNOWN else FG,
                                font=(FONT, 10, "bold" if is_hero(code) else "normal"), anchor="w",
                                cursor="hand2" if code != UNKNOWN else "")
                name.pack(side="left", padx=(4, 0))
                if code != UNKNOWN:
                    name.bind("<Button-3>", lambda _e, c=code: rename(c))
                    name.bind("<Double-Button-1>", lambda _e, c=code: rename(c))
                note = est_note(g["final"], code, n)
                if note:
                    tk.Label(row, text=note, bg=CARD, fg=DIM, font=(FONT, 8, "italic")).pack(side="left", padx=(6, 0))
            earlier = [c for c in g["ever"] if c not in g["final"] and c != UNKNOWN]
            if earlier:
                txt = "earlier also: " + ", ".join(display_name(c) for c in
                                                  sorted(earlier, key=lambda c: -g["ever"][c]))
                tk.Label(lines, text=txt, bg=CARD, fg=DIM, font=(FONT, 9), wraplength=190,
                         justify="left").pack(anchor="w", pady=(6, 0))
        return outer

    def resource_bar(parent, rep, pl=None):
        sel = pl.pid if pl else None          # hervorgehobener Spieler (keiner auf der Übersicht)
        players = rep.active_players()
        curves = {o.pid: rep.spending_curve(o) for o in players}
        colors = {o.pid: readable(PLAYER_COLORS[o.color % len(PLAYER_COLORS)]) for o in players}
        totals = {o.pid: rep.spending(o) for o in players}
        teams = collections.OrderedDict()
        for o in players:
            teams.setdefault(o.team, []).append(o)

        bar = tk.Frame(parent, bg=PANEL, padx=12, pady=8)
        bar.pack(fill="x", pady=(0, 8))

        # --- Balkendiagramm: Gold/Holz je Spieler, nach Teams gruppiert
        team_gap = 30
        bars = tk.Canvas(bar, bg=PANEL, width=200, height=150, highlightthickness=0)
        bars.grid(row=0, column=0, sticky="nsew")
        bar.columnconfigure(0, weight=1, uniform="res")      # 50 % Balken …
        bar.columnconfigure(1, weight=1, uniform="res")      # … 50 % Verlaufskurven
        bar.rowconfigure(0, weight=1)

        def short(v):
            return "%.1fk" % (v / 1000) if v >= 1000 else str(v)

        def draw_bars(_e=None):
            bars.delete("all")
            h, bw = bars.winfo_height(), bars.winfo_width()
            if h < 60 or bw < 120:
                return
            per_player = (bw - 16 - (len(teams) - 1) * team_gap) / max(1, len(players))
            bar_w = max(10, min(60, (per_player - 16) / 2 - 2))
            top, bottom = 22, h - 44                 # Platz oben für Zahlen, unten für Namen + Teamsumme
            top_val = max([v for g, w in totals.values() for v in (g, w)] + [1])
            sy = (bottom - top) / top_val
            x = 8
            bars.create_line(4, bottom, bw - 4, bottom, fill=LINE)
            for ti, members in enumerate(teams.values()):
                if ti:
                    sep = x - team_gap / 2
                    bars.create_line(sep, top - 10, sep, h - 4, fill=LINE, dash=(2, 3))
                    x += 0
                tx0 = x
                for o in members:
                    g, w = totals[o.pid]
                    pc = readable(PLAYER_COLORS[o.color % len(PLAYER_COLORS)])
                    mine = o.pid == sel
                    pair_x = x + (per_player - (2 * bar_w + 4)) / 2
                    for k, (val, col) in enumerate(((g, GOLD), (w, WOOD))):
                        x0 = pair_x + k * (bar_w + 4)
                        y0 = bottom - val * sy
                        bars.create_rectangle(x0, y0, x0 + bar_w, bottom, fill=col, outline=FG if mine else col,
                                              width=2 if mine else 1)
                        bars.create_text(x0 + bar_w / 2, y0 - 2, text=short(val), anchor="s",
                                         fill=FG if mine else DIM, font=(FONT, 8, "bold" if mine else "normal"))
                    bars.create_text(x + per_player / 2, bottom + 4, anchor="n", fill=pc,
                                     text=o.name.split("#")[0][:max(6, int(per_player // 7))],
                                     font=(FONT, 8, "bold" if mine else "normal"))
                    x += per_player
                tg = sum(totals[o.pid][0] for o in members)
                tw = sum(totals[o.pid][1] for o in members)
                if len(members) > 1:
                    bars.create_text((tx0 + x) / 2, bottom + 22, anchor="n", fill=DIM, font=(FONT, 8),
                                     text="Team: %s / %s" % (short(tg), short(tw)))
                x += team_gap
            bars.create_text(6, 2, anchor="nw", fill=DIM, font=(FONT, 8), text="spent*")
            bars.create_rectangle(bw - 92, 5, bw - 84, 13, fill=GOLD, outline=GOLD)
            bars.create_text(bw - 80, 9, anchor="w", fill=DIM, font=(FONT, 8), text="Gold")
            bars.create_rectangle(bw - 50, 5, bw - 42, 13, fill=WOOD, outline=WOOD)
            bars.create_text(bw - 38, 9, anchor="w", fill=DIM, font=(FONT, 8), text="Lumber")

        bars.bind("<Configure>", draw_bars)

        right = tk.Frame(bar, bg=PANEL)
        right.grid(row=0, column=1, sticky="nsew", padx=(16, 0))
        charts = tk.Frame(right, bg=PANEL)
        charts.pack(fill="both", expand=True)
        canvases = []
        for idx, title in ((0, "Gold (cumulative)"), (1, "Lumber (cumulative)")):
            cv = tk.Canvas(charts, bg=PANEL, height=120, highlightthickness=0)
            cv.pack(side="left", fill="both", expand=True, padx=(0, 10) if idx == 0 else (10, 0))
            canvases.append((cv, idx, title))

        def nice_top(v):
            for step in (100, 250, 500, 1000, 2500, 5000, 10000):
                if v <= step * 5:
                    return step, max(step, -(-v // step) * step)
            return 20000, -(-v // 20000) * 20000

        def draw_one(cv, idx, title):
            cv.delete("all")
            w, h = cv.winfo_width(), cv.winfo_height()
            if w < 60:
                return
            left, bottom, top_pad = 42, h - 16, 14
            series = {pid: c[idx] for pid, c in curves.items()}
            n = max(len(c) for c in series.values())
            step, top_val = nice_top(max([max(c) for c in series.values()] + [1]))
            sx = (w - left - 6) / max(1, n - 1)
            sy = (bottom - top_pad) / top_val
            v = 0
            while v <= top_val:
                y = bottom - v * sy
                cv.create_line(left, y, w - 6, y, fill=LINE)
                cv.create_text(left - 5, y, text="%dk" % (v // 1000) if v >= 1000 and v % 1000 == 0
                               else ("%.1fk" % (v / 1000) if v >= 1000 else str(v)),
                               fill=DIM, anchor="e", font=(FONT, 8))
                v += step
            for m in range(0, n, 5):
                cv.create_text(left + m * sx, bottom + 8, text="%d'" % m, fill=DIM, font=(FONT, 8))
            # andere Spieler zuerst, der gewählte Spieler obenauf und dicker
            for o in sorted(players, key=lambda o: o.pid == sel):
                pts = [(left + i * sx, bottom - val * sy) for i, val in enumerate(series[o.pid])]
                if len(pts) > 1:
                    cv.create_line(*[c for xy in pts for c in xy], fill=colors[o.pid],
                                   width=3 if o.pid == sel else (2 if sel is None else 1.5))
            cv.create_text(left + 4, 2, anchor="nw", fill=DIM, font=(FONT, 8), text=title)

        for cv, idx, title in canvases:
            cv.bind("<Configure>", lambda _e, c=cv, i=idx, t=title: draw_one(c, i, t))

        if len(players) > 1:
            legend = tk.Frame(right, bg=PANEL)
            legend.pack(fill="x", pady=(4, 0))
            teams = collections.OrderedDict()
            for o in players:
                teams.setdefault(o.team, []).append(o)
            for ti, (_team, members) in enumerate(teams.items()):
                if ti:
                    tk.Label(legend, text="vs", bg=PANEL, fg=EMPTY, font=(FONT, 8)).pack(side="left", padx=6)
                for o in members:
                    tk.Label(legend, text="━", bg=PANEL, fg=colors[o.pid],
                             font=(FONT, 10, "bold")).pack(side="left")
                    tk.Label(legend, text=o.name.split("#")[0], bg=PANEL,
                             fg=FG if o.pid == sel or sel is None else DIM,
                             font=(FONT, 8, "bold" if o.pid == sel else "normal")).pack(side="left", padx=(2, 8))
        tk.Label(bar, text="* Estimate from orders × default costs (units, buildings, upgrades)",
                 bg=PANEL, fg=EMPTY, font=(FONT, 8), anchor="w").grid(row=1, column=0, columnspan=2,
                                                                      sticky="we", pady=(4, 0))
        return bar

    def apm_bar(parent, rep, pl, color):
        curve = rep.apm_curve(pl)
        peak, peak_min = rep.apm_peak(pl)
        hot = sum(1 for _ in pl.presses.elements())
        share = 100 * hot / max(1, len(pl.apm_times))

        bar = tk.Frame(parent, bg=PANEL, padx=12, pady=8)
        bar.pack(fill="x", pady=(0, 8))
        stats = tk.Frame(bar, bg=PANEL)
        stats.pack(side="left", fill="y")
        tk.Label(stats, text=str(rep.apm(pl)), bg=PANEL, fg=GOLD, font=(FONT, 26, "bold")).pack(anchor="w")
        tk.Label(stats, text="Ø APM", bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")
        tk.Label(stats, text="Peak %d (min. %d)\nGroup presses %d %%" % (peak, peak_min, share),
                 bg=PANEL, fg=FG, font=(FONT, 9), justify="left").pack(anchor="w", pady=(6, 0))

        cv = tk.Canvas(bar, bg=PANEL, height=110, highlightthickness=0)
        cv.pack(side="left", fill="both", expand=True, padx=(16, 0))
        others = [rep.apm_curve(o) for o in rep.active_players() if o is not pl]

        def draw(_e=None):
            cv.delete("all")
            w, h = cv.winfo_width(), cv.winfo_height()
            if w < 50:
                return
            left, bottom, top_pad = 34, h - 18, 8
            n = max([len(curve)] + [len(o) for o in others])
            top_val = max([v for c in [curve] + others for v in c if v is not None] + [60])
            top_val = (int(top_val) // 50 + 1) * 50
            sx = (w - left - 8) / max(1, n - 1)
            sy = (bottom - top_pad) / top_val

            def pts(c):
                return [(left + i * sx, bottom - v * sy) for i, v in enumerate(c) if v is not None]

            for v in range(0, top_val + 1, 100 if top_val > 300 else 50):
                y = bottom - v * sy
                cv.create_line(left, y, w - 8, y, fill=LINE)
                cv.create_text(left - 6, y, text=str(v), fill=DIM, anchor="e", font=(FONT, 8))
            for m in range(0, n, 5):
                cv.create_text(left + m * sx, bottom + 9, text="%d'" % m, fill=DIM, font=(FONT, 8))
            for o in others:
                ps = pts(o)
                if len(ps) > 1:
                    cv.create_line(*[c for xy in ps for c in xy], fill=EMPTY, width=1, smooth=True)
            ps = pts(curve)
            if len(ps) > 1:
                cv.create_line(*[c for xy in ps for c in xy], fill=color, width=2, smooth=True)
            cv.create_text(w - 8, top_pad, anchor="ne", fill=DIM, font=(FONT, 8),
                           text="APM per minute  ·  grey: other players")

        cv.bind("<Configure>", draw)

    def production_page(parent, rep, pl):
        prod = rep.production(pl)
        gold, wood = rep.spending(pl)
        workers = sum(prod[c]["orders"] for c in WORKERS if c in prod)
        halls = sum(prod[c]["orders"] for c in MAIN_HALLS if c in prod) + len(rep.tiny_expos(pl))

        top = tk.Frame(parent, bg=PANEL, padx=12, pady=8)
        top.pack(fill="x", pady=(0, 8))
        combat = sum(r["orders"] for c, r in prod.items() if r["cat"] == "Units" and c not in WORKERS)
        combat_supply = sum(r["orders"] * FOOD.get(c, 0) for c, r in prod.items()
                            if r["cat"] == "Units" and c not in WORKERS)
        for value, label in (("%d (%d)" % (combat, combat_supply), "Combat units ordered (total supply)"),
                             ("%d" % workers, "Workers ordered"),
                             ("%d" % gold, "Gold spent* (without items)"),
                             ("%d" % (gold + rep.item_spending(pl)[0]), "Gold in total* (incl. items)"),
                             ("%d" % wood, "Lumber spent*"),
                             ("%d" % halls, "Main buildings built"), ("%d" % pl.cancels, "Cancels")):
            box = tk.Frame(top, bg=PANEL)
            box.pack(side="left", padx=(0, 28))
            tk.Label(box, text=value, bg=PANEL, fg=GOLD, font=(FONT, 18, "bold")).pack(anchor="w")
            tk.Label(box, text=label, bg=PANEL, fg=DIM, font=(FONT, 9)).pack(anchor="w")

        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        cols = ("orders", "seen", "first", "gold", "wood")
        tv = ttk.Treeview(frame, columns=cols, show="tree headings")
        tv.heading("#0", text="Name")
        for c, label, w in (("orders", "Orders", 80), ("seen", "seen in game", 120),
                            ("first", "first order", 100), ("gold", "Gold*", 70), ("wood", "Lumber*", 70)):
            tv.heading(c, text=label)
            tv.column(c, width=w, stretch=False, anchor="e")
        tv.column("#0", width=300)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("cat", foreground=GOLD)
        codes = {}
        hero_cost = rep.hero_costs(pl)
        res_cost = rep.research_costs(pl)
        for cat in CATEGORIES:
            items = sorted((r for r in prod.values() if r["cat"] == cat and (r["orders"] or r["seen"])),
                           key=lambda r: (r["first"] is None, r["first"] or 0, display_name(r["code"])))
            if not items:
                continue
            parent_id = tv.insert("", "end", text="%s (%d)" % (cat, len(items)), open=True, tags=("cat",))
            for r in items:
                cost = COSTS.get(r["code"]) if cat in ("Units", "Buildings", "Upgrades") else None
                if cat == "Heroes" and r["code"] in hero_cost:     # 1. Held gratis, weitere 400/100 bzw. Taverne 425/135
                    cost = hero_cost[r["code"]][1:]
                gold_txt = lumber_txt = None
                if cat == "Research":                       # alle Stufen zusammen (Preise aus upgradedata.slk)
                    rc = res_cost.get(r["code"])
                    if rc:
                        gold_txt, lumber_txt = rc
                elif cat == "Items" and r["orders"] and r["code"] in ITEM_COSTS:
                    gold_txt, lumber_txt = ITEM_COSTS[r["code"]] * r["orders"], 0
                seen = str(r["seen"]) if r["seen"] else "–"
                if r["seen_est"]:
                    seen += " (%d est.)" % r["seen_est"]
                pic = icon(r["code"], 20)
                iid = tv.insert(parent_id, "end", text=" " + display_name(r["code"]), **({"image": pic} if pic else {}),
                                values=(
                    r["orders"] or "–", seen, fmt_time(r["first"]) if r["first"] is not None else "–",
                    gold_txt if gold_txt is not None else cost[0] * r["orders"] if cost and r["orders"] else "–",
                    lumber_txt if lumber_txt is not None else cost[1] * r["orders"] if cost and r["orders"] else "–"))
                codes[iid] = r["code"]

        def on_rename(event):
            iid = tv.identify_row(event.y)
            if iid in codes:
                rename(codes[iid])
        tv.bind("<Button-3>", on_rename)
        tv.bind("<Double-Button-1>", on_rename)
        tk.Label(parent, bg=BG, fg=DIM, font=(FONT, 8), justify="left", anchor="w", wraplength=900,
                 text="* Estimate from orders × default costs, without heroes, research, items and "
                      "starting buildings/workers. The replay contains no real resource values. "
                      "“Orders” = training/build commands sent (cancelled ones included). "
                      "“Seen in game” = distinct own objects that appear in the replay (minimum value)."
                 ).pack(fill="x", pady=(6, 0))

    def races_strip(counter):
        """Alle gespielten Rassen eines Spielers als Wappen-Reihe; meistgespielte zuerst mit goldenem Rand.
        Random-Kennzeichen („?“), wenn die Rasse überwiegend über Random kam."""
        if not counter:
            return None
        per = collections.Counter()
        rnd = collections.Counter()
        for tok, n in counter.items():
            base = tok[:-9] if tok.endswith(" (Random)") else tok
            per[base] += n
            if base != tok:
                rnd[base] += n
        order = [r_ for r_, _ in per.most_common()]
        if len(order) > 1 and "Random" in order:   # unbekannte Rasse nur zeigen, wenn sonst nichts da ist
            order.remove("Random")
        parts = []
        for i, r_ in enumerate(order[:5]):
            tok = r_ + (" (Random)" if rnd[r_] * 2 > per[r_] else "")
            parts.append(("race_main" if i == 0 and len(order) > 1 else "race", tok))
        return icon_strip(parts)

    def icon_strip(parts, size=20):
        """Mehrere kleine Symbole nebeneinander als ein Bild (für Tabellenzeilen). parts: Liste aus
        ("race", Rasse) / ("code", Einheiten-/Heldencode) / ("vs", None). Ergebnis wird zwischengespeichert."""
        key = ("strip", tuple(parts), size)
        if key in images:
            return images[key]
        img = None
        try:
            from PIL import Image, ImageDraw, ImageFont
            tiles = []
            for kind, val in parts:
                if kind in ("vs", "gap", "blank", "sep"):
                    tiles.append(kind)
                    continue
                path = None
                slot = kind == "slot"                   # wie "code", aber ohne Icon bleibt der Platz frei
                if slot:
                    kind = "code"
                ring = kind == "race_main"
                rnd = False
                if kind in ("race", "race_main"):
                    kind = "race"
                    if val.endswith(" (Random)"):
                        val, rnd = val[:-9], True
                if kind == "race" and val == "Random":       # Rasse unbekannt -> Fragezeichen-Medaillon
                    import io as io_
                    tiles.append(Image.open(io_.BytesIO(base64.b64decode("".join(RANDOM_MEDAL_PNG))))
                                 .convert("RGBA").resize((size, size), Image.LANCZOS))
                    continue
                if kind == "race":
                    if os.path.isfile(race_emblem_path(val)):
                        path = race_emblem_path(val)
                    elif val in RACE_HERO:
                        path = round_race_png(val)
                    if not path:
                        cand = icon_cache_path(icon_key(race=val), 20)
                        path = cand if os.path.isfile(cand) else None
                else:
                    cand = icon_cache_path(icon_key(val), 20)
                    path = cand if os.path.isfile(cand) else None
                if path and rnd:
                    path = random_race_png(path, val) or path
                if not path and slot:
                    tiles.append("blank")
                    continue
                if path:
                    if ring:                                # Hauptrasse: goldene Umrandung
                        S = 4
                        big = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
                        inner = Image.open(path).convert("RGBA").resize((size * S - 4 * S, size * S - 4 * S),
                                                                        Image.LANCZOS)
                        big.alpha_composite(inner, (2 * S, 2 * S))
                        ImageDraw.Draw(big).ellipse((S // 2, S // 2, size * S - S // 2 - 1, size * S - S // 2 - 1),
                                                    outline=(226, 184, 75, 255), width=int(1.6 * S))
                        tiles.append(big.resize((size, size), Image.LANCZOS))
                    else:
                        tiles.append(Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS))
            while tiles and tiles[-1] in ("gap", "sep"):
                tiles.pop()
            if any(t not in ("vs", "gap", "blank", "sep") for t in tiles):
                vs_w = 18
                width = sum(vs_w if t == "vs" else 12 if t == "gap" else 13 if t == "sep" else size + 2
                            for t in tiles)
                strip = Image.new("RGBA", (max(1, width), size), (0, 0, 0, 0))
                d = ImageDraw.Draw(strip)
                font = None
                for fname in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
                    try:
                        font = ImageFont.truetype(fname, 10)
                        break
                    except OSError:
                        continue
                x = 0
                for t in tiles:
                    if t == "vs":
                        d.text((x + vs_w / 2, size / 2), "vs", fill=(143, 151, 163, 255),
                               font=font or ImageFont.load_default(), anchor="mm")
                        x += vs_w
                    elif t == "gap":
                        x += 12
                    elif t == "blank":                  # leerer Platz, damit Spalten bündig bleiben
                        x += size + 2
                    elif t == "sep":                    # feine Trennlinie zwischen Spielern
                        d.line((x + 5, 1, x + 5, size - 2), fill=(90, 98, 112, 255), width=1)
                        x += 13
                    else:
                        strip.alpha_composite(t, (x, 0))
                        x += size + 2
                import io
                buf = io.BytesIO()
                strip.save(buf, "PNG")
                img = tk.PhotoImage(data=buf.getvalue())
        except Exception as e:  # noqa: BLE001 – ohne Pillow/Icons einfach ohne Bild
            log_error("Icon strip: %s" % e)
            img = None
        images[key] = img
        return img

    def tab_icon(name):
        """Eigenes Symbol für Overview/Timeline; ohne Bild bleibt ein durchsichtiger Platzhalter."""
        key = "tab_icon_" + name
        if key not in state:
            try:
                state[key] = tk.PhotoImage(data="".join(TAB_ICONS_PNG[name]))
            except (tk.TclError, KeyError):
                state[key] = None
        img = state[key]
        return {"image": img, "compound": "left"} if img else tab_spacer()

    def tab_spacer():
        """Unsichtbares Bild in Wappen-Größe, damit Reiter ohne Wappen genauso hoch sind wie die anderen."""
        img = state.get("tab_spacer")
        if img is None:
            try:
                img = tk.PhotoImage(width=22, height=22)     # leeres Bild = durchsichtig
            except tk.TclError:
                img = None
            state["tab_spacer"] = img
        return {"image": img, "compound": "left"} if img else {}

    def player_tab(rep, pl):
        """Reiter eines Spielers anlegen – der Inhalt entsteht erst beim ersten Anklicken (schneller Wechsel)."""
        mark = {RESULT_WIN: "  ✓", RESULT_LOSS: "  ✗"}.get(rep.results().get(pl.pid), "")
        race_full = rep.race_of(pl)
        tab = ttk.Frame(nb, padding=10)
        tab_pic = race_symbol(race_full.split(" (")[0], random_pick="Random" in race_full, size=22)
        if tab_pic:                                   # Wappen statt Rassenname im Reiter
            nb.add(tab, image=tab_pic, compound="left",
                   text=" %s  ·  %d APM%s  " % (pl.name.split("#")[0], rep.apm(pl), mark))
        else:
            nb.add(tab, text=" %s  ·  %s  ·  %d APM%s  " % (pl.name.split("#")[0], race_full, rep.apm(pl), mark),
                   **tab_spacer())
        state["tab_players"].append(pl)
        state["lazy"][str(tab)] = lambda: build_player_tab(tab, rep, pl)

    def build_player_tab(tab, rep, pl):
        color = PLAYER_COLORS[pl.color % len(PLAYER_COLORS)] if pl.color is not None else GOLD
        head = tk.Frame(tab, bg=BG)
        head.pack(fill="x", pady=(0, 6))
        tk.Label(head, text="■", bg=BG, fg=color, font=(FONT, 14)).pack(side="left")
        race_full = rep.race_of(pl)
        rpic = race_symbol(race_full.split(" (")[0], random_pick="Random" in race_full, size=32) or \
            icon(race=race_full.split(" (")[0], size=24)      # Wappen (Random mit „?“), sonst Banner
        if rpic:
            tk.Label(head, image=rpic, bg=BG).pack(side="left", padx=(6, 0))
        who = tk.Label(head, text=pl.name, bg=BG, fg=FG, font=(FONT, 13, "bold"), cursor="hand2")
        who.pack(side="left", padx=(6, 0))
        link = tk.Label(head, text="w3champions profile ↗", bg=BG, fg=DIM, font=(FONT, 9, "underline"),
                        cursor="hand2")
        link.pack(side="left", padx=(12, 0))
        for w in (who, link):
            w.bind("<Button-3>", lambda e, p=pl: player_menu(p, e))
        link.bind("<Button-1>", lambda _e, p=pl: webbrowser.open(w3c_url(p.name)))
        result = rep.results().get(pl.pid)
        if result:
            tk.Label(head, text=" %s " % result, bg=WIN if result == RESULT_WIN else LOSS, fg=BG,
                     font=(FONT, 9, "bold")).pack(side="left", padx=(12, 0))
        tk.Label(head, text="Right-click the name for more options", bg=BG, fg=EMPTY,
                 font=(FONT, 8)).pack(side="right")

        apm_bar(tab, rep, pl, color)
        resource_bar(tab, rep, pl)
        sub = ttk.Notebook(tab, style="Sub.TNotebook")
        sub.pack(fill="both", expand=True)

        def keys_page(page):
            groups = rep.summary(pl)
            visible = [g for g in groups if show_empty.get() or g["assigned"] or g["pressed"]]
            grid = ttk.Frame(page)
            grid.pack(fill="x")
            cols = 5
            for i, g in enumerate(visible):
                c = keycap(grid, g, color)
                c.grid(row=i // cols, column=i % cols, sticky="nsew", padx=4, pady=4)
            for c in range(cols):
                grid.columnconfigure(c, weight=1, uniform="k")
            if not visible:
                ttk.Label(grid, text="This player did not use any control groups.", style="Dim.TLabel").pack()

        def history_page(page):
            frame = ttk.Frame(page)
            frame.pack(fill="both", expand=True)
            tv = ttk.Treeview(frame, columns=("time", "key", "content"), show="headings")
            tv.heading("time", text="Time")
            tv.heading("key", text="Key")
            tv.heading("content", text="Content")
            tv.column("time", width=70, stretch=False, anchor="e")
            tv.column("key", width=60, stretch=False, anchor="center")
            tv.column("content", width=600)
            sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
            tv.configure(yscrollcommand=sb.set)
            tv.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            for t, g, objs in pl.assignments:
                tv.insert("", "end", values=(fmt_time(t), key_of_group(g), content_text(rep.content(objs, t))))

        pages = {}                                   # Unterseiten ebenfalls erst bei Bedarf aufbauen
        for label, builder in (("Hotkeys", keys_page),
                               ("Units & buildings", lambda pg: production_page(pg, rep, pl)),
                               ("Build order", lambda pg: build_page(pg, rep, pl)),
                               ("Heroes & items", lambda pg: heroes_page(pg, rep, pl)),
                               ("History", history_page),
                               ("Chat (%d)" % len(rep.chat), lambda pg: chat_page(pg, rep, pl))):
            page = ttk.Frame(sub, padding=(0, 8, 0, 0))
            sub.add(page, text=label)
            pages[str(page)] = (page, builder)

        def build_current(_e=None):
            try:
                cur = sub.select()
                state["sub_tab"] = sub.index("current")
            except tk.TclError:
                return
            item = pages.pop(str(cur), None)
            if item:
                page, builder = item
                try:
                    builder(page)
                except Exception as e:  # noqa: BLE001 – eine kaputte Seite soll den Rest nicht stören
                    log_error("Page %s: %s" % (sub.tab(cur, "text"), e))
                    ttk.Label(page, text="This page could not be built – details in the error log.",
                              style="Dim.TLabel").pack(pady=20)
        sub.bind("<<NotebookTabChanged>>", build_current)
        try:
            sub.select(state.get("sub_tab", 0))
        except tk.TclError:
            pass
        build_current()

    scroll_pages = {}                                   # Pfad des Seitenrahmens -> (Canvas, Inhalt)

    def scrollable_page(parent):
        """Rahmen mit senkrechter Bildlaufleiste; gibt (äußerer Rahmen, Inhaltsrahmen) zurück."""
        outer = ttk.Frame(parent)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas, padding=10)
        win = canvas.create_window(0, 0, window=inner, anchor="nw")

        def update_region(_e=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
        inner.bind("<Configure>", update_region)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        scroll_pages[str(outer)] = (canvas, inner)      # Mausrad: siehe page_wheel
        outer.bind("<Destroy>", lambda e: scroll_pages.pop(str(outer), None) if e.widget is outer else None,
                   add="+")
        inner.scroll_canvas = canvas                    # für „ganze Seite als Bild“
        return outer, inner

    def page_wheel(e):
        """Ein Mausrad-Handler für alle scrollbaren Seiten: sucht die Seite unter dem Mauszeiger. (Früher wurde
        das Rad erst beim Hineinfahren mit der Maus verbunden – lag der Zeiger beim Start schon über der Seite,
        ging das Mausrad nicht, bis man das Replay wechselte.)"""
        try:
            w = root.winfo_containing(e.x_root, e.y_root)
        except (tk.TclError, KeyError):
            return None
        while w is not None:
            try:
                cls = w.winfo_class()
            except tk.TclError:
                return None
            if cls in ("Treeview", "Listbox", "Text", "TCombobox", "Entry", "TEntry"):
                return None                             # scrollt selbst
            hit = scroll_pages.get(str(w))
            if hit:
                canvas, inner = hit
                try:
                    if canvas.winfo_height() < inner.winfo_reqheight():
                        canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")
                except tk.TclError:
                    pass
                return "break"
            w = w.master
        return None
    root.bind_all("<MouseWheel>", page_wheel)

    def grab_whole_page(inner, start_widget):
        """Ganze (auch nicht sichtbare) Seite abfotografieren: abschnittsweise scrollen und zusammensetzen."""
        import time
        try:
            from PIL import Image, ImageGrab
        except ImportError:
            return None
        canvas = getattr(inner, "scroll_canvas", None)
        if canvas is None:
            return grab_widget(start_widget)
        try:
            root.update()
            total_h = inner.winfo_height()
            view_h = canvas.winfo_height()
            width = min(inner.winfo_width(), canvas.winfo_width())
            y_from = max(0, start_widget.winfo_y() - 6)
            old_pos = canvas.yview()[0]
            result = Image.new("RGB", (width, max(1, total_h - y_from)), (20, 23, 28))
            top = y_from
            for _guard in range(60):                      # höchstens 60 Bildschirmseiten
                canvas.yview_moveto(top / max(1, total_h))
                root.update()
                time.sleep(0.08)                          # Windows Zeit zum Zeichnen geben
                shown_top = int(canvas.canvasy(0))
                cx, cy = canvas.winfo_rootx(), canvas.winfo_rooty()
                shot = ImageGrab.grab(bbox=(cx, cy, cx + width, cy + view_h), all_screens=True)
                result.paste(shot, (0, shown_top - y_from))
                if shown_top + view_h >= total_h:
                    break
                top = shown_top + view_h
            canvas.yview_moveto(old_pos)
            root.update_idletasks()
            return result
        except Exception as e:  # noqa: BLE001
            log_error("Page screenshot: %s" % e)
            return None

    def timeline_tab(rep, players):
        holder = ttk.Frame(nb)
        nb.add(holder, text=" Timeline  ", **tab_icon("timeline"))
        state["tab_players"].append(None)
        state["lazy"][str(holder)] = lambda: build_timeline(holder, rep, players)

    def build_timeline(holder, rep, players):
        """Wichtige Zeitpunkte aller Spieler auf einer Zeitachse + APM nach Spielphase."""
        outer, tab = scrollable_page(holder)
        outer.pack(fill="both", expand=True)
        order = ordered_players(rep)
        data = {p.pid: rep.key_timings(p) for p in order}
        skip_b = {"hkee", "ostr", "unp1", "etoa", "hcas", "ofrt", "unp2", "etoe"} | MAIN_HALLS
        builds, levels, ups, units_ = {}, {}, {}, {}
        for p in order:
            seen_n, un = set(), []
            for t, c in p.orders:                         # Einheiten, die zum ersten Mal ausgebildet werden
                c = family(c)
                if category(c) == "Units" and c not in WORKERS and c not in seen_n:
                    seen_n.add(c)
                    un.append((t, c))
            units_[p.pid] = un
            lvls = rep.research_levels(p)                  # Forschung mit Stufe (gleiche Regeln wie bei den Kosten)
            ul = [(t, c, lv, False) for c, lst in lvls.items() for t, lv in lst]
            seen_u = set()
            for t, c in p.orders:                         # Turm- und andere Ausbauten (ohne Tier)
                c = family(c)
                if category(c) == "Upgrades" and c not in skip_b and c not in seen_u:
                    seen_u.add(c)
                    ul.append((t, c, 0, False))
            for t, c, _t_cancel in getattr(p, "cancelled", ()):    # abgebrochen -> blass anzeigen
                c = family(c)
                if category(c) == "Buildings":
                    continue
                lv = sum(1 for t2, c2, _l, _pa in ul if c2 == c and t2 < t and not _pa) + 1
                ul.append((t, c, lv if category(c) == "Research" else 0, True))
            ul.sort(key=lambda e: e[0])
            # Stufe nur anzeigen, wenn es mehrere gibt (Waffen/Rüstung/Adept…)
            multi = {c for c, lst in lvls.items() if len(lst) > 1}
            ups[p.pid] = [(t, c, lv if (c in multi or c in UPGRADE_LEVELS) else 0, pale) for t, c, lv, pale in ul]
            seen, bl = set(), []
            for t, c in p.orders:                         # Gebäude, die zum ersten Mal gebaut werden
                c = family(c)
                if category(c) == "Buildings" and c not in seen and c not in skip_b:
                    seen.add(c)
                    bl.append((t, c, False))
            first_b = {c: t for t, c, _pa in bl}
            for t, c, _t_cancel in getattr(p, "cancelled", ()):    # abgebrochenes Gebäude (vor dem ersten fertigen)
                c = family(c)
                if category(c) == "Buildings" and c not in skip_b and t < first_b.get(c, float("inf")):
                    bl.append((t, c, True))
            bl.sort(key=lambda e: e[0])
            builds[p.pid] = bl
            got, lv = set(), []
            try:
                for t, hero, _sk, lvl, relearn in rep.hero_skills(p):   # Heldenstufen ab Stufe 2
                    if lvl < 2 or hero == UNKNOWN or (hero, lvl) in got:   # nach Umlernen: neue Stufen
                        continue
                    got.add((hero, lvl))
                    lv.append((t, hero, lvl))
            except Exception:  # noqa: BLE001 – Zeitachse soll nie an einer Fähigkeit scheitern
                lv = []
            levels[p.pid] = sorted(lv)
        end = max([rep.length_ms] + [t for ev in data.values() for t, *_ in ev]) or 1
        row_h, top, left_w = 196, 34, 150
        cv = tk.Canvas(tab, bg=PANEL, highlightthickness=0, height=top + row_h * len(order) + 30)
        cv.pack(fill="x")
        pics = []

        def draw(_e=None):
            cv.delete("all")
            pics.clear()
            w = max(cv.winfo_width(), 600)
            x0, x1 = left_w, w - 30

            def xof(t):
                return x0 + (x1 - x0) * t / end

            def assign(events):
                """Reihe je Icon, damit Icon + Zeit sich nicht überlappen -> [(x, reihe, ev)], reihen"""
                ends, out = [], []
                for ev in events:
                    x = xof(ev[0])
                    r = next((k for k, e_ in enumerate(ends) if x - e_ >= 36), None)
                    if r is None:
                        if len(ends) < 5:
                            ends.append(-999)
                            r = len(ends) - 1
                        else:
                            r = min(range(len(ends)), key=lambda k: ends[k])
                    ends[r] = x
                    out.append((x, r, ev))
                return out, len(ends)

            lay, y_cur = [], top
            for p in order:                                       # Höhe je Spieler nach Bedarf
                up, nu = assign(builds[p.pid])
                down, nd = assign(levels[p.pid])
                upg, ng = assign(ups[p.pid])
                unt, nn = assign(units_[p.pid])
                ua = 62 + (38 * nu + 30 if nu else 0)              # Abstand der Einheiten-Bahn zur Linie
                above = ua + 38 * nn - 12 if nn else 50 + (38 * nu + 18 if nu else 0)
                ub = 62 + (38 * nd + 30 if nd else 0)              # Abstand der Upgrade-Bahn zur Linie
                below = (ub + 38 * ng - 12 if ng else 50 + (38 * nd + 18 if nd else 0))
                lay.append((p, y_cur + above, up, down, y_cur, upg, ub, unt, ua))
                y_cur += above + below + 8
            height = y_cur + 10
            if int(cv.cget("height") or 0) != height:
                cv.configure(height=height)
            step = 60000 * (1 if end <= 12 * 60000 else 2 if end <= 25 * 60000 else 5)
            for m in range(0, int(end) + 1, step):          # Minutenraster
                x = xof(m)
                cv.create_line(x, top - 6, x, height - 10, fill=LINE)
                cv.create_text(x, top - 14, text="%d:00" % (m // 60000), fill=DIM, font=(FONT, 8))
            for i, (p, y, up, down, y_top, upg, ub, unt, ua) in enumerate(lay):
                if i:                                             # Trennlinie zwischen den Spielern
                    cv.create_line(8, y_top - 4, x1, y_top - 4, fill=BG, width=3)
                color = PLAYER_COLORS[p.color % len(PLAYER_COLORS)] if p.color is not None else GOLD
                cv.create_text(12, y, anchor="w", text=p.name.split("#")[0], fill=color, font=(FONT, 10, "bold"))
                cv.create_line(x0, y, x1, y, fill=LINE, width=2)
                if up:
                    cv.create_text(12, y - 62, anchor="w", text="New buildings", fill=EMPTY, font=(FONT, 8))
                if down:
                    cv.create_text(12, y + 62, anchor="w", text="Hero levels", fill=EMPTY, font=(FONT, 8))
                if upg:
                    cv.create_text(12, y + ub, anchor="w", text="Upgrades & research", fill=EMPTY, font=(FONT, 8))
                if unt:
                    cv.create_text(12, y - ua, anchor="w", text="New units", fill=EMPTY, font=(FONT, 8))
                for x, r, _ev in upg:
                    cv.create_line(x, y, x, y + ub + 38 * r - 11, fill=DIM, dash=(2, 3))
                for x, r, _ev in unt:
                    cv.create_line(x, y, x, y - ua - 38 * r + 11, fill=DIM, dash=(1, 3))
                # Striche zuerst, damit die Icons darüber liegen
                for x, r, _ev in up:
                    cv.create_line(x, y, x, y - 62 - 38 * r + 11, fill=DIM)
                for x, r, _ev in down:
                    cv.create_line(x, y, x, y + 62 + 38 * r - 11, fill=DIM)
                last_x = {-1: -999, 1: -999}
                mid = [e for e in data[p.pid] if e[1] != "unit"]    # erste Einheit steht in „New units“
                for k, (t, kind, code, label) in enumerate(mid):
                    x = xof(t)
                    side = -1 if k % 2 == 0 else 1                # abwechselnd oben/unten gegen Überlappen
                    if x - last_x[side] < 34:
                        side = -side
                    last_x[side] = x
                    pic = icon(code, 22)
                    yy = y + side * 22
                    cv.create_line(x, y, x, yy, fill=DIM)
                    if pic:
                        pics.append(pic)
                        item = cv.create_image(x, yy, image=pic)
                    else:
                        item = cv.create_oval(x - 5, yy - 5, x + 5, yy + 5, fill=GOLD, outline="")
                    tag = "tip%d" % item
                    cv.itemconfigure(item, tags=(tag,))
                    cv.create_text(x, yy + side * 18, text=fmt_time(t), fill=FG, font=(FONT, 8), tags=(tag,))
                    tip_ = label if kind != "tier" else "%s: %s" % (label, display_name(code))
                    cv.tag_bind(tag, "<Enter>", lambda _e, x=x, yy=yy, tip_=tip_, sd=side: show_tip(x, yy, tip_, sd))
                    cv.tag_bind(tag, "<Leave>", lambda _e: cv.delete("tooltip"))

                def put(x, yy, dirn, code, lvl, tip, t, pale=False):
                    pic = pale_icon(code, 22) if pale else icon(code, 22)
                    if pic:
                        pics.append(pic)
                        item = cv.create_image(x, yy, image=pic)
                    else:
                        item = cv.create_oval(x - 6, yy - 6, x + 6, yy + 6, fill=EMPTY if pale else GOLD, outline="")
                    tag = "tip%d" % item
                    cv.itemconfigure(item, tags=(tag,))
                    cv.create_text(x, yy + dirn * 18, text=fmt_time(t), fill=EMPTY if pale else FG, font=(FONT, 8),
                                   tags=(tag,))
                    if lvl:
                        for dx, dy, colr in ((1, 1, "#000000"), (0, 0, GOLD)):
                            cv.create_text(x + 10 + dx, yy + 7 + dy, text=str(lvl), fill=colr,
                                           font=(FONT, 9, "bold"), tags=(tag,))
                    cv.tag_bind(tag, "<Enter>", lambda _e: show_tip(x, yy, tip, dirn))
                    cv.tag_bind(tag, "<Leave>", lambda _e: cv.delete("tooltip"))
                for x, r, (t, c, pale) in up:
                    put(x, y - 62 - 38 * r, -1, c, None, display_name(c) + ("  (cancelled)" if pale else ""), t,
                        pale)
                for x, r, (t, h, lv_) in down:
                    put(x, y + 62 + 38 * r, 1, h, lv_, "%s – level %d" % (display_name(h), lv_), t)
                for x, r, (t, c, lv_, pale) in upg:
                    note = "  (cancelled)" if pale else ""
                    lc = upgrade_level_code(c, lv_)
                    if c in UPGRADE_LEVELS:              # eigenes Bild/Name je Stufe (z. B. Master Training)
                        put(x, y + ub + 38 * r, 1, lc, None, display_name(lc) + note, t, pale)
                    else:
                        put(x, y + ub + 38 * r, 1, c, lv_ or None,
                            display_name(c) + (" – level %d" % lv_ if lv_ else "") + note, t, pale)
                for x, r, (t, c) in unt:
                    put(x, y - ua - 38 * r, -1, c, None, "First " + display_name(c), t)
                for x in [xof(t) for t, *_ in mid] + [x for x, _r, _e in up + down + upg + unt]:
                    cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill=GOLD, outline="")
                sent_, got_ = rep.transfers_of(p)           # Gold/Holz an Verbündete: ◆ gesendet, ◇ erhalten
                for kind_, lst in (("sent", sent_), ("got", got_)):
                    for t, other, g, w in lst:
                        x = xof(t)
                        who = other.name.split("#")[0] if other else "?"
                        what = ", ".join(v for v in ("%d gold" % g if g else "", "%d lumber" % w if w else "") if v)
                        tip = ("Sent to %s: %s" if kind_ == "sent" else "Received from %s: %s") % (who, what or "0")
                        item = cv.create_polygon(x, y - 7, x + 6, y, x, y + 7, x - 6, y, fill=TRANSFER_COL
                                                 if kind_ == "sent" else PANEL, outline=TRANSFER_COL, width=2)
                        tag = "tip%d" % item
                        cv.itemconfigure(item, tags=(tag,))
                        cv.tag_bind(tag, "<Enter>", lambda _e, x=x, y=y, tip=tip: show_tip(x, y, tip, -1))
                        cv.tag_bind(tag, "<Leave>", lambda _e: cv.delete("tooltip"))
                if p.leave:
                    x = xof(p.leave[1])
                    cv.create_text(x, y, text="✕", fill=LOSS, font=(FONT, 11, "bold"))

        def show_tip(x, yy, tip, dirn):
            """Hinweis rechts neben dem Icon (links, wenn kein Platz). Er ist „disabled“, fängt also keine
            Mausereignisse ab – sonst würde er unter der Maus Enter/Leave im Wechsel auslösen."""
            cv.delete("tooltip")
            t_ = cv.create_text(x + 20, yy, text=tip, anchor="w", fill=FG, font=(FONT, 9),
                                tags=("tooltip",), state="disabled")
            bx = cv.bbox(t_)
            if bx:
                w = max(cv.winfo_width(), 600)
                if bx[2] > w - 6:                       # kein Platz rechts -> links vom Icon
                    cv.move(t_, -(bx[2] - bx[0]) - 40, 0)
                    bx = cv.bbox(t_)
                r_ = cv.create_rectangle(bx[0] - 5, bx[1] - 3, bx[2] + 5, bx[3] + 3, fill=CARD, outline=GOLD,
                                         tags=("tooltip",), state="disabled")
                cv.tag_raise(t_, r_)
        cv.bind("<Configure>", draw)

        # Legende + Tabelle der Zeitpunkte
        tk.Label(tab, bg=BG, fg=EMPTY, font=(FONT, 8), text="Middle line: heroes, tier upgrades and expansion "
                 "(time = order given)   ·   above: buildings built for the first time, dotted: units trained for the "
                 "first time   ·   below: hero "
                 "levels from 2 (time = skill point spent)   ·   dashed: upgrades & research (number = level, time = order "
                 "given)   ·   ◆ gold/lumber sent to an ally, ◇ received   ·   hover an icon for its name   ·   "
                 "✕ = left the game").pack(anchor="w", pady=(4, 10))
        grid = tk.Frame(tab, bg=PANEL, padx=10, pady=8)
        grid.pack(fill="x")
        rows_tl = [("1st hero", "hero", 0), ("2nd hero", "hero", 1), ("3rd hero", "hero", 2),
                   ("1st combat unit", "unit", 0), ("Tier 2", "tier2", 0), ("Tier 3", "tier3", 0),
                   ("Expansion", "expo", 0), ("APM 0–6 min", "apm", 0), ("APM 6–15 min", "apm", 1),
                   ("APM 15+ min", "apm", 2)]
        tk.Label(grid, text="", bg=PANEL).grid(row=0, column=0)
        for j, p in enumerate(order):
            tk.Label(grid, text=p.name.split("#")[0], bg=PANEL, fg=FG, font=(FONT, 10, "bold")).grid(
                row=0, column=j + 1, padx=14)
        for i, (lab, key, k) in enumerate(rows_tl):
            tk.Label(grid, text=lab, bg=PANEL, fg=DIM, font=(FONT, 9)).grid(row=i + 1, column=0, sticky="w")
            vals = []
            for p in order:
                ev = data[p.pid]
                if key == "apm":
                    v = rep.apm_phases(p)[k]
                    vals.append((v, str(v) if v is not None else "–", "mehr"))
                    continue
                if key == "hero":
                    hs = [e for e in ev if e[1] == "hero"]
                    e = hs[k] if k < len(hs) else None
                    vals.append((e[0] if e else None,
                                 "%s  %s" % (fmt_time(e[0]), display_name(e[2])) if e else "–", "zeit"))
                    continue
                if key in ("tier2", "tier3"):
                    tier_codes = {"tier2": {"hkee", "ostr", "unp1", "etoa"}, "tier3": {"hcas", "ofrt", "unp2", "etoe"}}
                    hits = [e for e in ev if e[1] == "tier" and e[2] in tier_codes[key]]
                else:
                    hits = [e for e in ev if e[1] == key]
                e = hits[0] if hits else None
                vals.append((e[0] if e else None, fmt_time(e[0]) if e else "–", "zeit"))
            known = [v for v, _t, _b in vals if v is not None]
            for j, (v, text, better) in enumerate(vals):
                colr = FG
                if v is not None and len(known) > 1 and max(known) != min(known):
                    best = min(known) if better == "zeit" else max(known)
                    worst = max(known) if better == "zeit" else min(known)
                    colr = WIN if v == best else LOSS if v == worst else FG
                tk.Label(grid, text=text, bg=PANEL, fg=colr, font=(FONT, 10)).grid(row=i + 1, column=j + 1, pady=2)

    def overview_tab(rep, players):
        """Startseite im Stil der W3Champions-Matchseite: Spieler links/rechts, Kennzahl in der Mitte."""
        outer, tab = scrollable_page(nb)
        show_est = load_settings().get("schaetzungen", True)
        show_ext = bool(load_settings().get("erweitert", False))    # Extended mode: alle Kennzahlen
        charts_top = bool(load_settings().get("diagramme_oben", False))    # Gold/Holz-Diagramme über den Spielern
        page_top = {"w": None}                          # ab hier beginnt das Bild bei „Copy as image“

        def toggle_est():
            cfg = load_settings()
            cfg["schaetzungen"] = not show_est
            save_settings(cfg)
            render(keep_hint=True)

        def toggle_ext():
            cfg = load_settings()
            cfg["erweitert"] = not show_ext
            save_settings(cfg)
            render(keep_hint=True)

        def toggle_charts():
            cfg = load_settings()
            cfg["diagramme_oben"] = not charts_top
            save_settings(cfg)
            render(keep_hint=True)
        topbar = tk.Frame(tab, bg=BG)
        topbar.pack(fill="x", pady=(0, 8))
        nt = note_of(rep.path)

        def small_btn(parent, text, cmd, active=False, tip_text=None):
            b = tk.Button(parent, command=cmd, bg=GOLD if active else CARD,
                          fg="#111111" if active else FG, activebackground=LINE, activeforeground=FG, relief="flat",
                          borderwidth=0, cursor="hand2", font=(FONT, 10), padx=10, pady=5)
            btn_text(b, text, tip_text=tip_text)
            b.pack(side="left", padx=(0, 6))
            return b
        hid = hidden_btns()
        if "fav" not in hid:
            small_btn(topbar, "★ Favorite" if nt.get("fav") else "☆ Favorite",
                      lambda: toggle_fav([rep.path], not nt.get("fav")), active=bool(nt.get("fav")),
                      tip_text="Favorite (click to remove)" if nt.get("fav") else "Mark as favorite")
        if "tags" not in hid:
            small_btn(topbar, "🏷 Tags & note…", lambda: notes_dialog(rep.path))

        def copy_img():
            img = grab_whole_page(tab, page_top["w"] or board)
            if img is None:
                hint.config(text="Screenshot not possible (Pillow missing?).")
            elif copy_image_to_clipboard(img):
                hint.config(text="Overview copied as image – paste it in Discord with Ctrl+V.")
            else:
                hint.config(text="Could not copy the image to the clipboard.")

        def save_img():
            img = grab_whole_page(tab, page_top["w"] or board)
            if img is None:
                hint.config(text="Screenshot not possible (Pillow missing?).")
                return
            path = filedialog.asksaveasfilename(parent=root, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                                initialfile=os.path.splitext(os.path.basename(rep.path))[0] + ".png")
            if path:
                img.save(path)
                hint.config(text="Image saved: %s" % path)
        for key_, text_, cmd_ in (("chat", "💬 In-game chat", lambda: show_chat()),
                                  ("copy", "📋 Copy as image", copy_img), ("save", "💾 Save image…", save_img),
                                  ("watch", "▶ Watch in WC3…", lambda: watch_replay(path=rep.path))):
            if key_ not in hid:                     # in den Settings ausblendbar
                small_btn(topbar, text_, cmd_)
        if nt.get("tags") or nt.get("note"):
            tk.Label(tab, bg=BG, fg=GOLD, font=(FONT, 9), anchor="w", justify="left", wraplength=1200,
                     text=("  ".join("#" + t for t in nt.get("tags", [])) +
                           ("   ·   " if nt.get("tags") and nt.get("note") else "") + nt.get("note", ""))
                     ).pack(fill="x", pady=(0, 6))
        est_btn = btn_text(tk.Button(topbar, command=toggle_est, bg=GOLD if show_est else CARD,
                           fg="#111111" if show_est else FG, activebackground=LINE, activeforeground=FG,
                           relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 10, "bold"), padx=14, pady=5),
                 "☑  Show estimates" if show_est else "☐  Show estimates", icon="≈",
                 tip_text="Show estimates: on (experience, army, spending …)" if show_est else
                 "Show estimates: off (experience, army, spending …)")
        if "estimates" not in hid:
            est_btn.pack(side="right")
        ext_btn = btn_text(tk.Button(topbar, command=toggle_ext, bg=GOLD if show_ext else CARD,
                           fg="#111111" if show_ext else FG, activebackground=LINE, activeforeground=FG,
                           relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 10, "bold"), padx=14, pady=5),
                 "☑  Extended mode" if show_ext else "☐  Extended mode", icon="☰",
                 tip_text="Extended mode: on (all rows)" if show_ext else
                 "Extended mode: off (key rows only) – click to show all rows")
        if "extended" not in hid:
            ext_btn.pack(side="right", padx=(0, 8))
        if show_est and "chartstop" not in hid:         # ohne Schätzungen gibt es keine Diagramme
            btn_text(tk.Button(topbar, command=toggle_charts, bg=GOLD if charts_top else CARD,
                               fg="#111111" if charts_top else FG, activebackground=LINE, activeforeground=FG,
                               relief="flat", borderwidth=0, cursor="hand2", font=(FONT, 10, "bold"), padx=14, pady=5),
                     "☑  Charts on top" if charts_top else "☐  Charts on top", icon="⇅",
                     tip_text="Gold/lumber charts: on top – click to move them below the table" if charts_top else
                     "Gold/lumber charts: below the table – click to move them to the top"
                     ).pack(side="right", padx=(0, 8))
        if not icon_mode["on"] and "estimates" not in hid:                     # im Nur-Symbole-Modus steht das im Tooltip
            tk.Label(topbar, bg=BG, fg=DIM, font=(FONT, 9),
                     text=("Estimates (≈) are shown below – click to hide" if show_est else
                           "Estimates (experience, army, spending …) are hidden – click to show")
                     ).pack(side="right", padx=10)
        if show_est and charts_top:
            page_top["w"] = resource_bar(tab, rep)
        teams = collections.OrderedDict()
        for pl in players:
            teams.setdefault(pl.team, []).append(pl)
        groups = list(teams.values())
        data = {pl.pid: rep.overview(pl) for pl in players}
        me_name = load_settings().get("eigener_name", "").strip()
        me_pid = next((p.pid for p in players if _is_me(p.name, me_name)), None) if me_name else None
        mode_now = game_mode(list(collections.Counter(p.team for p in players).values()))
        avgs = (state.get("averages") or {}).get(mode_now, {})      # eigener Schnitt im gleichen Modus
        res = rep.results()
        split = len(groups) == 2                     # zwei Seiten: Kennzahl in die Mitte
        left = groups[0] if split else [p for g in groups for p in g]
        right = groups[1] if split else []
        order = left + right
        label_col = len(left)
        team_index = {p.pid: ti for ti, g in enumerate(groups) for p in g}

        def team_color(p):
            return TEAM_COLORS[team_index[p.pid] % len(TEAM_COLORS)]

        board = tk.Frame(tab, bg=PANEL, padx=18, pady=14)
        board.pack(fill="x")

        def col_of(i):
            return i if i < label_col else i + 1

        for c in range(len(order) + 1):
            board.columnconfigure(c, weight=0 if c == label_col else 1, uniform=None if c == label_col else "p")

        def separator(row):
            """Durchgezogene Linie über die ganze Breite – je Team in der Teamfarbe."""
            for i, p in enumerate(order):
                tk.Frame(board, bg=team_color(p), height=2).grid(row=row, column=col_of(i), sticky="ew")
            tk.Frame(board, bg=LINE, height=2).grid(row=row, column=label_col, sticky="ew")

        # Kopf: Name, Rasse/APM, Ergebnis
        for i, p in enumerate(order):
            colr = readable(PLAYER_COLORS[p.color % len(PLAYER_COLORS)])
            head = tk.Frame(board, bg=PANEL)
            head.grid(row=0, column=col_of(i), padx=6, pady=(0, 8))
            name = tk.Label(head, text=p.name.split("#")[0], bg=PANEL, fg=colr, font=(FONT, 13, "bold"),
                            cursor="hand2")
            name.pack()
            name.bind("<Button-3>", lambda e, pp=p: player_menu(pp, e))
            race_full = rep.race_of(p)                      # z. B. "Undead (Random)"
            race = race_full.split(" (")[0]
            # Rasse als rundes Helden-Symbol (Random: eigenes Fragezeichen-Medaillon)
            rpic = race_symbol(race, random_pick="Random" in race_full)
            rpic = rpic or icon(race=race, size=48)
            rrow = tk.Frame(head, bg=PANEL)
            rrow.pack(pady=(4, 0))
            if rpic:                                          # Rasse als großes Icon statt als Text
                tk.Label(rrow, image=rpic, bg=PANEL, bd=0).pack()
                extra = "Random · " if "Random" in race_full else ""
                tk.Label(rrow, text="%s%d APM" % (extra, rep.apm(p)), bg=PANEL, fg=DIM,
                         font=(FONT, 9)).pack(pady=(3, 0))
            else:
                tk.Label(rrow, text="%s · %d APM" % (race_full, rep.apm(p)), bg=PANEL, fg=DIM,
                         font=(FONT, 9)).pack(side="left")
            r = res.get(p.pid)
            if r:
                tk.Label(head, text=" %s " % r, bg=WIN if r == RESULT_WIN else LOSS, fg=BG,
                         font=(FONT, 8, "bold")).pack(pady=(3, 0))
        if split:
            mid = tk.Frame(board, bg=PANEL)
            mid.grid(row=0, column=label_col, padx=20, pady=(0, 8))
            tk.Label(mid, text=rep.map_name or "unknown map", bg=PANEL, fg=FG,
                     font=(FONT, 11, "bold")).pack()
            tk.Label(mid, text="⏱ %s" % fmt_time(rep.length_ms), bg=PANEL, fg=DIM,
                     font=(FONT, 10)).pack(pady=(1, 0))
            tk.Label(mid, text="VS", bg=PANEL, fg=GOLD, font=(FONT, 16, "bold")).pack(pady=(2, 4))
            mpic = map_picture(rep)
            if mpic:
                tk.Label(mid, image=mpic, bg=LINE, bd=0, padx=2, pady=2).pack()
        separator(1)

        # Helden mit Stufe
        for i, p in enumerate(order):
            hb = tk.Frame(board, bg=PANEL)
            hb.grid(row=2, column=col_of(i), padx=6, pady=8)
            levels = sorted(data[p.pid]["levels"].items(), key=lambda kv: -kv[1])
            pics = [(h, lv, icon(h, 48)) for h, lv in levels]
            if pics and any(pc for _h, _l, pc in pics):
                # wie bei W3Champions: Heldenbilder nebeneinander, Stufe darunter
                for h, lv, pc in pics:
                    cell = tk.Frame(hb, bg=PANEL)
                    cell.pack(side="left", padx=3)
                    if pc:
                        hl = tk.Label(cell, image=pc, bg=PANEL)
                    else:                                  # kein Icon vorhanden: Name als Kästchen
                        hl = tk.Label(cell, text=display_name(h), bg=CARD, fg=FG, font=(FONT, 8),
                                      wraplength=60, width=8, height=3)
                    hl.pack()
                    hl.bind("<Button-3>", lambda _e, c=h: rename(c))
                    tk.Label(cell, text=" %d " % lv, bg=LINE, fg=GOLD, font=(FONT, 10, "bold")).pack(fill="x")
            else:
                for h, lv in levels:
                    line = tk.Frame(hb, bg=PANEL)
                    line.pack(pady=1)
                    pc = icon(h, 22)
                    if pc:
                        tk.Label(line, image=pc, bg=PANEL).pack(side="left", padx=(0, 4))
                    tk.Label(line, text=display_name(h), bg=PANEL, fg=FG, font=(FONT, 9)).pack(side="left")
                    tk.Label(line, text=" %d " % lv, bg=LINE, fg=GOLD, font=(FONT, 9, "bold")).pack(side="left", padx=(5, 0))
            if not levels:
                tk.Label(hb, text="–", bg=PANEL, fg=DIM).pack()
        tk.Label(board, text="Heroes (level)", bg=PANEL, fg=DIM, font=(FONT, 10)).grid(row=2, column=label_col,
                                                                                   padx=16)
        separator(3)

        # Nur Werte, die direkt im Replay stehen (Befehle mit Zeitstempel) – keine Schätzungen.
        # "kleiner" = früher/kleiner ist besser (grün)
        rows = [
            ("APM", lambda d: d["apm"], "mehr"),
            ("Total actions", lambda d: d["actions"], "mehr"),
            ("Group presses / min.", lambda d: round(d["presses_min"]), "mehr"),
            ("Control groups used", lambda d: d["keys_used"], None),
            ("Items bought", lambda d: d["items"], "mehr"),
            ("Research", lambda d: d["research"], "mehr"),
            ("Tier 2 started", lambda d: d["tier2"], "zeit"),
            ("Tier 3 started", lambda d: d["tier3"], "zeit"),
            ("First expansion", lambda d: d["expo"], "zeit"),
            ("Combat units ordered (total supply)", lambda d: d["combat"], "mehr"),
            ("Workers ordered", lambda d: d["workers_ordered"], "mehr"),
        ]
        shown_as = {"Combat units ordered (total supply)": lambda d: "%d (%d)" % (d["combat"], d["combat_supply"]),
                    "Resources sent to allies": lambda d: "%d g · %d l" % (d["sent_g"], d["sent_l"]),
                    "Resources received from allies": lambda d: "%d g · %d l" % (d["recv_g"], d["recv_l"]),
                    UPG_ROW: lambda d: "%d g · %d l" % (d["upg_gold"], d["upg_wood"])}
        if any(data[p.pid].get("sent_g") or data[p.pid].get("sent_l") for p in order):   # nur bei Übergaben
            rows += [("Resources sent to allies", lambda d: d["sent_g"] + d["sent_l"], None),
                     ("Resources received from allies", lambda d: d["recv_g"] + d["recv_l"], None)]
        item_row = ("Gold for items", lambda d: d["item_gold"], "mehr")
        if ITEM_COSTS_EXACT:                  # Preise aus den eigenen Spieldaten -> genau
            rows.insert(rows.index(next(r_ for r_ in rows if r_[0] == "Items bought")) + 1, item_row)
        estimates = [] if ITEM_COSTS_EXACT else [item_row]
        # Ausbauten + Forschungen direkt unter „Gold for items“ (bzw. unter „Items bought“)
        after = "Gold for items" if ITEM_COSTS_EXACT else "Items bought"
        rows.insert(rows.index(next(r_ for r_ in rows if r_[0] == after)) + 1,
                    (UPG_ROW, lambda d: d["upg_gold"] + d["upg_wood"], None))
        estimates += [
            ("Experience gained", lambda d: d["xp"], "mehr"),
            ("Largest army (supply)", lambda d: d["army"], "mehr"),
            ("Buildings built", lambda d: d["buildings"], "mehr"),
            ("Gold spent (without items)", lambda d: d["gold"], "mehr"),
            ("Gold spent in total (incl. items)", lambda d: d["gold_total"], "mehr"),
            ("Lumber spent", lambda d: d["wood"], "mehr"),
            ("XP / min.", lambda d: round(d["xp_min"]), "mehr"),
            ("Gold / min.", lambda d: round(d["gold_min"]), "mehr"),
            ("Lumber / min.", lambda d: round(d["wood_min"]), "mehr"),
        ]
        if not show_ext:                                 # Standard: nur die wichtigsten Kennzahlen
            essentials = {"Items bought", "Gold for items", UPG_ROW, "Tier 2 started", "Tier 3 started", "First expansion",
                          "Combat units ordered (total supply)", "Workers ordered", "Resources sent to allies",
                          "Resources received from allies"}
            rows = [r_ for r_ in rows if r_[0] in essentials]
        if show_est:
            rows = rows + [("SECTION", None, None)] + [(l, g, b, True) for l, g, b in estimates]
        r = 4
        for row in rows:
            if row[0] == "SECTION":
                tk.Label(board, text="Estimated (≈)", bg=PANEL, fg=GOLD, font=(FONT, 10, "bold")).grid(
                    row=r, column=label_col, pady=(14, 2))
                tk.Label(board, text="calculated from orders and hero levels – may differ from the end-of-game screen"
                                     "", bg=PANEL, fg=EMPTY, font=(FONT, 8)).grid(
                    row=r + 1, column=0, columnspan=len(order) + 1)
                separator(r + 2)
                r += 3
                continue
            label, get, better = row[:3]
            est = len(row) > 3
            values = [get(data[p.pid]) for p in order]
            known = [v for v in values if v is not None]
            hi, lo = (max(known), min(known)) if known else (0, 0)
            for i, p in enumerate(order):
                v = values[i]
                if v is None or better is None or hi == lo or len(known) < 2:
                    colr = FG
                elif better == "zeit":                # früher ist besser
                    colr = WIN if v == lo else LOSS if v == hi else FG
                else:
                    colr = WIN if v == hi else LOSS if v == lo else FG
                text = "–" if v is None else fmt_time(v) if better == "zeit" else \
                    shown_as[label](data[p.pid]) if label in shown_as else str(v)
                if est and v is not None:
                    text = "≈ " + text
                cell = tk.Frame(board, bg=PANEL)
                cell.grid(row=r, column=col_of(i), padx=6, pady=5)
                tk.Label(cell, text=text, bg=PANEL, fg=colr, font=(FONT, 12, "normal" if est else "bold")).pack()
                if label == UPG_ROW and data[p.pid]["upg_unpriced"]:      # Forschungspreise fehlen
                    tk.Label(cell, text="+%d research without price" % data[p.pid]["upg_unpriced"], bg=PANEL,
                             fg=EMPTY, font=(FONT, 8)).pack()
                avg_key = AVG_ROWS.get(label)
                if avg_key and p.pid == me_pid and avgs.get(avg_key) and v is not None and not est:
                    av, n_av = avgs[avg_key]
                    if better == "zeit":                   # Zeit: früher ist besser
                        diff = (v - av) / 1000
                        d_txt = ("%d s" % abs(round(diff))) if abs(diff) < 60 else fmt_time(abs(diff) * 1000)
                        txt = "Ø %s  (%s%s)" % (fmt_time(av), "+" if diff >= 0 else "−", d_txt)
                        good = diff <= 0
                    else:
                        diff = v - av
                        txt = "Ø %d  (%s%d)" % (round(av), "+" if diff >= 0 else "−", abs(round(diff)))
                        good = diff >= 0
                    tk.Label(cell, text=txt, bg=PANEL, fg=WIN if good else LOSS, font=(FONT, 8)).pack()
            tk.Label(board, text=label, bg=PANEL, fg=DIM if est else FG,
                     font=(FONT, 10, "italic" if est else "normal")).grid(row=r, column=label_col, padx=16)
            separator(r + 1)
            r += 2

        tk.Label(board, bg=PANEL, fg=DIM, font=(FONT, 9), text=(
            "Start: %s   ·   Duration: %s" % (replay_datetime(rep.path).strftime("%Y-%m-%d %H:%M"), fmt_time(rep.length_ms))
            if split else "Map: %s   ·   Start: %s   ·   Duration: %s" % (
                rep.map_name or "?", replay_datetime(rep.path).strftime("%Y-%m-%d %H:%M"), fmt_time(rep.length_ms)))
                 ).grid(row=r, column=0, columnspan=len(order) + 1, pady=(12, 0))
        events = []
        for p in sorted((p for p in order if p.leave), key=lambda p: p.leave[1]):
            events.append("%s left at %s" % (p.name.split("#")[0], fmt_time(p.leave[1])))
        pauses = ["%s %d×" % (p.name.split("#")[0], p.pauses) for p in order if p.pauses]
        if pauses:
            events.append("Pauses: " + ", ".join(pauses))
        if events:
            tk.Label(board, bg=PANEL, fg=EMPTY, font=(FONT, 8), text="   ·   ".join(events),
                     wraplength=1100).grid(row=r + 1, column=0, columnspan=len(order) + 1, pady=(4, 0))

        if show_est and not charts_top:
            tk.Frame(tab, bg=BG, height=14).pack(fill="x")
            resource_bar(tab, rep)
        nb.add(outer, text=" Overview  ", **tab_icon("overview"))
        state["tab_players"].append(None)

    def ordered_players(rep):
        """Eigener Spieler (Einstellungen) zuerst, dann sein Team, dann die anderen."""
        me = load_settings().get("eigener_name", "").strip().lower()
        players = rep.active_players()

        def is_me(p):
            return bool(me) and (p.name.lower() == me or p.name.split("#")[0].lower() == me)
        my_team = next((p.team for p in players if is_me(p)), None)
        return sorted(players, key=lambda p: (not is_me(p), p.team != my_team, p.team, p.pid))

    def build_page(parent, rep, pl):
        bar = tk.Frame(parent, bg=BG)
        bar.pack(fill="x", pady=(0, 6))
        early = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="only the first 6 minutes", variable=early,
                        command=lambda: fill()).pack(side="left")
        tk.Label(bar, text="Consecutive identical orders are combined (e.g. “Peon ×2”).",
                 bg=BG, fg=EMPTY, font=(FONT, 8)).pack(side="right")
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tv = ttk.Treeview(frame, columns=("time", "name", "cat"), show="tree headings")
        tv.heading("#0", text="")
        tv.column("#0", width=40, stretch=False)
        for c, label, w, anchor in (("time", "Time", 70, "e"), ("name", "Order", 420, "w"),
                                    ("cat", "Type", 140, "w")):
            tv.heading(c, text=label)
            tv.column(c, width=w, stretch=c == "name", anchor=anchor)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        codes = {}

        def fill():
            tv.delete(*tv.get_children())
            codes.clear()
            for t, code, n, cat in rep.build_order(pl, 6 * 60000 if early.get() else None):
                pic = icon(code, 20)
                iid = tv.insert("", "end", **({"image": pic} if pic else {}),
                                values=(fmt_time(t), display_name(code) + (" ×%d" % n if n > 1 else ""), cat))
                codes[iid] = code
        fill()

        def on_rename(event):
            iid = tv.identify_row(event.y)
            if iid in codes:
                rename(codes[iid])
        tv.bind("<Button-3>", on_rename)

    def heroes_page(parent, rep, pl):
        left = ttk.Frame(parent)
        left.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(parent)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        ttk.Label(left, text="Skills (level = learned abilities)", style="Dim.TLabel").pack(anchor="w")
        tv = ttk.Treeview(left, columns=("time", "lvl", "casts", "note"), show="tree headings")
        tv.heading("#0", text="Hero / ability")
        for c, label, w in (("time", "Time", 70), ("lvl", "Level", 55), ("casts", "Casts", 60), ("note", "", 140)):
            tv.heading(c, text=label)
            tv.column(c, width=w, stretch=c == "note", anchor="e" if c != "note" else "w")
        casts = rep.spell_casts(pl)
        shown_casts = set()
        tv.column("#0", width=260)
        tv.pack(fill="both", expand=True, pady=(4, 0))
        tv.tag_configure("hero", foreground=GOLD)
        codes = {}
        skills = rep.hero_skills(pl)
        parents = {}
        for t, hero, skill, lvl, retrain in skills:
            if hero not in parents:
                pic = icon(hero, 20)
                parents[hero] = tv.insert("", "end", text=" " + display_name(hero), open=True, tags=("hero",),
                                          **({"image": pic} if pic else {}))
                codes[parents[hero]] = hero
            spic = icon(skill, 20)
            n_cast = ""
            if (hero, skill) not in shown_casts:              # Anzahl nur beim ersten Lernen der Fähigkeit
                shown_casts.add((hero, skill))
                n_cast = casts.get(hero, {}).get(skill, "")
            iid = tv.insert(parents[hero], "end", text=" " + display_name(skill),
                            values=(fmt_time(t), lvl, n_cast, "Tome of Retraining" if retrain else ""),
                            **({"image": spic} if spic else {}))
            codes[iid] = skill
        for hero, iid in parents.items():
            top = max(l for _t, h, _s, l, _r in skills if h == hero)
            last = [l for _t, h, _s, l, _r in skills if h == hero][-1]
            tv.item(iid, text=" %s – level %d" % (display_name(hero), last if last else top),
                    values=("", "", sum(casts.get(hero, {}).values()) or "", ""))
        if not skills:
            tv.insert("", "end", text="No abilities learned.")
        ttk.Label(left, text="Casts = how often the spell was used (passive abilities and auras: –; "
                             "some rare spells are not recognised yet)", style="Dim.TLabel",
                  wraplength=520).pack(anchor="w", pady=(4, 0))

        item_gold, unpriced = rep.item_spending(pl)
        head = ttk.Frame(right)
        head.pack(fill="x")
        ttk.Label(head, text="Items bought", style="Dim.TLabel").pack(side="left")
        tk.Label(head, text="Gold for items: %d%s" % (item_gold, "  (+%d without price)" % unpriced if unpriced else ""),
                 bg=BG, fg=GOLD, font=(FONT, 10, "bold")).pack(side="right")
        tv2 = ttk.Treeview(right, columns=("time", "name", "gold"), show="tree headings")
        tv2.heading("#0", text="")
        tv2.column("#0", width=40, stretch=False)
        tv2.heading("time", text="Time")
        tv2.heading("name", text="Item")
        tv2.heading("gold", text="Gold")
        tv2.column("time", width=70, stretch=False, anchor="e")
        tv2.column("name", width=240)
        tv2.column("gold", width=70, stretch=False, anchor="e")
        tv2.pack(fill="both", expand=True, pady=(4, 0))
        items = [(t, family(c)) for t, c in pl.orders if category(family(c)) == "Items"]
        for t, code in items:
            pic = icon(code, 20)
            iid = tv2.insert("", "end", **({"image": pic} if pic else {}),
                             values=(fmt_time(t), display_name(code), ITEM_COSTS.get(code, "?")))
            codes[iid] = code
        # Zusammenfassung je Gegenstand
        summary = collections.Counter(code for _t, code in items)
        if summary:
            tv2.insert("", "end", values=("", "", ""))
            for code, n in summary.most_common():
                price = ITEM_COSTS.get(code)
                pic = icon(code, 20)
                tv2.insert("", "end", **({"image": pic} if pic else {}),
                           values=("%d×" % n, display_name(code), price * n if price else "?"))
        if not items:
            tv2.insert("", "end", values=("", "No items bought."))

        def on_rename(event, tree):
            iid = tree.identify_row(event.y)
            if iid in codes:
                rename(codes[iid])
        tv.bind("<Button-3>", lambda e: on_rename(e, tv))
        tv2.bind("<Button-3>", lambda e: on_rename(e, tv2))

    def build_selected_tab(_e=None):
        """Inhalt des gerade gewählten Reiters beim ersten Anklicken aufbauen."""
        try:
            sel = nb.select()
        except tk.TclError:
            return
        builder = state.get("lazy", {}).pop(str(sel), None)
        if builder:
            try:
                builder()
            except Exception as e:  # noqa: BLE001
                log_error("Tab: %s" % e)

    nb.bind("<<NotebookTabChanged>>", build_selected_tab, add="+")

    def render(keep_hint=False):
        rep = state["replay"]
        if rep:
            rep.use_guesses = show_guesses.get()
        current = nb.index("current") if nb.tabs() else 0
        for t in nb.tabs():
            try:
                page = nb.nametowidget(t)
            except (KeyError, tk.TclError):
                page = None
            nb.forget(t)
            if page is not None:
                page.destroy()            # alte Seiten wirklich entfernen, nicht nur ausblenden
        state["tab_players"] = []
        state["lazy"] = {}
        if not rep:
            empty_lbl.place(relx=0.5, rely=0.45, anchor="center")
            return
        empty_lbl.place_forget()
        players = ordered_players(rep)
        teams = collections.OrderedDict()
        for pl in players:
            teams.setdefault(pl.team, []).append(pl)
        res = rep.results()
        matchup = "  vs  ".join(" & ".join(p.name.split("#")[0] for p in v) +
                                ("  (%s)" % res[v[0].pid] if res.get(v[0].pid) else "")
                                for v in teams.values())
        set_info("%s   ·   %s   ·   %s   ·   Build %d" % (
            matchup, rep.map_name or "unknown map", fmt_time(rep.length_ms), rep.build))
        overview_tab(rep, players)
        timeline_tab(rep, players)
        for pl in players:
            player_tab(rep, pl)
        if nb.tabs():
            if state.pop("new_replay", False):
                current = 0                     # neues Replay: eigener Spieler (steht vorne)
            nb.select(min(current, len(nb.tabs()) - 1))
            build_selected_tab()
        if keep_hint:
            return
        notes = ["Right-click or double-click a name: rename",
                 "“estimated” = type is not in the replay and was derived from the player's selections"]
        notes += rep.warnings
        hint.config(text="  ·  ".join(notes))

    refresh_list()
    if initial:
        state["folder"] = os.path.dirname(os.path.abspath(initial))
        refresh_list()
        load(initial)
    root.after(3000, watch_poll)
    root.after(200, auto_import)
    to_tray = remember_window(root)
    tray_ctl["set"] = to_tray.set_always
    if start_in_tray:
        root.after(50, to_tray)
    try:
        os.remove(_show_signal_file())                  # alte Signale vom letzten Lauf verwerfen
    except OSError:
        pass

    def poll_signal():
        """Zweiter Programmstart meldet sich über eine kleine Datei -> Fenster zeigen / Replay öffnen."""
        sig = _show_signal_file()
        if os.path.isfile(sig):
            try:
                with open(sig, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = {}
            try:
                os.remove(sig)
            except OSError:
                pass
            to_tray.bring_to_front()
            p_ = (data or {}).get("path")
            if p_ and os.path.isfile(p_):
                state["folder"] = os.path.dirname(p_)
                refresh_list()
                load(p_)
        root.after(1000, poll_signal)
    root.after(1000, poll_signal)
    cfg_as = load_settings()
    if cfg_as.get("autostart") and autostart_get() != autostart_command(bool(cfg_as.get("autostart_tray"))):
        autostart_set(True, bool(cfg_as.get("autostart_tray")))      # Pfad aktuell halten (Tool verschoben)
    root.mainloop()


def main():
    args = sys.argv[1:]
    if args and args[0] == "--text":
        for path in args[1:]:
            print(text_report(Replay(path)))
            print()
        return
    in_tray = "--tray" in args
    args = [a_ for a_ in args if a_ != "--tray"]
    if load_settings().get("einzelinstanz", True) and not claim_single_instance():
        if not in_tray:                                 # Autostart im Tray: einfach still beenden
            signal_running_instance(args[0] if args else None)
        return
    run_gui(args[0] if args else None, start_in_tray=in_tray and tray_available())


def _error_log_path():
    return os.path.join(app_dir(), "WC3-Replaytool_Errors.log")


def _notes_file():
    return _data_file("Notes")


_NOTES = {"data": None}


def replay_key(path):
    """Schlüssel für Notizen/Favoriten: Größe + Änderungszeit – bleibt beim Umbenennen gleich."""
    try:
        st = os.stat(path)
        return "%d-%d" % (st.st_size, int(st.st_mtime))
    except OSError:
        return None


def load_notes():
    if _NOTES["data"] is None:
        try:
            with open(_notes_file(), encoding="utf-8") as f:
                data = json.load(f)
            _NOTES["data"] = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _NOTES["data"] = {}
    return _NOTES["data"]


_KEY_CACHE = {}


def note_of(path, cached=False):
    """Notiz/Favorit eines Replays. cached=True: Schlüssel aus dem Zwischenspeicher (schnell für lange Listen)."""
    if not load_notes():                       # noch keine Notizen -> keine Dateiabfrage nötig
        return {}
    if cached:
        key = _KEY_CACHE.get(path)
        if key is None:
            key = _KEY_CACHE[path] = replay_key(path)
    else:
        key = replay_key(path)
    return load_notes().get(key, {}) if key else {}


def set_note(path, **changes):
    key = replay_key(path)
    if not key:
        return
    notes = load_notes()
    entry = dict(notes.get(key, {}))
    entry.update(changes)
    entry["name"] = os.path.basename(path)              # nur zur Info, falls man die Datei sucht
    if not entry.get("fav") and not entry.get("tags") and not entry.get("note") and not entry.get("result"):
        notes.pop(key, None)
    else:
        notes[key] = entry
    try:
        write_json_atomic(_notes_file(), notes, ensure_ascii=False, indent=1)
    except (OSError, TypeError, ValueError) as e:
        log_error("Notes could not be saved: %s" % e)


# ---------------------------------------------------------------------------
# Screenshot vom laufenden Warcraft III (Knopf 📷 oder Tastenkombination). Liest nur den Bildschirminhalt,
# ins Spiel selbst wird nicht eingegriffen.
# ---------------------------------------------------------------------------
SHOT_KEYS = collections.OrderedDict((                      # Name -> (MOD_*-Bits, virtueller Tastencode)
    ("Ctrl+Shift+F12", (0x2 | 0x4, 0x7B)), ("Ctrl+F12", (0x2, 0x7B)), ("Ctrl+Alt+S", (0x2 | 0x1, 0x53)),
    ("Alt+F12", (0x1, 0x7B)), ("Off", None)))
SHOT_KEY_DEFAULT = "Ctrl+Shift+F12"
SHOT_MODES = collections.OrderedDict((("snip", "lets me choose the area"), ("window", "takes the whole window")))


def draw_png(w, h, solid, color):
    """Kleines einfarbiges Symbol als PNG mit Transparenz und glatten Kanten. solid(x, y) -> gefüllt? (in Pixeln)"""
    sub = [(i + 0.5) / 6 for i in range(6)]
    raw = bytearray()
    for py in range(h):
        raw.append(0)
        for px in range(w):
            n = sum(solid(px + a, py + b) for a in sub for b in sub)
            raw += bytes(color) + bytes([n * 255 // 36])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def _camera(x, y):
    if (x - 13) ** 2 + (y - 11.5) ** 2 < 6.1 ** 2:          # Objektiv: Lücke, darin die gefüllte Linse
        return (x - 13) ** 2 + (y - 11.5) ** 2 < 3.5 ** 2
    if 20.3 < x < 23 and 6 < y < 8:                        # Blitz
        return False
    dx, dy = max(3 - x, x - 23, 0), max(6.5 - y, y - 16.5, 0)
    if dx * dx + dy * dy < 9:                              # Gehäuse mit runden Ecken
        return True
    return 0.5 < y <= 5 and abs(x - 13) < 4.2 + (y - 0.5) * 0.5          # Sucher


def _folder(x, y):
    def front(gap):                                        # aufgeklappte Vorderseite, unten nach links versetzt
        left = 6.5 - (y - 9) * 0.5
        return 9 - gap < y < 18.5 and left - gap < x < left + 18.5
    if front(0):
        return True
    return not front(1.6) and (1 < x < 9.5 and 1.5 < y < 18.5 or 1 < x < 21 and 4 < y < 18.5)


def _lens(x, y):
    d = (x - 8) ** 2 + (y - 8) ** 2
    if d < 7.4 ** 2:
        return d > 4.5 ** 2
    t = max(12.6, min(17.4, (x + y) / 2))                  # Griff: dicke Linie mit runden Enden
    return (x - t) ** 2 + (y - t) ** 2 < 2.1 ** 2


def _gear(x, y):
    x, y = x - 10, y - 10
    r = math.hypot(x, y)
    if r < 7:
        return r > 3.2
    turn = (math.degrees(math.atan2(y, x)) + 22.5) % 45 - 22.5            # 8 Zähne
    return r < 9.8 and abs(r * math.sin(math.radians(turn))) < 2.1 - (r - 7) * 0.2


# Knöpfe oben rechts: Schlüssel -> (Form, Breite des Entwurfs bei 20 Einheiten Höhe). Selbst gezeichnet, weil die
# Zeichen der Windows-Schrift in Knopfgröße kaum zu erkennen sind.
TOP_ICONS = {"wc3shot": (_camera, 26), "openreplay": (_folder, 26), "searchchats": (_lens, 20), "settings": (_gear, 20)}


def top_icon_png(key, h, width=None):
    """Symbol h Pixel hoch, mittig in width."""
    shape, units = TOP_ICONS[key]
    u = h / 20.0
    cw = int(round(units * u))
    w = max(width or cw, cw)
    off = (w - cw) // 2
    return draw_png(w, h, lambda px, py: shape((px - off) / u, py / u), (236, 232, 220))


def info_png(h):
    """„i“ in einem goldenen Kreis."""
    u = h / 20.0

    def solid(px, py):
        x, y = px / u - 10, py / u - 10
        if x * x + y * y > 9.6 ** 2:
            return False
        return not (x * x + (y + 5) ** 2 < 1.7 ** 2 or (abs(x) < 1.4 and -2 < y < 6.2))
    return draw_png(h, h, solid, (226, 184, 75))


class ShotError(Exception):
    """Screenshot nicht möglich – der Text wird dem Nutzer gezeigt."""


def screenshot_folder():
    """Bilder-Ordner des Nutzers (auch in OneDrive) + „WC3-Screenshots“."""
    base = None
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x27, None, 0, buf) == 0:      # CSIDL_MYPICTURES
            base = buf.value
    except (AttributeError, OSError):
        pass
    return os.path.join(base or os.path.join(os.path.expanduser("~"), "Pictures"), "WC3-Screenshots")


def _find_wc3_window(ctypes, wintypes, user32, kernel32):
    """Fenster des Spiels über den Programmnamen finden (ein Explorer-Ordner „Warcraft III“ zählt nicht)."""
    hits = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def check(hwnd, _l):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc = kernel32.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not proc:
            return True
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size))
        kernel32.CloseHandle(proc)
        if ok and buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower() in ("warcraft iii.exe", "war3.exe"):
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            hits.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        return True
    user32.EnumWindows(proto(check), 0)
    return max(hits, key=lambda h: h[0])[1] if hits else None


def _wc3_api(ctypes, wintypes):
    """user32/kernel32 mit passenden Datentypen."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)          # eigene Instanz: argtypes stören niemanden
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    user32.GetForegroundWindow.restype = wintypes.HWND
    for fn in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
        getattr(user32, fn).argtypes = [wintypes.HWND]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowRect.argtypes = user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    return user32, kernel32


def _wc3_to_front(ctypes, user32, hwnd, seconds):
    """Spielfenster wiederherstellen und nach vorne holen -> True, wenn es vorne ist. Windows erlaubt das einem
    Programm im Hintergrund nur direkt nach einer Eingabe – deshalb eine leere Mauseingabe (bewegt nichts)."""
    user32.mouse_event.argtypes = [ctypes.c_ulong] * 4 + [ctypes.c_void_p]
    for n in range(int(seconds * 10)):
        if user32.GetForegroundWindow() == hwnd and not user32.IsIconic(hwnd):
            return True
        if n % 10 == 0:                                            # jede Sekunde ein neuer Versuch
            user32.mouse_event(1, 0, 0, 0, None)
            if user32.IsIconic(hwnd):
                user32.ShowWindowAsync(hwnd, 9)                    # SW_RESTORE, wartet nicht auf das Spiel
            user32.SetForegroundWindow(hwnd)
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x4003)    # nach oben, Lage und Größe bleiben
        time.sleep(0.1)
    return user32.GetForegroundWindow() == hwnd and not user32.IsIconic(hwnd)


def wc3_to_front():
    """Warcraft III nach vorne holen, falls es läuft und nicht schon vorne ist (eigener Thread, kein Tk)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = _wc3_api(ctypes, wintypes)
        hwnd = _find_wc3_window(ctypes, wintypes, user32, kernel32)
        if hwnd and not _wc3_to_front(ctypes, user32, hwnd, 8):
            log_error("Game start: Warcraft III could not be brought to the front")
    except Exception as e:  # noqa: BLE001
        log_error("Game start: %r" % e)


def running_game_files():
    """{TempReplay.w3g: Größe} – WC3 legt die Datei an, sobald ein Spiel lädt, und löscht sie am Ende."""
    out = {}
    for d in replay_dirs():
        f = os.path.join(d, "TempReplay.w3g")
        try:
            out[f] = os.stat(f).st_size
        except OSError:
            pass
    return out


def take_wc3_screenshot(folder):
    """Warcraft III aufnehmen und als PNG speichern -> (pfad, bild, (x, y) auf dem Bildschirm). Liegt das Spiel nicht vorne, wird es kurz
    nach vorne geholt. Läuft in einem eigenen Thread (kein Tk hier)."""
    if sys.platform != "win32":
        raise ShotError("Screenshots of Warcraft III only work on Windows.")
    import ctypes
    from ctypes import wintypes
    try:
        from PIL import ImageGrab
    except ImportError:
        raise ShotError("Pillow is missing – screenshots are not possible.") from None
    user32, kernel32 = _wc3_api(ctypes, wintypes)
    try:                                                           # echte Pixel auch bei 125 %/150 % Skalierung
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        pass
    hwnd = _find_wc3_window(ctypes, wintypes, user32, kernel32)
    if not hwnd:
        raise ShotError("Warcraft III is not running.")
    if user32.GetForegroundWindow() != hwnd or user32.IsIconic(hwnd):
        if not _wc3_to_front(ctypes, user32, hwnd, 3):
            raise ShotError("Warcraft III could not be brought to the front. Switch to the game and use the "
                            "keyboard shortcut instead.")
        time.sleep(0.7)                                            # Bild fertig zeichnen lassen
    rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    if rect.right < 50 or rect.bottom < 50:
        raise ShotError("The Warcraft III window is too small or hidden.")
    img = ImageGrab.grab(bbox=(origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom),
                         all_screens=True).convert("RGB")
    if max(hi for _lo, hi in img.getextrema()) < 8:
        raise ShotError("The screenshot is black. Please set the display mode in Warcraft III to "
                        "“Windowed (Fullscreen)”.")
    os.makedirs(folder, exist_ok=True)
    stem = os.path.join(folder, time.strftime("WC3_%Y-%m-%d_%H.%M.%S"))
    path, n = stem + ".png", 2
    while os.path.exists(path):
        path, n = "%s_%d.png" % (stem, n), n + 1
    img.save(path, compress_level=1)                               # schnell statt klein
    return path, img, (origin.x, origin.y)


class HotkeyThread:
    """Globale Tastenkombination (RegisterHotKey) in einem eigenen Thread; ruft callback in diesem Thread auf."""

    def __init__(self, name, callback):
        self.name, self.callback = name, callback
        self.tid, self.ok, self.ready = None, False, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(2)

    def _run(self):
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL("user32")
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # Nachrichtenschlange anlegen
            self.tid = ctypes.WinDLL("kernel32").GetCurrentThreadId()
            mods, key = SHOT_KEYS[self.name]
            self.ok = bool(user32.RegisterHotKey(None, 1, mods | 0x4000, key))     # 0x4000: ohne Wiederholung
        except Exception:  # noqa: BLE001 – ohne Windows: keine Tastenkombination
            self.ok = False
        self.ready.set()
        if not self.ok:
            return
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:                              # WM_HOTKEY
                self.callback()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.ok and self.tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)        # WM_QUIT
            self.thread.join(1)


def copy_image_to_clipboard(img):
    """PIL-Bild als Bitmap in die Windows-Zwischenablage legen. -> True/False (nie eine Ausnahme)."""
    if not sys.platform.startswith("win"):
        return False
    try:
        return _copy_image_to_clipboard(img)
    except Exception as e:  # noqa: BLE001
        log_error("Clipboard: %s" % e)
        return False


def _copy_image_to_clipboard(img):
    import ctypes
    import io
    from ctypes import wintypes
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "BMP")
    data = buf.getvalue()[14:]                           # ohne BMP-Dateikopf = DIB
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(0x0002, len(data))      # GMEM_MOVEABLE
        if not h:
            return False
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h)
        return bool(user32.SetClipboardData(8, h))         # CF_DIB
    finally:
        user32.CloseClipboard()


def grab_widget(widget):
    """Bildschirmfoto eines Fensterbereichs (sichtbarer Teil). -> PIL-Bild oder None"""
    try:
        from PIL import ImageGrab
        widget.update_idletasks()
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        w, h = widget.winfo_width(), widget.winfo_height()
        return ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    except Exception as e:  # noqa: BLE001
        log_error("Screenshot: %s" % e)
        return None


def find_wc3_exe():
    """Warcraft III.exe suchen: eigene Einstellung, Windows-Registry, übliche Installationsordner."""
    cfg_path = load_settings().get("wc3_exe", "")
    if cfg_path and os.path.isfile(cfg_path):
        return cfg_path
    roots = []
    if sys.platform.startswith("win"):
        try:
            import winreg
            for hive, key, value in (
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Blizzard Entertainment\Warcraft III", "InstallPath"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Blizzard Entertainment\Warcraft III", "InstallPath"),
                    (winreg.HKEY_LOCAL_MACHINE,
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Warcraft III", "InstallLocation"),
                    (winreg.HKEY_LOCAL_MACHINE,
                     r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Warcraft III", "InstallLocation"),
                    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Blizzard Entertainment\Warcraft III", "InstallPath")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        roots.append(str(winreg.QueryValueEx(k, value)[0]))
                except OSError:
                    pass
        except ImportError:
            pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(env):
            roots.append(os.path.join(os.environ[env], "Warcraft III"))
    roots += [r"C:\Program Files (x86)\Warcraft III", r"C:\Program Files\Warcraft III", r"D:\Warcraft III",
              r"D:\Games\Warcraft III", r"C:\Games\Warcraft III"]
    for root_dir in roots:
        root_dir = root_dir.strip().strip('"')
        for rel in (r"_retail_\x86_64\Warcraft III.exe", r"x86_64\Warcraft III.exe", "Warcraft III.exe"):
            cand = os.path.join(root_dir, rel)
            if os.path.isfile(cand):
                return cand
    return None


def start_replay(exe, replay):
    """Replay direkt im Spiel starten (-launch überspringt den Battle.net-Launcher). -> (ok, meldung)"""
    import subprocess
    try:
        subprocess.Popen([exe, "-launch", "-loadfile", os.path.abspath(replay)], cwd=os.path.dirname(exe),
                         close_fds=True)
        return True, ""
    except OSError as e:
        try:                                          # Notlösung: Dateizuordnung von Windows benutzen
            os.startfile(os.path.abspath(replay))      # type: ignore[attr-defined]
            return True, ""
        except (OSError, AttributeError):
            return False, "Warcraft III could not be started:\n%s" % e


def show_in_explorer(paths):
    """Öffnet den Ordner im Explorer und markiert die Dateien (mehrere möglich). Läuft im Hintergrund."""
    paths = [os.path.normpath(os.path.abspath(p)) for p in paths if os.path.isfile(p)]
    if not paths:
        return

    def work():
        by_dir = collections.OrderedDict()
        for p in paths:
            by_dir.setdefault(os.path.dirname(p), []).append(p)
        for folder, files in by_dir.items():
            try:
                import ctypes
                from ctypes import wintypes
                shell32 = ctypes.windll.shell32
                ole32 = ctypes.windll.ole32
                ole32.CoInitialize(None)
                shell32.ILCreateFromPathW.restype = ctypes.c_void_p
                shell32.ILCreateFromPathW.argtypes = [wintypes.LPCWSTR]
                shell32.ILFree.argtypes = [ctypes.c_void_p]
                shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                                               ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD]
                fid = shell32.ILCreateFromPathW(folder)
                items = [shell32.ILCreateFromPathW(f) for f in files]
                items = [i for i in items if i]
                try:
                    if not fid or not items:
                        raise OSError("no item id")
                    arr = (ctypes.c_void_p * len(items))(*items)
                    hr = shell32.SHOpenFolderAndSelectItems(fid, len(items), arr, 0)
                    if hr != 0:
                        raise OSError("hr %#x" % (hr & 0xFFFFFFFF))
                finally:
                    for i in items:
                        shell32.ILFree(i)
                    if fid:
                        shell32.ILFree(fid)
            except Exception as e:  # noqa: BLE001 – Rückfallebene: Explorer mit /select (eine Datei)
                try:
                    import subprocess
                    subprocess.Popen('explorer /select,"%s"' % files[0])
                except Exception as e2:  # noqa: BLE001
                    log_error("Show in Explorer: %s / %s" % (e, e2))
    threading.Thread(target=work, daemon=True).start()


def move_to_recycle_bin(paths):
    """Dateien in den Windows-Papierkorb verschieben (wiederherstellbar). Gibt die nicht gelöschten zurück."""
    paths = [os.path.abspath(p) for p in paths if os.path.exists(p)]
    if not paths:
        return []
    if sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                        ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
        op = SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        buf = ctypes.create_unicode_buffer("\0".join(paths) + "\0\0")   # Liste mit doppelter Null am Ende
        op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        try:
            ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        except Exception as e:  # noqa: BLE001
            log_error("Recycle Bin: %s" % e)
    else:
        for p in paths:
            try:
                os.remove(p)
            except OSError:
                pass
    return [p for p in paths if os.path.exists(p)]


_LAST_ERROR = {"text": None, "t": 0.0}


def log_error(text):
    """Fehler in eine Logdatei neben dem Programm schreiben (bei .pyw gibt es kein Konsolenfenster).
    Derselbe Fehler wird höchstens einmal pro Minute geschrieben (z. B. aus wiederkehrenden Prüfungen)."""
    now = time.time()
    if text == _LAST_ERROR["text"] and now - _LAST_ERROR["t"] < 60:
        return
    _LAST_ERROR["text"], _LAST_ERROR["t"] = text, now
    try:
        path = _error_log_path()
        if os.path.isfile(path) and os.path.getsize(path) > 512 * 1024:   # Log klein halten
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n===== %s =====\nPython %s, %s\n%s\n" % (
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), sys.version.split()[0], sys.platform, text))
    except OSError:
        pass


def show_startup_error(text):
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("WC3-Replaytool could not start",
                             "%s\n\nDetails are in:\n%s" % (text.strip().splitlines()[-1], _error_log_path()),
                             parent=r)
        r.destroy()
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    import traceback
    try:                    # harte Abstürze (z. B. in Tk) landen sonst nirgends -> Crash-Log neben dem Tool
        import faulthandler
        _crash_path = os.path.join(app_dir(), "WC3-Replaytool_Crash.log")
        _CRASH_FILE = open(_crash_path, "w" if os.path.isfile(_crash_path) and os.path.getsize(_crash_path) >
                           256 * 1024 else "a", encoding="utf-8")
        _CRASH_FILE.write("\n===== start %s, Python %s =====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                                                   sys.version.split()[0]))
        _CRASH_FILE.flush()
        faulthandler.enable(_CRASH_FILE)
    except Exception:  # noqa: BLE001
        pass
    sys.excepthook = lambda *a: log_error("".join(traceback.format_exception(*a)))
    threading.excepthook = lambda a: log_error("Thread: " + "".join(
        traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    try:
        main()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 – jeden Startfehler sichtbar machen
        tb = traceback.format_exc()
        log_error(tb)
        if len(sys.argv) > 1 and sys.argv[1] == "--text":
            raise
        show_startup_error(tb)

"""Universe-Aware Proper Noun & Game UI Glossary Engine.

Protects character names, fictional districts, agencies, weapons, and game UI terminology
during zero-token batch neural translation so 'Franklin and Lamar' or 'Vinewood' or 'Story Mode'
are never mistranslated into absurd literal phrases.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple


# Exact full-string UI overrides (Main Menu, Pause Menu, Smartphone, HUD) for instant 100% professional quality
EXACT_UI_TRANSLATIONS: Dict[str, str] = {
    "Story Mode": "Hikaye Modu",
    "STORY MODE": "HİKAYE MODU",
    "Loading Story Mode": "Hikaye Modu Yükleniyor",
    "Loading Story Mode...": "Hikaye Modu Yükleniyor...",
    "Settings": "Ayarlar",
    "SETTINGS": "AYARLAR",
    "Map": "Harita",
    "MAP": "HARİTA",
    "Brief": "Diyalog Geçmişi",
    "BRIEF": "DİYALOG GEÇMİŞİ",
    "Stats": "İstatistikler",
    "STATS": "İSTATİSTİKLER",
    "Game": "Oyun",
    "GAME": "OYUN",
    "Online": "Çevrimiçi",
    "ONLINE": "ÇEVRİMİÇİ",
    "Friends": "Arkadaşlar",
    "Gallery": "Galeri",
    "Rockstar Editor": "Rockstar Editörü",
    "Quit Game": "Oyundan Çık",
    "QUIT GAME": "OYUNDAN ÇIK",
    "Exit Game": "Oyundan Çık",
    "Resume": "Devam Et",
    "Resume Game": "Oyuna Devam Et",
    "New Game": "Yeni Oyun",
    "Load Game": "Oyun Yükle",
    "Save Game": "Oyunu Kaydet",
    "Controls": "Kontroller",
    "Key Bindings": "Tuş Atamaları",
    "Keyboard / Mouse": "Klavye / Fare",
    "Gamepad": "Oyun Kumandası",
    "Audio": "Ses",
    "Display": "Görüntü",
    "Graphics": "Grafikler",
    "Advanced Graphics": "Gelişmiş Grafikler",
    "Subtitles": "Altyazılar",
    "Language": "Dil",
    "On": "Açık",
    "Off": "Kapalı",
    "Yes": "Evet",
    "No": "Hayır",
    "Cancel": "İptal",
    "Confirm": "Onayla",
    "Back": "Geri",
    "Apply": "Uygula",
    "Restore Defaults": "Varsayılanlara Dön",
    # GTA 5 Smartphone UI
    "Contacts": "Kişiler",
    "Messages": "Mesajlar",
    "Texts": "Mesajlar",
    "Email": "E-posta",
    "Emails": "E-postalar",
    "Job List": "İş Listesi",
    "Quick Save": "Hızlı Kayıt",
    "Snapmatic": "Snapmatic",
    "Internet": "İnternet",
    "Checklist": "Görev Listesi",
    "Mission Passed": "Görev Tamamlandı",
    "MISSION PASSED": "GÖREV TAMAMLANDI",
    "Mission Failed": "Görev Başarısız",
    "MISSION FAILED": "GÖREV BAŞARISIZ",
    "Wasted": "Öldün",
    "WASTED": "ÖLDÜN",
    "wasted": "Öldün",
    "Busted": "Yakalandın",
    "BUSTED": "YAKALANDIN",
    "busted": "Yakalandın",
}


# Proper nouns that must NEVER be translated literally (e.g. "Vinewood" != "Asma Odunu", "Chop" != "Pirzola")
UNIVERSE_PROPER_NOUNS: Dict[str, List[str]] = {
    "gta5": [
        "Los Santos",
        "Blaine County",
        "San Andreas",
        "North Yankton",
        "Ludendorff",
        "Vinewood",
        "West Vinewood",
        "Downtown Vinewood",
        "Vinewood Hills",
        "Rockford Hills",
        "Grove Street",
        "Strawberry",
        "Davis",
        "Chamberlain Hills",
        "Rancho",
        "Vespucci",
        "Vespucci Beach",
        "Del Perro",
        "Little Seoul",
        "Pillbox Hill",
        "Legion Square",
        "Sandy Shores",
        "Paleto Bay",
        "Grapeseed",
        "Mount Chiliad",
        "Alamo Sea",
        "Fort Zancudo",
        "Chumash",
        "Harmony",
        "Los Santos Customs",
        "Ammu-Nation",
        "Lifeinvader",
        "Bleeter",
        "Snapmatic",
        "Maze Bank",
        "Fleeca",
        "Union Depository",
        "Merryweather",
        "Epsilon",
        "Kifflom",
        "SecuroServ",
        "Pegasus",
        "Mors Mutual",
        "Sprunk",
        "eCola",
        "Pißwasser",
        "Burger Shot",
        "Cluckin' Bell",
        "Vanilla Unicorn",
        "Tequi-la-la",
        "Bahama Mamas",
        "Diamond Casino",
        "Franklin Clinton",
        "Franklin",
        "Michael De Santa",
        "Michael Townley",
        "Michael",
        "Trevor Philips",
        "Trevor",
        "Lamar Davis",
        "Lamar",
        "Lester Crest",
        "Lester",
        "Jimmy De Santa",
        "Tracey De Santa",
        "Amanda De Santa",
        "Brad Snider",
        "Dave Norton",
        "Steve Haines",
        "Devin Weston",
        "Solomon Richards",
        "Martin Madrazo",
        "Madrazo",
        "Patricia",
        "Simeon Yetarian",
        "Simeon",
        "Stretch",
        "Harold Joseph",
        "Tonya",
        "JB Bradshaw",
        "Chop",
        "Ron Jakowski",
        "Wade Hebert",
        "Floyd Hebert",
        "Molly Schultz",
        " Lazlow",
        "Fabien",
        "Dr. Friedlander",
        "friedlander",
        "cheng",
        "Wei Cheng",
        "Tao Cheng",
        "Ballas",
        "Families",
        "Chamberlain Gangster Families",
        "Vagos",
        "The Lost MC",
        "Aztecas",
        "O'Neil",
        "FIB",
        "IAA",
        "LSPD",
        "NOOSE",
        "LSIA",
        "Solomon",
        "Mirror Park",
        "Cypress Flats",
        "Pacific Bluffs",
        "Lost MC",
    ],
    "rdr2": [
        "Arthur Morgan",
        "Dutch van der Linde",
        "Dutch",
        "Hosea",
        "Micah",
        "Hamish",
        "Rains Fall",
        "Eagle Flies",
        "Colter",
        "Wapiti",
        "The Heartlands",
        "Cholla Springs",
        "Tall Trees",
        "John Marston",
        "Sadie Adler",
        "Hosea Matthews",
        "Micah Bell",
        "Charles Smith",
        "Abigail Roberts",
        "Jack Marston",
        "Bill Williamson",
        "Javier Escuella",
        "Lenny Summers",
        "Sean MacGuire",
        "Josiah Trelawny",
        "Leopold Strauss",
        "Pearson",
        "Uncle",
        "Grimshaw",
        "Leviticus Cornwall",
        "Agent Milton",
        "Agent Ross",
        "Colm O'Driscoll",
        "O'Driscolls",
        "Pinkertons",
        "Saint Denis",
        "Valentine",
        "Strawberry",
        "Rhodes",
        "Blackwater",
        "Annesburg",
        "Van Horn",
        "Armadillo",
        "Tumbleweed",
        "Horseshoe Overlook",
        "Clemens Point",
        "Shady Belle",
        "Beaver Hollow",
        "Beecher's Hope",
        "New Hanover",
        "Lemoyne",
        "West Elizabeth",
        "Ambarino",
        "New Austin",
        "Guarma",
        "Dead Eye",
    ],
    "resident_evil": [
        "Raccoon City",
        "Umbrella",
        "S.T.A.R.S.",
        "B.S.A.A.",
        "R.P.D.",
        "Leon S. Kennedy",
        "Claire Redfield",
        "Chris Redfield",
        "Jill Valentine",
        "Ada Wong",
        "Albert Wesker",
        "Ethan Winters",
        "Rosemary Winters",
        "Lady Dimitrescu",
        "Mother Miranda",
        "Heisenberg",
        "Osmund Saddler",
        "Ramon Salazar",
        "Bitores Mendez",
        "Luis Sera",
        "Ashley Graham",
        "Jack Krauser",
        "Nemesis",
        "Mr. X",
        "Tyrant",
        "Licker",
        "Las Plagas",
        "T-Virus",
        "G-Virus",
        "Spencer Mansion",
    ],
    "mafia": [
        "Lost Heaven",
        "Empire Bay",
        "New Bordeaux",
        "Tommy Angelo",
        "Don Salieri",
        "Ennio Salieri",
        "Paulie Lombardo",
        "Sam Trapani",
        "Frank Colletti",
        "Sarah Angelo",
        "Don Morello",
        "Vito Scaletta",
        "Joe Barbaro",
        "Leo Galante",
        "Henry Tomasino",
        "Carlo Falcone",
        "Lincoln Clay",
        "Sal Marcano",
        "John Donovan",
        # Mafia: The Old Country (1900s Sicily — Full Official Cast, Dons, Towns & Lore)
        "The Old Country",
        "Enzo Favara",
        "Enzo",
        "Don Torrisi",
        "Bernardo Torrisi",
        "Villa Torrisi",
        "Torrisi",
        "Isabella Torrisi",
        "Isabella",
        "Cesare Massaro",
        "Cesare",
        "Luca Trapani",
        "Luca",
        "Don Galante",
        "Fratelli Galante Tonnara",
        "Galante",
        "Leo Galante",
        "Leo",
        "Don Spadaro",
        "Spadaro",
        "Baron Fontanella",
        "Fontanella",
        "Villa Ludovici",
        "Ludovici",
        "Major D'Amico",
        "D'Amico",
        "Father Clemente",
        "Father Ciccone",
        "Farmer Fichera",
        "Fichera",
        "Il Merlo",
        "L'Ombra",
        "Tino",
        "Gaetano",
        "Salieri",
        "Alfio",
        "Alfonso",
        "Achille",
        "Arnaldo",
        "Bartolomeo",
        "Benedetta",
        "Brunello",
        "Caccini",
        "Calogero",
        "Camillo",
        "Carmelo",
        "Clarissa",
        "Concetta",
        "Costa",
        "Domenico",
        "Enrico",
        "Fede",
        "Felice",
        "Flavio",
        "Franco",
        "Gaspare",
        "Gennaro",
        "Gesualdo",
        "Giancarlo",
        "Giovanna",
        "Giuseppe",
        "Guido",
        "Ignazio",
        "Isidoro",
        "Lorenzetti",
        "Manuele",
        "Mazzone",
        "Paolo Messina",
        "Messina",
        "Nunzia",
        "Pasquale",
        "Pietro",
        "Ramú",
        "Rosalia",
        "Rosaria",
        "Salvatore",
        "Santino",
        "Sebastiano",
        "Signor Affini",
        "Signor Banaglio",
        "Signor Bucello",
        "Signor LaPaglia",
        "Signor Leotta",
        "Affini",
        "Simone",
        "Tonio",
        "Valentina",
        "Valerio",
        "Vincenzo",
        "Vittorio",
        # Sicilian Towns, Landmarks & Authentic Terms
        "San Celeste",
        "Valle Dorata",
        "Porto Almaro",
        "Collezolfo",
        "Fiumansa",
        "Fonderia Marconato",
        "Bar Caffè Ginevra",
        "Giambaressi",
        "Umfredo Anquetil",
        "L'Antica Riva",
        "L’Antica Riva",
        "Monte dei Quattro Venti",
        "Baia di Vedetta",
        "Isola Cantunara",
        "Lago Efesto",
        "Capo Francesco de Paola",
        "Cosa Nostra",
        "Fratellanza",
        "Carusu",
        "Cuvirnativi",
        "Riviritissimu",
        "Trinacria",
        "Dinari",
        "Lupara",
        "Cantastoria",
    ],
}


class AutoLoreGlossary:
    """Protects proper nouns before MT and fixes known slang/idiom errors post-MT."""

    def __init__(self, profile: str = "gta5", custom_terms: Dict[str, str] | None = None) -> None:
        self.profile = profile.lower()
        self.exact_map: Dict[str, str] = dict(EXACT_UI_TRANSLATIONS)
        if custom_terms:
            self.exact_map.update(custom_terms)
        self._ci_exact_map: Dict[str, str] = {k.lower(): v for k, v in self.exact_map.items()}

        nouns: List[str] = []
        for key in (self.profile, "gta5", "rdr2", "resident_evil", "mafia"):
            for item in UNIVERSE_PROPER_NOUNS.get(key, []):
                t = item.strip()
                if t and t not in nouns:
                    nouns.append(t)
        # Sort longest first so "Franklin Clinton" matches before "Franklin"
        nouns.sort(key=len, reverse=True)
        self.proper_nouns = nouns
        self._proper_noun_set = set(nouns)
        escaped = [re.escape(n) for n in nouns if len(n) >= 3]
        self._noun_re = (
            re.compile(r"\b(?:" + "|".join(escaped) + r")\b")
            if escaped
            else None
        )

    def lookup_exact(self, text: str) -> str | None:
        s = text.strip()
        if not s:
            return None
        # Standalone proper nouns (or proper nouns with trailing punctuation like "Enzo..." / "Don Torrisi.")
        # must NEVER be sent to MT where "Dutch" -> "Hollandaca" or "Leo" -> "Aslan"!
        if s in self._proper_noun_set:
            return s
        core = s.rstrip(".!?…")
        if core and core in self._proper_noun_set:
            return s
        direct = self.exact_map.get(s)
        if direct is not None:
            return direct
        ci = self._ci_exact_map.get(s.lower())
        if ci is not None and s.isupper():
            return ci.upper()
        return ci

    def protect_nouns(self, text: str) -> Tuple[str, List[str]]:
        """Replaces case-sensitive universe proper nouns with [[G0]], [[G1]] tokens."""
        if not text or self._noun_re is None:
            return text, []
        saved: List[str] = []

        def _sub(m: re.Match) -> str:
            idx = len(saved)
            saved.append(m.group(0))
            return f"[[G{idx}]]"

        masked = self._noun_re.sub(_sub, text)
        return masked, saved

    @staticmethod
    def restore_nouns(text: str, saved: List[str]) -> str:
        if not saved:
            return text

        def _rep(m: re.Match) -> str:
            idx = int(m.group(1))
            if 0 <= idx < len(saved):
                return saved[idx]
            return m.group(0)

        out = re.sub(r"\[\[\s*G(\d+)\s*\]\]", _rep, text, flags=re.IGNORECASE)
        for idx, val in enumerate(saved):
            out = re.sub(rf"(?<!\[)\[\s*G{idx}\s*\](?!\])", lambda _: val, out, flags=re.IGNORECASE)
        return out

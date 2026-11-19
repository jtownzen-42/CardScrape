"""Big-4 US sports card knowledge base, spatial parser, and RapidFuzz typo corrector."""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz, process

from app.models.schemas import CardIdentity, Sport
from app.services.ocr_engine import SpatialOcrToken
from app.services.player_catalog import PlayerCatalog, get_default_player_catalog

# All MLB, NBA, NFL, NHL franchises (modern + notable historical) -> (Canonical Name, Sport)
TEAM_CATALOG: dict[str, tuple[str, Sport]] = {
    # MLB Baseball
    "arizona diamondbacks": ("Arizona Diamondbacks", Sport.BASEBALL),
    "diamondbacks": ("Arizona Diamondbacks", Sport.BASEBALL),
    "atlanta braves": ("Atlanta Braves", Sport.BASEBALL),
    "braves": ("Atlanta Braves", Sport.BASEBALL),
    "baltimore orioles": ("Baltimore Orioles", Sport.BASEBALL),
    "orioles": ("Baltimore Orioles", Sport.BASEBALL),
    "boston red sox": ("Boston Red Sox", Sport.BASEBALL),
    "red sox": ("Boston Red Sox", Sport.BASEBALL),
    "chicago cubs": ("Chicago Cubs", Sport.BASEBALL),
    "cubs": ("Chicago Cubs", Sport.BASEBALL),
    "chicago white sox": ("Chicago White Sox", Sport.BASEBALL),
    "white sox": ("Chicago White Sox", Sport.BASEBALL),
    "cincinnati reds": ("Cincinnati Reds", Sport.BASEBALL),
    "reds": ("Cincinnati Reds", Sport.BASEBALL),
    "cleveland guardians": ("Cleveland Guardians", Sport.BASEBALL),
    "cleveland indians": ("Cleveland Indians", Sport.BASEBALL),
    "guardians": ("Cleveland Guardians", Sport.BASEBALL),
    "colorado rockies": ("Colorado Rockies", Sport.BASEBALL),
    "rockies": ("Colorado Rockies", Sport.BASEBALL),
    "detroit tigers": ("Detroit Tigers", Sport.BASEBALL),
    "tigers": ("Detroit Tigers", Sport.BASEBALL),
    "houston astros": ("Houston Astros", Sport.BASEBALL),
    "astros": ("Houston Astros", Sport.BASEBALL),
    "kansas city royals": ("Kansas City Royals", Sport.BASEBALL),
    "royals": ("Kansas City Royals", Sport.BASEBALL),
    "los angeles angels": ("Los Angeles Angels", Sport.BASEBALL),
    "california angels": ("California Angels", Sport.BASEBALL),
    "angels": ("Los Angeles Angels", Sport.BASEBALL),
    "los angeles dodgers": ("Los Angeles Dodgers", Sport.BASEBALL),
    "dodgers": ("Los Angeles Dodgers", Sport.BASEBALL),
    "miami marlins": ("Miami Marlins", Sport.BASEBALL),
    "florida marlins": ("Florida Marlins", Sport.BASEBALL),
    "marlins": ("Miami Marlins", Sport.BASEBALL),
    "milwaukee brewers": ("Milwaukee Brewers", Sport.BASEBALL),
    "brewers": ("Milwaukee Brewers", Sport.BASEBALL),
    "minnesota twins": ("Minnesota Twins", Sport.BASEBALL),
    "twins": ("Minnesota Twins", Sport.BASEBALL),
    "montreal expos": ("Montreal Expos", Sport.BASEBALL),
    "expos": ("Montreal Expos", Sport.BASEBALL),
    "new york mets": ("New York Mets", Sport.BASEBALL),
    "mets": ("New York Mets", Sport.BASEBALL),
    "new york yankees": ("New York Yankees", Sport.BASEBALL),
    "yankees": ("New York Yankees", Sport.BASEBALL),
    "oakland athletics": ("Oakland Athletics", Sport.BASEBALL),
    "sacramento athletics": ("Sacramento Athletics", Sport.BASEBALL),
    "kansas city athletics": ("Kansas City Athletics", Sport.BASEBALL),
    "philadelphia athletics": ("Philadelphia Athletics", Sport.BASEBALL),
    "athletics": ("Athletics", Sport.BASEBALL),
    "brooklyn dodgers": ("Brooklyn Dodgers", Sport.BASEBALL),
    "milwaukee braves": ("Milwaukee Braves", Sport.BASEBALL),
    "boston braves": ("Boston Braves", Sport.BASEBALL),
    "washington senators": ("Washington Senators", Sport.BASEBALL),
    "seattle pilots": ("Seattle Pilots", Sport.BASEBALL),
    "st. louis browns": ("St. Louis Browns", Sport.BASEBALL),
    "st louis browns": ("St. Louis Browns", Sport.BASEBALL),
    "philadelphia phillies": ("Philadelphia Phillies", Sport.BASEBALL),
    "phillies": ("Philadelphia Phillies", Sport.BASEBALL),
    "pittsburgh pirates": ("Pittsburgh Pirates", Sport.BASEBALL),
    "pirates": ("Pittsburgh Pirates", Sport.BASEBALL),
    "san diego padres": ("San Diego Padres", Sport.BASEBALL),
    "padres": ("San Diego Padres", Sport.BASEBALL),
    "san francisco giants": ("San Francisco Giants", Sport.BASEBALL),
    "seattle mariners": ("Seattle Mariners", Sport.BASEBALL),
    "mariners": ("Seattle Mariners", Sport.BASEBALL),
    "st. louis cardinals": ("St. Louis Cardinals", Sport.BASEBALL),
    "st louis cardinals": ("St. Louis Cardinals", Sport.BASEBALL),
    "tampa bay rays": ("Tampa Bay Rays", Sport.BASEBALL),
    "tampa bay devil rays": ("Tampa Bay Devil Rays", Sport.BASEBALL),
    "devil rays": ("Tampa Bay Devil Rays", Sport.BASEBALL),
    "texas rangers": ("Texas Rangers", Sport.BASEBALL),
    "toronto blue jays": ("Toronto Blue Jays", Sport.BASEBALL),
    "blue jays": ("Toronto Blue Jays", Sport.BASEBALL),
    "washington nationals": ("Washington Nationals", Sport.BASEBALL),
    "nationals": ("Washington Nationals", Sport.BASEBALL),
    # NBA Basketball
    "atlanta hawks": ("Atlanta Hawks", Sport.BASKETBALL),
    "boston celtics": ("Boston Celtics", Sport.BASKETBALL),
    "celtics": ("Boston Celtics", Sport.BASKETBALL),
    "brooklyn nets": ("Brooklyn Nets", Sport.BASKETBALL),
    "new jersey nets": ("New Jersey Nets", Sport.BASKETBALL),
    "charlotte hornets": ("Charlotte Hornets", Sport.BASKETBALL),
    "charlotte bobcats": ("Charlotte Bobcats", Sport.BASKETBALL),
    "bobcats": ("Charlotte Bobcats", Sport.BASKETBALL),
    "new orleans hornets": ("New Orleans Hornets", Sport.BASKETBALL),
    "hornets": ("Charlotte Hornets", Sport.BASKETBALL),
    "chicago bulls": ("Chicago Bulls", Sport.BASKETBALL),
    "bulls": ("Chicago Bulls", Sport.BASKETBALL),
    "cleveland cavaliers": ("Cleveland Cavaliers", Sport.BASKETBALL),
    "cavaliers": ("Cleveland Cavaliers", Sport.BASKETBALL),
    "dallas mavericks": ("Dallas Mavericks", Sport.BASKETBALL),
    "mavericks": ("Dallas Mavericks", Sport.BASKETBALL),
    "denver nuggets": ("Denver Nuggets", Sport.BASKETBALL),
    "nuggets": ("Denver Nuggets", Sport.BASKETBALL),
    "detroit pistons": ("Detroit Pistons", Sport.BASKETBALL),
    "pistons": ("Detroit Pistons", Sport.BASKETBALL),
    "golden state warriors": ("Golden State Warriors", Sport.BASKETBALL),
    "warriors": ("Golden State Warriors", Sport.BASKETBALL),
    "houston rockets": ("Houston Rockets", Sport.BASKETBALL),
    "rockets": ("Houston Rockets", Sport.BASKETBALL),
    "indiana pacers": ("Indiana Pacers", Sport.BASKETBALL),
    "pacers": ("Indiana Pacers", Sport.BASKETBALL),
    "los angeles clippers": ("LA Clippers", Sport.BASKETBALL),
    "clippers": ("LA Clippers", Sport.BASKETBALL),
    "los angeles lakers": ("Los Angeles Lakers", Sport.BASKETBALL),
    "lakers": ("Los Angeles Lakers", Sport.BASKETBALL),
    "memphis grizzlies": ("Memphis Grizzlies", Sport.BASKETBALL),
    "vancouver grizzlies": ("Vancouver Grizzlies", Sport.BASKETBALL),
    "grizzlies": ("Memphis Grizzlies", Sport.BASKETBALL),
    "minneapolis lakers": ("Minneapolis Lakers", Sport.BASKETBALL),
    "san diego clippers": ("San Diego Clippers", Sport.BASKETBALL),
    "buffalo braves": ("Buffalo Braves", Sport.BASKETBALL),
    "san francisco warriors": ("San Francisco Warriors", Sport.BASKETBALL),
    "philadelphia warriors": ("Philadelphia Warriors", Sport.BASKETBALL),
    "kansas city kings": ("Kansas City Kings", Sport.BASKETBALL),
    "cincinnati royals": ("Cincinnati Royals", Sport.BASKETBALL),
    "new orleans jazz": ("New Orleans Jazz", Sport.BASKETBALL),
    "syracuse nationals": ("Syracuse Nationals", Sport.BASKETBALL),
    "miami heat": ("Miami Heat", Sport.BASKETBALL),
    "milwaukee bucks": ("Milwaukee Bucks", Sport.BASKETBALL),
    "bucks": ("Milwaukee Bucks", Sport.BASKETBALL),
    "minnesota timberwolves": ("Minnesota Timberwolves", Sport.BASKETBALL),
    "timberwolves": ("Minnesota Timberwolves", Sport.BASKETBALL),
    "new orleans pelicans": ("New Orleans Pelicans", Sport.BASKETBALL),
    "pelicans": ("New Orleans Pelicans", Sport.BASKETBALL),
    "new york knicks": ("New York Knicks", Sport.BASKETBALL),
    "knicks": ("New York Knicks", Sport.BASKETBALL),
    "oklahoma city thunder": ("Oklahoma City Thunder", Sport.BASKETBALL),
    "thunder": ("Oklahoma City Thunder", Sport.BASKETBALL),
    "orlando magic": ("Orlando Magic", Sport.BASKETBALL),
    "philadelphia 76ers": ("Philadelphia 76ers", Sport.BASKETBALL),
    "76ers": ("Philadelphia 76ers", Sport.BASKETBALL),
    "sixers": ("Philadelphia 76ers", Sport.BASKETBALL),
    "phoenix suns": ("Phoenix Suns", Sport.BASKETBALL),
    "suns": ("Phoenix Suns", Sport.BASKETBALL),
    "portland trail blazers": ("Portland Trail Blazers", Sport.BASKETBALL),
    "trail blazers": ("Portland Trail Blazers", Sport.BASKETBALL),
    "sacramento kings": ("Sacramento Kings", Sport.BASKETBALL),
    "san antonio spurs": ("San Antonio Spurs", Sport.BASKETBALL),
    "spurs": ("San Antonio Spurs", Sport.BASKETBALL),
    "seattle supersonics": ("Seattle SuperSonics", Sport.BASKETBALL),
    "supersonics": ("Seattle SuperSonics", Sport.BASKETBALL),
    "toronto raptors": ("Toronto Raptors", Sport.BASKETBALL),
    "raptors": ("Toronto Raptors", Sport.BASKETBALL),
    "utah jazz": ("Utah Jazz", Sport.BASKETBALL),
    "washington wizards": ("Washington Wizards", Sport.BASKETBALL),
    "washington bullets": ("Washington Bullets", Sport.BASKETBALL),
    "baltimore bullets": ("Baltimore Bullets", Sport.BASKETBALL),
    "wizards": ("Washington Wizards", Sport.BASKETBALL),
    # NFL Football
    "arizona cardinals": ("Arizona Cardinals", Sport.FOOTBALL),
    "atlanta falcons": ("Atlanta Falcons", Sport.FOOTBALL),
    "falcons": ("Atlanta Falcons", Sport.FOOTBALL),
    "baltimore ravens": ("Baltimore Ravens", Sport.FOOTBALL),
    "ravens": ("Baltimore Ravens", Sport.FOOTBALL),
    "buffalo bills": ("Buffalo Bills", Sport.FOOTBALL),
    "carolina panthers": ("Carolina Panthers", Sport.FOOTBALL),
    "chicago bears": ("Chicago Bears", Sport.FOOTBALL),
    "cincinnati bengals": ("Cincinnati Bengals", Sport.FOOTBALL),
    "bengals": ("Cincinnati Bengals", Sport.FOOTBALL),
    "cleveland browns": ("Cleveland Browns", Sport.FOOTBALL),
    "browns": ("Cleveland Browns", Sport.FOOTBALL),
    "dallas cowboys": ("Dallas Cowboys", Sport.FOOTBALL),
    "cowboys": ("Dallas Cowboys", Sport.FOOTBALL),
    "denver broncos": ("Denver Broncos", Sport.FOOTBALL),
    "broncos": ("Denver Broncos", Sport.FOOTBALL),
    "detroit lions": ("Detroit Lions", Sport.FOOTBALL),
    "green bay packers": ("Green Bay Packers", Sport.FOOTBALL),
    "packers": ("Green Bay Packers", Sport.FOOTBALL),
    "houston texans": ("Houston Texans", Sport.FOOTBALL),
    "texans": ("Houston Texans", Sport.FOOTBALL),
    "houston oilers": ("Houston Oilers", Sport.FOOTBALL),
    "indianapolis colts": ("Indianapolis Colts", Sport.FOOTBALL),
    "colts": ("Indianapolis Colts", Sport.FOOTBALL),
    "jacksonville jaguars": ("Jacksonville Jaguars", Sport.FOOTBALL),
    "jaguars": ("Jacksonville Jaguars", Sport.FOOTBALL),
    "kansas city chiefs": ("Kansas City Chiefs", Sport.FOOTBALL),
    "chiefs": ("Kansas City Chiefs", Sport.FOOTBALL),
    "las vegas raiders": ("Las Vegas Raiders", Sport.FOOTBALL),
    "oakland raiders": ("Oakland Raiders", Sport.FOOTBALL),
    "raiders": ("Las Vegas Raiders", Sport.FOOTBALL),
    "los angeles chargers": ("Los Angeles Chargers", Sport.FOOTBALL),
    "san diego chargers": ("San Diego Chargers", Sport.FOOTBALL),
    "chargers": ("Los Angeles Chargers", Sport.FOOTBALL),
    "los angeles rams": ("Los Angeles Rams", Sport.FOOTBALL),
    "st. louis rams": ("St. Louis Rams", Sport.FOOTBALL),
    "miami dolphins": ("Miami Dolphins", Sport.FOOTBALL),
    "dolphins": ("Miami Dolphins", Sport.FOOTBALL),
    "minnesota vikings": ("Minnesota Vikings", Sport.FOOTBALL),
    "vikings": ("Minnesota Vikings", Sport.FOOTBALL),
    "new england patriots": ("New England Patriots", Sport.FOOTBALL),
    "patriots": ("New England Patriots", Sport.FOOTBALL),
    "new orleans saints": ("New Orleans Saints", Sport.FOOTBALL),
    "saints": ("New Orleans Saints", Sport.FOOTBALL),
    "new york giants": ("New York Giants", Sport.FOOTBALL),
    "new york jets": ("New York Jets", Sport.FOOTBALL),
    "philadelphia eagles": ("Philadelphia Eagles", Sport.FOOTBALL),
    "eagles": ("Philadelphia Eagles", Sport.FOOTBALL),
    "pittsburgh steelers": ("Pittsburgh Steelers", Sport.FOOTBALL),
    "steelers": ("Pittsburgh Steelers", Sport.FOOTBALL),
    "san francisco 49ers": ("San Francisco 49ers", Sport.FOOTBALL),
    "49ers": ("San Francisco 49ers", Sport.FOOTBALL),
    "seattle seahawks": ("Seattle Seahawks", Sport.FOOTBALL),
    "seahawks": ("Seattle Seahawks", Sport.FOOTBALL),
    "tampa bay buccaneers": ("Tampa Bay Buccaneers", Sport.FOOTBALL),
    "buccaneers": ("Tampa Bay Buccaneers", Sport.FOOTBALL),
    "tennessee titans": ("Tennessee Titans", Sport.FOOTBALL),
    "titans": ("Tennessee Titans", Sport.FOOTBALL),
    "washington commanders": ("Washington Commanders", Sport.FOOTBALL),
    "washington football team": ("Washington Football Team", Sport.FOOTBALL),
    "washington redskins": ("Washington Redskins", Sport.FOOTBALL),
    "redskins": ("Washington Redskins", Sport.FOOTBALL),
    "commanders": ("Washington Commanders", Sport.FOOTBALL),
    "baltimore colts": ("Baltimore Colts", Sport.FOOTBALL),
    "phoenix cardinals": ("Phoenix Cardinals", Sport.FOOTBALL),
    "chicago cardinals": ("Chicago Cardinals", Sport.FOOTBALL),
    "los angeles raiders": ("Los Angeles Raiders", Sport.FOOTBALL),
    "boston patriots": ("Boston Patriots", Sport.FOOTBALL),
    "tennessee oilers": ("Tennessee Oilers", Sport.FOOTBALL),
    # NHL Hockey
    "anaheim ducks": ("Anaheim Ducks", Sport.HOCKEY),
    "arizona coyotes": ("Arizona Coyotes", Sport.HOCKEY),
    "phoenix coyotes": ("Phoenix Coyotes", Sport.HOCKEY),
    "coyotes": ("Arizona Coyotes", Sport.HOCKEY),
    "atlanta thrashers": ("Atlanta Thrashers", Sport.HOCKEY),
    "thrashers": ("Atlanta Thrashers", Sport.HOCKEY),
    "atlanta flames": ("Atlanta Flames", Sport.HOCKEY),
    "boston bruins": ("Boston Bruins", Sport.HOCKEY),
    "bruins": ("Boston Bruins", Sport.HOCKEY),
    "buffalo sabres": ("Buffalo Sabres", Sport.HOCKEY),
    "sabres": ("Buffalo Sabres", Sport.HOCKEY),
    "calgary flames": ("Calgary Flames", Sport.HOCKEY),
    "flames": ("Calgary Flames", Sport.HOCKEY),
    "carolina hurricanes": ("Carolina Hurricanes", Sport.HOCKEY),
    "hurricanes": ("Carolina Hurricanes", Sport.HOCKEY),
    "chicago blackhawks": ("Chicago Blackhawks", Sport.HOCKEY),
    "blackhawks": ("Chicago Blackhawks", Sport.HOCKEY),
    "colorado avalanche": ("Colorado Avalanche", Sport.HOCKEY),
    "avalanche": ("Colorado Avalanche", Sport.HOCKEY),
    "columbus blue jackets": ("Columbus Blue Jackets", Sport.HOCKEY),
    "blue jackets": ("Columbus Blue Jackets", Sport.HOCKEY),
    "dallas stars": ("Dallas Stars", Sport.HOCKEY),
    "detroit red wings": ("Detroit Red Wings", Sport.HOCKEY),
    "red wings": ("Detroit Red Wings", Sport.HOCKEY),
    "edmonton oilers": ("Edmonton Oilers", Sport.HOCKEY),
    "oilers": ("Edmonton Oilers", Sport.HOCKEY),
    "florida panthers": ("Florida Panthers", Sport.HOCKEY),
    "los angeles kings": ("Los Angeles Kings", Sport.HOCKEY),
    "minnesota wild": ("Minnesota Wild", Sport.HOCKEY),
    "montreal canadiens": ("Montreal Canadiens", Sport.HOCKEY),
    "canadiens": ("Montreal Canadiens", Sport.HOCKEY),
    "nashville predators": ("Nashville Predators", Sport.HOCKEY),
    "predators": ("Nashville Predators", Sport.HOCKEY),
    "new jersey devils": ("New Jersey Devils", Sport.HOCKEY),
    "devils": ("New Jersey Devils", Sport.HOCKEY),
    "new york islanders": ("New York Islanders", Sport.HOCKEY),
    "islanders": ("New York Islanders", Sport.HOCKEY),
    "new york rangers": ("New York Rangers", Sport.HOCKEY),
    "ottawa senators": ("Ottawa Senators", Sport.HOCKEY),
    "senators": ("Ottawa Senators", Sport.HOCKEY),
    "philadelphia flyers": ("Philadelphia Flyers", Sport.HOCKEY),
    "flyers": ("Philadelphia Flyers", Sport.HOCKEY),
    "pittsburgh penguins": ("Pittsburgh Penguins", Sport.HOCKEY),
    "penguins": ("Pittsburgh Penguins", Sport.HOCKEY),
    "san jose sharks": ("San Jose Sharks", Sport.HOCKEY),
    "sharks": ("San Jose Sharks", Sport.HOCKEY),
    "seattle kraken": ("Seattle Kraken", Sport.HOCKEY),
    "kraken": ("Seattle Kraken", Sport.HOCKEY),
    "st. louis blues": ("St. Louis Blues", Sport.HOCKEY),
    "tampa bay lightning": ("Tampa Bay Lightning", Sport.HOCKEY),
    "lightning": ("Tampa Bay Lightning", Sport.HOCKEY),
    "toronto maple leafs": ("Toronto Maple Leafs", Sport.HOCKEY),
    "maple leafs": ("Toronto Maple Leafs", Sport.HOCKEY),
    "vancouver canucks": ("Vancouver Canucks", Sport.HOCKEY),
    "canucks": ("Vancouver Canucks", Sport.HOCKEY),
    "vegas golden knights": ("Vegas Golden Knights", Sport.HOCKEY),
    "golden knights": ("Vegas Golden Knights", Sport.HOCKEY),
    "utah mammoth": ("Utah Mammoth", Sport.HOCKEY),
    "mammoth": ("Utah Mammoth", Sport.HOCKEY),
    "utah hockey club": ("Utah Hockey Club", Sport.HOCKEY),
    "utah hc": ("Utah Hockey Club", Sport.HOCKEY),
    "seattle metropolitans": ("Seattle Metropolitans", Sport.HOCKEY),
    "minnesota north stars": ("Minnesota North Stars", Sport.HOCKEY),
    "north stars": ("Minnesota North Stars", Sport.HOCKEY),
    "california golden seals": ("California Golden Seals", Sport.HOCKEY),
    "kansas city scouts": ("Kansas City Scouts", Sport.HOCKEY),
    "washington capitals": ("Washington Capitals", Sport.HOCKEY),
    "capitals": ("Washington Capitals", Sport.HOCKEY),
    "winnipeg jets": ("Winnipeg Jets", Sport.HOCKEY),
    "hartford whalers": ("Hartford Whalers", Sport.HOCKEY),
    "quebec nordiques": ("Quebec Nordiques", Sport.HOCKEY),
}

MAKERS = [
    "Topps", "Bowman", "Panini", "Upper Deck", "Fleer", "Donruss", "Score",
    "SkyBox", "O-Pee-Chee", "Leaf", "Pinnacle", "Pacific", "Parkhurst", "Pro Set",
]

SETS_TO_MAKER: dict[str, str] = {
    "Topps Chrome": "Topps",
    "Topps Heritage": "Topps",
    "Topps Update": "Topps",
    "Topps Series 1": "Topps",
    "Topps Series 2": "Topps",
    "Topps Finest": "Topps",
    "Topps Stadium Club": "Topps",
    "Stadium Club": "Topps",
    "Allen & Ginter": "Topps",
    "Gypsy Queen": "Topps",
    "Topps Archives": "Topps",
    "Topps Gallery": "Topps",
    "Bowman Chrome": "Bowman",
    "Bowman Draft": "Bowman",
    "Bowman Sterling": "Bowman",
    "Bowman Platinum": "Bowman",
    "Bowman's Best": "Bowman",
    "Prizm": "Panini",
    "Donruss Optic": "Panini",
    "Optic": "Panini",
    "Select": "Panini",
    "Mosaic": "Panini",
    "Contenders": "Panini",
    "Contenders Optic": "Panini",
    "Chronicles": "Panini",
    "National Treasures": "Panini",
    "Immaculate": "Panini",
    "Flawless": "Panini",
    "Obsidian": "Panini",
    "Spectra": "Panini",
    "Revolution": "Panini",
    "Phoenix": "Panini",
    "Illusions": "Panini",
    "NBA Hoops": "Panini",
    "Hoops": "Panini",
    "Donruss": "Panini",
    "Absolute": "Panini",
    "Certified": "Panini",
    "Prestige": "Panini",
    "Young Guns": "Upper Deck",
    "SP Authentic": "Upper Deck",
    "Upper Deck Series 1": "Upper Deck",
    "Upper Deck Series 2": "Upper Deck",
    "Artifacts": "Upper Deck",
    "Allure": "Upper Deck",
    "O-Pee-Chee Platinum": "Upper Deck",
    "Fleer Ultra": "Fleer",
    "Metal Universe": "Fleer",
    "Flair Showcase": "Fleer",
    "Rated Rookie": "Panini",
}

PARALLEL_KEYWORDS = [
    "Silver Prizm", "Red White Blue", "Cracked Ice", "Blue Velocity", "Pink Ice",
    "Green Prizm", "Holo", "Refractor", "Prism Refractor", "X-Fractor", "Sepia Refractor",
    "Pink Refractor", "Mojo Refractor", "Gold Refractor", "Pulsar", "Shimmer", "Scope",
    "Disco", "Fast Break", "Hyper", "Clear Cut", "Exclusives", "High Gloss", "Canvas",
    "1st Bowman", "Printing Plate",
]

PARALLEL_PRESETS_BY_MAKER = {
    "Panini": ["Base", "Silver Prizm", "Holo", "Red White Blue", "Green Prizm", "Blue /199", "Gold /10"],
    "Topps": ["Base", "Refractor", "Gold Refractor", "Prism Refractor", "Sepia Refractor", "Pink Refractor", "X-Fractor", "Gold /50"],
    "Bowman": ["Base", "Chrome", "Refractor", "Gold Refractor", "Mojo Refractor", "Purple /250", "Gold /50"],
    "Upper Deck": ["Base", "Young Guns", "Canvas", "Exclusives /100", "Clear Cut", "High Gloss /10"],
}

NON_NAME_WORDS = {
    "rookie", "rc", "card", "cards", "panini", "topps", "bowman", "upper", "deck", "fleer",
    "donruss", "prizm", "optic", "chrome", "select", "mosaic", "official", "licensed",
    "mlb", "mlbpa", "nba", "nbpa", "nfl", "nflpa", "nhl", "nhlpa", "tm", "inc", "llc",
    "printed", "usa", "america", "company", "corp", "copyright", "all", "rights", "reserved",
    "career", "totals", "season", "stats", "statistics", "born", "height", "weight", "bats",
    "throws", "drafted", "acquired", "college", "school", "high", "team", "year", "avg",
    "rbi", "era", "pts", "reb", "ast", "yds", "tds", "goals", "assists", "points", "games",
    "pitcher", "catcher", "outfield", "infield", "shortstop", "guard", "forward", "center",
    "quarterback", "receiver", "running", "back", "linebacker", "defenseman", "goalie",
    "wing", "left", "right", "first", "second", "third", "base", "certified", "autograph",
    "authentic", "memorabilia", "guaranteed", "congratulations", "received", "enclosed",
    "material", "event", "game", "used", "worn", "player", "trademark", "property",
    "series", "update", "heritage", "young", "guns", "rated", "debut", "stadium", "club",
    "ultra", "finest", "archives", "contenders", "chronicles", "hoops", "score", "leaf",
    "skybox", "national", "treasures", "immaculate", "flawless", "select", "spectra",
    "concourse", "premier", "level", "courtside", "silver", "gold", "refractor", "holo",
}

SPORT_EXTRA_KEYWORDS: dict[Sport, tuple[str, ...]] = {
    Sport.BASEBALL: ("mlb", "mlbpa", "baseball", "pitcher", "outfield", "infield", "shortstop", "batting", "rbi", "era", "bats:", "throws:"),
    Sport.BASKETBALL: ("nba", "nbpa", "basketball", "point guard", "shooting guard", "power forward", "rebounds", "assists", "3-pt", "fg%"),
    Sport.FOOTBALL: ("nfl", "nflpa", "football", "quarterback", "wide receiver", "running back", "tight end", "linebacker", "touchdown", "rushing", "passing yds"),
    Sport.HOCKEY: ("nhl", "nhlpa", "hockey", "young guns", "o-pee-chee", "defenseman", "left wing", "right wing", "goalie", "shoots:", "pim"),
}


def _match_team_and_sport(all_text: str) -> tuple[str, Sport]:
    lowered = all_text.lower()
    # Prefer longer exact team name matches first ("new york yankees" before "yankees")
    for key in sorted(TEAM_CATALOG.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            canonical_team, sport = TEAM_CATALOG[key]
            # Disambiguate St. Louis Cardinals (MLB vs historical 1960-1987 NFL franchise)
            if canonical_team == "St. Louis Cardinals":
                fb_hits = sum(1 for kw in SPORT_EXTRA_KEYWORDS[Sport.FOOTBALL] if kw in lowered)
                bb_hits = sum(1 for kw in SPORT_EXTRA_KEYWORDS[Sport.BASEBALL] if kw in lowered)
                if fb_hits > bb_hits:
                    return canonical_team, Sport.FOOTBALL
            return canonical_team, sport

    # Fallback sport keyword scoring
    scores = {
        sport: sum(1 for kw in kws if kw in lowered)
        for sport, kws in SPORT_EXTRA_KEYWORDS.items()
    }
    best_sport, best_score = max(scores.items(), key=lambda x: x[1])
    return "", (best_sport if best_score > 0 else Sport.UNKNOWN)


def extract_tcdb_glossary_markers(text: str) -> dict[str, Any]:
    """Parse standard TCDB & hobby checklist glossary markers.

    Recognizes: `RC`, `AU`, `MEM`, `SN<N>`, `UER`, `COR`, `VAR`, `SP`, `SSP`.
    """
    is_rookie = bool(re.search(r"\bRC\b", text, re.IGNORECASE))
    # Require uppercase AU (or explicit AU-tag) to avoid false matches in ordinary words
    is_auto = bool(re.search(r"(?<![A-Za-z])AU(?![A-Za-z])", text))
    is_relic = bool(re.search(r"(?<![A-Za-z])MEM(?![A-Za-z])", text, re.IGNORECASE))

    sn_match = re.search(r"\bSN\s*/?\s*(\d{1,4})\b", text, re.IGNORECASE)
    serial_from_sn = f"/{sn_match.group(1)}" if sn_match else None

    variation_tags: list[str] = []
    for tag in ("SSP", "UER", "COR", "VAR"):
        if re.search(rf"(?<![A-Za-z]){tag}(?![A-Za-z])", text):
            variation_tags.append(tag)
    # Match standalone SP while avoiding Upper Deck "SP Authentic" / "SP Game Used" / "SPx" / "SP Signature"
    if re.search(
        r"(?<![A-Za-z])SP(?![A-Za-z])(?!\s+(?:Authentic|Game|Signature|Rookie|Legendary|Retail|Prospects))",
        text,
    ):
        variation_tags.append("SP")

    return {
        "is_rookie": is_rookie,
        "is_auto": is_auto,
        "is_relic": is_relic,
        "serial_numbered": serial_from_sn,
        "variation_tags": variation_tags,
    }


def _match_maker_and_set(lines: list[str], joined: str) -> tuple[str, str]:
    # 1. Exact regex match on known sets (longest first)
    set_name = ""
    maker = ""
    for s_name in sorted(SETS_TO_MAKER.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(s_name)}\b", joined, re.IGNORECASE):
            set_name = s_name
            maker = SETS_TO_MAKER[s_name]
            break

    # 2. Exact match on makers
    if not maker:
        for m in MAKERS:
            if re.search(rf"\b{re.escape(m)}\b", joined, re.IGNORECASE):
                maker = m
                break

    # 3. RapidFuzz fuzzy rescue for foil-glare OCR typos (e.g. "T0PPS CHR0ME", "PANNl PRlZM")
    if not set_name:
        set_choices = list(SETS_TO_MAKER.keys())
        for line in lines:
            if len(line) < 4 or len(line) > 36:
                continue
            hit = process.extractOne(line, set_choices, scorer=fuzz.WRatio, score_cutoff=84)
            if hit:
                set_name = hit[0]
                if not maker:
                    maker = SETS_TO_MAKER[set_name]
                break

    if not maker:
        for line in lines:
            if len(line) < 4 or len(line) > 30:
                continue
            hit = process.extractOne(line, MAKERS, scorer=fuzz.WRatio, score_cutoff=85)
            if hit:
                maker = hit[0]
                break

    return maker, set_name


def _extract_year(tokens: list[SpatialOcrToken], plain_lines: list[str]) -> int | None:
    """Extract card release year while avoiding stat-table seasons and player birth years."""
    copyright_cues = ("©", "copyright", "(c)", "printed in", "panini america", "topps company", "upper deck", "fleer")
    bio_cues = ("born", "dob", "b.", "drafted", "acquired", "high school", "college")

    # Priority 1: Copyright / footer lines on card back (almost always exact print year)
    footer_lines = [t.text for t in tokens if t.zone == "footer"] + plain_lines
    for line in footer_lines:
        low = line.lower()
        if any(cue in low for cue in copyright_cues):
            years = [int(y) for y in re.findall(r"\b(19[4-9]\d|20[0-2]\d)\b", line) if 1948 <= int(y) <= 2026]
            if years:
                return max(years)

    # Priority 2: Explicit header year (e.g., "2018 TOPPS CHROME" or "2023-24 PRIZM")
    header_lines = [t.text for t in tokens if t.zone in ("header", "top_corner")] + plain_lines[:6]
    for line in header_lines:
        low = line.lower()
        if any(cue in low for cue in bio_cues):
            continue
        m = re.search(r"\b(19[4-9]\d|20[0-2]\d)(?:-\d{2})?\b", line)
        if m:
            yr = int(m.group(1))
            if 1948 <= yr <= 2026:
                return yr

    # Priority 3: All non-bio years -> take highest plausible card year (avoids rookie/birth year)
    candidates: list[int] = []
    for line in [t.text for t in tokens] + plain_lines:
        low = line.lower()
        if any(cue in low for cue in bio_cues):
            continue
        for y in re.findall(r"\b(19[4-9]\d|20[0-2]\d)\b", line):
            yr = int(y)
            if 1948 <= yr <= 2026:
                candidates.append(yr)
    return max(candidates) if candidates else None


def _extract_card_number(tokens: list[SpatialOcrToken], joined: str) -> str:
    """Extract card number from explicit markers (#150, No. 201) OR back top-corner spatial boxes."""
    # Priority 1: Explicit card-number prefixes ("#150", "No. 201", "Card 57", "US110", "RC-12")
    explicit = re.search(
        r"(?:#|no\.?\s*|card\s+)([A-Z]{0,4}-?\d{1,4}[A-Z]?)\b",
        joined,
        re.IGNORECASE,
    )
    if explicit:
        val = explicit.group(1).upper()
        # Exclude 4-digit years mistakenly prefixed
        if not (len(val) == 4 and val.isdigit() and 1948 <= int(val) <= 2026):
            return val

    # Priority 2: Alphanumeric prefix card codes common on Topps/Bowman/Panini backs (e.g. US110, BP-50, RC-12, BDC-88)
    alpha_code = re.search(r"\b((?:US|BP|BCP|BD|BDC|RC|YG|RA|PA|FA|SS|AS)-?\d{1,3}[A-Z]?)\b", joined)
    if alpha_code:
        return alpha_code.group(1).upper()

    # Priority 3: Standalone number in the Back Top-Left or Top-Right corner box!
    for tok in tokens:
        if tok.side == "back" and tok.zone == "top_corner":
            cleaned = tok.text.strip().lstrip("#").upper()
            if re.fullmatch(r"[A-Z]{0,3}-?\d{1,4}[A-Z]?", cleaned):
                if cleaned.isdigit() and len(cleaned) == 4 and 1948 <= int(cleaned) <= 2026:
                    continue
                return cleaned
    return ""


def _is_plausible_person_name(candidate: str, maker: str, set_name: str, team: str) -> bool:
    if any(ch.isdigit() for ch in candidate):
        return False
    cleaned = re.sub(r"[^A-Za-z\s\.\-']", " ", candidate).strip()
    words = [w for w in cleaned.split() if len(w) >= 2 or (len(w) == 2 and w.endswith("."))]
    if not (2 <= len(words) <= 4):
        return False
    # Reject strings containing isolated single non-initial letters (e.g. OCR noise)
    raw_words = cleaned.split()
    if any(len(w) == 1 and not w.endswith(".") for w in raw_words):
        return False
    low = cleaned.lower()
    if low in TEAM_CATALOG:
        return False
    if team and (low in team.lower() or fuzz.WRatio(low, team.lower()) >= 82):
        return False
    if maker and (maker.lower() in low or fuzz.WRatio(low, maker.lower()) >= 82):
        return False
    if set_name and (set_name.lower() in low or fuzz.WRatio(low, set_name.lower()) >= 78):
        return False
    word_set = {w.strip(".").lower() for w in words}
    if word_set & NON_NAME_WORDS:
        return False
    if all(w[0].islower() for w in words):
        return False
    return True


def _extract_player_name(
    tokens: list[SpatialOcrToken],
    plain_lines: list[str],
    maker: str,
    set_name: str,
    team: str,
) -> str:
    """Rank candidate player names using spatial font prominence + front/back consensus."""
    scored: dict[str, float] = {}

    def add_candidate(raw: str, weight: float) -> None:
        if any(ch.isdigit() for ch in raw):
            return
        cleaned = re.sub(r"[^A-Za-z\s\.\-']", " ", raw).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if not _is_plausible_person_name(cleaned, maker, set_name, team):
            return
        titled = " ".join(
            w.upper() if w.rstrip(".").upper() in ("JR", "SR", "II", "III", "IV") else w.title()
            for w in cleaned.split()
        )
        scored[titled] = scored.get(titled, 0.0) + weight

    for tok in tokens:
        # Large front text and back header lines carry highest player-name signal
        base_w = tok.confidence * 2.0
        if tok.side == "front":
            base_w += tok.height_norm * 18.0
            if tok.zone in ("header", "footer"):
                base_w += 1.2
        elif tok.side == "back" and tok.zone == "header":
            base_w += 3.0
        add_candidate(tok.text, base_w)

    # Also evaluate adjacent front tokens (first name stacked above last name!)
    front_tokens = [t for t in tokens if t.side == "front"]
    for i in range(len(front_tokens) - 1):
        t1, t2 = front_tokens[i], front_tokens[i + 1]
        if abs(t1.y_norm - t2.y_norm) < 0.08 and abs(t1.x_norm - t2.x_norm) < 0.25:
            if len(t1.text.split()) == 1 and len(t2.text.split()) == 1:
                combined = f"{t1.text} {t2.text}"
                add_candidate(combined, (t1.confidence + t2.confidence) + (t1.height_norm + t2.height_norm) * 10.0)

    # Plain OCR lines fallback (from on-device ML Kit)
    for idx, line in enumerate(plain_lines):
        add_candidate(line, max(0.5, 2.2 - idx * 0.12))

    if not scored:
        return ""
    return max(scored.items(), key=lambda kv: kv[1])[0]


def parse_sports_card_from_ocr(
    spatial_tokens: list[SpatialOcrToken],
    mlkit_ocr_text: str = "",
    slab_cert: str | None = None,
    catalog: PlayerCatalog | None = None,
) -> CardIdentity:
    """Combine PP-OCRv6 spatial tokens + ML Kit text + local Big-4 player catalog into CardIdentity."""
    plain_lines = [ln.strip() for ln in mlkit_ocr_text.splitlines() if ln.strip()]
    all_lines = [t.text for t in spatial_tokens] + plain_lines
    joined = " ".join(all_lines)

    team, sport = _match_team_and_sport(joined)
    maker, set_name = _match_maker_and_set(all_lines, joined)
    year = _extract_year(spatial_tokens, plain_lines)
    card_number = _extract_card_number(spatial_tokens, joined)
    player_name = _extract_player_name(spatial_tokens, plain_lines, maker, set_name, team)

    glossary = extract_tcdb_glossary_markers(joined)

    serial_match = re.search(r"\b(\d{1,4}\s*/\s*\d{1,4})\b", joined)
    serial_numbered = (
        serial_match.group(1).replace(" ", "")
        if serial_match
        else glossary["serial_numbered"]
    )

    is_rookie = bool(
        glossary["is_rookie"]
        or re.search(r"\b(rc|rookie|young\s+guns|rated\s+rookie|1st\s+bowman)\b", joined, re.IGNORECASE)
    )
    is_auto = bool(
        glossary["is_auto"]
        or re.search(r"\b(autograph|certified\s+autograph|auto)\b", joined, re.IGNORECASE)
    )
    is_relic = bool(
        glossary["is_relic"]
        or re.search(r"\b(patch|jersey|relic|memorabilia|game-?worn|game-?used)\b", joined, re.IGNORECASE)
    )

    # Local <5 ms SQLite Big-4 player/rookie catalog verification (graceful no-op if not synced)
    active_catalog = catalog if catalog is not None else get_default_player_catalog()
    catalog_rec = None
    if active_catalog.is_available():
        if player_name:
            catalog_rec = active_catalog.lookup_player(
                player_name,
                sport=sport,
                card_year=year,
                team=team,
            )
        if catalog_rec is None:
            # Rescue OCR digit-substitution typos (e.g. "SH0HE1 0HTAN1") or missed single-line names
            ocr_homoglyphs = str.maketrans({"0": "o", "1": "i", "5": "s"})
            for line in all_lines:
                cleaned_line = re.sub(r"[^A-Za-z0-9\s\.\-']", " ", line).strip()
                words = cleaned_line.split()
                if not (2 <= len(words) <= 4):
                    continue
                # Skip lines that are mostly numeric (stats/years/serials)
                if sum(ch.isdigit() for ch in cleaned_line) > sum(ch.isalpha() for ch in cleaned_line):
                    continue
                de_glitched = cleaned_line.translate(ocr_homoglyphs)
                if de_glitched.lower() in TEAM_CATALOG:
                    continue
                rec = active_catalog.lookup_player(
                    de_glitched,
                    sport=sport,
                    card_year=year,
                    team=team,
                    score_cutoff=86.0,
                )
                if rec is not None:
                    catalog_rec = rec
                    break

        if catalog_rec is not None:
            player_name = catalog_rec.full_name
            if sport == Sport.UNKNOWN and catalog_rec.sport != Sport.UNKNOWN:
                sport = catalog_rec.sport
            if not team and catalog_rec.team:
                team = catalog_rec.team
            if not is_rookie and active_catalog.verify_rookie(catalog_rec, year, set_name):
                is_rookie = True

    detected_parallel = "Base"
    for p_kw in PARALLEL_KEYWORDS:
        if re.search(rf"\b{re.escape(p_kw)}\b", joined, re.IGNORECASE):
            detected_parallel = p_kw
            break

    variation_tags: list[str] = glossary["variation_tags"]
    subset = ""
    if variation_tags:
        if detected_parallel == "Base":
            detected_parallel = variation_tags[0]
        subset = " ".join(variation_tags)

    candidates = list(PARALLEL_PRESETS_BY_MAKER.get(maker, ["Base", "Refractor / Silver", "Numbered Parallel"]))
    for tag in reversed(variation_tags):
        if tag not in candidates:
            candidates.insert(0, tag)
    if detected_parallel not in candidates:
        candidates.insert(0, detected_parallel)
    if serial_numbered:
        denom = serial_numbered.split("/")[-1]
        num_label = f"Numbered /{denom}"
        if num_label not in candidates:
            candidates.insert(1, num_label)

    confidence = 0.25
    if player_name:
        confidence += 0.22
    if year:
        confidence += 0.15
    if maker or set_name:
        confidence += 0.15
    if card_number:
        confidence += 0.15
    if team:
        confidence += 0.08
    if catalog_rec is not None:
        confidence += 0.04

    source = "ppocr_v6_spatial" if spatial_tokens else "offline_ocr_heuristic"
    return CardIdentity(
        player_name=player_name,
        sport=sport,
        team=team,
        year=year,
        maker=maker,
        set_name=set_name,
        subset=subset,
        card_number=card_number,
        parallel=detected_parallel,
        parallel_candidates=candidates,
        serial_numbered=serial_numbered,
        is_rookie=is_rookie,
        is_auto=is_auto,
        is_relic=is_relic,
        slab_cert=slab_cert,
        confidence=round(min(0.95, confidence), 2),
        source_provider=source,
        raw_ocr_text="\n".join(dict.fromkeys(all_lines))[:2000],
    )

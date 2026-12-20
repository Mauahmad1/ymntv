#!/usr/bin/env python3

from __future__ import annotations

import concurrent.futures
import json
import re
import sys
import time

from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"

USER_AGENT = "Mozilla/5.0 (compatible; BanglaIPTVMonitor/1.0)"


# ==================================================
# BANGLA CHANNEL FILTER
# ==================================================

KNOWN_BANGLA_NAMES = {
    "akash bangla", "amar bangla", "ananda tv",
    "ananda kolkata", "akhon kolkata", "aakash aath",
    "abp ananda", "calcutta news", "channel 10",
    "chitram tv", "dhoom music", "enter10 bangla",
    "ekushey tv", "etv bangla", "kolkata tv",
    "news18 bangla", "r plus", "r bangla",
    "rupashi bangla", "sangeet bangla", "sonar bangla",
    "star jalsha", "sun bangla", "zee bangla",
    "zee bangla cinema", "amar digital tv", "asian tv",
    "atn bangla", "bangla tv", "bangla vision",
    "banglavision", "bijoy tv", "boishakhi tv",
    "btv", "channel i", "channel 24", "channel 9",
    "deepto tv", "desh tv", "deshe bideshe",
    "ekattor tv", "gaan bangla", "independent tv",
    "jamuna tv", "maasranga", "maasranga tv",
    "my tv", "ntv", "rtv", "somoy tv",
    "t sports", "t-sports", "music bangla",
    "biswa bangla 24",
}

BANGLA_GROUP_WORDS = (
    "bangla",
    "bengali",
    "bangladesh",
    "west bengal",
    "kolkata",
)

BANGLA_LANGUAGE_VALUES = {
    "ben", "bn", "beng", "bengali", "bangla"
}


# ==================================================
# SPORTS CHANNEL FILTER
# ==================================================
#
# Any channel that looks like a sports channel is selected
# (even if it is not Bangla) and its group-title is rewritten
# to SPORTS_GROUP_NAME in both the M3U and the JSON output.

SPORTS_GROUP_NAME = "Sports"

SPORTS_GROUP_WORDS = ("sport",)

SPORTS_NAME_KEYWORDS = (
    "sports", "sport", "cricket", "football", "soccer",
    "futbol", "tennis", "golf", "wrestling", "wwe", "ufc",
    "boxing", "nba", "nfl", "nhl", "mlb", "f1", "formula 1",
    "motogp", "racing", "hockey", "rugby", "kabaddi",
    "willow", "bein", "espn", "eurosport", "dazn",
    "sky sports", "star sports", "ten sports", "sony ten",
    "supersport", "fox sports", "gazi tv", "t sports",
    "ptv sports", "a sports", "dd sports", "sony sports",
    "sports18", "sports 18", "ssc", "arryadia",
)


# ==================================================
# M3U CHANNEL ORDER
# ==================================================
#
# Final M3U order:
#
#   1. Bangladeshi channels   (in the order written below)
#   2. Indian Bangla channels (in the order written below)
#   3. Sports channels        (in the order written below)
#   4. Everything else        (original playlist order)
#
# Names are matched through canonical_key() (see CHANNEL ALIASES
# below), so "T Sports" and "T Sports HD" count as the same name.
# Add or remove names freely; the position in each list is the
# position in the output file.
#
# JSON output uses the same channel order.

BANGLADESHI_ORDER = [

    # ---- Entertainment / General ----
    "asian tv",
    "atn bangla",
    "bangla tv",
    "bijoy tv",
    "btv national",
    "channel 9",
    "channel 9 hd",
    "channel i",
    "channel s",
    "desh tv",
    "deshi tv",
    "doyel tv",
    "duronto tv",
    "drama 24",
    "g series drama",
    "global tv",
    "global tv hd",
    "g tv",
    "gtv hd",
    "independent tv",
    "ja tv",
    "jtv bangla",
    "jtv classic",
    "maasranga tv",
    "mohona tv",
    "me tv",
    "my tv",
    "my tv hd",
    "nan tv",
    "nexus tv",
    "ntv",
    "rtv",
    "sa tv",
    "srk",
    "srk tv",
    "time television",
    "thikana",
    "thikana tv",
    "vision 24",
    "amar digital tv",
    "ayna tv",
    "boishakhi tv",
    "rajdhani tv",
    "rana cable tv",
    "rana cables",
    "b prime bangla",
    "matribhumi tv",
    "probashi tv",
    "desh bangla tv",
    "ananda tv",
    "ananda tv hd",
    "movie bangla",
    "movie bangla tv",
    "travel xp bangla",

    # ---- Music ----
    "music bangla",
    "rana cable music",

    # ---- News ----
    "somoy tv",
    "somoy news",
    "ekattor tv",
    "jamuna tv",
    "channel 1",
    "dbc news",
    "ekhon tv",
    "jago news 24",
    "news 21 bangla",
    "news 21 bangla tv",
    "news 24",
    "banglar kontho 24",
    "deepto tv",
    "ekushey tv",
    "ekushey tv (480p)",

    # ---- Religious ----
    "deen tv bangla",
    "islamic tv",
    "madani channel bangla",
    "peace tv bangla",
    "islam channel bangla",
    "iqra bangla",
    "deen tv",

    # ---- Bangladeshi channels abroad ----
    "atv usa",
    "community tv",
    "cbn tv usa",
    "dtv usa",
    "tbn 24 usa",
    "nrb tv",
    "nrb hd tv",
    "ntv tv uk",
    "ntv europe",
    "atn bangla uk",
    "channel s uk",
    "channel europe",
    "shikor tv canada",
    "deshe bideshe",
]

INDIAN_BANGLA_ORDER = [

    # ---- Entertainment / General ----
    "star jalsha",
    "star jalsha hd",
    "zee bangla",
    "zee bangla hd",
    "colors bangla hd",
    "colors bangla cinema",
    "sun bangla hd",
    "sony aath",
    "sony aath hd",
    "enter 10 bangla",
    "enter10 bangla hd",
    "enterr10 bangla",
    "aakaash aath",
    "sananda",
    "sananda tv",
    "sananda bangladesh",
    "prime tv",
    "sristi tv",
    "mon bangla",
    "ruposhi bangla",
    "rongeen tv",
    "r plus gold",
    "khushboo bangla",
    "orange bangla tv",
    "nk tv bangla",
    "tara tv",
    "u bangla",
    "friends tv",
    "jankhar tv",
    "snb cinema",
    "zb cinema",
    "cine jomjomat",
    "salam bangla",
    "amar bangla digital",
    "balurghat tv",
    "bangla+ hd",
    "bhi channel",
    "dd bangla",
    "dd tripura",
    "akhon kolkata",
    "kolkata tv",

    # ---- Music ----
    "dhoom music",
    "dhoom music bangla",
    "sangeet bangla",
    "sonar bangla",
    "zb music",

    # ---- News ----
    "abp ananda",
    "news18 bangla",
    "zee 24 ghanta",
    "tv9 bangla",
    "republic bangla",
    "calcutta news",
    "r plus news",
    "high news",
    "ak bangla 24x7",
    "ktv bangla",
    "ananda barta",
    "onkar news",
    "rctv sangbad",
    "zillar barta",
]

SPORTS_ORDER = [
    "t sports hd",
    "t sports 7",
]

# Tier numbers (lower = earlier in the M3U file).
TIER_BANGLADESHI = 0
TIER_INDIAN_BANGLA = 1
TIER_SPORTS = 2
TIER_OTHER = 3


# ==================================================
# CHANNEL ALIASES  (same channel, different names)
# ==================================================
#
# Every name in one group is treated as ONE channel.
# Only one stream per channel is kept in the M3U: the fastest one.
#
# Quality tags (HD, FHD, UHD, SD, 4K, 480p, 720p, 1080p) and anything
# inside ( ) [ ] are ignored automatically, so you do NOT need to list
# "T Sports HD" next to "T Sports"; they already match.
# Use this list only for real spelling/name differences,
# for example GTV = Gazi TV.
#
# Add your own groups freely.

CHANNEL_ALIASES = [
    ["T Sports", "T-Sports", "TSports", "T Sports Bangladesh"],
    ["Gazi TV", "GTV", "G TV", "Gazi Television"],
    ["BTV", "BTV National", "BTV Bangladesh", "Bangladesh Television"],
    ["Maasranga TV", "Maasranga", "Masranga TV", "Masranga"],
    ["Somoy TV", "Somoy News", "Somoy"],
    ["Jamuna TV", "Jamuna"],
    ["Ekattor TV", "Ekattor"],
    ["Ekushey TV", "Ekushey Television"],
    ["Channel 9", "Channel Nine"],
    ["Channel i", "Channel I Bangladesh"],
    ["Channel 24", "Channel24"],
    ["NTV", "NTV Bangladesh", "NTV Bangla"],
    ["RTV", "RTV Bangladesh"],
    ["My TV", "MyTV"],
    ["Deepto TV", "Dipto TV", "Deepto Television"],
    ["Boishakhi TV", "Baishakhi TV"],
    ["Independent TV", "Independent Television"],
    ["Asian TV", "Asian Television"],
    ["News 24", "News24"],
    ["Rupashi Bangla", "Ruposhi Bangla"],
    ["Enter 10 Bangla", "Enter10 Bangla", "Enterr10 Bangla"],
    ["Sony Aath", "Aakash Aath", "Aakaash Aath", "Akash Aath"],
    ["Sananda", "Sananda TV"],
    ["Dhoom Music", "Dhoom Music Bangla"],
    ["ABP Ananda", "ABP Ananda News"],
    ["News18 Bangla", "News 18 Bangla"],
    ["Zee 24 Ghanta", "Zee 24 Ghanta Bangla"],
]


# ==================================================
# NAME NORMALIZATION
# ==================================================

BRACKET_RE = re.compile(r"[\(\[\{][^\)\]\}]*[\)\]\}]")

QUALITY_RE = re.compile(
    r"\b(?:hd|fhd|uhd|sd|4k|hevc|\d{3,4}p)\b"
)


def clean_name(name: str) -> str:
    """
    Case-insensitive comparison.
    Removes (...) / [...] parts and quality tags such as HD,
    punctuation is ignored and multiple spaces become one.

    "T Sports HD (5) (5)" -> "t sports"
    "Channel 9 HD"        -> "channel 9"
    """

    text = name.casefold()

    text = BRACKET_RE.sub(" ", text)

    text = QUALITY_RE.sub(" ", text)

    text = re.sub(r"[\W_]+", " ", text)

    return " ".join(text.split())


def _build_alias_map() -> dict[str, str]:

    table: dict[str, str] = {}

    for group in CHANNEL_ALIASES:

        canonical = clean_name(group[0])

        for alias in group:

            table[clean_name(alias)] = canonical

    return table


ALIAS_MAP = _build_alias_map()


def canonical_key(name: str) -> str:
    """
    One key per real channel.
    "T Sports", "T Sports HD", "T-Sports"     -> "t sports"
    "GTV", "G TV", "GTV HD", "Gazi TV"        -> "gazi tv"
    """

    key = clean_name(name)

    return ALIAS_MAP.get(key, key)


def _build_rank_table() -> dict[str, tuple[int, int]]:

    table: dict[str, tuple[int, int]] = {}

    for tier, names in (
        (TIER_BANGLADESHI, BANGLADESHI_ORDER),
        (TIER_INDIAN_BANGLA, INDIAN_BANGLA_ORDER),
        (TIER_SPORTS, SPORTS_ORDER),
    ):

        for position, name in enumerate(names):

            # If a channel is listed twice (or under two aliases),
            # the earliest tier/position wins.
            table.setdefault(
                canonical_key(name),
                (tier, position)
            )

    return table


RANK_TABLE = _build_rank_table()


# ==================================================
# PLAYLIST ENTRY
# ==================================================

@dataclass
class Entry:
    lines: list[str]
    info: str
    url: str
    source: str
    speed: float = float("inf")   # seconds; filled by the stream check

    @property
    def name(self) -> str:
        if "," in self.info:
            return self.info.rsplit(",", 1)[-1].strip()

        return ""

    def metadata(self, key: str) -> str:
        match = re.search(
            r'(?:^|\s)' + re.escape(key) + r'="([^"]*)"',
            self.info,
            re.I
        )

        return match.group(1).strip() if match else ""


def channel_key(entry: Entry) -> str:
    """
    Identity of the channel an entry belongs to.
    Nameless entries are never merged with each other.
    """

    key = canonical_key(entry.name)

    return key or f"unknown {entry.url}"


def m3u_rank(entry: Entry) -> tuple[int, int]:
    """
    Sort key for the output files: (tier, position inside tier).
    Python's sort is stable, so channels that share a rank
    (for example everything in "other") keep their original order.
    """

    key = channel_key(entry)

    # Exact (canonical) name match.
    if key in RANK_TABLE:
        return RANK_TABLE[key]

    # Any other channel in a sports group goes after the named sports
    # channels, but still before "other".
    group = entry.metadata("group-title").casefold()

    if "sport" in group:
        return (TIER_SPORTS, len(SPORTS_ORDER))

    return (TIER_OTHER, 0)


# ==================================================
# FETCH PLAYLIST
# ==================================================

def fetch_text(url: str, timeout: int) -> str:

    req = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*"
        }
    )

    with urlopen(req, timeout=timeout) as response:

        data = response.read(15 * 1024 * 1024)

        charset = response.headers.get_content_charset() or "utf-8"

        return data.decode(charset, errors="replace")


# ==================================================
# PARSE M3U
# ==================================================

def parse_playlist(text: str, source: str) -> list[Entry]:

    lines = [
        line.strip()
        for line in text.replace("\ufeff", "").splitlines()
    ]

    entries = []

    current = []
    info = ""

    for line in lines:

        if not line:
            continue

        if line.startswith("#EXTINF:"):

            current = [line]
            info = line

        elif current:

            if line.startswith("#"):

                current.append(line)

            else:

                current.append(line)

                entries.append(
                    Entry(
                        current[:],
                        info,
                        line,
                        source
                    )
                )

                current = []
                info = ""

    return entries


# ==================================================
# BANGLA FILTER
# ==================================================

def is_bangla(entry: Entry) -> bool:

    name = entry.name.casefold()

    group = entry.metadata("group-title").casefold()

    language = entry.metadata("tvg-language").casefold()

    country = entry.metadata("tvg-country").casefold()

    tvg_id = entry.metadata("tvg-id").casefold()

    if language in BANGLA_LANGUAGE_VALUES:
        return True

    if any(word in group for word in BANGLA_GROUP_WORDS):
        return True

    if country == "bd" and (
        not language or language in BANGLA_LANGUAGE_VALUES
    ):
        return True

    searchable = re.sub(
        r"[^a-z0-9]+",
        " ",
        f"{name} {tvg_id}".casefold()
    ).strip()

    return any(
        known in searchable
        for known in KNOWN_BANGLA_NAMES
    )


# ==================================================
# SPORTS FILTER
# ==================================================

def is_sports(entry: Entry) -> bool:

    group = entry.metadata("group-title").casefold()

    if any(word in group for word in SPORTS_GROUP_WORDS):
        return True

    # Padded with spaces so keywords match whole words only
    # (for example "f1" will not match inside "wf1x").
    searchable = " " + re.sub(
        r"[^a-z0-9]+",
        " ",
        f"{entry.name} {entry.metadata('tvg-id')}".casefold()
    ).strip() + " "

    return any(
        f" {keyword} " in searchable
        for keyword in SPORTS_NAME_KEYWORDS
    )


def set_group(entry: Entry, group: str) -> None:
    """
    Rewrites (or adds) group-title in the #EXTINF line,
    so the M3U and JSON both show the channel inside `group`.
    """

    pattern = re.compile(r'(group-title=")[^"]*(")', re.I)

    def fix(line: str) -> str:

        if pattern.search(line):
            return pattern.sub(
                lambda m: m.group(1) + group + m.group(2),
                line
            )

        return re.sub(
            r'^(#EXTINF:-?[\d.]+)',
            lambda m: f'{m.group(1)} group-title="{group}"',
            line,
            count=1
        )

    entry.lines[0] = fix(entry.lines[0])
    entry.info = fix(entry.info)


# ==================================================
# STREAM HEADERS
# ==================================================

def headers_for(entry: Entry) -> dict[str, str]:

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*"
    }

    for line in entry.lines:

        low = line.casefold()

        if low.startswith("#extvlcopt:http-referrer="):

            headers["Referer"] = line.split("=", 1)[1].strip()

        elif low.startswith("#extvlcopt:http-origin="):

            headers["Origin"] = line.split("=", 1)[1].strip()

        elif low.startswith("#extvlcopt:http-user-agent="):

            headers["User-Agent"] = line.split("=", 1)[1].strip()

    return headers


# ==================================================
# READ URL
# ==================================================

def read_url(
    url: str,
    headers: dict[str, str],
    timeout: int,
    limit: int = 512 * 1024
):

    req = Request(url, headers=headers)

    with urlopen(req, timeout=timeout) as response:

        data = response.read(limit)

        return response.geturl(), data


# ==================================================
# HLS CHECK
# ==================================================

def probe_hls(
    url: str,
    headers: dict[str, str],
    timeout: int,
    depth: int = 0
) -> bool:

    final_url, data = read_url(
        url,
        headers,
        timeout
    )

    sample = data.decode(
        "utf-8",
        errors="replace"
    ).lstrip("\ufeff \r\n")

    if sample.startswith("#EXTM3U"):

        lines = [
            x.strip()
            for x in sample.splitlines()
            if x.strip()
        ]

        # Master playlist: follow first variant.

        target = None

        for index, line in enumerate(lines[:-1]):

            if line.startswith("#EXT-X-STREAM-INF:"):

                target = lines[index + 1]
                break

        if target and depth < 2:

            return probe_hls(
                urljoin(final_url, target),
                headers,
                timeout,
                depth + 1
            )

        # Media playlist: verify an actual segment.

        segment = next(
            (
                x for x in lines
                if not x.startswith("#")
                and not x.lower().startswith("data:")
            ),
            None
        )

        if not segment:
            return False

        _, segment_data = read_url(
            urljoin(final_url, segment),
            headers,
            timeout,
            64 * 1024
        )

        return len(segment_data) > 0

    return len(data) > 0


# ==================================================
# CHECK ONE STREAM  (also measures response time)
# ==================================================

def check_entry(
    entry: Entry,
    timeout: int,
    retries: int
) -> tuple[bool, str, float]:
    """
    Returns (is_live, error_text, seconds).
    `seconds` is how long the successful check took
    (playlist + first segment for HLS). Lower = faster server.
    """

    headers = headers_for(entry)

    last_error = ""

    for attempt in range(retries):

        started = time.monotonic()

        try:

            path = urlsplit(entry.url).path.casefold()

            if ".m3u8" in path or path.endswith(".m3u"):

                ok = probe_hls(
                    entry.url,
                    headers,
                    timeout
                )

            else:

                _, data = read_url(
                    entry.url,
                    headers,
                    timeout,
                    64 * 1024
                )

                ok = len(data) > 0

            if ok:
                return True, "", time.monotonic() - started

            last_error = "empty or invalid stream response"

        except (
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            ValueError
        ) as exc:

            last_error = str(exc)

        if attempt + 1 < retries:
            time.sleep(1)

    return False, last_error, float("inf")


# ==================================================
# PICK ONE SERVER PER CHANNEL (FASTEST)
# ==================================================

def pick_fastest(live: list[Entry]) -> dict[str, Entry]:
    """
    channel key -> fastest live entry of that channel.
    Keys keep the order in which channels first appeared.
    """

    best: dict[str, Entry] = {}

    for entry in live:

        key = channel_key(entry)

        current = best.get(key)

        if current is None or entry.speed < current.speed:
            best[key] = entry

    return best


# ==================================================
# BUILD JSON  (keeps all live servers, fastest first)
# ==================================================

def build_json_playlist(live: list[Entry]) -> dict:

    grouped: dict[str, list[Entry]] = {}

    for entry in live:

        grouped.setdefault(channel_key(entry), []).append(entry)

    built = []

    for key, items in grouped.items():

        # Fastest server first (stable for equal speeds).
        items = sorted(items, key=lambda e: e.speed)

        fastest = items[0]

        channel = {
            "name": fastest.name.strip() or "Unknown Channel",
            "logo": "",
            "group": "",
            "tvg_id": "",
            "servers": {}
        }

        for item in items:

            # Fill missing metadata from another source.

            if not channel["logo"]:
                channel["logo"] = item.metadata("tvg-logo")

            if not channel["group"]:
                channel["group"] = item.metadata("group-title")

            if not channel["tvg_id"]:
                channel["tvg_id"] = item.metadata("tvg-id")

            # Keep every unique live server.

            if item.url not in channel["servers"].values():

                server_key = f"server {len(channel['servers']) + 1}"

                channel["servers"][server_key] = item.url

        built.append((m3u_rank(fastest), channel))

    # Same order as the M3U: Bangladeshi -> Indian Bangla -> Sports -> others.
    # Stable sort keeps original order inside the same rank.

    built.sort(key=lambda pair: pair[0])

    return {
        "channels": [channel for _, channel in built]
    }


# ==================================================
# BUILD M3U  (one channel = one entry = fastest server)
# ==================================================

def build_m3u(live: list[Entry]) -> list[Entry]:

    # Order: Bangladeshi -> Indian Bangla -> Sports -> everything else.
    # Stable sort keeps the original order for unranked channels.

    return sorted(
        pick_fastest(live).values(),
        key=m3u_rank
    )


def write_m3u(path: Path, entries: list[Entry]) -> None:

    output_lines = ["#EXTM3U"]

    for entry in entries:

        output_lines.extend(entry.lines)

    path.write_text(
        "\n".join(output_lines) + "\n",
        encoding="utf-8"
    )


# ==================================================
# MAIN
# ==================================================

def main() -> int:

    config = json.loads(
        CONFIG_PATH.read_text(encoding="utf-8")
    )

    sources = config["sources"]

    timeout = int(
        config.get("request_timeout_seconds", 12)
    )

    retries = max(
        1,
        int(config.get("check_retries", 2))
    )

    workers = max(
        1,
        int(config.get("max_workers", 20))
    )

    all_entries: list[Entry] = []

    # ----------------------------------------------
    # FETCH ALL SOURCES
    # ----------------------------------------------

    for source in sources:

        try:

            found = parse_playlist(
                fetch_text(source, timeout),
                source
            )

            selected = []

            for entry in found:

                if is_sports(entry):
                    set_group(entry, SPORTS_GROUP_NAME)
                    selected.append(entry)

                elif is_bangla(entry):
                    selected.append(entry)

            all_entries.extend(selected)

            print(
                f"Fetched {len(found)} entries; "
                f"selected {len(selected)}: {source}"
            )

        except Exception as exc:

            print(
                f"WARNING: Could not fetch source {source}: {exc}",
                file=sys.stderr
            )

    if not all_entries:

        print(
            "ERROR: No Bangla/Sports entries found; "
            "refusing to overwrite output.",
            file=sys.stderr
        )

        return 1

    # ----------------------------------------------
    # REMOVE DUPLICATE URLS
    # ----------------------------------------------

    unique_urls = {}

    for entry in all_entries:

        unique_urls.setdefault(
            entry.url.strip(),
            entry
        )

    entries = list(unique_urls.values())

    # ----------------------------------------------
    # CHECK ALL STREAMS (and measure speed)
    # ----------------------------------------------

    live_urls = set()

    dead = 0

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=workers
    ) as pool:

        futures = {
            pool.submit(
                check_entry,
                entry,
                timeout,
                retries
            ): entry
            for entry in entries
        }

        for future in concurrent.futures.as_completed(futures):

            entry = futures[future]

            try:

                ok, reason, elapsed = future.result()

            except Exception as exc:

                ok, reason, elapsed = False, str(exc), float("inf")

            if ok:

                entry.speed = elapsed

                live_urls.add(entry.url)

                print(
                    f"LIVE | {elapsed:5.2f}s | {entry.name} | {entry.url}"
                )

            else:

                dead += 1

                print(
                    f"DEAD | {entry.name} | {reason}"
                )

    # ----------------------------------------------
    # KEEP LIVE ENTRIES
    # ----------------------------------------------

    live = [
        entry for entry in entries
        if entry.url in live_urls
    ]

    # ----------------------------------------------
    # M3U: ONE CHANNEL = ONE ENTRY (FASTEST), CUSTOM ORDER
    # ----------------------------------------------

    m3u_entries = build_m3u(live)

    output_path = ROOT / config.get(
        "output",
        "live-bangla.m3u"
    )

    write_m3u(output_path, m3u_entries)

    # ----------------------------------------------
    # ONLINE M3U: ONLY https:// STREAMS (FASTEST https PER CHANNEL)
    # ----------------------------------------------

    https_live = [
        entry for entry in live
        if entry.url.lower().startswith("https://")
    ]

    online_entries = build_m3u(https_live)

    online_path = ROOT / config.get(
        "online_output",
        "online-playlist.m3u"
    )

    write_m3u(online_path, online_entries)

    # ----------------------------------------------
    # JSON: ALL LIVE SERVERS (FASTEST FIRST), SAME CHANNEL ORDER AS M3U
    # ----------------------------------------------

    json_data = build_json_playlist(live)

    json_output_path = ROOT / config.get(
        "json_output",
        "playlist.json"
    )

    json_output_path.write_text(
        json.dumps(
            json_data,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    # ----------------------------------------------
    # SUMMARY
    # ----------------------------------------------

    tier_counts = [0, 0, 0, 0]

    for entry in m3u_entries:
        tier_counts[m3u_rank(entry)[0]] += 1

    print("\n========== SUMMARY ==========")

    print(f"Sources: {len(sources)}")
    print(f"Bangla/Sports candidates: {len(all_entries)}")
    print(f"Unique URLs checked: {len(entries)}")
    print(f"Live URLs: {len(live)}")
    print(f"Dead URLs: {dead}")

    print(f"M3U unique channels: {len(m3u_entries)}")
    print(f"  Bangladeshi:   {tier_counts[TIER_BANGLADESHI]}")
    print(f"  Indian Bangla: {tier_counts[TIER_INDIAN_BANGLA]}")
    print(f"  Sports:        {tier_counts[TIER_SPORTS]}")
    print(f"  Other:         {tier_counts[TIER_OTHER]}")
    print(f"Online (https) channels: {len(online_entries)}")
    print(f"JSON channels: {len(json_data['channels'])}")

    print(f"M3U Output: {output_path}")
    print(f"Online M3U Output: {online_path}")
    print(f"JSON Output: {json_output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

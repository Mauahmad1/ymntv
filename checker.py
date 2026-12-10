
#!/usr/bin/env python3
"""Build live-only Bengali IPTV playlists in M3U and JSON formats.

Only Bengali/Bangla channels are selected. Each stream is attempted up to two
times; a stream is kept if either attempt succeeds.
"""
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

KNOWN_BANGLA_NAMES = {
    "akash bangla", "amar bangla", "ananda tv", "ananda kolkata",
    "akhon kolkata", "aakash aath", "abp ananda", "calcutta news",
    "channel 10", "chitram tv", "dhoom music", "enter10 bangla",
    "ekushey tv", "etv bangla", "kolkata tv", "news18 bangla",
    "r plus", "r bangla", "rupashi bangla", "sangeet bangla",
    "sonar bangla", "star jalsha", "sun bangla", "zee bangla",
    "zee bangla cinema", "amar digital tv", "asian tv", "atn bangla",
    "bangla tv", "bangla vision", "banglavision", "bijoy tv",
    "boishakhi tv", "btv", "channel i", "channel 24", "channel 9",
    "deepto tv", "desh tv", "deshe bideshe", "ekattor tv",
    "gaan bangla", "independent tv", "jamuna tv", "maasranga",
    "maasranga tv", "my tv", "ntv", "rtv", "somoy tv", "t sports",
    "t-sports", "music bangla", "biswa bangla 24",
}

BANGLA_GROUP_WORDS = (
    "bangla", "bengali", "bangladesh", "west bengal", "kolkata"
)

BANGLA_LANGUAGE_VALUES = {"ben", "bn", "beng", "bengali", "bangla"}


@dataclass
class Entry:
    lines: list[str]
    info: str
    url: str
    source: str

    @property
    def name(self) -> str:
        return self.info.rsplit(",", 1)[-1].strip() if "," in self.info else ""

    def metadata(self, key: str) -> str:
        match = re.search(
            r'(?:^|\s)' + re.escape(key) + r'="([^"]*)"',
            self.info,
            re.I
        )
        return match.group(1).strip() if match else ""


def fetch_text(url: str, timeout: int) -> str:
    req = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"}
    )
    with urlopen(req, timeout=timeout) as response:
        data = response.read(15 * 1024 * 1024)
        charset = response.headers.get_content_charset() or "utf-8"
        return data.decode(charset, errors="replace")


def parse_playlist(text: str, source: str) -> list[Entry]:
    lines = [
        line.strip()
        for line in text.replace("\ufeff", "").splitlines()
    ]

    entries: list[Entry] = []
    current: list[str] = []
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
                    Entry(current[:], info, line, source)
                )
                current = []
                info = ""

    return entries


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


def probe_hls(
    url: str,
    headers: dict[str, str],
    timeout: int,
    depth: int = 0
) -> bool:

    final_url, data = read_url(url, headers, timeout)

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

        # Master playlist: follow the first variant.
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

        # Media playlist: verify at least one actual media segment.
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


def check_entry(
    entry: Entry,
    timeout: int,
    retries: int
) -> tuple[bool, str]:

    headers = headers_for(entry)
    last_error = ""

    for attempt in range(retries):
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
                return True, ""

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

    return False, last_error


def build_json_playlist(live: list[Entry]) -> dict:
    """Group live streams by channel name and assign server numbers."""

    channels = {}
    channel_order = []

    for entry in live:
        name = entry.name.strip()

        if not name:
            name = "Unknown Channel"

        # Case-insensitive grouping.
        normalized_name = " ".join(name.casefold().split())

        if normalized_name not in channels:
            channels[normalized_name] = {
                "name": name,
                "logo": entry.metadata("tvg-logo"),
                "group": entry.metadata("group-title"),
                "tvg_id": entry.metadata("tvg-id"),
                "servers": {}
            }
            channel_order.append(normalized_name)

        channel = channels[normalized_name]

        # Fill missing metadata if another source has it.
        if not channel["logo"]:
            channel["logo"] = entry.metadata("tvg-logo")

        if not channel["group"]:
            channel["group"] = entry.metadata("group-title")

        if not channel["tvg_id"]:
            channel["tvg_id"] = entry.metadata("tvg-id")

        # Avoid duplicate URLs within the same channel.
        if entry.url not in channel["servers"].values():
            server_number = len(channel["servers"]) + 1
            server_key = f"server {server_number}"
            channel["servers"][server_key] = entry.url

    return {
        "channels": [
            channels[channel_name]
            for channel_name in channel_order
        ]
    }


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

    for source in sources:
        try:
            found = parse_playlist(
                fetch_text(source, timeout),
                source
            )

            selected = [
                entry for entry in found
                if is_bangla(entry)
            ]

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
            "ERROR: No Bangla entries found; refusing to overwrite output.",
            file=sys.stderr
        )
        return 1

    # Deduplicate exact stream URLs, preserving first source metadata.
    unique: dict[str, Entry] = {}

    for entry in all_entries:
        unique.setdefault(entry.url.strip(), entry)

    entries = list(unique.values())

    live_urls: set[str] = set()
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
                ok, reason = future.result()
            except Exception as exc:
                ok, reason = False, str(exc)

            if ok:
                live_urls.add(entry.url)
                print(
                    f"LIVE | {entry.name} | {entry.url}"
                )
            else:
                dead += 1
                print(
                    f"DEAD | {entry.name} | {reason}"
                )

    live = [
        entry for entry in entries
        if entry.url in live_urls
    ]

    # ------------------------------------------
    # 1. Build the existing M3U playlist.
    # ------------------------------------------

    output_lines = ["#EXTM3U"]

    for entry in live:
        output_lines.extend(entry.lines)

    output_path = ROOT / config.get(
        "output",
        "live-bangla.m3u"
    )

    output_path.write_text(
        "\n".join(output_lines) + "\n",
        encoding="utf-8"
    )

    # ------------------------------------------
    # 2. Build the additional JSON playlist.
    # ------------------------------------------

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

    # ------------------------------------------
    # Summary
    # ------------------------------------------

    print("\n========== SUMMARY ==========")
    print(f"Sources: {len(sources)}")
    print(f"Bangla candidates: {len(all_entries)}")
    print(f"Unique streams checked: {len(entries)}")
    print(f"Live: {len(live)}")
    print(f"Dead: {dead}")
    print(f"M3U Output: {output_path}")
    print(f"JSON Output: {json_output_path}")
    print(f"JSON Channels: {len(json_data['channels'])}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

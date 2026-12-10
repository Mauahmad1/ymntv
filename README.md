# Bangla IPTV Monitor

Builds `live-bangla.m3u` from the four public M3U sources in `config.json`.

## Features
- Selects Bengali-language channels using playlist metadata, Bangla group names, and a fallback channel-name list.
- Checks each unique stream up to **2 attempts**; a stream is retained if either attempt succeeds.
- For HLS, checks the playlist and at least one media segment; follows a master-playlist variant.
- Preserves original `#EXTINF` and VLC option lines.
- Removes duplicate stream URLs.
- Runs every 30 minutes through GitHub Actions and supports manual runs.

## Output URL
After the first successful workflow run:

`https://raw.githubusercontent.com/Mauahmad1/ymntv/main/live-bangla.m3u`

## Setup
1. Upload these project files to the repository, preserving folder paths.
2. Open **Settings → Actions → General**.
3. Under Workflow permissions, select **Read and write permissions**.
4. Open **Actions → Update Bangla IPTV Playlist → Run workflow** for the first run.

Edit `config.json` to change sources, retry count, timeout, or concurrency.

## Notes
- GitHub's 30-minute schedule is approximate and can start late.
- A stream may work in an IPTV app but fail from GitHub's runner due to geo-blocking, expiring tokens, or required headers.
- The checker uses the `#EXTVLCOPT` referrer/origin/user-agent values when present.
- This project checks third-party stream URLs; it does not host channel content.

[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Podcasts

Follow shows and listen to episodes the Mac way: Up Next, chapters, speed, sleep timer and downloads.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Podcasts**).

![Podcasts](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/podcasts-inicio.webp)

## What it does

- Home with Up Next cards in the artwork colour; New to discover by category; Shows, Saved, Downloaded and Latest Episodes
- Show page with artwork, description, Follow and the episode list with date, duration, progress ring and download button
- Player bar with −15 s/+30 s, speed from 0.5× to 3×, sleep timer, chapters and the Up Next queue
- Follow by URL (RSS or Atom), public iTunes search with no account, OPML import and export
- Refreshes on open and every hour with conditional GET; remembers each episode's position and marks it played at 95%
- Downloads with "keep the latest N"; removed files go to the Trash. Media keys and Control Center

## Shortcuts

| Shortcut | What it does |
|---|---|
| Space | play or pause |
| ⌘→ / ⌘← | skip forward 30 s / back 15 s |
| ⇧⌘→ / ⇧⌘← | next / previous chapter |
| ⌥⌘→ / ⌥⌘← | faster / slower |
| ⌘R | refresh shows |
| ⌘F | search |
| ⇧⌘N | follow a show by URL |
| ⌘L | go to the current episode |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.


# TEKKEN 8 ranked card (Wavu Wank)

Available on Steam Deck and PC Big Picture for TEKKEN 8 (Steam AppID 1778820).
This optional public replay integration is separate from local save readers.

1. In TEKKEN 8, open your own player profile / player information and find your
   **Tekken ID**, displayed as `XXXX-XXXX-XXXX`. Use your own ID, not your Steam ID
   or player name. Letter case matters.
2. In Continue? on Deck, open settings while viewing TEKKEN 8. On PC, open
   **Settings → Connections → TEKKEN 8 (Wavu)**.
3. Enter the ID and select **Save**, then enable **TEKKEN 8 ranked card (Wavu Wank)**.
   You can disable the toggle or clear and save the ID at any time.
4. Open the game card or select **Refresh ranked card**. A slow first request
   completes in the background; the card updates on its next poll.

The card shows the most-played character from the profile's character game counts,
Wavu Glicko-2 rating and deviation for that character, and recent ranked wins / total
recorded matches (up to 50 rows on the returned profile page). Rank and Tekken Power
come from the latest matching ranked replay in one 700-second API window ending
at the profile's last recorded replay. These are recorded values, not a live game
state. A character's rank can differ from another character's rank.

Missing fields remain absent. If Wavu's layout cannot be parsed, Continue? shows
the last successful cached result with a localized stale-data note, or no Wavu
card. There is no claim that the replay sample covers every match or disconnect.
Existing save/community cards take priority.

The integration is **off by default** (`tekken_wavu_enabled: false`, `tekken_id: ""`).
It never contacts Wavu until both an explicit boolean opt-in and a valid 12-character
ASCII alphanumeric ID are present. Spaces and hyphens are removed; other punctuation,
Unicode and URLs are rejected. SFW mode also suppresses the integration if you
manually hide TEKKEN 8.

Only `https://wank.wavu.wiki` is allowed. At most two sequential requests are made
per refresh, with 12-second socket timeouts and bounded compressed/decompressed
response sizes. All redirects are rejected. No accounts, API keys, cookies, Steam
identifiers, handles or saves are sent. The service necessarily receives your
Tekken ID and network IP address. Ordinary refreshes, including unsuccessful ones,
back off for 30 minutes; manual refreshes have a minimum 60-second interval.
Revoking consent prevents subsequent requests; a request already sent can finish.

The entered ID stays in local settings. Parsed statistics are cached by that ID in
`tekken_wavu_cache.json` in Continue?'s data directory, using an atomic write. Raw
HTML, replay bodies, player handles and opponent identities are never stored.
Disabling stops network access and hides the Wavu card; clearing the input removes
the ID from settings. To erase older local cache entries, remove that cache file
while Continue? is stopped. Neither file is included in tester reports.

All four fact icons are original geometric white silhouettes, generated offline
with `python tools/generate_tekken_icons.py` (256×256 RGBA, 4× supersampling).
No Bandai Namco rank or character artwork is included or fetched.

Protocol reference: [Wavu API documentation](https://wank.wavu.wiki/api).
Statistics limitations: [Wavu's explanation](https://wank.wavu.wiki/about).
No live player profile is needed for the offline test suite.

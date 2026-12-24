# Cyberpunk 2077 (`1091500`)

## Where the saves are
`%USERPROFILE%/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/`, the same folder inside Proton. Next to the save itself (`sav.dat`, never
opened) every slot has `metadata.9.json`, the small description the game reads for its own list of saves. The card shows the slot that was
written last. The picture of the spot (`screenshot.png`) lies there too, and Continue? can put it behind the card.

## What the card shows
**Where you stopped:** the district or the place inside it ("Viktor's Clinic"), the job you track and its objective, in the words of the
game: "Little China", "Gig: Bloodsport", "Go to the Tyger Claws' dojo."

**Facts:** level, Street Cred, the main job when you track another one, V's lifepath.

**Completed jobs:** gigs out of 72 (81 with Phantom Liberty), assaults in progress out of 114, reported crimes out of 26, suspected
organized crime out of 17, cyberpsychos out of 17.
**Districts:** what the achievements "Complete all gigs and NCPD Scanner Hustles in ..." count: Watson out of 59, Westbrook 30, City Center
17, Heywood 31, Santo Domingo 40, Pacifica 13, Badlands 36, and the gigs of Dogtown out of 8.
**Attributes:** Body, Reflexes, Technical Ability, Intelligence, Cool.

## Files
- `tables.py` takes the names and the lines of all objectives out of the installed game, in seven languages, and follows its quest graphs
  to learn which district a job counts for. It stops when a district has another number of jobs than its achievement asks for.
  `tools/red_engine.py` reads the archives; it needs the module `ooz` (`pip install pyooz`), the plugin does not.
- `proof.md` says which stages back every field, `SOURCE.md` where they come from.

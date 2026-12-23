# DEATH STRANDING DIRECTOR'S CUT (`death_stranding_dc`)

- **Steam AppID:** `1850570`
- **Public runtime module:** `plugin/py_modules/ddsaves/death_stranding_dc.py`
- **Save path:**
  - Windows: `%LOCALAPPDATA%\KojimaProductions\DeathStrandingDC\<account>\<slot>\checkpoint.dat`
  - Steam Deck / Linux Proton: `compatdata/1850570/pfx/drive_c/users/steamuser/AppData/Local/KojimaProductions/DeathStrandingDC/<account>/<slot>/checkpoint.dat`

Reads only the unencrypted 24-byte size header and UTF-8 URL-encoded `[Slot]` INI section of `checkpoint.dat` (facility, title of the delivery and current task for the main lines; order number, its status and play time as facts). Never decrypts the payload or reads account identifiers.

## Verification

```bash
python -I tools/run_game_tests.py death_stranding_dc
python tools/gate/check_cards.py --allow-missing-stages death_stranding_dc
```

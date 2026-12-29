# Sifu save discovery

Local Steam appcache appinfo for AppID 2138710, UFS save rules.
The `WinAppDataLocal` rule selects `*.sav` below the account folder.
A second rule lists `Sifu/Saved/SaveGames/development/<steamid>/`.
Automatic discovery uses the regular tree. The inspector limits matches
to the four filenames listed in `tables.py`.

- Windows `%LOCALAPPDATA%/Sifu/Saved/SaveGames/<steamid>/`
- Proton / Linux `steamapps/compatdata/2138710/pfx/drive_c/users/steamuser/AppData/Local/Sifu/Saved/SaveGames/<steamid>/`

Proton paths follow the Windows rule inside the prefix returned by
`ddsaves._common.proton_user`. No live Deck verification was performed.
All sample measurements came from private local copies. No external
saves, game assets or player identifiers are included.

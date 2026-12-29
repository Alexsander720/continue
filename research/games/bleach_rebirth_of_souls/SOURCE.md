# BLEACH Rebirth of Souls save discovery

Local Steam appcache appinfo for AppID 1689620, UFS save rules.
The `WinAppDataRoaming` rule selects `*.bin` below the account folder.
The inspector accepts only the observed `savedata.bin` basename.

- Windows `%APPDATA%/BLEACH Rebirth of Souls/Savedata/<steamid>/`
- Proton / Linux `steamapps/compatdata/1689620/pfx/drive_c/users/steamuser/AppData/Roaming/BLEACH Rebirth of Souls/Savedata/<steamid>/`

Proton paths follow the Windows rule inside the prefix returned by
`ddsaves._common.proton_user`. No live Deck verification was performed.
All sample measurements came from private local copies. No external
saves, game assets or player identifiers are included.

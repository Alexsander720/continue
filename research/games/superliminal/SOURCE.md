# Superliminal save discovery

Local Steam appcache appinfo for AppID 1049410, UFS save rules.
The Windows root is `WinAppDataLocalLow`. The Linux root override is
`LinuxXdgConfigHome` with a `unity3d/` prefix. All five basenames were
observed in the Windows Clouds directory.

- Windows `%USERPROFILE%/AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds/`
- Proton / Linux `steamapps/compatdata/1049410/pfx/drive_c/users/steamuser/AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds/`
- Native Linux `$XDG_CONFIG_HOME/unity3d/PillowCastle/SuperliminalSteam/Clouds/` with the usual `~/.config` fallback

Proton paths follow the Windows rule inside the prefix returned by
`ddsaves._common.proton_user`. No live Deck verification was performed.
All sample measurements came from private local copies. No external
saves, game assets or player identifiers are included.

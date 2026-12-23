# Carry your card settings between PC and Deck

**English** · [Українська](profile-sync.uk.md) · [Русский](profile-sync.ru.md)

If you hid a field or changed the order on one device, you do not have to do it again on the other. There is no cloud account: the settings go through a file or straight over your home Wi-Fi.

Look for **Card settings: PC ↔ Deck**. On the Deck it is in the Continue panel of the Quick Access menu, on the PC in Continue? settings under **Library**.

## Over Wi-Fi

1. On the first device choose **Share over Wi-Fi**. It shows an address and a six-digit PIN and waits for three minutes.
2. On the second device choose **Receive over Wi-Fi**, then **Find on Wi-Fi** or type the address. Enter the PIN and press **Connect**.
3. Look at what was found and press **Merge**. The first device stops sharing by itself.

## Through a file

1. **Save to a file** puts `continue-profile-<date>.json` on the Desktop, or into Downloads.
2. Copy the file into the same place on the other device.
3. **Take from a file** shows what it found, **Merge** applies it.

If both devices have settings for the same game, a field hidden on either one stays hidden, and the received order goes first.

## What is inside

Card settings for each game: hidden fields and sections, and the order. Notes written in earlier versions travel along. Saves, Steam IDs, paths, keys and media are never included. How the Wi-Fi exchange is protected is described in [SECURITY.md](SECURITY.md).

## Command line

```text
python pc/sync_profile.py export --out profile.json
python pc/sync_profile.py import profile.json --dry-run
python pc/sync_profile.py lan-share
python pc/sync_profile.py lan-receive <IP:port> <PIN>
```

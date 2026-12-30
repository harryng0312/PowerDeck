# Moving from the original PowerDeck to the `_EX` build

For machines that have `fewtarius`'s PowerDeck installed through Decky Loader.

## Before you start

- Get the three files `PowerDeck_<version>_EX.zip`, `migrate.sh` and `check.sh` from the
  [Releases](https://github.com/harryng0312/PowerDeck/releases) page. To build
  them yourself, see [BUILD.md](BUILD.md).
- Put all three in the same folder on the handheld, for example `~/Downloads`.
- A sudo password must be set on the machine (run `passwd` if you have not set
  one).

## Steps

1. Switch to **Desktop Mode** and open Konsole.
2. Check that the machine can control TDP (the script only reads, it changes
   nothing):

   ```bash
   cd ~/Downloads
   sudo bash check.sh PowerDeck_*_EX.zip
   ```

   Fix every `FAIL` line before going on. See
   [Machine requirements](#machine-requirements).
3. Run the install script:

   ```bash
   sudo bash migrate.sh PowerDeck_*_EX.zip --reset-tdp
   ```

4. **Reboot** (`sudo reboot`). This step is required.
5. Go to Gaming Mode, open PowerDeck in the Decky menu and check it as described
   in [Verify](#verify).

### Should you use `--reset-tdp`?

The original plugin saves a TDP value into your profiles even if you never moved
the slider. The `_EX` build treats any saved value as your own choice.

| How you run it | Result |
| --- | --- |
| With `--reset-tdp` | TDP is cleared in every profile. Plugged in you get 2/3 of the BIOS value up to 54 W (plus a quarter of the rest), on battery 2/3 of that. |
| Without it | Old TDP values are kept. A profile that already has a TDP does not get these rules. |

Other profile settings (EPP, governor, fan, GPU) are kept either way.

## Machine requirements

| `check.sh` checks | If it fails |
| --- | --- |
| Secure Boot is off | Turn it off in the BIOS. The plugin does not use `ryzenadj` while Secure Boot is on. |
| `ryzenadj` can read the chip | On Bazzite: `sudo rpm-ostree kargs --append-if-missing=iomem=relaxed`, then `sudo reboot`. |
| Handheld Daemon is not running | Only a warning. Turn off its TDP control so the two do not overwrite each other. |

## What the script does

1. Checks the zip file. If anything is missing from it, the script stops without
   touching the machine.
2. Stops Decky (`plugin_loader`).
3. Backs up the old plugin and its settings to
   `~/powerdeck-backup-<date-time>/`.
4. Replaces the `~/homebrew/plugins/PowerDeck` folder.
5. With `--reset-tdp`: sets the TDP in your profiles back to automatic.

Decky stays stopped until you reboot. The reason: the chip is still holding the
power limits the old plugin wrote, and the new one would mistake them for the
BIOS values.

## Verify

- The TDP slider reads `(auto)` if you used `--reset-tdp`.
- The TDP section has the **Custom PPT** toggle and the **TDP Min / Max** slider.
- The per-game profile toggle is set the way you want. Very old versions stored
  this toggle elsewhere, so you may have to turn it on or off again.
- Unplug the charger and plug it back in: the TDP should change on its own.

To see the power limits on the chip:

```bash
sudo ~/homebrew/plugins/PowerDeck/RyzenAdj/build/ryzenadj -i
```

## Going back to the original

The script prints the path of the backup folder when it runs.

```bash
sudo bash migrate.sh --restore ~/powerdeck-backup-<date-time>
sudo reboot
```

This restores both the plugin and its settings. Changes you made after moving to
the `_EX` build are lost.

## Notes

- **Updates:** the update button in the plugin downloads from
  `harryng0312/PowerDeck`, not from the original project.
- **Do not run `install.sh`:** it downloads the original plugin and overwrites
  the `_EX` build.
- **Installing without the script:** turn on Developer Mode in Decky, choose
  *Developer → Install Plugin from ZIP File*, then reboot. This way makes no
  backup and does not clear old TDP values.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Decky Loader not found` | Run with `sudo` from the account that has Decky installed, or give the path: `sudo HOMEBREW=/home/deck/homebrew bash migrate.sh ...` |
| The script stopped partway and Decky does not show up | `sudo systemctl start plugin_loader` |
| No TDP slider | Read the log: `sudo journalctl -u plugin_loader \| grep PowerDeck`. Secure Boot blocks `ryzenadj`. |

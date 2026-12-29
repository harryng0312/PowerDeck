# Building `PowerDeck_ppt_fan.zip`

A single command, `./package.sh`, works on both Mac and Bazzite. The result is
`out/PowerDeck_ppt_fan.zip`.

## On Bazzite

Bazzite already ships `git`, `python3` and Podman, so there is nothing else to
install. If the machine has no Node.js, the script builds the frontend in a
container.

Open Konsole in Desktop Mode:

```bash
cd ~
git clone --branch my-powerdeck --recurse-submodules \
    https://github.com/harryng0312/PowerDeck.git
cd PowerDeck
./package.sh
```

**Do not use `sudo`** for `package.sh`. The first run takes longer because it has
to download the images. When it finishes, the last line is
`OK: out/PowerDeck_ppt_fan.zip`.

Then install it on the same machine:

```bash
sudo bash check.sh out/PowerDeck_ppt_fan.zip
sudo bash migrate.sh out/PowerDeck_ppt_fan.zip --reset-tdp
sudo reboot
```

If the `_ppt` build is already installed, leave out `--reset-tdp` to keep your
settings.

### Updating later

```bash
cd ~/PowerDeck
git pull
./package.sh
sudo bash migrate.sh out/PowerDeck_ppt_fan.zip
sudo reboot
```

## On a Mac (Apple Silicon)

Docker Desktop must be running. M-series chips are ARM while the handheld is
x86_64, so the script forces the containers to run as x86_64
(`--platform linux/amd64`) and Docker emulates it.

```bash
./package.sh
file out/ryzenadj-build/ryzenadj    # must show "x86-64"
```

Copy the files to the handheld:

```bash
scp out/PowerDeck_ppt_fan.zip migrate.sh check.sh USER@IP:~/Downloads/
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Podman or Docker is required` | Install one of the two. On a Mac, open Docker Desktop. |
| `Cannot connect to the Docker daemon` | Docker Desktop is not running. |
| `exec format error` | The machine cannot run x86_64 containers. On a Mac, update Docker Desktop. |
| `RyzenAdj` is empty, or a `cmake` error | Run `git submodule update --init --force RyzenAdj`, then build again. |
| You want to build from scratch | `rm -rf out dist node_modules`, then `./package.sh`. |

To move from the original PowerDeck to this build, see [MIGRATE.md](MIGRATE.md).

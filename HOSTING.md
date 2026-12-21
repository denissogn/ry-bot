# Keeping the bot online

The bot is only online while its program is running. These are your options, from
simplest to most dependable.

| Where | Cost | Online |
| --- | --- | --- |
| Your own computer, with a launcher | Free | While it's awake |
| A spare computer or Raspberry Pi at home | Free after buying it | All day, if your internet is |
| A small Linux server (VPS) | A few pounds a month, depending on the provider | All day |
| An app hosting service | Varies | All day, if it has a **persistent disk** |

The bot is small. The cheapest server with 512 MB of memory should be plenty.

Only ever run one copy. Two copies with the same token answer everything twice. Stop
the one on your computer before starting one on a server.

If you run it for other people, read [PRIVACY.md](PRIVACY.md) too.

## On your Mac

Double-click **Start Bot.command**.

- **The first time**, macOS may refuse to open it. Open **System Settings > Privacy &
  Security**, scroll down and choose **Open Anyway**.
- **"You don't have permission"** means the file lost its permission to run. In a
  terminal in this folder: `chmod +x "Start Bot.command" start.sh`
- **To stop**, press Ctrl+C in its window.
- **To restart**, stop it and double-click it again. Do this after changing any file.

It stops the Mac going to sleep by itself, but closing the lid still puts it to sleep.

## On Windows

Double-click **Start Bot.bat**. Press Ctrl+C in its window to stop it, and answer **Y** if Windows asks
to terminate the batch job. To keep the bot online, set the computer not to sleep in
**Settings > System > Power**.

## On a Linux server or Raspberry Pi

To try it out, run `./start.sh`. The steps below keep it running all the time.

These steps are for Ubuntu, Debian and Raspberry Pi OS. You need Python 3.10 or newer.

**1. Prepare the server**

```
sudo apt update && sudo apt install -y python3-venv unzip fonts-noto-cjk
sudo adduser --system --group --home /opt/ry-bot rybot
```

The bot gets its own account, so it can't touch anything else on the server. The fonts
let collages show Japanese, Chinese and Korean titles.

**2. Copy the project over**, from your Mac. Leave out `.env` and `.venv`:

```
rsync -av --exclude '.venv*' --exclude .env --exclude '__pycache__' ./ you@your-server:ry-bot/
```

Then on the server:

```
sudo cp -r ~/ry-bot/. /opt/ry-bot/
sudo -u rybot python3 -m venv /opt/ry-bot/.venv
sudo chown -R rybot:rybot /opt/ry-bot
sudo -u rybot /opt/ry-bot/.venv/bin/python -m pip install -r /opt/ry-bot/requirements.txt
```

**3. Add your settings**

```
sudo -u rybot cp /opt/ry-bot/.env.example /opt/ry-bot/.env
sudo -u rybot nano /opt/ry-bot/.env
sudo chmod 600 /opt/ry-bot/.env
```

`chmod 600` means only the bot's account can read your token.

**4. Start it automatically.** Create the file with
`sudo nano /etc/systemd/system/ry-bot.service` and paste:

```
[Unit]
Description=ry Discord bot
After=network-online.target
Wants=network-online.target

[Service]
User=rybot
WorkingDirectory=/opt/ry-bot
ExecStart=/opt/ry-bot/.venv/bin/python main.py
Restart=on-failure
RestartSec=15
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/opt/ry-bot/data

[Install]
WantedBy=multi-user.target
```

Then:

```
sudo systemctl daemon-reload
sudo systemctl enable --now ry-bot
```

It now starts with the server and restarts itself after a crash.

| To | Run |
| --- | --- |
| See if it's running | `systemctl status ry-bot` |
| Watch its messages | `journalctl -u ry-bot -f` |
| Restart it | `sudo systemctl restart ry-bot` |
| Stop it | `sudo systemctl stop ry-bot` |

## On an app hosting service

1. **Check for a persistent disk or volume.** Many services wipe their files at every
   restart, which would erase wishlists and history. If there isn't one, choose another.
2. Set the start command to `python main.py`. It's a background worker, not a website, so
   it doesn't need a port.
3. Add your settings in the service's **environment variables** or **secrets** page, using
   the names from `.env.example`. You don't need a `.env` file there, and shouldn't upload one.
4. Set `DATABASE_PATH` to a file on the persistent disk, such as `/data/ry.db`.
5. Run exactly one copy (one "instance" or "replica").

## Keeping your token safe

- Keep it only in `.env` or the hosting service's secrets page. Never in code, chat,
  screenshots or Git.
- If it leaks, use **Developer Portal > Bot > Reset Token**. The old one stops working at once.
- Turn on two-factor authentication for your Discord account, since it controls the bot.

## Your data

Everything saved is in one file: `data/ry.db`, or wherever `DATABASE_PATH` points. It
holds wishlists, listening history, checked RYM links, battles and settings.

**Back it up** at any time, even while the bot is running:

```
python scripts/backup.py
```

Copies go in `data/backups/`, and the newest 14 are kept. A copy on the same machine won't
help if the machine fails, so now and then save one somewhere else.

**Back it up every night on a server.** Run `sudo crontab -u rybot -e` and add:

```
15 4 * * * cd /opt/ry-bot && .venv/bin/python scripts/backup.py
```

**Restore a copy:**

1. Stop the bot.
2. In `data/`, move `ry.db`, `ry.db-wal` and `ry.db-shm` somewhere safe. The last two may not exist.
3. Copy your backup into `data/` and name it `ry.db`.
4. Start the bot.

**Move to another computer:** stop the bot, make a backup, and restore it on the new one.

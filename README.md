# selfbot-panel

Telegram selfbot management panel and SaaS billing stack.

Repository: [CiaNetIR/selfbot-panel](https://github.com/CiaNetIR/selfbot-panel)

Current code build: `2026-12-28-v2.24.0` (`cianet/core.py` `BUILD_VERSION`).

This README describes the code that is actually in this repository. Older badges and certification blocks referred to earlier snapshots and a different repository name.

## What the code implements

- Multi-account Telethon selfbot runtimes (`cianet/bots/self.py`)
- SaaS management bot with OWNER / ADMIN / RESELLER / USER roles (`cianet/bots/saas.py`)
- Optional helper bot
- Web admin panel (bcrypt password) and user panel (activated license + active subscription)
- SQLite databases: `saas.db`, `bot_data.db`, `panel_sessions.db`
- Wallet credit, debit, and pay-from-wallet. There is no user cash-out flow.
- Payments: wallet, card receipt, Zarinpal, Zibal, TRC20 USDT
- Subscriptions, hourly expiry, wallet auto-renew
- Reseller tools, referral rewards, affiliate commission records on paid orders
- Encrypted backups (CNB2) and a git updater
- Existing selfbot features, including dice commands, tabchi, and broadcast, are unchanged in this release

## Architecture

```
main.py
  cianet/core.py          database, billing, runtime manager, panel IPC
  cianet/bots/            SaaSBot, SelfBot, AdminBot, HelperBot, reporter
web_panel.py              FastAPI admin + user panel (separate process by default)
cianet_updater.py         git update with pre-update encrypted DB backup
auto_backup_loop.py       scheduled encrypted ZIP backups
```

Default install runs the bot and the panel as two systemd services. Live chat APIs talk to the bot over a Unix socket.

## Requirements

- Python 3.10+
- Ubuntu 22.04+ recommended
- Telegram API credentials and a bot token

## Install

Review the installer before running it as root.

```bash
curl -fsSL -o /tmp/cianet_quick_install.sh https://raw.githubusercontent.com/CiaNetIR/selfbot-panel/main/quick_install.sh
less /tmp/cianet_quick_install.sh
sudo bash /tmp/cianet_quick_install.sh
```

Manual path:

```bash
git clone https://github.com/CiaNetIR/selfbot-panel.git /opt/cianet
cd /opt/cianet
sudo bash install_service.sh
sudo bash install_panel.sh
```

`install.sh` now writes a bcrypt panel hash and preserves an existing `/etc/selfbot.env`.

### Panel login

- `PANEL_ADMIN_USER` / `PANEL_ADMIN_PASS_HASH` remain the OWNER web login. Existing deployments keep working with that password.
- Optional `PANEL_STAFF_USER` / `PANEL_STAFF_PASS_HASH` create an ADMIN web login. ADMIN cannot apply updates, roll back, rotate API credentials, or delete accounts.
- Optional `PANEL_ADMIN_TELEGRAM_ID` is recorded as the wallet actor. If unset, `OWNER_ID` is used.
- User panel login requires an activated license **and** an active, unexpired subscription. License codes are not stored in `localStorage`.

## Update

Prefer the in-app updater. It writes an encrypted database backup before `git reset --hard` and aborts if that backup fails.

Do not run a bare `git reset --hard` on a production host.

## Backups

Set `CIANET_BACKUP_PASS`. Decrypt with:

```bash
python3 tools/decrypt_backup.py backups/auto-YYYY-MM-DD_HHMMSS.zip
```

## Tests

```bash
SELFBOT_DATA_DIR=/tmp/cianet-test CIANET_AUTO_BACKUP=0 python3 -m unittest discover -s tests -v
```

GitHub Actions runs the same suite on push and pull request.

## Environment notes

- `CIANET_AUTO_UPDATE=1` enables the 6-hour updater loop. It is off unless set.
- `CIANET_EMBED_PANEL=0` is the default for split bot/panel services.
- Payment callbacks are public GET endpoints. Amounts are taken from the order row, and a repeated callback for the same gateway reference does not credit the wallet again.

## License

MIT. See `LICENSE`.

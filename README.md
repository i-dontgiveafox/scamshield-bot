# ScamShield

Discord bot that stops coordinated scam-image spam from compromised accounts — the
"Mr. Beast crypto casino" / "Kai Cenat giveaway" attack pattern where a real account
joins a server, sits dormant, then sprays the same scam image into every channel
with `@everyone`.

Existing bots don't catch this:
- Discord AutoMod can't see across channels and can't read images.
- Anti-raid bots (Wick, Beemo) catch coordinated *joins*, not coordinated post-attacks
  from already-trusted members.

ScamShield does. It tracks per-user activity across channels in a rolling 30s window,
fingerprints every image with a perceptual hash against a database of known scam
images, and OCRs image text to catch the long tail.

## Status

Phase 1 (core detector + monetization plumbing) — in development.

## Quick start (local)

```bash
git clone <repo>
cd dISCORD_bOT
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac
pip install -e ".[dev]"
copy .env.example .env          # Windows
# cp .env.example .env          # Linux/Mac
# fill in DISCORD_BOT_TOKEN, DISCORD_APPLICATION_ID, OWNER_USER_ID
alembic upgrade head
scamshield                      # or: python -m bot.main
```

## Required Discord intents

Enable on your bot's developer portal page (Bot tab → Privileged Gateway Intents):
- Server Members Intent
- Message Content Intent

## Slash commands (Phase 1)

| Command | Permission | What it does |
|---|---|---|
| `/scamshield action <choice>` | Manage Server | Pick punishment: `timeout`, `quarantine`, `kick`, `ban`, `alert-only` |
| `/scamshield alerts <#channel>` | Manage Server | Where mod alerts go |
| `/scamshield allow <@user>` | Manage Server | Whitelist a user (e.g. trusted bots) |
| `/scamshield deny <@user>` | Manage Server | Remove from allowlist |
| `/scamshield status` | Manage Server | Show current config |
| `/scamshield premium` | anyone | Upsell to Premium tier |

## How the detector works (Phase 1)

A trigger fires when a single user posts in **3+ distinct channels within 30 seconds**
AND at least one of those messages contains either `@everyone`/`@here` OR an image
attachment. On trigger the configured action runs, recent messages are deleted, and
a mod-channel alert is posted with evidence.

Tunable in later phases via dashboard.

## License

MIT — see `LICENSE`.

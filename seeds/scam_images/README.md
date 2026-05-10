# Seed scam images

Drop image files (PNG / JPG / WEBP / GIF) into this folder. They are hashed
and added to the **global** scam-image hash database the first time the bot
starts with an empty `scam_image_hash` table.

Source ideas:
- Reddit threads documenting attacks (r/discordapp posts about Mr. Beast / Kai Cenat)
- KnowBe4 / phishing-image archives
- Screenshots from your own server's incidents

Filenames become the human-readable `label` for the hash. Use descriptive
names like `mrbeast-casino-v1.png`, `kai-cenat-giveaway.png`.

This folder is **safe to commit to git** — perceptual hashes are derived
from the imagery and aren't reversible into a useful tracking signal.
However, the images themselves may contain branding/likenesses — keep that
in mind when including them in a public repo.

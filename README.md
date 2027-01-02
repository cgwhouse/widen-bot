# WidenBot

A simple, self-hosted music bot for Discord.

**Under construction:** WidenBot is being rewritten in Python. It plays songs from
YouTube, with a basic queue.

## Development setup

You need:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs the right
  Python version and all Python dependencies for you
- [ffmpeg](https://ffmpeg.org/download.html), which processes the audio
- [Docker](https://docs.docker.com/engine/install/), which runs the helper described under
  [YouTube](#youtube)

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create
   an application. On the **Installation** page, set **Install Link** to **None**.
2. On the **Bot** page, turn off **Public Bot** so that only you can add it to servers.
   Leave the privileged intents off. Reset the token and copy it.
3. On the **OAuth2** page, generate a URL with the `bot` and `applications.commands`
   scopes, and these bot permissions: View Channels, Send Messages, Connect, Speak.
   Open the URL to add the bot to your server.
4. Copy the example settings file, then paste your token into `.env`:

   ```bash
   cp .env.example .env
   ```

5. Start the [YouTube helper](#youtube) and the bot:

   ```bash
   docker compose up -d pot-provider
   uv run --env-file .env widenbot
   ```

Type `/ping` in your server to check that it responds. Join a voice channel and type `/play`
with a YouTube link or search words, or `/leave` to stop. Press Ctrl+C to stop the bot.

## Running in Docker

This runs the bot and the YouTube helper together. You need Docker and a `.env` file from
the steps above, but not uv or ffmpeg.

```bash
docker compose up -d --build   # start, or update after changing the code
docker compose logs -f bot     # watch the logs
docker compose down            # stop
```

Don't run the bot in Docker and with `uv run` at the same time, or both will answer.

## YouTube

YouTube tries to block bots, so WidenBot uses a small helper that generates the "PO tokens"
YouTube expects. Start it with:

```bash
docker compose up -d pot-provider
```

To test YouTube access without Discord:

```bash
uv run python -m widenbot.youtube "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
```

Add `-v` to see what `yt-dlp` is doing.

### If it stops working

YouTube changes often, and `yt-dlp` usually catches up quickly. Update it first:

```bash
uv lock --upgrade-package yt-dlp
```

If YouTube asks you to "confirm you're not a bot", you can use cookies from a YouTube
account. **YouTube may ban that account, so use a throwaway one.**

1. Export the cookies by following
   [yt-dlp's instructions](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies).
2. Save the file outside this repository. Anyone who has it can use the account.
3. Set `YOUTUBE_COOKIES_FILE` in `.env` to its full path. `yt-dlp` updates the file, so it
   must be writable. This doesn't work in Docker yet.

## Code checks

Set up the Git hooks once after cloning. They format, lint, type check and test your code,
and look for secrets, each time you commit:

```bash
uv run prek install
```

To run the same checks yourself:

```bash
uv run prek run --all-files
```

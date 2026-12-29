# WidenBot

A simple, self-hosted music bot for Discord.

**Under construction:** WidenBot is being rewritten in Python and can't play music yet.

## Development setup

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs
the right Python version and all dependencies for you.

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

5. Start the bot:

   ```bash
   uv run --env-file .env widenbot
   ```

Type `/ping` in your server to check that it responds. Press Ctrl+C to stop the bot.

## Code checks

```bash
uv run ruff check
uv run ruff format
uv run ty check
```

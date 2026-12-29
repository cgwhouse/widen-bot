import os
import sys

import discord

from widenbot.bot import WidenBot


def main() -> None:
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        sys.exit("DISCORD_TOKEN is not set. See the README for setup instructions.")

    try:
        # root_logger=True shows our own log messages as well as discord.py's
        WidenBot().run(token, root_logger=True)
    except discord.LoginFailure:
        sys.exit("Discord rejected DISCORD_TOKEN. Check the value in your .env file.")


if __name__ == "__main__":
    main()

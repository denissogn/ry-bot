"""Problems the bot knows how to explain. The message is shown to the user."""

import discord


class RyError(Exception):
    """Base class. Raise with a friendly message, from anywhere in a command."""

    title = "That didn't work"


class InvalidInput(RyError):
    title = "Check that command"


class UnknownCommand(RyError):
    title = "Command not found"


class NotFound(RyError):
    title = "Nothing found"


class NotAllowed(RyError):
    title = "Not allowed"


class Private(RyError):
    title = "That's private"


class ServiceError(RyError):
    """A music data service failed, timed out, refused or is limiting requests."""

    title = "Music service unavailable"

    def __init__(self, service: str = "The music data service") -> None:
        super().__init__(f"{service} isn't responding right now. Please try again in a minute.")


class NotListening(RyError):
    title = "No Spotify activity"

    def __init__(self, member: discord.abc.User, is_self: bool) -> None:
        name = discord.utils.escape_markdown(member.display_name)
        if member.bot:
            text = f"**{name}** is a bot, so there's nothing playing."
        elif is_self:
            # Discord doesn't tell bots WHY there is no activity, so cover each reason.
            text = (
                "I can't see anything playing on your Spotify.\n\n"
                "If music is playing, check that:\n"
                "- Spotify is linked in Discord under **Settings > Connections**\n"
                "- **Display Spotify as your status** is on\n"
                "- Activity sharing is on for this server, and you aren't set to Invisible"
            )
        else:
            text = (
                f"**{name}** isn't showing any Spotify activity. "
                "They may not be listening, or may not be sharing it."
            )
        super().__init__(text)

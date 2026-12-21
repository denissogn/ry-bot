"""The buttons of the album cover quiz."""

from typing import Any, Awaitable, Callable, Optional, Sequence

import discord

from bot.services.catalog import Album
from bot.ui.views import BaseView, whisper
from bot.utils.text import shorten


class AnswerButton(discord.ui.Button["QuizView"]):
    def __init__(self, album: Album) -> None:
        super().__init__(
            label=shorten(f"{album.artist} - {album.title}", 80), style=discord.ButtonStyle.secondary
        )
        self.album = album

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.guess(interaction, self)


class QuizView(BaseView):
    """Everyone gets one guess. The first correct guess ends the round.

    Only the person who started the round can skip it.
    """

    def __init__(self, owner_id: int, answer: Album, options: Sequence[Album]) -> None:
        super().__init__(owner_id, timeout=None)  # the command keeps time, see below
        self.answer = answer
        self.winner: Optional[discord.abc.User] = None
        self.skipped = False
        self.guessed: set[int] = set()
        for album in options:
            self.add_item(AnswerButton(album))
        self._skip: discord.ui.Button[Any] = discord.ui.Button(label="Skip", style=discord.ButtonStyle.danger, row=1)
        self._skip.callback = self._on_skip  # type: ignore[method-assign]
        self.add_item(self._skip)

    def open_to_all(self, item: Optional[discord.ui.Item[Any]]) -> bool:
        return isinstance(item, AnswerButton)

    async def guess(self, interaction: discord.Interaction, button: AnswerButton) -> None:
        if self.is_finished():
            await whisper(interaction, "This round is over.")
        elif interaction.user.id in self.guessed:
            await whisper(interaction, "You've already had your guess this round.")
        elif button.album == self.answer:
            self.winner = interaction.user
            await interaction.response.defer()
            self.stop()  # the command is waiting for this, and shows the result
        else:
            self.guessed.add(interaction.user.id)
            await whisper(interaction, "Not that one.")

    async def _on_skip(self, interaction: discord.Interaction) -> None:
        self.skipped = True
        await interaction.response.defer()
        self.stop()

    def reveal(self) -> None:
        """Mark the right answer and switch the buttons off."""
        self.remove_item(self._skip)
        for button in self.children:
            if isinstance(button, AnswerButton):
                button.disabled = True
                if button.album == self.answer:
                    button.style = discord.ButtonStyle.success


class PlayAgain(BaseView):
    """Shown after a round. Only the person who started it can go again."""

    def __init__(self, owner_id: int, finished: QuizView, again: Callable[[], Awaitable[None]]) -> None:
        super().__init__(owner_id, timeout=60)
        self._again = again
        for button in list(finished.children):
            finished.remove_item(button)
            self.add_item(button)
        play: discord.ui.Button[Any] = discord.ui.Button(label="Play again", style=discord.ButtonStyle.primary, row=1)
        play.callback = self._on_play  # type: ignore[method-assign]
        self.add_item(play)

    async def _on_play(self, interaction: discord.Interaction) -> None:
        if self.is_finished():
            return  # a double click
        await interaction.response.defer()
        self.stop()
        await self.on_timeout()  # tidy the old buttons away
        await self._again()

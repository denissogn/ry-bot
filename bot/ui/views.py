"""Buttons and menus used by several commands."""

import asyncio
import logging
from typing import Any, Awaitable, Callable, Optional, Sequence, TypeVar

import discord
from discord.ext import commands

import config
from bot.errors import InvalidInput, RyError
from bot.ui import embeds
from bot.utils.text import count, shorten

log = logging.getLogger("ry.ui")
T = TypeVar("T")

NOT_YOURS = "These controls belong to whoever ran the command. Run it yourself to get your own."


def chunks(items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


async def whisper(interaction: discord.Interaction, text: str) -> None:
    """Reply so that only the person who clicked can see it."""
    embed = embeds.base(description=text)
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def deliver(ctx: commands.Context, *, private: bool, **message: Any) -> Optional[discord.Message]:
    """Send a reply, keeping private things private.

    Slash commands can reply invisibly. A typed command can't, so its private
    replies go to the person's direct messages instead.
    """
    if not private:
        return await ctx.send(**message)
    if ctx.interaction is not None:
        return await ctx.send(**message, ephemeral=True)
    try:
        sent = await ctx.author.send(**message)
    except discord.Forbidden:
        raise InvalidInput(
            "Your listening history is private, and I can't send you direct messages. Allow messages from this "
            "server, use the `/ry` slash command, or share it with `.ry privacy history public`."
        ) from None
    await ctx.send(embed=embeds.message("Sent to your direct messages", "Your listening history is private."))
    return sent


class BaseView(discord.ui.View):
    """Shared behaviour: who may click, what happens on errors and at the end."""

    def __init__(self, owner_id: Optional[int] = None, timeout: Optional[float] = config.MENU_TIMEOUT) -> None:
        super().__init__(timeout=timeout)
        self.owner_id = owner_id
        self.message: Optional[discord.Message] = None

    def open_to_all(self, item: Optional[discord.ui.Item[Any]]) -> bool:
        """Override to let everyone use some of the buttons."""
        return False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.owner_id is None or interaction.user.id == self.owner_id:
            return True
        pressed = (interaction.data or {}).get("custom_id")
        item = next((i for i in self.children if getattr(i, "custom_id", None) == pressed), None)
        if self.open_to_all(item):
            return True
        await whisper(interaction, NOT_YOURS)
        return False

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any]) -> None:
        if isinstance(error, RyError):
            text = str(error)
        else:
            log.error("A button failed", exc_info=error)
            text = "Something went wrong with that button. Please try again."
        try:
            await whisper(interaction, text)
        except discord.HTTPException:
            pass

    async def on_timeout(self) -> None:
        """Remove what no longer works. Link buttons never stop working, so they stay."""
        if self.message is None:
            return
        for item in list(self.children):
            if not (isinstance(item, discord.ui.Button) and item.url):
                self.remove_item(item)
        try:
            await self.message.edit(view=self if self.children else None)
        except discord.HTTPException:
            pass

    def add_links(self, buttons: Sequence[tuple[str, Optional[str]]], row: Optional[int] = None) -> None:
        for label, url in buttons:
            if url and len(url) <= 512:  # Discord's limit for button addresses
                self.add_item(discord.ui.Button(label=label, url=url, row=row))


def links(*buttons: tuple[str, Optional[str]]) -> discord.ui.View:
    """Only link buttons, which need no looking after."""
    view = BaseView(timeout=None)
    view.add_links(buttons)
    return view


# ---- Album cards -----------------------------------------------------------
class AlbumView(BaseView):
    """The buttons under an album: another, save, and links.

    Anyone may press Save, because it saves to their own wishlist. Only the
    person who asked can press Another.
    """

    def __init__(
        self, owner_id: int, *, save: Optional[Callable[[discord.abc.User], Awaitable[str]]] = None,
        another: Optional[Callable[[], Awaitable[tuple[discord.Embed, "AlbumView"]]]] = None,
        extra: Sequence[tuple[str, Callable[[], Awaitable[discord.Embed]]]] = (),
        buttons: Sequence[tuple[str, Optional[str]]] = (), another_label: str = "Another",
    ) -> None:
        super().__init__(owner_id)
        self._save = save
        self._another = another
        self._busy = asyncio.Lock()
        self._personal: set[str] = set()
        if another is not None:
            self._add(another_label, self._on_another, discord.ButtonStyle.primary, everyone=False)
        if save is not None:
            self._add("Save album", self._on_save, discord.ButtonStyle.secondary)
        for label, build in extra:
            self._add(label, self._reveal(build), discord.ButtonStyle.secondary)
        self.add_links(buttons, row=1 if self.children else None)

    def _add(self, label: str, action: Any, style: discord.ButtonStyle, everyone: bool = True) -> None:
        button: discord.ui.Button[Any] = discord.ui.Button(label=label, style=style, row=0)
        button.callback = action  # type: ignore[method-assign]
        if not everyone:
            self._personal.add(button.custom_id or "")
        self.add_item(button)

    def open_to_all(self, item: Optional[discord.ui.Item[Any]]) -> bool:
        return item is not None and getattr(item, "custom_id", None) not in self._personal

    async def _on_save(self, interaction: discord.Interaction) -> None:
        assert self._save is not None
        await whisper(interaction, await self._save(interaction.user))

    def _reveal(self, build: Callable[[], Awaitable[discord.Embed]]) -> Any:
        async def action(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True, thinking=True)
            await interaction.followup.send(embed=await build(), ephemeral=True)
        return action

    async def _on_another(self, interaction: discord.Interaction) -> None:
        assert self._another is not None
        await interaction.response.defer()
        if self._busy.locked():
            return  # a double click
        async with self._busy:
            embed, view = await self._another()
            view.message = self.message
            await interaction.edit_original_response(embed=embed, view=view)
            self.stop()  # the new buttons have taken over


# ---- Pages -----------------------------------------------------------------
class _JumpBox(discord.ui.Modal, title="Go to page"):
    number: discord.ui.TextInput["_JumpBox"] = discord.ui.TextInput(label="Page number", max_length=4)

    def __init__(self, pages: "Pages") -> None:
        super().__init__()
        self._pages = pages
        self.number.placeholder = f"1 to {len(pages.current)}"

    async def on_submit(self, interaction: discord.Interaction) -> None:
        text = self.number.value.strip()
        if not text.isdigit() or not 1 <= int(text) <= len(self._pages.current):
            await whisper(interaction, f"Choose a page from 1 to {len(self._pages.current)}.")
            return
        await self._pages.show(interaction, int(text) - 1)


class _SectionMenu(discord.ui.Select["Pages"]):
    def __init__(self, sections: dict[str, Sequence[discord.Embed]], totals: dict[str, int], selected: str) -> None:
        super().__init__(
            options=[
                discord.SelectOption(
                    label=name, default=name == selected,
                    description=count(totals[name], "item") if name in totals else None,
                )
                for name in sections
            ],
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await self.view.open_section(interaction, self.values[0])


class Pages(BaseView):
    """Turn through pages, with an optional menu to switch between sections."""

    def __init__(
        self, owner_id: int, sections: dict[str, Sequence[discord.Embed]], totals: Optional[dict[str, int]] = None
    ) -> None:
        super().__init__(owner_id)
        self.sections = sections
        self.totals = totals or {}
        self.section = next(iter(sections))
        self.index = 0
        self._arrange()

    @classmethod
    def of(cls, owner_id: int, pages: Sequence[discord.Embed]) -> "Pages":
        return cls(owner_id, {"": pages})

    @property
    def current(self) -> Sequence[discord.Embed]:
        return self.sections[self.section]

    async def start(self, ctx: commands.Context, *, private: bool = False) -> None:
        if len(self.sections) == 1 and len(self.current) == 1:
            await deliver(ctx, private=private, embed=self.current[0])
        else:
            self.message = await deliver(ctx, private=private, embed=self.current[0], view=self)

    def _arrange(self) -> None:
        """Show only the controls that are useful right now."""
        self.clear_items()
        if len(self.sections) > 1:
            self.add_item(_SectionMenu(self.sections, self.totals, self.section))
        if len(self.current) > 1:
            self.previous.disabled = self.index == 0
            self.following.disabled = self.index == len(self.current) - 1
            self.jump.label = f"{self.index + 1} / {len(self.current)}"
            for button in (self.previous, self.jump, self.following):
                self.add_item(button)

    async def show(self, interaction: discord.Interaction, index: int) -> None:
        self.index = max(0, min(index, len(self.current) - 1))
        self._arrange()
        await interaction.response.edit_message(embed=self.current[self.index], view=self)

    async def open_section(self, interaction: discord.Interaction, name: str) -> None:
        self.section = name
        await self.show(interaction, 0)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, row=1)
    async def previous(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, self.index - 1)

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, row=1)
    async def jump(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(_JumpBox(self))

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, row=1)
    async def following(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, self.index + 1)


# ---- Questions -------------------------------------------------------------
class Confirm(BaseView):
    """Yes or no, for things that can't be undone."""

    def __init__(self, owner_id: int, action: str) -> None:
        super().__init__(owner_id, timeout=60)
        self.confirmed = False
        self.yes.label = action

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        self.confirmed = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer()
        self.stop()


class Choose(BaseView):
    """Pick one of a few suggestions from a menu."""

    def __init__(self, owner_id: int, options: Sequence[tuple[str, str]], placeholder: str) -> None:
        super().__init__(owner_id, timeout=60)
        self.choice: Optional[int] = None
        self._menu: discord.ui.Select[Any] = discord.ui.Select(
            placeholder=placeholder,
            options=[
                discord.SelectOption(label=shorten(label, 100), description=shorten(about, 100) or None, value=str(i))
                for i, (label, about) in enumerate(options)
            ],
        )
        self._menu.callback = self._picked  # type: ignore[method-assign]
        self.add_item(self._menu)

    async def _picked(self, interaction: discord.Interaction) -> None:
        self.choice = int(self._menu.values[0])
        await interaction.response.defer()
        self.stop()

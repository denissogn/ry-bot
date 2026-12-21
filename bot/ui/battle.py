"""The album battle poll. Its buttons keep working after a restart."""

import re
import time
from typing import Any

import discord
from aiosqlite import Row

from bot.ui import embeds
from bot.ui.views import whisper
from bot.utils.text import count, safe, shorten


def battle_embeds(battle: Row, score: tuple[int, int], finished: bool, colours: tuple[int, int]) -> list[discord.Embed]:
    total = sum(score)
    result = []
    for number, votes in enumerate(score, start=1):
        share = round(100 * votes / total) if total else 0
        filled = round(share / 10)
        result.append(
            embeds.base(
                safe(battle[f"album_{number}"]),
                f"`{'█' * filled}{'░' * (10 - filled)}` **{share}%** · {count(votes, 'vote')}",
                url=battle[f"url_{number}"], thumbnail=battle[f"cover_{number}"], colour=colours[number - 1],
                heading=f"Album battle by {battle['author']}" if number == 1 else None,
            )
        )
    if not finished:
        ending = f"Voting ends <t:{battle['ends_at']}:R>. You can change your vote."
    elif total == 0:
        ending = "**Voting has ended.** Nobody voted."
    elif score[0] == score[1]:
        ending = "**Voting has ended.** It's a tie."
    else:
        winner = battle["album_1"] if score[0] > score[1] else battle["album_2"]
        ending = f"**Voting has ended.** {safe(winner)} wins."
    result.append(embeds.base(description=ending))
    return result


async def render(client: Any, battle: Row, *, finished: bool) -> list[discord.Embed]:
    score = await client.db.battle_score(battle["id"])
    colours = (await client.colours.of(battle["cover_1"]), await client.colours.of(battle["cover_2"]))
    return battle_embeds(battle, score, finished, colours)


class VoteButton(discord.ui.DynamicItem[discord.ui.Button], template=r"ry:battle:(?P<battle>\d+):(?P<choice>[12])"):
    """The battle's number is stored inside the button itself, so Discord sends
    it back on every click and nothing has to be remembered in between."""

    def __init__(self, battle_id: int, choice: int, label: str = "Vote") -> None:
        self.battle_id = battle_id
        self.choice = choice
        super().__init__(
            discord.ui.Button(
                label=shorten(label, 80), style=discord.ButtonStyle.primary,
                custom_id=f"ry:battle:{battle_id}:{choice}",
            )
        )

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item[Any], match: "re.Match[str]", /
    ) -> "VoteButton":
        return cls(int(match["battle"]), int(match["choice"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        client: Any = interaction.client
        battle = await client.db.battle(self.battle_id)
        if battle is None or battle["closed"] or battle["ends_at"] <= time.time():
            await whisper(interaction, "Voting has ended for this battle.")
            return
        await interaction.response.defer()
        await client.db.vote(self.battle_id, interaction.user.id, self.choice)
        await interaction.edit_original_response(embeds=await render(client, battle, finished=False))


class EndButton(discord.ui.DynamicItem[discord.ui.Button], template=r"ry:battle:(?P<battle>\d+):end"):
    """Ends the vote early. Only for whoever started it, or a moderator."""

    def __init__(self, battle_id: int) -> None:
        self.battle_id = battle_id
        super().__init__(
            discord.ui.Button(
                label="End vote", style=discord.ButtonStyle.secondary, custom_id=f"ry:battle:{battle_id}:end"
            )
        )

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item[Any], match: "re.Match[str]", /
    ) -> "EndButton":
        return cls(int(match["battle"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        client: Any = interaction.client
        battle = await client.db.battle(self.battle_id)
        if battle is None or battle["closed"]:
            await whisper(interaction, "This battle has already ended.")
        elif interaction.user.id != battle["author_id"] and not interaction.permissions.manage_messages:
            await whisper(interaction, "Only the person who started this battle, or a moderator, can end it.")
        else:
            await interaction.response.defer()
            await client.db.close_battle(self.battle_id)
            await interaction.edit_original_response(embeds=await render(client, battle, finished=True), view=None)


def battle_view(battle: Row) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(VoteButton(battle["id"], 1, battle["album_1"]))
    view.add_item(VoteButton(battle["id"], 2, battle["album_2"]))
    view.add_item(EndButton(battle["id"]))
    return view

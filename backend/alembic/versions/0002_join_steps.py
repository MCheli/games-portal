"""join instructions: games.join_steps, prefilled for ARK and Minecraft (Dec 17 2026)

The values were checked at the source on 2026-12-17:
- DNS (Cloudflare, DNS-only, not proxied): ark.markcheli.com and minecraft.markcheli.com,
  both A records to the home connection.
- UniFi port forwards to the R630: 7777/udp (ARK) and 25565 (Minecraft).
- k3s: asa takes hostPort 7777/udp (session name "Cheli's Ark Server", password protected,
  from GameUserSettings.ini.template in 83rr-poweredge); minecraft takes hostPort 25565/tcp,
  Paper (Java Edition) at the latest version, no Bedrock bridge.

Only empty fields are filled, so an address Mark already typed on the admin page stays.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-17 11:40:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ARK_STEPS = "\n".join(
    [
        "Open ARK: Survival Ascended and choose Join Game.",
        "Set the session filter to Unofficial and tick Show Password Protected Servers.",
        "Search for Cheli's Ark Server (its address is {host}, UDP port {port}).",
        "Pick it, press Join and enter the server password. Ask Mark if you don't have it.",
        "It is only listed once the card says Running: ARK needs a few minutes after that "
        "to finish loading the world.",
    ]
)
MINECRAFT_STEPS = "\n".join(
    [
        "Use Minecraft: Java Edition, latest release (Bedrock, console and phone editions "
        "can't join).",
        "Multiplayer, then Add Server.",
        "Server Address: {host} (port {port} is the default, so you can leave it off).",
        "Done, then pick the server and Join Server.",
    ]
)


def upgrade() -> None:
    op.add_column('games', sa.Column('join_steps', sa.Text(), server_default='', nullable=False))
    games = sa.table(
        "games",
        sa.column("slug", sa.String),
        sa.column("connect_info", sa.Text),
        sa.column("join_steps", sa.Text),
    )
    op.execute(
        games.update()
        .where(games.c.slug == "ark", games.c.connect_info == "")
        .values(connect_info="ark.markcheli.com:7777")
    )
    op.execute(
        games.update()
        .where(games.c.slug == "minecraft", games.c.connect_info == "")
        .values(connect_info="minecraft.markcheli.com:25565")
    )
    op.execute(games.update().where(games.c.slug == "ark").values(join_steps=ARK_STEPS))
    op.execute(
        games.update().where(games.c.slug == "minecraft").values(join_steps=MINECRAFT_STEPS)
    )


def downgrade() -> None:
    op.drop_column('games', 'join_steps')

from collections.abc import Sequence

import linkd

from bot.services.clean_up import CleanUpService


@linkd.inject
async def handle_ready(
    server_ids: Sequence[str], clean_up: CleanUpService = linkd.INJECTED
) -> None:
    await clean_up.compare_servers(server_ids)


@linkd.inject
async def handle_joined_server(
    server_id: str, clean_up: CleanUpService = linkd.INJECTED
) -> None:
    await clean_up.mark_as_returned(server_id)


@linkd.inject
async def handle_left_server(
    server_id: str, clean_up: CleanUpService = linkd.INJECTED
) -> None:
    await clean_up.mark_as_removed(server_id)


@linkd.inject
async def run_clean_up(clean_up: CleanUpService = linkd.INJECTED) -> None:
    await clean_up.clean_up()

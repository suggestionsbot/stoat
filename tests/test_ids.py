import re

from bot.ids import generate_id


def test_ids_are_random_and_in_the_format_users_see():
    ids = {generate_id() for _ in range(100)}

    assert len(ids) == 100
    assert all(re.fullmatch(r"[a-z0-9]{4}-[a-z0-9]{4}", id_) for id_ in ids)

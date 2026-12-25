import string
from typing import Final

from fastnanoid import generate

ALPHABET: Final = string.ascii_lowercase + string.digits


def generate_id() -> str:
    """Return a random ID like a1b2-c3d4. Used for every ID the bot makes itself."""
    return f"{generate(ALPHABET, 4)}-{generate(ALPHABET, 4)}"

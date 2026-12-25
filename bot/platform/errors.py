class PlatformError(Exception):
    """Stoat didn't do what we asked. It may work later, unless a subclass says why."""


class MissingError(PlatformError):
    """The channel, message or reaction isn't there."""


class ForbiddenError(PlatformError):
    """The bot isn't allowed to do this."""

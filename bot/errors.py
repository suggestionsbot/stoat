class ExpectedError(Exception):
    """Something the user can understand or fix. The message is shown to them."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

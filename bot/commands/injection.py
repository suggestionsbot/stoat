import functools
from collections.abc import Awaitable, Callable, Coroutine

import linkd
from stoat.ext.commands import Signature


def inject[**P](
    handler: Callable[P, Awaitable[None]],
) -> Callable[P, Coroutine[None, None, None]]:
    """Fill in linkd.INJECTED parameters. Goes below the command decorator.

    stoat.py would otherwise try to read those parameters from the user's message.
    """
    injected = linkd.inject(handler)

    @functools.wraps(handler)
    async def run(*args: P.args, **kwargs: P.kwargs) -> None:
        await injected(*args, **kwargs)

    signature = Signature.from_callable(handler)
    from_the_user = [
        parameter
        for parameter in signature.parameters.values()
        if parameter.default is not linkd.INJECTED
    ]
    run.__signature__ = signature.replace(parameters=from_the_user)  # ty: ignore[missing-attribute]
    return run

from linkd import Contexts, DependencyInjectionManager
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.client import COMMAND_CONTEXT, SuggestionsBot
from bot.database import create_engine, create_session
from bot.settings import Settings


def create_manager(settings: Settings) -> DependencyInjectionManager:
    manager = DependencyInjectionManager()

    root = manager.registry_for(Contexts.ROOT)
    root.register_value(Settings, settings)
    root.register_factory(AsyncEngine, create_engine, teardown=AsyncEngine.dispose)
    root.register_factory(SuggestionsBot)

    command = manager.registry_for(COMMAND_CONTEXT)
    command.register_factory(AsyncSession, create_session, teardown=AsyncSession.close)
    return manager

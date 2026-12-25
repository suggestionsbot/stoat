from linkd import Contexts, DependencyInjectionManager
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.cache.config import ConfigCache, MemoryConfigCache
from bot.client import COMMAND_CONTEXT, SuggestionsBot
from bot.database import create_engine, create_session
from bot.services.config import ConfigService
from bot.settings import Settings


def create_manager(settings: Settings) -> DependencyInjectionManager:
    manager = DependencyInjectionManager()

    root = manager.registry_for(Contexts.ROOT)
    root.register_value(Settings, settings)
    root.register_factory(AsyncEngine, create_engine, teardown=AsyncEngine.dispose)
    root.register_value(ConfigCache, MemoryConfigCache())
    root.register_factory(SuggestionsBot)

    command = manager.registry_for(COMMAND_CONTEXT)
    command.register_factory(AsyncSession, create_session, teardown=AsyncSession.close)
    command.register_factory(ConfigService)
    return manager

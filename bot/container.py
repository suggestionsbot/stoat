from linkd import Contexts, DependencyInjectionManager
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from bot.cache.config import ConfigCache, MemoryConfigCache
from bot.client import HANDLER_CONTEXT, SuggestionsBot
from bot.database import create_engine, create_session
from bot.platform.messages import Platform
from bot.services.authors import AuthorService
from bot.services.clean_up import CleanUpService
from bot.services.config import ConfigService
from bot.services.deletions import DeletionService
from bot.services.notes import NoteService
from bot.services.resolving import ResolveService
from bot.services.suggestions import SuggestionService
from bot.services.votes import VoteService
from bot.settings import Settings


def create_manager(settings: Settings) -> DependencyInjectionManager:
    manager = DependencyInjectionManager()

    root = manager.registry_for(Contexts.ROOT)
    root.register_value(Settings, settings)
    root.register_factory(AsyncEngine, create_engine, teardown=AsyncEngine.dispose)
    root.register_value(ConfigCache, MemoryConfigCache())
    root.register_factory(SuggestionsBot)

    handler = manager.registry_for(HANDLER_CONTEXT)
    handler.register_factory(AsyncSession, create_session, teardown=AsyncSession.close)
    handler.register_factory(Platform, create_platform)
    handler.register_factory(ConfigService)
    handler.register_factory(SuggestionService)
    handler.register_factory(VoteService)
    handler.register_factory(AuthorService)
    handler.register_factory(ResolveService)
    handler.register_factory(NoteService)
    handler.register_factory(DeletionService)
    handler.register_factory(CleanUpService)
    return manager


def create_platform(client: SuggestionsBot) -> Platform:
    return Platform(client.http)

from sqlalchemy.ext.asyncio import AsyncSession

from .crud import ObservedGraphCRUD
from .service import ObservedGraphService


def get_observed_graph_service(session: AsyncSession) -> ObservedGraphService:
    return ObservedGraphService(crud=ObservedGraphCRUD(session=session))

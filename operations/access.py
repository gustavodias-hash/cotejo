"""Check the address and the credentials of one portal."""

from config.settings import Connection
from operations.context import OperationCancelledError, OperationContext, Outcome
from services.portal_service import (
    PortalCancelledError,
    PortalService,
    PortalServiceError,
)


def check_access(context: OperationContext, connection: Connection) -> Outcome[None]:
    service = PortalService(connection, context.log, context.cancel_event)
    try:
        context.check_cancelled()
        service.start()
        return Outcome()
    except OperationCancelledError, PortalCancelledError:
        return Outcome("cancelled")
    except PortalServiceError as exc:
        return Outcome("error", error=str(exc))
    finally:
        service.close()

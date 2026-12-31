from datetime import timedelta
from http import HTTPStatus
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from blockfrost.utils import ApiError
from requests import Response

from airdrop.application.services.user_registration_services import UserRegistrationServices
from airdrop.utils import datetime_in_utcnow

SERVICES = "airdrop.application.services.user_registration_services"


def api_error(status_code: HTTPStatus, body: bytes = b"") -> ApiError:
    response = Response()
    response.status_code = status_code
    response._content = body
    return ApiError(response)


class TestTrezorPendingRegistrations(TestCase):

    def deleted_registrations(self, error: ApiError, age: timedelta) -> list:
        registration = SimpleNamespace(
            id=1,
            address="addr_test1",
            tx_hash="ab" * 32,
            row_created=datetime_in_utcnow() - age
        )
        with patch(f"{SERVICES}.BlockFrostApi") as blockfrost, \
                patch(f"{SERVICES}.PendingTransactionRepository") as repository, \
                patch(f"{SERVICES}.UserRegistrationRepository"):
            blockfrost.return_value.transaction.side_effect = error
            repository.return_value.get_all_pending_registrations.return_value = [registration]
            UserRegistrationServices.check_trezor_registrations()
            repository.return_value.delete_pending_registrations.assert_called_once()
            return repository.return_value.delete_pending_registrations.call_args.args[0]

    def test_expired_registration_is_deleted_when_transaction_is_not_found(self):
        body = b'{"status_code": 404, "error": "Not Found", "message": "The requested component has not been found."}'
        for error in (api_error(HTTPStatus.NOT_FOUND, body), api_error(HTTPStatus.NOT_FOUND)):
            self.assertEqual(1, len(self.deleted_registrations(error, timedelta(hours=49))))

    def test_recent_registration_is_kept_when_transaction_is_not_found(self):
        self.assertEqual([], self.deleted_registrations(api_error(HTTPStatus.NOT_FOUND), timedelta(hours=47)))

    def test_expired_registration_is_kept_on_any_other_error(self):
        for status_code in (
            HTTPStatus.UNAUTHORIZED,
            HTTPStatus.PAYMENT_REQUIRED,
            HTTPStatus.FORBIDDEN,
            HTTPStatus.GONE,
            HTTPStatus.TOO_MANY_REQUESTS,
            HTTPStatus.INTERNAL_SERVER_ERROR,
            HTTPStatus.SERVICE_UNAVAILABLE,
        ):
            with self.subTest(status_code=status_code):
                self.assertEqual([], self.deleted_registrations(api_error(status_code), timedelta(days=30)))

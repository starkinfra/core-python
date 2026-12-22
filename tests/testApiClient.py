from json import dumps
from unittest import TestCase, main
from unittest.mock import MagicMock, patch
from ellipticcurve import Ecdsa, PublicKey, Signature
import starkcore.key
import starkcore.utils.rest
from starkcore import ApiClient, Organization
from starkcore.error import InputErrors
from starkcore.utils.host import StarkHost


privatePem, publicPem = starkcore.key.create()


def createApiClient(**kwargs):
    return ApiClient(
        environment="sandbox",
        id="5656565656565656",
        private_key=privatePem,
        **kwargs
    )


def fakeHttpResponse(status, body):
    response = MagicMock()
    response.status_code = status
    response.content = dumps(body).encode("utf-8")
    response.headers = {}
    return response


def getBalance(user):
    return starkcore.utils.rest.get_raw(
        sdk_version="0.0.0",
        host=StarkHost.bank,
        api_version="v2",
        path="balance",
        user=user,
        language="en-US",
        timeout=15,
    )


# Only the outgoing HTTP call (requests.get) is replaced: signing and headers run for real.
class TestApiClient(TestCase):

    def test_access_id_without_workspace(self):
        self.assertEqual(createApiClient().access_id(), "api-client/5656565656565656")
        self.assertEqual(createApiClient(workspace_id=None).access_id(), "api-client/5656565656565656")
        self.assertEqual(createApiClient(workspace_id="").access_id(), "api-client/5656565656565656")

    def test_access_id_with_workspace(self):
        apiClient = createApiClient(workspace_id="4848484848484848")
        self.assertEqual(apiClient.access_id(), "api-client/5656565656565656/workspace/4848484848484848")

    def test_replace_returns_api_client_and_keeps_the_original(self):
        original = createApiClient(workspace_id="4848484848484848")
        replaced = ApiClient.replace(original, "4949494949494949")
        self.assertIsInstance(replaced, ApiClient)
        self.assertIsNot(replaced, original)
        self.assertEqual(replaced.id, original.id)
        self.assertEqual(replaced.environment, original.environment)
        self.assertEqual(replaced.pem, original.pem)
        self.assertEqual(replaced.workspace_id, "4949494949494949")
        self.assertEqual(replaced.access_id(), "api-client/5656565656565656/workspace/4949494949494949")
        self.assertEqual(original.workspace_id, "4848484848484848")

    def test_request_is_signed_with_the_api_client_access_id(self):
        accessIds = {
            None: "api-client/5656565656565656",
            "4848484848484848": "api-client/5656565656565656/workspace/4848484848484848",
        }
        for workspaceId, accessId in accessIds.items():
            with patch("starkcore.utils.rest.get", return_value=fakeHttpResponse(200, {})) as sent:
                getBalance(user=createApiClient(workspace_id=workspaceId))
            sent.assert_called_once()
            call = sent.call_args.kwargs
            headers = call["headers"]
            self.assertEqual(headers["Access-Id"], accessId)
            self.assertTrue(Ecdsa.verify(
                message="{}:{}:{}".format(accessId, headers["Access-Time"], call["data"]),
                signature=Signature.fromBase64(headers["Access-Signature"]),
                publicKey=PublicKey.fromPem(publicPem),
            ))

    def test_api_refusal_is_raised_untouched(self):
        errors = [{"code": "invalidAccessId", "message": "Access-Id is not allowed."}]
        with patch("starkcore.utils.rest.get", return_value=fakeHttpResponse(400, {"errors": errors})) as sent:
            with self.assertRaises(InputErrors) as context:
                getBalance(user=createApiClient(workspace_id="4848484848484848"))
        sent.assert_called_once()
        self.assertEqual([error.code for error in context.exception.errors], ["invalidAccessId"])

    def test_invalid_private_key_or_environment_is_rejected(self):
        invalidParameters = [
            {"environment": "sandbox", "private_key": "invalid"},
            {"environment": "invalid", "private_key": privatePem},
        ]
        for parameters in invalidParameters:
            with self.assertRaises(Exception) as expected:
                Organization(id="5656565656565656", **parameters)
            with self.assertRaises(Exception) as raised:
                ApiClient(id="5656565656565656", **parameters)
            self.assertIs(type(raised.exception), type(expected.exception))
            self.assertEqual(str(raised.exception), str(expected.exception))


if __name__ == "__main__":
    main()

import starkcore.utils.parse
from starkcore.utils.host import StarkHost
from tests.utils.user import exampleProject
from ellipticcurve import PublicKey
from ellipticcurve.curve import prime256v1
from unittest import TestCase, main
from unittest.mock import MagicMock, patch
from ellipticcurve import Ecdsa, PrivateKey
from json import dumps
from base64 import b64encode
from requests.exceptions import ConnectionError
from starkcore.error import InvalidSignatureError, UnknownError
from starkcore.utils.cache import cache


class TestParse(TestCase):

    def setUp(self):
        cache.pop("stark-public-key", None)

    def tearDown(self):
        cache.pop("stark-public-key", None)

    def test_get_public_key(self):
        request = starkcore.utils.parse._get_public_key(
            sdk_version="0.0.0",
            host=StarkHost.bank,
            api_version="v2",
            user=exampleProject,
            language="pt-BR",
            timeout=15,
        )
        self.assertIsInstance(request, PublicKey)

    def test_get_public_keys(self):
        request = starkcore.utils.parse._get_public_keys(
            sdk_version="0.0.0",
            host=StarkHost.bank,
            api_version="v2",
            user=exampleProject,
            language="pt-BR",
            timeout=15,
        )
        request = list(request)
        self.assertGreater(len(request), 0)
        self.assertIsInstance(request[0], PublicKey)


CONTENT = '{"event": {"id": "1"}}'
RSA_PEM = "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAqDTx4h/lyuEb6KjMSAUs\nVvRHL9g+imOmtkeX5OdfzTnQTXVwR6vx+WCyOdD3NfVveE+Zu3DEzZ+MZp9IQFHu\nbN7dZmswDemHRah2i4/9UKk+sTajlfb7n+Z9jdv5Cr1dZpefqPzrGSK2UOwSOyMW\ndCRYCVPc6L20kt7ERU861HHwMuIjHyK83mXs32bbu23xNgcVxPQUzTnQR7ewCuBe\nAGPowrwD+iEuqJNvNPD/eQ7tKjDBkYlzkIpugvOzy3DwQIs/TbWBZhTaImyHp4ge\n/0ietyvodJEP0QfNPjGkxMxjtduWtMFvAkgF6p+F1CeS/SSxb36EzNjJOjFKK7KX\n8wIDAQAB\n-----END PUBLIC KEY-----\n"
P256_PEM = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEKjavTzHDqocFh2niRqG+DVszmDI2\neyoylC8JtPp6spg8V2cKObYhgWdMQLHbP0dmXtiW0koHXUt79LkAbhAFIA==\n-----END PUBLIC KEY-----\n"
ED25519_PEM = "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAs9E7Y2AxH+tYiYhyW0i1LQO5AxyF6jDC/Vf4elLI1Nw=\n-----END PUBLIC KEY-----\n"
BAD_PEM = "-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n"
# malformed signatures, including well-formed DER of the wrong structure
MALFORMED_SIGNATURES = (
    "not-a-signature",
    None,
    "",
    b64encode(bytes.fromhex("300405000500")).decode("utf-8"),
    b64encode(bytes.fromhex("0401ab")).decode("utf-8"),
    b64encode(bytes.fromhex("30060401aa0401bb")).decode("utf-8"),
    b64encode(bytes.fromhex("30050201010500")).decode("utf-8"),
)


def fakePublicKeysResponseFromPems(pems):
    response = MagicMock()
    response.json.return_value = {"publicKeys": [{"content": pem} for pem in pems]}
    return response


def fakePublicKeysResponse(privateKeys):
    return fakePublicKeysResponseFromPems([key.publicKey().toPem() for key in privateKeys])


def fakeHttpResponse(status, body):
    response = MagicMock()
    response.status_code = status
    response.content = body if isinstance(body, bytes) else dumps(body).encode("utf-8")
    response.headers = {}
    return response


def verifyContent(content, signature):
    return starkcore.utils.parse.verify(
        content=content,
        signature=signature,
        sdk_version="0.0.0",
        api_version="v2",
        host=StarkHost.infra,
        user=exampleProject,
        language="pt-BR",
        timeout=15,
    )


def getPublicKey():
    return starkcore.utils.parse._get_public_key(
        sdk_version="0.0.0",
        api_version="v2",
        host=StarkHost.infra,
        user=exampleProject,
        language="pt-BR",
        timeout=15,
    )


class VerifyTestCase(TestCase):

    def setUp(self):
        cache.pop("stark-public-key", None)
        self.keys = [PrivateKey() for _ in range(10)]

    def tearDown(self):
        cache.pop("stark-public-key", None)

    def signedBy(self, position):
        return Ecdsa.sign(CONTENT, self.keys[position - 1]).toBase64()


class TestVerifyEveryPublicKey(VerifyTestCase):

    @patch("starkcore.utils.parse.get_raw")
    def test_signature_from_third_key_is_accepted_with_one_fetch_of_ten_keys(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        with patch("starkcore.utils.parse.PublicKey.fromPem", wraps=PublicKey.fromPem) as fromPem:
            self.assertEqual(verifyContent(CONTENT, self.signedBy(3)), CONTENT)
        self.assertEqual(getRaw.call_count, 1)
        self.assertEqual(getRaw.call_args.kwargs["query"], {"limit": 10})
        self.assertEqual(fromPem.call_count, 3)

    @patch("starkcore.utils.parse.get_raw")
    def test_signature_from_tenth_key_is_accepted_with_one_fetch(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        self.assertEqual(verifyContent(CONTENT, self.signedBy(10)), CONTENT)
        self.assertEqual(getRaw.call_count, 1)

    @patch("starkcore.utils.parse.get_raw")
    def test_cached_key_is_used_without_request(self, getRaw):
        cache["stark-public-key"] = self.keys[1].publicKey()
        self.assertEqual(verifyContent(CONTENT, self.signedBy(2)), CONTENT)
        getRaw.assert_not_called()

    @patch("starkcore.utils.parse.get_raw")
    def test_stale_cache_is_refetched_and_replaced_by_the_first_key(self, getRaw):
        cache["stark-public-key"] = PrivateKey().publicKey()
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        self.assertEqual(verifyContent(CONTENT, self.signedBy(2)), CONTENT)
        self.assertEqual(getRaw.call_count, 1)
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.parse.get_raw")
    def test_older_key_removed_from_the_api_is_rejected(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        verifyContent(CONTENT, self.signedBy(2))
        getRaw.return_value = fakePublicKeysResponse(self.keys[:1])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signedBy(2))

    @patch("starkcore.utils.parse.get_raw")
    def test_no_match_fetches_once_and_raises(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys[:2])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signedBy(3))
        self.assertEqual(getRaw.call_count, 1)

    @patch("starkcore.utils.parse.get_raw")
    def test_tampered_content_is_rejected(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        with self.assertRaises(InvalidSignatureError):
            verifyContent('{"event": {"id": "2"}}', self.signedBy(1))

    @patch("starkcore.utils.parse.get_raw")
    def test_empty_list_drops_the_cached_key(self, getRaw):
        cache["stark-public-key"] = self.keys[0].publicKey()
        getRaw.return_value = fakePublicKeysResponse([])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signedBy(2))
        self.assertNotIn("stark-public-key", cache)

    @patch("starkcore.utils.parse.get_raw")
    def test_list_without_usable_key_drops_the_cached_key(self, getRaw):
        cache["stark-public-key"] = self.keys[0].publicKey()
        getRaw.return_value = fakePublicKeysResponseFromPems([ED25519_PEM])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signedBy(2))
        self.assertNotIn("stark-public-key", cache)
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signedBy(1))
        self.assertEqual(getRaw.call_count, 2)


class TestVerifyTolerantParse(VerifyTestCase):

    @patch("starkcore.utils.parse.get_raw")
    def test_unusable_key_at_first_and_middle_position_is_skipped(self, getRaw):
        for position, pem in [(1, BAD_PEM), (5, RSA_PEM), (1, ED25519_PEM), (1, P256_PEM)]:
            with self.subTest(position=position, pem=pem[:40]):
                pems = [key.publicKey().toPem() for key in self.keys]
                pems[position - 1] = pem
                getRaw.return_value = fakePublicKeysResponseFromPems(pems)
                self.assertEqual(verifyContent(CONTENT, self.signedBy(7)), CONTENT)

    @patch("starkcore.utils.parse.get_raw")
    def test_unusable_key_at_last_position_is_skipped_before_rejecting_an_unlisted_signer(self, getRaw):
        for pem in [ED25519_PEM, P256_PEM, RSA_PEM, BAD_PEM]:
            with self.subTest(pem=pem[:40]):
                cache.pop("stark-public-key", None)
                pems = [key.publicKey().toPem() for key in self.keys]
                pems[9] = pem
                getRaw.return_value = fakePublicKeysResponseFromPems(pems)
                with self.assertRaises(InvalidSignatureError):
                    verifyContent(CONTENT, Ecdsa.sign(CONTENT, PrivateKey()).toBase64())
                self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.parse.get_raw")
    def test_item_without_content_or_not_an_object_is_skipped(self, getRaw):
        response = fakePublicKeysResponse(self.keys[:2])
        response.json.return_value["publicKeys"][:0] = [{}, "not-an-object"]
        getRaw.return_value = response
        self.assertEqual(verifyContent(CONTENT, self.signedBy(2)), CONTENT)

    @patch("starkcore.utils.parse.get_raw")
    def test_signature_made_with_a_listed_p256_private_key_is_rejected_and_not_cached(self, getRaw):
        p256PrivateKey = PrivateKey(curve=prime256v1)
        getRaw.return_value = fakePublicKeysResponseFromPems([p256PrivateKey.publicKey().toPem()])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, Ecdsa.sign(CONTENT, p256PrivateKey).toBase64())
        self.assertNotIn("stark-public-key", cache)

    @patch("starkcore.utils.parse.get_raw")
    def test_only_the_first_usable_key_is_cached_and_served_without_request(self, getRaw):
        pems = [P256_PEM, RSA_PEM, self.keys[0].publicKey().toPem(), self.keys[1].publicKey().toPem()]
        getRaw.return_value = fakePublicKeysResponseFromPems(pems)
        self.assertEqual(verifyContent(CONTENT, self.signedBy(2)), CONTENT)
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())
        self.assertEqual(verifyContent(CONTENT, self.signedBy(1)), CONTENT)
        self.assertEqual(getRaw.call_count, 1)

    @patch("starkcore.utils.parse.get_raw")
    def test_keyboard_interrupt_while_parsing_a_key_is_not_swallowed(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        with patch("starkcore.utils.parse.PublicKey.fromPem", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                verifyContent(CONTENT, self.signedBy(1))

    @patch("starkcore.utils.parse.Signature.fromBase64", side_effect=KeyboardInterrupt)
    def test_keyboard_interrupt_while_reading_the_signature_is_not_swallowed(self, fromBase64):
        with self.assertRaises(KeyboardInterrupt):
            verifyContent(CONTENT, "anything")

    @patch("starkcore.utils.rest.get")
    @patch("starkcore.utils.parse.get_raw")
    def test_malformed_signature_makes_no_request_and_raises_invalid_signature(self, getRaw, restGet):
        for signature in MALFORMED_SIGNATURES:
            with self.subTest(signature=signature):
                with self.assertRaises(InvalidSignatureError):
                    verifyContent(CONTENT, signature)
        getRaw.assert_not_called()
        restGet.assert_not_called()


class TestVerifyTransportErrors(VerifyTestCase):

    @patch("starkcore.utils.rest.get")
    def test_transport_failure_raises_unknown_error_and_keeps_the_cached_key(self, restGet):
        cache["stark-public-key"] = self.keys[0].publicKey()
        restGet.side_effect = ConnectionError("connection refused")
        with self.assertRaises(UnknownError):
            verifyContent(CONTENT, self.signedBy(2))
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.rest.get")
    def test_response_without_a_list_of_public_keys_raises_unknown_error_and_keeps_the_cached_key(self, restGet):
        bodies = [{}, {"publicKeys": None}, {"publicKeys": "abc"}, [], None, b"<html>bad gateway</html>"]
        for body in bodies:
            with self.subTest(body=body):
                cache["stark-public-key"] = self.keys[0].publicKey()
                restGet.return_value = fakeHttpResponse(200, body)
                with self.assertRaises(UnknownError):
                    verifyContent(CONTENT, self.signedBy(2))
                self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())


class TestVerifyPublicSurface(VerifyTestCase):

    @patch("starkcore.utils.parse.get_raw")
    def test_get_public_key_with_warm_cache_returns_the_cached_key(self, getRaw):
        cache["stark-public-key"] = self.keys[0].publicKey()
        self.assertIs(getPublicKey(), cache["stark-public-key"])
        getRaw.assert_not_called()

    def test_public_functions_of_parse_module_are_unchanged(self):
        module = starkcore.utils.parse
        names = [
            name for name, value in vars(module).items()
            if callable(value) and not name.startswith("_") and getattr(value, "__module__", None) == module.__name__
        ]
        self.assertEqual(sorted(names), ["parse_and_verify", "verify"])


if __name__ == '__main__':
    main()

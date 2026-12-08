import starkcore.utils.parse
from starkcore.utils.host import StarkHost
from tests.utils.user import exampleProject
from ellipticcurve import PublicKey
from unittest import TestCase, main
from unittest.mock import MagicMock, patch
from ellipticcurve import Ecdsa, PrivateKey
from starkcore.error import InvalidSignatureError
from starkcore.utils.cache import cache


class TestParse(TestCase):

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
        self.assertGreater(len(request), 0)
        self.assertIsInstance(request[0], PublicKey)


CONTENT = '{"event": {"id": "1"}}'


def fakePublicKeysResponse(privateKeys):
    response = MagicMock()
    response.json.return_value = {"publicKeys": [{"content": key.publicKey().toPem()} for key in privateKeys]}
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


class TestVerifyEveryPublicKey(TestCase):

    def setUp(self):
        cache.pop("stark-public-key", None)
        self.keys = [PrivateKey(), PrivateKey(), PrivateKey()]
        self.signature = Ecdsa.sign(CONTENT, self.keys[1]).toBase64()

    def tearDown(self):
        cache.pop("stark-public-key", None)

    @patch("starkcore.utils.parse.get_raw")
    def test_signature_from_second_key_is_accepted(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        self.assertEqual(verifyContent(CONTENT, self.signature), CONTENT)
        self.assertEqual(getRaw.call_count, 1)

    @patch("starkcore.utils.parse.get_raw")
    def test_request_asks_for_ten_keys(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        verifyContent(CONTENT, self.signature)
        self.assertEqual(getRaw.call_args.kwargs["query"], {"limit": 10})
        self.assertEqual(getRaw.call_args.kwargs["path"], "/public-key")

    @patch("starkcore.utils.parse.get_raw")
    def test_stale_cache_is_refetched(self, getRaw):
        cache["stark-public-key"] = PrivateKey().publicKey()
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        self.assertEqual(verifyContent(CONTENT, self.signature), CONTENT)
        self.assertEqual(getRaw.call_count, 1)
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.parse.get_raw")
    def test_older_key_removed_from_the_api_is_rejected(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        verifyContent(CONTENT, self.signature)
        getRaw.return_value = fakePublicKeysResponse([self.keys[0]])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signature)

    @patch("starkcore.utils.parse.get_raw")
    def test_older_key_is_checked_against_a_fresh_list(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        verifyContent(CONTENT, self.signature)
        verifyContent(CONTENT, self.signature)
        self.assertEqual(getRaw.call_count, 2)

    @patch("starkcore.utils.parse.get_raw")
    def test_empty_response_keeps_the_cached_key(self, getRaw):
        cache["stark-public-key"] = self.keys[0].publicKey()
        getRaw.return_value = fakePublicKeysResponse([])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signature)
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.parse.get_raw")
    def test_no_match_refetches_once_and_raises(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse([PrivateKey(), PrivateKey()])
        with self.assertRaises(InvalidSignatureError) as context:
            verifyContent(CONTENT, self.signature)
        self.assertEqual(str(context.exception), "The provided signature and content do not match the public key")
        self.assertEqual(getRaw.call_count, 2)

    @patch("starkcore.utils.parse.get_raw")
    def test_empty_public_keys_raises(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse([])
        with self.assertRaises(InvalidSignatureError):
            verifyContent(CONTENT, self.signature)
        self.assertEqual(getRaw.call_count, 2)

    @patch("starkcore.utils.parse.get_raw")
    def test_fetch_also_fills_the_single_key_cache(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        verifyContent(CONTENT, self.signature)
        self.assertEqual(cache["stark-public-key"].toPem(), self.keys[0].publicKey().toPem())

    @patch("starkcore.utils.parse.get_raw")
    def test_key_set_in_the_single_key_cache_is_used(self, getRaw):
        cache["stark-public-key"] = self.keys[1].publicKey()
        self.assertEqual(verifyContent(CONTENT, self.signature), CONTENT)
        getRaw.assert_not_called()

    @patch("starkcore.utils.parse.get_raw")
    def test_key_pinned_after_a_fetch_is_used(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse([self.keys[0]])
        verifyContent(CONTENT, Ecdsa.sign(CONTENT, self.keys[0]).toBase64())
        cache["stark-public-key"] = self.keys[1].publicKey()
        self.assertEqual(verifyContent(CONTENT, self.signature), CONTENT)
        self.assertEqual(getRaw.call_count, 1)

    @patch("starkcore.utils.parse.get_raw")
    def test_get_public_key_returns_the_newest_key(self, getRaw):
        getRaw.return_value = fakePublicKeysResponse(self.keys)
        publicKey = starkcore.utils.parse._get_public_key(
            sdk_version="0.0.0",
            host=StarkHost.infra,
            api_version="v2",
            user=exampleProject,
            language="pt-BR",
            timeout=15,
        )
        self.assertEqual(publicKey.toPem(), self.keys[0].publicKey().toPem())


if __name__ == '__main__':
    main()

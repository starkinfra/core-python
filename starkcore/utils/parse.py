from json import loads, dumps
from numbers import Integral
from ellipticcurve import Ecdsa, PublicKey, Signature
from ..utils.cache import cache
from ..utils.api import from_api_json
from ..error import InvalidSignatureError, UnknownError
from .rest import get_raw


def parse_and_verify(content, signature, sdk_version, api_version, host, resource, user, language, timeout, key=None):
    content = verify(content, signature, sdk_version, api_version, host, user, language, timeout)
    json = loads(content, strict=False)
    if key:
        json = json[key]
    return from_api_json(resource=resource, json=json)


def verify(content, signature, sdk_version, api_version, host, user, language, timeout):
    try:
        signature = Signature.fromBase64(signature)
    except Exception:
        raise InvalidSignatureError("The provided signature is not valid")
    # fromBase64 unpacks r and s from any well-formed DER without checking their types
    if not isinstance(signature.r, Integral) or not isinstance(signature.s, Integral):
        raise InvalidSignatureError("The provided signature is not valid")

    cached = cache.get("stark-public-key")
    if cached and _is_signature_valid(content=content, signature=signature, public_key=cached):
        return content

    public_keys = _get_public_keys(
        sdk_version=sdk_version,
        host=host,
        api_version=api_version,
        user=user,
        language=language,
        timeout=timeout,
        refresh=True,
    )
    for public_key in public_keys:
        if _is_signature_valid(content=content, signature=signature, public_key=public_key):
            return content

    raise InvalidSignatureError("The provided signature and content do not match the public key")


def _is_signature_valid(content, signature, public_key):
    if Ecdsa.verify(message=content, signature=signature, publicKey=public_key):
        return True

    try:
        normalized = dumps(loads(content), sort_keys=True)
    except:
        return False

    if Ecdsa.verify(message=normalized, signature=signature, publicKey=public_key):
       return True
    return False


def _get_public_key(sdk_version, host, api_version, user, language, timeout, refresh=False):
    public_keys = list(_get_public_keys(
        sdk_version=sdk_version,
        host=host,
        api_version=api_version,
        user=user,
        language=language,
        timeout=timeout,
        refresh=refresh,
    ))
    return public_keys[0]


def _get_public_keys(sdk_version, host, api_version, user, language, timeout, refresh=False):
    # Only the newest usable key is cached, trusted without network until a verification fails and refetches.
    cached = cache.get("stark-public-key")
    if cached and not refresh:
        return [cached]

    return _iter_public_keys(
        sdk_version=sdk_version,
        host=host,
        api_version=api_version,
        user=user,
        language=language,
        timeout=timeout,
    )


def _iter_public_keys(sdk_version, host, api_version, user, language, timeout):
    response = get_raw(
        sdk_version=sdk_version,
        host=host,
        api_version=api_version,
        path="/public-key",
        user=user,
        language=language,
        timeout=timeout,
        query={"limit": 10}
    )
    try:
        body = response.json()
    except ValueError:
        raise UnknownError("The /public-key response is not valid JSON")
    if not isinstance(body, dict) or not isinstance(body.get("publicKeys"), list):
        raise UnknownError("The /public-key response has no list of publicKeys")
    pems = body["publicKeys"]
    is_first = True
    for pem in pems:
        public_key = _parse_public_key(pem)
        if public_key is None:
            continue
        if is_first:
            cache["stark-public-key"] = public_key
            is_first = False
        yield public_key
    if is_first:
        cache.pop("stark-public-key", None)


def _parse_public_key(pem_item):
    # ecdsa-python raises generic Exception/ValueError for a bad PEM and the list is external (KeyError/TypeError for a
    # malformed item). BaseException (KeyboardInterrupt, SystemExit) must still propagate.
    try:
        public_key = PublicKey.fromPem(pem_item["content"])
    except Exception:
        return None
    if public_key.curve.name != "secp256k1":
        return None
    return public_key

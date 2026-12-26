"""توقيع الحزم: Ed25519 على تجزئة الحمولة.

لماذا توقيع أصلًا: التجزئة تثبت أن الملف لم يتغيّر منذ بنائه، ولا تثبت من بناه.
من يستطيع كتابة ملف على القرص يستطيع إعادة حساب تجزئة مطابقة. التوقيع يجعل
التحقق ممكنًا بمفتاح عام وحده، فلا يحتاج من يتحقق إلى أي سر.

المفتاح الخاص لا يدخل المستودع ولا الرقعة ولا السجل:
    NABAA_SIGNING_KEY_FILE   مسار ملف مفتاح (0600)، أو
    NABAA_SIGNING_KEY        المفتاح نفسه base64 في البيئة
وغيابهما عطل معلن، لا تسجيل حزمة بلا توقيع.

صيغة المفتاح: 32 بايت (بذرة Ed25519) بترميز base64. ملف أو متغيّر واحد يكفي.
معرّف المفتاح = أول 16 حرفًا من SHA-256 للمفتاح العام، فيُعرف بأي مفتاح وُقّع
بلا نشر المفتاح الخاص.
"""

from __future__ import annotations

import base64
import hashlib
import os
import sys
from dataclasses import dataclass
from typing import Any


class SigningKeyMissing(RuntimeError):
    """لا مفتاح توقيع: لا تُسجَّل حزمة بلا توقيع، ولا يُخترع مفتاح صامت."""


class SignatureInvalid(ValueError):
    """توقيع لا يطابق الحمولة أو لا يطابق المفتاح المعلن."""


@dataclass(frozen=True)
class Signer:
    private_key: Any
    key_id: str

    def sign(self, checksum_hex: str) -> str:
        """يوقّع نص التجزئة (64 حرفًا) ويعيد التوقيع base64."""
        signature = self.private_key.sign(checksum_hex.encode("ascii"))
        return base64.b64encode(signature).decode("ascii")


def _filesystem_ignores_modes(directory: str) -> bool:
    """هل يتجاهل هذا النظام chmod؟ يُختبر بملف مؤقت، لا بالافتراض."""
    import tempfile

    try:
        with tempfile.NamedTemporaryFile(dir=directory, delete=True) as probe:
            os.chmod(probe.name, 0o600)
            return (os.stat(probe.name).st_mode & 0o777) != 0o600
    except OSError:
        return False


def _load_private_key() -> Any:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw = None
    path = os.environ.get("NABAA_SIGNING_KEY_FILE")
    if path:
        if not os.path.exists(path):
            raise SigningKeyMissing(f"ملف مفتاح التوقيع غير موجود: {path}")
        # مفتاح يقرأه غير مالكه ليس سرًا. نحاول ضبطه، ونرفض إن بقي مفتوحًا على
        # نظام ملفات يحترم الصلاحيات. بعض أنظمة الملفات (تركيبات fuse) تُبلّغ
        # 0755 دائمًا ولا تحترم chmod؛ هناك نقبل ونعلن التحذير بدل أن ننكر الواقع.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        mode = os.stat(path).st_mode & 0o777
        if mode & 0o077:
            if _filesystem_ignores_modes(os.path.dirname(path) or "."):
                print(
                    f"تحذير: نظام الملفات لا يحترم الصلاحيات ({oct(mode)})، "
                    f"وملف المفتاح {path} مقروء لغيره على هذا النظام. لا يُستخدم في النشر.",
                    file=sys.stderr,
                )
            else:
                raise SigningKeyMissing(
                    f"ملف مفتاح التوقيع مفتوح لغيره: {oct(mode)}. اضبطه على 0600."
                )
        with open(path, encoding="ascii") as handle:
            raw = handle.read().strip()
    else:
        raw = os.environ.get("NABAA_SIGNING_KEY")
    if not raw:
        raise SigningKeyMissing(
            "لا مفتاح توقيع: اضبط NABAA_SIGNING_KEY_FILE أو NABAA_SIGNING_KEY. "
            "الحزم لا تُسجَّل بلا توقيع."
        )
    try:
        seed = base64.b64decode(raw, validate=True)
    except Exception as error:  # noqa: BLE001
        raise SigningKeyMissing(f"مفتاح التوقيع ليس base64 صالحًا: {error}") from error
    if len(seed) != 32:
        raise SigningKeyMissing(f"مفتاح التوقيع يجب أن يكون 32 بايت، وجاء {len(seed)}")
    return Ed25519PrivateKey.from_private_bytes(seed)


def key_id_of(public_key: Any) -> str:
    raw = public_key.public_bytes_raw()
    return hashlib.sha256(raw).hexdigest()[:16]


def signer_from_env() -> Signer:
    private_key = _load_private_key()
    return Signer(private_key=private_key, key_id=key_id_of(private_key.public_key()))


def public_key_b64(signer: Signer) -> str:
    from cryptography.hazmat.primitives import serialization

    return base64.b64encode(
        signer.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
    ).decode("ascii")


def verify(public_key_b64_value: str, checksum_hex: str, signature_b64: str) -> bool:
    """يتحقق بمفتاح عام وحده. أي فشل في الترميز يعني توقيعًا غير صالح."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        public_key = Ed25519PublicKey.from_public_bytes(
            base64.b64decode(public_key_b64_value, validate=True)
        )
        public_key.verify(base64.b64decode(signature_b64, validate=True), checksum_hex.encode("ascii"))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def generate_key_file(path: str) -> str:
    """ينشئ مفتاحًا جديدًا ويكتبه 0600. يُستدعى مرة واحدة عند التهيئة، لا في كل تشغيل."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private_key = Ed25519PrivateKey.generate()
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(base64.b64encode(seed).decode("ascii"))
    return key_id_of(private_key.public_key())

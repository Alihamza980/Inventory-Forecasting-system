"""Product image upload with strict validation (type is detected from file CONTENT)."""
import uuid

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequestError
from app.models.catalog import Product
from app.models.user import User
from app.services import audit_service as audit


def detect_extension(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    return None


def _delete_file(name: str | None) -> None:
    if not name or "/" in name or "\\" in name or ".." in name:
        return
    path = settings.UPLOAD_DIR / name
    if path.is_file():
        path.unlink()


def save_product_image(db: Session, product: Product, content: bytes, actor: User) -> Product:
    if not content:
        raise BadRequestError("The uploaded file is empty")
    if len(content) > settings.MAX_IMAGE_MB * 1024 * 1024:
        raise BadRequestError(f"Image is too large (max {settings.MAX_IMAGE_MB} MB)")
    ext = detect_extension(content)
    if ext is None:
        raise BadRequestError("Only JPG, PNG or WEBP images are allowed")
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"p{product.product_id}_{uuid.uuid4().hex[:12]}.{ext}"      # never use the client's file name
    (settings.UPLOAD_DIR / name).write_bytes(content)
    old, product.image_path = product.image_path, name
    audit.add(db, actor, "upload_image", "product", product.product_id, {"file": name})
    db.commit()
    _delete_file(old)
    return product


def remove_product_image(db: Session, product: Product, actor: User) -> Product:
    old, product.image_path = product.image_path, None
    if old:
        audit.add(db, actor, "delete_image", "product", product.product_id)
    db.commit()
    _delete_file(old)
    return product

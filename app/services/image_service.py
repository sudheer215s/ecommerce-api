"""Image upload service for product images."""

import hashlib
import uuid
from io import BytesIO
from typing import BinaryIO

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException, UploadFile, status
from PIL import Image

from app.config import settings


class ImageService:
    """Service for image upload and management."""

    # Supported image formats
    SUPPORTED_FORMATS = {"jpeg", "jpg", "png", "webp"}

    # Max file size (5MB)
    MAX_FILE_SIZE = 5 * 1024 * 1024

    # Image dimensions
    THUMBNAIL_SIZE = (300, 300)
    MEDIUM_SIZE = (800, 800)
    LARGE_SIZE = (1600, 1600)

    def __init__(self):
        """Initialize image service with S3 client."""
        self.s3_client = None
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            self.s3_client = boto3.client(
                "s3",
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION,
            )

    def _validate_image(self, file: UploadFile) -> None:
        """
        Validate uploaded image.

        Args:
            file: Uploaded file

        Raises:
            HTTPException: If validation fails
        """
        # Check file size
        if file.size and file.size > self.MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File size exceeds {self.MAX_FILE_SIZE / 1024 / 1024}MB",
            )

        # Check content type
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be an image",
            )

        # Check format
        format_ext = file.content_type.split("/")[-1].lower()
        if format_ext not in self.SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported format. Supported: {', '.join(self.SUPPORTED_FORMATS)}",
            )

    def _generate_filename(self, original_filename: str, product_id: uuid.UUID) -> str:
        """
        Generate unique filename for uploaded image.

        Args:
            original_filename: Original filename
            product_id: Product ID

        Returns:
            Unique filename
        """
        # Get file extension
        ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else "jpg"

        # Generate unique name using hash
        unique_id = uuid.uuid4().hex[:8]
        hash_input = f"{product_id}{unique_id}{original_filename}".encode()
        file_hash = hashlib.md5(hash_input).hexdigest()[:12]

        return f"products/{product_id}/{file_hash}.{ext}"

    def _resize_image(
        self,
        image: Image.Image,
        size: tuple[int, int],
    ) -> BytesIO:
        """
        Resize image maintaining aspect ratio.

        Args:
            image: PIL Image
            size: Target size (width, height)

        Returns:
            Resized image as BytesIO
        """
        # Calculate new size maintaining aspect ratio
        image.thumbnail(size, Image.Resampling.LANCZOS)

        # Save to BytesIO
        output = BytesIO()
        image.save(output, format=image.format or "JPEG", quality=85, optimize=True)
        output.seek(0)

        return output

    async def upload_to_s3(
        self,
        file: UploadFile,
        product_id: uuid.UUID,
    ) -> str:
        """
        Upload image to S3.

        Args:
            file: Uploaded file
            product_id: Product ID

        Returns:
            Public URL of uploaded image

        Raises:
            HTTPException: If upload fails
        """
        if not self.s3_client or not settings.S3_BUCKET_NAME:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="S3 is not configured",
            )

        # Validate image
        self._validate_image(file)

        # Generate filename
        filename = self._generate_filename(file.filename or "image.jpg", product_id)

        try:
            # Read file
            contents = await file.read()

            # Open with PIL for processing
            image = Image.open(BytesIO(contents))

            # Convert RGBA to RGB if necessary
            if image.mode == "RGBA":
                image = image.convert("RGB")

            # Resize to large size
            resized = self._resize_image(image, self.LARGE_SIZE)

            # Upload to S3
            self.s3_client.upload_fileobj(
                resized,
                settings.S3_BUCKET_NAME,
                filename,
                ExtraArgs={
                    "ContentType": file.content_type or "image/jpeg",
                    "CacheControl": "max-age=31536000",  # 1 year
                },
            )

            # Generate public URL
            url = f"https://{settings.S3_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/{filename}"

            return url

        except ClientError as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload image: {str(e)}",
            ) from e
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid image file: {str(e)}",
            ) from e

    async def delete_from_s3(self, url: str) -> bool:
        """
        Delete image from S3.

        Args:
            url: Image URL

        Returns:
            True if deleted successfully

        Raises:
            HTTPException: If deletion fails
        """
        if not self.s3_client or not settings.S3_BUCKET_NAME:
            return False

        try:
            # Extract key from URL
            key = url.split(f"{settings.S3_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/")[-1]

            # Delete from S3
            self.s3_client.delete_object(
                Bucket=settings.S3_BUCKET_NAME,
                Key=key,
            )

            return True

        except ClientError as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to delete image: {str(e)}",
            ) from e

    def get_placeholder_url(self) -> str:
        """
        Get placeholder image URL.

        Returns:
            Placeholder URL
        """
        return "https://via.placeholder.com/800x800?text=No+Image"

    async def upload_multiple(
        self,
        files: list[UploadFile],
        product_id: uuid.UUID,
    ) -> list[str]:
        """
        Upload multiple images.

        Args:
            files: List of uploaded files
            product_id: Product ID

        Returns:
            List of uploaded image URLs

        Raises:
            HTTPException: If any upload fails
        """
        urls = []

        for file in files:
            url = await self.upload_to_s3(file, product_id)
            urls.append(url)

        return urls

    def validate_and_get_metadata(self, file: UploadFile) -> dict[str, any]:
        """
        Validate image and get metadata.

        Args:
            file: Uploaded file

        Returns:
            Image metadata

        Raises:
            HTTPException: If validation fails
        """
        self._validate_image(file)

        return {
            "filename": file.filename,
            "content_type": file.content_type,
            "size": file.size,
        }


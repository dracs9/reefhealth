from __future__ import annotations

from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.settings import get_settings


class S3Storage:
    """S3-compatible storage.

    Two clients: one for server-side I/O (``s3_endpoint_url``, e.g. ``s3:9000``
    inside docker) and one that signs URLs for browsers
    (``s3_public_endpoint_url``). The host is part of the signature, so a URL
    signed for the internal host would not work from the browser.
    """

    def __init__(self) -> None:
        s = get_settings()
        self.bucket = s.s3_bucket
        common = dict(
            aws_access_key_id=s.s3_access_key,
            aws_secret_access_key=s.s3_secret_key,
            region_name=s.s3_region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        self.client = boto3.client("s3", endpoint_url=s.s3_endpoint_url, **common)
        self.signer = boto3.client("s3", endpoint_url=s.s3_public_endpoint_url, **common)

    def ensure_bucket(self) -> None:
        """Create the bucket if needed and allow the frontend to upload/stream.

        Browsers POST uploads (with progress events, so a CORS preflight) and
        stream audio straight from the store, so the bucket needs a CORS rule
        for the frontend origin.
        """
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)
        self.client.put_bucket_cors(Bucket=self.bucket, CORSConfiguration={"CORSRules": [{
            "AllowedOrigins": [get_settings().frontend_origin],
            "AllowedMethods": ["GET", "POST", "HEAD"],
            "AllowedHeaders": ["*"],
            "ExposeHeaders": ["ETag", "Content-Range", "Accept-Ranges", "Content-Length"],
            "MaxAgeSeconds": 3600,
        }]})

    def presign_upload(self, key: str, max_bytes: int) -> tuple[str, dict[str, str]]:
        post = self.signer.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Conditions=[["content-length-range", 1, max_bytes]],
            ExpiresIn=3600,
        )
        return post["url"], {k: str(v) for k, v in post["fields"].items()}

    def presigned_get(self, key: str, expires_s: int = 3600) -> str:
        return self.signer.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_s
        )

    def size(self, key: str) -> int | None:
        try:
            return int(self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])
        except ClientError:
            return None

    def download_to(self, key: str, dest: Path) -> None:
        self.client.download_file(self.bucket, key, str(dest))

    def put_file(self, key: str, src: Path, content_type: str) -> None:
        self.client.upload_file(str(src), self.bucket, key,
                                ExtraArgs={"ContentType": content_type})

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get_bytes(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

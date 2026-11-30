"""Content-addressed object access with independent reader and writer identities."""

import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

BUCKET = "ekp-knowledge"
MAX_FILE = 512 * 1024
EXTRACTOR = "v1"


class Objects:
    def __init__(self, role="READ", bucket=BUCKET):
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=os.environ["EKP_S3_ENDPOINT"],
            aws_access_key_id=os.environ[f"EKP_S3_{role}_KEY"],
            aws_secret_access_key=os.environ[f"EKP_S3_{role}_SECRET"],
            region_name="us-east-1",
            config=Config(
                s3={"addressing_style": "path"}, retries={"total_max_attempts": 3, "mode": "standard"},
                connect_timeout=3, read_timeout=5,
            ),
        )

    def preserve(self, key, data):
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
        else:
            if self.read(key) != data:
                raise ValueError("Existing object failed integrity check")
            return
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def read(self, key):
        with self.client.get_object(Bucket=self.bucket, Key=key)["Body"] as body:
            data = body.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            raise ValueError("Object too large")
        return data

    def inventory(self):
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket)
        return {row["Key"] for page in pages for row in page.get("Contents", [])}

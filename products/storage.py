import os
import uuid
from io import BytesIO

import cloudinary
import cloudinary.uploader
import requests

from django.core.files import File
from django.core.files.storage import Storage


class CloudinaryMediaStorage(Storage):

    def _save(self, name, content):
        directory = name.rsplit("/", 1)[0] if "/" in name else "products"
        public_id = f"{directory}/{uuid.uuid4().hex}"

        content.seek(0)

        result = cloudinary.uploader.upload(
            content,
            public_id=public_id,
            resource_type="image",
            overwrite=False,
        )

        return result["public_id"]

    def _public_id(self, name):
        return os.path.splitext(name)[0]

    def _open(self, name, mode="rb"):
        response = requests.get(self.url(name), timeout=30)
        response.raise_for_status()
        return File(BytesIO(response.content), name=name)

    def delete(self, name):
        cloudinary.uploader.destroy(
            self._public_id(name),
            resource_type="image",
        )

    def exists(self, name):
        return False

    def url(self, name):
        return cloudinary.CloudinaryImage(
            self._public_id(name)
        ).build_url(secure=True)

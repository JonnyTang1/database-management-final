"""POST /api/uploads/：上傳一張照片並回傳儲存路徑（見 docs/frontend-api.md §13）。

前端先上傳檔案取得 photo_url，再把路徑陣列（photo_urls）隨表單送出，
對應 TICKET_PHOTO / RESULT_PHOTO / LOG_PHOTO 的 photo_url VARCHAR(255)。
"""

import os
import uuid

from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_SIZE = 10 * 1024 * 1024  # 10 MB
CATEGORIES = {"tickets", "results", "logs"}


class UploadView(APIView):
    # 未登入者可以匿名回報問題，因此也能上傳回報照片（僅限 tickets 類別）
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"detail": "請選擇要上傳的檔案。"})
        ext = os.path.splitext(upload.name)[1].lower()
        if ext not in ALLOWED_EXTS:
            raise ValidationError({"detail": f"不支援的檔案格式：{upload.name}（僅接受 jpg / jpeg / png / gif / webp）"})
        if upload.size > MAX_SIZE:
            raise ValidationError({"detail": f"檔案過大：{upload.name}（上限 10 MB）"})
        category = request.data.get("category", "")
        if category not in CATEGORIES:
            category = "misc"
        if not request.user.is_authenticated:
            category = "tickets"
        name = default_storage.save(
            f"uploads/{category}/{timezone.localdate():%Y/%m}/{uuid.uuid4().hex}{ext}", upload
        )
        return Response({"photo_url": default_storage.url(name)})

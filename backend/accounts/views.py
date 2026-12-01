"""維護人員與服務範圍 API（掛在 /api/accounts/）。端點與 docs/frontend-api.md §12 一致。"""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsBusinessAdmin, IsWorker, get_or_404

from .models import Worker
from .serializers import worker_list_data
from .services import replace_worker_areas, unlock_worker_area


def _worker_response(worker_id):
    return Response(worker_list_data(Worker.objects.filter(pk=worker_id))[0])


class WorkerListView(APIView):
    """GET ?zipcode=（管理員）：Worker[]。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request):
        queryset = Worker.objects.all()
        zipcode = request.query_params.get("zipcode", "").strip()
        if zipcode:
            queryset = queryset.filter(areas__zipcode_id=zipcode).distinct()
        return Response(worker_list_data(queryset.order_by("user__name", "user_id")))


class WorkerDetailView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request, user_id):
        get_or_404(Worker.objects, "找不到維護人員資料。", pk=user_id)
        return _worker_response(user_id)


class MyAreaView(APIView):
    """GET 維護人員讀自己的資料；PUT {zipcodes} 自行設定（area_source = admin 時 403）。"""

    permission_classes = [IsAuthenticated, IsWorker]

    def get(self, request):
        get_or_404(Worker.objects, "找不到維護人員資料。", pk=request.user.pk)
        return _worker_response(request.user.pk)

    def put(self, request):
        replace_worker_areas(actor=request.user, worker_id=request.user.pk, data=request.data, by_admin=False)
        return _worker_response(request.user.pk)


class WorkerAreaView(APIView):
    """GET 查詢；PUT {zipcodes}（管理員）：指定範圍並鎖定維護人員自行修改。"""

    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request, user_id):
        get_or_404(Worker.objects, "找不到維護人員資料。", pk=user_id)
        return _worker_response(user_id)

    def put(self, request, user_id):
        replace_worker_areas(actor=request.user, worker_id=user_id, data=request.data, by_admin=True)
        return _worker_response(user_id)


class WorkerAreaUnlockView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def post(self, request, user_id):
        unlock_worker_area(worker_id=user_id)
        return _worker_response(user_id)

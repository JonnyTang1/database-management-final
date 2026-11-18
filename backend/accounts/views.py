from django.shortcuts import get_object_or_404
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User, Worker
from .serializers import WorkerSerializer
from .services import replace_worker_areas


class IsWorker(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_active and request.user.role == User.Role.WORKER


class IsBusinessAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.is_active and request.user.role == User.Role.ADMIN


class MyWorkerView(APIView):
    permission_classes = [IsAuthenticated, IsWorker]

    def get(self, request):
        worker = get_object_or_404(Worker.objects.select_related("user"), pk=request.user.pk)
        return Response(WorkerSerializer(worker).data)


class MyWorkerAreasView(MyWorkerView):
    def put(self, request):
        return Response(replace_worker_areas(actor=request.user, worker_id=request.user.pk, data=request.data, by_admin=False))


class AdminWorkerView(APIView):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]

    def get(self, request, user_id):
        worker = get_object_or_404(Worker.objects.select_related("user"), pk=user_id)
        return Response(WorkerSerializer(worker).data)


class AdminWorkerAreasView(AdminWorkerView):
    def put(self, request, user_id):
        return Response(replace_worker_areas(actor=request.user, worker_id=user_id, data=request.data, by_admin=True))

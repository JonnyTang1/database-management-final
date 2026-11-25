from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .models import SpeciesTrait, Tree, Zipcode
from .serializers import SpeciesTraitSerializer, TreeSerializer, ZipcodeSerializer
from .services import deactivate_tree


class ZipcodeListView(generics.ListAPIView):
    serializer_class = ZipcodeSerializer

    def get_queryset(self):
        queryset = Zipcode.objects.all()
        borough = self.request.query_params.get("borough", "").strip()
        return queryset.filter(borough__iexact=borough) if borough else queryset


class ZipcodeDetailView(generics.RetrieveAPIView):
    queryset = Zipcode.objects.all()
    serializer_class = ZipcodeSerializer


class SpeciesTraitListView(generics.ListAPIView):
    serializer_class = SpeciesTraitSerializer

    def get_queryset(self):
        queryset = SpeciesTrait.objects.all()
        search = self.request.query_params.get("search", "").strip()
        return queryset.filter(spc_common__icontains=search) if search else queryset


class SpeciesTraitDetailView(generics.RetrieveAPIView):
    queryset = SpeciesTrait.objects.all()
    serializer_class = SpeciesTraitSerializer


class IsAdminForWrites(BasePermission):
    def has_permission(self, request, view):
        return request.method in ("GET", "HEAD", "OPTIONS") or request.user.role == User.Role.ADMIN


class TreePagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100


def boolean_query_param(request, name, default=None):
    value = request.query_params.get(name)
    if value is None:
        return default
    if value.lower() not in ("true", "false"):
        raise ValidationError({name: "請使用 true 或 false。"})
    return value.lower() == "true"


class TreeListCreateView(generics.ListCreateAPIView):
    serializer_class = TreeSerializer
    permission_classes = [IsAuthenticated, IsAdminForWrites]
    pagination_class = TreePagination

    def get_queryset(self):
        active = boolean_query_param(self.request, "is_active", default=True)
        if not active and self.request.user.role != User.Role.ADMIN:
            raise PermissionDenied("只有管理員可以查詢已停用的路樹。")
        queryset = Tree.objects.select_related("zipcode", "species").filter(is_active=active)
        for param, field in (
            ("zipcode", "zipcode_id"), ("borough", "zipcode__borough__iexact"), ("species", "species_id"),
            ("status", "status"), ("health", "health"),
        ):
            value = self.request.query_params.get(param)
            if value is not None:
                queryset = queryset.filter(**{field: value})
        adoption_open = boolean_query_param(self.request, "adoption_open")
        if adoption_open is not None:
            queryset = queryset.filter(adoption_open=adoption_open)
        return queryset

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            if Tree.objects.filter(pk=serializer.validated_data["tree_id"]).exists():
                raise ValidationError({"tree_id": ["路樹編號已存在。"]})
            raise


class TreeDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminForWrites]

    def get(self, request, pk):
        queryset = Tree.objects.select_related("zipcode", "species")
        if request.user.role != User.Role.ADMIN:
            queryset = queryset.filter(is_active=True)
        return Response(TreeSerializer(get_object_or_404(queryset, pk=pk)).data)

    def patch(self, request, pk):
        # Lock the same row used by deactivation, avoiding stale state overwrites.
        with transaction.atomic():
            tree = get_object_or_404(Tree.objects.select_for_update(), pk=pk)
            serializer = TreeSerializer(tree, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)


class TreeDeactivateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminForWrites]

    def post(self, request, pk):
        return Response(TreeSerializer(deactivate_tree(pk)).data, status=status.HTTP_200_OK)

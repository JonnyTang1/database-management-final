from rest_framework import generics

from .models import SpeciesTrait, Zipcode
from .serializers import SpeciesTraitSerializer, ZipcodeSerializer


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

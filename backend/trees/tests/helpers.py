from django.contrib.auth import get_user_model

from trees.models import District, Road, Species, Tree


def make_user(username="user", staff=False):
    return get_user_model().objects.create_user(username, password="pw", is_staff=staff)


def make_tree(code="T00001", **kwargs):
    district, _ = District.objects.get_or_create(name="大安區", defaults={"code": "D01"})
    road, _ = Road.objects.get_or_create(district=district, name="仁愛路四段")
    species, _ = Species.objects.get_or_create(common_name="樟樹")
    return Tree.objects.create(code=code, road=road, species=species, **kwargs)

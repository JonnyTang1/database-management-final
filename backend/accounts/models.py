"""USERS / WORKER / WORKER_AREA（見資料字典）。

USERS 是自訂的 Django 使用者模型（settings.AUTH_USER_MODEL = "accounts.User"），
與 Django 預設 User 的差異：
- 主鍵為 user_id（INT 自動遞增），資料表名稱為 users
- 不使用 username / first_name / last_name，改以 email 登入、name 存放姓名
- 以 role（general / worker / admin）與 account_status（active / disabled）取代
  is_staff / is_superuser / is_active 三個欄位；這三者保留為唯讀屬性，供 Django 內建
  的登入與管理後台使用
- 不繼承 PermissionsMixin（沒有 groups / user_permissions 關聯表），權限一律依 role 判斷
- 另外保留 Django 驗證必需的 password（雜湊後）與 last_login 兩個欄位
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("email 為必填")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", User.Role.GENERAL)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields["role"] = User.Role.ADMIN
        extra_fields.setdefault("account_status", User.AccountStatus.ACTIVE)
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser):
    class Role(models.TextChoices):
        GENERAL = "general", "一般使用者"
        WORKER = "worker", "維護人員"
        ADMIN = "admin", "管理員"

    class AccountStatus(models.TextChoices):
        ACTIVE = "active", "啟用"
        DISABLED = "disabled", "停用"

    user_id = models.AutoField("使用者編號", primary_key=True)
    name = models.CharField("姓名", max_length=50)
    email = models.EmailField("電子郵件", max_length=100, unique=True)
    role = models.CharField("角色", max_length=10, choices=Role.choices, default=Role.GENERAL)
    account_status = models.CharField(
        "帳號狀態", max_length=10, choices=AccountStatus.choices, default=AccountStatus.ACTIVE
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        db_table = "users"
        verbose_name = "使用者"
        verbose_name_plural = "使用者"
        constraints = [
            models.CheckConstraint(condition=Q(role__in=["general", "worker", "admin"]), name="users_role_valid"),
            models.CheckConstraint(
                condition=Q(account_status__in=["active", "disabled"]), name="users_account_status_valid"
            ),
        ]

    def __str__(self):
        return f"{self.name} <{self.email}>"

    # ---- Django 驗證 / 管理後台需要的屬性，由 role 與 account_status 推導 ----
    @property
    def is_active(self):
        return self.account_status == self.AccountStatus.ACTIVE

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_staff(self):
        return self.is_admin

    @property
    def is_superuser(self):
        return self.is_admin

    def has_perm(self, perm, obj=None):
        return self.is_active and self.is_admin

    def has_perms(self, perm_list, obj=None):
        return all(self.has_perm(p, obj) for p in perm_list)

    def has_module_perms(self, app_label):
        return self.is_active and self.is_admin

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name


class Worker(models.Model):
    """維護人員的補充資料；USERS 的子類別（共用主鍵 user_id）。"""

    class EmploymentType(models.TextChoices):
        STAFF = "staff", "正式"
        CONTRACTED = "contracted", "額外聘請"

    class AreaSource(models.TextChoices):
        SELF = "self", "自行設定"
        ADMIN = "admin", "管理員指定"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="user_id",
        related_name="worker_profile",
        verbose_name="維護人員",
    )
    employment_type = models.CharField("聘用類型", max_length=12, choices=EmploymentType.choices)
    area_source = models.CharField(
        "服務範圍來源", max_length=5, choices=AreaSource.choices, default=AreaSource.SELF
    )
    area_set_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="area_set_by",
        related_name="+",
        verbose_name="指定範圍的管理員",
    )
    area_set_at = models.DateTimeField("服務範圍最後設定時間", null=True, blank=True)

    class Meta:
        db_table = "worker"
        verbose_name = "維護人員"
        verbose_name_plural = "維護人員"
        constraints = [
            models.CheckConstraint(
                condition=Q(employment_type__in=["staff", "contracted"]), name="worker_employment_type_valid"
            ),
            models.CheckConstraint(condition=Q(area_source__in=["self", "admin"]), name="worker_area_source_valid"),
            # area_source = self 時 area_set_by 必須為 NULL
            models.CheckConstraint(
                condition=Q(area_source="admin") | Q(area_set_by__isnull=True),
                name="worker_self_area_has_no_setter",
            ),
        ]

    def __str__(self):
        return str(self.user)


class WorkerArea(models.Model):
    """維護人員目前可服務的郵遞區號（多值屬性）；主鍵 (user_id, zipcode)。"""

    pk = models.CompositePrimaryKey("user", "zipcode")
    user = models.ForeignKey(
        Worker, on_delete=models.CASCADE, db_column="user_id", related_name="areas", verbose_name="維護人員"
    )
    zipcode = models.ForeignKey(
        "trees.Zipcode", on_delete=models.PROTECT, db_column="zipcode", verbose_name="郵遞區號"
    )

    class Meta:
        db_table = "worker_area"
        verbose_name = "維護範圍"
        verbose_name_plural = "維護範圍"

    def __str__(self):
        return f"{self.user_id} - {self.zipcode_id}"

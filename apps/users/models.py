from datetime import datetime
import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from phonenumber_field.modelfields import PhoneNumberField
from .constants import ROLE_CHOICES
from django.utils.translation import gettext_lazy as _
from django.utils import timezone

class CustomUser(AbstractUser):
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    email = models.EmailField(max_length=100,
                              blank=False,
                              null=False,
                              help_text= _('Required. 100 characters or fewer.')
                              )
    phone_number = PhoneNumberField(null = True, blank = True)
    full_name = models.CharField(max_length=225)
    token_version = models.PositiveIntegerField(default=0)

    def is_master(self):
        return self.role == "MASTER"

    def is_trader(self):
        return self.role == "TRADER"

    def is_client(self):
        return self.role == "CLIENT"

    def __str__(self):
        return f"{self.username} | {self.full_name}"

class MasterProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role': 'MASTER'}, related_name='master_profile')

    def __str__(self):
        return f"{self.user.username}"

class TraderProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role__in': ['MASTER','TRADER']}, related_name='trader_profile')
    master = models.ForeignKey(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role': 'MASTER'}, related_name='traders')

    def __str__(self):
        return f"{self.user.full_name} (Trader of {self.master.username})"

class ClientProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role': 'CLIENT'}, related_name='client_profile')
    master = models.ForeignKey(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role': 'MASTER'}, related_name='clients')
    pan_number = models.CharField(max_length=10)
    dob = models.DateField()
    is_active = models.BooleanField(default=False)
    broker_name = models.CharField(max_length=25)
    broker_client_code = models.CharField(max_length=50)
    broker_details_extra_fields = models.JSONField(default=dict, blank=True)
    last_endpoint_status = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['broker_client_code','master'], name='unique_broker_client_code_per_master')]

    def __str__(self):
        return f"{self.user.full_name} (Client of {self.master.username})"
    
    def update_last_endpoint_status(self, endpoint: str, status: bool, error_type:str = "", message: str = "", update_time: bool = True):
        """
        Update the status info for a specific endpoint (e.g., "authentication", "order_book").

        Args:
            endpoint (str): The endpoint key to update.
            status (bool): True for success, False for failure.
            message (str): Optional message or error detail.
            update_time (bool): Whether to update the 'last_success_at' timestamp.
        """

        if not isinstance(self.last_endpoint_status, dict):
            self.last_endpoint_status = {}

        if endpoint not in self.last_endpoint_status:
            self.last_endpoint_status[endpoint] = {}

        self.last_endpoint_status[endpoint]["status"] = status

        if error_type:
            self.last_endpoint_status[endpoint]["error_type"] = error_type

        if message:
            self.last_endpoint_status[endpoint]["message"] = message

        if status and update_time:
            self.last_endpoint_status[endpoint]["last_success_at"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S%z")


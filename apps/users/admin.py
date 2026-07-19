from django.contrib import admin
from .models import CustomUser, MasterProfile, TraderProfile, ClientProfile
from django.contrib.auth.admin import UserAdmin

# Register your models here.

class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Role', {'fields': ('role',)}),
        ('Full Name', {'fields': ('full_name',)}),
        ('Phone Number', {'fields': ('phone_number',)}),
    )
    readonly_fields = ('id',)
    list_display = ('username', 'full_name', 'email', 'role', 'is_staff', 'phone_number','id')

admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(MasterProfile)
admin.site.register(TraderProfile)

class ClientProfileAdmin(admin.ModelAdmin):
    readonly_fields = ('id',)
admin.site.register(ClientProfile, ClientProfileAdmin)

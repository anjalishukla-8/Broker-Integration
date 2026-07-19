from rest_framework.permissions import BasePermission

class IsMaster(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "MASTER"

class IsTrader(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "TRADER"

class IsClient(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == "CLIENT"

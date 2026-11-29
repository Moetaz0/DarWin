from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework_simplejwt.authentication import JWTAuthentication


class IsLandlordOrReadOnly(BasePermission):
    message = "Only landlords can create or modify buildings."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if not isinstance(request.successful_authenticator, JWTAuthentication):
            self.message = "A valid JWT is required to modify buildings."
            return False
        if not request.user.is_authenticated or request.user.role != "landlord":
            self.message = "Only landlords can create or modify buildings."
            return False
        return True

    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or obj.landlord_id == request.user.id

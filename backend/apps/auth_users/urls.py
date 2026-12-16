from django.urls import path
from .views import (
    ChangePasswordView,
    LoginView,
    MeView,
    UserDetailView,
    UserResetPasswordView,
    UserStatusView,
    UsersListCreateView,
)

urlpatterns = [
    path('auth/login', LoginView.as_view()),
    path('auth/me', MeView.as_view()),
    path('auth/change-password', ChangePasswordView.as_view()),
    path('users', UsersListCreateView.as_view()),
    path('users/<int:user_id>', UserDetailView.as_view()),
    path('users/<int:user_id>/status', UserStatusView.as_view()),
    path('users/<int:user_id>/reset-password', UserResetPasswordView.as_view()),
]

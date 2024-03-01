"""Authentication endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_auth_service, get_current_active_user
from app.models.user import User
from app.schemas.user import (
    RefreshTokenRequest,
    Token,
    UserCreate,
    UserLogin,
    UserResponse,
    UserLogin,
)
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description="Create a new user account with email and password",
)
async def register(
    user_data: UserCreate,
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """
    Register a new user.

    - **email**: Valid email address (must be unique)
    - **full_name**: User's full name
    - **password**: Password (minimum 8 characters)

    Returns the created user object.
    """
    try:
        user = await auth_service.register_user(user_data)
        logger.info(f"User registered successfully: {user.email}")
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during user registration: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during registration",
        ) from e


@router.post(
    "/login",
    response_model=Token,
    summary="User login",
    description="Authenticate user and receive access and refresh tokens",
)
async def login(
    login_data: UserLogin,
    auth_service: AuthService = Depends(get_auth_service),
) -> Token:
    """
    Authenticate user and generate JWT tokens.

    - **email**: User's email address
    - **password**: User's password

    Returns access token (30 min) and refresh token (7 days).
    """
    try:
        tokens = await auth_service.login(login_data)
        logger.info(f"User logged in successfully: {login_data.email}")
        return tokens
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during user login: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during login",
        ) from e


@router.post(
    "/refresh",
    response_model=Token,
    summary="Refresh access token",
    description="Generate new access token using refresh token",
)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> Token:
    """
    Refresh access token.

    - **refresh_token**: Valid refresh token

    Returns new access and refresh tokens.
    """
    try:
        tokens = await auth_service.refresh_access_token(refresh_data.refresh_token)
        logger.info("Access token refreshed successfully")
        return tokens
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error refreshing token: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while refreshing token",
        ) from e


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user",
    description="Get the profile of the currently authenticated user",
)
async def get_me(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """
    Get current user profile.

    Requires authentication via Bearer token.
    Returns the authenticated user's profile information.
    """
    return current_user




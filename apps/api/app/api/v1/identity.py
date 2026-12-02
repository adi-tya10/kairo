from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from supabase import Client

from apps.api.app.core.database import get_db
from apps.api.app.core.logging import get_logger
from apps.api.app.core.security import create_access_token, get_current_user, require_org_admin
from apps.api.app.services.email_service import EmailService
from apps.api.app.services.gdpr_erasure import GDPRErasureService
from apps.api.app.services.identity_service import IdentityService
from packages.schemas.identity import (
    Device,
    DeviceEnrollRequest,
    ExternalIdentity,
    IdentityLinkRequest,
    Invitation,
    InvitationAccept,
    InvitationCreate,
    Team,
    TeamCreate,
    UserIdentityContextResponse,
)
from packages.schemas.permissions import UserPermissionProfile

logger = get_logger("kairo.api.identity")
router = APIRouter(prefix="", tags=["Enterprise Identity & Provisioning"])


def _rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    return []


# =============================================================================
# 1. Full Authorized Identity Context (/me/context & /identity/me)
# =============================================================================

@router.get("/me/context", response_model=UserIdentityContextResponse, status_code=status.HTTP_200_OK)
@router.get("/identity/me", response_model=UserIdentityContextResponse, status_code=status.HTTP_200_OK)
async def get_current_user_identity_context(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
    device_id: str | None = Query(None),
) -> UserIdentityContextResponse:
    """
    Returns complete authorized runtime context (Org, Teams, Role, Device, Tool Links).
    Used by Desktop HUD to display employee work assignments without manual entry.
    """
    return IdentityService.get_user_identity_context(
        user_id=profile.user_id,
        organization_id=profile.organization_id,
        device_id=device_id,
    )


# =============================================================================
# 2. Teams Management
# =============================================================================

@router.post("/identity/teams", response_model=Team, status_code=status.HTTP_201_CREATED)
async def create_team(
    team_in: TeamCreate,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
) -> Team:
    return IdentityService.create_team(
        organization_id=profile.organization_id,
        name=team_in.name,
        description=team_in.description,
    )


@router.get("/identity/teams", response_model=list[Team], status_code=status.HTTP_200_OK)
async def list_teams(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> list[Team]:
    return IdentityService.list_teams(profile.organization_id)


class AddTeamMemberRequest(BaseModel):
    user_id: str


@router.post("/identity/teams/{team_id}/members", status_code=status.HTTP_200_OK)
async def add_member_to_team(
    team_id: str,
    body: AddTeamMemberRequest,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
) -> dict[str, str]:
    IdentityService.add_user_to_team(profile.organization_id, team_id, body.user_id)
    return {"status": "success", "message": f"User {body.user_id} added to team {team_id}"}


# =============================================================================
# 3. Employee Invitations & Provisioning
# =============================================================================

@router.post("/identity/invitations", response_model=Invitation, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    inv_in: InvitationCreate,
    background_tasks: BackgroundTasks,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
) -> Invitation:
    invitation = IdentityService.create_invitation(
        organization_id=profile.organization_id,
        email=inv_in.email,
        name=inv_in.name,
        team_id=inv_in.team_id,
        role=inv_in.role,
        allowed_repos=inv_in.allowed_repos or profile.allowed_repo_ids,
    )

    # Determine team name for email context
    team_name: str | None = None
    if inv_in.team_id:
        teams = IdentityService.list_teams(profile.organization_id)
        for t in teams:
            if t.id == inv_in.team_id:
                team_name = t.name
                break

    # Dispatch email in background task (non-blocking for API caller)
    background_tasks.add_task(
        EmailService.send_invitation_email,
        to_email=invitation.email,
        recipient_name=invitation.name,
        organization_id=profile.organization_id,
        team_name=team_name,
        role=invitation.role.value if hasattr(invitation.role, "value") else str(invitation.role),
        invite_token=invitation.token,
    )

    return invitation


@router.get("/identity/invitations", response_model=list[Invitation], status_code=status.HTTP_200_OK)
async def list_invitations(
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
) -> list[Invitation]:
    return IdentityService.list_invitations(profile.organization_id)


@router.post("/identity/invitations/accept", status_code=status.HTTP_200_OK)
async def accept_invitation(body: InvitationAccept) -> dict[str, Any]:
    try:
        user = IdentityService.accept_invitation(body.token, body.name, body.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    token = create_access_token({
        "sub": user["user_id"],
        "email": user["email"],
        "name": user["name"],
        "org_id": user["organization_id"],
        "is_org_admin": user["is_org_admin"],
        "allowed_repos": user["allowed_repos"],
    })

    return {
        "status": "success",
        "access_token": token,
        "token_type": "bearer",
        "user": user,
    }


# =============================================================================
# 4. Organization Members Directory
# =============================================================================

@router.get("/identity/members", status_code=status.HTTP_200_OK)
async def list_organization_members(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
    db: Annotated[Client, Depends(get_db)] = None,
) -> list[dict[str, Any]]:
    members = []
    if db:
        try:
            res = db.table("users").select("*").eq("organization_id", profile.organization_id).execute()
            perms_res = db.table("user_repo_permissions").select("user_id, repo_id").eq("organization_id", profile.organization_id).execute()
            repos_by_user: dict[str, list[str]] = {}
            for p in _rows(perms_res.data):
                repos_by_user.setdefault(str(p.get("user_id", "")), []).append(str(p.get("repo_id", "")))
            for u in _rows(res.data):
                uid = str(u["id"])
                teams = IdentityService.get_user_teams(profile.organization_id, uid)
                ext = IdentityService.list_external_identities(profile.organization_id, uid)
                members.append({
                    "user_id": uid,
                    "name": u.get("full_name") or u.get("name") or "Employee",
                    "email": u.get("email", ""),
                    "role": "ADMIN" if u.get("is_org_admin") else "DEVELOPER",
                    "is_org_admin": bool(u.get("is_org_admin", False)),
                    "allowed_repos": repos_by_user.get(uid, []),
                    "status": u.get("status") or "ACTIVE",
                    "teams": teams,
                    "external_identities": ext,
                })
            if members:
                return members
        except Exception as e:
            logger.warning(f"Failed to fetch organization members from database: {e}", exc_info=True)

    # Fallback to in-memory store
    for u in IdentityService._mem_users.values():
        if u.get("organization_id") == profile.organization_id:
            uid = str(u["user_id"])
            teams = IdentityService.get_user_teams(profile.organization_id, uid)
            ext = IdentityService.list_external_identities(profile.organization_id, uid)
            members.append({
                "user_id": uid,
                "name": u.get("name", "Employee"),
                "email": u.get("email", ""),
                "role": u.get("role", "DEVELOPER"),
                "is_org_admin": u.get("is_org_admin", False),
                "allowed_repos": u.get("allowed_repos", []),
                "status": u.get("status", "ACTIVE"),
                "teams": teams,
                "external_identities": ext,
            })
    return members


class UpdateMemberStatusRequest(BaseModel):
    status: Literal["ACTIVE", "OFFBOARDED", "DEACTIVATED", "SUSPENDED"]


@router.patch("/identity/members/{user_id}/status", status_code=status.HTTP_200_OK)
async def update_member_status(
    user_id: str,
    body: UpdateMemberStatusRequest,
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
    db: Annotated[Client, Depends(get_db)] = None,
) -> dict[str, str]:
    if not profile.is_org_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin permissions required.")

    updated_in_db = False
    if db:
        try:
            res = db.table("users").update({"status": body.status}).eq("organization_id", profile.organization_id).eq("id", user_id).execute()
            if _rows(res.data):
                updated_in_db = True
        except Exception as e:
            logger.warning(f"Failed to update user status column in database: {e}")
            try:
                exists = db.table("users").select("id").eq("organization_id", profile.organization_id).eq("id", user_id).execute()
                if _rows(exists.data):
                    updated_in_db = True
            except Exception as check_err:
                logger.error(f"Failed to verify user existence in database: {check_err}", exc_info=True)

        if updated_in_db and body.status in {"OFFBOARDED", "DEACTIVATED", "SUSPENDED"}:
            try:
                db.table("devices").update({"status": "REVOKED"}).eq("organization_id", profile.organization_id).eq("user_id", user_id).execute()
            except Exception as dev_err:
                logger.warning(f"Failed to revoke user devices in database: {dev_err}")

    updated_in_mem = False
    for u in IdentityService._mem_users.values():
        if u.get("user_id") == user_id and u.get("organization_id") == profile.organization_id:
            u["status"] = body.status
            updated_in_mem = True

    if (updated_in_db or updated_in_mem) and body.status in {"OFFBOARDED", "DEACTIVATED", "SUSPENDED"}:
        for d in IdentityService._mem_devices.get(profile.organization_id, []):
            if d.get("user_id") == user_id:
                d["status"] = "REVOKED"

    if updated_in_db or updated_in_mem:
        return {"status": "success", "message": f"User status updated to {body.status}"}

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")


@router.delete("/identity/members/{user_id}/erasure", status_code=status.HTTP_200_OK)
async def erase_member_gdpr(
    user_id: str,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
    db: Annotated[Client, Depends(get_db)],
) -> dict[str, Any]:
    """Admin-only GDPR right-to-delete cascade erasure & anonymization for a tenant member."""
    return GDPRErasureService.erase_user_data(profile.organization_id, user_id, db=db)


# =============================================================================
# 5. Device Enrollment & Revocation
# =============================================================================

@router.post("/identity/devices/enroll", response_model=Device, status_code=status.HTTP_201_CREATED)
async def enroll_device(
    dev_in: DeviceEnrollRequest,
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> Device:
    return IdentityService.enroll_device(
        user_id=profile.user_id,
        organization_id=profile.organization_id,
        device_name=dev_in.device_name,
        platform=dev_in.platform,
        app_version=dev_in.app_version,
    )


@router.get("/identity/devices", response_model=list[Device], status_code=status.HTTP_200_OK)
async def list_devices(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> list[Device]:
    return IdentityService.list_devices(
        organization_id=profile.organization_id,
        user_id=profile.user_id if not profile.is_org_admin else None,
    )


@router.post("/identity/devices/{device_id}/revoke", status_code=status.HTTP_200_OK)
async def revoke_device(
    device_id: str,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
) -> dict[str, str]:
    success = IdentityService.revoke_device(profile.organization_id, device_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    return {"status": "success", "message": f"Device {device_id} revoked successfully."}


# =============================================================================
# 6. External Tool Identity Links
# =============================================================================

@router.post("/identity/links", response_model=ExternalIdentity, status_code=status.HTTP_201_CREATED)
async def link_external_identity(
    link_in: IdentityLinkRequest,
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> ExternalIdentity:
    if not profile.is_org_admin and link_in.user_id != profile.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization admins can link external identities for other users.",
        )
    return IdentityService.link_external_identity(
        user_id=link_in.user_id,
        organization_id=profile.organization_id,
        provider=link_in.provider,
        external_user_id=link_in.external_user_id,
        external_username=link_in.external_username,
        external_email=link_in.external_email,
    )


@router.get("/identity/links", response_model=list[ExternalIdentity], status_code=status.HTTP_200_OK)
async def list_external_identities(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> list[ExternalIdentity]:
    return IdentityService.list_external_identities(profile.organization_id)


# =============================================================================
# 7. Authorization Code Handshake (Deep Link Loopback)
# =============================================================================

@router.post("/identity/auth/device-code", status_code=status.HTTP_200_OK)
async def create_device_authorization_code(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
) -> dict[str, str]:
    code = IdentityService.create_authorization_code(profile.user_id, profile.organization_id)
    return {"code": code}


class ExchangeCodeRequest(BaseModel):
    code: str


@router.post("/identity/auth/exchange-code", status_code=status.HTTP_200_OK)
async def exchange_device_authorization_code(body: ExchangeCodeRequest) -> dict[str, Any]:
    record = IdentityService.exchange_authorization_code(body.code)
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired authorization code.")

    user_id = record["user_id"]
    org_id = record["organization_id"]
    ctx = IdentityService.get_user_identity_context(user_id=user_id, organization_id=org_id)

    token = create_access_token({
        "sub": user_id,
        "org_id": org_id,
        "email": ctx.email or f"{user_id}@{org_id}.com",
        "is_org_admin": ctx.role == "ADMIN",
        "allowed_repos": ctx.allowed_repos,
    })

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user_id,
        "organization_id": org_id,
    }

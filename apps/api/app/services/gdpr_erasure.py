"""
KAIRO GDPR / Right-to-Delete Erasure Service.
Removes or anonymizes user PII across PostgreSQL and Neo4j within tenant scope.
"""
from typing import Any

from apps.api.app.core.database import get_neo4j_driver, get_supabase_client
from apps.api.app.core.errors import ResourceNotFoundError
from apps.api.app.core.logging import get_logger

logger = get_logger("kairo.services.gdpr_erasure")


class GDPRErasureService:
    """Tenant-scoped cascade deletion and PII anonymization service."""

    @staticmethod
    def erase_user_data(organization_id: str, user_id: str, db: Any = None) -> dict[str, Any]:
        """
        Deletes user-owned sessions/devices/links/permissions and anonymizes the user record
        for `user_id` strictly scoped to `organization_id`.
        Raises ResourceNotFoundError (404) if target user does not belong to `organization_id`.
        """
        client = db or get_supabase_client()
        from apps.api.app.services.identity_service import IdentityService

        # 0. Verify target user exists inside caller's organization_id (prevents cross-tenant IDOR)
        in_db = False
        if client:
            try:
                u_res = (
                    client.table("users")
                    .select("id")
                    .eq("organization_id", organization_id)
                    .eq("id", user_id)
                    .execute()
                )
                in_db = bool(isinstance(u_res.data, list) and len(u_res.data) > 0)
            except Exception as exc:
                logger.warning(f"GDPR user lookup failed for {user_id}: {exc}")

        in_mem = any(
            u.get("user_id") == user_id and u.get("organization_id") == organization_id
            for u in IdentityService._mem_users.values()
        )
        if not in_db and not in_mem:
            raise ResourceNotFoundError("User", user_id)

        tables_cleaned: list[str] = []

        # Delete team_members strictly scoped to teams owned by organization_id
        try:
            teams_res = client.table("teams").select("id").eq("organization_id", organization_id).execute()
            org_team_ids = [
                str(t["id"])
                for t in (teams_res.data if isinstance(teams_res.data, list) else [])
                if isinstance(t, dict) and t.get("id")
            ]
            if org_team_ids:
                client.table("team_members").delete().eq("user_id", user_id).in_("team_id", org_team_ids).execute()
            tables_cleaned.append("team_members")
        except Exception as exc:
            logger.warning(f"GDPR cleanup skipped/failed for team_members: {exc}")

        for table in ("user_repo_permissions", "devices", "external_identities"):
            try:
                client.table(table).delete().eq("user_id", user_id).eq("organization_id", organization_id).execute()
                tables_cleaned.append(table)
            except Exception as exc:
                logger.warning(f"GDPR cleanup skipped/failed for {table}: {exc}")

        # Anonymize user row to preserve FK integrity on historical handoffs
        try:
            client.table("users").update({
                "email": f"erased_{user_id}@anonymized.local",
                "full_name": "Erased User",
                "github_username": None,
                "jira_account_id": None,
                "slack_user_id": None,
                "password_hash": None,
            }).eq("organization_id", organization_id).eq("id", user_id).execute()
            tables_cleaned.append("users_anonymized")
        except Exception as exc:
            logger.warning(f"GDPR user anonymization failed for {user_id}: {exc}")

        # Scrub in-memory identity caches scoped strictly to organization_id
        for email_k, mem_u in list(IdentityService._mem_users.items()):
            if mem_u.get("user_id") == user_id and mem_u.get("organization_id") == organization_id:
                mem_u["name"] = "Erased User"
                mem_u["email"] = f"erased_{user_id}@anonymized.local"
                mem_u["status"] = "ERASED"
                mem_u.pop("password_hash", None)
        if organization_id in IdentityService._mem_team_members:
            IdentityService._mem_team_members[organization_id] = [
                m for m in IdentityService._mem_team_members[organization_id] if m.get("user_id") != user_id
            ]
        if organization_id in IdentityService._mem_devices:
            IdentityService._mem_devices[organization_id] = [
                d for d in IdentityService._mem_devices[organization_id] if d.get("user_id") != user_id
            ]
        if organization_id in IdentityService._mem_external_identities:
            IdentityService._mem_external_identities[organization_id] = [
                e for e in IdentityService._mem_external_identities[organization_id] if e.get("user_id") != user_id
            ]

        # Scrub PII from Neo4j Developer node
        neo4j_scrubbed = False
        try:
            driver = get_neo4j_driver()
            with driver.session() as session:
                session.run(
                    """
                    MATCH (d:Developer {id: $user_id, org_id: $org_id})
                    SET d.name = 'Erased User', d.email = NULL
                    """,
                    user_id=user_id,
                    org_id=organization_id,
                )
            neo4j_scrubbed = True
        except Exception as exc:
            logger.warning(f"GDPR Neo4j scrub skipped/failed for {user_id}: {exc}")

        return {
            "organization_id": organization_id,
            "user_id": user_id,
            "tables_cleaned": tables_cleaned,
            "neo4j_scrubbed": neo4j_scrubbed,
            "status": "ERASED",
        }

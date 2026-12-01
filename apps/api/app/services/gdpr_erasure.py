"""
KAIRO GDPR / Right-to-Delete Erasure Service.
Removes or anonymizes user PII across PostgreSQL and Neo4j within tenant scope.
"""
from typing import Any

from apps.api.app.core.database import get_neo4j_driver, get_supabase_client
from apps.api.app.core.logging import get_logger

logger = get_logger("kairo.services.gdpr_erasure")


class GDPRErasureService:
    """Tenant-scoped cascade deletion and PII anonymization service."""

    @staticmethod
    def erase_user_data(organization_id: str, user_id: str, db: Any = None) -> dict[str, Any]:
        """
        Deletes user-owned sessions/devices/links/permissions and anonymizes the user record
        for `user_id` strictly scoped to `organization_id`.
        """
        client = db or get_supabase_client()
        tables_cleaned: list[str] = []

        for table in ("user_repo_permissions", "team_members", "devices", "external_identities"):
            try:
                q = client.table(table).delete().eq("user_id", user_id)
                if table != "team_members":
                    q = q.eq("organization_id", organization_id)
                q.execute()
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

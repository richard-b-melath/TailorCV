from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from mcp_server.backend_client import TailorCVBackendClient
from mcp_server.config import McpServerConfig
from mcp_server.logging_setup import configure_mcp_logging
from mcp_server.resources.profile import register_profile_resources
from mcp_server.resources.resumes import register_resume_resources
from mcp_server.resources.templates import register_template_and_library_resources
from mcp_server.tools.application_projects import register_application_project_tools
from mcp_server.tools.assets import register_asset_tools
from mcp_server.tools.career_vault import register_career_vault_tools
from mcp_server.tools.career_vault_write import register_career_vault_write_tools
from mcp_server.tools.cover_letters import register_cover_letter_tools
from mcp_server.tools.document_editor import register_document_editor_tools
from mcp_server.tools.exports import register_export_tools
from mcp_server.tools.layouts import register_layout_tools
from mcp_server.tools.resumes import register_resume_tools
from mcp_server.tools.settings import register_settings_tools
from mcp_server.tools.system import register_system_tools
from mcp_server.tools.templates import register_template_tools
from mcp_server.tools.versions import register_version_tools


SERVER_INSTRUCTIONS = (
    "TailorCV MCP server providing full authenticated read/write access to a running TailorCV "
    "desktop/local session across system status, Career Vault (all 11 sections), Application Projects, "
    "resumes, structured document editor (sections, content blocks, IDs, schema validation), "
    "layout & typography controls, templates (custom & duplicated), Asset Library, Cover Letter Studio, "
    "version snapshots, PDF/DOCX exports, and export destination settings. "
    "TailorCV is the storage and rendering layer; perform job analysis and tailoring reasoning in Claude "
    "without inventing unverified career facts. Require explicit user confirmation for bulk populate "
    "(mode='preview' before mode='apply') and all destructive delete/restore operations."
)


def create_mcp_server(
    config: McpServerConfig | None = None,
    *,
    client: TailorCVBackendClient | None = None,
) -> FastMCP:
    """Create and wire the TailorCV FastMCP server instance."""
    resolved_config = config or McpServerConfig.from_env()
    configure_mcp_logging(resolved_config)

    backend_client = client or TailorCVBackendClient(resolved_config)
    mcp = FastMCP(
        name="TailorCV",
        instructions=SERVER_INSTRUCTIONS,
        log_level="WARNING",
    )
    # Re-apply STDERR/file logging rules after FastMCP initializes its logger.
    configure_mcp_logging(resolved_config)

    register_system_tools(mcp, backend_client)
    register_career_vault_tools(mcp, backend_client)
    register_career_vault_write_tools(mcp, backend_client)
    register_application_project_tools(mcp, backend_client)
    register_resume_tools(mcp, backend_client)
    register_document_editor_tools(mcp, backend_client)
    register_layout_tools(mcp, backend_client)
    register_template_tools(mcp, backend_client)
    register_asset_tools(mcp, backend_client)
    register_cover_letter_tools(mcp, backend_client)
    register_version_tools(mcp, backend_client)
    register_export_tools(mcp, backend_client)
    register_settings_tools(mcp, backend_client)

    register_profile_resources(mcp, backend_client)
    register_resume_resources(mcp, backend_client)
    register_template_and_library_resources(mcp, backend_client)

    return mcp

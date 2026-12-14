from __future__ import annotations

import argparse
from collections.abc import Sequence

from mcp_server.config import McpServerConfig
from mcp_server.logging_setup import configure_mcp_logging
from mcp_server.server import create_mcp_server


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TailorCV MCP Server (STDIO)")
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Optional TailorCV application data directory containing runtime.json",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = _parse_args(argv)
    config = McpServerConfig.from_env(explicit_data_dir=args.data_dir)
    logger = configure_mcp_logging(config)
    logger.info("Starting TailorCV MCP server over STDIO")
    server = create_mcp_server(config=config)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()

"""MCP tools: the same operations as the REST API, for agents."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from . import service


def build_mcp() -> FastMCP:
    # Keep MCP's DNS-rebinding protection on (the service has no auth; run it
    # on a trusted network). Add your own host names via HAPAX_DEFS_ALLOWED_HOSTS.
    hosts = os.environ.get("HAPAX_DEFS_ALLOWED_HOSTS",
                           "localhost:*,127.0.0.1:*,hapax-defs:*,testserver").split(",")
    mcp = FastMCP("hapax-defs", stateless_http=True, json_response=True,
                  streamable_http_path="/",
                  transport_security=TransportSecuritySettings(
                      enable_dns_rebinding_protection=True,
                      allowed_hosts=[h.strip() for h in hosts if h.strip()]))

    @mcp.tool()
    def hapax_validate(text: str) -> dict:
        """Validate a Squarp Hapax instrument definition (.txt). Returns every
        error and warning with its line number."""
        return service.validate_text(text)

    @mcp.tool()
    def hapax_parse(text: str) -> dict:
        """Parse a Hapax instrument definition into structured JSON, plus issues."""
        return service.parse_text(text)

    @mcp.tool()
    def hapax_render(definition: dict, header_comment: str | None = None,
                     map_id: str | None = None) -> dict:
        """Render structured JSON (the shape hapax_parse returns) into definition
        text, validated. Returns text, a suggested filename and sha256. Pass
        map_id to tag the emitted DefinitionRendered event (see docs/DERIVE.md)."""
        return service.render(definition, header_comment, map_id)

    @mcp.tool()
    def hapax_search_devices(query: str | None = None, limit: int = 20) -> dict:
        """Search the device catalog (midi.guide + local device files) by
        manufacturer or model. Use the returned id with hapax_device_definition."""
        return service.search_devices(query, limit)

    @mcp.tool()
    def hapax_device_definition(device_id: str, outport: str | None = None,
                                outchan: int | None = None, type: str | None = None,
                                trackname: str | None = None,
                                map_id: str | None = None) -> dict:
        """Generate a Hapax instrument definition for a catalog device, e.g.
        device_id="sequential/prophet-6", outport="A", outchan=1. OUTPORT may be
        A-D, USBD, USBH, USBD1-16 / USBH1-16 (HapaxOS 3 virtual ports), CVx, Gx, CVGx.
        Pass map_id to tag the emitted DefinitionRendered event (see docs/DERIVE.md)."""
        return service.device_definition(device_id, outport, outchan, type, trackname, map_id)

    @mcp.tool()
    def hapax_library(query: str | None = None, limit: int = 20) -> dict:
        """List community definitions (endlesscoil/hapax-instruments, CC0)."""
        return service.library(query, limit)

    return mcp

import os
import subprocess
from pathlib import Path
from typing import TypedDict

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

IXIA = Path("C:/Program Files (x86)/Ixia")
TCLSH = os.getenv("IXNETWORK_TCLSH", str(IXIA / "Tcl/8.5.12.0/bin/tclsh85.exe"))
IXNETWORK_LIB = os.getenv("IXNETWORK_TCL_LIB", str(IXIA / "IxNetwork/7.40-GA/TclScripts/lib"))
IXNETWORK_HOST = "127.0.0.1"
IXNETWORK_PORT = os.getenv("IXNETWORK_PORT", "8009")
SCRIPT = Path(__file__).with_name("list_ports.tcl").resolve()

mcp = FastMCP(
    "IxNetwork 7.40",
    instructions="Read virtual ports from the local IxNetwork 7.40 session over Tcl.",
)


class PortList(TypedDict):
    ports: list[str]


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
    )
)
def list_ports() -> PortList:
    """Return virtual port IDs from the current IxNetwork configuration.

    An empty ports list means the configuration contains no virtual ports.
    """
    try:
        result = subprocess.run(
            [TCLSH, str(SCRIPT), IXNETWORK_LIB, IXNETWORK_HOST, IXNETWORK_PORT],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
        )
    except OSError as error:
        raise ToolError(f"Cannot start Tcl at {TCLSH}: {error}") from error
    except subprocess.TimeoutExpired as error:
        raise ToolError(f"Tcl timed out. Check {IXNETWORK_HOST}:{IXNETWORK_PORT}.") from error

    if result.returncode:
        details = result.stderr.strip() or f"Tcl exited with code {result.returncode}."
        raise ToolError(details)

    lines = result.stdout.splitlines()
    if not lines or lines[-1] != "PORT_LIST_OK":
        raise ToolError("Tcl did not return a complete port list.")

    return {"ports": [line.removeprefix("PORT ") for line in lines if line.startswith("PORT ")]}


if __name__ == "__main__":
    mcp.run(transport="stdio")

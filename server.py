import os
import subprocess
from pathlib import Path
from threading import Lock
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
SESSION_WRITE_LOCK = Lock()

mcp = FastMCP(
    "IxNetwork 7.40",
    instructions=(
        "Load configurations and inspect ports, chassis and statistics in the local IxNetwork 7.40 session. "
        "Use list_chassis and get_port_states to check hardware readiness after loading."
    ),
)


class PortList(TypedDict):
    ports: list[str]


READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


def run_tcl(operation: str, *args: str, timeout: int = 30) -> list[list[str]]:
    try:
        result = subprocess.run(
            [TCLSH, str(SCRIPT), IXNETWORK_LIB, IXNETWORK_HOST, IXNETWORK_PORT, operation, *args],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except OSError as error:
        raise ToolError(f"Cannot start Tcl at {TCLSH}: {error}") from error
    except subprocess.TimeoutExpired as error:
        if operation == "run_frame_size_sweep":
            raise ToolError(
                "The sweep timed out. Check traffic and the applied frame size in IxNetwork."
            ) from error
        if operation == "load_config":
            raise ToolError(
                "Configuration load timed out. Its outcome is unknown. "
                "Check the active configuration in IxNetwork before retrying."
            ) from error
        raise ToolError(
            f"Tcl operation {operation} timed out after {timeout} seconds at "
            f"{IXNETWORK_HOST}:{IXNETWORK_PORT}. Check the Tcl Server and the IxNetwork session."
        ) from error

    if result.returncode:
        details = result.stderr.strip() or f"Tcl exited with code {result.returncode}."
        raise ToolError(details)

    lines = result.stdout.splitlines()
    if not lines or lines[-1] != "IXNETWORK_OK":
        raise ToolError("Tcl did not return a complete response.")

    # Hex fields preserve spaces, empty cells and Unicode across the Tcl process.
    return [
        [bytes.fromhex(field).decode("utf-8") for field in line.split("\t")[1:]]
        for line in lines if line == "DATA" or line.startswith("DATA\t")
    ]


# GET tools
@mcp.tool(annotations=READ_ONLY)
def list_ports() -> PortList:
    """Return virtual port IDs from the current IxNetwork configuration."""
    return {"ports": [port for (port,) in run_tcl("list_ports")]}


@mcp.tool(annotations=READ_ONLY)
def get_port_states() -> list[dict[str, str]]:
    """Read the state of each virtual port in the current configuration."""
    return [{"id": port, "state": state} for port, state in run_tcl("get_port_states")]


@mcp.tool(annotations=READ_ONLY)
def list_chassis() -> list[dict[str, str]]:
    """List chassis known to this IxNetwork session with their readiness states."""
    return [{"id": chassis, "state": state} for chassis, state in run_tcl("list_chassis")]


@mcp.tool(annotations=READ_ONLY)
def get_traffic_status() -> dict[str, bool]:
    """Report whether IxNetwork is currently generating traffic."""
    [[running]] = run_tcl("get_traffic_status")
    return {"running": running == "1"}


@mcp.tool(annotations=READ_ONLY)
def list_stat_views() -> list[str]:
    """List statistics view IDs available in the current IxNetwork session."""
    return [view for (view,) in run_tcl("list_stat_views")]


class Statistics(TypedDict):
    columns: list[str]
    rows: list[list[str]]


@mcp.tool(annotations=READ_ONLY)
def get_statistics(view_id: str) -> Statistics:
    """Read a statistics page by ID from list_stat_views or by exact, unique caption."""
    columns, *rows = run_tcl("get_statistics", view_id)
    return {"columns": columns, "rows": rows}


@mcp.tool(annotations=READ_ONLY)
def get_flow_metrics() -> list[dict[str, str | int | float | None]]:
    """Read frame counters, loss and L1 rates from the current Flow Statistics page."""
    view = next(
        (view for view in list_stat_views() if view.endswith('/view:"Flow Statistics"')),
        None,
    )
    if view is None:
        raise ToolError("Flow Statistics is unavailable in the current configuration.")

    table = get_statistics(view)
    if not table["rows"]:
        return []

    fields = {
        "tx_port": ("Tx Port", str, 1),
        "rx_port": ("Rx Port", str, 1),
        "flow_group": ("Flow Group", str, 1),
        "tx_frames": ("Tx Frames", int, 1),
        "rx_frames": ("Rx Frames", int, 1),
        "frames_delta": ("Frames Delta", int, 1),
        "loss_percent": ("Loss %", float, 1),
        "tx_mbps": ("Tx L1 Rate (bps)", float, 1_000_000),
        "rx_mbps": ("Rx L1 Rate (bps)", float, 1_000_000),
        "tx_fps": ("Tx Frame Rate", float, 1),
        "rx_fps": ("Rx Frame Rate", float, 1),
    }
    results = []
    for row in table["rows"]:
        if len(row) != len(table["columns"]):
            raise ToolError("Flow Statistics returned a row that does not match its columns.")
        values = dict(zip(table["columns"], row))
        metrics = {}
        for key, (caption, convert, scale) in fields.items():
            value = values.get(caption, "").strip()
            if convert is str or value in ("", "N/A", "--"):
                metrics[key] = value or None if convert is str else None
                continue
            try:
                number = convert(value.replace(",", "").removesuffix("%"))
            except ValueError as error:
                raise ToolError(f"Unexpected Flow Statistics value for {caption}: {value}") from error
            metrics[key] = number if scale == 1 else number / scale
        if not metrics["tx_frames"]:
            metrics["loss_percent"] = None
        results.append(metrics)
    return results


# SET tools
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
def load_config(path: str) -> dict[str, bool | str]:
    """Replace the current IxNetwork configuration with a local .ixncfg file.

    Provide an absolute path on the computer running this MCP server. Traffic must be stopped.
    After loading, use list_chassis and get_port_states to check hardware readiness.
    """
    config = Path(path)
    if not config.is_absolute() or config.suffix.lower() != ".ixncfg":
        raise ToolError("Provide an absolute path to a local .ixncfg file.")
    try:
        if not config.is_file():
            raise ToolError(f"Configuration file not found: {config}")
    except (OSError, ValueError) as error:
        raise ToolError(f"Cannot access configuration file: {config}") from error

    config_path = config.as_posix()
    if not SESSION_WRITE_LOCK.acquire(blocking=False):
        raise ToolError("Another IxNetwork write operation is already running in this MCP process.")
    try:
        # ASCII transport preserves Unicode paths with the Windows Tcl 8.5 executable.
        run_tcl("load_config", config_path.encode("utf-8").hex(), timeout=60)
    finally:
        SESSION_WRITE_LOCK.release()
    return {"loaded": True, "path": config_path}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False))
def run_frame_size_sweep(
    frame_sizes: list[int],
    duration_seconds: int = 3,
    max_loss_percent: float = 0,
) -> dict:
    """Run frame-size trials on a dedicated, idle configuration with one flow.

    Uses the existing load and port assignments. Port counters estimate loss.
    """
    if not 1 <= len(frame_sizes) <= 10 or any(not 64 <= size <= 1518 for size in frame_sizes):
        raise ToolError("Provide 1 to 10 Ethernet frame sizes in the range 64–1518 bytes.")
    if not 3 <= duration_seconds <= 30 or not 0 <= max_loss_percent <= 100:
        raise ToolError("Duration must be 3–30 seconds and loss threshold must be 0–100 percent.")

    if not SESSION_WRITE_LOCK.acquire(blocking=False):
        raise ToolError("Another IxNetwork write operation is already running in this MCP process.")
    try:
        rows = run_tcl(
            "run_frame_size_sweep",
            str(duration_seconds),
            *map(str, frame_sizes),
            timeout=60 + len(frame_sizes) * (duration_seconds + 35),
        )
    finally:
        SESSION_WRITE_LOCK.release()

    trials = []
    for size, tx, rx, tx_bytes in rows:
        size, tx, rx, tx_bytes = map(int, (size, tx, rx, tx_bytes))
        observed_size = tx_bytes / tx if tx else None
        valid = observed_size == size and rx <= tx
        loss = 100 * (tx - rx) / tx if valid else None
        trials.append({
            "frame_size_bytes": size,
            "observed_tx_frame_size_bytes": observed_size,
            "tx_frames": tx,
            "rx_frames": rx,
            "estimated_lost_frames": tx - rx if valid else None,
            "estimated_loss_percent": loss,
            "passed": loss <= max_loss_percent if loss is not None else None,
        })

    return {
        "counter_source": "Port Statistics",
        "duration_seconds": duration_seconds,
        "max_loss_percent": max_loss_percent,
        "trials": trials,
        "sizes_exceeding_loss_threshold": [
            trial["frame_size_bytes"] for trial in trials if trial["passed"] is False
        ],
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")

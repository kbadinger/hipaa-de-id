"""CLI interface for HIPAA de-identification pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

import click


SUPPORTED_EXTENSIONS = {".txt", ".csv", ".json", ".hl7"}


def _load_key(key_file: Path | None) -> bytes | None:
    """Load encryption key from file, or return None."""
    if key_file is None:
        return None
    if not key_file.exists():
        click.echo(f"Error: Key file not found: {key_file}", err=True)
        sys.exit(1)
    return key_file.read_bytes().strip()


def _collect_files(input_path: Path) -> list[Path]:
    """Collect files to process — single file or directory contents."""
    if input_path.is_file():
        return [input_path]
    if input_path.is_dir():
        files = []
        for ext in SUPPORTED_EXTENSIONS:
            files.extend(input_path.rglob(f"*{ext}"))
        # Exclude already de-identified files
        files = [f for f in files if ".deid" not in f.stem and ".reid" not in f.stem]
        files.sort()
        return files
    return []


@click.group()
@click.version_option()
def cli():
    """HIPAA Safe Harbor de-identification for LLM-safe healthcare data."""


@cli.command()
@click.argument("input_path", type=click.Path(path_type=Path))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["auto", "text", "csv", "json", "fhir", "hl7"]),
    default="auto",
    help="Input format (default: auto-detect).",
)
@click.option(
    "--output", "-o",
    type=click.Path(path_type=Path),
    default=None,
    help="Output file/directory path.",
)
@click.option(
    "--mapping", "-m",
    type=click.Path(path_type=Path),
    default=None,
    help="Mapping database path for re-identification.",
)
@click.option(
    "--mode",
    type=click.Choice(["pseudonymize", "redact"]),
    default="pseudonymize",
    help="Transform mode: fake data or [REDACTED] tokens.",
)
@click.option(
    "--key-file", "-k",
    type=click.Path(path_type=Path),
    default=None,
    help="Fernet encryption key file for mapping database.",
)
@click.option(
    "--config", "-c",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="YAML config file.",
)
def process(input_path: Path, fmt: str, output: Path | None, mapping: Path | None, mode: str, key_file: Path | None, config: Path | None):
    """De-identify PHI from a file or directory.

    Use - as INPUT_PATH to read from stdin (output goes to stdout).
    """
    from deid.pipeline import run_pipeline

    if mapping is None:
        mapping = Path("data/mappings.db")
    mapping.parent.mkdir(parents=True, exist_ok=True)
    encryption_key = _load_key(key_file)

    # Load config overrides
    cfg = _load_config(config)
    score_threshold = cfg.get("score_threshold", 0.35)
    seed = cfg.get("seed", None)
    date_shift_days = cfg.get("date_shift_days", 0)
    custom_patterns = cfg.get("custom_patterns", None) or None

    # stdin/stdout mode
    if str(input_path) == "-":
        import tempfile
        text = sys.stdin.read()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as tmp:
            tmp.write(text)
            tmp_path = Path(tmp.name)
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp_out:
            out_path = Path(tmp_out.name)

        run_pipeline(
            input_path=tmp_path,
            output_path=out_path,
            mapping_path=mapping,
            format_hint="text" if fmt == "auto" else fmt,
            mode=mode,
            encryption_key=encryption_key,
            score_threshold=score_threshold,
            seed=seed,
            date_shift_days=date_shift_days,
            custom_patterns=custom_patterns,
        )
        sys.stdout.write(out_path.read_text())
        tmp_path.unlink()
        out_path.unlink()
        return

    # Validate input exists
    if not input_path.exists():
        click.echo(f"Error: {input_path} not found.", err=True)
        sys.exit(1)

    files = _collect_files(input_path)
    if not files:
        click.echo(f"No supported files found in {input_path}", err=True)
        sys.exit(1)

    # Batch directory mode
    is_batch = input_path.is_dir()
    if is_batch:
        output_dir = output or (input_path / "deid_output")
        output_dir.mkdir(parents=True, exist_ok=True)

    total_entities = 0
    for i, file_path in enumerate(files, 1):
        if is_batch:
            # Mirror directory structure in output
            rel = file_path.relative_to(input_path)
            out_file = output_dir / rel.with_suffix(f".deid{file_path.suffix}")
            out_file.parent.mkdir(parents=True, exist_ok=True)
            prefix = f"[{i}/{len(files)}] "
        else:
            out_file = output or file_path.with_suffix(f".deid{file_path.suffix}")
            prefix = ""

        result = run_pipeline(
            input_path=file_path,
            output_path=out_file,
            mapping_path=mapping,
            format_hint=fmt,
            mode=mode,
            encryption_key=encryption_key,
            score_threshold=score_threshold,
            seed=seed,
            date_shift_days=date_shift_days,
            custom_patterns=custom_patterns,
        )

        total_entities += result["entities_found"]
        click.echo(f"{prefix}{file_path.name} -> {out_file.name}  ({result['entities_found']} entities)")

    if is_batch:
        click.echo(f"\nProcessed {len(files)} files, {total_entities} total entities")
    click.echo(f"Mapping saved to: {mapping}")
    if encryption_key:
        click.echo("Mapping encrypted: yes")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
def validate(input_file: Path):
    """Scan a file for residual PHI."""
    from deid.validator.scanner import scan_for_phi

    findings = scan_for_phi(input_file)

    if not findings:
        click.echo("No PHI detected.")
        sys.exit(0)
    else:
        click.echo(f"WARNING: {len(findings)} potential PHI item(s) found:")
        for f in findings:
            click.echo(f"  [{f['type']}] \"{f['text']}\" (confidence: {f['score']:.2f})")
        sys.exit(1)


@cli.command()
@click.argument("input_path", type=click.Path(path_type=Path))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["auto", "text", "csv", "json", "fhir", "hl7"]),
    default="auto",
    help="Input format (default: auto-detect).",
)
@click.option(
    "--config", "-c",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="YAML config file.",
)
def report(input_path: Path, fmt: str, config: Path | None):
    """Generate a confidence report showing detected PHI before de-identification.

    Use this to review what will be changed before running process.
    """
    from deid.detector.engine import PhiDetector
    from deid.pipeline import _detect_format, _get_parser

    if not input_path.exists():
        click.echo(f"Error: {input_path} not found.", err=True)
        sys.exit(1)

    cfg = _load_config(config)
    score_threshold = cfg.get("score_threshold", 0.35)

    detected_fmt = _detect_format(input_path, fmt)
    parser = _get_parser(detected_fmt)
    detector = PhiDetector(score_threshold=score_threshold)

    segments = parser.parse(input_path)

    all_findings = []
    for segment in segments:
        if segment.known_phi_type is not None:
            all_findings.append({
                "type": segment.known_phi_type,
                "text": segment.text,
                "score": 1.0,
                "source": segment.source_key,
                "method": "schema",
            })
        else:
            entities = detector.detect(segment.text)
            for e in entities:
                all_findings.append({
                    "type": e.entity_type,
                    "text": e.text,
                    "score": e.score,
                    "source": segment.source_key,
                    "method": "NER",
                })

    if not all_findings:
        click.echo("No PHI detected.")
        return

    # Summary by type
    type_counts: dict[str, int] = {}
    for f in all_findings:
        type_counts[f["type"]] = type_counts.get(f["type"], 0) + 1

    click.echo(f"=== PHI Confidence Report: {input_path.name} ===\n")
    click.echo(f"Format: {detected_fmt}")
    click.echo(f"Total entities: {len(all_findings)}")
    click.echo(f"Score threshold: {score_threshold}\n")

    click.echo("--- Summary by Type ---")
    for entity_type, count in sorted(type_counts.items()):
        click.echo(f"  {entity_type:<30} {count:>4}")

    # High confidence (>= 0.8)
    high = [f for f in all_findings if f["score"] >= 0.8]
    medium = [f for f in all_findings if 0.5 <= f["score"] < 0.8]
    low = [f for f in all_findings if f["score"] < 0.5]

    click.echo(f"\n--- High Confidence ({len(high)}) ---")
    for f in high[:30]:
        click.echo(f"  [{f['type']:<25}] \"{f['text'][:50]}\"  (score: {f['score']:.2f}, {f['method']})")

    if medium:
        click.echo(f"\n--- Medium Confidence ({len(medium)}) ---")
        for f in medium[:20]:
            click.echo(f"  [{f['type']:<25}] \"{f['text'][:50]}\"  (score: {f['score']:.2f}, {f['method']})")

    if low:
        click.echo(f"\n--- Low Confidence ({len(low)}) --- (review these)")
        for f in low[:20]:
            click.echo(f"  [{f['type']:<25}] \"{f['text'][:50]}\"  (score: {f['score']:.2f}, {f['method']})")

    if len(all_findings) > 70:
        click.echo(f"\n  ... and {len(all_findings) - 70} more (showing top 70)")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--mapping", "-m",
    type=click.Path(exists=True, path_type=Path),
    required=True,
    help="Mapping database used during de-identification.",
)
@click.option(
    "--output", "-o",
    type=click.Path(path_type=Path),
    default=None,
    help="Output file path for re-identified data.",
)
@click.option(
    "--key-file", "-k",
    type=click.Path(path_type=Path),
    default=None,
    help="Fernet encryption key file for mapping database.",
)
def reid(input_file: Path, mapping: Path, output: Path | None, key_file: Path | None):
    """Re-identify a de-identified file using mapping database."""
    from deid.mapping.store import MappingStore

    if output is None:
        output = input_file.with_suffix(f".reid{input_file.suffix}")

    encryption_key = _load_key(key_file)
    store = MappingStore(mapping, encryption_key=encryption_key)
    text = input_file.read_text()
    result = store.re_identify(text)
    output.write_text(result)
    store.close()

    click.echo(f"Re-identified: {input_file} -> {output}")


@cli.command()
@click.option(
    "--output", "-o",
    type=click.Path(path_type=Path),
    default=Path("data/deid.key"),
    help="Output path for the generated key file.",
)
def keygen(output: Path):
    """Generate a new Fernet encryption key for mapping database."""
    from deid.mapping.store import MappingStore

    output.parent.mkdir(parents=True, exist_ok=True)
    key = MappingStore.generate_key()
    output.write_bytes(key)
    output.chmod(0o600)

    click.echo(f"Encryption key generated: {output}")
    click.echo("Keep this key safe — you need it to re-identify data.")


@cli.command()
@click.option(
    "--mapping", "-m",
    type=click.Path(exists=True, path_type=Path),
    default=Path("data/mappings.db"),
    help="Mapping database to query.",
)
@click.option(
    "--audit-db",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Audit log database path.",
)
def audit(mapping: Path, audit_db: Path | None):
    """Show de-identification processing history."""
    if audit_db:
        from deid.audit.logger import AuditLog
        log = AuditLog(audit_db)
        entries = log.get_entries()
        if not entries:
            click.echo("No audit entries found.")
            return
        click.echo(f"{'Timestamp':<28} {'Session':<38} {'Input':<30} {'Entities':>8}")
        click.echo("-" * 108)
        for e in entries:
            click.echo(f"{e['timestamp']:<28} {e['session_id']:<38} {e['input_path']:<30} {e['entities_found']:>8}")
    else:
        from deid.mapping.store import MappingStore
        store = MappingStore(mapping)
        sessions = store.get_sessions()
        store.close()
        if not sessions:
            click.echo("No sessions found.")
            return
        click.echo(f"{'Session ID':<38} {'Created':<28} {'Mappings':>8}")
        click.echo("-" * 78)
        for s in sessions:
            click.echo(f"{s['session_id']:<38} {s['created_at']:<28} {s['mapping_count']:>8}")


@cli.command()
@click.option(
    "--target", "-t",
    required=True,
    help="Target LLM API URL (e.g., https://api.openai.com, https://api.anthropic.com).",
)
@click.option(
    "--port", "-p",
    default=8080,
    help="Local proxy port (default: 8080).",
)
@click.option(
    "--mapping", "-m",
    type=click.Path(path_type=Path),
    default=Path("data/proxy_mappings.db"),
    help="Mapping database path.",
)
@click.option(
    "--key-file", "-k",
    type=click.Path(path_type=Path),
    default=None,
    help="Fernet encryption key file.",
)
@click.option(
    "--mode",
    type=click.Choice(["pseudonymize", "redact"]),
    default="pseudonymize",
    help="Transform mode.",
)
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging.")
def proxy(target: str, port: int, mapping: Path, key_file: Path | None, mode: str, verbose: bool):
    """Start a de-identification proxy between your app and an LLM API.

    Point your app at http://localhost:PORT instead of the real API.
    PHI is stripped from requests and restored in responses.

    Example:

        deid proxy --target https://api.openai.com --port 8080

        # Then in your app, use http://localhost:8080 as the base URL
    """
    import logging
    from deid.proxy.server import create_proxy_server

    if verbose:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    # Check port availability
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(("localhost", port))
    sock.close()
    if result == 0:
        click.echo(f"Error: Port {port} is already in use.", err=True)
        sys.exit(1)

    mapping.parent.mkdir(parents=True, exist_ok=True)
    encryption_key = _load_key(key_file)

    server = create_proxy_server(
        target_url=target,
        port=port,
        mapping_path=mapping,
        encryption_key=encryption_key,
        mode=mode,
        verbose=verbose,
    )

    click.echo(f"De-identification proxy started")
    click.echo(f"  Listening: http://localhost:{port}")
    click.echo(f"  Target:    {target}")
    click.echo(f"  Mode:      {mode}")
    click.echo(f"  Mapping:   {mapping}")
    click.echo(f"\nPoint your LLM client at http://localhost:{port}")
    click.echo("Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        click.echo("\nProxy stopped.")
        server.server_close()


def _load_config(config_path: Path | None) -> dict:
    """Load YAML config file, returning empty dict if not provided."""
    if config_path is None:
        # Check for default config
        default = Path("config/deid.yaml")
        if default.exists():
            config_path = default
        else:
            return {}

    import yaml
    return yaml.safe_load(config_path.read_text()) or {}

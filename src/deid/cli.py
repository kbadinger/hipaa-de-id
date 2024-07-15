"""CLI interface for HIPAA de-identification pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

import click


def _load_key(key_file: Path | None) -> bytes | None:
    """Load encryption key from file, or return None."""
    if key_file is None:
        return None
    if not key_file.exists():
        click.echo(f"Error: Key file not found: {key_file}", err=True)
        sys.exit(1)
    return key_file.read_bytes().strip()


@click.group()
@click.version_option()
def cli():
    """HIPAA Safe Harbor de-identification for LLM-safe healthcare data."""


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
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
    help="Output file path. Defaults to <input>.deid.<ext>.",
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
def process(input_file: Path, fmt: str, output: Path | None, mapping: Path | None, mode: str, key_file: Path | None):
    """De-identify PHI from a file."""
    from deid.pipeline import run_pipeline

    if output is None:
        output = input_file.with_suffix(f".deid{input_file.suffix}")

    if mapping is None:
        mapping = Path("data/mappings.db")

    mapping.parent.mkdir(parents=True, exist_ok=True)
    encryption_key = _load_key(key_file)

    result = run_pipeline(
        input_path=input_file,
        output_path=output,
        mapping_path=mapping,
        format_hint=fmt,
        mode=mode,
        encryption_key=encryption_key,
    )

    click.echo(f"De-identified: {input_file} -> {output}")
    click.echo(f"  PHI entities found: {result['entities_found']}")
    click.echo(f"  Entities transformed: {result['entities_transformed']}")
    click.echo(f"  Session: {result['session_id']}")
    click.echo(f"  Mapping saved to: {mapping}")
    if encryption_key:
        click.echo("  Mapping encrypted: yes")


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

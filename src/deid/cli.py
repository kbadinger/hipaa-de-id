"""CLI interface for HIPAA de-identification pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

import click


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
def process(input_file: Path, fmt: str, output: Path | None, mapping: Path | None, mode: str):
    """De-identify PHI from a file."""
    from deid.pipeline import run_pipeline

    if output is None:
        output = input_file.with_suffix(f".deid{input_file.suffix}")

    if mapping is None:
        mapping = Path("data/mappings.db")

    mapping.parent.mkdir(parents=True, exist_ok=True)

    result = run_pipeline(
        input_path=input_file,
        output_path=output,
        mapping_path=mapping,
        format_hint=fmt,
        mode=mode,
    )

    click.echo(f"De-identified: {input_file} -> {output}")
    click.echo(f"  PHI entities found: {result['entities_found']}")
    click.echo(f"  Entities transformed: {result['entities_transformed']}")
    click.echo(f"  Mapping saved to: {mapping}")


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
def reid(input_file: Path, mapping: Path, output: Path | None):
    """Re-identify a de-identified file using mapping database."""
    from deid.mapping.store import MappingStore

    if output is None:
        output = input_file.with_suffix(f".reid{input_file.suffix}")

    store = MappingStore(mapping)
    text = input_file.read_text()
    result = store.re_identify(text)
    output.write_text(result)

    click.echo(f"Re-identified: {input_file} -> {output}")

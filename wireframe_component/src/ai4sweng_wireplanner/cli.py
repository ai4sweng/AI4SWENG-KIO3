"""
cli.py
──────
Command-line entry point for WirePlanner.

Commands:
    run     — execute the full pipeline (requirements → SVG wireframes)
    render  — render a saved WireframeSpec JSON to SVG

Usage:
    wireplanner run -r data/examples/requirements_min.json -o ./output
    wireplanner render --spec output/<run_id>/wireframes.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="AI4SWEng WirePlanner CLI")
    subparsers = parser.add_subparsers(dest="command")

    # ── run ──────────────────────────────────────────────────────────────────
    run_p = subparsers.add_parser("run", help="Run the wireframe generation pipeline")
    run_p.add_argument("--requirements", "-r", required=True, type=Path,
                       help="Path to requirements JSON file")
    run_p.add_argument("--akb", type=Path, default=None,
                       help="Path to UIAKB JSON file (optional; empty KB if omitted)")
    run_p.add_argument("--out", "-o", required=True, type=Path,
                       help="Output directory")
    run_p.add_argument("--n", type=int, default=1,
                       help="Number of wireframe candidates (default: 1)")
    run_p.add_argument("--temp", type=float, default=0.4,
                       help="LLM temperature (default: 0.4)")
    run_p.add_argument("--provider", choices=["gemini", "openai", "huggingface"],
                       default="gemini")
    run_p.add_argument("--model", default="gemini-2.5-flash")
    run_p.add_argument("--api-key", default=None)
    run_p.add_argument("--no-constraints", action="store_true",
                       help="Disable JSON Schema constrained generation")
    run_p.add_argument("--refinement-rounds", type=int, default=2)

    # ── render ────────────────────────────────────────────────────────────────
    render_p = subparsers.add_parser("render", help="Render a saved WireframeSpec to SVG")
    render_p.add_argument("--spec", required=True, type=Path,
                          help="Path to wireframes.json produced by 'run'")
    render_p.add_argument("--index", type=int, default=0,
                          help="Index of the candidate to render (default: 0)")
    render_p.add_argument("--out", "-o", type=Path, default=None,
                          help="Output SVG file path (default: stdout)")

    return parser, parser.parse_args(args)


def _cmd_run(args) -> None:
    from .io.load import load_requirements, load_uiakb
    from .pipeline.runner import run_pipeline
    from .pipeline.types import PipelineConfig

    requirements = load_requirements(args.requirements)
    akb_entries = load_uiakb(args.akb) if args.akb else []

    config = PipelineConfig(
        output_dir=args.out,
        provider=args.provider,
        model_name=args.model,
        temperature=args.temp,
        api_key=args.api_key,
        n_candidates=args.n,
        use_constraints=not args.no_constraints,
        max_refinement_rounds=args.refinement_rounds,
    )

    artifacts = run_pipeline(requirements, akb_entries, config)
    run_out = artifacts.output_dir / artifacts.run_id
    print(f"Done. Artifacts written to: {run_out}")
    print(f"  - {len(artifacts.wireframes)} wireframe(s) parsed")
    print(f"  - {len(artifacts.diagrams_svg)} SVG diagram(s) rendered")


def _cmd_render(args) -> None:
    from .models.wireframe_metamodel import WireframeSpec
    from .diagram.wireframe_renderer import render_wireframe_svg

    data = json.loads(args.spec.read_text(encoding="utf-8"))

    # wireframes.json is a list of WireframeSpec dicts
    if isinstance(data, list):
        if args.index >= len(data):
            print(
                f"Error: index {args.index} out of range "
                f"(file contains {len(data)} candidate(s)).",
                file=sys.stderr,
            )
            sys.exit(1)
        spec_data = data[args.index]
    else:
        spec_data = data

    spec = WireframeSpec.model_validate(spec_data)
    svg = render_wireframe_svg(spec)

    if args.out:
        args.out.write_text(svg, encoding="utf-8")
        print(f"SVG written to: {args.out}")
    else:
        print(svg)


def main():
    parser, args = parse_args()

    if args.command == "run":
        _cmd_run(args)
    elif args.command == "render":
        _cmd_render(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

import argparse
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from .generator import (
    COLLABORATION_MODES,
    WORK_TYPES,
    GenerationConfig,
    GenerationError,
    SyntheticRepositoryGenerator,
)
from .github_publisher import (
    GitHubPublisher,
    PublicationConfig,
    PublicationError,
)
from .scenarios import available_scenarios
from .templates import available_templates


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def parse_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "start date must use YYYY-MM-DD format"
        ) from exc


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m synthetic_generator",
        description="Generate local synthetic Git repositories.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate_parser = subparsers.add_parser(
        "generate",
        help="generate a synthetic repository",
    )
    generate_parser.add_argument("--name", required=True)
    generate_parser.add_argument(
        "--template",
        choices=available_templates(),
        default="generic_python",
    )
    generate_parser.add_argument(
        "--scenario",
        required=True,
        choices=available_scenarios(),
    )
    generate_parser.add_argument("--contributors", required=True, type=int)
    commit_group = generate_parser.add_mutually_exclusive_group(required=True)
    commit_group.add_argument("--commits", type=int)
    commit_group.add_argument(
        "--commits-range",
        nargs=2,
        type=int,
        metavar=("MIN", "MAX"),
    )
    generate_parser.add_argument("--days", required=True, type=int)
    generate_parser.add_argument("--start-date", required=True, type=parse_date)
    generate_parser.add_argument("--seed", type=int)
    generate_parser.add_argument("--work-type", choices=WORK_TYPES)
    generate_parser.add_argument(
        "--collaboration-mode",
        choices=COLLABORATION_MODES,
    )
    generate_parser.add_argument("--expected-contributors", type=int)
    generate_parser.add_argument(
        "--publish",
        action="store_true",
        help="create a private repository in GITHUB_ORG and push the history",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    publication_config = None
    if args.publish:
        load_dotenv(PROJECT_ROOT / ".env")
        try:
            publication_config = PublicationConfig.from_environment()
        except PublicationError as exc:
            parser.error(str(exc))

    config = GenerationConfig(
        name=args.name,
        template=args.template,
        scenario=args.scenario,
        contributor_count=args.contributors,
        commit_count=args.commits,
        duration_days=args.days,
        start_date=args.start_date,
        seed=args.seed,
        work_type=args.work_type,
        collaboration_mode=args.collaboration_mode,
        expected_contributors=args.expected_contributors,
        commit_range=(
            tuple(args.commits_range)
            if args.commits_range is not None
            else None
        ),
    )
    try:
        result = SyntheticRepositoryGenerator().generate(config)
    except GenerationError as exc:
        parser.error(str(exc))

    print_generation_summary(result)

    if publication_config:
        try:
            remote_repository = GitHubPublisher(publication_config).publish(
                result.path,
                result.name,
            )
        except PublicationError as exc:
            parser.error(str(exc))

        print("\nRepositorio remoto creado:")
        print(remote_repository.html_url)
        print("\nHistorial Git publicado correctamente.")


def print_generation_summary(result):
    print("Repositorio sintético generado correctamente.\n")
    print(f"Nombre: {result.name}")
    print(f"Template: {result.template}")
    print(f"Escenario: {result.scenario}")
    print(f"Contributors: {result.contributor_count}")
    print(f"Commits: {result.commit_count}")
    if result.commit_generation.mode == "fixed":
        print("Commit mode: fixed")
        print(f"Requested commits: {result.commit_generation.requested}")
    else:
        print("Commit mode: random range")
        print(
            "Requested range: "
            f"{result.commit_generation.minimum}-"
            f"{result.commit_generation.maximum}"
        )
        print(f"Selected commits: {result.commit_generation.generated}")
    print(f"Duración simulada: {result.duration_days} días\n")
    print(f"Work type: {result.academic_context.work_type}")
    print(f"Collaboration mode: {result.academic_context.collaboration_mode}")
    print(
        "Expected contributors: "
        f"{result.academic_context.expected_contributors}"
    )
    print(f"Actual contributors: {result.academic_context.actual_contributors}\n")
    print("Ruta:")
    print(result.path)


if __name__ == "__main__":
    main()

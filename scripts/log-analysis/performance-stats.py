#!/usr/bin/env python3
"""Print simtrace stability/performance stats for the configured model.

Defaults to the training trace; use --eval for the latest evaluation run.
Use --last to only include the most recent iterations.
Reads from the local S3 (MinIO) using the DR_LOCAL_S3_* environment.
"""

import argparse
import os
import re
import sys
import warnings

import boto3

warnings.filterwarnings("ignore")

from deepracer.logs import DeepRacerLog, S3FileHandler  # noqa: E402


class RecentIterationsS3FileHandler(S3FileHandler):
    """S3FileHandler that can skip all but the last iterations of the training trace."""

    last = None
    first_iteration = 0

    def list_files(self, filterexp=None, check_exist=False):
        files = super().list_files(filterexp=filterexp, check_exist=check_exist)
        if not self.last or not files or filterexp is None or filterexp != self.training_simtrace_path:
            return files

        iterations = [int(re.search(self.training_simtrace_split, f).group(2)) for f in files]
        self.first_iteration = sorted(set(iterations))[-self.last:][0]
        # DeepRacerLog derives the episode numbering from iteration 0, so it must always be loaded.
        return [f for f, i in zip(files, iterations) if i == 0 or i >= self.first_iteration]


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or greater")
    return number


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-e", "--eval", action="store_true",
        help="Analyse the latest evaluation run instead of training",
    )
    parser.add_argument("-p", "--prefix", help="Model prefix (default: DR_LOCAL_S3_MODEL_PREFIX)")
    parser.add_argument(
        "-n", "--last", type=positive_int, metavar="X",
        help="Only include the last X iterations (default: all)",
    )
    args = parser.parse_args()

    bucket = os.environ.get("DR_LOCAL_S3_BUCKET")
    prefix = args.prefix or os.environ.get("DR_LOCAL_S3_MODEL_PREFIX")
    if not bucket or not prefix:
        print("Error: DR_LOCAL_S3_BUCKET and DR_LOCAL_S3_MODEL_PREFIX must be set.", file=sys.stderr)
        return 1

    # On EC2 with an IAM role the profile does not exist; use the default credential chain.
    profile = os.environ.get("DR_LOCAL_S3_PROFILE") or None
    if profile not in boto3.session.Session().available_profiles:
        profile = None

    fh = RecentIterationsS3FileHandler(
        bucket=bucket,
        prefix=prefix,
        s3_endpoint_url=os.environ.get("DR_LOCAL_S3_ENDPOINT_URL") or None,
        profile=profile,
    )
    fh.last = args.last
    log = DeepRacerLog(filehandler=fh)
    scope = f" (last {args.last} iterations)" if args.last else ""

    try:
        if args.eval:
            log.load_evaluation_trace()
            # Stream ids are timestamps, so the max is the most recent run.
            latest = log.df["stream"].max()
            log.df = log.df[log.df["stream"] == latest].reset_index(drop=True)
            if args.last:
                recent = sorted(log.df["iteration"].unique())[-args.last:]
                log.df = log.df[log.df["iteration"].isin(recent)].reset_index(drop=True)
            print(f"Model: {prefix}  Evaluation run: {latest}{scope}\n")
        else:
            log.load_training_trace()
            log.df = log.df[log.df["iteration"] >= fh.first_iteration].reset_index(drop=True)
            print(f"Model: {prefix}  Training{scope}\n")
        log.stability.print_summary()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
import sys

from . import generate

parser = argparse.ArgumentParser(description="Print an offline fixture storyboard as JSON")
parser.add_argument("idea")
parser.add_argument("--seconds", type=int, required=True)
parser.add_argument("--style", required=True)
args = parser.parse_args()
try:
    board = generate(args.idea, args.seconds, args.style)
except ValueError as error:
    parser.error(str(error))
print("Offline fake generator. No model called.", file=sys.stderr)
print(json.dumps(board, indent=2))

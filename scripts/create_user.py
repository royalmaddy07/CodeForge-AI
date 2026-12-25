"""Print CODEFORGE_USERS JSON with a salted password hash; never store plaintext."""
import argparse
import getpass
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from codeforge.security import hash_password
from codeforge.config import TutorError

parser = argparse.ArgumentParser()
parser.add_argument("username")
args = parser.parse_args()
if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",args.username):
    parser.error("Use 1-64 letters, numbers, underscores, dots or hyphens.")
password = getpass.getpass("Password (at least 12 characters): ")
if password != getpass.getpass("Confirm password: "):
    parser.error("Passwords do not match.")
try:
    print(json.dumps({args.username: hash_password(password)}))
except TutorError as exc:
    parser.error(str(exc))

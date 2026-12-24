"""Tests on real decrypted saves. No save is in this repository (they hold a PlayStation account ID), so these skip
unless you bring your own:

    samples/*SARC*      any decrypted saves (git ignores the folder); test_reading, test_edits and test_gear use them
    LEONIDA_EXP         a folder of before/after saves SARC0004 to SARC0011 from docs/lab/EXPERIMENTS.md
    LEONIDA_MAIN        one long-played save

Run all of it with: python -m unittest discover -s tests
"""

import glob
import os
import unittest

from leonida_forge.jsav import Jsav

SAMPLES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "samples", "*SARC*")))
MAIN = os.environ.get("LEONIDA_MAIN", "")
EXP = os.environ.get("LEONIDA_EXP", "")

if not (SAMPLES or MAIN or EXP):
    raise unittest.SkipTest("no real save here (samples/, LEONIDA_EXP, LEONIDA_MAIN)")


def experiment(n: int) -> str:
    """The path of experiment save n, or "" when it isn't there."""
    found = glob.glob(os.path.join(EXP, "SARC%04d" % n, "**", "SARC%04d" % n), recursive=True) if EXP else []
    return found[0] if found else ""


def load(path: str) -> Jsav:
    with open(path, "rb") as f:
        return Jsav.parse(f.read())

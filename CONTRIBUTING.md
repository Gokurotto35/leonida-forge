# Contributing

**Never post a save**, in an issue, a pull request or a test. Saves hold the player's PlayStation account ID. The example
save (`leonida_forge/demo.py`) is there so that everything can be shown and tested without one.

## The most useful thing: a PS5 test

[Some edits](docs/PS5-TESTS.md#not-tested-on-a-ps5-yet) haven't been loaded on a PS5 yet. If you try one, open an issue with
the edit, your firmware and game version, and what you saw in the game.

## Code

Python 3.10 or newer, and nothing else to install.

    python -m leonida_forge                       # the page
    python -m unittest discover -s tests          # the tests, all on the example save

- An edit writes what the game writes. Say in the module's notes how you know: a save from before and after, a PS5 test,
  or somebody's published findings, with credit.
- Every edit goes through `leonida_forge/health.py`. If you learn a rule the game keeps, add it there.
- The page's files are in `leonida_forge/web/static`. There is no build step.
- `leonida_forge/data/game` is made by `tools/build_gamedata.py` from Save Garage. Don't edit those files by hand.

To check an edit against Save Garage's, set `LEONIDA_SAVEGARAGE` to the `engine` folder of a Save Garage copy and run the
matching `tools/check_*.py`.

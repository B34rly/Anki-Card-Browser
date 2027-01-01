"""Builds the throwaway Anki base folder for one smoke run.

    python prepare_base.py BASE

Run by sandbox.sh with the installed Anki's interpreter. Writes the profile
database (so Anki skips its first-run dialogs), puts the collection named by
the CB_SMOKE_* environment in the profile, and links the add-on under test
and the driver into the base's addons21.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from aqt.profiles import ProfileManager

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent), str(_HERE / "driver")]
from fixtures import VERSION, add_smoke_fixtures  # noqa: E402
from synthetic_deck import generate_collection  # noqa: E402

PROFILE = "User 1"
# The folder name is the add-on's module name, which it looks its config up by.
ADDON_DIR = "card-browser"
DRIVER_DIR = "cb_smoke_driver"


def write_profile(base: Path) -> None:
    manager = ProfileManager(ProfileManager.get_created_base_folder(str(base)))
    manager.setupMeta()
    manager.create(PROFILE)
    manager.load(PROFILE)
    manager.profile["autoSync"] = False
    manager.meta.update(defaultLang="en_US", firstRun=False, updates=False)
    manager.save()
    # Xvfb has no GPU; naming the driver also skips Anki's probe for one.
    (base / "gldriver6").write_text("software")


def generated_deck(cards: int) -> Path:
    """The cached generated collection of *cards* cards, made on first use."""
    cache = Path(os.environ["CB_SMOKE_DECKS"]) / f"smoke{VERSION}-{cards}"
    path = cache / "collection.anki2"
    if not path.exists():
        shutil.rmtree(cache, ignore_errors=True)
        building = cache.with_name(cache.name + ".building")
        shutil.rmtree(building, ignore_errors=True)
        building.mkdir(parents=True)
        col = generate_collection(building / "collection.anki2", cards)
        add_smoke_fixtures(col)
        col.close()
        building.rename(cache)
    return path


def place_collection(profile: Path) -> None:
    kind = os.environ["CB_SMOKE_DECK"]
    if kind == "empty":
        return
    if kind == "given":
        shutil.copy(Path(os.environ["CB_SMOKE_RUN"]) / "given.anki2",
                    profile / "collection.anki2")
        return
    source = generated_deck(int(os.environ["CB_SMOKE_CARDS"]))
    shutil.copy(source, profile / "collection.anki2")
    shutil.copytree(source.with_name("collection.media"),
                    profile / "collection.media")


def link_addons(base: Path) -> None:
    addons = base / "addons21"
    addons.mkdir()
    (addons / ADDON_DIR).symlink_to(os.environ["CB_SMOKE_WORKTREE"])
    (addons / DRIVER_DIR).symlink_to(os.environ["CB_SMOKE_DRIVER"])


def main() -> None:
    base = Path(sys.argv[1])
    write_profile(base)
    profile = base / PROFILE
    profile.mkdir(exist_ok=True)
    place_collection(profile)
    link_addons(base)


if __name__ == "__main__":
    main()

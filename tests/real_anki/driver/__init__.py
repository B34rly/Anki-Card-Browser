"""Smoke driver: an Anki add-on that drives the Card Browser add-on.

tests/real_anki/run.sh links this folder into a throwaway base's addons21
beside the add-on under test. Once the profile has opened it runs the
scenarios in scenarios/ one after another on Anki's main thread, writes
results.json and screenshots to the folder named by CB_SMOKE_OUT, and quits
Anki. Without that variable it does nothing.
"""
import os

if os.environ.get("CB_SMOKE_OUT"):
    from . import engine

    engine.install()

"""Start Evolution using the configuration beside this file."""
from pathlib import Path

import configuration
import crashlog

from graphics.experiment import ExperimentWindow as EvolutionWindow
from graphics.settings import Settings
from simulation.world import World


# Window mode and size, kept apart from settings and presets. Ignored by Git.
DISPLAY_STATE = Path(__file__).with_name("display_state.json")
REPORT_STATE = Path(__file__).with_name("report_state.json")  # Last selected report types.


def create_world(config):
    return World(config["world"], config["food"], config["organisms"],
                 config["brain"], config["evolution"], config["genetics"], config["diet"],
                 config.get("terrain"))


def startup_config():
    """Personal defaults, or factory defaults with a warning if they cannot be used."""
    config, warning = configuration.startup()
    if not warning and configuration.PERSONAL.exists():
        try:
            Settings(config, 1630, 1000).read()
        except ValueError as exc:
            config = configuration.load(configuration.FACTORY)
            warning = f"Personal defaults ignored, factory defaults loaded: {str(exc)[:90]}"
    return config, warning


def main():
    config, warning = startup_config()
    window = EvolutionWindow(create_world, config, display_file=DISPLAY_STATE, report_file=REPORT_STATE)
    window.editor.error = warning
    window.run()


if __name__ == "__main__":
    crashlog.install()
    main()

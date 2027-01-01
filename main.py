"""Start Evolution using the configuration beside this file."""
import configuration
import crashlog

from graphics.experiment import ExperimentWindow as EvolutionWindow
from simulation.world import World


def create_world(config):
    return World(config["world"], config["food"], config["organisms"],
                 config["brain"], config["evolution"], config["genetics"], config["diet"],
                 config.get("terrain"))


def main():
    config = configuration.load()
    EvolutionWindow(create_world, config).run()


if __name__ == "__main__":
    crashlog.install()
    main()

from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CITY_FILES_DIR = os.path.join(os.path.dirname(BASE_DIR), "city_files")


class CityModel(Model):
    """
    Creates a model based on a city map.

    Args:
        N: Number of agents in the simulation
        seed: Random seed for the model
        map_name: Map file name inside city_files (default: 2021_base.txt)
    """

    def __init__(self, N, seed=42, map_name="2021_base.txt"):

        super().__init__(seed=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        with open(os.path.join(CITY_FILES_DIR, "mapDictionary.json")) as dictFile:
            dataDictionary = json.load(dictFile)

        self.num_agents = N
        self.traffic_lights = []
        roadCells = []

        # Load the map file. The map file is a text file where each character represents an agent.
        with open(os.path.join(CITY_FILES_DIR, map_name)) as baseFile:
            lines = baseFile.readlines()
            self.width = len(lines[0].strip())
            self.height = len(lines)

            self.grid = OrthogonalMooreGrid(
                [self.width, self.height], capacity=100, torus=False
            )

            # Goes through each character in the map file and creates the corresponding agent.
            for r, row in enumerate(lines):
                for c, col in enumerate(row.strip()):

                    cell = self.grid[(c, self.height - r - 1)]

                    if col in ["v", "^", ">", "<"]:
                        agent = Road(self, cell, dataDictionary[col])
                        roadCells.append(cell)

                    elif col in ["S", "s"]:
                        agent = Flower(
                            self,
                            cell,
                            False if col == "S" else True,
                            int(dataDictionary[col]),
                        )
                        self.traffic_lights.append(agent)

                    elif col == "#":
                        agent = Obstacle(self, cell)

                    elif col == "D":
                        agent = Beehive(self, cell)

        # Place the bees on random road cells
        for _ in range(N):
            Bee(self, self.random.choice(roadCells))

        self.running = True

    def step(self):
        """Advance the model by one step."""
        self.agents.shuffle_do("step")

from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
import json
import os
import networkx as nx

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

    def __init__(self, N, seed=42, map_name="2021_base.txt", spawn_every=10, bees_per_spawn=1, replan_after=2, smart_routing=False):

        super().__init__(seed=seed)
        self.spawn_every = spawn_every
        self.bees_per_spawn = bees_per_spawn
        # Steps a bee waits behind another bee before looking for another route
        self.replan_after = replan_after
        # Routes that count queues and traffic lights, see smart_route in agent.py
        self.smart_routing = smart_routing
        # Cells with bees that are not moving, and how many (updated every step)
        self.stopped = {}

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        with open(os.path.join(CITY_FILES_DIR, "mapDictionary.json")) as dictFile:
            dataDictionary = json.load(dictFile)

        self.num_agents = N
        self.traffic_lights = []
        self.beehives = []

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
                        self.beehives.append(agent)

        # Directed street graph used by the bees' A* routes.
        self.road_graph = build_road_graph(self)
        self.streets = get_streets(self)[0]
        self.lights = {light.cell.coordinate: light for light in self.traffic_lights}
        self.running = True

    def spawn_bees(self):
        """
        Puts bees_per_spawn bees at each corner, on the free cells closest to that corner.
        A bee that has no reachable beehive leaves right away.
        """
        corners = [(0, 0), (self.width - 1, 0), (0, self.height - 1), (self.width - 1, self.height - 1)]

        # Copy of the street graph without arrows, so we only look at distance
        streets = self.road_graph.to_undirected()

        for corner in corners:
            # The corner first, then the cells in order of distance from it
            closest = [corner]
            for edge in nx.bfs_edges(streets, corner):
                closest.append(edge[1])

            placed = 0
            for coord in closest:
                if placed == self.bees_per_spawn:
                    break

                # Skip the cell if a bee is already there
                cell = self.grid[coord]
                has_bee = False
                for agent in cell.agents:
                    if isinstance(agent, Bee):
                        has_bee = True
                if has_bee:
                    continue

                bee = Bee(self, cell)
                if bee.destination is None:
                    bee.remove()
                placed = placed + 1

    def step(self):
        """Advance the model by one step. Bees are created on the first step and every spawn_every steps."""
        if self.smart_routing:
            self.stopped = {}
            for agent in self.agents:
                if isinstance(agent, Bee) and agent.idle >= 1:
                    coord = agent.cell.coordinate
                    self.stopped[coord] = self.stopped.get(coord, 0) + 1
        if self.steps == 1 or self.steps % self.spawn_every == 0:
            self.spawn_bees()
        self.agents.shuffle_do("step")

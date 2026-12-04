from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
import json
import requests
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

    def __init__(self, N, seed=42, map_name="2021_base.txt", spawn_every=10, bees_per_spawn=1, replan_after=2,
                 look_ahead=False, adaptive_lights=False):

        super().__init__(seed=seed)
        self.spawn_every = spawn_every
        self.bees_per_spawn = bees_per_spawn
        # Steps a bee waits behind another bee before looking for another route
        self.replan_after = replan_after
        # A bee also looks 2 cells ahead, and changes route after STUCK_AFTER steps in one cell
        self.look_ahead = look_ahead
        # A jammed street forces its light to green and the neighbor lights to red
        self.adaptive_lights = adaptive_lights

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        with open(os.path.join(CITY_FILES_DIR, "mapDictionary.json")) as dictFile:
            dataDictionary = json.load(dictFile)

        self.num_agents = N
        # Counters sent to the contest API
        self.total_spawned = 0
        self.total_arrived = 0
        # Spawns in a row where no bee could be added (see step)
        self.failed_spawns = 0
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
        self.assign_streets()
        self.running = True

    def assign_streets(self):
        """
        Gives each road cell a street_id. A street is the road cells that lead into a
        traffic light, in a line, going back from the light (where the bees queue).
        The street_id is the id of the light. Also saves the direction of each light.
        """
        directions = get_streets(self)[0]
        self.street_roads = {}
        for light in self.traffic_lights:
            direction = directions.get(light.cell.coordinate)
            if direction is None:
                continue
            light.direction = direction
            dx, dy = Bee.DIRECTIONS[direction]
            x, y = light.cell.coordinate
            roads = []
            # Go back from the light, while the road keeps the same direction
            road = road_at(self, (x - dx, y - dy))
            while road is not None and road.direction == direction and road.street_id is None:
                road.street_id = light.unique_id
                roads.append(road)
                x, y = x - dx, y - dy
                road = road_at(self, (x - dx, y - dy))
            self.street_roads[light.unique_id] = roads

    def update_lights(self):
        """
        Adaptive lights. A jammed street (see JAM_SHARE) whose light is not green forces it
        to green for FORCE_STEPS steps, and the lights of other directions near it to red.
        The street with more stopped bees goes first.
        """
        # Count the stopped bees in each street, using the street_id of the road they are on
        stopped = {}
        for bee in [agent for agent in self.agents if isinstance(agent, Bee)]:
            road = road_at(self, bee.cell.coordinate)
            if bee.idle >= 1 and road is not None and road.street_id is not None:
                stopped[road.street_id] = stopped.get(road.street_id, 0) + 1

        # Streets that are jammed and wait for a green
        jammed = []
        for light in self.traffic_lights:
            count = stopped.get(light.unique_id, 0)
            length = len(self.street_roads.get(light.unique_id, []))
            if count >= MIN_STOPPED and count > JAM_SHARE * length:
                if light.color != "green" and light.forced_steps == 0:
                    jammed.append((count, light))

        # The most jammed first. A light that is already forced is left alone
        jammed.sort(key=lambda item: -item[0])
        for count, light in jammed:
            if light.forced_steps > 0:
                continue
            light.force("green", FORCE_STEPS)
            for other in self.traffic_lights:
                if other.forced_steps == 0 and self.crosses(light, other):
                    other.force("red", FORCE_STEPS)

    def crosses(self, light, other):
        """True if other is a light of a different direction (not the same or the opposite) near light."""
        if light.direction is None or other.direction is None:
            return False
        dx, dy = Bee.DIRECTIONS[light.direction]
        ox, oy = Bee.DIRECTIONS[other.direction]
        perpendicular = dx * ox + dy * oy == 0
        a = light.cell.coordinate
        b = other.cell.coordinate
        near = abs(a[0] - b[0]) + abs(a[1] - b[1]) <= NEIGHBOR_RADIUS
        return perpendicular and near

    def spawn_bees(self):
        """
        Puts bees_per_spawn bees at each corner, on the free cells closest to that corner.
        A bee that has no reachable beehive leaves right away.
        Returns the new bees.
        """
        new_bees = []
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
                elif not bee.can_enter(self.grid[bee.path[0]]):
                    # The street ahead is full: this corner waits for the next spawn
                    bee.remove()
                    break
                else:
                    self.total_spawned += 1
                    new_bees.append(bee)
                placed = placed + 1

        return new_bees

    def send_attempt(self):
        """
        Sends the current state of the simulation to the contest API.
        Returns what was sent and the answer, or the error if the API did not answer.
        """
        url = "http://10.49.12.56:5000/api/"
        endpoint = "validate_attempt"

        data = {
            "year": 2026,
            "classroom": 301,
            "name": "Equipo 2",
            "current_cars": sum(1 for a in self.agents if isinstance(a, Bee)),
            "total_arrived": self.total_arrived,
            "total_spawned": self.total_spawned,
        }

        headers = {
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(url + endpoint, data=json.dumps(data), headers=headers, timeout=2)
            print("Request " + "successful" if response.status_code == 200 else "failed", "Status code:", response.status_code)
            print("Response:", response.json())
            return {"sent": data, "status": response.status_code, "response": response.json()}
        except Exception as e:
            # A failure of the contest API must not stop the simulation
            print(e)
            return {"sent": data, "message": "Error validating the attempt", "error": str(e)}

    def step(self):
        """
        Advance the model by one step. The bees already in the map move first, so they
        free their cells. Then the new bees are created (on the first step and every
        spawn_every steps) and they move right away, so they do not wait at the corner.
        The simulation stops (running = False) when no bee can be added at any corner
        for STOP_AFTER_FAILED_SPAWNS spawns in a row.
        Every 10 steps the state is sent to the contest API (see send_attempt).
        """
        if self.adaptive_lights:
            self.update_lights()
        self.agents.shuffle_do("step")
        if self.steps == 1 or self.steps % self.spawn_every == 0:
            new_bees = self.spawn_bees()
            for bee in new_bees:
                bee.step()
            self.failed_spawns = 0 if new_bees else self.failed_spawns + 1
            if self.failed_spawns >= STOP_AFTER_FAILED_SPAWNS:
                self.running = False
        if self.steps % 10 == 0:
            self.send_attempt()

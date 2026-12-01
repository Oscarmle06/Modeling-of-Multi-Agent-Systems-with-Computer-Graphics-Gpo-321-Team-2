import networkx as nx
from mesa.discrete_space import CellAgent, FixedAgent

NEIGHBORS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def manhattan(a, b):
    """Heuristic for A*: Manhattan distance, which never overestimates on the grid."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Bee(CellAgent):
    """
    Bee agent. It is the vehicle of the simulation.
    It follows the direction of the road on the cell where it stands, so it
    turns when the road turns. It stops before a red flower or another bee,
    and it is removed when it reaches its destination beehive.
    """
    DIRECTIONS = {"Right": (1, 0), "Left": (-1, 0), "Up": (0, 1), "Down": (0, -1)}

    def __init__(self, model, cell):
        """
        Creates a new bee. Its destination is a random beehive that A* can reach from its cell.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        # Any beehive except the one the bee spawns in, and that A* can reach from here.
        reachable = [
            b for b in model.beehives
            if b.cell is not cell
            and route_from(model, cell.coordinate, b.cell.coordinate) is not None
        ]
        self.destination = self.random.choice(reachable) if reachable else None

    def route(self):
        """Returns the A* route (list of coordinates) to the destination, or None."""
        if self.destination is None:
            return None
        return route_from(self.model, self.cell.coordinate, self.destination.cell.coordinate)

    def can_enter(self, cell):
        is_street = any(isinstance(a, (Road, Flower)) for a in cell.agents)
        if not is_street and cell is not self.destination.cell:
            return False
        for agent in cell.agents:
            if isinstance(agent, Flower) and agent.visible:
                return False
            if isinstance(agent, Bee):
                return False
        return True

    def move(self):
        """
        Moves one cell along the A* route, if the next cell allows it.
        """
        path = self.route()
        if not path:
            return
        next_cell = self.model.grid[path[0]]
        if self.can_enter(next_cell):
            self.cell = next_cell

    def step(self):
        """
        Moves the bee, and removes it from the model when it reaches its destination.
        """
        self.move()
        if self.destination is not None and self.cell is self.destination.cell:
            self.remove()


def build_road_graph(model):
    """
    Builds the directed graph of the streets, used by A*.
    - A traffic light has no arrow, so it takes the direction of the road that points to it.
    - A street cell has an edge to each neighbor street cell that a bee can drive into: ahead,
      a turn at a crossing, or the next lane. Not into the cell behind it, not into a cell
      with the opposite direction, and not into a cell that points back at it.
    - A street cell next to a beehive has an edge into that beehive.
    Beehives have no outgoing edges, so bees never pass through them.
    """
    streets = {}
    beehives = set()
    for agent in model.agents:
        if isinstance(agent, Road):
            streets[agent.cell.coordinate] = agent.direction
        elif isinstance(agent, Beehive):
            beehives.add(agent.cell.coordinate)

    for light in model.traffic_lights:
        x, y = light.cell.coordinate
        for direction, (dx, dy) in Bee.DIRECTIONS.items():
            if streets.get((x - dx, y - dy)) == direction:
                streets[(x, y)] = direction
                break

    graph = nx.DiGraph()
    graph.add_nodes_from(streets)
    graph.add_nodes_from(beehives)
    for coord, direction in streets.items():
        dx, dy = Bee.DIRECTIONS[direction]
        for nx_dx, nx_dy in NEIGHBORS:
            neighbor = (coord[0] + nx_dx, coord[1] + nx_dy)
            if neighbor in beehives:
                graph.add_edge(coord, neighbor)
            elif neighbor in streets and (nx_dx, nx_dy) != (-dx, -dy):
                ndx, ndy = Bee.DIRECTIONS[streets[neighbor]]
                opposite = (ndx, ndy) == (-dx, -dy)
                points_back = (neighbor[0] + ndx, neighbor[1] + ndy) == coord
                if not opposite and not points_back:
                    graph.add_edge(coord, neighbor)
    return graph


def find_route(graph, start, goal):
    """
    Shortest route from start to goal using A* (networkx) with the Manhattan heuristic.
    Returns the coordinates after start, or None if there is no route.
    """
    try:
        path = nx.astar_path(graph, start, goal, heuristic=manhattan)
    except nx.NetworkXNoPath:
        return None
    return path[1:]


def is_road(model, coord):
    """True if coord is inside the map and is a street (a road or a traffic light)."""
    x, y = coord
    if not (0 <= x < model.width and 0 <= y < model.height):
        return False
    return any(isinstance(a, (Road, Flower)) for a in model.grid[(x, y)].agents)


def route_from(model, start, goal):
    """
    Route for a bee standing at start. A bee on a beehive (its spawn point) leaves it
    to whichever adjacent road gives the shortest route. Otherwise it is a normal A* route.
    Returns the coordinates after start, or None.
    """
    if any(b.cell.coordinate == start for b in model.beehives):
        best = None
        for dx, dy in NEIGHBORS:
            exit_cell = (start[0] + dx, start[1] + dy)
            if not is_road(model, exit_cell):
                continue
            rest = find_route(model.road_graph, exit_cell, goal)
            if rest is not None and (best is None or len(rest) + 1 < len(best)):
                best = [exit_cell] + rest
        return best
    return find_route(model.road_graph, start, goal)

class Flower(FixedAgent):
    """
    Flower agent. Replaces the traffic light. The color goes from green to
    yellow to red. The yellow is taken from the end of the green, so the
    total time of each color does not change.
    """
    # Steps of yellow, at the end of the green
    YELLOW = 2

    def __init__(self, model, cell, state = False, timeToChange = 10):
        """
        Creates a new flower.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: True = starts green, False = starts red
            timeToChange: After how many step should the traffic light change color 
        """
        super().__init__(model)
        self.cell = cell
        self.timeToChange = timeToChange
        # A cycle is red and then green, each lasting timeToChange steps.
        # To start in green, start half a cycle later.
        self.offset = timeToChange if state else 0
        self.color = "green" if state else "red"

    @property
    def state(self):
        """True only when the light is green."""
        return self.color == "green"

    @property
    def visible(self):
        """True when the light is not green: the flower is shown."""
        return not self.state

    def step(self):
        """ 
        Sets the color of the traffic light, using the step of the model.
        """
        cycle = self.timeToChange
        position = (self.model.steps + self.offset) % (2 * cycle)
        if position < cycle:
            self.color = "red"
        elif position >= 2 * cycle - self.YELLOW:
            self.color = "yellow"
        else:
            self.color = "green"

class Beehive(FixedAgent):
    """
    Beehive agent. Where each bee should go.
    """
    def __init__(self, model, cell):
        """
        Creates a new beehive agent
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Obstacle(FixedAgent):
    """
    Obstacle agent. Just to add obstacles to the grid.
    """
    def __init__(self, model, cell):
        """
        Creates a new obstacle.
        
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Road(FixedAgent):
    """
    Road agent. Determines where the cars can move, and in which direction.
    """
    def __init__(self, model, cell, direction= "Left"):
        """
        Creates a new road.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction

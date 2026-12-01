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
        is_road = any(isinstance(a, Road) for a in cell.agents)
        if not is_road and cell is not self.destination.cell:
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
    - A road cell has an edge to the cell its arrow points to, if that cell is a road.
    - A road cell next to a beehive has an edge into that beehive.
    Beehives have no outgoing edges, so bees never pass through them.
    """
    roads = {}
    beehives = set()
    for agent in model.agents:
        if isinstance(agent, Road):
            roads[agent.cell.coordinate] = agent.direction
        elif isinstance(agent, Beehive):
            beehives.add(agent.cell.coordinate)

    graph = nx.DiGraph()
    graph.add_nodes_from(roads)
    graph.add_nodes_from(beehives)
    for coord, direction in roads.items():
        dx, dy = Bee.DIRECTIONS[direction]
        ahead = (coord[0] + dx, coord[1] + dy)
        if ahead in roads:
            graph.add_edge(coord, ahead)
        for nx_dx, nx_dy in NEIGHBORS:
            neighbor = (coord[0] + nx_dx, coord[1] + nx_dy)
            if neighbor in beehives:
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
    """True if coord is inside the map and has a Road agent."""
    x, y = coord
    if not (0 <= x < model.width and 0 <= y < model.height):
        return False
    return any(isinstance(a, Road) for a in model.grid[(x, y)].agents)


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
    Flower agent. Replaces the traffic light: when the state is False (red)
    the flower is visible and bees stop; when True (green) it is invisible.
    """
    def __init__(self, model, cell, state = False, timeToChange = 10):
        """
        Creates a new flower.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: True = green, False = red
            timeToChange: After how many step should the traffic light change color 
        """
        super().__init__(model)
        self.cell = cell
        self.state = state
        self.timeToChange = timeToChange

    @property
    def visible(self):
        """True when the light is red (state False): the flower is shown."""
        return not self.state

    def step(self):
        """ 
        To change the state (green or red) of the traffic light in case you consider the time to change of each traffic light.
        """
        if self.model.steps % self.timeToChange == 0:
            self.state = not self.state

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

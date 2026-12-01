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


def get_streets(model):
    """
    Returns two things: a dictionary with each street cell and its direction,
    and a list with the cells of the beehives.
    A traffic light has no arrow, so it takes the direction of the road that points into it.
    """
    streets = {}
    beehives = []
    for agent in model.agents:
        if isinstance(agent, Road):
            streets[agent.cell.coordinate] = agent.direction
        if isinstance(agent, Beehive):
            beehives.append(agent.cell.coordinate)

    for light in model.traffic_lights:
        x, y = light.cell.coordinate
        for name in Bee.DIRECTIONS:
            dx, dy = Bee.DIRECTIONS[name]
            if streets.get((x - dx, y - dy)) == name:
                streets[(x, y)] = name
                break

    return streets, beehives


def can_drive(streets, coord, neighbor):
    """
    A bee on the street at coord can drive into the street next to it (neighbor)
    only if that street is not behind it, is not the opposite lane,
    and does not point back at coord.
    """
    dx, dy = Bee.DIRECTIONS[streets[coord]]
    ndx, ndy = Bee.DIRECTIONS[streets[neighbor]]

    behind = (neighbor[0] - coord[0], neighbor[1] - coord[1]) == (-dx, -dy)
    opposite_lane = (ndx, ndy) == (-dx, -dy)
    points_back = (neighbor[0] + ndx, neighbor[1] + ndy) == coord

    return not (behind or opposite_lane or points_back)


def build_road_graph(model):
    """
    Builds the directed graph that A* searches. Each street cell links to the streets
    a bee can drive into, and to the beehives next to it. Beehives have no links going out.
    """
    streets, beehives = get_streets(model)

    graph = nx.DiGraph()
    graph.add_nodes_from(streets)
    graph.add_nodes_from(beehives)

    for coord in streets:
        for ox, oy in NEIGHBORS:
            neighbor = (coord[0] + ox, coord[1] + oy)
            if neighbor in beehives:
                graph.add_edge(coord, neighbor)
            elif neighbor in streets and can_drive(streets, coord, neighbor):
                graph.add_edge(coord, neighbor)
    return graph


def find_route(graph, start, goal):
    """
    Shortest route from start to goal with A* (networkx) and the Manhattan heuristic.
    Returns the coordinates after start, or None if there is no route.
    """
    if not nx.has_path(graph, start, goal):
        return None
    path = nx.astar_path(graph, start, goal, heuristic=manhattan)
    return path[1:]


def is_road(model, coord):
    """True if coord is inside the map and has a road or a traffic light."""
    x, y = coord
    if x < 0 or x >= model.width or y < 0 or y >= model.height:
        return False
    for agent in model.grid[(x, y)].agents:
        if isinstance(agent, (Road, Flower)):
            return True
    return False


def route_from(model, start, goal):
    """
    Route for a bee standing at start. A bee on a beehive (its spawn point) first steps
    onto the adjacent road that gives the shortest route.
    Returns the coordinates after start, or None.
    """
    on_beehive = False
    for b in model.beehives:
        if b.cell.coordinate == start:
            on_beehive = True

    if not on_beehive:
        return find_route(model.road_graph, start, goal)

    best = None
    for ox, oy in NEIGHBORS:
        exit_cell = (start[0] + ox, start[1] + oy)
        if is_road(model, exit_cell):
            rest = find_route(model.road_graph, exit_cell, goal)
            if rest is not None:
                candidate = [exit_cell] + rest
                if best is None or len(candidate) < len(best):
                    best = candidate
    return best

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

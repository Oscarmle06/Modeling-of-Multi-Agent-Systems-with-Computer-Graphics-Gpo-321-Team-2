import networkx as nx
from mesa.discrete_space import CellAgent, FixedAgent

NEIGHBORS = [(1, 0), (-1, 0), (0, 1), (0, -1)]

# When a bee looks for another route, a cell with a bee costs this much more
BEE_PENALTY = 10

# Look ahead (CityModel with look_ahead=True): a bee that stays this many steps
# in the same cell looks for another route
STUCK_AFTER = 20

# The simulation stops after this many spawns in a row where no bee could be added
STOP_AFTER_FAILED_SPAWNS = 3

# Adaptive lights (CityModel with adaptive_lights=True)
# A street is jammed when more than JAM_SHARE of its cells have a stopped bee,
# and at least MIN_STOPPED bees are stopped
JAM_SHARE = 0.30
MIN_STOPPED = 3
# Steps that a jammed street keeps its green, and its neighbors keep the red
FORCE_STEPS = 8
# Lights of another direction closer than this (in cells) are neighbors
NEIGHBOR_RADIUS = 4


def manhattan(a, b):
    """Heuristic for A*: Manhattan distance, which never overestimates on the grid."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def has_bee(model, coord):
    """True if there is a bee on the cell at coord."""
    for agent in model.grid[coord].agents:
        if isinstance(agent, Bee):
            return True
    return False


def road_at(model, coord):
    """The Road agent on the cell at coord, or None if there is none (or it is outside the map)."""
    x, y = coord
    if x < 0 or x >= model.width or y < 0 or y >= model.height:
        return None
    for agent in model.grid[coord].agents:
        if isinstance(agent, Road):
            return agent
    return None


class Bee(CellAgent):
    """
    Bee agent. It is the vehicle of the simulation.
    It follows the direction of the road on the cell where it stands, so it
    turns when the road turns. It stops before a red flower or another bee,
    and it is removed when it reaches its destination beehive.
    If other bees block it for some steps, it looks for another route.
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

        # The route is saved, so a new route is not forgotten on the next step
        self.path = self.route()
        # Steps that the bee has been blocked by another bee
        self.waiting = 0
        # Steps in a row that the bee has stayed in the same cell, for any reason
        self.idle = 0

    def route(self, cost="weight"):
        """
        Returns the A* route (list of coordinates) to the destination, or None.
        With the default cost, every cell costs 1.
        """
        if self.destination is None:
            return None
        return route_from(self.model, self.cell.coordinate, self.destination.cell.coordinate, cost)

    def traffic_cost(self, start, end, data):
        """Cost of moving into the cell end: more expensive if there is a bee."""
        if has_bee(self.model, end):
            return 1 + BEE_PENALTY
        return 1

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
        Moves one cell along its route, if the next cell allows it. After being blocked
        by a bee for replan_after steps, it looks for a route that avoids other bees.
        Waiting for a red flower does not count.
        """
        if not self.path:
            return
        next_cell = self.model.grid[self.path[0]]
        if self.can_enter(next_cell):
            self.cell = next_cell
            self.path.pop(0)
            self.waiting = 0
            self.idle = 0
        else:
            self.idle = self.idle + 1
            if self.bee_ahead():
                self.waiting = self.waiting + 1
                if self.waiting >= self.model.replan_after:
                    self.path = self.route(self.traffic_cost)
                    self.waiting = 0
            # With look_ahead: too many steps in the same cell, look for another route
            if self.model.look_ahead and self.idle >= STUCK_AFTER:
                self.path = self.route(self.traffic_cost)
                self.idle = 0

    def bee_ahead(self):
        """
        True if the next cell of the route has a bee.
        With look_ahead, the cell after that one counts too.
        """
        cells = 2 if self.model.look_ahead else 1
        for coord in self.path[:cells]:
            if has_bee(self.model, coord):
                return True
        return False

    def step(self):
        """
        Moves the bee, and removes it from the model when it reaches its destination.
        """
        self.move()
        if self.destination is not None and self.cell is self.destination.cell:
            self.model.total_arrived += 1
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


def find_route(graph, start, goal, cost="weight"):
    """
    Shortest route from start to goal with A* (networkx) and the Manhattan heuristic.
    Returns the coordinates after start, or None if there is no route.
    """
    if not nx.has_path(graph, start, goal):
        return None
    path = nx.astar_path(graph, start, goal, heuristic=manhattan, weight=cost)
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


def route_from(model, start, goal, cost="weight"):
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
        return find_route(model.road_graph, start, goal, cost)

    best = None
    best_length = 0
    for ox, oy in NEIGHBORS:
        exit_cell = (start[0] + ox, start[1] + oy)
        if is_road(model, exit_cell):
            rest = find_route(model.road_graph, exit_cell, goal, cost)
            if rest is not None:
                candidate = [exit_cell] + rest
                length = len(candidate)
                if has_bee(model, exit_cell):
                    length = length + BEE_PENALTY
                if best is None or length < best_length:
                    best = candidate
                    best_length = length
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
        # Direction of the street that leads into the light (set when the map is loaded)
        self.direction = None
        # Adaptive lights: the color forced by a jammed street, and for how many more steps
        self.forced = None
        self.forced_steps = 0

    def force(self, color, steps):
        """Keeps the light in this color for some steps, instead of its normal cycle."""
        self.forced = color
        self.forced_steps = steps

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
        While it is forced, it keeps the forced color.
        """
        if self.forced_steps > 0:
            self.forced_steps = self.forced_steps - 1
            self.color = self.forced
            return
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
        # The street this road belongs to: the id of the light it leads into (None if no light)
        self.street_id = None
